"""Runs the macOS adapter's logic against stand-ins for Apple's libraries.

This catches coding mistakes. It is NOT a test on a Mac.
"""
import importlib
import io
import sys
import types
import unittest
from unittest import mock

def node(role, title="", value="", x=10, y=10, subrole=None, children=()):
    return {"AXRole": role, "AXTitle": title, "AXValue": value, "AXPosition": (x, y), "AXSize": (80, 20),
            "AXSubrole": subrole, "AXChildren": list(children)}

WINDOW = node("AXWindow", "Practice", x=0, y=0, children=[
    node("AXTextField", "Name"),
    node("AXTextField", "Password", "hunter2", y=40, subrole="AXSecureTextField"),
    node("AXButton", "Save", y=70),
])

def stand_ins(pressed, written):
    app = types.SimpleNamespace(processIdentifier=lambda: 4321, localizedName=lambda: "Practice",
                                activateWithOptions_=lambda option: True)
    workspace = types.SimpleNamespace(frontmostApplication=lambda: app, runningApplications=lambda: [app])
    appkit = types.ModuleType("AppKit")
    appkit.NSWorkspace = types.SimpleNamespace(sharedWorkspace=lambda: workspace)
    services = types.ModuleType("ApplicationServices")
    services.AXUIElementCreateApplication = lambda pid: {"AXFocusedWindow": WINDOW}
    services.AXUIElementCopyAttributeValue = lambda element, name, _: (0, element.get(name))
    services.AXUIElementPerformAction = lambda element, action: pressed.append((element["AXTitle"], action)) or 0
    services.AXUIElementSetAttributeValue = lambda element, name, value: written.append((element["AXTitle"], value)) or 0
    services.AXValueGetValue = lambda value, kind, _: (True, types.SimpleNamespace(x=value[0], y=value[1], width=value[0], height=value[1]))
    services.kAXValueCGPointType, services.kAXValueCGSizeType = 1, 2
    quartz = types.ModuleType("Quartz")
    quartz.kCGNullWindowID, quartz.kCGWindowListOptionOnScreenOnly = 0, 1
    quartz.CGWindowListCopyWindowInfo = lambda option, window: [
        {"kCGWindowOwnerPID": 99, "kCGWindowLayer": 0, "kCGWindowNumber": 1, "kCGWindowBounds": {}},
        {"kCGWindowOwnerPID": 4321, "kCGWindowLayer": 0, "kCGWindowNumber": 7,
         "kCGWindowBounds": {"X": 0, "Y": 0, "Width": 200, "Height": 100}}]
    return {"AppKit": appkit, "ApplicationServices": services, "Quartz": quartz}

class MacLogic(unittest.TestCase):
    def setUp(self):
        self.pressed, self.written = [], []
        patch = mock.patch.dict(sys.modules, stand_ins(self.pressed, self.written))
        patch.start()
        self.addCleanup(patch.stop)
        sys.modules.pop("app.platforms.macos", None)
        self.macos = importlib.import_module("app.platforms.macos")
        self.addCleanup(sys.modules.pop, "app.platforms.macos", None)
        self.mac = self.macos.Mac()
        self.mac.remember_target()

    def test_reads_elements_and_hides_password(self):
        snap = self.mac.snapshot()
        self.assertEqual([(e.role, e.name) for e in snap.elements],
                         [("textbox", "Name"), ("textbox", "Password"), ("button", "Save")])
        self.assertNotIn("hunter2", snap.text())

    def test_click_and_type(self):
        name, _, save = self.mac.snapshot().elements
        self.mac.click(save)
        self.mac.type_text(name, "Asha")
        self.assertEqual((self.pressed, self.written), ([("Save", "AXPress")], [("Name", "Asha")]))

    def test_selected_text_skips_password_fields(self):
        from unittest import mock as patcher
        for focused, expected in (({"AXSelectedText": "hello"}, "hello"),
                                  ({"AXSelectedText": "x", "AXSubrole": "AXSecureTextField"}, "")):
            with patcher.patch.object(self.macos, "AXUIElementCreateApplication", lambda pid: {"AXFocusedUIElement": focused}):
                self.assertEqual(self.mac.selected_text(), expected)

    def test_screenshot_uses_only_the_target_window(self):
        from PIL import Image
        commands = []

        def capture(command, **options):
            commands.append(command)
            Image.new("RGB", (400, 200), "white").save(command[-1])

        with mock.patch.object(self.macos.subprocess, "run", capture):
            png = self.mac.screenshot([(10, 10, 20, 20)])
        self.assertEqual(commands[0][commands[0].index("-l") + 1], "7")
        self.assertEqual(Image.open(io.BytesIO(png)).getpixel((30, 30)), (0, 0, 0))

if __name__ == "__main__":
    unittest.main()
