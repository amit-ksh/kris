"""Daily usage counters and the limits that protect the user's credits."""
import datetime
import json
import threading
from .config import data_dir

ZERO = {"tasks": 0, "requests": 0, "tokens": 0, "stt_seconds": 0, "tts_chars": 0, "translate_chars": 0, "doc_pages": 0}

class LimitReached(Exception):
    pass

class Usage:
    def __init__(self, settings, path=None):
        self.settings = settings
        self.path = path or data_dir() / "usage.json"
        self.lock = threading.Lock()

    def today(self) -> dict:
        day = datetime.date.today().isoformat()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if data.get("day") != day:
            data = {"day": day, **ZERO}
        return {**ZERO, **data}

    def add(self, **amounts):
        with self.lock:
            data = self.today()
            for key, value in amounts.items():
                data[key] += value
            self.path.write_text(json.dumps(data), encoding="utf-8")

    def check(self, *keys):
        """Limits apply to the built-in Sarvam provider, not to the user's own agent."""
        if self.settings["provider"] != "sarvam":
            return
        data, limits = self.today(), self.settings["limits"]
        for key in keys:
            used = data["doc_pages"] if key == "pages" else data[key]
            if used >= limits[key]:
                raise LimitReached(f"Today's {key} limit ({limits[key]:,}) is reached. Raise it in Settings or try tomorrow.")
