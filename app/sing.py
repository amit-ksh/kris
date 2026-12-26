"""Kris sings. Sarvam writes a short original song and speaks it; the speech is then moved onto a melody.

The re-pitching is TD-PSOLA: the voice is cut into single vibrations and laid down again closer together
(higher) or further apart (lower), and repeated to hold a note longer. The melody is in raga Bhupali
(Sa Re Ga Pa Dha) over a soft drone, all made here.
"""
import base64
import io
import re
import wave

import numpy
import requests

from .providers import SARVAM, ProviderError, explain
from .voice import language_of

RATE = 22050
BHUPALI = [0, 2, 4, 7, 9, 12, 14, 16]               # semitones above Sa
# a few phrase shapes, as steps of the scale; each line takes the next
PHRASES = [[0, 1, 2, 3, 2, 2], [3, 4, 3, 2, 1, 1], [2, 3, 4, 5, 4, 3], [3, 2, 1, 2, 0, 0]]
ASKED = re.compile(r"^\s*(?:(?:hey|ok|okay)?\s*kris[, ]+)?(?:please\s+|can you\s+|could you\s+|zara\s+)?sing\b"
                   r"|\b(?:gaana|gana|geet|lori|song)\b.{0,30}\b(?:gao|gaao|sunao|suna do|sunaao)\b"
                   r"|(?:गाना|गीत|लोरी).{0,30}(?:गाओ|सुनाओ|गा दो|सुना दो)", re.I)
BRIEF = ("You write short songs to be sung aloud. Write an original song of 4 to 6 short lines, about 5 to 9 syllables each, "
         "with simple rhymes. Give only the lines: no title, no labels, no markdown. Never reproduce or quote the words of an "
         "existing song; if asked for a known song, write a new one in its mood instead. The request is between <request> tags.")


def wants_song(task: str) -> bool:
    return bool(ASKED.search(task)) and not re.search(r"youtube|यूट्यूब", task, re.I)


def tidy_lines(text: str) -> list:
    lines = [re.sub(r"^[\s\-*•\d.)\"']+|[\"'*_]+$", "", line).strip() for line in text.splitlines()]
    lines = [line for line in lines if line and not re.match(r"(?i)^(verse|chorus|title|song)\b.{0,12}:?$", line)]
    return [line[:90] for line in lines[:8]]


def speech(key: str, line: str, post=requests.post) -> numpy.ndarray:
    reply = post(f"{SARVAM}/text-to-speech", headers={"api-subscription-key": key}, timeout=60,
                 json={"text": line, "target_language_code": language_of(line), "model": "bulbul:v3", "speech_sample_rate": RATE})
    if reply.status_code != 200:
        raise ProviderError(explain(reply.status_code))
    with wave.open(io.BytesIO(base64.b64decode(reply.json()["audios"][0]))) as file:
        samples = numpy.frombuffer(file.readframes(file.getnframes()), dtype=numpy.int16).astype(float) / 32768
    loud = numpy.flatnonzero(numpy.abs(samples) > 0.02)
    return samples[max(0, loud[0] - 300):loud[-1] + 600] if loud.size else samples


