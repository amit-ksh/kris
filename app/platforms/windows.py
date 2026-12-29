"""Windows control through UI Automation."""
import contextlib
import ctypes
import io
import os
import pathlib
import re
import threading
import time
from ctypes import wintypes

import uiautomation as auto

from ..safety import dictation, pick_app
from . import keys
from .base import Element, Platform, PlatformError, Snapshot, tidy

user32 = ctypes.windll.user32
user32.GetAncestor.restype = wintypes.HWND
user32.WindowFromPoint.restype = wintypes.HWND
ROLES = {"ButtonControl": "button", "SplitButtonControl": "button", "EditControl": "textbox", "DocumentControl": "document",
         "ListItemControl": "listitem", "MenuItemControl": "menuitem", "CheckBoxControl": "checkbox", "RadioButtonControl": "radio",
         "ComboBoxControl": "combobox", "HyperlinkControl": "link", "TabItemControl": "tab", "TreeItemControl": "treeitem",
         "SliderControl": "slider", "DataItemControl": "row", "TextControl": "text"}
APPS = {"notepad": "notepad.exe", "calculator": "calc.exe", "paint": "mspaint.exe", "file explorer": "explorer.exe",
        "explorer": "explorer.exe", "snipping tool": "snippingtool.exe"}
LIMIT, BUDGET = 160, 5.0
QUIET = 0.9             # how long you must have paused before Kris borrows the keyboard or mouse

class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("tick", wintypes.DWORD)]

def last_input() -> int:
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(info))
    return info.tick

def now_tick() -> int:
    return ctypes.windll.kernel32.GetTickCount()

def idle_seconds() -> float:
    return ((now_tick() - last_input()) & 0xFFFFFFFF) / 1000

def open_windows() -> dict:
    """Visible, titled windows of other programs: {handle: title}."""
    found = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and pid_of(hwnd) != os.getpid():
            title = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, title, 256)
            if title.value and title.value != "Program Manager":
                found[hwnd] = title.value
        return True

    user32.EnumWindows(each, 0)
    return found

def give_back(hwnd):
    """Return the keyboard to the window you were using."""
    if hwnd and user32.IsWindow(hwnd):
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(hwnd)

def pid_of(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG), ("planes", wintypes.WORD),
                ("bits", wintypes.WORD), ("compression", wintypes.DWORD), ("image", wintypes.DWORD), ("xppm", wintypes.LONG),
                ("yppm", wintypes.LONG), ("used", wintypes.DWORD), ("important", wintypes.DWORD)]

MEDIA = {"mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF, "next": 0xB0, "previous": 0xB1, "play_pause": 0xB3}

def first_video(links: list):
    """Of the links on a YouTube results page, in order, the first real result. A result is followed by
    "Go to channel ..."; advertisements are not. In other languages, fall back to a link that gives a length."""
    for (name, control), (after, _) in zip(links, links[1:]):
        if after.startswith("Go to channel") and not name.startswith("Go to channel"):
            return name, control
    length = re.compile(r"\d+ (seconds?|minutes?|hours?|सेकंड|मिनट|घंटे)", re.I)
    return next(((name, control) for name, control in links if length.search(name)), None)

def overlap(a, b) -> int:
    """The area two rectangles (left, top, right, bottom) share."""
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))

def rect_of(hwnd) -> tuple:
    box = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(box))
    return (box.left, box.top, box.right, box.bottom)

def same_text(a, b) -> bool:
    return (a or "").replace("\r\n", "\n").replace("\r", "\n") == b.replace("\r\n", "\n")

