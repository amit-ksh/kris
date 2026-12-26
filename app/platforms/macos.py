"""macOS control through the Accessibility API. NOT YET TESTED on a real Mac."""
import io
import os
import subprocess
import tempfile
import time

from AppKit import NSWorkspace
from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementPerformAction,
                                 AXUIElementSetAttributeValue, AXValueGetValue, kAXValueCGPointType, kAXValueCGSizeType)

from ..safety import dictation
from . import keys
from .base import Element, Platform, PlatformError, Snapshot

ROLES = {"AXButton": "button", "AXTextField": "textbox", "AXTextArea": "textbox", "AXCheckBox": "checkbox",
         "AXRadioButton": "radio", "AXPopUpButton": "combobox", "AXLink": "link", "AXMenuItem": "menuitem",
         "AXRow": "row", "AXStaticText": "text", "AXTab": "tab"}

def attr(node, name):
    error, value = AXUIElementCopyAttributeValue(node, name, None)
    return None if error else value

class Mac(Platform):
    def __init__(self):
        self.pid, self.name = 0, ""

    def remember_target(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app and app.processIdentifier() != os.getpid():
            self.pid, self.name = app.processIdentifier(), str(app.localizedName())

    def front_window(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return (app.processIdentifier(), str(app.localizedName())) if app and app.processIdentifier() != os.getpid() else 0

    def use_window(self, handle):
        self.pid, self.name = handle or (0, "")

    def release_target(self):
        self.pid, self.name = 0, ""

    def window_title(self) -> str:
        return self.name + (" [files]" if self.name == "Finder" else "")     # opening there can run things

    def _focus(self):
        for app in NSWorkspace.sharedWorkspace().runningApplications():
            if app.processIdentifier() == self.pid:
                app.activateWithOptions_(2)
                time.sleep(0.2)
                return
        raise PlatformError("No app to work with. Open it first.")

    def snapshot(self) -> Snapshot:
        if not self.pid:
            return Snapshot("no window selected", [])
        self._focus()
        root = attr(AXUIElementCreateApplication(self.pid), "AXFocusedWindow")
        found, stack, started = [], [(root, 0)], time.time()
        while root and stack and len(found) < 160 and time.time() - started < 5:
            node, depth = stack.pop()
            role = ROLES.get(attr(node, "AXRole"))
            position, size = attr(node, "AXPosition"), attr(node, "AXSize")
            if role and position and size:
                _, point = AXValueGetValue(position, kAXValueCGPointType, None)
                _, extent = AXValueGetValue(size, kAXValueCGSizeType, None)
                password = attr(node, "AXSubrole") == "AXSecureTextField"
                name = str(attr(node, "AXTitle") or attr(node, "AXDescription") or "")
                value = "" if password else str(attr(node, "AXValue") or "")
                if role == "text":
                    name, value = name or value, ""
                if name or value or role == "textbox":
                    found.append(Element(len(found) + 1, role, name, value, password, (point.x, point.y, extent.width, extent.height), node))
            if depth < 25:
                stack.extend((c, depth + 1) for c in reversed(attr(node, "AXChildren") or []))
        return Snapshot(self.name, found)

    def bring_to_front(self):
        self._focus()

    def typing_spot(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if not app or app.processIdentifier() == os.getpid():
            return None, "Click in a text box in another app first."
        focused = attr(AXUIElementCreateApplication(app.processIdentifier()), "AXFocusedUIElement")
        if not focused:
            return None, "Click in a text box first, then hold the shortcut."
        name = str(app.localizedName())
        label = str(attr(focused, "AXTitle") or attr(focused, "AXDescription") or "")
        why = dictation(name + (" [terminal]" if name in ("Terminal", "iTerm2") else ""), label,
                        attr(focused, "AXSubrole") == "AXSecureTextField",
                        attr(focused, "AXRole") in ("AXTextField", "AXTextArea", "AXComboBox"))
        return (None, why) if why else (app.processIdentifier(), "")

    def dictate(self, spot, text):
        time.sleep(0.4)                     # let the shortcut keys come up
        now, why = self.typing_spot()
        if now != spot:
            raise PlatformError(why or "You moved to another window, so I did not type.")
        keys.type_text(text)

    def selected_text(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if not self.pid or not app or app.processIdentifier() != self.pid:
            return None
        focused = attr(AXUIElementCreateApplication(self.pid), "AXFocusedUIElement")
        if not focused or attr(focused, "AXSubrole") == "AXSecureTextField":
            return ""
        return str(attr(focused, "AXSelectedText") or "")[:20000]

    def window_rect(self):
        root = attr(AXUIElementCreateApplication(self.pid), "AXFocusedWindow") if self.pid else None
        position, size = (attr(root, "AXPosition"), attr(root, "AXSize")) if root else (None, None)
        if not position or not size:
            return None
        _, point = AXValueGetValue(position, kAXValueCGPointType, None)
        _, extent = AXValueGetValue(size, kAXValueCGSizeType, None)
        return (point.x, point.y, extent.width, extent.height)

    def click(self, element, how="single"):
        self._focus()
        if how != "single":
            from pynput.mouse import Button, Controller
            mouse = Controller()
            x, y, w, h = element.rect
            mouse.position = (x + w / 2, y + h / 2)
            return mouse.click(Button.right) if how == "right" else mouse.click(Button.left, 2)
        if AXUIElementPerformAction(element.ref, "AXPress"):
            from pynput.mouse import Button, Controller
            mouse = Controller()
            x, y, w, h = element.rect
            mouse.position = (x + w / 2, y + h / 2)
            mouse.click(Button.left)

    def type_text(self, element, text):
        self._focus()
        if AXUIElementSetAttributeValue(element.ref, "AXValue", text):
            self.click(element)
            keys.type_text(text)

    def press_keys(self, combo):
        self._focus()
        keys.press(combo)

    def scroll(self, element, direction):
        from pynput.mouse import Controller
        self._focus()
        mouse = Controller()
        if element:
            x, y, w, h = element.rect
            mouse.position = (x + w / 2, y + h / 2)
        mouse.scroll(0, 5 if direction == "up" else -5)

    def open_app(self, name):
        if subprocess.run(["/usr/bin/open", "-a", name], capture_output=True).returncode:
            raise PlatformError(f"I could not find an app called {name}.")
        time.sleep(1.5)
        self.remember_target()

    def screenshot(self, hide):
        """Only the target app's front window, never the whole screen."""
        from PIL import Image, ImageDraw
        from Quartz import CGWindowListCopyWindowInfo, kCGNullWindowID, kCGWindowListOptionOnScreenOnly
        self._focus()
        window = next((w for w in CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID)
                       if w.get("kCGWindowOwnerPID") == self.pid and w.get("kCGWindowLayer") == 0), None)
        if not window:
            raise PlatformError("No window to capture.")
        bounds = window["kCGWindowBounds"]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "window.png")
            subprocess.run(["/usr/sbin/screencapture", "-x", "-o", "-l", str(window["kCGWindowNumber"]), path], check=True)
            image = Image.open(path).convert("RGB")
        scale = image.width / bounds["Width"]
        draw = ImageDraw.Draw(image)
        for x, y, w, h in hide:
            x, y = x - bounds["X"], y - bounds["Y"]
            draw.rectangle([x * scale, y * scale, (x + w) * scale, (y + h) * scale], fill="black")
        image.thumbnail((1600, 1600))
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
