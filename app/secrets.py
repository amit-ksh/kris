"""API keys: OS keychain for pasted keys, environment or .env for developers."""
import os
import pathlib

SERVICE = "Kris desktop"
ROOT = pathlib.Path(__file__).resolve().parents[1]

def env_key(name="SARVAM_API_KEY") -> str:
    if os.environ.get(name):
        return os.environ[name].strip()
    for folder in (ROOT, ROOT.parent):
        try:
            text = (folder / ".env").read_text(encoding="utf-8-sig")
        except OSError:
            continue
        for line in text.splitlines():
            if line.strip().startswith(name + "="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return ""

def get(name: str) -> str:
    import keyring
    try:
        return keyring.get_password(SERVICE, name) or ""
    except Exception:
        return ""

def put(name: str, value: str):
    import keyring
    keyring.set_password(SERVICE, name, value)

def forget(name: str):
    import keyring
    try:
        keyring.delete_password(SERVICE, name)
    except Exception:
        pass

def sarvam_key(source: str) -> str:
    if source == "env":
        return env_key()
    return get("sarvam") or ""
