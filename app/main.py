"""The desktop shell: window, tray, hotkeys, highlight overlay and the bridge to the interface."""
import hashlib
import json
import pathlib
import sys
import threading
import time

from PySide6.QtCore import QEvent, QLockFile, QMimeData, QObject, QPoint, QRect, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QFont, QGuiApplication, QIcon, QPainter, QPen
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import demo, hotkeys as keyboard_chords, safety, secrets, translate, voice
from .agent import Agent
from .config import Settings, data_dir
from .history import History
from .platforms import base
from .platforms.files import Files
from .providers import Provider, ProviderError
from .usage import LimitReached, Usage

UI = pathlib.Path(__file__).parent / "ui"
KEYS_URL = "https://indus.sarvam.ai/key-management"
FULL, PILL = (720, 560), (448, 72)
HOLD_MS = 350            # longer than this and the shortcut means "listen", not "show"

class Overlay(QWidget):
    """A click-through ring that shows where Kris is about to act."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.target, self.label, self.started = QRect(), "", 0.0
        self.timer = QTimer(self, interval=16, timeout=self._tick)

    def point(self, rect, label):
        x, y, w, h = (int(v) for v in rect)
        screen = QGuiApplication.primaryScreen()
        for candidate in QGuiApplication.screens():
            g, r = candidate.geometry(), candidate.devicePixelRatio()
            if QRect(g.x(), g.y(), int(g.width() * r), int(g.height() * r)).contains(x + w // 2, y + h // 2):
                screen = candidate
        g, ratio = screen.geometry(), screen.devicePixelRatio()
        self.setGeometry(g)
        self.target = QRect(int((x - g.x()) / ratio), int((y - g.y()) / ratio), int(w / ratio), int(h / ratio))
        self.label, self.started = label, time.time()
        self.show()
        self.timer.start()
        return self.target.translated(g.topLeft())

    def _tick(self):
        if time.time() - self.started > 1.3:
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, event):
        age = time.time() - self.started
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        settle = 1 - min(1, age / 0.35)
        box = self.target.adjusted(-5, -5, 5, 5).adjusted(*(int(v * settle * 22) for v in (-1, -1, 1, 1)))
        painter.setPen(QPen(QColor("#3DD6B5"), 2.5))
        painter.drawRoundedRect(box, 9, 9)
        for k in range(2):
            wave = (age * 1.3 + k * 0.5) % 1
            painter.setPen(QPen(QColor(61, 214, 181, int(150 * (1 - wave))), 1.5))
            grow = int(wave * 20)
            painter.drawRoundedRect(box.adjusted(-grow, -grow, grow, grow), 9 + grow, 9 + grow)
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        width = painter.fontMetrics().horizontalAdvance(self.label) + 22
        tag = QRect(box.left(), box.top() - 34 if box.top() > 40 else box.bottom() + 10, width, 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#0A1516"))
        painter.drawRoundedRect(tag, 7, 7)
        painter.setPen(QColor("#EEF7F4"))
        painter.drawText(tag, Qt.AlignmentFlag.AlignCenter, self.label)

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
        area = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.top() + max(20, int(area.height() * 0.17)))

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
        self.window = self.overlay = self.tray = None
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

    # ----- events -----
    def send(self, event: dict):
        """Safe to call from any thread."""
        self.internal.emit(event)

    def _on_main(self, event):
        kind = event["type"]
        if kind == "highlight":
            if self.overlay:
                where = self.overlay.point(event["rect"], event["label"])
                if self.window and self.window.geometry().intersects(where):
                    self._place_pill(top=True)
            return
        if kind == "step" and event.get("screen"):
            self._compact(True)
        if kind in ("approval", "question", "done"):
            self._compact(False)
            if self.window and not self.window.isVisible() and kind != "done":
                self.window.show()
                self.window.raise_()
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
            self.hold_timer.stop()
            if self.holding:
                self.cancel_mic()
                self._dismiss()
            return self.do_stop({})
        if kind == "spoken":
            return self._spoken(event["text"], event.get("error", ""))
        if kind == "done" and self.tray and self.window and not self.window.isVisible():
            self.tray.showMessage("Kris", event["summary"][:200], self.tray.icon(), 8000)
        self.event.emit(json.dumps(event))

    def _place_pill(self, top=False):
        area = self.window.screen().availableGeometry()
        self.window.move(area.center().x() - PILL[0] // 2, area.top() + 4 if top else area.bottom() - PILL[1] - 8)

    def _compact(self, on):
        if not self.window or on == (self.window.width() == PILL[0]):
            return
        if on:
            self.full_position = self.window.pos()
            self.event.emit(json.dumps({"type": "compact", "on": True}))
            self.window.resize(*PILL)
            self._place_pill()
        else:
            self.window.resize(FULL[0], self.height)
            self.window.move(self.full_position or QPoint(80, 80))
            self.event.emit(json.dumps({"type": "compact", "on": False}))
            self.window.show()
            self.window.raise_()      # shown, but not focused: a stray Enter must not approve anything

    def toggle(self):
        if not self.window:
            return
        if self.window.isVisible() and self.window.isActiveWindow():
            self.window.hide()
            return
        self.show()

    def tapped(self):
        """The shortcut was pressed and released quickly."""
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
        if self.holding or self.listening:
            return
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
        self._island("Listening… release to " + ("correct" if self.busy else "run"), True)
        self.hold_limit.start(voice.MAX_SECONDS * 1000)

    def _island(self, text, listening=False):
        """The small pill, shown without taking the keyboard from the window you are in."""
        if not self.window:
            return
        self._compact(True)
        if not self.window.isVisible():
            self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
            self.window.show()
            self.window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.window.raise_()
        self.event.emit(json.dumps({"type": "island", "text": text, "listening": listening}))

    def _dismiss(self):
        """Put the island away again when there is nothing to do."""
        if self.busy and self.agent:
            self.agent.resume()
            return self._island("Carrying on…")
        if not self.window:
            return
        self.window.hide()
        if self.window.width() == PILL[0]:
            self.window.resize(FULL[0], self.height)
            self.window.move(self.full_position or QPoint(80, 80))
            self.event.emit(json.dumps({"type": "compact", "on": False}))

    def hold_end(self):
        self.hold_limit.stop()
        if not self.holding:
            return
        self.holding = self.listening = False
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
            self._compact(False)
            if self.window:
                self.window.show()
            if self.busy and self.agent:
                self.agent.resume()
            return self.event.emit(json.dumps({"type": "notice", "text": error or "I did not catch that. Try again."}))
        if self.busy and self.agent:
            self.agent.note(text)
            return self._island(f"Got it: {text}")
        self._island(f"“{text}”")
        self.event.emit(json.dumps({"type": "heard", "text": text, "island": True}))

    def show(self, selection: str = ""):
        if not self.window:
            return
        if not self.busy:
            self.platform.remember_target()
        self.selection = selection
        self.event.emit(json.dumps({"type": "selection", "selection": self.preview(), "length": len(selection)}))
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.window.setFocus()
        self.event.emit(json.dumps({"type": "focus"}))

    def watch_target(self):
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
                "selection": self.preview(), "languages": translate.LANGUAGES}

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
                    instruction = {"explain": "Explain this simply, in the language of the text unless it is English.",
                                   "summarise": "Summarise this in a few short sentences, in the language of the text."}[action]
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
        self.do_stop({})
        secrets.forget("sarvam")
        secrets.forget("custom")
        self.settings.update({"signed_in": "", "provider": "sarvam"})
        return self.state()

    def do_settings(self, data):
        allowed = {"speak", "ask_moves", "vision", "history", "theme", "limits", "microphone", "translate_to"}
        self.settings.update({k: v for k, v in data.get("values", {}).items() if k in allowed})
        return self.state()

    def do_history(self, data):
        return self.history.all()

    def do_clear_history(self, data):
        self.history.clear()

    def do_run(self, data):
        task = str(data.get("task", "")).strip()[:2000]
        if not task or self.busy or not self.settings["signed_in"]:
            return
        demo_mode = self.settings["signed_in"] == "demo"
        try:
            if demo_mode:
                self.agent = Agent(demo.DemoProvider(), demo.DemoPlatform(), demo.files(), self.settings, self.send)
            else:
                self.agent = Agent(self.provider(), self.platform, self.files, self.settings, self.send, self.usage)
        except ProviderError as error:
            self.send({"type": "done", "status": "failed", "summary": str(error)})
            return
        self.agent.selection = "" if demo_mode else self.selection
        self.busy = True
        threading.Thread(target=self._run, args=(self.agent, task, demo_mode), daemon=True).start()

    def _run(self, agent, task, demo_mode):
        try:
            status, summary, steps = agent.run(task)
            if not demo_mode and self.settings["history"]:
                self.history.add(task, status, summary, [s["text"] for s in steps])
            key = self.sarvam_key()
            if status == "done" and self.settings["speak"] and key:
                try:
                    self.usage.add(tts_chars=voice.speak(key, summary))
                except Exception as error:
                    self.send({"type": "notice", "text": f"Could not speak the reply: {error}"})
        finally:
            self.busy = False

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

    def do_resume(self, data):
        if self.agent:
            self.agent.resume()

    def do_stop(self, data):
        if self.agent:
            self.agent.stop()

    def do_reply(self, data):
        if self.agent:
            self.agent.reply(data.get("id"), data.get("value"))

    def do_undo(self, data):
        files = self.agent.files if self.agent else self.files
        return {"message": files.undo()}

    def cancel_mic(self):
        """Drop whatever is being recorded. Called whenever the listening screen goes away."""
        if self.listening:
            self.listening = False
            self.recorder.stop()
            self.event.emit(json.dumps({"type": "mic_cancelled"}))

    def do_mic_cancel(self, data):
        self.cancel_mic()

    def do_mic_start(self, data):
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
    main_key = keyboard_chords.Chord(kris.settings["hotkey"], lambda: kris.send({"type": "chord_down"}),
                                     lambda: kris.send({"type": "chord_up"}))
    stop_key = keyboard_chords.Chord(kris.settings["stop_hotkey"], lambda: kris.send({"type": "stop_key"}))
    return keyboard_chords.listen([main_key, stop_key])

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
    kris.overlay = Overlay()
    return kris

def tray_for(app, kris, icon):
    tray = QSystemTrayIcon(icon, app)
    menu = QMenu()
    # lambdas on purpose: connecting a bridge method directly would add a slot to it, and if the page
    # has already connected, that silently stops every later update from reaching the interface
    menu.addAction("Open Kris\tCtrl+Alt+K (hold to talk)", lambda: kris.toggle())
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
    kris.platform.remember_target()
    kris.window.show()
    sys.exit(app.exec())
