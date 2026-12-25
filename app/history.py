"""Task history, kept only on this computer."""
import json
import threading
import time
from .config import data_dir

class History:
    def __init__(self, path=None):
        self.path = path or data_dir() / "history.json"
        self.lock = threading.Lock()

    def all(self) -> list:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def add(self, task, status, summary, steps):
        with self.lock:
            items = [{"when": time.time(), "task": task, "status": status, "summary": summary, "steps": steps}] + self.all()
            self.path.write_text(json.dumps(items[:100], ensure_ascii=False), encoding="utf-8")

    def clear(self):
        self.path.unlink(missing_ok=True)
