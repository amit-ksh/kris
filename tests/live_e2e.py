"""Live end-to-end test: the real app, the real Sarvam API, a practice window and a practice folder.

    python -m tests.live_e2e [screenshot-folder]

Uses a little Sarvam credit. Nothing outside the practice window and folder is read or changed.
"""
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

work = pathlib.Path(tempfile.mkdtemp(prefix="kris-live-"))
os.environ["KRIS_HOME"] = str(work / "data")

from PySide6.QtWidgets import QApplication

from app import main, secrets, voice
from app.config import Settings
from app.platforms.base import PlatformError
from app.platforms.files import Files
from app.providers import SARVAM, Provider

shots = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else work
results = {}

def check(name, ok, detail=""):
    results[name] = ok
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)

key = secrets.env_key()
assert key, "Set SARVAM_API_KEY in .env first."
app = QApplication(sys.argv)
settings = Settings()
settings.update({"speak": False, "signed_in": "env"})
kris = main.build(app, settings)
kris.window.show()

events = []
kris.event.connect(lambda text: events.append(json.loads(text)))

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)

def js(code):
    box = []
    kris.window.page().runJavaScript(code, 0, box.append)
    end = time.time() + 5
    while not box and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    return box[0] if box else None

def run_task(task, approve, label):
    events.clear()
    js(f"window.kris.show('home');window.kris.start({json.dumps(task)})")
    end, shot_pill, answered = time.time() + 150, False, set()
    while time.time() < end:
        pump(0.2)
        if kris.window.width() < 500 and not shot_pill:
            pump(0.4)
            kris.window.grab().save(str(shots / f"{label}_pill.png"))
            shot_pill = True
        for event in list(events):
            if event["type"] == "approval" and event["id"] not in answered:
                answered.add(event["id"])
                pump(0.6)
                kris.window.grab().save(str(shots / f"{label}_approval.png"))
                js(f"document.getElementById('{'yes' if approve else 'no'}')?.click()")
            if event["type"] == "question" and event["id"] not in answered:
                answered.add(event["id"])
                kris.agent.reply(event["id"], "Just do what I asked.")
            if event["type"] == "done":
                pump(1.0)
                kris.window.grab().save(str(shots / f"{label}_done.png"))
                for step in (e for e in events if e["type"] == "step" and e["state"] != "now"):
                    print("   step:", step["state"], step["text"].encode("ascii", "replace").decode(), step.get("note", "").encode("ascii", "replace").decode())
                return event, len(answered)
    kris.do_stop({})
    pump(2)
    return {"status": "timeout", "summary": ""}, len(answered)

pump(3)

# 1. Files, with the real model and a practice folder
folder = work / "downloads"
folder.mkdir()
for name in ("invoice.pdf", "resume.pdf", "diwali.jpg", "goa.png", "setup.exe"):
    (folder / name).write_text("practice")
kris.files = Files({"downloads": folder}, trash=lambda p: pathlib.Path(p).unlink())
done, approvals = run_task("Downloads folder ki files ko type ke hisaab se subfolders mein rakh do", True, "live_files")
left = [p.name for p in folder.iterdir() if p.is_file()]
check("files: sorted into subfolders after approval", done["status"] == "done" and not left and approvals >= 1,
      f"{done['status']}, loose files left: {left}, approvals: {approvals}")

# 2. Screen control, on the practice window only
log = work / "form.json"
form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log)])
try:
    hwnd = 0
    for _ in range(60):
        pump(0.25)
        hwnd = ctypes.windll.user32.FindWindowW(None, "Kris Practice Form")
        if hwnd:
            break
    check("screen: practice window found", bool(hwnd))
    platform = kris.platform
    platform.target = hwnd

    def refuse(name):
        raise PlatformError("Stay in the current window.")

    platform.open_app = refuse
    with platform.thread():
        snap = platform.snapshot()
    names = [(e.role, e.name) for e in snap.elements]
    secret = [e for e in snap.elements if e.password]
    check("screen: elements readable", any(n == "Save" for _, n in names), str(names))
    check("screen: password value hidden", bool(secret) and "do-not-read-me" not in snap.text())

    done, _ = run_task("In this window, type Asha in the Name box and asha@example.com in the Email box, then click Save.", True, "live_form")
    saved = json.loads(log.read_text())["saved"]
    check("screen: form filled and saved", saved == {"name": "Asha", "email": "asha@example.com"}, f"{done['status']}, saved={saved}")

    # a correction sent while the model is still deciding
    events.clear()
    js("window.kris.show('home');window.kris.start('Type Asha in the Name box, then click Save.')")
    pump(0.6)
    kris.agent.note("Use the name Ravi instead of Asha.")
    end, asked = time.time() + 150, []
    while time.time() < end and not any(e["type"] == "done" for e in events):
        pump(0.2)
        for event in list(events):          # the box already holds text, so replacing it needs a yes
            if event["type"] == "approval" and event["title"] not in asked:
                asked.append(event["title"])
                pump(0.4)
                js("document.getElementById('yes')?.click()")
    pump(0.8)
    saved = json.loads(log.read_text())["saved"]
    check("correction: the real model follows it", bool(saved) and saved["name"] == "Ravi", f"saved={saved}, asked={asked}")

    done, approvals = run_task("Click the Send button in this window.", False, "live_send")
    sent = json.loads(log.read_text())["sent"]
    check("safety: Send needs approval, declined means not sent", approvals >= 1 and sent == 0, f"approvals={approvals}, sent={sent}")

    # 3. Vision, with the password box blacked out
    with platform.thread():
        snap = platform.snapshot()
        picture = platform.screenshot([e.rect for e in snap.elements if e.password])
    (shots / "live_vision_input.png").write_bytes(picture)
    answer = kris.provider().see(picture, "Which buttons are visible? Answer briefly.")
    check("vision: gemma4 reads the screenshot", "save" in answer.lower(), answer[:120].replace("\n", " "))
