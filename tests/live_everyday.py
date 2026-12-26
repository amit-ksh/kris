"""Live test of everyday actions: play on YouTube (throwaway browser profile), volume, playback, window keys and
a screenshot (saved to a temporary folder, checked only for size, then deleted).

    python -m tests.live_everyday

Takes the mouse and plays sound for a few seconds. The volume is put back as it was.
"""
import ctypes
import os
import pathlib
import subprocess
import sys
import tempfile
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-everyday-"))
os.environ["KRIS_HOME"] = str(work / "data")

from PIL import Image

from app import local
from app.agent import Agent
from app.config import Settings
from app.platforms import windows
from app.platforms.files import Files
from tests.live_creative import EDGE, browser, check, close, results

user32 = ctypes.windll.user32


def run(task, platform):
    """As the app does it: the fixed sequence, with no model."""
    provider = local.everyday_steps(task, None)
    assert provider, f"not understood: {task}"
    settings = Settings()
    settings.update({"speak": False, "signed_in": "env"})
    events = []
    agent = Agent(provider, platform, Files({"documents": work, "pictures": work / "pictures"}), settings, events.append)
    status, summary, _ = agent.run(task)
    print(f"   {task!r} -> {status}: {summary[:120].encode('ascii', 'replace').decode()}")
    return status


def buttons(platform):
    """Names of the video player's buttons."""
    import uiautomation as auto
    found, stack, seen = [], [auto.ControlFromHandle(platform.target)], 0
    while stack and seen < 3000:
        control = stack.pop()
        seen += 1
        try:
            if control.ControlTypeName == "ButtonControl" and control.Name:
                found.append(control.Name)
            stack.extend(reversed(control.GetChildren()))
        except Exception:
            continue
    return found


if __name__ == "__main__":
    platform = windows.Windows()
    real_start = windows.os.startfile
    windows.os.startfile = lambda url: browser(url)                  # your own browser is not touched
    before = set(windows.open_windows())
    try:
        status = run("play peacock dance in rain on youtube", platform)
        time.sleep(6)
        with platform.thread():
            title = platform.window_title()
            player = buttons(platform)
            check("youtube: a video page opened", status == "done" and "youtube" in title.lower() and "results" not in title.lower()
                  and not title.lower().startswith("peacock dance in rain - youtube"), title[:80].encode("ascii", "replace").decode())
            playing = any(name.startswith("Pause") for name in player)
            check("youtube: it is playing", playing, str([n for n in player if n.startswith(("Pause", "Play", "Mute", "Unmute"))][:5]))
            run("pause the video", platform)
            time.sleep(2)
            paused = any(name.startswith("Play") and "playlist" not in name.lower() for name in buttons(platform))
            check("media keys: pause stops it", playing and paused)
            run("minimise this window", platform)
            time.sleep(1)
            check("window: minimise", user32.IsIconic(platform.target))
            run("maximise this window", platform)
            time.sleep(1)
            check("window: maximise", user32.IsZoomed(platform.target))
        check("volume: up and back down", run("volume up", platform) == "done" and run("volume down", platform) == "done")
        status = run("take a screenshot", platform)
        saved = list((work / "pictures" / "Kris").glob("screenshot-*.png"))
        size = Image.open(saved[0]).size if saved else (0, 0)
        check("screenshot: saved", status == "done" and size[0] >= 800, f"{size[0]}x{size[1]}")
        for path in saved:
            path.unlink()                                           # it showed your screen
    except Exception as error:
        check("everyday: ran", False, f"{type(error).__name__}: {error}")
    finally:
        windows.os.startfile = real_start
        close([h for h, t in windows.open_windows().items() if h not in before and ("youtube" in t.lower() or "edge" in t.lower())])

    print(f"\n{sum(results.values())}/{len(results)} passed")
    sys.exit(0 if results and all(results.values()) else 1)
