"""The remaining features, driven through the real window with a scripted model (no credit used).

    python -m tests.live_ui [screenshot-folder]

Opens a practice window, and moves one practice file to the Recycle Bin.
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-ui-"))
os.environ["KRIS_HOME"] = str(work / "data")

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import main
from app.agent import Agent as kris_agent
from app.config import Settings
from app.platforms.files import Files

shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else work
results = {}
user32 = ctypes.windll.user32

def check(name, ok, detail=""):
    results[name] = ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

class Script:
    """Plays fixed tool calls. A step may be a function that looks at the messages so far."""
    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def chat(self, messages, tools):
        self.seen = messages
        time.sleep(0.2)
        step = self.steps.pop(0) if self.steps else ("finish", {"summary": "Done."})
        if callable(step):
            step = step(messages)
        name, args = step
        return {"content": "", "tool_calls": [{"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}

def element(role, label):
    """The id of an element on the newest screen."""
    def find(messages):
        screen = next(m["content"] for m in reversed(messages) if m["role"] == "tool" and "<screen>" in m["content"])
        line = next(l for l in screen.splitlines() if f'] {role} "{label}"' in l)
        return int(line[1:line.index("]")])
    return find

app = QApplication(sys.argv[:1])
settings = Settings()
settings.update({"speak": False, "signed_in": "key"})
kris = main.build(app, settings)
kris.sarvam_key = lambda: "test-key"      # makes the mic button available; nothing is sent to Sarvam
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

def until(kind, limit=25):
    end = time.time() + limit
    while time.time() < end:
        pump(0.1)
        found = next((e for e in events if e["type"] == kind), None)
        if found:
            pump(0.5)
            return found
    return None

def begin(script, task="practice task"):
    kris.provider = lambda: script
    events.clear()
    js("window.kris.show('home')")
    pump(0.3)
    js(f"window.kris.start({json.dumps(task)})")
    return script

def key_press(name, ctrl=False):
    js(f"document.dispatchEvent(new KeyboardEvent('keydown',{{key:'{name}',ctrlKey:{str(ctrl).lower()},bubbles:true}}))")

pump(3)
folder = work / "downloads"
folder.mkdir()
kris.files = Files({"downloads": folder})       # the real Recycle Bin

# Question card
script = begin(Script(("ask_user", {"question": "Kis folder mein?"}), ("finish", {"summary": "Theek hai."})))
until("question")
kris.window.grab().save(str(shots / "ui_question.png"))
js("document.getElementById('ans').value='Reports';document.querySelector('#live form').requestSubmit()")
done = until("done")
answers = [m["content"] for m in script.seen if m["role"] == "tool"]
check("question card: the typed answer reaches the agent", bool(done) and "The user answered: Reports" in answers, str(answers))

# Stop while running, and Esc to decline
(folder / "keep.txt").write_text("keep")
begin(Script(("move_files", {"moves": [{"from": "downloads/keep.txt", "to": "downloads/x/keep.txt"}]})))
until("approval")
js("document.getElementById('stop').click()")
done = until("done")
check("stop button: task stops and nothing moves", bool(done) and done["status"] == "stopped" and (folder / "keep.txt").exists())
begin(Script(("move_files", {"moves": [{"from": "downloads/keep.txt", "to": "downloads/x/keep.txt"}]})))
until("approval")
key_press("Escape")
done = until("done")
check("keyboard: Esc declines", bool(done) and (folder / "keep.txt").exists())
begin(Script(("move_files", {"moves": [{"from": "downloads/keep.txt", "to": "downloads/x/keep.txt"}]})))
until("approval")
key_press("Enter")
pump(1)
waited = (folder / "keep.txt").exists()
key_press("Enter", ctrl=True)
until("done")
check("keyboard: Enter alone approves nothing, Ctrl+Enter approves", waited and (folder / "x/keep.txt").exists())

# Delete goes to the Recycle Bin, after approval
victim = folder / "kris-practice-delete-me.txt"
victim.write_text("practice")
begin(Script(("delete_files", {"paths": ["downloads/kris-practice-delete-me.txt"]})))
asked = until("approval")
js("document.getElementById('yes').click()")
done = until("done")
steps = [e for e in events if e["type"] == "step" and e["state"] != "now"]
check("delete: asks, then moves the file to the Recycle Bin", bool(asked) and not victim.exists() and steps[-1]["state"] == "done")

# Key presses and scrolling on the practice window
log = work / "form.json"
form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log), "scroll"])
try:
    hwnd = 0
    for _ in range(60):
        pump(0.25)
        hwnd = user32.FindWindowW(None, "Kris Practice Form")
        if hwnd:
            break
    kris.platform.target = hwnd
    name_id = element("textbox", "Name")
    begin(Script(("get_screen", {}), lambda m: ("click", {"element_id": name_id(m)}), ("press_keys", {"keys": "k"}),
                 ("press_keys", {"keys": "shift+r"}), ("scroll", {"direction": "down"}), ("finish", {"summary": "Done."})))
    done = until("done", 40)
    with kris.platform.thread():
        value = next(e.value for e in kris.platform.snapshot().elements if e.role == "textbox" and e.name == "Name")
    scrolled = json.loads(log.read_text()).get("scrolled", 0)
    check("press_keys: keys reach the target window", value.lower() == "kr", repr(value))
    check("scroll: the list moves", scrolled > 0, f"position {scrolled}")
finally:
    form.terminate()

# Settings controls are saved
js("window.kris.show('settings')")
pump(1)
js("document.querySelector('[data-sw=ask_moves]').click()")
pump(0.4)
js("const i=document.querySelector('[data-limit=tasks]');i.value=1;i.dispatchEvent(new Event('change',{bubbles:true}))")
pump(1)
saved = json.loads(settings.path.read_text())
check("settings: switch and limit are saved", saved["ask_moves"] is False and saved["limits"]["tasks"] == 1)

# Daily limit
kris.usage.add(tasks=1)
begin(Script())
done = until("done")
check("limits: a reached limit is explained on screen", bool(done) and "limit" in done["summary"] and "limit" in js("document.querySelector('.result').innerText"))

# Switch back to Sarvam from your own agent
settings.update({"provider": "custom", "signed_in": "custom", "custom": {"base_url": "http://127.0.0.1:9/v1", "model": "m"}})
js("window.kris.show('settings')")
pump(0.8)
js("document.querySelector('[data-sw=history]').click()")       # saving refreshes what the page knows
pump(0.5)
js("document.querySelector('[data-sw=history]')?.click()")
pump(0.5)
js("window.kris.show('settings')")
pump(1)
if js("!!document.querySelector('[data-act=use_sarvam]')"):
    js("document.querySelector('[data-act=use_sarvam]').click()")
    pump(1.5)
    check("settings: switch back to Sarvam", settings["provider"] == "sarvam")
else:
    check("settings: switch back to Sarvam", False, "button missing (needs a Sarvam key in .env)")

# History: run again, then clear
settings.update({"signed_in": "key", "limits": {"tasks": 50}})
js("window.kris.show('history')")
pump(1.2)
count = js("document.querySelectorAll('.item').length")
events.clear()
kris.provider = lambda: Script()
js("[...document.querySelectorAll('.item')].pop().click()")
pump(0.8)
kris.window.grab().save(str(shots / "ui_history_detail.png"))
detail = js("document.querySelector('.detail')?.innerText") or ""
check("history: a click shows what was done, without running it", "Run again" in detail and not events, detail[:60].replace("\n", " | "))
js("document.querySelector('[data-again]').click()")
check("history: Run again runs it", count > 0 and bool(until("done")), f"{count} entries")
js("window.kris.show('history')")
pump(1.2)
js("document.getElementById('clear').click()")
pump(1.5)
check("history: clear", kris.history.all() == [] and js("!!document.querySelector('.empty')"))

# Close button, Esc and the tray menu
js("window.kris.show('home')")
pump(0.5)
js("document.getElementById('close').click()")
pump(0.5)
closed = not kris.window.isVisible()
tray = main.tray_for(app, kris, QIcon())
actions = {a.text().split("\t")[0]: a for a in tray.menu.actions() if a.text()}
actions["Open Kris"].trigger()
pump(0.8)
opened = kris.window.isVisible()
key_press("Escape")
pump(0.5)
check("window: close button, tray Open and Esc", closed and opened and not kris.window.isVisible())
quit_called = []
app.aboutToQuit.connect(lambda: quit_called.append(1))
check("tray: menu offers Open, Talk, Stop and Quit", set(actions) == {"Open Kris", "Talk with Kris", "Stop task", "Quit"})

# The mic button, with a stand-in recorder and transcription (nothing is recorded or sent)
from app import voice

class Recorder:
    on = False
    sound = b"\x00\x10" * 16000

    def start(self, device=""):
        Recorder.on = True

    def stop(self):
        Recorder.on = False
        return voice.wav(Recorder.sound), 1.0

kris.recorder = Recorder()
sent = []
voice.transcribe = lambda key, audio: (sent.append(audio), ("spoken task", "en-IN"))[1]
kris.window.show()

def mic():
    js("window.kris.show('home')")
    pump(0.4)
    js("document.getElementById('mic').click()")
    pump(0.4)

events.clear()
kris.provider = lambda: Script()
mic()
js("document.getElementById('mic').click()")
done = until("done")
shown = js("document.querySelector('#view .task')?.innerText") or ""
check("mic: speaking starts the task", bool(done) and "spoken task" in shown, f"shown={shown!r} done={done and done['status']} events={[e['type'] for e in events]} sent={len(sent)}")

sent.clear()
Recorder.sound = b"\x08\x00" * 16000
events.clear()
mic()
js("document.getElementById('mic').click()")
heard = until("heard")
toasts = js("document.getElementById('toasts').innerText") or ""
check("mic: a silent recording is explained and not sent", bool(heard) and "recorded silence" in toasts and not sent, toasts[:60])

for label, leave in (("switching tab", "document.querySelector('[data-go=history]').click()"),
                     ("closing the window", "document.getElementById('close').click()")):
    kris.window.show()
    mic()
    was_on = Recorder.on
    js(leave)
    pump(0.8)
    check(f"mic: turns off on {label}", was_on and not Recorder.on and not sent)

# An approval nobody answers
kris.window.show()
(folder / "stay.txt").write_text("stay")
settings.update({"ask_moves": True})      # an earlier step switched this off
original = kris_agent._ask
kris_agent._ask = lambda self, kind, timeout, **data: original(self, kind, 2, **data)
begin(Script(("move_files", {"moves": [{"from": "downloads/stay.txt", "to": "downloads/y/stay.txt"}]})))
until("approval")
done = until("done")
card = js("!!document.getElementById('yes')")
told = "did not do it" in (js("document.getElementById('toasts').innerText") or "")
check("approval: expires, the card goes and nothing moves", bool(done) and card is False and told and (folder / "stay.txt").exists(),
      f"done={done and done['status']} card={card} kept={(folder / 'stay.txt').exists()} events={[e['type'] for e in events]}")
kris_agent._ask = original

# Microphone choice
names = voice.microphones()
js("window.kris.show('settings')")
pump(1)
if names:
    js("const s=document.getElementById('micpick');s.selectedIndex=1;s.dispatchEvent(new Event('change',{bubbles:true}))")
    pump(1)
    kris.window.grab().save(str(shots / "ui_settings_mic.png"))
    check("settings: chosen microphone is saved", json.loads(settings.path.read_text())["microphone"] == names[0], f"{len(names)} listed")
else:
    check("settings: chosen microphone is saved", False, "no input device found")

# Correcting Kris while it works
kris.window.show()
slow = lambda step, seconds: (lambda messages: (time.sleep(seconds), step)[1])
script = begin(Script(slow(("list_files", {"folder": "downloads"}), 2.5), ("finish", {"summary": "Theek hai."})), "list my files")
pump(0.8)
js("document.getElementById('note').value='only the PDFs';document.getElementById('noteform').requestSubmit()")
pump(0.3)
kris.window.grab().save(str(shots / "ui_correction.png"))
done = until("done")
told = any("only the PDFs" in m.get("content", "") for m in script.seen if m["role"] == "user")
shown = js("document.querySelector('#view .task')?.innerText") or ""
check("correction: typed while working, reaches the model and shows", bool(done) and told and "only the PDFs" in shown)

# Correct from the small pill
kris.platform.target = 0
script = begin(Script(("get_screen", {}), slow(("get_screen", {}), 3), ("finish", {"summary": "Done."})), "look around")
end = time.time() + 10
while time.time() < end and kris.window.width() > 500:
    pump(0.1)
compact = kris.window.width() < 500
pump(0.3)
kris.window.grab().save(str(shots / "ui_pill.png"))
js("document.getElementById('pillfix').click()")
pump(4)
held = sum(1 for e in events if e["type"] == "step" and e["state"] != "now") == 1 and not any(e["type"] == "done" for e in events)
check("pill: Correct opens the window and holds the task",
      compact and kris.window.width() > 500 and held and js("document.activeElement?.id") == "note")
js("document.getElementById('note').value='stop looking, just finish';document.getElementById('noteform').requestSubmit()")
done = until("done")
check("pill: the correction resumes the task", bool(done) and any("just finish" in m.get("content", "") for m in script.seen))

# Told about a result while hidden
class Tray:
    messages = []

    def showMessage(self, title, text, *rest):
        self.messages.append(text)

    def icon(self):
        return QIcon()

kris.tray = Tray()
kris.window.show()
begin(Script(slow(("finish", {"summary": "Hidden task finished."}), 1.5)))
pump(0.3)
js("document.getElementById('close').click()")
until("done")
check("hidden: a finished task raises a notification", Tray.messages == ["Hidden task finished."], str(Tray.messages))

# A second launch brings the running Kris forward
server = main.listen_for_launches(kris)
hidden = not kris.window.isVisible()
second = subprocess.Popen([sys.executable, "-c", "import sys; from PySide6.QtCore import QCoreApplication; "
                           "app = QCoreApplication(sys.argv); from app import main; main.ask_running_instance_to_show()"],
                          cwd=pathlib.Path(__file__).resolve().parents[1])
for _ in range(80):
    pump(0.1)
    if kris.window.isVisible():
        break
second.wait(timeout=20)
check("second launch: shows the running window", hidden and kris.window.isVisible())
server.close()

# Tap or hold the shortcut
from app import translate

def chord(seconds):
    kris.send({"type": "chord_down"})
    pump(seconds)
    kris.send({"type": "chord_up"})

Recorder.sound = b"\x00\x10" * 16000
kris.tray = None
kris.window.show()
js("window.kris.show('home')")
pump(0.5)
kris.window.hide()
sent.clear()
chord(0.1)
pump(0.8)
check("shortcut: a tap shows Kris and records nothing", kris.window.isVisible() and kris.window.width() > 500 and not sent and not Recorder.on)

kris.window.hide()
events.clear()
kris.provider = lambda: Script(("finish", {"summary": "Done by voice."}))
kris.send({"type": "chord_down"})
pump(0.9)
listening = (Recorder.on, kris.window.width() < 500, js("document.getElementById('pill').classList.contains('listening')"))
kris.window.grab().save(str(shots / "ui_listening.png"))
kris.send({"type": "chord_up"})
done = until("done")
check("hold: a small island listens while the keys are down", listening == (True, True, True), str(listening))
check("hold: release runs what was said", bool(done) and done["summary"] == "Done by voice." and not Recorder.on and len(sent) == 1)

kris.window.show()
events.clear()
slow_step = slow(("list_files", {"folder": "downloads"}), 2.5)
script = begin(Script(slow_step, ("finish", {"summary": "Theek hai."})), "list my files")
pump(0.5)
voice.transcribe = lambda key, audio: ("only photos", "en-IN")
chord(0.9)
done = until("done")
check("hold while working: what you say is a correction",
      bool(done) and any("only photos" in m.get("content", "") for m in script.seen if m["role"] == "user"))

# Selected text, on a real window
translate.translate = lambda key, value, target, post=None: "अनुवाद: " + value
log = work / "select.json"
form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log), "select"])
try:
    hwnd = 0
    for _ in range(60):
        pump(0.25)
        hwnd = user32.FindWindowW(None, "Kris Practice Form")
        if hwnd:
            break
    kris.window.hide()
    kris.platform.target = hwnd
    pump(0.8)
    kris.platform.bring_to_front()
    pump(0.8)
    chord(0.1)
    pump(1.5)
    kris.window.grab().save(str(shots / "ui_selection.png"))
    rows = js("document.getElementById('list').innerText") or ""
    check("selection: a tap offers actions on the selected text",
          "Translate to Hindi" in rows and "invoice" in (js("document.querySelector('.quote')?.innerText") or ""), rows[:40].replace("\n", " | "))
    kris.sarvam_key = lambda: "test-key"
    events.clear()
    js("document.querySelector('#list .item').click()")
    result = until("text_result")
    kris.window.grab().save(str(shots / "ui_translation.png"))
    shown = js("document.getElementById('answer')?.innerText") or ""
    check("selection: translation is shown", bool(result) and result["ok"] and "अनुवाद" in shown, shown[:30])
    before = QApplication.clipboard().text()
    QApplication.clipboard().setText("my clipboard")
    js("document.getElementById('replace').click()")
    pump(2.5)
    notes = json.loads(log.read_text()).get("notes", "")
    check("selection: Replace puts it in the window and restores the clipboard",
          notes.startswith("अनुवाद: Please send") and QApplication.clipboard().text() == "my clipboard", repr(notes[:30]))
    QApplication.clipboard().setText(before)
finally:
    form.terminate()

# Nothing selected: copied text is offered, and typing still asks Kris
kris.window.show()
kris.show("")
pump(0.8)
rows = js("document.getElementById('list').innerText") or ""
check("no selection: copied text can be translated instead", "Translate copied text" in rows and not js("!!document.querySelector('.quote')"))

# The real key listener: press and release reach Kris, and keys that Kris itself types are ignored
from pynput import keyboard

class Probe:
    settings = settings
    seen = []

    def send(self, event):
        self.seen.append(event["type"])

listener = main.hotkeys(Probe())
combo = [keyboard.Key.ctrl, keyboard.Key.alt, keyboard.KeyCode.from_char("k")]
for injected in (True, False):
    for key in combo:
        listener.on_press(key, injected)
    for key in reversed(combo):
        listener.on_release(key, injected)
    if injected:
        ignored = not Probe.seen
listener.stop()
check("listener: reports press and release, ignores injected keys", ignored and Probe.seen == ["chord_down", "chord_up"], str(Probe.seen))

# Working modes
kris.window.show()
kris.show("")
pump(0.8)
js("document.querySelector('[data-work=background]').click()")
pump(0.8)
check("modes: the choice on the Ask screen is saved", settings["work_mode"] == "background")

class Notes(Tray):
    messages = []

kris.tray = Notes()
kris.platform.target = 0
events.clear()
user32.GetForegroundWindow.restype = ctypes.c_void_p
before = user32.GetForegroundWindow()
kris.provider = lambda: Script(slow(("get_screen", {}), 1.0), slow(("finish", {"summary": "Background done."}), 1.0))
js("window.kris.show('home');window.kris.start('quiet task')")
pump(1.8)
area = kris.window.screen().availableGeometry()
corner = kris.window.x() + kris.window.width() >= area.right() - 40 and kris.window.y() + kris.window.height() >= area.bottom() - 40
sub = js("document.getElementById('pillsub').innerText") or ""
kris.window.grab().save(str(shots / "ui_background.png"))
check("background: no pointer, progress in the corner", not kris.pointer.isVisible() and corner and "quiet task" in sub, f"corner={corner} sub={sub!r}")
done = until("done")
pump(0.5)
check("background: you are told when it finishes", bool(done) and Notes.messages == ["Background done."], str(Notes.messages))

events.clear()
Notes.messages.clear()
(folder / "quiet.txt").write_text("q")
begin(Script(("move_files", {"moves": [{"from": "downloads/quiet.txt", "to": "downloads/z/quiet.txt"}]})))
until("approval")
pump(0.5)
area = kris.window.screen().availableGeometry()
check("background: an approval notifies you and waits in the corner",
      any("Move or rename" in m for m in Notes.messages) and kris.window.width() > 500 and kris.window.x() + kris.window.width() >= area.right() - 40)
js("document.getElementById('no').click()")
until("done")
settings.update({"work_mode": "watch"})
events.clear()
kris.provider = lambda: Script(slow(("get_screen", {}), 1.5), ("finish", {"summary": "ok"}))
js("window.kris.show('home');window.kris.start('watched task')")
pump(0.8)
check("watch: the pointer is shown", kris.pointer.isVisible())
until("done")
settings.update({"work_mode": "auto"})

print(f"\n{sum(results.values())}/{len(results)} passed")
sys.exit(0 if all(results.values()) else 1)
