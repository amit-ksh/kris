"""Live checks on the real desktop: dictation into Notepad and a browser, filling a real form from a document,
opening a file, two tasks in two windows of one app, and a search in your own default browser.

    python -m tests.live_desktop [notepad] [browser] [form] [file] [twins] [search]

Takes the mouse and keyboard: do not touch them while it runs. It opens its own practice files and windows,
closes only what it opened, and sends only made-up content to Sarvam. The search adds one tab to your
browser and closes it again.
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-desktop-"))
os.environ["KRIS_HOME"] = str(work / "data")

import uiautomation as auto
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtWidgets import QApplication

from app import local, main, secrets
from app.agent import Agent
from app.config import Settings
from app.platforms import windows
from app.platforms.files import Files
from app.providers import Provider
from tests.live_creative import browser, check, close, results

only = set(sys.argv[1:])
user32 = ctypes.windll.user32
HERE = pathlib.Path(__file__).parent


def wanted(part):
    return not only or part in only


def titled(part):
    return [hwnd for hwnd, title in windows.open_windows().items() if part.lower() in title.lower()]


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


def focus(platform, hwnd, pick):
    """Put the caret in one box of one window. Returns the element."""
    platform.use_window(hwnd)
    windows.give_back(hwnd)
    pump(0.6)
    element = next((e for e in platform.snapshot().elements if pick(e)), None)
    if element is not None:
        element.ref.SetFocus()
        pump(0.6)
    return element


def saved_name(path):
    try:
        return (json.loads(path.read_text()).get("saved") or {}).get("name")
    except (OSError, ValueError):
        return None


def check_notepad():
    note = work / "kris-dictation-practice.txt"
    note.write_text("", encoding="utf-8")
    platform = windows.Windows()
    subprocess.Popen(["notepad.exe", str(note)])
    if not until(lambda: titled("kris-dictation-practice"), 30):
        return check("notepad: opened the practice file", False, "no window")
    hwnd = titled("kris-dictation-practice")[0]
    pump(1.5)
    with platform.thread():
        box = focus(platform, hwnd, lambda e: e.role in ("document", "textbox"))
        clipboard = user32.GetClipboardSequenceNumber()
        spot, why = platform.typing_spot()
        check("notepad: the text area is accepted", box is not None and spot == hwnd, why)
        if spot == hwnd:
            platform.dictate(spot, "typed by voice into Notepad")
            pump(0.8)
            box = next(e for e in platform.snapshot().elements if e.role in ("document", "textbox"))
            written = box.value
            if not written:                         # this editor offers its text a different way
                pattern = box.ref.GetPattern(auto.PatternId.TextPattern)
                written = pattern.DocumentRange.GetText(-1) if pattern else ""
            check("notepad: the words arrive", "typed by voice into Notepad" in written, repr(written[:60]))
            check("notepad: your clipboard is not touched", user32.GetClipboardSequenceNumber() == clipboard)
        # save our own practice file and close only its tab
        if "kris-dictation-practice" in platform.window_title():
            platform.press_keys("ctrl+s")
            pump(0.8)
            if "kris-dictation-practice" in platform.window_title():
                platform.press_keys("ctrl+w")


def check_browser():
    page = work / "dictate.html"
    page.write_text("""<!DOCTYPE html><meta charset="utf-8"><title>Kris dictate practice</title>
