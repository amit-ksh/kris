"""The desktop shell: window, tray, hotkeys, highlight overlay and the bridge to the interface."""
import hashlib
import json
import pathlib
import sys
import threading
import time

from PySide6.QtCore import QEvent, QLockFile, QMimeData, QObject, QPoint, QRect, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QCursor, QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

from . import cursor, demo, feather, hotkeys as keyboard_chords, local, safety, secrets, sing, translate, voice
from .agent import Agent
from .commands import Shell, bad_folder
from .config import Settings, data_dir
from .crew import ANOTHER, Crew
from .dictate import Dictation
from .documents import Documents, FILL_REQUEST
from .history import History
from .platforms import base
from .platforms.files import Files
from .providers import Provider, ProviderError
from .remote import Remote
from .routines import Routines, describe as describe_schedule, parse as parse_schedule
from .talk import Talk
from .usage import LimitReached, Usage

UI = pathlib.Path(__file__).parent / "ui"
KEYS_URL = "https://indus.sarvam.ai/key-management"
FULL, PILL = (620, 560), (372, 68)
MOODS = {"get_screen": "read", "look_at_screen": "read", "list_files": "read", "read_selection": "read", "open_app": "open",
         "type_text": "type", "scroll": "scroll", "press_keys": "keys", "draw": "type", "open_website": "open", "run_command": "keys",
         "play_video": "open", "control": "keys", "open_file": "open", "move_files": "files", "delete_files": "files", "ask_user": "ask"}
HOLD_MS = 350            # longer than this and the shortcut means "listen", not "show"

class Page(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main_frame):
        return url.scheme() in ("file", "qrc")

    def javaScriptConsoleMessage(self, level, message, line, source):
        print(f"ui: {message} ({line})", file=sys.stderr)

class Window(QWebEngineView):
    def __init__(self, bridge):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Kris")
        page = Page(self)
        page.setBackgroundColor(Qt.GlobalColor.transparent)
        self.setPage(page)
        channel = QWebChannel(page)
        channel.registerObject("kris", bridge)
        page.setWebChannel(channel)
        self.bridge = bridge
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.resize(*FULL)
        self.centre()
        self.load(QUrl.fromLocalFile(str(UI / "index.html")))

    def centre(self):
        self.move(cursor.beside((self.width(), self.height()), QCursor.pos()))

    def hideEvent(self, event):
        self.bridge.cancel_mic()      # a hidden Kris is never listening
        super().hideEvent(event)

    def closeEvent(self, event):
        event.ignore()
        self.hide()

