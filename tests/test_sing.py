"""Singing: the voice must land on the melody and keep its length, and a request must be told apart from a task."""
import types
import unittest

import numpy

from app import sing

RATE = sing.RATE


def voice_like(pitch: float, seconds: float = 1.2) -> numpy.ndarray:
    """A buzz with a couple of resonances, which is roughly what a vowel is."""
    t = numpy.arange(int(seconds * RATE)) / RATE
    buzz = sum(numpy.sin(2 * numpy.pi * pitch * k * t) / k for k in range(1, 20) if pitch * k < RATE / 2)
    return 0.25 * buzz / numpy.abs(buzz).max()


def median_pitch(x):
    track = sing.pitch_track(x)
    return float(numpy.median(track[track > 0]))


class Singing(unittest.TestCase):
    def test_the_pitch_of_a_voice_is_found(self):
        for pitch in (110, 180, 260, 330):
            self.assertAlmostEqual(median_pitch(voice_like(pitch)) / pitch, 1, delta=0.02, msg=pitch)
        self.assertEqual(float(sing.pitch_track(numpy.zeros(RATE)).max()), 0)

    def test_a_voice_moves_to_the_note_and_holds_it_longer(self):
        for note in (150, 220, 262):
            sung = sing.retune(voice_like(180), [note], 2.4)
            self.assertAlmostEqual(len(sung) / RATE, 2.4, delta=0.01)
            self.assertAlmostEqual(median_pitch(sung) / note, 1, delta=0.02, msg=note)

    def test_a_tune_is_followed_note_by_note(self):
        sung = sing.retune(voice_like(180), [180, 270], 2.0)
        half = len(sung) // 2
        self.assertAlmostEqual(median_pitch(sung[:half]) / 180, 1, delta=0.03)
        self.assertAlmostEqual(median_pitch(sung[half:]) / 270, 1, delta=0.03)

    def test_a_song_is_the_lines_in_order_with_their_start_times(self):
        audio, starts, tunes = sing.compose(["one two three", "four five"], [voice_like(200, 1.0), voice_like(200, 0.8)])
        self.assertEqual((audio.dtype, len(starts), len(tunes)), (numpy.int16, 2, 2))
        self.assertLess(starts[0], starts[1])
        self.assertLess(starts[1], len(audio) / RATE)
        self.assertLessEqual(int(numpy.abs(audio.astype(int)).max()), 32767)

    def test_requests_for_songs(self):
        for task in ("sing a song about rain", "Kris, sing me happy birthday", "can you sing something", "baarish pe ek gaana sunao",
                     "ek lori sunao", "एक गाना सुनाओ"):
            self.assertTrue(sing.wants_song(task), task)
        for task in ("play this song on youtube", "open the song folder", "write about singing in notepad", "find my song list",
                     "send the song to Asha"):
            self.assertFalse(sing.wants_song(task), task)

    def test_lyrics_are_cleaned_and_bounded(self):
        text = "Title: Rain\nVerse 1:\n1. Dark clouds fill the sky,\n- Rain falls soft\n\n**Puddles grow**\n" + "more\n" * 20
        lines = sing.tidy_lines(text)
        self.assertEqual(lines[:3], ["Dark clouds fill the sky,", "Rain falls soft", "Puddles grow"])
        self.assertLessEqual(len(lines), 8)
        self.assertRaises(Exception, sing.make, types.SimpleNamespace(song=lambda r, rule: "  "), "k", "sing")


if __name__ == "__main__":
    unittest.main()