def modifiers_released(limit: float = 3.0) -> bool:
    """A shortcut still held down would turn typed letters into commands."""
    end = time.time() + limit
    while any(user32.GetAsyncKeyState(key) & 0x8000 for key in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
        if time.time() > end:
            return False
        time.sleep(0.03)
    return True

def grab_window(hwnd):
    """Ask the window to draw itself (PrintWindow) into our own bitmap."""
    from PIL import Image
    gdi = ctypes.WinDLL("gdi32")
    user = ctypes.WinDLL("user32")
    handle = ctypes.c_void_p
    for function, result, arguments in (
            (user.GetWindowDC, handle, [handle]), (user.ReleaseDC, ctypes.c_int, [handle, handle]),
            (user.PrintWindow, wintypes.BOOL, [handle, handle, wintypes.UINT]), (user.GetWindowRect, wintypes.BOOL, [handle, handle]),
            (gdi.CreateCompatibleDC, handle, [handle]), (gdi.CreateCompatibleBitmap, handle, [handle, ctypes.c_int, ctypes.c_int]),
            (gdi.SelectObject, handle, [handle, handle]), (gdi.DeleteObject, wintypes.BOOL, [handle]), (gdi.DeleteDC, wintypes.BOOL, [handle]),
            (gdi.GetDIBits, ctypes.c_int, [handle, handle, wintypes.UINT, wintypes.UINT, handle, handle, wintypes.UINT])):
        function.restype, function.argtypes = result, arguments
    box = wintypes.RECT()
    user.GetWindowRect(hwnd, ctypes.byref(box))
    width, height = box.right - box.left, box.bottom - box.top
    if width < 2 or height < 2:
        raise PlatformError("That window has nothing to capture.")
    window_dc = user.GetWindowDC(hwnd)
    memory = gdi.CreateCompatibleDC(window_dc)
    bitmap = gdi.CreateCompatibleBitmap(window_dc, width, height)
    previous = gdi.SelectObject(memory, bitmap)
    try:
        if not user.PrintWindow(hwnd, memory, 2):       # 2 = PW_RENDERFULLCONTENT
            raise PlatformError("That window does not allow screenshots.")
        gdi.SelectObject(memory, previous)
        header = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), width, -height, 1, 32, 0)
        pixels = ctypes.create_string_buffer(width * height * 4)
        gdi.GetDIBits(memory, bitmap, 0, height, pixels, ctypes.byref(header), 0)
        return Image.frombuffer("RGB", (width, height), pixels.raw, "raw", "BGRX", 0, 1).copy(), box
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory)
        user.ReleaseDC(hwnd, window_dc)

