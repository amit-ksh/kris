"""Black-box test: starts the app the way a user does and clicks through the demo.

    python -m tests.live_packaged            # tests dist/Kris/Kris.exe
    python -m tests.live_packaged source     # tests `python -m app`
    python -m tests.live_packaged path\\to\\Kris.exe   # tests an installed copy

No key and no credit: demo mode only. A Kris window appears for a few seconds.
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes

import uiautomation as auto

ROOT = pathlib.Path(__file__).resolve().parents[1]
user32 = ctypes.windll.user32
home = pathlib.Path(tempfile.mkdtemp(prefix="kris-packaged-"))
(home / "settings.json").write_text(json.dumps({"speak": False}), encoding="utf-8")
program = next((a for a in sys.argv[1:] if a.lower().endswith(".exe")), str(ROOT / "dist/Kris/Kris.exe"))
command = [sys.executable, "-m", "app"] if "source" in sys.argv[1:] else [program]
results = {}

def check(name, ok, detail=""):
    results[name] = ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

def window_of(pids):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, title, 64)
        if pid.value in pids and title.value == "Kris" and user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    user32.EnumWindows(each, 0)
    return found[0] if found else 0

def family(pid):
    """The process and its children (a venv's python.exe starts a second one)."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}' | ForEach-Object ProcessId"],
                         capture_output=True, text=True).stdout
    return {pid, *(int(line) for line in out.split() if line.isdigit())}

def controls(hwnd):
    stack = [(auto.ControlFromHandle(hwnd), 0)]
    while stack:
        control, depth = stack.pop()
        yield control
        if depth < 40:
            stack.extend((child, depth + 1) for child in reversed(control.GetChildren()))

def wait_for(hwnd, text, limit=20):
    """The first control whose name contains `text`."""
    end = time.time() + limit
    while time.time() < end:
        try:
            for control in controls(hwnd):
                if text in (control.Name or ""):
                    return control
        except Exception:           # a control vanished while we were reading the tree
            pass
        time.sleep(0.5)
    return None

def press(control):
    pattern = control.GetPattern(auto.PatternId.InvokePattern)
    if pattern:
        pattern.Invoke()
    else:
        control.Click(simulateMove=False)

process = subprocess.Popen(command, cwd=ROOT, env={**os.environ, "KRIS_HOME": str(home), "PYTHONPATH": str(ROOT)})
try:
    hwnd = 0
    for _ in range(60):
        time.sleep(1)
        hwnd = window_of(family(process.pid))
        if hwnd:
            break
    check("app opens its window", bool(hwnd))
    with auto.UIAutomationInitializerInThread():
        steps = [("sign-in screen", "Explore the demo"), ("demo sign-in reaches the screen", "Sort the practice"),
                 ("task shows its approval card", "Approve"), ("approved task reports the result", "Done")]
        time.sleep(3)
        for name, text in steps:
            control = wait_for(hwnd, text)
            check(name, bool(control), text)
            if not control:
                break
            if text != "Done":
                time.sleep(0.8)
                press(control)
        # hide it, then open the app a second time as a user would
        hide = wait_for(hwnd, "Hide Kris", 5)
        if hide:
            press(hide)
            time.sleep(1.5)
            hidden = not user32.IsWindowVisible(hwnd)
            second = subprocess.Popen(command, cwd=ROOT, env={**os.environ, "KRIS_HOME": str(home), "PYTHONPATH": str(ROOT)})
            for _ in range(40):
                time.sleep(0.5)
                if user32.IsWindowVisible(hwnd):
                    break
            try:
                second.wait(timeout=20)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/PID", str(second.pid), "/T", "/F"], capture_output=True)
            check("opening the app again shows the running window", hidden and bool(user32.IsWindowVisible(hwnd)) and second.poll() == 0,
                  f"hidden first={hidden}, second exit={second.poll()}")
finally:
    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)

print(f"\n{sum(results.values())}/{len(results)} passed")
sys.exit(0 if results and all(results.values()) else 1)
