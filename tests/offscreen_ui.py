"""The real interface and bridge with Qt drawing off-screen: no window appears and your keyboard is never taken.

    python -m tests.offscreen_ui [screenshot-folder]

A pretend computer and a scripted model, so it uses no credit and touches nothing.
"""
import contextlib
import json
import os
import pathlib
import sys
import tempfile
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-off-"))
os.environ["KRIS_HOME"] = str(work / "data")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --log-level=3")

from PySide6.QtWidgets import QApplication

from app import documents, local, main, routines, voice
from app.config import Settings
from app.platforms.base import Element, Platform, Snapshot

shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else work
results = {}

def check(name, ok, detail=""):
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

class Pretend(Platform):
    def __init__(self):
        self.did = []

    def snapshot(self):
        return Snapshot("Practice", [Element(1, "textbox", "Name", "", False, (230, 200, 400, 30), object()),
                                     Element(2, "button", "Save", "", False, (230, 250, 120, 30), object())])

    def thread(self):
        return contextlib.nullcontext()

    def window_title(self): return "Practice"
    def window_rect(self): return (200, 150, 700, 450)
    def bring_to_front(self): pass
    def selected_text(self): return ""
    def click(self, element): self.did.append(("click", element.name))
    def type_text(self, element, text): self.did.append(("type", text))
    def press_keys(self, keys): self.did.append(("keys", keys))
    def open_app(self, name): self.did.append(("open", name))

class Script:
    def __init__(self, *steps, delay=0.3):
        self.steps, self.asked, self.delay = list(steps), 0, delay

    def chat(self, messages, tools):
        self.asked += 1
        time.sleep(self.delay)
        name, args = self.steps.pop(0) if self.steps else ("finish", {"summary": "Done."})
        return local.Local._call(name, args)

    def plan(self, task, screen, rule=""):
        self.planned = (task, screen)
        return "1. Type the name in Name.\n2. Press Save."

app = QApplication(sys.argv[:1])
settings = Settings()
settings.update({"speak": False, "signed_in": "key", "history": False})
kris = main.build(app, settings)
kris.sarvam_key = lambda: "test-key"
kris.platform = Pretend()
kris.window.show()
events = []
kris.internal.connect(lambda event: events.append(event))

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

def until(condition, limit=20):
    end = time.time() + limit
    while time.time() < end:
        pump(0.05)
        if condition():
            return True
    return False

def done():
    return next((e for e in events if e["type"] == "done"), None)

def start(script, task, how="do"):
    kris.provider = lambda: script
    events.clear()
    kris.platform.did.clear()
    js("window.kris.show('home')")
    pump(0.3)
    js(f"document.querySelector('[data-how={how}]').click()")
    js(f"window.kris.start({json.dumps(task)})")
    return script

check("interface loads", until(lambda: js("window.krisReady")))
check("ask screen: both choices are there",
      js("[...document.querySelectorAll('[data-how]')].map(b=>b.textContent).join()") == "Do it,Show me,Preview,Ask"
      and js("document.querySelectorAll('[data-work]').length") == 3)
pump(1.5)
kris.window.grab().save(str(shots / "off_home.png"))
js("document.querySelector('[data-how=preview]').click()")
check("preview: the work modes step aside", js("document.getElementById('workgrp').hidden") is True)

# Preview
script = start(Script(), "fill the form and save", "preview")
until(lambda: js("!!document.getElementById('doit')"))
plan = js("document.getElementById('answer').innerText") or ""
pump(1.5)
kris.window.grab().save(str(shots / "off_preview.png"))
check("preview: shows a plan and touches nothing", "Press Save" in plan and not kris.platform.did and script.asked == 0, plan[:40])
kris.provider = lambda: Script(("get_screen", {}), ("click", {"element_id": 2}))
events.clear()
js("document.getElementById('doit').click()")
until(done)
check("preview: Do it then does the task", kris.platform.did == [("click", "Save")], str(kris.platform.did))

# Local command
script = start(Script(), "calculator kholo")
until(done)
check("local command: done without asking the model",
      script.asked == 0 and kris.platform.did == [("open", "calculator")] and done()["summary"] == "Maine Calculator khol diya.",
      f"model asked {script.asked} times, {done() and done()['summary']}")

# Screen effects
start(Script(("get_screen", {}), ("click", {"element_id": 2}), delay=0.8), "press save for me")
check("glow: on while Kris works", until(kris.aura.isVisible, 3))
check("scan: lights up what was found", until(lambda: len(kris.scanner.found) == 2, 6), f"{len(kris.scanner.found)} found")
until(done)
check("glow: goes when the task ends", until(lambda: not kris.aura.isVisible(), 5))

