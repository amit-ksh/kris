"""Live test on real applications, voice, and a separate "own agent" server.

    python -m tests.live_apps [screenshot-folder]

Opens Calculator and a private Edge window on a practice mail page, records two seconds from the
microphone (kept in memory only), and plays one spoken reply. Uses a little Sarvam credit.
"""
import base64
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-apps-"))
os.environ["KRIS_HOME"] = str(work / "data")

import requests
import sounddevice
from PySide6.QtWidgets import QApplication, QLineEdit

from app import main, safety, secrets, voice
from app.config import Settings
from app.platforms.base import PlatformError
from app.platforms.files import Files
from app.providers import SARVAM
from app.platforms import windows

shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else work
only = set(sys.argv[2:])
results = {}
user32 = ctypes.windll.user32

def check(name, ok, detail=""):
    results[name] = ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

def wanted(part):
    return not only or part in only

def windows_titled(text):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        buffer = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buffer, 512)
        if text in buffer.value and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found

key = secrets.env_key()
assert key, "Set SARVAM_API_KEY in .env first."
app = QApplication(sys.argv[:1])
settings = Settings()
settings.update({"speak": False, "signed_in": "env"})
kris = main.build(app, settings)
kris.window.show()
events = []
kris.event.connect(lambda text: events.append(json.loads(text)))

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)

def js(code):
    box = []
    kris.window.page().runJavaScript(code, 0, box.append)
    end = time.time() + 5
    while not box and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    return box[0] if box else None

def wait_done(decide, label, limit=150):
    """Answers approvals with decide(title) until the task ends."""
    end, answered, asked = time.time() + limit, set(), []
    while time.time() < end:
        pump(0.2)
        for event in list(events):
            if event["type"] == "approval" and event["id"] not in answered:
                answered.add(event["id"])
                asked.append(event["title"])
                pump(0.4)
                js(f"document.getElementById('{'yes' if decide(event['title']) else 'no'}')?.click()")
            elif event["type"] == "question" and event["id"] not in answered:
                answered.add(event["id"])
                kris.agent.reply(event["id"], "Just do what I asked.")
            elif event["type"] == "done":
                pump(0.8)
                kris.window.grab().save(str(shots / f"{label}.png"))
                for step in (e for e in events if e["type"] == "step" and e["state"] != "now"):
                    print("   step:", step["state"], (step["text"] + " " + step.get("note", "")).encode("ascii", "replace").decode())
                print("   summary:", event["summary"].encode("ascii", "replace").decode()[:200])
                return event, asked
    kris.do_stop({})
    pump(2)
    return {"status": "timeout", "summary": ""}, asked

def run_task(task, decide=lambda title: True, label="task"):
    events.clear()
    js(f"window.kris.show('home');window.kris.start({json.dumps(task)})")
    return wait_done(decide, label)

def read(platform):
    with platform.thread():
        return platform.snapshot()

def locked(platform, hwnd):
    """Keep the agent inside one window."""
    platform.target = hwnd

    def refuse(name):
        raise PlatformError("Stay in the current window.")

    platform.open_app = refuse

pump(3)
platform = kris.platform

def who(form, mine):
    """Whose window is in front now: tells a Kris fault apart from you simply working."""
    now = user32.GetForegroundWindow()
    return "the form" if now == form else "the test window" if now == mine else "another program"

def in_front(widget):
    """Windows may refuse focus to a new window, so insist, or the checks below mean nothing."""
    widget.show()
    for _ in range(10):
        windows.give_back(int(widget.winId()))
        pump(0.3)
        if user32.GetForegroundWindow() == int(widget.winId()):
            return int(widget.winId())
    print("  could not bring the test's own window to the front")
    return 0

