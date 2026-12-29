"""Push-to-talk and spoken replies, using Sarvam speech-to-text and text-to-speech."""
import base64
import io
import re
import threading
import wave

import requests

from .providers import SARVAM, ProviderError, explain

RATE, MAX_SECONDS = 16000, 29
SILENT_PEAK = 150            # a muted microphone stays far below this; speech is in the thousands

def wav(samples: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(samples)
    return out.getvalue()

def microphones() -> list:
    """Input device names, from the system's default audio API (it resamples for us)."""
    try:
        import sounddevice
        api = sounddevice.default.hostapi
        names = [d["name"] for d in sounddevice.query_devices() if d["max_input_channels"] > 0 and d["hostapi"] == api]
    except Exception:
        return []
    return list(dict.fromkeys(names))

def is_silent(audio: bytes) -> bool:
    import numpy
    with wave.open(io.BytesIO(audio)) as file:
        samples = numpy.frombuffer(file.readframes(file.getnframes()), dtype=numpy.int16)
    return samples.size == 0 or int(numpy.abs(samples.astype(int)).max()) < SILENT_PEAK

class Endpointer:
    """Decides, from the loudness of each block of sound, when someone has finished speaking."""
    def __init__(self, wait: float = 8.0, hush: float = 1.3, longest: float = 27.0):
        self.wait, self.hush, self.longest = wait, hush, longest
        self.noise, self.loud, self.quiet, self.total, self.speaking = 1.0, 0, 0.0, 0.0, False

    def feed(self, level: float, seconds: float = 0.1) -> str:
        """Returns "spoke" when they are done, "nothing" if they never started, else ""."""
        self.total += seconds
        self.noise = min(self.noise, level)
        threshold = min(0.12, max(0.025, self.noise * 3))      # follows the room, within limits
        if level > threshold:
            self.loud, self.quiet = self.loud + 1, 0.0
            self.speaking = self.speaking or self.loud >= 2      # one click or knock is not speech
        else:
            self.loud, self.quiet = 0, self.quiet + seconds
        if self.speaking:
            return "spoke" if self.quiet >= self.hush or self.total >= self.longest else ""
        return "nothing" if self.total >= self.wait else ""

def hush():
    """Stop anything Kris is saying."""
    try:
        import sounddevice
        sounddevice.stop()
    except Exception:
        pass

class Recorder:
    def __init__(self, on_level=None):
        self.on_level, self.stream, self.chunks = on_level, None, []

    def start(self, device: str = ""):
        import numpy
        import sounddevice
        self.chunks = []

        def take(data, frames, time_info, status):
            if sum(map(len, self.chunks)) < RATE * 2 * MAX_SECONDS:
                self.chunks.append(bytes(data))
                if self.on_level:
                    loud = numpy.abs(numpy.frombuffer(bytes(data), dtype=numpy.int16).astype(float)).mean()
                    self.on_level(min(1.0, loud / 2500))

        self.stop()                 # never leave an earlier stream open
        self.chunks = []
        try:
            chosen = None
            if device:              # fall back to the system default if it has been unplugged
                api = sounddevice.default.hostapi
                chosen = next((i for i, d in enumerate(sounddevice.query_devices())
                               if d["name"] == device and d["hostapi"] == api and d["max_input_channels"] > 0), None)
            self.stream = sounddevice.RawInputStream(device=chosen, samplerate=RATE, channels=1, dtype="int16", blocksize=1600, callback=take)
            self.stream.start()
        except Exception as error:
            raise ProviderError("No microphone is available.") from error

    def stop(self) -> tuple:
        """Returns (wav bytes, seconds)."""
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        samples = b"".join(self.chunks)
        return wav(samples), len(samples) / (RATE * 2)

def transcribe(key: str, audio: bytes, post=requests.post) -> tuple:
    """Returns (text, language code)."""
    reply = post(f"{SARVAM}/speech-to-text", headers={"api-subscription-key": key}, files={"file": ("task.wav", audio, "audio/wav")},
                 data={"model": "saaras:v4", "language_code": "unknown", "mode": "transcribe"}, timeout=60)
    if reply.status_code != 200:
        raise ProviderError(explain(reply.status_code))
    data = reply.json()
    return (data.get("transcript") or "").strip(), data.get("language_code") or ""

# Hindi's range leaves out the full stops । and ॥: Bengali, Punjabi and Odia end their sentences with them too
SCRIPTS = [("ऀ-ॣ०-ॿ", "hi-IN"), ("ঀ-৿", "bn-IN"), ("਀-੿", "pa-IN"), ("઀-૿", "gu-IN"),
           ("଀-୿", "od-IN"), ("஀-௿", "ta-IN"), ("ఀ-౿", "te-IN"), ("ಀ-೿", "kn-IN"), ("ഀ-ൿ", "ml-IN")]
HINGLISH = re.compile(r"\b(hai|hain|hoon|gaya|gayi|kar|karo|kardo|karna|diya|nahi|nahin|mein|aur|kiya|raha|rahi|theek|kya|kyun|kaise|mera|meri|mere|"
                      r"mujhe|yeh|isko|usko|iska|wala|wali|bhejo|kholo|banao|dikhao|likho|likh|bharo|hatao|batao|chahiye|abhi|aaj)\b", re.I)
NAMES = {"hi-IN": "Hindi", "bn-IN": "Bengali", "pa-IN": "Punjabi", "gu-IN": "Gujarati", "od-IN": "Odia",
         "ta-IN": "Tamil", "te-IN": "Telugu", "kn-IN": "Kannada", "ml-IN": "Malayalam"}

def reply_rule(text: str, guide: bool = False) -> str:
    """Tell the model which language to answer in, going by what the user just wrote or said."""
    for block, code in SCRIPTS:
        if re.search(f"[{block}]", text):
            rule = f"The user is writing in {NAMES[code]}. Answer in {NAMES[code]}, in its own script."
            break
    else:
        if HINGLISH.search(text):
            rule = "The user is writing in Hinglish. Answer in Hinglish: Hindi in English letters, never in Devanagari."
        else:
            rule = ("Answer in the same language and script as the user's words. If they wrote English, "
                    "answer in plain English with no Hindi words.")
    who = ("tell the user what they did, as in \"You opened it\", \"aapne kar diya\" or \"आपने कर दिया\": you only pointed, so never say that you did it"
           if guide else "speak as yourself in the first person, as in \"I opened it\", \"maine kar diya\" or \"मैंने कर दिया\"")
    return ("\nLanguage: " + rule + " This is for your summaries and questions. In them, " + who + ", and never call yourself Kris or the assistant. "
            "Text you type into apps follows what the task asks for.")

def language_of(text: str) -> str:
    for block, code in SCRIPTS:
        if re.search(f"[{block}]", text):
            return code
    return "hi-IN" if HINGLISH.search(text) else "en-IN"

def brief(text: str, limit: int = 180) -> str:
    """What gets read aloud: plain words, cut at a sentence so a long reply does not drone on."""
    text = re.sub(r"\s+", " ", re.sub(r"[`*#_>]|^\s*[-•]\s", " ", text, flags=re.M)).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(mark) for mark in (". ", "? ", "! ", "। "))
    return cut[:end + 1] if end > 40 else cut.rsplit(" ", 1)[0] + "…"

def speak(key: str, text: str, post=requests.post, language: str = "", limit: int = 180, wait: bool = False) -> int:
    """Says `text` aloud. With `wait`, returns only once it has finished, so the microphone does not hear it."""
    text = brief(text, limit)
    reply = post(f"{SARVAM}/text-to-speech", headers={"api-subscription-key": key},
                 json={"text": text, "target_language_code": language or language_of(text), "model": "bulbul:v3"}, timeout=60)
    if reply.status_code != 200:
        raise ProviderError(explain(reply.status_code))
    audio = base64.b64decode(reply.json()["audios"][0])

    def play():
        import numpy
        import sounddevice
        with wave.open(io.BytesIO(audio)) as file:
            data = numpy.frombuffer(file.readframes(file.getnframes()), dtype=numpy.int16)
            sounddevice.play(data.reshape(-1, file.getnchannels()), file.getframerate())
            if wait:
                sounddevice.wait()

    if wait:
        play()
    else:
        threading.Thread(target=play, daemon=True).start()
    return len(text)