# Guide
start(Script(("get_screen", {}), ("click", {"element_id": 2}), ("finish", {"summary": "You saved it."})), "save this", "guide")
until(lambda: js("!document.getElementById('pillnext').hidden"))
pump(0.8)
says = js("document.getElementById('pilltext').innerText") or ""
kris.window.grab().save(str(shots / "off_guide.png"))
check("guide: says what to do and waits", "Click “Save”" in says and "your turn" in says and not done() and not kris.platform.did, says)
check("guide: the pointer points and the lock stays", kris.pointer.isVisible() and kris.pointer.mood == "point" and kris.frame.held)
js("document.getElementById('pillnext').click()")
until(done)
check("guide: Next moves on, and Kris itself clicked nothing", done() and done()["status"] == "done" and not kris.platform.did)

# Glow switched off
js("window.kris.show('home')")
settings.update({"glow": False})
until(lambda: not kris.aura.isVisible(), 5)       # let the last task's glow fade first
start(Script(("get_screen", {}), delay=0.8), "look at this")
check("glow: stays off when switched off", not until(kris.aura.isVisible, 1.5))
until(done)

# Talking: a pretend microphone and silent speech, the rest is real
class Mic:
    def __init__(self): self.on = False
    def start(self, device=""): self.on = True
    def stop(self):
        self.on = False
        return voice.wav(bytes([0, 40]) * 16000), 1.0

def speak_into_it():
    for level in [0.005] * 3 + [0.5] * 8 + [0.005] * 20:
        if not kris.recorder.on:
            break
        kris.send({"type": "level", "value": level})
        pump(0.02)

kris.recorder = Mic()
said, words = [], ["press save", "what is this error?", "stop"]
voice.speak = lambda key, text, **options: said.append(text) or len(text)
voice.transcribe = lambda key, audio, **options: (words.pop(0), "en-IN")

class Talker(Script):
    vision_model = ""

    def answer(self, question, screen, rule=""):
        return "It says the disk is full."

talker = Talker(("get_screen", {}), ("click", {"element_id": 2}), ("finish", {"summary": "Saved it."}))
kris.provider = lambda: talker
js("window.kris.show('home'); document.querySelector('[data-how=do]').click()")
events.clear()
kris.platform.did.clear()
js("document.getElementById('talk').click()")
check("talk: the microphone opens and the pill says so", until(lambda: kris.recorder.on, 3) and "Listening" in (js("document.getElementById('pilltext').innerText") or ""))
check("talk: a stop button shows while it listens", js("getComputedStyle(document.querySelector('#pill .tool.stop')).display") != "none")
kris.window.grab().save(str(shots / "off_talk.png"))
speak_into_it()
until(lambda: "Saved it." in said, 15)
check("talk: does the task and says the result aloud", kris.platform.did == [("click", "Save")] and "Saved it." in said, str((kris.platform.did, said)))
check("talk: then listens again", until(lambda: kris.recorder.on, 5))
speak_into_it()
check("talk: a question about the screen is answered aloud", until(lambda: any("disk is full" in s for s in said), 10), str(said))
check("talk: and listens once more", until(lambda: kris.recorder.on, 5))
speak_into_it()
check("talk: saying stop ends it", until(lambda: not kris.talk.on and not kris.recorder.on, 8) and "Okay." in said, str(said))

# a question is asked aloud and answered aloud
words.append("Ravi")
said.clear()
asker = Script(("ask_user", {"question": "What name should I use?"}), ("finish", {"summary": "Used it."}))
kris.provider = lambda: asker
events.clear()
js("window.kris.show('home'); window.kris.start('fill the name', true)")
check("voice task: the question is spoken and the microphone opens", until(lambda: kris.recorder.on, 10) and "What name should I use?" in said, str(said))
speak_into_it()
check("voice task: the spoken answer reaches Kris", until(done, 10) and done()["status"] == "done", str(done()))

# an approval is never given by voice
risky = Script(("get_screen", {}), ("click", {"element_id": 1}), delay=0.2)
kris.platform.snapshot = lambda: Snapshot("Practice", [Element(1, "button", "Delete all", "", False, (230, 250, 120, 30), object())])
kris.provider = lambda: risky
events.clear()
js("window.kris.show('home'); window.kris.start('tidy up', true)")
until(lambda: any(e["type"] == "approval" for e in events), 10)
pump(1.0)
check("approval: the microphone stays off", not kris.recorder.on)
js("document.getElementById('no')?.click()")
until(done, 10)