class Kris(QObject):
    """The bridge. The interface calls `call`; everything going back is an `event`."""
    event = Signal(str)
    internal = Signal(object)

    def __init__(self, app=None, settings=None):
        super().__init__()
        self.app = app
        self.settings = settings or Settings()
        self.usage = Usage(self.settings)
        self.history = History()
        self.platform = base.current()
        self.files = Files()
        self.agent = None
        self.busy = False
        self.listening = False
        self.height = FULL[1]
        self.window = self.pointer = self.frame = self.scanner = self.aura = self.tray = None
        self.target_box = QRect()                 # what the pointer is on, so nothing of ours covers it
        self.background = False                   # working behind your own window
        self.guiding = False                      # pointing things out instead of doing them
        self.last = None                          # (when, record) of the previous task, in memory only
        self.turns = []                           # the last few exchanges of a spoken conversation
        self.spoken = False                       # the running task was asked for by voice
        self.asking = None                        # the question on screen, if any
        self.full_position = None
        self.recorder = voice.Recorder(on_level=lambda v: self.send({"type": "level", "value": v}))
        self.internal.connect(self._on_main)
        self.selection, self.result, self.job = "", ("", "", ""), 0
        self.holding = False
        self.hold_timer = QTimer()
        self.hold_timer.setSingleShot(True)
        self.hold_timer.timeout.connect(lambda: self.hold_start())
        self.hold_limit = QTimer()
        self.hold_limit.setSingleShot(True)
        self.hold_limit.timeout.connect(lambda: self.hold_end())
        self.dictation = Dictation(self)
        self.talk = Talk(self)
        self.documents = Documents(self)
        self.routines = Routines()
        self.offered = None                       # a schedule waiting for your yes
        self.crew = Crew(self)                    # clones and the queue
        self.user_window = 0                      # the last window you were in
        self.remote = Remote(self)                # the phone
        self.board_open = False
        self.phone_task = ""                      # a task just sent from the phone
        self.song = 0                             # which song is wanted; anything older is dropped
        self.singing = False
        self.play = self._play                    # tests replace this so nothing is heard

    # ----- helpers for voice -----
    def is_open(self) -> bool:
        """Is the full window on screen (not just the pill)?"""
        return bool(self.window and self.window.isVisible() and self.window.width() != PILL[0])

    def island(self, text, listening=False, talking=False):
        self._island(text, listening, talking)

    def flash(self, text):
        """Say something briefly in the pill, without taking the keyboard."""
        was_open = self.is_open()
        if was_open:
            return self.send({"type": "notice", "text": text})
        self._island(text)
        QTimer.singleShot(3500, lambda: self.settle(False))

    def settle(self, was_open=False):
        """Put the pill away once nothing needs it."""
        if self.listening:
            return
        if self.busy:
            return self._island("Carrying on…")
        if was_open:
            return self._compact(False)
        self._dismiss()

    def ears(self, on, level=0.0):
        """The feather fans out while Kris listens in a conversation."""
        if not self.pointer:
            return
        if not on:
            return self.pointer.listen(-1)
        if not self.pointer.isVisible():
            self.target_box = QRect()
            self.pointer.appear(QCursor.pos())
        self.pointer.listen(level)

    def heard(self, text):
        """Words said in a conversation: the interface starts them like anything typed."""
        self.event.emit(json.dumps({"type": "heard", "text": text, "island": True, "talk": True}))

    def waiting_on(self, question) -> bool:
        return self.busy and self.asking == question

    def answer_by_voice(self, question, text):
        if not self.waiting_on(question):
            return
        self.event.emit(json.dumps({"type": "answered", "id": question}))
        self.do_reply({"id": question, "value": text})
        self.island(f"Got it: {text}")

    # ----- events -----
    def send(self, event: dict):
        """Safe to call from any thread."""
        self.internal.emit(event)

    def publish(self, event: dict):
        """To the interface only (already on the main thread)."""
        self.event.emit(json.dumps(event))

    def clone_needs(self, job, need):
        """A clone is waiting for you: bring the board up without taking the keyboard."""
        if self.tray:
            self.tray.showMessage(f"I need you ({job.name})", need[:200], self.tray.icon(), 8000)
        self._say(f"I need your OK for {job.name}. {need}")
        self._compact(False)
        if self.window and not self.window.isVisible():
            self._reveal()
        self.publish({"type": "show_board"})

    def clone_done(self, job):
        if self.tray and not (self.window and self.window.isVisible() and self.board_open):
            self.tray.showMessage(f"I finished ({job.name})", job.summary[:200], self.tray.icon(), 8000)

    def _on_main(self, event):
        kind = event["type"]
        if kind == "song_made":
            return self._song_made(event)
        if kind == "clone":
            return self.crew.handle(event["id"], event["event"])
        if kind == "remote":
            try:
                event["answer"].put_nowait(self.from_phone(event["action"], event["data"]))
            except Exception as error:
                print(f"phone {event['action']}: {type(error).__name__}: {error}", file=sys.stderr)
                event["answer"].put_nowait({"ok": False, "message": "That did not work."})
            return
        if kind == "clone_ended":
            return self.crew.next()
        if kind == "free":
            return self.crew.next()
        if kind in ("thinking", "step", "typing", "waiting", "approval", "question", "expired", "undo_available", "done"):
            self.crew.main_event(event)
        hidden = self.window is not None and not self.window.isVisible()       # before anything reveals it
        if kind in ("highlight", "reading") and self.pointer and event.get("rect"):
            mode = "watch" if self.guiding else self.settings["work_mode"]
            self.background = mode == "background" or (mode == "auto" and not self.platform.visible(event["rect"]))
            if self.background:                 # behind your own window: do not draw over your work
                self.pointer.stop_now()
                self.frame.stop_now()
                self.scanner.stop_now()
                self.target_box = QRect()
                if self.window and self.window.width() == PILL[0]:
                    self._place_pill()
                return
        if kind == "scan":                          # a look without a task, for Preview
            if self.scanner and event.get("rect"):
                self.scanner.around(cursor.logical(event["rect"]), "scan")
            return
        if kind == "seen":
            if self.scanner:
                self.scanner.show_found([cursor.logical(rect) for rect in event["rects"]])
            return
        if self.aura and self.aura.isVisible():       # the glow takes the colour of the moment
            if kind in ("approval", "question") or (kind == "waiting" and event["on"]):
                self.aura.feel(feather.TINTS["ask"])
            elif kind in ("thinking", "step", "guide", "waiting"):
                self.aura.feel()
            elif kind == "done":
                self.aura.finish(feather.TINTS["done" if event["status"] == "done" else "fail"])
        if kind == "guide":
            return self._show_step(event)
        if kind in ("thinking", "done") and self.frame:
            self.frame.release()
        if kind == "highlight":
            if self.pointer:
                self.target_box = cursor.logical(event["rect"])
                self.pointer.glide(self.target_box.center())
                self.frame.around(self.target_box)
            return
        if kind == "clicked":
            if self.pointer:
                self.pointer.click()
            return
        if kind == "reading":
            if self.pointer and event.get("rect"):
                window = cursor.logical(event["rect"])
                self.target_box = QRect()
                self.pointer.glide(QPoint(window.left() + window.width() // 2, window.top() + min(140, window.height() // 3)))
                self.scanner.around(window, "scan")
            return
        if kind == "level":
            if self.holding and self.pointer:
                self.pointer.listen(event["value"])
            self.talk.level(event["value"])
        if self.pointer and self.pointer.isVisible():
            if kind == "thinking":
                self.pointer.think(True)
            if kind == "step" and event["state"] == "now":
                self.pointer.think(False)
                self.pointer.feel(MOODS.get(event.get("tool"), "think"))
                if event.get("tool") == "open_app":
                    area = self.pointer.screen().availableGeometry()
                    self.target_box = QRect()
                    self.pointer.glide(QPoint(area.center().x(), area.bottom() - 90))
            if kind in ("approval", "question"):
                self.pointer.think(False)
                self.pointer.feel("ask")
            if kind == "waiting":
                self.pointer.feel("wait" if event["on"] else "think")
            if kind == "typing":
                self.pointer.feel("type")
            if kind == "done":
                self.pointer.think(False)
                self.pointer.feel("done" if event["status"] == "done" else "fail")
                self.pointer.leave(1.4)
        if kind == "step" and not (self.board_open and self.window and self.window.width() != PILL[0]):
            self._compact(True)                     # not while you are looking at the board
        if kind in ("approval", "question", "done"):
            self._compact(False, reveal=not (kind == "done" and hidden))     # hidden stays hidden
            if self.window and not self.window.isVisible() and kind != "done":
                self._reveal()
        if kind == "chord_down":
            context = self.read_context()           # before anything of ours takes the focus
            if context is not None:
                self.selection = context
            self.hold_timer.start(HOLD_MS)
            return
        if kind == "chord_up":
            if self.hold_timer.isActive():
                self.hold_timer.stop()
                self.tapped()
            elif self.holding:
                self.hold_end()
            return
        if kind == "stop_key":
            self.crew.stop_all()
            self.hold_timer.stop()
            if self.holding or self.dictation.active:
                self.cancel_mic()
                self._dismiss()
            return self.do_stop({})
        if kind == "dictate_down":
            return self.dictation.start()
        if kind == "dictate_up":
            return self.dictation.finish()
        if kind == "dictated":
            return self.dictation.done(event["error"])
        if kind == "talk_key":
            return self.talk.toggle()
        if kind == "talk_heard":
            return self.talk.heard(event)
        if kind == "said":
            return self.talk.said(event)
        if kind == "spoken":
            return self._spoken(event["text"], event.get("error", ""))
        if kind == "done" and self.tray and (hidden or self.background):
            self.tray.showMessage("Kris", event["summary"][:200], self.tray.icon(), 8000)
        need = event.get("title") or event.get("text") or ""
        if kind in ("approval", "question") and self.background and self.tray:
            self.tray.showMessage("I need you", need[:200], self.tray.icon(), 8000)
        if kind == "question":
            self.asking = event["id"]
        if kind == "question" and (self.talk.on or self.spoken) and self.sarvam_key():
            self.talk.say(need, then="answer", question=event["id"])     # asked aloud, answered aloud
        elif kind == "approval" and self.talk.on:
            self.talk.say(need + " Please click Approve or Cancel.")     # heard, but never approved by voice
        elif kind == "approval" and (self.spoken or self.background):
            self._say("I need your OK. " + need)
        elif kind == "question" and self.background:
            self._say("I need your answer. " + need)
        if kind == "done" and self.talk.on:
            if event["status"] == "stopped":
                self.talk.stop()
            else:
                self.talk.say(event["summary"], then="listen")
        if kind == "text_result" and self.talk.on:
            self.talk.say(event["text"], then="listen")
        self.event.emit(json.dumps(event))

    def _show_step(self, event):
        """Guide mode: the feather points, the pill says what to do, and the user does it."""
        self.background = False
        if self.pointer:
            if not self.pointer.isVisible():
                self.pointer.appear(QCursor.pos())
            if event.get("rect"):
                try:
                    self.platform.bring_to_front()          # they need to see it to click it
                except base.PlatformError:
                    pass
                self.target_box = cursor.logical(event["rect"])
                self.pointer.glide(QPoint(self.target_box.center().x(), self.target_box.bottom() - 3))
                self.frame.around(self.target_box, hold=True)
            else:
                area = self.pointer.screen().availableGeometry()
                self.target_box = QRect()
                self.pointer.glide(QPoint(area.center().x(), area.bottom() - 90))
            self.pointer.think(False)
            self.pointer.feel("point")
        self._compact(True)
        if not self.window.isVisible():
            self._reveal()
        self._place_pill()
        self.event.emit(json.dumps(event))
        self._say(event["text"])

    def do_preview(self, data):
        """The plan only: one question to the model, with no tools, so nothing is touched."""
        self._look(data, "preview", lambda provider, task, seen, rule:
                   provider.plan(task, seen.text() if seen else "No window is open.", rule))

    def do_ask(self, data):
        """A question about the window in front. No tools are offered, so nothing can happen."""
        def answer(provider, task, seen, rule):
            screen = seen.text() if seen else "No window is open."
            picture_needed = seen is not None and local.needs_picture(task, seen.elements)
            text = "" if picture_needed else provider.answer(task, screen, rule)
            if text and text.strip().strip(".").upper() != "LOOK":
                return text
            if seen is None or not (self.settings["vision"] and provider.vision_model):
                return text if text and text != "LOOK" else provider.answer(task, screen, rule)
            with self.platform.thread():
                picture = self.platform.screenshot([e.rect for e in seen.elements if e.password])
            return provider.see(picture, task + rule)

        self._look(data, "ask", answer)

    def _look(self, data, what, think):
        task = str(data.get("task", "")).strip()[:2000]
        self.job += 1
        job = self.job

        def reply(**values):
            if job == self.job:
                self.send({"type": "text_result", **values})

        if not task or self.busy:
            return
        if self.pointer and not self.talk.on:
            self.pointer.leave()
        self._compact(False)
        if self.window and not self.window.isVisible():
            self._reveal()
        if self.settings["signed_in"] == "demo":
            return reply(ok=False, text=f"{what.title()} needs a Sarvam key or your own agent.")

        def work():
            try:
                if self.settings["provider"] == "sarvam":
                    self.usage.check("requests", "tokens")
                provider = self.provider()
                if self.platform.window_title():
                    self.send({"type": "scan", "rect": self.platform.window_rect()})
                with self.platform.thread():
                    seen = self.platform.snapshot() if self.platform.window_title() else None
                    if seen:
                        self.send({"type": "seen", "rects": [e.rect for e in seen.elements if e.rect]})
                result = think(provider, task, seen, voice.reply_rule(task))
                self.result = ("", result, voice.language_of(task) if what == "ask" else "")
                reply(ok=True, text=result, replace=False, speak=what == "ask" and bool(self.sarvam_key()))
                if what == "ask" and not self.talk.on:
                    self._say(result, limit=600)
            except (ProviderError, LimitReached, base.PlatformError) as error:
                reply(ok=False, text=str(error))
            except Exception as error:
                reply(ok=False, text=f"Something went wrong: {type(error).__name__}")

        threading.Thread(target=work, daemon=True).start()

    def _say(self, text, limit=180):
        """A short spoken update, only if spoken replies are on."""
        key = self.sarvam_key()
        if not (key and self.settings["speak"]):
            return

        def work():
            try:
                self.usage.add(tts_chars=voice.speak(key, text, limit=limit))
            except Exception:
                pass                # an update that cannot be spoken is still on screen

        threading.Thread(target=work, daemon=True).start()

    def anchor(self) -> QPoint:
        if self.pointer and self.pointer.isVisible():
            return self.pointer.destination()
        return QCursor.pos()

    def _place_pill(self):
        if self.background:
            area = self.window.screen().availableGeometry()
            return self.window.move(area.right() - PILL[0] - 8, area.bottom() - PILL[1])
        busy_pointer = self.pointer and self.pointer.isVisible()
        self.window.move(cursor.beside(PILL, self.anchor(), self.target_box if busy_pointer else None))

    def _follow(self, tip):
        """The caption travels with the pointer."""
        if self.window and self.window.isVisible() and self.window.width() == PILL[0]:
            self.window.move(cursor.beside(PILL, tip, self.target_box if tip == self.pointer.destination() else None))

    def _reveal(self):
        """Put Kris on screen without taking the keyboard, so typing elsewhere carries on."""
        self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        with self.platform.without_focus(int(self.window.winId())):
            self.window.show()
        self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.window.raise_()

    def _compact(self, on, reveal=True):
        if not self.window or on == (self.window.width() == PILL[0]):
            return
        if on:
            self.event.emit(json.dumps({"type": "compact", "on": True}))
            self.window.resize(*PILL)
            self._place_pill()
        else:
            if self.background:
                area = self.window.screen().availableGeometry()
                where = QPoint(area.right() - FULL[0] - 8, area.bottom() - self.height - 8)
            else:
                where = cursor.beside((FULL[0], self.height), self.anchor(),
                                      self.target_box if self.pointer and self.pointer.isVisible() else None)
            self.window.resize(FULL[0], self.height)
            self.window.move(where)
            self.event.emit(json.dumps({"type": "compact", "on": False}))
            if reveal:
                self._reveal()

    def toggle(self):
        if not self.window:
            return
        if self.window.isVisible() and self.window.isActiveWindow():
            self.window.hide()
            return
        self.show()

    def tapped(self):
        """The shortcut was pressed and released quickly."""
        if self.talk.on or self.talk.ear:
            self.talk.stop()
        if self.busy and self.window and self.window.width() == PILL[0]:
            return self.do_correct({})
        if self.window and self.window.isVisible() and self.window.isActiveWindow():
            return self.window.hide()
        self.show(self.selection)

    def read_context(self):
        """Selected text in the window in front, or None if Kris itself is in front."""
        if self.busy:
            return None
        self.platform.remember_target()
        box = [None]

        def read():
            with self.platform.thread():
                box[0] = self.platform.selected_text()

        worker = threading.Thread(target=read, daemon=True)
        worker.start()
        worker.join(0.8)                    # a hung app must not freeze Kris
        return box[0]

    def hold_start(self):
        if self.talk.on or self.talk.ear:
            self.talk.stop()                        # holding the shortcut takes over from a conversation
        if self.holding or self.listening:
            return
        self.hush_song()                            # never record Kris's own singing
        key = self.sarvam_key()
        if not self.settings["signed_in"] or not key:
            self.show()
            return self.send({"type": "notice", "text": "Voice needs a Sarvam key. Sign in with one first."})
        try:
            self.recorder.start(self.settings["microphone"])
        except ProviderError as error:
            self.show()
            return self.send({"type": "notice", "text": str(error)})
        self.listening = self.holding = True
        if self.busy and self.agent:
            self.agent.pause()
        if self.pointer:
            if not self.busy:
                self.target_box = QRect()
            self.pointer.appear(QCursor.pos())
            self.pointer.listen(0.0)
        if self.aura and self.settings["glow"]:
            self.aura.start()
        self._island("Listening… release to " + ("correct" if self.busy else "run"), True)
        self.hold_limit.start(voice.MAX_SECONDS * 1000)

    def _island(self, text, listening=False, talking=False):
        """The small pill, shown without taking the keyboard from the window you are in."""
        if not self.window:
            return
        self._compact(True)
        if not self.window.isVisible():
            self._reveal()
        self.window.raise_()
        self.event.emit(json.dumps({"type": "island", "text": text, "listening": listening,
                                    "talking": talking or self.talk.on}))

    def _dismiss(self):
        """Put the island away again when there is nothing to do."""
        if self.busy and self.agent:
            self.agent.resume()
            return self._island("Carrying on…")
        if self.pointer:
            self.pointer.stop_now()
        if self.aura:
            self.aura.stop_now()
        if not self.window:
            return
        self.window.hide()
        if self.window.width() == PILL[0]:
            self.window.resize(FULL[0], self.height)
            self.event.emit(json.dumps({"type": "compact", "on": False}))

    def hold_end(self):
        if self.dictation.active:
            return self.dictation.finish()
        self.hold_limit.stop()
        if not self.holding:
            return
        self.holding = self.listening = False
        if self.pointer:
            self.pointer.listen(-1)
        audio, seconds = self.recorder.stop()
        if seconds < 0.4:
            return self._dismiss()
        if voice.is_silent(audio):
            return self._spoken("", "Your microphone recorded silence. Check it is not muted, or pick another one in Settings.")
        self._island("Turning speech into text…")
        key = self.sarvam_key()

        def work():
            try:
                text, _ = voice.transcribe(key, audio)
                self.usage.add(stt_seconds=seconds)
                self.send({"type": "spoken", "text": text})
            except ProviderError as error:
                self.send({"type": "spoken", "text": "", "error": str(error)})
            except Exception:
                self.send({"type": "spoken", "text": "", "error": "Could not reach speech-to-text."})

        threading.Thread(target=work, daemon=True).start()

    def _spoken(self, text, error=""):
        if error or not text:
            if self.pointer and not self.busy:
                self.pointer.leave()
                if self.aura:
                    self.aura.finish(after=0)
            self._compact(False)
            if self.window:
                self.window.show()
            if self.busy and self.agent:
                self.agent.resume()
            return self.event.emit(json.dumps({"type": "notice", "text": error or "I did not catch that. Try again."}))
        if self.busy and self.agent:
            another = ANOTHER.match(text)
            if another and self.crew.add(another[1]):
                self.agent.resume()
                return self._island(f"I gave that to a clone: {another[1]}")
            self.agent.note(text)
            return self._island(f"Got it: {text}")
        self._island(f"“{text}”")
        self.event.emit(json.dumps({"type": "heard", "text": text, "island": True}))

    def show(self, selection: str = ""):
        if not self.window:
            return
        if not self.busy:
            self.platform.remember_target()
        if not self.window.isVisible() and self.window.width() != PILL[0]:
            self.window.move(cursor.beside((FULL[0], self.height), QCursor.pos()))     # open where you are
        self.selection = selection
        self.event.emit(json.dumps({"type": "selection", "selection": self.preview(), "length": len(selection)}))
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.window.setFocus()
        self.event.emit(json.dumps({"type": "focus"}))

    def watch_target(self):
        self.user_window = self.platform.front_window() or self.user_window
        if not self.busy:
            before = self.platform.window_title()
            self.platform.remember_target()
            if self.platform.window_title() != before:
                self.event.emit(json.dumps({"type": "window", "title": self.platform.window_title()}))

    # ----- state -----
    def sarvam_key(self) -> str:
        mode = self.settings["signed_in"]
        if mode == "env":
            return secrets.env_key()
        if mode == "demo":
            return ""
        return secrets.get("sarvam") or (secrets.env_key() if mode == "custom" else "")

    def state(self) -> dict:
        key = self.sarvam_key()
        return {"signed_in": self.settings["signed_in"], "settings": self.settings.data, "usage": self.usage.today(),
                "env_key": bool(secrets.env_key()), "has_sarvam": bool(secrets.get("sarvam") or secrets.env_key()),
                "voice": bool(key), "window": self.platform.window_title(), "microphones": voice.microphones(),
                "selection": self.preview(), "languages": translate.LANGUAGES,
                "terminal_folder": str(self.shell().folder())}

    def preview(self) -> str:
        text = " ".join(self.selection.split())
        return text[:120] + ("…" if len(text) > 120 else "")

    def do_forget_selection(self, data):
        self.selection = ""

    def do_text(self, data):
        """Translate, explain or summarise the selected (or copied) text."""
        action = data.get("action")
        copied = data.get("source") == "clipboard"
        text = QGuiApplication.clipboard().text() if copied else self.selection
        language = data.get("language") or self.settings["translate_to"]
        self.job += 1
        job = self.job
        key = secrets.get("sarvam") or secrets.env_key() if self.settings["signed_in"] != "demo" else ""

        def reply(**values):
            if job == self.job:
                self.send({"type": "text_result", **values})

        def work():
            try:
                if action == "translate":
                    if not key:
                        raise ProviderError("Translation uses Sarvam. Sign in with a Sarvam key first.")
                    self.usage.check("requests")
                    result = translate.translate(key, text, language)
                    self.usage.add(requests=1, translate_chars=min(len(text), translate.MAX_TEXT))
                else:
                    instruction = {"explain": "Explain this simply, in the same language and script as the text.",
                                   "summarise": "Summarise this in a few short sentences, in the same language and script as the text."}[action]
                    result = self.provider().ask(instruction, text[:12000])
                self.result = ("" if copied else text, result, language if action == "translate" else "")
                reply(ok=True, text=result, replace=action == "translate" and not copied and len(text) <= translate.MAX_TEXT,
                      cut=action == "translate" and len(text) > translate.MAX_TEXT, speak=bool(key))
            except (ProviderError, LimitReached) as error:
                reply(ok=False, text=str(error))
            except Exception as error:
                reply(ok=False, text=f"Something went wrong: {type(error).__name__}")

        if not text.strip():
            return reply(ok=False, text="There is no copied text." if copied else "No text is selected.")
        threading.Thread(target=work, daemon=True).start()

    def do_copy(self, data):
        QGuiApplication.clipboard().setText(self.result[1])

    def do_speak(self, data):
        _, text, language = self.result
        key = secrets.get("sarvam") or secrets.env_key()

        def work():
            try:
                self.usage.add(tts_chars=voice.speak(key, text, language=language, limit=900))
            except Exception as error:
                self.send({"type": "notice", "text": f"Could not speak: {error}"})

        if text and key:
            threading.Thread(target=work, daemon=True).start()

    def do_replace(self, data):
        """Paste the translation over the text that is still selected. Your clipboard is put back."""
        original, result, _ = self.result
        if not original or not result:
            return
        verdict, reason = safety.check("type_text", {"text": result}, None, self.platform.window_title())
        if verdict == safety.REFUSE:
            return self.send({"type": "notice", "text": reason + " Use Copy instead."})
        if self.window:
            self.window.hide()
        try:
            self.platform.bring_to_front()
            if self.platform.selected_text() != original:
                raise base.PlatformError("The selection changed, so nothing was replaced. Use Copy instead.")
            clipboard = QGuiApplication.clipboard()
            saved = QMimeData()
            for kind in clipboard.mimeData().formats():
                saved.setData(kind, clipboard.mimeData().data(kind))
            clipboard.setText(result)
            self.platform.press_keys("cmd+v" if sys.platform == "darwin" else "ctrl+v")
            QTimer.singleShot(600, lambda: clipboard.setMimeData(saved))
            self.selection = ""
        except base.PlatformError as error:
            if self.window:
                self.window.show()
            self.send({"type": "notice", "text": str(error)})

    def provider(self) -> Provider:
        if self.settings["provider"] == "custom":
            c = self.settings["custom"]
            return Provider("custom", key=secrets.get("custom"), base_url=c["base_url"], model=c["model"], vision=c["vision"])
        key = self.sarvam_key()
        if not key:
            raise ProviderError("No Sarvam key found. Sign out and sign in again.")
        return Provider("sarvam", key=key, usage=self.usage)

    # ----- calls from the interface -----
    @Slot(str, str, result=str)
    def call(self, name, payload):
        handler = getattr(self, "do_" + name, None)
        try:
            result = handler(json.loads(payload or "{}")) if handler else None
        except Exception as error:
            print(f"{name}: {type(error).__name__}: {error}", file=sys.stderr)
            self.send({"type": "notice", "text": f"Something went wrong: {error}"})
            result = None
        return json.dumps(result)

    def do_resize(self, data):
        """The interface says how tall it is."""
        self.height = max(120, min(620, int(data.get("h") or FULL[1])))
        if self.window and self.window.width() != PILL[0]:
            self.window.resize(FULL[0], self.height)
            area = self.window.screen().availableGeometry()
            overflow = self.window.geometry().bottom() - area.bottom()
            if overflow > 0:
                self.window.move(self.window.x(), max(area.top(), self.window.y() - overflow))

    def do_state(self, data):
        return self.state()

    def do_signin(self, data):
        threading.Thread(target=self._signin, args=(data,), daemon=True).start()

    def _signin(self, data):
        mode = data.get("mode")
        try:
            if mode == "demo":
                self.settings.update({"signed_in": "demo", "provider": "sarvam"})
            elif mode in ("key", "env"):
                key = data.get("key", "") if mode == "key" else secrets.env_key()
                Provider("sarvam", key=key).verify()
                if mode == "key":
                    secrets.put("sarvam", key)
                self.settings.update({"signed_in": mode, "provider": "sarvam"})
            elif mode == "custom":
                if not data.get("model"):
                    raise ProviderError("Give the model name.")
                agent = Provider("custom", key=data.get("key", ""), base_url=data.get("base_url", ""), model=data["model"])
                agent.verify()
                if data.get("key"):
                    secrets.put("custom", data["key"])
                else:
                    secrets.forget("custom")
                self.settings.update({"signed_in": "custom", "provider": "custom",
                                      "custom": {"base_url": agent.url, "model": agent.model, "vision": bool(data.get("vision"))}})
            else:
                raise ProviderError("Unknown sign-in method.")
            self.send({"type": "signin", "ok": True, "state": self.state()})
        except ProviderError as error:
            self.send({"type": "signin", "ok": False, "error": str(error)})
        except Exception as error:
            self.send({"type": "signin", "ok": False, "error": f"Could not save the key: {error}"})

    def do_use_sarvam(self, data):
        self.settings.update({"provider": "sarvam", "signed_in": "key" if secrets.get("sarvam") else "env"})
        return self.state()

    def do_signout(self, data):
        self.crew.stop_all()
        self.do_stop({})
        self.last, self.turns, self.offered = None, [], None
        self.documents.forget()
        secrets.forget("sarvam")
        secrets.forget("custom")
        self.settings.update({"signed_in": "", "provider": "sarvam"})
        return self.state()

    def do_settings(self, data):
        allowed = {"speak", "ask_moves", "vision", "history", "theme", "limits", "microphone", "translate_to", "work_mode", "glow", "terminal"}
        self.settings.update({k: v for k, v in data.get("values", {}).items() if k in allowed})
        return self.state()

    # ----- the phone -----
    def from_phone(self, action, data):
        """A paired phone asks for something. The same rules apply as at the computer."""
        number = data.get("job")
        if action == "state":
            return self.crew.state(everything=True)
        if action == "task":
            if self.settings["signed_in"] in ("", "demo"):
                return {"ok": False, "message": "Sign in on your computer first."}
            result = self.do_add_task({"task": data.get("task", ""), "phone": True})
            return {**result, "message": "Confirm the schedule on your computer." if result.get("offered")
                    else "" if result.get("ok") else "That could not be started."}
        if action == "reply":
            job = self.crew.find(number) if number else self.crew.main
            if data.get("value") and job and job.card and job.card.get("local"):
                return {"ok": False, "message": "Commands are approved on the computer only."}
            if number:
                self.crew.reply(number, data.get("id"), data.get("value"))
            elif self.busy and self.asking_card() == data.get("id"):
                self.publish({"type": "answered", "id": data.get("id")})
                self.crew.main.card, self.crew.main.status = None, "working"
                self.do_reply({"id": data.get("id"), "value": data.get("value")})
                self.crew.publish()
        elif action == "note":
            if number:
                self.crew.note(number, str(data.get("text", ""))[:1000])
            elif self.busy:
                self.do_note({"text": str(data.get("text", ""))[:1000]})
        elif action == "stop":
            self.crew.stop(number) if number else self.do_stop({})
        elif action == "stop_all":
            self.do_stop_all({})
        return {"ok": True}

    def asking_card(self):
        card = self.crew.main.card if self.crew.main else None
        return card["id"] if card else None

    def do_remote(self, data):
        return self.remote.state()

    def do_remote_switch(self, data):
        on = bool(data.get("on"))
        problem = self.remote.start(self.settings["remote"]["port"]) if on else self.remote.stop()
        self.settings.update({"remote": {"on": on and not problem}})
        return {**self.remote.state(), "problem": problem or ""}

    def do_pair_code(self, data):
        return {"code": self.remote.phones.new_code() if self.remote.server else ""}

    def do_remove_phone(self, data):
        self.remote.phones.remove(str(data.get("id", "")))
        return self.remote.state()

    # ----- clones -----
    def do_add_task(self, data):
        task = str(data.get("task", "")).strip()[:2000]
        if not task:
            return {"ok": False}
        if sing.wants_song(task):
            self.do_sing({"task": task})
            return {"ok": True, "offered": True}
        routine = self.routines.task_for(task)
        if routine:
            task = routine["task"]
        later = None if routine else parse_schedule(task)
        if later:
            self.offer_schedule({**later, "typed": task})
            return {"ok": True, "offered": True}
        if not self.busy and not self.crew.running():
            self.start_main(task, False, bool(data.get("phone")))
            return {"ok": True}
        return {"ok": self.crew.add(task)}

    def start_main(self, task, scheduled, phone=False):
        """Ask the interface to start a task as if you had typed it."""
        if self.window and not self.window.isVisible():
            self._reveal()
        self.phone_task = task if phone else ""
        self.publish({"type": "scheduled", "task": task, "scheduled": scheduled})

    def do_board(self, data):
        return self.crew.state()

    def do_board_view(self, data):
        self.board_open = bool(data.get("open"))

    def do_clone_reply(self, data):
        self.crew.reply(data.get("job"), data.get("id"), data.get("value"))

    def do_clone_note(self, data):
        self.crew.note(data.get("job"), str(data.get("text", "")))

    def do_clone_stop(self, data):
        self.crew.stop(data.get("job"))

    def do_clone_undo(self, data):
        job = self.crew.find(data.get("job"))
        return {"message": job.files.undo() if job and job.files else "Nothing to undo."}

    def do_unqueue(self, data):
        self.crew.unqueue(int(data.get("index", -1)))

    def do_clear_board(self, data):
        self.crew.clear()

    def do_stop_all(self, data):
        self.crew.stop_all()
        self.do_stop({})

    # ----- routines and schedules -----
    def do_routines(self, data):
        return self.routines.listing()

    def do_save_routine(self, data):
        saved = self.routines.save(data.get("name", ""), data.get("task", ""))
        return {"ok": saved}

    def do_forget_routine(self, data):
        self.routines.forget(data.get("name", ""))
        return self.routines.listing()

    def offer_schedule(self, item):
        self.offered = item
        self._compact(False)
        self.event.emit(json.dumps({"type": "schedule_offer", "task": item["task"], "kind": item["kind"],
                                    "when": describe_schedule(item) + (" (you gave no exact time)" if item.get("guessed") else ""), "typed": item.get("typed", "")}))

    def do_schedule(self, data):
        """"Every Friday at 6pm" for a task or routine that already exists."""
        task = str(data.get("task", "")).strip()[:2000]
        item = parse_schedule(f"{str(data.get('when', '')).strip()} do it")
        if not task or not item:
            return {"ok": False}
        item.pop("guessed", None)
        self.routines.add({**item, "task": task, "kind": "task"})
        return {"ok": True, **self.routines.listing()}

    def do_confirm_schedule(self, data):
        item, self.offered = self.offered, None
        if item:
            self.routines.add({k: v for k, v in item.items() if k not in ("typed", "guessed")})
        return {"ok": bool(item)}

    def do_switch_schedule(self, data):
        self.routines.switch(data.get("id", ""), bool(data.get("on")))
        return self.routines.listing()

    def do_remove_schedule(self, data):
        self.routines.remove(data.get("id", ""))
        return self.routines.listing()

    def notify(self, title, text):
        if self.tray:
            self.tray.showMessage(title, text[:200], self.tray.icon(), 10000)
        self.send({"type": "notice", "text": f"{title}: {text}"})

    def tick(self, now=None):
        """Runs every few seconds: fire what is due, report what was missed."""
        run, missed = self.routines.due(now)
        for item in missed:
            what = f"{item['task']} ({describe_schedule(item)})"
            self.notify("I missed this while I was closed or asleep", what)
            if self.settings["history"]:
                self.history.add(item["task"], "failed", f"Missed: it was due {describe_schedule(item)} and was not run.", [])
        for item in run:
            if item["kind"] == "reminder":
                self.notify("Reminder", item["task"])
                self._say("Reminder. " + item["task"])
            else:
                self.notify("Running your scheduled task", item["task"])
                if not self.busy and not self.crew.running():
                    self.start_main(item["task"], True)
                else:
                    self.crew.add(item["task"], scheduled=True)
        self.crew.next()

    def do_history(self, data):
        return self.history.all()

    def do_clear_history(self, data):
        self.history.clear()

    # ----- documents -----
    def choose_file(self) -> str:
        start = str(self.files.roots.get("documents", ""))
        kinds = "Documents (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.docx *.txt *.md *.csv)"
        return QFileDialog.getOpenFileName(self.window, "Pick a document for me", start, kinds)[0]

    def do_pick_document(self, data):
        if self.settings["signed_in"] in ("", "demo"):
            return self.send({"type": "notice", "text": "Reading documents needs a Sarvam key or your own agent."})
        path = self.choose_file()
        if not path:
            return
        try:
            self.event.emit(json.dumps({"type": "document_offer", **self.documents.offer(path, bool(data.get("fill")))}))
        except ProviderError as error:
            self.send({"type": "notice", "text": str(error)})

    def do_open_document(self, data):
        self.documents.open()

    def do_ask_document(self, data):
        self.documents.ask(str(data.get("question", "")))

    def do_plan_fill(self, data):
        self.documents.propose()

    def do_fill(self, data):
        self.documents.fill(list(data.get("rows") or []))

    def do_forget_document(self, data):
        self.documents.forget()

    # ----- singing -----
    def do_sing(self, data):
        task = str(data.get("task", "")).strip()[:500]
        if not task:
            return
        self.hush_song()
        self.song += 1
        number = self.song
        self.singing = True
        self._compact(False)
        if self.window and not self.window.isVisible():
            self._reveal()
        self.publish({"type": "song", "state": "writing", "task": task})
        key = self.sarvam_key()
        if self.settings["signed_in"] in ("", "demo") or not key:
            return self._on_main({"type": "song_made", "song": number, "error": "Singing needs a Sarvam key."})

        def stale():
            return number != self.song

        def work():
            try:
                if self.settings["provider"] == "sarvam":
                    self.usage.check("requests", "tokens")
                lines, audio, starts = sing.make(self.provider(), key, task, voice.reply_rule(task), stopped=stale)
                self.usage.add(tts_chars=sum(map(len, lines)))
                self.send({"type": "song_made", "song": number, "lines": lines, "audio": audio, "starts": starts})
            except (ProviderError, LimitReached) as error:
                self.send({"type": "song_made", "song": number, "error": str(error)})
            except Exception as error:
                self.send({"type": "song_made", "song": number, "error": f"I lost the tune: {type(error).__name__}"})

        threading.Thread(target=work, daemon=True).start()

    def _play(self, audio, rate):
        import sounddevice
        sounddevice.play(audio, rate)

    def _song_made(self, event):
        number = event["song"]
        if number != self.song:
            return
        if event.get("error") or event.get("audio") is None:
            self.singing = False
            self.publish({"type": "song", "state": "failed", "text": event.get("error") or "Stopped."})
            return self.talk.on and self.talk.listen()
        try:
            self.play(event["audio"], sing.RATE)
        except Exception:
            self.send({"type": "notice", "text": "I could not play it: no speaker was found."})
        self.publish({"type": "song", "state": "singing", "lines": event["lines"], "starts": event["starts"]})
        QTimer.singleShot(int(len(event["audio"]) / sing.RATE * 1000) + 200, lambda: self._song_over(number))

    def _song_over(self, number):
        if number != self.song or not self.singing:
            return
        self.singing = False
        self.publish({"type": "song", "state": "over"})
        if self.talk.on:
            self.talk.listen()

    def hush_song(self):
        """Stop singing, or stop making a song."""
        if self.singing:
            self.song += 1
            self.singing = False
            voice.hush()
            self.publish({"type": "song", "state": "over"})

    def do_stop_song(self, data):
        self.hush_song()

    # ----- terminal commands -----
    def shell(self):
        return Shell(self.settings, self.files.roots)

    def choose_folder(self) -> str:
        return QFileDialog.getExistingDirectory(self.window, "Where should commands run?", str(self.shell().folder()))

    def do_pick_terminal_folder(self, data):
        chosen = self.choose_folder()
        if chosen and bad_folder(pathlib.Path(chosen)):
            self.send({"type": "notice", "text": "That folder is too broad or part of the system. Pick a project folder."})
        elif chosen:
            self.settings.update({"terminal_folder": chosen})
        return self.state()

    def do_run(self, data):
        task = str(data.get("task", "")).strip()[:2000]
        if not task or not self.settings["signed_in"]:
            return
        if sing.wants_song(task) and self.settings["signed_in"] != "demo":
            return self.do_sing(data)                           # needs no computer control, so fine while busy
        if self.busy:
            return self.do_add_task({"task": task})
        demo_mode = self.settings["signed_in"] == "demo"
        how = data.get("how") or "do"
        self.spoken = bool(data.get("spoken"))
        scheduled = bool(data.get("scheduled"))
        routine = self.routines.task_for(task) if how == "do" and not demo_mode else None
        if routine:
            task = routine["task"]
        later = parse_schedule(task) if how == "do" and not demo_mode and not scheduled and not routine else None
        if later:                                               # you confirm it before it is saved
            return self.offer_schedule({**later, "typed": task})
        wanted = FILL_REQUEST.search(task) if how == "do" and not demo_mode else None
        if wanted:                                              # shows what goes where before typing anything
            path = self.documents.find(wanted["a"] or wanted["b"])
            if path:
                return self.event.emit(json.dumps({"type": "document_offer", **self.documents.offer(path, True)}))
        if how == "do" and not demo_mode and local.wants_answer(task):
            self.send({"type": "asked", "task": task})          # a question about the screen, not a job
            return self.do_ask(data)
        self.guiding = not demo_mode and (how == "guide" or local.wants_guide(task))
        try:
            if demo_mode:
                self.agent = Agent(demo.DemoProvider(), demo.DemoPlatform(), demo.files(), self.settings, self.send)
            else:
                provider, command = self.provider(), local.match(task)
                fixed = None if self.guiding else (local.drawing_steps(task, self.platform.window_title(), provider)
                                                   or local.everyday_steps(task, provider))
                if fixed:                           # a known sequence: the model is not asked what to do
                    provider = fixed
                elif command:                       # no model needed for this one
                    provider = local.Local(command, provider)
                self.agent = Agent(provider, self.platform, self.files, self.settings, self.send, self.usage, guide=self.guiding)
        except ProviderError as error:
            self.send({"type": "done", "status": "failed", "summary": str(error)})
            return
        self.platform.claim()
        self.crew.begin_main(task)
        self.agent.selection = "" if demo_mode or scheduled else self.selection
        self.agent.reader = None if demo_mode else self.documents.fetch
        self.agent.shell = None if demo_mode else self.shell()
        if task == self.phone_task:             # you may be across the room: give approvals time
            self.agent.approval_wait, self.phone_task = 5 * 60, ""
        if scheduled:                       # nobody may be watching: start from no window, and wait for your OK
            self.platform.release_target()
            self.agent.approval_wait = 30 * 60
        self.busy = True
        self.platform.work_mode = "watch" if self.guiding else self.settings["work_mode"]
        self.background = not self.guiding and self.settings["work_mode"] == "background"
        if self.aura and self.settings["glow"] and not self.background:
            box = self.platform.window_rect()
            self.aura.start(cursor.logical(box).center() if box else None)
        if self.pointer and not self.background:    # Kris takes its own pointer and gets out of the middle
            self.target_box = QRect()
            self.pointer.appear(QCursor.pos())
            self.pointer.think(True)
        self._compact(True)
        if not demo_mode and self.window and self.window.isActiveWindow() and self.platform.window_title():
            try:
                self.platform.bring_to_front()      # you can carry on typing straight away
            except base.PlatformError:
                pass
        threading.Thread(target=self._run, args=(self.agent, task, demo_mode), daemon=True).start()

    def _earlier(self) -> str:
        """The previous task, if it was recent enough that "do the same" would mean it."""
        if self.talk.on and self.turns:
            return "\n".join(self.turns)
        return self.last[1] if self.last and time.time() - self.last[0] < 30 * 60 else ""

    def _run(self, agent, task, demo_mode):
        try:
            earlier = "" if demo_mode else self._earlier()
            status, summary, steps = agent.run(task, earlier) if earlier else agent.run(task)
            if not demo_mode:
                done = "; ".join(s["text"] for s in steps if s["state"] == "done")[:600]
                record = f"Task: {task[:300]}\nDone: {done or 'nothing'}\nResult: {summary[:300]}"
                self.last = (time.time(), record)
                self.turns = (self.turns + [record])[-4:] if self.talk.on else [record]
            if not demo_mode and self.settings["history"]:
                self.history.add(task, status, summary, [s["text"] for s in steps])
            key = self.sarvam_key()
            if status == "done" and self.settings["speak"] and key and not self.talk.on:
                try:
                    self.usage.add(tts_chars=voice.speak(key, summary))
                except Exception as error:
                    self.send({"type": "notice", "text": f"Could not speak the reply: {error}"})
        finally:
            self.busy = False
            self.platform.release()
            self.send({"type": "free"})

    def do_correct(self, data):
        """Hold the task and open the full window so a correction can be typed."""
        if not (self.agent and self.busy):
            return
        self.agent.pause()
        self._compact(False)
        self.show()
        self.event.emit(json.dumps({"type": "correct"}))

    def do_note(self, data):
        if self.agent and self.busy:
            self.agent.note(data.get("text", ""))
            self._compact(True)

    def do_resume(self, data):
        if self.agent:
            self.agent.resume()
            if self.busy:
                self._compact(True)

    def do_stop(self, data):
        self.hush_song()
        if self.talk.on or self.talk.ear:
            self.talk.stop()
        if self.agent:
            self.agent.stop()
        for overlay in (self.frame, self.scanner):
            if overlay:
                overlay.stop_now()

    def do_reply(self, data):
        if self.agent:
            self.agent.reply(data.get("id"), data.get("value"))
            if self.busy:
                self._compact(True)

    def do_undo(self, data):
        files = self.agent.files if self.agent else self.files
        return {"message": files.undo()}

    def cancel_mic(self):
        """Drop whatever is being recorded. Called whenever the listening screen goes away."""
        if self.talk.ear is not None:
            return self.talk.stop()
        if self.dictation.active:
            return self.dictation.cancel()
        self.holding = False
        if self.listening:
            self.listening = False
            if self.pointer:
                self.pointer.listen(-1)
                if not self.busy:
                    self.pointer.leave()
            self.recorder.stop()
            self.event.emit(json.dumps({"type": "mic_cancelled"}))

    def do_mic_cancel(self, data):
        self.cancel_mic()

    def do_talk(self, data):
        self.talk.toggle()

    def do_mic_start(self, data):
        if self.listening:
            return self.send({"type": "heard", "text": "", "error": "I am already listening."})
        try:
            self.recorder.start(self.settings["microphone"])
            self.listening = True
        except ProviderError as error:
            self.send({"type": "heard", "text": "", "error": str(error)})

    def do_mic_stop(self, data):
        if not self.listening:
            return
        self.listening = False
        audio, seconds = self.recorder.stop()
        key = self.sarvam_key()

        def work():
            try:
                if seconds < 0.4:
                    text = ""
                elif voice.is_silent(audio):
                    self.send({"type": "heard", "text": "", "error": "Your microphone recorded silence. Check it is not muted, or pick another one in Settings."})
                    return
                else:
                    text, _ = voice.transcribe(key, audio)
                    self.usage.add(stt_seconds=seconds)
                self.send({"type": "heard", "text": text})
            except (ProviderError, LimitReached) as error:
                self.send({"type": "heard", "text": "", "error": str(error)})
            except Exception:
                self.send({"type": "heard", "text": "", "error": "Could not reach speech-to-text."})

        threading.Thread(target=work, daemon=True).start()

    def do_open_keys(self, data):
        QDesktopServices.openUrl(QUrl(KEYS_URL))

    def do_hide(self, data):
        if self.window:
            self.window.hide()

    def do_drag(self, data):
        if self.window and self.window.windowHandle():
            self.window.windowHandle().startSystemMove()

def hotkeys(kris):
    def chord(setting, down, up=None):
        return keyboard_chords.Chord(kris.settings[setting], lambda: kris.send({"type": down}),
                                     (lambda: kris.send({"type": up})) if up else (lambda: None))

    return keyboard_chords.listen([chord("hotkey", "chord_down", "chord_up"), chord("stop_hotkey", "stop_key"),
                                   chord("dictate_hotkey", "dictate_down", "dictate_up"), chord("talk_hotkey", "talk_key")])

def instance_name() -> str:
    return "kris-" + hashlib.sha1(str(data_dir()).encode()).hexdigest()[:12]

def listen_for_launches(kris):
    """A second launch asks this one to show itself."""
    QLocalServer.removeServer(instance_name())
    server = QLocalServer(kris)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)

    def arrived():
        connection = server.nextPendingConnection()
        connection.disconnected.connect(connection.deleteLater)
        kris.show()

    server.newConnection.connect(arrived)
    server.listen(instance_name())
    return server

def ask_running_instance_to_show():
    socket = QLocalSocket()
    socket.connectToServer(instance_name())
    if socket.waitForConnected(2000):
        socket.disconnectFromServer()

def build(app, settings=None):
    kris = Kris(app, settings)
    kris.window = Window(kris)
    kris.pointer, kris.frame, kris.scanner, kris.aura = cursor.Pointer(), cursor.Frame(), cursor.Frame(), cursor.Aura()
    kris.pointer.moved.connect(lambda tip: kris._follow(tip))
    return kris

def tray_for(app, kris, icon):
    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    # lambdas on purpose: connecting a bridge method directly would add a slot to it, and if the page
    # has already connected, that silently stops every later update from reaching the interface
    menu.addAction("Open Kris\tCtrl+Alt+K (hold to talk)", lambda: kris.toggle())
    menu.addAction("Talk with Kris\tCtrl+Alt+T", lambda: kris.talk.toggle())
    menu.addAction("Stop task\tCtrl+Alt+.", lambda: kris.do_stop({}))
    menu.addSeparator()
    menu.addAction("Quit", app.quit)
    tray.setContextMenu(menu)
    tray.menu = menu        # keep a reference, Qt does not take ownership
    tray.activated.connect(lambda reason: reason == QSystemTrayIcon.ActivationReason.Trigger and kris.toggle())
    tray.setToolTip("Kris")
    return tray

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Kris")
    app.setQuitOnLastWindowClosed(False)
    icon = QIcon(str(UI / "icon.ico"))
    app.setWindowIcon(icon)
    lock = QLockFile(str(data_dir() / "kris.lock"))
    if not lock.tryLock(100):
        ask_running_instance_to_show()
        return
    kris = build(app)
    listen_for_launches(kris)
    if kris.settings["remote"]["on"]:
        problem = kris.remote.start(kris.settings["remote"]["port"])
        if problem:
            print(f"Phone remote: {problem}", file=sys.stderr)
    app.aboutToQuit.connect(kris.remote.stop)
    tray = tray_for(app, kris, icon)
    tray.messageClicked.connect(lambda: kris.show())
    tray.show()
    kris.tray = tray
    try:
        hotkeys(kris)
    except Exception as error:
        print(f"Global hotkeys are unavailable: {error}", file=sys.stderr)
    watcher = QTimer(app, interval=500, timeout=lambda: kris.watch_target())
    watcher.start()
    clock = QTimer(app, interval=15000, timeout=lambda: kris.tick())
    clock.start()
    QTimer.singleShot(4000, lambda: kris.tick())          # after the interface is up, so missed runs are seen
    kris.platform.remember_target()
    kris.window.show()
    sys.exit(app.exec())