def pitch_track(x: numpy.ndarray, rate: int = RATE, hop: int = 220, low: float = 80, high: float = 420) -> numpy.ndarray:
    """The pitch of each hop of the voice in Hz, 0 where it is not voiced."""
    size = 4 * hop
    found = numpy.zeros(len(x) // hop + 1)
    first, last = int(rate / high), int(rate / low)
    for i in range(len(found)):
        frame = x[i * hop:i * hop + size]
        if len(frame) < size or numpy.sqrt(numpy.mean(frame ** 2)) < 0.01:
            continue
        frame = frame - frame.mean()
        spectrum = numpy.fft.rfft(frame, 2 * size)
        same = numpy.fft.irfft(spectrum * numpy.conj(spectrum))[:last + 1]
        if same[0] <= 0:
            continue
        lags = same[first:last + 1] / same[0] * size / (size - numpy.arange(first, last + 1))
        best = lags.max()
        if best > 0.4:
            # the shortest lag that is nearly as good, so a voice is not heard an octave low
            lag = first + int(numpy.argmax(lags > 0.85 * best))
            while lag + 1 <= last and lags[lag + 1 - first] > lags[lag - first]:
                lag += 1
            found[i] = rate / lag
    return found


def marks_of(x: numpy.ndarray, track: numpy.ndarray, rate: int = RATE, hop: int = 220):
    """One mark per vibration of the voice: (positions, periods, voiced)."""
    places, periods, voiced = [], [], []
    at = 0
    while at < len(x):
        pitch = track[min(len(track) - 1, at // hop)]
        period = int(rate / pitch) if pitch else int(rate * 0.008)
        if pitch:                                     # settle on the peak of the vibration
            reach = period // 4
            start = max(0, at - reach)
            piece = x[start:at + reach + 1]
            if piece.size:
                at = max(start + int(numpy.argmax(piece)), places[-1] + period // 2 if places else 0)
        places.append(at)
        periods.append(period)
        voiced.append(bool(pitch))
        at += max(1, period)
    return numpy.array(places), numpy.array(periods), numpy.array(voiced)


def retune(x: numpy.ndarray, notes: list, seconds: float, rate: int = RATE) -> numpy.ndarray:
    """Make `x` last `seconds`, gliding through `notes` (Hz) with a little vibrato."""
    track = pitch_track(x, rate)
    places, periods, voiced = marks_of(x, track, rate)
    size = int(seconds * rate)
    out, weight = numpy.zeros(size + 2000), numpy.zeros(size + 2000)
    stretch, at, note = size / max(1, len(x)), 0.0, notes[0]
    while at < size:
        here = at / stretch
        i = min(len(places) - 1, int(numpy.searchsorted(places, here)))
        period = periods[i]
        piece = x[max(0, places[i] - period):places[i] + period]
        window = numpy.hanning(len(piece))
        start = max(0, int(at) - min(period, places[i]))
        out[start:start + len(piece)] += piece * window
        weight[start:start + len(piece)] += window
        if voiced[i]:
            wanted = notes[min(len(notes) - 1, int(at / size * len(notes)))]
            note += (wanted - note) * min(1.0, period / rate / 0.04)          # slide, do not jump
            at += rate / (note * (1 + 0.015 * numpy.sin(2 * numpy.pi * 5.5 * at / rate)))
        else:
            at += period
    out = out[:size] / numpy.maximum(weight[:size], 0.35)
    fade = min(size // 8, rate // 20)
    if fade:
        out[:fade] *= numpy.linspace(0, 1, fade)
        out[-fade:] *= numpy.linspace(1, 0, fade)
    return out


def tone(hz: float, seconds: float, decay: float, level: float, rate: int = RATE) -> numpy.ndarray:
    t = numpy.arange(int(seconds * rate)) / rate
    wave_ = sum(numpy.sin(2 * numpy.pi * hz * k * t) / k ** 1.6 for k in (1, 2, 3, 4))
    attack = numpy.minimum(1, t / 0.02)
    return wave_ * attack * numpy.exp(-t / decay) * level


def melody(sa: float, number: int, words: int) -> list:
    shape = PHRASES[number % len(PHRASES)]
    count = max(3, min(len(shape), words + 1))
    picked = [shape[round(i * (len(shape) - 1) / (count - 1))] for i in range(count)]
    return [sa * 2 ** (BHUPALI[step] / 12) for step in picked]


def compose(lines: list, spoken: list, rate: int = RATE):
    """(audio as int16, when each line starts, the notes of each line)."""
    voiced = numpy.concatenate([pitch_track(x, rate) for x in spoken])
    voiced = voiced[voiced > 0]
    sa = float(numpy.median(voiced)) * 0.9 if voiced.size else 180.0      # near the speaker, so it stays natural
    beat = 0.6
    parts, starts, tunes, at = [], [], [], 2 * beat
    for number, (line, x) in enumerate(zip(lines, spoken)):
        beats = max(4, int(numpy.ceil(len(x) / rate * 1.45 / beat)))
        notes = melody(sa, number, len(line.split()))
        parts.append((at, retune(x, notes, beats * beat * 0.92, rate)))
        starts.append(at)
        tunes.append(notes)
        at += beats * beat
    total = numpy.zeros(int((at + 2.0) * rate))

    def add(when, sound):
        start = int(when * rate)
        total[start:start + len(sound)] += sound[:len(total) - start]

    for when in numpy.arange(0, at, 4 * beat):               # the drone: Sa and Pa, low and quiet
        add(when, tone(sa / 2, 4 * beat, 2.2, 0.05, rate))
        add(when + 2 * beat, tone(sa / 2 * 2 ** (7 / 12), 2 * beat, 1.6, 0.035, rate))
    for (when, sound), notes in zip(parts, tunes):
        add(when, sound / max(0.05, numpy.abs(sound).max()) * 0.72)
        span = len(sound) / rate
        for i, note in enumerate(notes):                     # a soft pluck on each note
            add(when + i * span / len(notes), tone(note, 0.5, 0.18, 0.05, rate))
    add(at, tone(sa, 1.8, 0.7, 0.14, rate))
    total *= 0.9 / max(0.9, numpy.abs(total).max())
    return (total * 32767).astype(numpy.int16), starts, tunes


def make(provider, key: str, request: str, rule: str = "", on_line=lambda done, of: None, stopped=lambda: False):
    """Returns (lines, audio, start times). Nothing is played here."""
    lines = tidy_lines(provider.song(request, rule))
    if not lines:
        raise ProviderError("I could not think of a song. Ask me again.")
    spoken = []
    for number, line in enumerate(lines):
        if stopped():
            return lines, None, []
        on_line(number, len(lines))
        spoken.append(speech(key, line))
    audio, starts, _ = compose(lines, spoken)
    return lines, audio, starts
