"""Demo mode: the real agent, safety gate and file tools on a throwaway folder, with a scripted model."""
import json
import pathlib
import tempfile
import time

from .platforms.base import Platform, Snapshot
from .platforms.files import Files

SAMPLE = ["invoice-dec.pdf", "resume.pdf", "notes.docx", "diwali.jpg", "goa-trip.png", "shaadi.mp4", "setup.exe", "zoom.msi"]
FOLDERS = {".pdf": "Documents", ".docx": "Documents", ".jpg": "Images", ".png": "Images", ".mp4": "Videos", ".exe": "Installers", ".msi": "Installers"}

def files() -> Files:
    folder = pathlib.Path(tempfile.mkdtemp(prefix="kris-demo-"))
    for name in SAMPLE:
        (folder / name).write_text("sample", encoding="utf-8")
    return Files({"downloads": folder}, trash=lambda path: pathlib.Path(path).unlink())

class DemoPlatform(Platform):
    def snapshot(self):
        return Snapshot("Demo", [])

class DemoProvider:
    def __init__(self, delay=0.9):
        self.turn, self.delay = 0, delay

    def chat(self, messages, tools):
        time.sleep(self.delay)
        self.turn += 1
        declined = any(m["role"] == "tool" and "declined" in m["content"] for m in messages)
        if self.turn == 1:
            name, args = "list_files", {"folder": "downloads"}
        elif self.turn == 2:
            name, args = "move_files", {"moves": [{"from": f"downloads/{n}", "to": f"downloads/{FOLDERS[pathlib.Path(n).suffix]}/{n}"} for n in SAMPLE]}
        elif self.turn == 3 and not declined:
            name, args = "list_files", {"folder": "downloads"}
        else:
            name, args = "finish", {"summary": "Okay, I did not move anything." if declined else "Done. I sorted 8 sample files into 4 folders. (Demo)"}
        return {"content": "", "tool_calls": [{"id": f"demo{self.turn}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}