# A document: the picker and Sarvam are stood in for, the flow and the typing are real
paper = work / "resume.pdf"
paper.write_bytes(b"%PDF practice")
kris.choose_file = lambda: str(paper)
documents.read = lambda key, path: ("Meera Example lives in Pune.", 1)

class Reader(Script):
    def about(self, question, name, document, rule=""):
        return "It is Meera's resume."

    def form(self, fields, document):
        return {1: "Meera Example"}

kris.platform.snapshot = lambda: Snapshot("Practice", [Element(1, "textbox", "Name", "", False, (230, 200, 400, 30), object()),
                                                       Element(2, "textbox", "Password", "", True, (230, 240, 400, 30), object()),
                                                       Element(3, "button", "Submit", "", False, (230, 290, 120, 30), object())])
kris.provider = lambda: Reader()
kris.settings.update({"speak": False})
events.clear()
kris.platform.did.clear()
js("window.kris.show('home')")
pump(0.3)
js("[...document.querySelectorAll('#list .item')].find(b=>b.textContent.includes('Read a document')).click()")
check("document: says it will be sent before sending", until(lambda: "Send this file to Sarvam" in (js("document.getElementById('view').innerText") or ""), 8)
      and not any(e["type"] == "document" for e in events))
js("document.getElementById('yes').click()")
check("document: read after you agree", until(lambda: js("!!document.getElementById('sum')"), 10))
js("document.getElementById('sum').click()")
check("document: summarised", until(lambda: "resume" in (js("document.querySelector('.answer')?.innerText") or ""), 10))
js("document.getElementById('fillit').click()")
check("form: shows each value before filling", until(lambda: js("!!document.getElementById('go')"), 10) and not kris.platform.did
      and js("document.querySelector('[data-val]').value") == "Meera Example")
kris.window.grab().save(str(shots / "off_fill.png"))
js("document.getElementById('go').click()")
check("form: fills the ticked box and never submits", until(lambda: "I filled: Name" in (js("document.querySelector('.answer')?.innerText") or ""), 10)
      and kris.platform.did == [("type", "Meera Example")], str(kris.platform.did))

# Routines and schedules
import datetime
kris.platform.released = False
kris.platform.release_target = lambda: setattr(kris.platform, "released", True)
kris.provider = lambda: Script()
events.clear()
js("window.kris.show('home'); window.kris.start('remind me to stretch in 10 minutes')")
check("schedule: asks before saving", until(lambda: js("!!document.getElementById('yes')"), 8) and not kris.routines.schedules.all())
js("document.getElementById('yes').click()")
check("schedule: saved and listed", until(lambda: "stretch" in (js("document.getElementById('view').innerText") or ""), 8)
      and len(kris.routines.schedules.all()) == 1)
kris.tick(datetime.datetime.now() + datetime.timedelta(minutes=11))
check("reminder: you are told when it is due", any(e["type"] == "notice" and "stretch" in e["text"] for e in events), str(events[-3:]))

kris.routines.save("start my day", "open calculator")
kris.platform.did.clear()
events.clear()
js("window.kris.show('home'); window.kris.start('start my day')")
check("routine: runs by its name", until(done, 10) and kris.platform.did == [("open", "calculator")], str(kris.platform.did))
js("window.kris.show('routines')")
pump(0.8)
kris.window.grab().save(str(shots / "off_routines.png"))

kris.routines.add(routines.parse("open notepad every day at 9am"))
kris.platform.did.clear()
events.clear()
kris.tick(datetime.datetime.fromtimestamp(kris.routines.schedules.all()[-1]["at"] + 30))
check("scheduled task: starts from no window and runs", until(done, 10) and kris.platform.released and kris.platform.did == [("open", "notepad")]
      and kris.agent.approval_wait == 1800, str(kris.platform.did))

# Clones: several tasks at once, each with its own pretend computer
class ByTask:
    """A scripted model that behaves according to the task it is given."""
    vision_model = ""

    def __init__(self):
        self.turn = 0

    def chat(self, messages, tools):
        task, self.turn = messages[1]["content"], self.turn + 1
        time.sleep(0.25)
        if "slow" in task and self.turn < 30:
            return local.Local._call("get_screen", {})
        if "risky" in task and self.turn == 1:
            return local.Local._call("get_screen", {})
        if "risky" in task and self.turn == 2:
            return local.Local._call("click", {"element_id": 1})
        return local.Local._call("finish", {"summary": f"Finished {task}."})

computers = []
def computer():
    made = Pretend()
    made.snapshot = lambda: Snapshot("Practice", [Element(1, "button", "Delete all", "", False, (230, 250, 120, 30), object())])
    computers.append(made)
    return made

