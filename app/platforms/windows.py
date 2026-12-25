"""Windows control through UI Automation."""
import contextlib
import ctypes
import io
import os
import pathlib
import time
from ctypes import wintypes

import uiautomation as auto

from ..safety import pick_app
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

def same_text(a, b) -> bool:
    return (a or "").replace("\r\n", "\n").replace("\r", "\n") == b.replace("\r\n", "\n")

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
    def __init__(self):
        self.target = 0
        self.box = (0, None)        # (window, text box) last used, focused only if keys follow
        self._mine = 0              # tick of the last input Kris itself sent

    def user_active(self, quiet: float = QUIET) -> bool:
        return idle_seconds() < quiet and last_input() > self._mine + 60

    def keep_yours(self, yours):
        """Some apps jump forward when a box is filled or a button pressed. Put your window back."""
        now = user32.GetForegroundWindow()
        if yours and now and now != yours and pid_of(yours) != pid_of(self.target) and pid_of(now) == pid_of(self.target):
            give_back(yours)
            self._mine = now_tick()

    @contextlib.contextmanager
    def undisturbed(self):
        yours = user32.GetForegroundWindow()
        try:
            yield yours
        finally:
            time.sleep(0.05)
            self.keep_yours(yours)

    @contextlib.contextmanager
    def borrowed(self):
        """Take the keyboard and mouse only once you have paused, then hand your window back."""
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
            self._mine = now_tick()
            if yours and pid_of(yours) != pid_of(self.target):
                time.sleep(0.12)            # let the app take the keys first
                give_back(yours)

    def thread(self):
        return auto.UIAutomationInitializerInThread()

    def remember_target(self):
        hwnd = user32.GetForegroundWindow()
        if hwnd and pid_of(hwnd) != os.getpid() and self._title(hwnd) not in ("", "Program Manager"):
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
        return self._title(self.target) + (" [terminal]" if terminal else "")

    def _focus(self):
        if not self.target or not user32.IsWindow(self.target):
            raise PlatformError("No window to work with. Open the app first.")
        if user32.IsIconic(self.target):
            user32.ShowWindow(self.target, 9)
        if pid_of(user32.GetForegroundWindow()) != pid_of(self.target):
            user32.keybd_event(0x12, 0, 0, 0)       # an Alt tap lets us take the foreground
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(self.target)
            time.sleep(0.25)
        if pid_of(user32.GetForegroundWindow()) != pid_of(self.target):
            raise PlatformError("Could not bring the window to the front.")

    def snapshot(self) -> Snapshot:
        if not self.target or not user32.IsWindow(self.target):
            return Snapshot("no window selected", [])
        if user32.IsIconic(self.target):
            user32.ShowWindow(self.target, 4)       # restore without taking the keyboard
        found = self._walk()
        if self._class().startswith("Chrome_WidgetWin"):
            for _ in range(3):                      # browsers build the page's element tree on first request
                if any(e.role == "document" and e.name for e in found):
                    break
                time.sleep(0.8)
                found = self._walk()
        return Snapshot(self._title(self.target), tidy(found))

    def _class(self) -> str:
        kind = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(self.target, kind, 256)
        return kind.value

    def _walk(self) -> list:
        root = auto.ControlFromHandle(self.target)
        found, texts, started = [], 0, time.time()
        stack = [(root, 0)]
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
                        if role in ("textbox", "combobox", "document") and not password:
                            pattern = control.GetPattern(auto.PatternId.ValuePattern)
                            value = (pattern.Value or "") if pattern else ""
                        if role == "text":
                            texts += 1
                        if (role != "text" or (name and texts <= 40)) and (name or value or role in ("textbox", "document", "combobox")):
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
        if under != self.target and pid_of(under) != pid_of(self.target):
            raise PlatformError("That element is covered by another window.")
        return x, y

    def bring_to_front(self):
        self._focus()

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
        return bool(under) and (under == self.target or pid_of(under) == pid_of(self.target))

    def user_did(self, tool, args, element) -> bool:
        """In guide mode: has the person done what was pointed at?"""
        try:
            if tool == "click" and element is not None:
                if not user32.GetAsyncKeyState(0x01) & 0x8000:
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

    def click(self, element: Element):
        """Press it through accessibility, so your mouse and keyboard stay yours."""
        if not user32.IsWindow(self.target):
            raise PlatformError("That window has closed.")
        for pattern_id, action in ((auto.PatternId.InvokePattern, "Invoke"), (auto.PatternId.TogglePattern, "Toggle"),
                                   (auto.PatternId.SelectionItemPattern, "Select"), (auto.PatternId.ExpandCollapsePattern, "Expand")):
            pattern = element.ref.GetPattern(pattern_id)
            if pattern:
                with self.undisturbed():
                    getattr(pattern, action)(waitTime=0)
                    time.sleep(0.12)
                self.box = (0, None)
                return
        if element.role in ("textbox", "document"):
            self.box = (self.target, element)   # typing sets it directly; keys will focus it then
            return
        with self.borrowed():               # no other way: the mouse, for a moment, put back after
            x, y = self._point(element)
            mine = wintypes.POINT()
            user32.GetCursorPos(ctypes.byref(mine))
            try:
                auto.Click(x, y, waitTime=0.15)
            finally:
                user32.SetCursorPos(mine.x, mine.y)

    def type_text(self, element: Element, text: str):
        """Set the value directly where possible, so your own typing cannot mix in, then read it back."""
        if not user32.IsWindow(self.target):
            raise PlatformError("That window has closed.")
        self.box = (self.target, element)           # an Enter that follows belongs here
        pattern = element.ref.GetPattern(auto.PatternId.ValuePattern)
        if pattern and not pattern.IsReadOnly:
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
        found = None
        for attempt in range(40):
            time.sleep(0.2)
            windows = open_windows()
            fresh = [h for h in windows if h not in before]
            found = next((h for h in fresh if named(windows[h])), None)
            if not found and attempt >= 8:          # an app that reuses its window, or names it differently
                found = next((h for h in windows if named(windows[h])), None) or (fresh[0] if fresh and attempt >= 20 else None)
            if found:
                break
        if not found:
            raise PlatformError(f"{name} did not open a window.")
        self.target, self.box = found, (0, None)
        time.sleep(0.3)
        if busy and yours and pid_of(yours) != pid_of(found):
            give_back(yours)                        # you were in the middle of something: stay out of the way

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
