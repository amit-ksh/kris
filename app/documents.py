"""Reading a document with Sarvam Document AI, answering about it, and filling a form from it.

The document is data: it is only ever handed to the model between <document> tags, and the calls made
here offer no tool that can act. Filling a form types into the boxes you ticked and clicks nothing.
"""
import json
import pathlib
import re
import threading
import time

import requests

from . import safety
from .platforms.base import PlatformError, plain
from .providers import SARVAM, ProviderError, explain
from .usage import LimitReached

SENT = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff",
        ".tiff": "image/tiff", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
PLAIN = (".txt", ".md", ".csv")            # read on this computer, no Document AI needed
MAX_BYTES, MAX_CHARS, WAIT = 100 * 1024 * 1024, 40000, 300
FILL_REQUEST = re.compile(r"\bfill\b.{0,60}?\b(?:from|using|with)\b(?: my| the)? (?P<a>[\w\-. ()]+?\.(?:pdf|png|jpe?g|tiff?|docx|txt|md|csv))\b"
                          r"|(?P<b>[\w\-.()]+\.(?:pdf|png|jpe?g|tiff?|docx|txt|md|csv)) (?:se|से) .{0,40}?(?:bharo|bhar do|fill|भरो|भर दो)", re.I)


def check_file(path) -> pathlib.Path:
    path = pathlib.Path(path)
    if path.suffix.lower() not in (*SENT, *PLAIN):
        raise ProviderError("I can read PDF, PNG, JPG, TIFF, Word (.docx) and plain text files.")
    if not path.is_file():
        raise ProviderError("That file does not exist.")
    if path.stat().st_size > MAX_BYTES:
        raise ProviderError("That file is over 100 MB.")
    return path


def _answer(reply, expected=200) -> dict:
    if reply.status_code != expected and reply.status_code != 200:
        try:
            said = str(reply.json().get("message") or "")[:200]
        except ValueError:
            said = ""
        known = reply.status_code in (401, 402, 403, 429) or not said
        raise ProviderError(explain(reply.status_code) if known else said)
    return reply.json()


def read(key: str, path, post=requests.post, get=requests.get, pause=time.sleep) -> tuple:
    """Returns (text, pages). Pages is 0 for plain text files, which are not sent anywhere here."""
    path = check_file(path)
    if path.suffix.lower() in PLAIN:
        return path.read_text(encoding="utf-8-sig", errors="replace"), 0
    headers = {"api-subscription-key": key}
    try:
        with path.open("rb") as file:
            job = _answer(post(f"{SARVAM}/doc-ai/v1/job/parse", headers=headers, data={"output_format": "md"},
                               files={"file": (path.name, file, SENT[path.suffix.lower()])}, timeout=180), 201)["job_id"]
        started = time.time()
        while True:
            state = _answer(get(f"{SARVAM}/doc-ai/v1/job/{job}/status", headers=headers, timeout=30))
            if state.get("status") in ("completed", "partially_completed"):
                break
            if state.get("status") in ("failed", "rejected"):
                why = (state.get("error") or {}).get("message") or "Sarvam could not read that document."
                raise ProviderError(str(why)[:200])
            if time.time() - started > WAIT:
                raise ProviderError("Reading the document took too long.")
            pause(2)
        result = _answer(get(f"{SARVAM}/doc-ai/v1/job/{job}/results", headers=headers, timeout=60))
    except requests.RequestException as error:
        raise ProviderError("Could not reach the document service.") from error
    except (KeyError, ValueError) as error:
        raise ProviderError("The document service sent an unexpected reply.") from error
    pages = [page for document in result.get("documents") or [] for page in document.get("pages") or []]
    text = "\n\n".join("\n".join(str(b.get("text") or "") for b in sorted(page.get("blocks") or [], key=lambda b: b.get("reading_order", 0)))
                       for page in pages).strip()
    if not text:
        raise ProviderError("No text could be read from that document.")
    return text, len(pages)


def normal(text: str) -> str:
    return "".join(c for c in str(text).casefold() if c.isalnum())


def fields_of(elements: list) -> tuple:
    """(boxes that may be filled, things left for you with the reason)."""
    open_boxes, left = [], []
    for element in elements:
        if element.role not in ("textbox", "combobox", "document", "checkbox", "radio") and not element.password:
            continue                                    # a label that says "Password" is not a box
        label = element.name or f"{element.role} {element.id}"
        if element.password or safety.SECRET_LABEL.search(element.name or ""):
            left.append((label, "passwords, OTPs and card details are yours to type"))
        elif element.role in ("textbox", "combobox", "document"):
            open_boxes.append(element)
        elif element.role in ("checkbox", "radio"):
            left.append((label, "a choice for you to make"))
    return open_boxes, left


def plan_form(provider, elements: list, text: str) -> tuple:
    """What would go in each box. Nothing is typed here."""
    boxes, left = fields_of(elements)
    if not boxes:
        return [], left
    values = provider.form([(e.id, e.name or f"{e.role} {e.id}", e.value) for e in boxes], text)
    rows, held = [], normal(text)
    for element in boxes:
        label = element.name or f"{element.role} {element.id}"
        value = str(values.get(element.id, "")).strip()
        if element.role != "document":
            value = " ".join(value.split())         # a line break in a one-line box can submit a form
        if not value:
            left.append((label, "not in the document"))
            continue
        found = bool(normal(value)) and normal(value) in held
        note = "" if found else "Not written like this in the document. Check it"
        if element.value.strip():
            note = f"Replaces “{element.value.strip()[:40]}”"
        rows.append({"id": element.id, "field": label, "value": value, "on": found and not element.value.strip(), "note": note})
    return rows, left


