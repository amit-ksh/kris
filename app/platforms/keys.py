"""Keyboard input through pynput, shared by both systems."""
import time
from pynput.keyboard import Controller, Key

from .base import PlatformError

ALIASES = {"ctrl": Key.ctrl, "control": Key.ctrl, "alt": Key.alt, "option": Key.alt, "shift": Key.shift,
           "win": Key.cmd, "meta": Key.cmd, "cmd": Key.cmd, "command": Key.cmd, "enter": Key.enter, "return": Key.enter,
           "tab": Key.tab, "esc": Key.esc, "escape": Key.esc, "backspace": Key.backspace, "delete": Key.delete,
           "space": Key.space, "up": Key.up, "down": Key.down, "left": Key.left, "right": Key.right,
           "home": Key.home, "end": Key.end, "pageup": Key.page_up, "pagedown": Key.page_down,
           **{f"f{i}": getattr(Key, f"f{i}") for i in range(1, 13)}}

def press(combo: str):
    parts = [p for p in combo.lower().replace(" ", "").split("+") if p]
    if not parts:
        raise PlatformError("No keys given.")
    keys = []
    for part in parts:
        if part in ALIASES:
            keys.append(ALIASES[part])
        elif len(part) == 1:
            keys.append(part)
        else:
            raise PlatformError(f"Unknown key: {part}")
    board, held = Controller(), []
    try:
        for key in keys:
            board.press(key)
            held.append(key)
            time.sleep(0.02)
    finally:
        for key in reversed(held):
            board.release(key)

def type_text(text: str):
    Controller().type(text)