kris.crew.platform = computer
kris.provider = lambda: ByTask()
kris.platform.snapshot = lambda: Snapshot("Practice", [Element(1, "button", "Save", "", False, (230, 250, 120, 30), object())])
kris.platform.did.clear()
events.clear()
js("window.kris.show('home'); window.kris.start('slow first task')")
until(lambda: kris.busy, 5)
js("document.getElementById('more').click()")
pump(0.3)
check("clones: you can ask for more while one runs", "1 task running" in (js("document.getElementById('view').innerText") or ""))
js("window.kris.start('risky second task')")
born = kris.crew.jobs[0]
check("clones: it comes out of Kris's feather", until(lambda: born.pointer.splitting() > 0, 3) and born.burst.isVisible()
      and born.pointer.isVisible())
check("clones: the split ends and the burst is gone", until(lambda: not born.pointer.splitting() and not born.burst.isVisible(), 4))
check("clones: the board opens", until(lambda: js("!!document.getElementById('addform')"), 8))
check("clones: approval says which clone and what", until(lambda: js("!!document.getElementById('byes')"), 10)
      and "Clone 1" in js("document.querySelector('.ask-card').innerText") and "Delete all" in js("document.querySelector('.ask-card').innerText"))
kris.window.grab().save(str(shots / "off_board.png"))
check("clones: nothing is done before you approve", not computers[0].did)
js("document.getElementById('addtask').value='half typed'; document.getElementById('byes').dataset.same='1'")
pump(1.5)                                          # the first task keeps updating the board meanwhile
check("clones: updates keep your typing and the same Approve button",
      js("document.getElementById('addtask').value") == "half typed" and js("document.getElementById('byes').dataset.same") == "1")
js("document.getElementById('addtask').value=''")
for name in ("third", "fourth", "fifth"):
    js(f"document.getElementById('addtask').value='slow {name} task'; document.getElementById('addform').requestSubmit()")
    pump(0.3)
state = kris.crew.state()
check("clones: three at once and the rest wait", len(kris.crew.running()) == 2 and len(state["queued"]) == 2 and kris.busy, str((len(kris.crew.running()), state["queued"])))
js("document.getElementById('byes').click()")
check("clones: approving acts in that clone only", until(lambda: computers[0].did == [("click", "Delete all")], 8) and not kris.platform.did, str(computers[0].did))
check("clones: a queued task starts when one finishes", until(lambda: len(kris.crew.state()["queued"]) == 1, 10))
pump(0.6)
kris.window.grab().save(str(shots / "off_board2.png"))
js("document.getElementById('stopall').click()")
check("clones: stop all stops every task and empties the queue", until(lambda: not kris.busy and not kris.crew.running() and not kris.crew.queue, 10),
      str(kris.crew.state()))
js("document.getElementById('clearb')?.click()")
check("clones: finished ones can be cleared", until(lambda: not kris.crew.in_use(), 5))

# The phone: the real page in a second off-screen browser at phone size, talking to the real server over TLS
from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

check("phone: off until switched on", kris.remote.server is None and not settings["remote"]["on"])
check("phone: starts on this computer", kris.remote.start(0, "127.0.0.1") == "")
phone = QWebEngineView()
profile = QWebEngineProfile(phone)                        # its own cookies, kept nowhere
page = QWebEnginePage(profile, phone)
page.certificateError.connect(lambda error: error.acceptCertificate())      # as you would after checking the fingerprint
phone.setPage(page)
phone.resize(390, 780)
phone.show()
phone.load(QUrl(kris.remote.address + "/"))

def tap(code):
    box = []
    page.runJavaScript(code, 0, box.append)
    until(lambda: box, 5)
    return box[0] if box else None

check("phone: asks to be paired", until(lambda: tap("!!document.getElementById('pair') && !document.getElementById('pair').hidden"), 10))
code = kris.remote.phones.new_code()
tap(f"document.getElementById('code').value='{code}'; document.getElementById('pair').requestSubmit()")
check("phone: pairs with the code", until(lambda: tap("!document.getElementById('app').hidden"), 10))

kris.crew.clear()
kris.provider = lambda: ByTask()
kris.platform.snapshot = lambda: Snapshot("Practice", [Element(1, "button", "Delete all", "", False, (230, 250, 120, 30), object())])
kris.platform.did.clear()
computers.clear()
events.clear()
js("window.kris.show('home')")
tap("document.getElementById('task').value='slow from my phone'; document.getElementById('add').requestSubmit()")
check("phone: a task starts on the computer", until(lambda: kris.busy and kris.agent.approval_wait == 300, 10))
tap("document.getElementById('task').value='risky from my phone'; document.getElementById('add').requestSubmit()")
check("phone: a second one goes to a clone", until(lambda: len(kris.crew.running()) == 1, 10))
check("phone: the approval shows, naming the clone", until(lambda: "Delete all" in (tap("document.getElementById('jobs').innerText") or "")
      and "Clone" in tap("document.querySelector('.job.waiting')?.innerText || ''"), 12))