class Windows(Platform):
    # shared by every task running at once: one keyboard and mouse, and no two tasks in one window
    working: list = []
    keyboard = threading.RLock()
    opening = threading.Lock()
    popup_owner: dict = {}          # menu or dialog -> the task whose click or key opened it
    _mine = 0                       # tick of the last input Kris itself sent, whichever task sent it

    def __init__(self):
        self.target = 0
        self.box = (0, None)        # (window, text box) last used, focused only if keys follow
        self.return_to = 0          # your window, to go back to once a right-click menu is dealt with

    def claim(self):
        """A task has started here: other tasks keep out of its window."""
        if self not in Windows.working:
            Windows.working.append(self)

    def release(self):
        if self in Windows.working:
            Windows.working.remove(self)
        for hwnd in [h for h, task in Windows.popup_owner.items() if task is self]:
            del Windows.popup_owner[hwnd]

    def taken(self) -> set:
        return {other.target for other in list(Windows.working) if other is not self and other.target}

    def _check_free(self):
        if self.target in self.taken():
            raise PlatformError("Another task is working in that window. Open a different one.")

    def front_window(self):
        """The window you are in, if it is not one of Kris's."""
        hwnd = user32.GetForegroundWindow()
        return hwnd if hwnd and pid_of(hwnd) != os.getpid() and self._title(hwnd) not in ("", "Program Manager") else 0

    def use_window(self, handle):
        self.target, self.box = (handle if handle and handle not in self.taken() else 0), (0, None)

    @contextlib.contextmanager
    def alone(self):
        """One task at a time may move focus, type or click. Stop is still noticed while waiting."""
        while not Windows.keyboard.acquire(timeout=0.2):
            if self.on_wait:
                self.on_wait(True)
        before = self._beside()
        try:
            yield
        finally:
            for hwnd in self._beside() - before:        # whatever just appeared is this task's doing
                Windows.popup_owner[hwnd] = self
            Windows.keyboard.release()

    def _beside(self) -> set:
        """The visible windows of the program being worked in."""
        found, program = set(), pid_of(self.target) if self.target else 0

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if program and user32.IsWindowVisible(hwnd) and pid_of(hwnd) == program:
                found.add(hwnd)
            return True

        user32.EnumWindows(each, 0)
        return found

    def _anothers(self, hwnd, taken) -> bool:
        """Is this menu or dialog part of another task's window?"""
        if hwnd in taken or user32.GetWindow(hwnd, 4) in taken:
            return True
        opener = Windows.popup_owner.get(hwnd)
        if opener is not None:
            return opener is not self
        if user32.GetWindow(hwnd, 4) == self.target:
            return False
        here, mine = rect_of(hwnd), rect_of(self.target)        # no owner to ask: whose window is it on?
        return any(overlap(here, rect_of(other)) > overlap(here, mine) for other in taken)

    def user_active(self, quiet: float = QUIET) -> bool:
        return idle_seconds() < quiet and last_input() > self._mine + 60

    def keep_yours(self, yours):
        """Some apps jump forward when a box is filled or a button pressed. Put your window back."""
        now = user32.GetForegroundWindow()
        if yours and now and now != yours and pid_of(yours) != pid_of(self.target) and pid_of(now) == pid_of(self.target):
            give_back(yours)
            Windows._mine = now_tick()

    @contextlib.contextmanager
    def undisturbed(self):
        with self.alone():
            yours = user32.GetForegroundWindow()
            try:
                yield yours
            finally:
                time.sleep(0.05)
                self.keep_yours(yours)

    @contextlib.contextmanager
    def borrowed(self, keep: bool = False):
        """Take the keyboard and mouse only once you have paused, then hand your window back."""
        with self.alone(), self._borrow(keep):
            yield

    @contextlib.contextmanager
    def _borrow(self, keep: bool):
        started, told = time.time(), False
        while self.user_active():
            if self.on_wait:
                self.on_wait(True)          # also where Stop is noticed
            told = True
            if time.time() - started > 60:
                raise PlatformError("You have been busy for a minute, so I did not interrupt. Ask me again when ready.")
            time.sleep(0.15)
        if told and self.on_wait:
            self.on_wait(False)
        yours = user32.GetForegroundWindow()
        self._focus()
        try:
            yield
        finally:
            Windows._mine = now_tick()
            if yours and pid_of(yours) != pid_of(self.target):
                time.sleep(0.12)            # let the app take the keys first
                if keep:
                    self.return_to = yours  # an open menu would close if the window lost focus
                else:
                    give_back(yours)

    def thread(self):
        return auto.UIAutomationInitializerInThread()

    @contextlib.contextmanager
    def without_focus(self, window: int):
        """While this lasts, showing the window cannot take the keyboard. Qt's own setting for that is not enough for a web view."""
        style = user32.GetWindowLongW(window, -20)                  # GWL_EXSTYLE
        user32.SetWindowLongW(window, -20, style | 0x08000000)      # WS_EX_NOACTIVATE
        try:
            yield
        finally:
            user32.SetWindowLongW(window, -20, style)               # a click on Kris may take it again

    def release_target(self):
        """Forget the window: a task nobody is watching must open what it needs, not use yours."""
        self.target, self.box = 0, (0, None)

    def remember_target(self):
        hwnd = self.front_window()
        if hwnd and hwnd not in self.taken():
            self.target = hwnd

    @staticmethod
    def _title(hwnd) -> str:
        buffer = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buffer, 512)
        return buffer.value

    def window_title(self) -> str:
        if not self.target:
            return ""
        terminal = self._class() in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty", "PuTTY")
        files = self._class() in ("CabinetWClass", "Progman", "WorkerW")     # opening something here can run it
        return self._title(self.target) + (" [terminal]" if terminal else " [files]" if files else "")

    def _ours(self, hwnd) -> bool:
        """The target itself or something it opened. Sharing a process is not enough: every Explorer
        window and the taskbar are one process."""
        return bool(hwnd) and (hwnd == self.target or hwnd in self._popups() or user32.GetWindow(hwnd, 4) == self.target)

    def _focus(self):
        if not self.target or not user32.IsWindow(self.target):
            raise PlatformError("No window to work with. Open the app first.")
        self._check_free()
        if user32.IsIconic(self.target):
            user32.ShowWindow(self.target, 9)
        if not self._ours(user32.GetForegroundWindow()):
            user32.keybd_event(0x12, 0, 0, 0)       # an Alt tap lets us take the foreground
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(self.target)
            time.sleep(0.25)
        if pid_of(user32.GetForegroundWindow()) != pid_of(self.target):
            raise PlatformError("Could not bring the window to the front.")

    def snapshot(self) -> Snapshot:
        if not self.target or not user32.IsWindow(self.target):
            return Snapshot("no window selected", [])
        self._check_free()
        if user32.IsIconic(self.target):
            user32.ShowWindow(self.target, 4)       # restore without taking the keyboard
        found = self._walk()
        if self._class().startswith("Chrome_WidgetWin"):
            for _ in range(3):                      # browsers build the page's element tree on first request
                if any(e.role == "document" and e.name for e in found):
                    break
                time.sleep(0.8)
                found = self._walk()
        elif self._class() == "ApplicationFrameWindow":
            for _ in range(6):                      # Store apps show a bare title bar for a moment after opening
                if len(found) > 4:
                    break
                time.sleep(0.5)
                found = self._walk()
        return Snapshot(self._title(self.target), tidy(found))

    def _class(self) -> str:
        kind = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(self.target, kind, 256)
        return kind.value

    def _popups(self) -> list:
        """Menus, drop-downs and dialogs the target has opened: separate windows that are part of it."""
        found, taken = [], self.taken()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if self._anothers(hwnd, taken):
                return True
            if hwnd != self.target and user32.IsWindowVisible(hwnd) and pid_of(hwnd) == pid_of(self.target):
                kind = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, kind, 256)
                if kind.value == "#32768" or "popup" in kind.value.lower() or user32.GetWindow(hwnd, 4) == self.target:
                    found.append(hwnd)
            return True

        user32.EnumWindows(each, 0)
        return found

    def _walk(self) -> list:
        found, texts, started = [], 0, time.time()
        stack = [(auto.ControlFromHandle(self.target), 0)]
        for hwnd in self._popups():                 # on top of the stack, so an open menu is read first
            stack.append((auto.ControlFromHandle(hwnd), 0))
        while stack and len(found) < LIMIT and time.time() - started < BUDGET:
            control, depth = stack.pop()
            try:
                if depth:
                    role = ROLES.get(control.ControlTypeName)
                    box = control.BoundingRectangle
                    width, height = box.right - box.left, box.bottom - box.top
                    if role and width > 2 and height > 2 and not control.IsOffscreen:
                        name = (control.Name or "").strip()
                        password = bool(control.GetPropertyValue(auto.PropertyId.IsPasswordProperty))
                        value = ""
                        if role in ("textbox", "combobox", "document", "row") and not password:
                            pattern = control.GetPattern(auto.PatternId.ValuePattern)
                            value = (pattern.Value or "") if pattern else ""
                        if role == "text":
                            texts += 1
                        if (role != "text" or (name and texts <= 40)) and (name or value or role in ("textbox", "document", "combobox", "row")):
                            found.append(Element(len(found) + 1, role, name, value, password, (box.left, box.top, width, height), control))
                if depth < 40:
                    stack.extend((child, depth + 1) for child in reversed(control.GetChildren()))
            except Exception:       # controls can vanish while we walk the tree
                continue
        return found

    def _point(self, element: Element):
        """Centre of the element, only if the target app is really what is under it."""
        box = element.ref.BoundingRectangle
        x, y = (box.left + box.right) // 2, (box.top + box.bottom) // 2
        under = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)     # GA_ROOT
        if not self._ours(under):
            raise PlatformError("That element is covered by another window.")
        return x, y

    def bring_to_front(self):
        self._focus()

    def typing_spot(self):
        """The text box you are in, if it is one dictation may type into."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd or pid_of(hwnd) == os.getpid():
            return None, "Click in a text box in another app first."
        kind = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, kind, 256)
        shell = kind.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "mintty", "PuTTY")
        try:
            control = auto.GetFocusedControl()
            password = bool(control.GetPropertyValue(auto.PropertyId.IsPasswordProperty))
            pattern = control.GetPattern(auto.PatternId.ValuePattern)
            editable = (control.ControlTypeName in ("EditControl", "ComboBoxControl", "DocumentControl", "DataItemControl")
                        and not (pattern and pattern.IsReadOnly))
            why = dictation(self._title(hwnd) + (" [terminal]" if shell else ""), control.Name or "", password, editable)
        except Exception:           # if the box cannot be inspected, it cannot be trusted
            return None, "I could not check that box, so I did not type."
        return (None, why) if why else (hwnd, "")

    def dictate(self, spot, text: str):
        if not modifiers_released():
            raise PlatformError("A shortcut key stayed down, so I did not type.")
        now, why = self.typing_spot()           # they may have moved since they started speaking
        if now != spot:
            raise PlatformError(why or "You moved to another window, so I did not type.")
        keys.type_text(text)

    def selected_text(self):
        """Read through accessibility, never by copying, so nothing on the clipboard changes."""
        if not self.target or user32.GetForegroundWindow() != self.target:
            return None
        try:
            control = auto.GetFocusedControl()
            if not control or control.GetPropertyValue(auto.PropertyId.IsPasswordProperty):
                return ""
            pattern = control.GetPattern(auto.PatternId.TextPattern)
            if not pattern:
                return ""
            return "".join(part.GetText(-1) for part in pattern.GetSelection()).replace("\r\n", "\n").replace("\r", "\n")[:20000]
        except Exception:
            return ""

    def visible(self, rect) -> bool:
        """Is the target really what you see at this spot, or is it behind your own window?"""
        x, y, w, h = (int(v) for v in rect)
        under = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x + w // 2, y + h // 2)), 2)
        return self._ours(under)

    def user_did(self, tool, args, element) -> bool:
        """In guide mode: has the person done what was pointed at?"""
        try:
            if tool == "click" and element is not None:
                if not user32.GetAsyncKeyState(0x02 if args.get("how") == "right" else 0x01) & 0x8000:
                    return False
                at = wintypes.POINT()
                user32.GetCursorPos(ctypes.byref(at))
                x, y, w, h = element.rect
                return x <= at.x <= x + w and y <= at.y <= y + h
            if tool == "type_text" and element is not None:
                wanted = str(args.get("text", "")).strip().casefold()
                pattern = element.ref.GetPattern(auto.PatternId.ValuePattern)
                return bool(wanted and pattern) and wanted in (pattern.Value or "").casefold()
            if tool == "open_app":
                front = user32.GetForegroundWindow()
                wanted = str(args.get("name", "")).strip().lower()
                return bool(wanted and front) and pid_of(front) != os.getpid() and wanted in self._title(front).lower()
        except Exception:               # the thing being watched went away
            return False
        return False

    def follow_user(self, tool, args):
        """They may have opened an app or a dialog; carry on in that window."""
        if tool == "open_app":
            wanted = str(args.get("name", "")).strip().lower()
            found = next((h for h, title in open_windows().items() if wanted and wanted in title.lower()), None)
            if found:
                self.target, self.box = found, (0, None)
            return
        front = user32.GetForegroundWindow()
        if front and self.target and pid_of(front) == pid_of(self.target):
            self.target = front

    def window_rect(self):
        if not self.target or not user32.IsWindow(self.target):
            return None
        box = wintypes.RECT()
        user32.GetWindowRect(self.target, ctypes.byref(box))
        return (box.left, box.top, box.right - box.left, box.bottom - box.top)

    def click(self, element: Element, how: str = "single"):
        """Press it through accessibility where possible, so your mouse and keyboard stay yours."""
        if not user32.IsWindow(self.target):
            raise PlatformError("That window has closed.")
        self._check_free()
        if how in ("double", "right"):                      # only a real mouse can do these
            return self._mouse(element, how)
        # on a list, tree or grid item "press" means open it, so a single click only selects
        item = element.role in ("listitem", "treeitem", "row")
        wanted = ((auto.PatternId.SelectionItemPattern, "Select"), (auto.PatternId.InvokePattern, "Invoke"),
                  (auto.PatternId.TogglePattern, "Toggle"), (auto.PatternId.ExpandCollapsePattern, "Expand"))
        if not item:
            wanted = (wanted[1], wanted[2], wanted[0], wanted[3])
        for pattern_id, action in wanted:
            pattern = element.ref.GetPattern(pattern_id)
            if pattern:
                with self.undisturbed():
                    getattr(pattern, action)(waitTime=0)
                    time.sleep(0.12)
                self.box = (0, None) if not item else (self.target, element)   # Enter or typing follows the selection
                if self.return_to:                          # the menu has been used: back to your window
                    self.keep_yours(self.return_to)
                    self.return_to = 0
                return
        if element.role in ("textbox", "document"):
            self.box = (self.target, element)               # typing sets it directly; keys will focus it then
            return
        self._mouse(element, "single")

    def _mouse(self, element: Element, how: str):
        with self.borrowed(keep=how == "right"):
            x, y = self._point(element)
            mine = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(mine))
            try:
                if how == "right":
                    auto.RightClick(x, y, waitTime=0.3)
                else:
                    auto.Click(x, y, waitTime=0.05)
                    if how == "double":
                        auto.Click(x, y, waitTime=0.3)
            finally:
                user32.SetCursorPos(mine.x, mine.y)
        self.box = (0, None)

    def type_text(self, element: Element, text: str):
        """Set the value directly where possible, so your own typing cannot mix in, then read it back."""
        if not user32.IsWindow(self.target):
            raise PlatformError("That window has closed.")
        self._check_free()
        self.box = (self.target, element)           # an Enter that follows belongs here
        pattern = element.ref.GetPattern(auto.PatternId.ValuePattern)
        if element.role == "row":
            return self._type_cell(element, pattern, text)
        if pattern and not pattern.IsReadOnly:
            with self.alone():
                return self._set_value(pattern, text)
        with self.borrowed():
            element.ref.SetFocus()
            step = max(1, len(text) // 60)
            for start in range(0, len(text), step):
                if pid_of(user32.GetForegroundWindow()) != pid_of(self.target):
                    raise PlatformError("Another window came to the front, so I stopped typing.")
                keys.type_text(text[start:start + step])
                if self.on_type:
                    self.on_type(text[:start + step])
                time.sleep(0.01)

    def _set_value(self, pattern, text: str):
        before = pattern.Value
        yours = user32.GetForegroundWindow()
        try:
            if self.on_type and len(text) <= 800:       # write it where you can watch
                steps = min(len(text), 18)
                for i in range(1, steps):
                    part = text[:len(text) * i // steps]
                    pattern.SetValue(part, waitTime=0)
                    self.keep_yours(yours)
                    self.on_type(part)
                    time.sleep(0.02)
            for _ in range(2):
                pattern.SetValue(text, waitTime=0)
                time.sleep(0.06)
                self.keep_yours(yours)
                if same_text(pattern.Value, text):
                    return
        except PlatformError:
            raise
        except BaseException:
            pattern.SetValue(before, waitTime=0)        # stopped half way: put the old text back
            raise
        raise PlatformError("The field did not keep the text I typed. Please check it.")

    def _type_cell(self, element: Element, pattern, text: str):
        """Spreadsheet cells: set the value if the app honours it, otherwise select the cell and type."""
        def holds():
            value = (pattern.Value or "") if pattern else ""
            return same_text(value, text) or same_text(element.ref.Name or "", text)

        if pattern and not pattern.IsReadOnly:
            with self.undisturbed():
                pattern.SetValue(text, waitTime=0)
                time.sleep(0.1)
            if holds():
                return
        with self.borrowed():
            select = element.ref.GetPattern(auto.PatternId.SelectionItemPattern)
            if select:
                select.Select(waitTime=0)
            element.ref.SetFocus()
            keys.type_text(text)
            keys.press("enter")
            time.sleep(0.2)
        if not holds():
            raise PlatformError("The cell did not keep the text I typed. Please check it.")

    def press_keys(self, combo: str):
        with self.borrowed():
            window, box = self.box
            if box is not None and window == self.target:
                try:
                    box.ref.SetFocus()
                except Exception:           # it has gone; the window keeps its own focus
                    self.box = (0, None)
            keys.press(combo)

    def _scrollable(self):
        stack, seen = [auto.ControlFromHandle(self.target)], 0
        while stack and seen < 250:
            control = stack.pop(0)
            seen += 1
            try:
                pattern = control.GetPattern(auto.PatternId.ScrollPattern)
                if pattern and pattern.VerticallyScrollable:
                    return pattern
                stack.extend(control.GetChildren())
            except Exception:
                continue
        return None

    def scroll(self, element, direction: str):
        pattern = self._scrollable()
        if pattern:                         # scrolls in the background
            amount = auto.ScrollAmount.LargeDecrement if direction == "up" else auto.ScrollAmount.LargeIncrement
            pattern.Scroll(auto.ScrollAmount.NoAmount, amount, waitTime=0)
            time.sleep(0.1)
            return
        with self.borrowed():
            mine = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(mine))
            box = wintypes.RECT()
            user32.GetWindowRect(self.target, ctypes.byref(box))
            auto.SetCursorPos((box.left + box.right) // 2, (box.top + box.bottom) // 2)
            (auto.WheelUp if direction == "up" else auto.WheelDown)(wheelTimes=5, waitTime=0.1)
            user32.SetCursorPos(mine.x, mine.y)

    def open_app(self, name: str):
        with Windows.opening:                   # two tasks must not grab the same new window
            self._open_app(name)

    def _open_app(self, name: str):
        wanted = name.strip().lower()
        path = APPS.get(wanted)
        if not path:
            menus = [pathlib.Path(os.environ.get(v, "")) / "Microsoft/Windows/Start Menu/Programs" for v in ("APPDATA", "PROGRAMDATA")]
            links = {p.stem: p for m in menus if m.is_dir() for p in m.rglob("*.lnk")}
            chosen = pick_app(wanted, list(links))
            if not chosen:
                raise PlatformError(f"I could not find an app called {name}.")
            path = str(links[chosen])
        yours = user32.GetForegroundWindow()
        busy = self.work_mode == "background" or (self.work_mode == "auto" and self.user_active(2.0))
        before = set(open_windows())
        wanted_title = wanted.removesuffix(".exe")

        def named(title):
            return wanted_title in title.lower()

        os.startfile(path)
        found, taken = None, self.taken()
        for attempt in range(40):
            time.sleep(0.2)
            windows = {h: title for h, title in open_windows().items() if h not in taken}
            fresh = [h for h in windows if h not in before]
            found = next((h for h in fresh if named(windows[h])), None)
            if not found and attempt >= 8:          # an app that reuses its window, or names it differently
                found = next((h for h in windows if named(windows[h])), None) or (fresh[0] if fresh and attempt >= 20 else None)
            if found:
                break
        if not found:
            busy_there = any(wanted_title in title.lower() for h, title in open_windows().items() if h in taken)
            raise PlatformError(f"Another task is using {name}. Wait for it, or use a different app." if busy_there
                                else f"{name} did not open a window.")
        self.target, self.box = found, (0, None)
        time.sleep(0.3)
        if busy and yours and pid_of(yours) != pid_of(found):
            give_back(yours)                        # you were in the middle of something: stay out of the way

    def open_url(self, url: str):
        with Windows.opening:
            before = user32.GetForegroundWindow()
            taken = self.taken()
            os.startfile(url)
            for attempt in range(50):
                time.sleep(0.2)
                front = self.front_window()
                kind = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(front, kind, 256)
                browser = kind.value.startswith(("Chrome_WidgetWin", "MozillaWindowClass"))
                if front and front not in taken and browser and (front != before or attempt >= 10):
                    self.target, self.box = front, (0, None)
                    time.sleep(2.0)             # the page needs a moment to draw itself
                    return
        raise PlatformError("The browser did not come forward with that page.")

    def _links(self) -> list:
        """Every named link in the window, in page order."""
        found, stack, seen, started = [], [auto.ControlFromHandle(self.target)], 0, time.time()
        while stack and seen < 3000 and time.time() - started < 8:
            control = stack.pop()
            seen += 1
            try:
                if control.ControlTypeName == "HyperlinkControl" and control.Name:
                    found.append((control.Name.strip(), control))
                stack.extend(reversed(control.GetChildren()))
            except Exception:
                continue
        return found

    def play(self, url: str, stopped=lambda: False) -> str:
        """Open YouTube's results and start the first video. Returns its title, or "" if none could be picked."""
        self.open_url(url)
        for _ in range(8):                      # the results fill in over a few seconds
            if stopped():
                return ""
            picked = first_video(self._links())
            if picked:
                name, control = picked
                pattern = control.GetPattern(auto.PatternId.InvokePattern)
                if pattern:
                    with self.undisturbed():
                        pattern.Invoke(waitTime=0)
                    return name[:120]
            time.sleep(1.0)
        return ""

    def control(self, action: str):
        """Media keys go to Windows itself; they need no window and move no focus."""
        if action in MEDIA:
            for _ in range(5 if action.startswith("volume") else 1):        # five steps is ten percent
                user32.keybd_event(MEDIA[action], 0, 1, 0)
                user32.keybd_event(MEDIA[action], 0, 3, 0)
                time.sleep(0.02)
        elif action == "show_desktop":
            with self.alone():
                keys.press("win+d")
        elif action in ("minimize", "maximize"):
            hwnd = self.target
            if not hwnd or not user32.IsWindow(hwnd):
                raise PlatformError("There is no window to do that to.")
            user32.ShowWindow(hwnd, 6 if action == "minimize" else 3)
        else:
            raise PlatformError(f"I do not know how to {action}.")

    def save_screen(self, folder) -> pathlib.Path:
        """A picture of the whole screen, kept on this computer and sent nowhere."""
        from PIL import ImageGrab
        folder = pathlib.Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target, number = folder / f"screenshot-{stamp}.png", 1
        while target.exists():
            number += 1
            target = folder / f"screenshot-{stamp}-{number}.png"
        ImageGrab.grab(all_screens=True).save(target)
        return target

    def open_file(self, path):
        if not pathlib.Path(path).is_file():
            raise PlatformError("That file does not exist.")
        os.startfile(str(path))

    def canvas(self) -> tuple:
        """Where a picture can go: (x, y, width, height) on screen."""
        window = self.window_rect()
        if not window:
            raise PlatformError("No window to draw in. Open the drawing app first.")
        x, y, w, h = window
        if self._class().startswith(("Chrome_WidgetWin", "MozillaWindowClass")):
            page = max((e.rect for e in self.snapshot().elements if e.role == "document"), key=lambda r: r[2] * r[3], default=window)
            px, py, pw, ph = page
            return (px + pw * 27 // 100, py + ph * 20 // 100, pw * 50 // 100, ph * 64 // 100)     # clear of side panels and toolbars
        stack, seen = [auto.ControlFromHandle(self.target)], 0
        while stack and seen < 400:
            control = stack.pop(0)
            seen += 1
            try:
                named = f"{control.AutomationId} {control.Name} {control.ClassName}".lower()
                box = control.BoundingRectangle
                if "canvas" in named and box.right - box.left > 150 and box.bottom - box.top > 150:
                    left, top = max(box.left, x), max(box.top, y)
                    right, bottom = min(box.right, x + w), min(box.bottom, y + h)
                    margin = min(right - left, bottom - top) // 20
                    return (left + margin, top + margin, right - left - 2 * margin, bottom - top - 2 * margin)
                stack.extend(control.GetChildren())
            except Exception:
                continue
        return (x + w * 15 // 100, y + h * 28 // 100, w * 70 // 100, h * 60 // 100)

    def _take_the_pen(self):
        """Choose the free-drawing tool, so a drag draws a line and not a selection box or a shape."""
        title = self._title(self.target).lower()
        if "excalidraw" in title:
            keys.press("7")
        elif title.endswith("paint"):
            pencil = next((e for e in self.snapshot().elements if e.name == "Pencil" and e.role == "button"), None)
            if pencil:
                self.click(pencil)
        time.sleep(0.3)

    def draw(self, strokes: list, stopped=lambda: False):
        """Hold the left button and move along each stroke. Lets go and stops if you move the mouse."""
        def move(x, y):
            left, top = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
            width, height = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
            user32.mouse_event(0x0001 | 0x8000 | 0x4000, (x - left) * 65535 // max(1, width - 1), (y - top) * 65535 // max(1, height - 1), 0, 0)

        def check_still(x, y):
            at = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(at))
            if abs(at.x - x) > 4 or abs(at.y - y) > 4:
                raise PlatformError("You moved the mouse, so I stopped drawing.")

        with self.borrowed():
            self._take_the_pen()
            mine = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(mine))
            try:
                for stroke in strokes:
                    if stopped():
                        return
                    under = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(*stroke[0])), 2)
                    if not self._ours(under):
                        raise PlatformError("Something is covering the drawing area.")
                    move(*stroke[0])
                    time.sleep(0.03)
                    user32.mouse_event(0x0002, 0, 0, 0, 0)          # left button down
                    try:
                        here = stroke[0]
                        for there in stroke[1:]:
                            steps = max(1, int(max(abs(there[0] - here[0]), abs(there[1] - here[1])) / 12))
                            for i in range(1, steps + 1):
                                x = here[0] + (there[0] - here[0]) * i // steps
                                y = here[1] + (there[1] - here[1]) * i // steps
                                move(x, y)
                                time.sleep(0.006)
                                check_still(x, y)
                            here = there
                            if stopped():
                                return
                    finally:
                        user32.mouse_event(0x0004, 0, 0, 0, 0)      # and always up again
                        time.sleep(0.03)
                    Windows._mine = now_tick()
            finally:
                user32.SetCursorPos(mine.x, mine.y)

    def screenshot(self, hide: list) -> bytes:
        """Only the target window's own pixels, even if other windows are on top of it."""
        from PIL import ImageDraw
        image, box = grab_window(self.target)
        draw = ImageDraw.Draw(image)
        for x, y, w, h in hide:             # password fields never leave the computer
            draw.rectangle([x - box.left, y - box.top, x - box.left + w, y - box.top + h], fill="black")
        image.thumbnail((1600, 1600))
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