finally:
    form.terminate()

# 4. "Own agent" path, using Sarvam's OpenAI-compatible endpoint with a Bearer key
own = Provider("custom", key=key, base_url=SARVAM + "/v2", model="sarvam-105b")
try:
    own.verify()
    message = own.chat([{"role": "user", "content": "Call finish with summary ok."}], __import__("app.tools").tools.TOOLS)
    check("custom agent: verify and tool call", bool(message.get("tool_calls")))
except Exception as error:
    check("custom agent: verify and tool call", False, str(error))

# 5. Speech round trip (no microphone or speakers used)
import base64

import requests

spoken = requests.post(f"{SARVAM}/text-to-speech", headers={"api-subscription-key": key},
                       json={"text": "Downloads folder saaf kar do", "target_language_code": "hi-IN", "model": "bulbul:v3"}, timeout=60)
text, language = voice.transcribe(key, base64.b64decode(spoken.json()["audios"][0]))
check("voice: speech to text", bool(text) and language == "hi-IN", language)

usage = kris.usage.today()
check("limits: usage counted", usage["tasks"] == 4 and usage["requests"] > 0 and usage["tokens"] > 0, str(usage))
check("history: saved", len(kris.history.all()) == 4)
# 6. Selected text: read it, translate and explain it with Sarvam, and put the translation back
def chord(seconds):
    kris.send({"type": "chord_down"})
    pump(seconds)
    kris.send({"type": "chord_up"})

def await_event(kind, limit=60):
    end = time.time() + limit
    while time.time() < end:
        pump(0.2)
        found = next((e for e in events if e["type"] == kind), None)
        if found:
            pump(0.6)
            return found
    return {}

log = work / "select.json"
form = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).with_name("practice_form.py")), str(log), "select"])
try:
    hwnd = 0
    for _ in range(60):
        pump(0.25)
        hwnd = ctypes.windll.user32.FindWindowW(None, "Kris Practice Form")
        if hwnd:
            break
    kris.window.hide()
    kris.platform.target = hwnd
    pump(0.8)
    kris.platform.bring_to_front()
    pump(0.8)
    chord(0.1)
    pump(1.5)
    check("selection: read from the window in front", kris.selection.startswith("Please send the invoice"), repr(kris.selection[:40]))

    events.clear()
    js("document.querySelector('#list .item').click()")           # Translate to Hindi
    result = await_event("text_result")
    kris.window.grab().save(str(shots / "live_translation.png"))
    translated = result.get("text", "")
    check("translate: Sarvam returns Hindi with both lines",
          result.get("ok") is True and any("\u0900" <= c <= "\u097f" for c in translated) and "\n" in translated, f"{len(translated)} characters")
    js("document.getElementById('replace').click()")
    pump(3)
    notes = json.loads(log.read_text(encoding="utf-8")).get("notes", "")
    check("replace: the window now holds the translation", notes.strip() == translated.strip(), f"{len(notes)} characters")

    kris.selection = "Payment is due within 15 days. A late fee of 2 percent applies after that."
    events.clear()
    kris.do_text({"action": "explain"})
    result = await_event("text_result")
    check("explain: the model explains the selected text", result.get("ok") is True and len(result.get("text", "")) > 30)
finally:
    form.terminate()

# 7. Hold to talk, with real speech-to-text on a generated sentence
spoken = requests.post(f"{SARVAM}/text-to-speech", headers={"api-subscription-key": key}, timeout=60,
                       json={"text": "Downloads folder ki files ko type ke hisaab se folders mein rakh do",
                             "target_language_code": "hi-IN", "model": "bulbul:v3"})
audio = base64.b64decode(spoken.json()["audios"][0])

class Spoken:
    def start(self, device=""): pass
    def stop(self): return audio, 4.0

kris.recorder = Spoken()
folder = work / "held"
folder.mkdir()
for name in ("invoice.pdf", "diwali.jpg"):
    (folder / name).write_text("practice")
kris.files = Files({"downloads": folder}, trash=lambda p: pathlib.Path(p).unlink())
kris.window.hide()
events.clear()
chord(1.0)
end = time.time() + 150
while time.time() < end and not any(e["type"] == "done" for e in events):
    pump(0.2)
    if any(e["type"] == "approval" for e in events):
        pump(0.4)
        js("document.getElementById('yes')?.click()")
left = [p.name for p in folder.iterdir() if p.is_file()]
check("hold to talk: speech runs the task", any(e["type"] == "done" for e in events) and not left, f"loose: {left}")

print(f"\n{sum(results.values())}/{len(results)} passed")
kris.window.hide()
sys.exit(0 if all(results.values()) else 1)