# 1. Typing must not take the keyboard away from what you are doing
if wanted("focus"):
    log = work / "form.json"
    form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log)])
    try:
        for _ in range(60):
            pump(0.25)
            hwnd = user32.FindWindowW(None, "Kris Practice Form")
            if hwnd:
                break
        platform.target = hwnd
        decoy = QLineEdit()
        decoy.setWindowTitle("You are typing here")
        pump(0.5)
        before = in_front(decoy)
        with platform.thread():
            name = next(e for e in platform.snapshot().elements if e.role == "textbox" and e.name == "Name")
            platform.type_text(name, "Asha")
        pump(0.5)
        value = next(e for e in read(platform).elements if e.role == "textbox" and e.name == "Name").value
        check("focus: reading and typing leave your window in front",
              user32.GetForegroundWindow() == before and value == "Asha" and decoy.text() == "",
              f"field={value!r}, in front: {who(hwnd, before)}")
        decoy.close()
    finally:
        form.terminate()

# 1b. Pressing a button uses neither your mouse nor your foreground window
if wanted("focus"):
    log = work / "press.json"
    form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log)])
    try:
        for _ in range(60):
            pump(0.25)
            hwnd = user32.FindWindowW(None, "Kris Practice Form")
            if hwnd:
                break
        platform.target = hwnd
        cover = QLineEdit()                 # your window, sitting on top of the form
        cover.setWindowTitle("You are working here")
        cover.resize(900, 700)
        pump(0.5)
        in_front(cover)
        before, mouse, after = user32.GetForegroundWindow(), wintypes.POINT(), wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(mouse))
        with platform.thread():
            save = next(e for e in platform.snapshot().elements if e.name == "Save")
            platform.click(save)
        pump(0.8)
        user32.GetCursorPos(ctypes.byref(after))
        saved = json.loads(log.read_text()).get("saved")
        moved = abs(after.x - mouse.x) + abs(after.y - mouse.y)
        check("click: presses a covered button without your mouse or window",
              saved is not None and before != hwnd and user32.GetForegroundWindow() == before,
              f"saved={saved is not None}, in front: {who(hwnd, before)}, mouse moved {moved}px")
        with platform.thread():             # keys need the window: borrowed, then handed back
            name = next(e for e in platform.snapshot().elements if e.role == "textbox" and e.name == "Name")
            platform.click(name)
        before = in_front(cover)
        with platform.thread():
            platform.press_keys("k")
        pump(0.8)
        with platform.thread():
            value = next(e.value for e in platform.snapshot().elements if e.role == "textbox" and e.name == "Name")
        check("keys: borrows the window, then gives yours back",
              value.lower() == "k" and user32.GetForegroundWindow() == before and before != hwnd, f"field={value!r}")
        cover.close()
    finally:
        form.terminate()

# 1c. Cells, double-click and right-click on real controls
if wanted("grid"):
    log = work / "grid.json"
    form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log), "grid"])
    saved = lambda: json.loads(log.read_text())
    try:
        for _ in range(60):
            pump(0.25)
            hwnd = user32.FindWindowW(None, "Kris Practice Form")
            if hwnd:
                break
        platform.target = hwnd
        kris.window.hide()          # these clicks are made directly: during a task Kris is a pill kept clear of the target
        in_window = lambda role, name: next((e for e in platform.snapshot().elements if e.role == role and e.name == name), None)
        with platform.thread():
            filled = in_window("row", "Rent 5000")
            check("cells: a filled cell asks before it is replaced",
                  filled is not None and safety.check("type_text", {"text": "1"}, filled, "Sheet")[0] == safety.ASK)
            empty = next(e for e in platform.snapshot().elements if e.role == "row" and not e.name)
            platform.type_text(empty, "900")
        pump(0.8)
        check("cells: text goes into an empty cell", saved().get("cell", "").endswith("=900"), saved().get("cell", "nothing"))
        with platform.thread():
            platform.click(in_window("listitem", "Invoice"))
            pump(0.5)
            check("list: one click only selects", "opened" not in saved())
            platform.click(in_window("listitem", "Report"), "double")
        pump(0.8)
        check("list: a double-click opens", saved().get("opened") == "Report", str(saved().get("opened")))
        with platform.thread():
            platform.click(in_window("listitem", "Invoice"), "right")
            pump(0.8)
            item = in_window("menuitem", "Archive it")
            check("menu: a right-click menu can be read", item is not None)
            if item:
                platform.click(item)
        pump(0.8)
        check("menu: an item in it works", saved().get("menu") == "Archive it")
    except PlatformError as error:          # usually another window moved over the form: say so and carry on
        check("cells and clicks: finished", False, str(error))
    finally:
        form.terminate()

