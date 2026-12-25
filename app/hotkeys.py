"""A global key combination that reports both press and release, so it can be tapped or held."""
from pynput import keyboard

class Chord:
    def __init__(self, combo: str, down, up=lambda: None):
        self.keys = set(keyboard.HotKey.parse(combo))
        self.held, self.active, self.down, self.up = set(), False, down, up

    def press(self, key):
        if key in self.keys:
            self.held.add(key)
            if not self.active and self.held == self.keys:
                self.active = True
                self.down()

    def release(self, key):
        if key in self.keys:
            self.held.discard(key)
            if self.active:
                self.active = False
                self.up()

def listen(chords: list):
    """Keys that Kris itself presses are marked as injected and ignored."""
    listener = None

    def press(key, injected=False):
        if not injected:
            for chord in chords:
                chord.press(listener.canonical(key))

    def release(key, injected=False):
        if not injected:
            for chord in chords:
                chord.release(listener.canonical(key))

    listener = keyboard.Listener(on_press=press, on_release=release)
    listener.daemon = True
    listener.start()
    return listener
