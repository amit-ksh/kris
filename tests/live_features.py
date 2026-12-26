"""Live test of what needs a real desktop: dictation into a real box, and two tasks at once in two windows.

    python -m tests.live_features

Takes the keyboard: do not type or click while it runs. Uses two practice windows and a little Sarvam
credit; nothing else on your screen is read.
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-features-"))
os.environ["KRIS_HOME"] = str(work / "data")

import uiautomation as auto
from PySide6.QtWidgets import QApplication

from app import main, secrets
from app.config import Settings
from app.platforms import windows

user32 = ctypes.windll.user32
results = {}


def check(name, ok, detail=""):
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def window(title):
    return next((hwnd for hwnd, found in windows.open_windows().items() if found == title), 0)


app = QApplication(sys.argv[:1])


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def until(condition, limit=60):
    end = time.time() + limit
    while time.time() < end:
        pump(0.1)
        if condition():
            return True
    return False


forms = {}
for title in ("Kris Practice A", "Kris Practice B"):
    out = work / f"{title[-1]}.json"
    forms[title] = (subprocess.Popen([sys.executable, str(pathlib.Path(__file__).parent / "practice_form.py"), str(out), f"title:{title}"]), out)
try:
    assert until(lambda: all(window(t) for t in forms), 30), "The practice windows did not open."
    pump(1.0)
    platform = windows.Windows()

    def box(title, name):
        platform.use_window(window(title))
        return next(e for e in platform.snapshot().elements if e.name == name and e.role == "textbox")   # not its label

    def put_focus(title, name):
        give = window(title)
        windows.give_back(give)
        pump(0.5)
        box(title, name).ref.SetFocus()
        pump(0.5)
        return user32.GetForegroundWindow() == give

    with platform.thread():
        # dictation
        check("dictation: the practice box is in front", put_focus("Kris Practice A", "Name"))
        spot, why = platform.typing_spot()
        check("dictation: an ordinary box is accepted", spot == window("Kris Practice A"), why)
        if spot:
            platform.dictate(spot, "typed by voice")
            pump(0.5)
            check("dictation: the words arrive in that box", box("Kris Practice A", "Name").value == "typed by voice",
                  box("Kris Practice A", "Name").value)
        put_focus("Kris Practice A", "Password")
        spot, why = platform.typing_spot()
        check("dictation: a password box is refused", spot is None and "password" in why.lower(), why)

    # two tasks at once, each in its own window, with the real model
    settings = Settings()
    assert secrets.env_key(), "Set SARVAM_API_KEY in .env first."
    settings.update({"speak": False, "signed_in": "env", "work_mode": "auto"})
    kris = main.build(app, settings)
    kris.window.show()
    events = []
    kris.internal.connect(lambda event: events.append(event))
    pump(2.0)
    a, b = window("Kris Practice A"), window("Kris Practice B")
    kris.platform.use_window(a)
    started = time.time()
    kris.window.page().runJavaScript("window.kris.start('Type Asha in the Name field, then click Save')")
    assert until(lambda: kris.busy, 15), "The first task did not start."
    kris.user_window = b
    kris.crew.add("Type Vikram in the Name field, then click Save")
    check("clones: two tasks run at the same time", kris.busy and len(kris.crew.running()) == 1)
    clone = kris.crew.jobs[0]
    check("clones: the clone has the other window", clone.platform.target == b and kris.platform.target == a)

    def saved(title):
        try:
            return (json.loads(forms[title][1].read_text()).get("saved") or {}).get("name")
        except (OSError, ValueError):
            return None

    finished = until(lambda: not kris.busy and not kris.crew.running(), 120)
    check("clones: both finish", finished, f"{time.time() - started:.0f}s, clone {clone.status}: {clone.summary}")
    check("clones: each filled its own form", saved("Kris Practice A") == "Asha" and saved("Kris Practice B") == "Vikram",
          f"A={saved('Kris Practice A')}, B={saved('Kris Practice B')}")
    kris.do_stop_all({})
finally:
    for process, _ in forms.values():
        process.terminate()

print(f"\n{sum(results.values())}/{len(results)} passed")
sys.exit(0 if results and all(results.values()) else 1)