pump(0.5)
phone.grab().save(str(shots / "off_phone.png"))
tap("[...document.querySelectorAll('.ask button')].find(b=>b.textContent==='Approve').click()")
check("phone: approving acts on the computer", until(lambda: computers and computers[0].did == [("click", "Delete all")], 10))
tap("document.querySelector('.job.working button.danger').click()")
check("phone: stop from the phone stops the task", until(lambda: not kris.busy and done(), 10) and done()["status"] == "stopped", str(done()))
number = kris.remote.phones.all()[0]["id"]
kris.remote.phones.remove(number)
check("phone: a removed phone is shut out", until(lambda: tap("!document.getElementById('pair').hidden"), 10))
kris.do_stop_all({})
kris.remote.stop()

# Terminal commands: off until switched on, approved on the computer
from app import commands
commands.elevated = lambda: False
practice = (work / "project").resolve()
practice.mkdir()
(practice / "count.py").write_text("print(6 * 7)", encoding="utf-8")
kris.files.roots = {"documents": practice}
settings.update({"terminal": False, "terminal_folder": str(practice), "glow": False})
runs = lambda: Script(("run_command", {"command": "python count.py"}), ("finish", {"summary": "Ran it."}), delay=0.2)

events.clear()
kris.provider = runs
js("window.kris.show('home'); window.kris.start('run count.py')")
until(done, 10)
check("commands: refused while switched off", any(e["type"] == "step" and e["state"] == "refused" for e in events)
      and not any(e["type"] == "output" for e in events))
js("window.kris.show('settings')")
pump(0.6)
js("document.querySelector('[data-sw=terminal]').click()")
check("commands: switching it on shows the folder and the warning", until(lambda: "An approved script can do" in (js("document.getElementById('view').innerText") or ""), 8)
      and settings["terminal"])
js("document.querySelector('main').scrollTop=9999")
pump(0.5)
kris.window.grab().save(str(shots / "off_terminal.png"))

events.clear()
kris.provider = runs
js("window.kris.show('home'); window.kris.start('run count.py')")
check("commands: the card shows the exact command and where", until(lambda: js("!!document.getElementById('yes')"), 8)
      and "python count.py" in js("document.querySelector('.ask-card').innerText") and "project" in js("document.querySelector('.ask-card').innerText"))
reply = kris.from_phone("reply", {"job": 0, "id": kris.asking_card(), "value": True})
check("commands: a phone cannot approve one", reply["ok"] is False and not any(e["type"] == "output" for e in events), str(reply))
js("document.getElementById('yes').click()")
check("commands: runs after you approve and shows what it printed", until(done, 15)
      and "42" in (js("document.querySelector('.output')?.innerText") or ""), js("document.querySelector('.output')?.innerText"))
settings.update({"terminal": False})

# Singing: the song is made for us and nothing is heard
import numpy
from app import sing
played = []
kris.play = lambda audio, rate: played.append(len(audio) / rate)
sing.make = lambda provider, key, task, rule="", **kw: (["Clouds are grey", "Rain will stay"], numpy.zeros(int(sing.RATE * 2.5), dtype=numpy.int16), [0.2, 1.2])
kris.platform.did.clear()
events.clear()
js("window.kris.show('home'); window.kris.start('sing a song about rain')")
check("song: the words show and it plays, touching nothing", until(lambda: "Rain will stay" in (js("document.getElementById('view').innerText") or ""), 8)
      and played == [2.5] and not kris.platform.did)
check("song: the line being sung is lit", until(lambda: js("document.querySelector('.lyrics p.now')?.textContent") == "Rain will stay", 6))
kris.window.grab().save(str(shots / "off_song.png"))
check("song: ends by itself", until(lambda: js("!!document.getElementById('again')"), 8) and not kris.singing)
js("document.getElementById('again').click()")
until(lambda: js("!!document.getElementById('hush')"), 5)
js("document.getElementById('hush').click()")
check("song: Stop stops it", until(lambda: not kris.singing and js("!!document.getElementById('again')"), 5))

pump(1.5)                                       # let any background thread finish before the app goes
print(f"\n{sum(results.values())}/{len(results)} passed")
sys.exit(0 if all(results.values()) else 1)
