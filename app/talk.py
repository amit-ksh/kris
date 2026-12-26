"""Talking with Kris: it listens, does or answers, says so aloud, and listens again.

The microphone is on only while the pill says it is listening. It is off while Kris speaks, so Kris
never hears itself. Risky actions still need a click: a spoken "yes" approves nothing.
"""
import re
import threading

from . import voice
from .providers import ProviderError

BYE = re.compile(r"^\W*(stop|stop listening|bye|goodbye|that'?s all|thank you|thanks|bas|bas karo|band karo|ruk jao|"
                 r"रुको|बस|बस करो|बंद करो|धन्यवाद|top|bus)\W*(kris|क्रिस)?\W*$", re.I)


class Talk:
    def __init__(self, kris):
        self.kris = kris
        self.on = False             # a conversation is going on
        self.ear = None             # set while the microphone is open
        self.question = None        # the question the next words answer
        self.token = 0              # anything started before the last stop is ignored

    def toggle(self):
        if self.on or self.ear:
            return self.stop()
        kris = self.kris
        if not kris.settings["signed_in"] or not kris.sarvam_key():
            return kris.flash("Talking needs a Sarvam key. Sign in with one first.")
        self.on, kris.turns = True, []
        kris.hush_song()
        voice.hush()
        self.listen()

    def stop(self, why: str = ""):
        self.token += 1
        voice.hush()
        was = self.on or self.ear is not None
        self.on, self.question = False, None
        self._close()
        if why:
            self.kris.flash(why)
        elif was and not self.kris.busy:
            self.kris.settle()

    def _close(self):
        """Shut the microphone. Returns the recording, or None if it was not open."""
        if self.ear is None:
            return None
        self.ear, self.kris.listening = None, False
        self.kris.ears(False)
        return self.kris.recorder.stop()

    def listen(self, question=None):
        kris = self.kris
        if kris.listening or (kris.busy and question is None):
            return
        try:
            kris.recorder.start(kris.settings["microphone"])
        except ProviderError as error:
            return self.stop(str(error))
        self.question, self.ear, kris.listening = question, voice.Endpointer(), True
        kris.ears(True)
        kris.island("Listening… say stop to end" if question is None else "Listening for your answer…",
                    listening=True, talking=True)

    def level(self, value: float):
        if self.ear is None:
            return
        self.kris.ears(True, value)
        heard = self.ear.feed(value)
        if heard == "nothing":
            if self.question is None:
                return self.stop("I did not hear anything, so I stopped listening. Check the microphone in Settings.")
            self._close()                               # the question stays on screen to be typed
            self.kris.island("Type your answer, or hold the shortcut")
        elif heard == "spoke":
            self._transcribe()

    def _transcribe(self):
        audio, seconds = self._close()
        kris, token, key = self.kris, self.token, self.kris.sarvam_key()
        kris.island("One moment…", talking=True)

        def work():
            text, error = "", ""
            try:
                text = voice.transcribe(key, audio)[0]
                kris.usage.add(stt_seconds=seconds)
            except ProviderError as problem:
                error = str(problem)
            except Exception:
                error = "Could not reach speech-to-text."
            kris.send({"type": "talk_heard", "token": token, "text": text, "error": error})

        threading.Thread(target=work, daemon=True).start()

    def heard(self, event):
        if event["token"] != self.token:
            return
        text, question = event["text"].strip(), self.question
        if event["error"]:
            return self.stop(event["error"])
        if not text:
            return self.listen(question)
        if question is not None:
            self.question = None
            return self.kris.answer_by_voice(question, text)
        if BYE.match(text):
            self.on = False
            self.say("Okay.", then="close")
            return
        self.kris.island(f"“{text}”", talking=True)
        self.kris.heard(text)

    def say(self, text: str, then: str = "", question=None):
        """Speak, then carry on: "listen" for the next request, "answer" for a reply to a question."""
        kris, token, key = self.kris, self.token, self.kris.sarvam_key()

        def work():
            try:
                if key:
                    kris.usage.add(tts_chars=voice.speak(key, text, limit=600, wait=True))
            except Exception as error:
                kris.send({"type": "notice", "text": f"Could not speak: {error}"})
            kris.send({"type": "said", "token": token, "then": then, "question": question})

        threading.Thread(target=work, daemon=True).start()

    def said(self, event):
        if event["token"] != self.token:
            return
        if event["then"] == "answer" and self.kris.waiting_on(event["question"]):
            self.listen(event["question"])
        elif event["then"] == "listen" and self.on:
            self.listen()
        elif event["then"] == "close" and not self.kris.busy:
            self.kris.settle()
