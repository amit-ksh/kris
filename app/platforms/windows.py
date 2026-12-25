"""Windows control through UI Automation."""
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

    def click(self, element: Element):
        self._focus()
        x, y = self._point(element)
        auto.Click(x, y, waitTime=0.3)

    def type_text(self, element: Element, text: str):
        """Set the value directly where possible, so your own typing cannot mix in, then read it back."""
        if not user32.IsWindow(self.target):
            raise PlatformError("That window has closed.")
        pattern = element.ref.GetPattern(auto.PatternId.ValuePattern)
        if pattern and not pattern.IsReadOnly:
            for _ in range(2):
                pattern.SetValue(text)
                time.sleep(0.15)
                if same_text(pattern.Value, text):
                    return
            raise PlatformError("The field did not keep the text I typed. Please check it.")
        self.click(element)
        keys.type_text(text)

    def press_keys(self, combo: str):
        self._focus()
        keys.press(combo)
        time.sleep(0.3)

    def scroll(self, element, direction: str):
        self._focus()
        if element:
            auto.SetCursorPos(*self._point(element))
        else:
            box = wintypes.RECT()
            user32.GetWindowRect(self.target, ctypes.byref(box))
            auto.SetCursorPos((box.left + box.right) // 2, (box.top + box.bottom) // 2)
        (auto.WheelUp if direction == "up" else auto.WheelDown)(wheelTimes=5, waitTime=0.2)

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
        before = user32.GetForegroundWindow()
        os.startfile(path)
        for _ in range(40):
            time.sleep(0.2)
            now = user32.GetForegroundWindow()
            if now and now != before and pid_of(now) != os.getpid() and self._title(now):
                self.target = now
                time.sleep(0.6)
                return
        raise PlatformError(f"{name} did not open a window.")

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
