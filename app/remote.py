"""Kris on your phone: send tasks, watch them and answer approvals, over your own network only.

Off until you turn it on. Encrypted with a certificate made on this computer. A phone joins with a
one-time code and can be removed. Only requests from private network addresses are answered, and no
API key is ever sent. Server threads never touch Kris directly: they hand work to the interface thread.
"""
import datetime
import hashlib
import hmac
import http.server
import ipaddress
import json
import pathlib
import queue
import secrets
import socket
import ssl
import threading
import time

from .config import data_dir

PAGES = pathlib.Path(__file__).parent / "ui" / "phone"
FILES = {"/": ("index.html", "text/html"), "/phone.js": ("phone.js", "text/javascript"), "/phone.css": ("phone.css", "text/css")}
CODE_LIFE, TRIES, KEEP = 180, 5, 90 * 86400
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"
ACTIONS = ("state", "task", "reply", "note", "stop", "stop_all")


def local_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local


def lan_address() -> str:
    """This computer's address on the home or office network, or "" if it has none."""
    found = []
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.168.255.255", 9))          # no packet is sent; it only picks an interface
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    for start in ("192.168.", "10.", "172."):              # home routers first; VPN tunnels often use the others
        for address in found:
            if address.startswith(start) and ipaddress.ip_address(address).is_private:
                return address
    return ""


def certificate(folder: pathlib.Path, address: str) -> tuple:
    """(certificate file, key file, fingerprint), made here once per address."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    folder.mkdir(parents=True, exist_ok=True)
    cert_file, key_file = folder / "cert.pem", folder / "key.pem"
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = None
    if cert_file.is_file() and key_file.is_file():
        try:
            cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
            names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            if ipaddress.ip_address(address) not in names.get_values_for_type(x509.IPAddress) or cert.not_valid_after_utc < now:
                cert = None
        except Exception:
            cert = None
    if cert is None:
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Kris on this computer")])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=365))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        key_file.chmod(0o600)
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    print_ = cert.fingerprint(hashes.SHA256()).hex().upper()
    return cert_file, key_file, ":".join(print_[i:i + 2] for i in range(0, len(print_), 2))


class Phones:
    """Paired phones. Only a hash of each phone's token is kept."""
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        self.code, self.until, self.tries = "", 0.0, 0

    def all(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, phones):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(phones), encoding="utf-8")

    def new_code(self) -> str:
        with self.lock:
            self.code, self.until, self.tries = f"{secrets.randbelow(10 ** 6):06d}", time.time() + CODE_LIFE, 0
            return self.code

    def pair(self, code: str, name: str) -> str:
        """The new phone's token, or "" if the code is wrong, used or too old."""
        with self.lock:
            if not self.code or time.time() > self.until:
                return ""
            if not hmac.compare_digest(str(code).encode(), self.code.encode()):
                self.tries += 1
                if self.tries >= TRIES:
                    self.code = ""                      # start again from the computer
                return ""
            self.code = ""                              # one phone per code
            token = secrets.token_urlsafe(32)
            phone = {"id": secrets.token_hex(4), "name": name[:40] or "Phone", "hash": self._hash(token), "added": time.time()}
            self._save(self.all() + [phone])
            return token

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def known(self, token: str) -> bool:
        wanted = self._hash(token or "")
        return any(hmac.compare_digest(wanted, p["hash"]) and time.time() - p["added"] < KEEP for p in self.all())

    def remove(self, number: str):
        with self.lock:
            self._save([p for p in self.all() if p["id"] != number])

    def listing(self) -> list:
        return [{"id": p["id"], "name": p["name"], "added": p["added"]} for p in self.all()]


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address, port, context, phones, hand_over):
        self.context, self.phones, self.hand_over = context, phones, hand_over
        super().__init__((address, port), Handler)
        self.host = f"{address}:{self.server_address[1]}"

    def get_request(self):
        connection, client = self.socket.accept()
        connection.settimeout(15)
        # the handshake happens in the request's own thread, so a slow client holds up nobody else
        return self.context.wrap_socket(connection, server_side=True, do_handshake_on_connect=False), client

    def verify_request(self, request, client_address):
        return local_address(client_address[0])

    def handle_error(self, request, client_address):
        pass                        # phones drop connections and refuse the certificate; nothing to report


class Handler(http.server.BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "Kris", "", 15

    def log_message(self, *args):
        pass

    def _send(self, code: int, body, kind="application/json", cookie=""):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                            ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer")):
            self.send_header(name, value)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def _token(self) -> str:
        for part in self.headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "__Host-kris":
                return value
        return ""

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:        # a web page elsewhere must not reach us by another name
            return self._send(421, {"error": "wrong address"})
        if self.path in FILES:
            name, kind = FILES[self.path]
            return self._send(200, (PAGES / name).read_bytes(), kind)
        if self.path == "/state":
            return self._act("state", {})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        # read what was sent before answering: replying with it unread resets the connection, losing the reply
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if 0 <= length <= 65536 else None
        except (ValueError, OSError):
            body = None
        if self.headers.get("Host") != self.server.host:
            return self._send(421, {"error": "wrong address"})
        # a form on another site cannot set this header, so it cannot act for a paired phone
        if self.headers.get("X-Kris") != "1" or self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._send(400, {"error": "bad request"})
        try:
            if body is None or len(body) > 8192:
                raise ValueError
            data = json.loads(body or b"{}")
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return self._send(400, {"error": "bad request"})
        if self.path == "/pair":
            agent = self.headers.get("User-Agent", "")
            name = next((n for n in ("iPhone", "iPad", "Android") if n in agent), "Phone")
            token = self.server.phones.pair(str(data.get("code", "")), name)
            if not token:
                time.sleep(0.5)
                return self._send(403, {"error": "That code is wrong or has expired. Get a new one on your computer."})
            return self._send(200, {"ok": True}, cookie=f"__Host-kris={token}; Path=/; Max-Age={KEEP}; Secure; HttpOnly; SameSite=Strict")
        action = self.path.lstrip("/")
        if action not in ACTIONS or action == "state":
            return self._send(404, {"error": "not found"})
        self._act(action, data)

    def _act(self, action, data):
        if not self.server.phones.known(self._token()):
            return self._send(401, {"error": "not paired"})
        try:
            self._send(200, self.server.hand_over(action, data))
        except queue.Empty:
            self._send(503, {"error": "Kris is busy. Try again."})


class Remote:
    def __init__(self, kris, folder=None):
        self.kris, self.server, self.fingerprint, self.address = kris, None, "", ""
        self.folder = folder or data_dir() / "remote"
        self.phones = Phones(self.folder / "phones.json")

    def start(self, port: int, address: str = "") -> str:
        """Returns "" when running, or why it could not start."""
        self.stop()
        address = address or lan_address()
        if not address:
            return "This computer is not on a private network, such as your home Wi-Fi."
        try:
            cert, key, self.fingerprint = certificate(self.folder, address)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(cert, key)
            self.server = Server(address, port, context, self.phones, self._hand_over)
        except ImportError:
            return "The 'cryptography' package is missing. Run setup again."
        except OSError:
            return f"Port {port} could not be opened."
        self.address = f"https://{self.server.host}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return ""

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        self.address = ""

    def _hand_over(self, action, data):
        answer = queue.Queue(1)
        self.kris.send({"type": "remote", "action": action, "data": data, "answer": answer})
        return answer.get(timeout=8)

    def state(self) -> dict:
        return {"on": bool(self.server), "address": self.address, "fingerprint": self.fingerprint if self.server else "",
                "phones": self.phones.listing()}
