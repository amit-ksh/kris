"""Settings and data folder. Plain JSON; secrets never go here."""
import json
import os
import pathlib
import sys

def data_dir() -> pathlib.Path:
    if os.environ.get("KRIS_HOME"):
        base = pathlib.Path(os.environ["KRIS_HOME"])
    elif sys.platform == "win32":
        base = pathlib.Path(os.environ.get("APPDATA", pathlib.Path.home())) / "Kris"
    elif sys.platform == "darwin":
        base = pathlib.Path.home() / "Library" / "Application Support" / "Kris"
    else:
        base = pathlib.Path.home() / ".kris"
    base.mkdir(parents=True, exist_ok=True)
    return base

DEFAULTS = {
    "signed_in": "",          # "", "key", "env", "custom", "demo"
    "provider": "sarvam",     # "sarvam" or "custom"
    "custom": {"base_url": "", "model": "", "vision": False},
    "limits": {"tasks": 40, "requests": 400, "tokens": 400000, "steps": 25, "pages": 60},
    "speak": True,
    "ask_moves": True,
    "vision": True,
    "history": True,
    "theme": "auto",
    "microphone": "",        # empty means the system default
    "translate_to": "hi-IN",
    "remote": {"on": False, "port": 8747},      # the phone remote
    "terminal": False,       # let Kris run developer commands, each one checked first
    "terminal_folder": "",   # where they run; empty means Documents
    "glow": True,            # light round the screen edges while working
    "work_mode": "auto",     # "auto", "watch" (show the pointer) or "background" (quiet, never comes forward)
    "hotkey": "<ctrl>+<alt>+k",
    "stop_hotkey": "<ctrl>+<alt>+.",
    "dictate_hotkey": "<ctrl>+<alt>+d",    # hold, speak, and the words are typed where you are
    "talk_hotkey": "<ctrl>+<alt>+t",       # start or end a spoken conversation
}

class Settings:
    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path else data_dir() / "settings.json"
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self._merge(self.data, saved)

    @staticmethod
    def _merge(into, new):
        for key, value in new.items():
            if key in into and isinstance(into[key], dict) and isinstance(value, dict):
                Settings._merge(into[key], value)
            elif key in into:
                into[key] = value

    def __getitem__(self, key):
        return self.data[key]

    def update(self, values: dict):
        self._merge(self.data, values)
        self.data["limits"] = {k: max(1, int(v)) for k, v in self.data["limits"].items()}
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