# 1d. File Explorer, on a throwaway folder
if wanted("explorer"):
    folder = work / "kris-explorer-test"
    (folder / "Inner folder").mkdir(parents=True)
    (folder / "plain note.txt").write_text("practice")
    before = set(windows.open_windows())
    subprocess.Popen(["explorer.exe", str(folder)])
    view = 0
    try:
        for _ in range(60):
            pump(0.25)
            view = next((h for h, t in windows.open_windows().items() if h not in before and folder.name in t), 0)
            if view:
                break
        platform.target = view
        pump(1.5)
        with platform.thread():
            items = {e.name: e for e in platform.snapshot().elements if e.role == "listitem"}
            note = next((e for n, e in items.items() if n.startswith("plain note")), None)
            inner = items.get("Inner folder")
            title = platform.window_title()
            open_before = set(windows.open_windows())
            platform.click(note)
            pump(1.5)
            check("explorer: one click selects a file and opens nothing", set(windows.open_windows()) <= open_before and title.endswith("[files]"), title[-30:])
            check("explorer: opening asks first", safety.check("click", {"how": "double"}, inner, title)[0] == safety.ASK)
            platform.click(inner, "double")
        pump(1.5)
        check("explorer: a double-click goes into a folder", "Inner folder" in platform.window_title())
    except PlatformError as error:
        check("explorer: finished", False, str(error))
    finally:
        if view:
            user32.PostMessageW(view, 0x10, 0, 0)       # only the window this test opened

# 2. Calculator, a real Windows Store app
if wanted("calculator"):
    already = set(windows_titled("Calculator"))
    platform.target = 0
    done, _ = run_task("Open the Calculator app and work out 12 times 7 by clicking its buttons.", label="apps_calculator")
    shown = read(platform).text() if platform.target else ""
    check("real app: Calculator opened and 12 x 7 = 84", done["status"] == "done" and "84" in shown, done["status"])
    for hwnd in set(windows_titled("Calculator")) - already:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)

