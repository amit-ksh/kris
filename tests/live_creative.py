"""Live test of drawing: real Paint, real Excalidraw in a throwaway browser profile, and opening a web address.

    python -m tests.live_creative [screenshot-folder] [paint] [excalidraw]

Takes the mouse: do not touch it while it runs. Skips Paint if a Paint window is already open, so it never
draws on your work. Only the windows it opens are read. Uses a little Sarvam credit.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-creative-"))
os.environ["KRIS_HOME"] = str(work / "data")

from PIL import Image

from app import local, secrets
from app.agent import Agent
from app.config import Settings
from app.platforms import windows
from app.platforms.files import Files, known_folders
from app.providers import Provider

shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else work
only = set(sys.argv[2:])
EDGE = next((p for p in (pathlib.Path(os.environ.get(v, "")) / "Microsoft/Edge/Application/msedge.exe"
                         for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.is_file()), None)
results = {}


def check(name, ok, detail=""):
    results[name] = bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)


def titled(part):
    return [hwnd for hwnd, title in windows.open_windows().items() if part.lower() in title.lower()]


def browser(url):
    profile = work / "edge-profile"
    return subprocess.Popen([str(EDGE), f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                             "--disable-sync", "--new-window", url])


def picture(platform, name):
    """A screenshot of the target window only."""
    path = shots / f"{name}.png"
    path.write_bytes(platform.screenshot([]))
    return path


def ink(platform):
    """How much of the drawing area is not the background."""
    import io
    image = Image.open(io.BytesIO(platform.screenshot([]))).convert("L")
    x, y, w, h = platform.canvas()
    wx, wy, ww, wh = platform.window_rect()
    scale = image.width / ww
    part = image.crop((int((x - wx) * scale), int((y - wy) * scale), int((x - wx + w) * scale), int((y - wy + h) * scale)))
    levels = part.histogram()
    common = max(range(256), key=levels.__getitem__)
    return sum(n for level, n in enumerate(levels) if abs(level - common) > 60) / max(1, part.width * part.height)


def run(task, platform, expected=("Open https://excalidraw.com",)):
    """A real task with the real model. Only the approvals this test expects are given."""
    seen = []
    settings = Settings()
    settings.update({"speak": False, "signed_in": "env"})
    model = Provider("sarvam", key=secrets.env_key())
    model = local.drawing_steps(task, "", model) or model                   # as the app does
    agent = Agent(model, platform, Files({"documents": work, "pictures": known_folders()["pictures"]}), settings, None)

    def emit(event):
        if event["type"] == "approval":
            yes = event["title"].startswith(expected)
            seen.append((event["title"], yes))
            threading.Timer(0.1, agent.reply, (event["id"], yes)).start()
        elif event["type"] == "question":
            threading.Timer(0.1, agent.reply, (event["id"], "Just do what I asked.")).start()
        elif event["type"] == "step" and event["state"] != "now":
            print("   step:", event["state"], event["text"][:70].encode("ascii", "replace").decode(), "|", event.get("note", "")[:90])

    agent.emit = emit
    status, summary, steps = agent.run(task)
    print("   summary:", summary[:200].encode("ascii", "replace").decode())
    return status, steps, seen


def close(hwnds):
    """End only the programs this test opened."""
    for hwnd in hwnds:
        subprocess.run(["taskkill", "/F", "/PID", str(windows.pid_of(hwnd))], capture_output=True)


if __name__ == "__main__":
    assert secrets.env_key(), "Set SARVAM_API_KEY in .env first."
    platform = windows.Windows()

    if not only or "paint" in only:
        for label, task in (("ganesha", "draw Lord Ganesha, seated, with a crown, big ears, a long trunk and a modak in paint"),
                            ("mona_lisa", "draw the Mona Lisa by Leonardo da Vinci in paint")):
            if titled("- Paint"):
                check(f"paint {label}: skipped because Paint is already open", False, "close it and run again")
                continue
            before = set(windows.open_windows())
            try:
                platform = windows.Windows()
                started = time.time()
                status, steps, asked = run(task, platform)
                with platform.thread():
                    title = platform.window_title()
                    saved = sorted((known_folders()["pictures"] / "Kris").glob("*.png"), key=os.path.getmtime)
                    check(f"paint {label}: drawn", status == "done" and "paint" in title.lower() and ink(platform) > 0.004,
                          f"{status}, {title!r}, ink={ink(platform):.3f}, {time.time() - started:.0f}s")
                    check(f"paint {label}: a copy is in Pictures", saved and saved[-1].stat().st_mtime > started, str(saved[-1].name if saved else ""))
                    print("   screenshot:", picture(platform, f"creative_{label}"))
            except Exception as error:
                check(f"paint {label}: ran", False, f"{type(error).__name__}: {error}")
            finally:
                close([h for h, t in windows.open_windows().items() if h not in before and "paint" in t.lower()])
                time.sleep(1.5)

    if not only or "excalidraw" in only:
        real_start, started = windows.os.startfile, []
        windows.os.startfile = lambda url: started.append(browser(url))      # your own browser is not touched
        before = set(windows.open_windows())
        try:
            status, steps, asked = run("Open https://excalidraw.com and draw a peacock feather there", platform)
            with platform.thread():
                check("excalidraw: asked before opening the address", any(t.startswith("Open https://excalidraw.com") for t, _ in asked), str(asked))
                title = platform.window_title()
                check("excalidraw: it is the window in use", "excalidraw" in title.lower(), title[:60])
                check("excalidraw: the picture is on the board", status == "done" and ink(platform) > 0.002,
                      f"{status}, ink={ink(platform):.3f} canvas={platform.canvas()}")
                print("   screenshot:", picture(platform, "creative_excalidraw"))
        except Exception as error:
            check("excalidraw: ran", False, f"{type(error).__name__}: {error}")
        finally:
            windows.os.startfile = real_start
            close([h for h, t in windows.open_windows().items() if h not in before and ("excalidraw" in t.lower() or "edge" in t.lower())])

    print(f"\n{sum(results.values())}/{len(results)} passed")
    sys.exit(0 if results and all(results.values()) else 1)