class Documents:
    """The document you picked, and what you do with it. Held in memory only."""
    def __init__(self, kris):
        self.kris = kris
        self.path = self.text = None
        self.pages = 0
        self.form = None            # (window title, {id: element}) for the plan on screen
        self.then_fill = False

    def forget(self):
        self.path = self.text = self.form = None
        self.pages, self.then_fill = 0, False

    def offer(self, path, then_fill=False) -> dict:
        """What the interface shows before anything is sent."""
        path = check_file(path)
        self.forget()
        self.path, self.then_fill = path, then_fill
        sent = path.suffix.lower() in SENT
        return {"name": path.name, "size": max(1, path.stat().st_size // 1024), "sent": sent, "fill": then_fill,
                "own": self.kris.settings["provider"] == "custom"}

    def find(self, name: str):
        """A file named in a task, looked for in your everyday folders."""
        wanted = name.strip().casefold()
        for folder in ("documents", "downloads", "desktop", "pictures"):
            root = self.kris.files.roots.get(folder)
            if root and root.is_dir():
                for pattern in ("*", "*/*"):
                    for path in root.glob(pattern):
                        if path.name.casefold() == wanted and path.is_file():
                            return path
        return None

    def fetch(self, path) -> tuple:
        """Read a file, counting the pages against today's limit."""
        kris = self.kris
        key = kris.sarvam_key()
        if pathlib.Path(path).suffix.lower() in SENT:
            if not key:
                raise ProviderError("Reading documents uses Sarvam. Sign in with a Sarvam key first.")
            kris.usage.check("pages")
        text, pages = read(key, path)
        if pages:
            kris.usage.add(doc_pages=pages)
        return text, pages

    def _work(self, what, job):
        def run():
            try:
                job()
            except (ProviderError, LimitReached, PlatformError) as error:
                self.kris.send({"type": "document_error", "during": what, "text": str(error)})
            except Exception as error:
                self.kris.send({"type": "document_error", "during": what, "text": f"Something went wrong: {type(error).__name__}"})

        threading.Thread(target=run, daemon=True).start()

    def open(self):
        """You agreed to send it."""
        if not self.path:
            return
        path = self.path

        def job():
            text, pages = self.fetch(path)
            if self.path != path:
                return
            self.text, self.pages = text[:MAX_CHARS], pages
            self.kris.send({"type": "document", "name": path.name, "pages": pages, "cut": len(text) > MAX_CHARS, "fill": self.then_fill})

        self._work("read", job)

    def ask(self, question: str):
        if not self.text:
            return
        question = question.strip()[:1000] or "Summarise this document in a few short sentences."
        name, text, kris = self.path.name, self.text, self.kris

        def job():
            from .voice import language_of, reply_rule
            answer = kris.provider().about(question, plain(name), plain(text), reply_rule(question))
            kris.result = ("", answer, language_of(question))
            kris.send({"type": "document_answer", "text": answer, "speak": bool(kris.sarvam_key())})

        self._work("answer", job)

    def propose(self):
        """Look at the form in front and say what would go where."""
        if not self.text:
            return
        kris, text = self.kris, self.text

        def job():
            with kris.platform.thread():
                if not kris.platform.window_title():
                    raise PlatformError("Open the form first, then call me from it.")
                kris.send({"type": "scan", "rect": kris.platform.window_rect()})
                seen = kris.platform.snapshot()
            window = kris.platform.window_title()
            if safety.SHELL_WINDOW.search(window) or safety.BANK_TITLE.search(window):
                raise PlatformError("I do not fill forms in this kind of window.")
            kris.send({"type": "seen", "rects": [e.rect for e in seen.elements if e.rect]})
            rows, left = plan_form(kris.provider(), seen.elements, plain(text))
            self.form = (window, {e.id: e for e in seen.elements})
            kris.send({"type": "fill_plan", "window": window, "rows": rows, "left": [f"{name}: {why}" for name, why in left]})

        self._work("fill", job)

    def fill(self, chosen: list):
        """Type the ticked values. Nothing is clicked, so nothing can be submitted."""
        if not self.form or self.kris.busy:
            return
        window, elements = self.form
        self.form = None
        kris = self.kris

        def job():
            done, failed = [], []
            with kris.platform.thread():
                if kris.platform.window_title() != window:
                    raise PlatformError("The window changed, so nothing was filled.")
                for row in chosen:
                    element = elements.get(row.get("id"))
                    value = str(row.get("value") or "")
                    if element is None or not value:
                        continue
                    if element.role != "document":
                        value = " ".join(value.split())
                    verdict, reason = safety.check("type_text", {"text": value}, element, window)
                    label = element.name or f"{element.role} {element.id}"
                    if verdict == safety.REFUSE:
                        failed.append(f"{label}: {reason}")
                        continue
                    try:
                        if element.ref is not None:
                            kris.send({"type": "highlight", "rect": element.rect, "label": f"Filling {label}"})
                        kris.platform.type_text(element, value)
                        done.append(label)
                    except PlatformError as error:
                        failed.append(f"{label}: {error}")
            kris.send({"type": "filled", "done": done, "failed": failed})

        self._work("fill", job)