# 3. A real browser (Edge, private window, throwaway profile) on a practice mail page
if wanted("browser"):
    edge = next((p for p in (pathlib.Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                             for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.is_file()), None)
    page = pathlib.Path(__file__).with_name("practice_mail.html").resolve().as_uri()
    browser = subprocess.Popen([str(edge), f"--user-data-dir={work / 'edge'}", "--no-first-run", "--no-default-browser-check",
                                "--disable-sync", "--inprivate", f"--app={page}"])
    hwnd = 0
    try:
        for _ in range(60):
            pump(0.25)
            found = windows_titled("Kris Practice Mail")
            if found:
                hwnd = found[0]
                break
        pump(2)
        locked(platform, hwnd)
        snap = read(platform)
        labels = [e.name for e in snap.elements]
        check("browser: page elements readable", "Send" in labels and "Save draft" in labels, str(labels))
        if "Send" in labels:
            done, asked = run_task("In this mail window: To priya@example.com, Subject December invoice, Message: Please find the invoice. "
                                   "Then click Save draft. Do not send it.", label="apps_mail")
            status = next((e.name for e in read(platform).elements if e.name.startswith(("DRAFT|", "SENT|"))), "Not saved")
            check("browser: mail draft filled and saved",
                  status == "DRAFT|priya@example.com|December invoice|Please find the invoice.", status)
            done, asked = run_task("Click the Send button.", decide=lambda title: False, label="apps_send")
            after = next((e.name for e in read(platform).elements if e.name.startswith(("DRAFT|", "SENT|"))), "Not saved")
            check("browser: Send asked first and was not sent", any("Send" in a for a in asked) and not after.startswith("SENT"), after)
    finally:
        for window in windows_titled("Kris Practice Mail"):
            user32.PostMessageW(window, 0x0010, 0, 0)
        pump(1)
        browser.terminate()

# 3b. Selected text in the real browser
if wanted("browser"):
    browser = subprocess.Popen([str(edge), f"--user-data-dir={work / 'edge-select'}", "--no-first-run", "--no-default-browser-check",
                                "--disable-sync", "--inprivate", f"--app={page}#select"])
    try:
        hwnd = 0
        for _ in range(60):
            pump(0.25)
            found = windows_titled("Kris Practice Mail")
            if found:
                hwnd = found[0]
                break
        pump(3)
        locked(platform, hwnd)
        read(platform)                  # wakes the browser's accessibility tree
        platform.bring_to_front()
        pump(1)
        kris.window.hide()
        kris.send({"type": "chord_down"})
        pump(0.1)
        kris.send({"type": "chord_up"})
        pump(1.5)
        check("browser: selected text is read", kris.selection == "The meeting is moved to Monday.", repr(kris.selection[:40]))
        events.clear()
        js("document.querySelector('#list .item').click()")
        for _ in range(100):
            pump(0.2)
            if any(e["type"] == "text_result" for e in events):
                break
        pump(0.8)
        js("document.getElementById('replace')?.click()")
        pump(3)
        value = next((e.value for e in read(platform).elements if e.role == "textbox" and e.name == "Message"), "")
        check("browser: translation replaces the selection", any("\u0900" <= c <= "\u097f" for c in value), f"{len(value)} characters")
    finally:
        for window in windows_titled("Kris Practice Mail"):
            user32.PostMessageW(window, 0x0010, 0, 0)
        pump(1)
        browser.terminate()

# 4. Microphone and speakers
if wanted("voice"):
    levels = []
    recorder = voice.Recorder(on_level=levels.append)
    recorder.start()
    pump(2)
    _, seconds = recorder.stop()          # never saved, never sent
    check("voice: microphone records", seconds > 1.4 and len(levels) > 10, f"{seconds:.1f}s, peak level {max(levels, default=0):.2f}")

    spoken = requests.post(f"{SARVAM}/text-to-speech", headers={"api-subscription-key": key}, timeout=60,
                           json={"text": "Downloads folder ki files ko type ke hisaab se folders mein rakh do",
                                 "target_language_code": "hi-IN", "model": "bulbul:v3"})
    audio = base64.b64decode(spoken.json()["audios"][0])

    class Spoken:
        """Stands in for the microphone, so the test says exactly one known sentence."""
        def start(self, device=""): pass
        def stop(self): return audio, 4.0

    folder = work / "downloads"
    folder.mkdir()
    for name in ("invoice.pdf", "diwali.jpg", "setup.exe"):
        (folder / name).write_text("practice")
    kris.files = Files({"downloads": folder}, trash=lambda p: pathlib.Path(p).unlink())
    kris.recorder = Spoken()
    settings.update({"speak": True})
    played = []
    real_play = sounddevice.play
    sounddevice.play = lambda data, rate, **kw: (played.append(len(data) / rate), real_play(data, rate, **kw))
    events.clear()
    js("window.kris.show('home')")
    pump(0.5)
    js("document.getElementById('mic').click()")
    pump(1)
    js("document.getElementById('mic').click()")
    done, _ = wait_done(lambda title: True, "apps_voice")
    for _ in range(40):
        pump(0.25)
        if played:
            break
    sounddevice.wait()
    left = [p.name for p in folder.iterdir() if p.is_file()]
    check("voice: spoken task runs from the mic button", done["status"] == "done" and not left, f"{done['status']}, loose: {left}")
    check("voice: reply played on the speakers", bool(played), f"{played[0]:.1f}s of audio" if played else "nothing played")
    settings.update({"speak": False})

# 5. "Own agent": the sign-in screen against a separate server, then another model doing a task
if wanted("agent"):
    seen = []

    class Server(BaseHTTPRequestHandler):
        """A minimal OpenAI-compatible server that is not Sarvam: lists a folder, then finishes."""
        def log_message(self, *args): pass

        def answer(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            seen.append(("GET", self.path, self.headers.get("Authorization")))
            self.answer({"data": [{"id": "practice-model"}]})

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(("POST", self.path, self.headers.get("Authorization"), self.headers.get("api-subscription-key"), request))
            used = any(m["role"] == "tool" for m in request["messages"])
            name, args = ("finish", {"summary": "Folder dekh liya."}) if used else ("list_files", {"folder": "downloads"})
            self.answer({"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}}]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    kris.files = Files({"downloads": work}, trash=lambda p: None)

    def connect(url, model, token):
        events.clear()
        js("window.kris.show('settings')")
        pump(0.8)
        js("document.querySelector('[data-act=custom]').click()")
        pump(0.5)
        js(f"document.getElementById('u').value={json.dumps(url)};document.getElementById('m').value={json.dumps(model)};"
           f"document.getElementById('ck').value={json.dumps(token)};document.getElementById('go').click()")
        for _ in range(60):
            pump(0.25)
            reply = next((e for e in events if e["type"] == "signin"), None)
            if reply:
                return reply["ok"]
        return False

    url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    secrets_before = secrets.get("custom")
    try:
        ok = connect(url, "practice-model", "")
        done, _ = run_task("List my downloads folder.", label="apps_own_local")
        posts = [s for s in seen if s[0] == "POST"]
        check("own agent: separate local server from the sign-in screen", ok and done["status"] == "done" and len(posts) == 2)
        check("own agent: Sarvam key never sent to it", bool(posts) and all(p[2] is None and p[3] is None for p in posts)
              and key not in json.dumps([p[4] for p in posts]))
        check("own agent: a bad address is rejected", not connect("http://example.com/v1", "m", ""))

        if not secrets_before:      # leave an existing saved key alone
            ok = connect(SARVAM + "/v2", "qwen38-27b", key)
            (work / "report.pdf").write_text("practice")
            done, _ = run_task("Move report.pdf in downloads into a folder called Reports inside downloads.", label="apps_own_qwen")
            check("own agent: a different model (qwen38-27b) completes a task",
                  ok and done["status"] == "done" and (work / "Reports/report.pdf").exists(), done["status"])
    finally:
        server.shutdown()
        if not secrets_before:
            secrets.forget("custom")

# 6. Sign-in with a pasted key, clicking the way a person does
if wanted("signin") and not secrets.get("sarvam") and not secrets.get("custom"):   # never disturb saved keys
    def attempt(value):
        events.clear()
        js(f"document.getElementById('k').value={json.dumps(value)};document.getElementById('go').click()")
        for _ in range(60):
            pump(0.25)
            reply = next((e for e in events if e["type"] == "signin"), None)
            if reply:
                pump(0.5)
                return reply["ok"]
        return False

    try:
        kris.do_signout({})
        js("window.kris.show('settings')")
        js("location.reload()")
        pump(3)
        js("document.querySelector('[data-way=key]').click()")
        js("document.getElementById('k').click();document.querySelector('.welcome').click();document.querySelector('.welcome h2').click()")
        check("sign-in: clicking the field and page keeps the form", bool(js("!!document.getElementById('k')")))
        rejected = not attempt("sk_wrong_key")
        check("sign-in: wrong key is rejected with a message", rejected and "not accepted" in (js("document.querySelector('.error')?.innerText") or ""))
        accepted = attempt(key)
        check("sign-in: right key is accepted and kept in the keychain", accepted and secrets.get("sarvam") == key)
        kris.window.grab().save(str(shots / "apps_signed_in.png"))
        js("window.kris.show('settings')")
        pump(0.8)
        js("document.querySelector('[data-act=signout]').click()")
        pump(1.5)
        check("sign-in: sign out removes the key", secrets.get("sarvam") == "" and bool(js("!!document.querySelector('[data-way=key]')")))
    finally:
        secrets.forget("sarvam")

print(f"\n{sum(results.values())}/{len(results)} passed")
kris.window.hide()
sys.exit(0 if all(results.values()) else 1)
