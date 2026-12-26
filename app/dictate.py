"""Dictate anywhere: hold the shortcut, speak, and the words are typed into the box you are in."""
import threading

from . import voice
from .platforms import base
from .providers import ProviderError


class Dictation:
    def __init__(self, kris):
        self.kris, self.active, self.spot, self.was_open = kris, False, None, False

    def start(self):
        kris = self.kris
        if self.active or kris.listening:
            return
        if not kris.settings["signed_in"] or not kris.sarvam_key():
            return kris.flash("Dictation needs a Sarvam key. Sign in with one first.")
        kris.hush_song()
        spot, why = self._look()
        if not spot:
            return kris.flash(why)
        try:
            kris.recorder.start(kris.settings["microphone"])
        except ProviderError as error:
            return kris.flash(str(error))
        self.active, self.spot, kris.listening = True, spot, True
        self.was_open = kris.is_open()
        kris.hold_limit.start(voice.MAX_SECONDS * 1000)
        kris.island("Dictating… release to type", listening=True)

    def _look(self):
        found = [(None, "That app did not answer, so I did not start.")]

        def read():
            with self.kris.platform.thread():
                found[0] = self.kris.platform.typing_spot()

        worker = threading.Thread(target=read, daemon=True)
        worker.start()
        worker.join(2.0)
        return found[0]

    def finish(self):
        """The shortcut was released: turn the speech into text and type it."""
        if not self.active:
            return
        kris, spot = self.kris, self.spot
        self.active = kris.listening = False
        kris.hold_limit.stop()
        audio, seconds = kris.recorder.stop()
        if seconds < 0.4:
            return kris.settle(self.was_open)
        if voice.is_silent(audio):
            return kris.flash("Your microphone recorded silence. Check it is not muted, or pick another one in Settings.")
        kris.island("Typing what you said…")
        key = kris.sarvam_key()

        def work():
            error = ""
            try:
                text = " ".join(voice.transcribe(key, audio)[0].split())     # no line breaks: Enter can send
                kris.usage.add(stt_seconds=seconds)
                if text:
                    with kris.platform.thread():
                        kris.platform.dictate(spot, text)
                else:
                    error = "I did not catch that. Try again."
            except (ProviderError, base.PlatformError) as problem:
                error = str(problem)
            except Exception:
                error = "Could not turn that into text."
            kris.send({"type": "dictated", "error": error})

        threading.Thread(target=work, daemon=True).start()

    def done(self, error: str):
        if error:
            return self.kris.flash(error)
        self.kris.settle(self.was_open)

    def cancel(self):
        if self.active:
            self.active = self.kris.listening = False
            self.kris.hold_limit.stop()
            self.kris.recorder.stop()