<label>Message<textarea id="m" aria-label="Message" rows="6" cols="50"></textarea></label><br>
<label>Password<input type="password" aria-label="Password"></label>
<script>document.getElementById("m").oninput=e=>document.title="Kris dictate practice: "+e.target.value</script>""", encoding="utf-8")
    platform = windows.Windows()
    before = set(windows.open_windows())
    browser(page.as_uri())
    try:
        if not until(lambda: titled("Kris dictate practice"), 40):
            return check("browser: opened the practice page", False, "no window")
        hwnd = titled("Kris dictate practice")[0]
        pump(2.0)
        with platform.thread():
            focus(platform, hwnd, lambda e: e.name == "Message" and e.role in ("textbox", "document"))
            spot, why = platform.typing_spot()
            check("browser: a text box on a page is accepted", spot == hwnd, why)
            if spot == hwnd:
                platform.dictate(spot, "typed by voice into a page")
                check("browser: the words arrive", until(lambda: titled("typed by voice into a page"), 5))
            focus(platform, hwnd, lambda e: e.password)
            spot, why = platform.typing_spot()
            check("browser: its password box is refused", spot is None and "password" in why.lower(), why)
    finally:
        close([h for h, t in windows.open_windows().items() if h not in before and ("kris dictate" in t.lower() or "edge" in t.lower())])


def resume_picture():
    page = Image.new("RGB", (1240, 1000), "white")
    pen = ImageDraw.Draw(page)
    big, small = ImageFont.truetype("arial.ttf", 46), ImageFont.truetype("arial.ttf", 30)
    pen.text((100, 90), "Meera Example", font=big, fill="black")
    for i, line in enumerate(["Email: meera@example.com", "City: Pune", "Data analyst, Practice Traders"]):
        pen.text((100, 200 + i * 55), line, font=small, fill="black")
    path = work / "practice-resume.png"
    page.save(path)
    return path


def check_form():
    log = work / "form.json"
    form = subprocess.Popen([sys.executable, str(HERE / "practice_form.py"), str(log), "title:Kris Fill Practice"])
    try:
        if not until(lambda: titled("Kris Fill Practice"), 30):
            return check("form: opened the practice form", False)
        hwnd = titled("Kris Fill Practice")[0]
        pump(1.0)
        settings = Settings()
        settings.update({"speak": False, "signed_in": "env"})
        kris = main.build(app, settings)
        events = []
        kris.internal.connect(lambda event: events.append(event))
        got = lambda kind: next((e for e in events if e["type"] == kind), None)
        kris.documents.offer(resume_picture())
        kris.documents.open()
        until(lambda: got("document") or got("document_error"), 120)
        if not got("document"):
            return check("form: the picture of a resume is read", False, str(got("document_error")))
        check("form: the picture of a resume is read", True, f"{got('document')['pages']} page")
        kris.platform.use_window(hwnd)
        kris.documents.propose()
        until(lambda: got("fill_plan") or got("document_error"), 90)
        plan = got("fill_plan")
        if not plan:
            return check("form: values are proposed", False, str(got("document_error")))
        proposed = {r["field"]: r["value"] for r in plan["rows"] if r["on"]}
        check("form: proposes the name and email, and leaves the password to you",
              proposed.get("Name") == "Meera Example" and proposed.get("Email") == "meera@example.com" and "Password" not in proposed,
              f"{proposed}; left: {plan['left']}")
        kris.documents.fill([r for r in plan["rows"] if r["on"]])
        until(lambda: got("filled") or got("document_error"), 60)
        with kris.platform.thread():
            values = {e.name: e.value for e in kris.platform.snapshot().elements if e.role == "textbox" and not e.password}
        check("form: the real boxes are filled", values.get("Name") == "Meera Example" and values.get("Email") == "meera@example.com", str(values))
        written = json.loads(log.read_text())
        check("form: nothing was submitted", written["saved"] is None and written["sent"] == 0, str(written))
    finally:
        form.terminate()


def check_file():
    """The whole path with the real model, on a folder holding only practice files."""
    pictures = work / "my-pictures"
    pictures.mkdir(exist_ok=True)
    name = "kris-practice-picture.png"
    image = Image.new("RGB", (600, 400), "#0E7C6C")
    ImageDraw.Draw(image).ellipse([200, 100, 400, 300], fill="#CFFBE6")
    image.save(pictures / name)
    platform = windows.Windows()
    platform.release_target()                       # nothing on your screen is read
    settings = Settings()
    settings.update({"speak": False, "signed_in": "env"})
    asked = []
    agent = Agent(Provider("sarvam", key=secrets.env_key()), platform, Files({"pictures": pictures}), settings, None)

    def emit(event):
        if event["type"] == "approval":
            asked.append(event["title"])
            threading.Timer(0.1, agent.reply, (event["id"], name in event["title"])).start()

    agent.emit = emit
    before = set(windows.open_windows())
    status, summary, _ = agent.run(f"Open {name} from my pictures")
    fresh = lambda: {h: t for h, t in windows.open_windows().items() if h not in before}
    appeared = until(lambda: fresh(), 20)
    pump(2.0)
    check("file: asked before opening", any(name in title for title in asked), str(asked))
    mine = {h: t for h, t in fresh().items() if "kris-practice" in t.lower() or "photos" in t.lower()}
    check("file: it opened in the usual app", status == "done" and appeared and bool(mine), f"{status}: {summary[:80]}")
    for hwnd in mine:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)     # close the window this test caused to open


def check_twins():
    log = work / "twins.json"
    form = subprocess.Popen([sys.executable, str(HERE / "practice_form.py"), str(log), "grid",
                             "title:Kris Twin A", "twin:Kris Twin B"])
    try:
        if not until(lambda: titled("Kris Twin A") and titled("Kris Twin B"), 30):
            return check("same app: two windows opened", False)
        a, b = titled("Kris Twin A")[0], titled("Kris Twin B")[0]
        pump(1.5)
        check("same app: both windows belong to one program", windows.pid_of(a) == windows.pid_of(b))
        one, two = windows.Windows(), windows.Windows()
        one.use_window(a)
        two.use_window(b)
        one.claim()
        two.claim()
        try:
            with one.thread():
                item = next(e for e in one.snapshot().elements if e.role == "listitem" and e.name == "Invoice")
                one.click(item, "right")
                pump(1.0)
                mine = [e.name for e in one.snapshot().elements]
                theirs = [e.name for e in two.snapshot().elements]
                check("same app: a menu is read by the task that opened it", "Archive it" in mine)
                check("same app: and not by the task in the other window", "Archive it" not in theirs)
                one.press_keys("esc")
                pump(0.5)
                # now with the second window lying right over the first
                box = windows.rect_of(a)
                user32.SetWindowPos(b, a, box[0], box[1], box[2] - box[0], box[3] - box[1], 0x0010)      # just behind the first
                pump(0.8)
                item = next(e for e in one.snapshot().elements if e.role == "listitem" and e.name == "Invoice")
                one.click(item, "right")
                pump(1.0)
                check("same app, stacked: its opener still reads the menu", "Archive it" in [e.name for e in one.snapshot().elements])
                check("same app, stacked: the other task still does not",
                      "Archive it" not in [e.name for e in two.snapshot().elements])
                one.press_keys("esc")
                pump(0.5)
                user32.SetWindowPos(b, 0, 1100, box[1], 600, 420, 0x0010)
                pump(0.8)
        finally:
            one.release()
            two.release()

        settings = Settings()
        settings.update({"speak": False, "signed_in": "env", "work_mode": "auto"})
        kris = main.build(app, settings)
        kris.window.show()
        pump(1.5)
        kris.platform.use_window(a)
        kris.window.page().runJavaScript("window.kris.start('Type Asha in the Name field, then click Save')")
        if not until(lambda: kris.busy, 20):
            return check("same app: the first task started", False)
        kris.user_window = b
        kris.crew.add("Type Vikram in the Name field, then click Save")
        clone = kris.crew.jobs[0]
        check("same app: the clone took the other window", clone.platform.target == b and kris.platform.target == a)
        finished = until(lambda: not kris.busy and not kris.crew.running(), 150)
        check("same app: each task filled its own window", finished and saved_name(log) == "Asha"
              and saved_name(log.with_name("twins-twin.json")) == "Vikram",
              f"A={saved_name(log)}, B={saved_name(log.with_name('twins-twin.json'))}, clone {clone.status}: {clone.summary[:80]}")
        kris.do_stop_all({})
        kris.window.hide()
    finally:
        form.terminate()


def check_search():
    query = "peacock feather meaning"
    platform = windows.Windows()
    settings = Settings()
    settings.update({"speak": False, "signed_in": "env"})
    task = f"google {query}"
    agent = Agent(local.everyday_steps(task, None), platform, Files({"documents": work}), settings, lambda event: None)
    status, summary, _ = agent.run(task)
    pump(2.0)
    title = platform.window_title()
    found = query in title.lower()
    # only the title of the tab this opened is looked at
    check("search: your own browser shows the results", status == "done" and found, title if found else f"{status}: {summary[:80]}")
    if found:
        with platform.thread():
            if query in platform.window_title().lower():
                platform.press_keys("ctrl+w")       # close only that tab
                pump(1.0)


if __name__ == "__main__":
    assert secrets.env_key(), "Set SARVAM_API_KEY in .env first."
    for part, run in (("notepad", check_notepad), ("browser", check_browser), ("form", check_form), ("file", check_file),
                      ("twins", check_twins), ("search", check_search)):
        if wanted(part):
            try:
                run()
            except Exception as error:
                check(f"{part}: ran to the end", False, f"{type(error).__name__}: {error}")
    print(f"\n{sum(results.values())}/{len(results)} passed")
    sys.exit(0 if results and all(results.values()) else 1)
