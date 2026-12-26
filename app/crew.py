"""Clones: several tasks at once.

The first task runs as it always has. Each extra one gets its own window control, agent and coloured
feather. They share one keyboard and mouse (see the Windows platform), one set of daily limits, and one
board where you watch, stop and approve them. Extra tasks wait in a queue.
"""
import re
import threading

from PySide6.QtGui import QCursor

from . import cursor, local
from .agent import Agent
from .platforms import base
from .platforms.files import Files
from .providers import ProviderError

CLONES = 2                                  # beside the first task: three in all
QUEUE = 10
COLOURS = ["#7AA2FF", "#FF9DCB", "#FFC857", "#B79CFF"]
WAIT, LONG_WAIT = 300, 30 * 60              # a clone's approval waits longer: you may be busy with another
ANOTHER = re.compile(r"^\s*(?:new task|another task|also|aur ek (?:kaam|task)|और एक काम)\b[\s,:.\-]*(.{3,})$", re.I | re.S)
LIVE = ("working", "waiting")


class Job:
    def __init__(self, number: int, task: str):
        self.id, self.task = number, task
        self.name, self.colour = (f"Clone {number}", COLOURS[(number - 1) % len(COLOURS)]) if number else ("Kris", "#2FD4B6")
        self.status, self.step, self.summary = "working", "Starting…", ""
        self.card = None                    # an approval or question waiting for you
        self.agent = self.platform = self.pointer = self.burst = self.files = None
        self.undo = False

    def view(self) -> dict:
        return {"job": self.id, "name": self.name, "colour": self.colour, "task": self.task, "status": self.status,
                "step": self.step, "summary": self.summary, "card": self.card, "undo": self.undo}

    def take(self, event: dict):
        """Keep the board's picture of this task up to date."""
        kind = event["type"]
        if kind == "thinking":
            self.step = "Thinking…"
        elif kind == "step":
            self.step = event["text"]
        elif kind == "typing":
            self.step = f"Typing “{event['text']}”"
        elif kind == "waiting":
            self.step = "Waiting for you to pause…" if event["on"] else "Carrying on…"
        elif kind in ("approval", "question"):
            self.card, self.status = dict(event), "waiting"
        elif kind == "expired":
            self.card, self.status = None, "working"
        elif kind == "undo_available":
            self.undo = True
        elif kind == "done":
            self.status, self.summary, self.card = event["status"], event["summary"], None
            return
        if self.status == "waiting" and kind in ("thinking", "step"):
            self.card, self.status = None, "working"


class Crew:
    def __init__(self, kris):
        self.kris = kris
        self.jobs: list = []                # clones, newest last
        self.queue: list = []               # (task, scheduled)
        self.main = None                    # the board's record of the first task
        self.number = 0
        self.platform = base.current        # tests put a pretend computer here

    # ----- the board -----
    def running(self) -> list:
        return [j for j in self.jobs if j.status in LIVE]

    def in_use(self) -> bool:
        return bool(self.jobs or self.queue)

    def state(self, everything: bool = False) -> dict:
        """What the board shows. The phone asks for `everything`, so it sees a lone task too."""
        first = [self.main] if self.main and (everything or self.in_use()) else []
        return {"jobs": [j.view() for j in first + self.jobs], "queued": [task for task, _ in self.queue], "limit": CLONES + 1}

    def publish(self):
        self.kris.publish({"type": "board", **self.state()})

    def begin_main(self, task: str):
        self.main = Job(0, task)
        if self.in_use():
            self.publish()

    def main_event(self, event: dict):
        if self.main is None:
            return
        self.main.take(event)
        if self.in_use():
            self.publish()

    # ----- starting -----
    def add(self, task: str, scheduled: bool = False) -> bool:
        """A task while Kris is busy: a clone takes it, or it waits its turn."""
        task = str(task).strip()[:2000]
        if not task or self.kris.settings["signed_in"] in ("", "demo"):
            return False
        if len(self.running()) < CLONES:
            self._start(task, scheduled)
        elif len(self.queue) < QUEUE:
            self.queue.append((task, scheduled))
        else:
            self.kris.send({"type": "notice", "text": "The queue is full. Wait for a task to finish."})
            return False
        self.publish()
        return True

    def _start(self, task: str, scheduled: bool):
        kris = self.kris
        self.number += 1
        job = Job(self.number, task)
        self.jobs.append(job)
        try:
            provider = kris.provider()
            command = local.match(task)
            job.platform, job.files = self.platform(), Files()
        except (ProviderError, base.PlatformError) as error:
            job.status, job.summary = "failed", str(error)
            return
        job.platform.work_mode = kris.settings["work_mode"]
        if not scheduled:
            job.platform.use_window(kris.user_window)       # the window you were in, unless another task has it
        job.platform.claim()
        fixed = local.drawing_steps(task, job.platform.window_title(), provider) or local.everyday_steps(task, provider)
        job.agent = Agent(fixed or (local.Local(command, provider) if command else provider), job.platform, job.files, kris.settings,
                          lambda event: kris.send({"type": "clone", "id": job.id, "event": event}), kris.usage)
        job.agent.reader = kris.documents.fetch
        job.agent.shell = kris.shell()
        job.agent.approval_wait = LONG_WAIT if scheduled else WAIT
        if kris.pointer:
            job.pointer = cursor.Pointer(job.colour, job.name)
            if kris.settings["work_mode"] != "background":
                self._born(job)
        threading.Thread(target=self._run, args=(job,), daemon=True).start()

    def _born(self, job: Job):
        """The clone comes out of Kris's own feather, where you can see it happen."""
        main = self.kris.pointer
        if not main.isVisible():                        # show what it comes from, briefly
            main.appear(QCursor.pos())
            main.leave(cursor.SPLIT + 0.5)
        origin = main.position()
        main.feel("split")
        job.burst = cursor.Split()
        job.burst.burst(origin, job.colour)
        job.pointer.split_from(origin, cursor.landing_spot(origin, job.id))

    def _run(self, job: Job):
        try:
            status, summary, steps = job.agent.run(job.task)
            if self.kris.settings["history"]:
                self.kris.history.add(job.task, status, summary, [s["text"] for s in steps])
        finally:
            job.platform.release()
            self.kris.send({"type": "clone_ended"})

    def next(self):
        """Something finished: give the next queued task a place."""
        kris = self.kris
        if not self.queue or kris.listening or kris.settings["signed_in"] in ("", "demo"):
            return
        if not kris.busy and not self.running():
            task, scheduled = self.queue.pop(0)
            kris.start_main(task, scheduled)
        elif len(self.running()) < CLONES:
            self._start(*self.queue.pop(0))
        self.publish()

    # ----- a clone's events -----
    def find(self, number):
        return next((j for j in self.jobs if j.id == number), None)

    def handle(self, number: int, event: dict):
        job = self.find(number)
        if job is None:
            return
        kind = event["type"]
        job.take(event)
        self._feather(job, event)
        if kind in ("approval", "question"):
            self.kris.clone_needs(job, event.get("title") or event.get("text") or "")
        elif kind == "done":
            self.kris.clone_done(job)
        if kind != "seen":
            self.publish()

    def _feather(self, job: Job, event: dict):
        pointer, kind = job.pointer, event["type"]
        if pointer is None:
            return
        if kind in ("highlight", "reading") and event.get("rect"):
            mode = self.kris.settings["work_mode"]
            if mode == "background" or (mode == "auto" and not job.platform.visible(event["rect"])):
                return pointer.hide_soon()
            pointer.glide(cursor.logical(event["rect"]).center())
        elif not pointer.isVisible():
            return
        elif kind == "thinking":
            pointer.think(True)
        elif kind == "step" and event["state"] == "now":
            pointer.think(False)
            pointer.feel("think")
        elif kind == "clicked":
            pointer.click()
        elif kind == "typing":
            pointer.feel("type")
        elif kind in ("approval", "question"):
            pointer.feel("ask")
        elif kind == "done":
            pointer.feel("done" if event["status"] == "done" else "fail")
            pointer.leave(1.4)

    # ----- what you do to them -----
    def reply(self, number: int, request, value):
        job = self.find(number)
        if job and job.agent and job.card and job.card["id"] == request:
            job.card, job.status = None, "working"
            job.agent.reply(request, value)
            self.publish()

    def note(self, number: int, text: str):
        job = self.find(number)
        if job and job.agent and job.status in LIVE:
            job.card, job.status = None, "working"      # a correction declines what was waiting
            job.agent.note(text)
            self.publish()

    def stop(self, number: int):
        job = self.find(number)
        if job and job.agent:
            job.agent.stop()
            if job.pointer:
                job.pointer.stop_now()

    def stop_all(self):
        self.queue = []
        for job in self.running():
            self.stop(job.id)
        self.publish()

    def unqueue(self, index: int):
        if 0 <= index < len(self.queue):
            del self.queue[index]
            self.publish()

    def clear(self):
        """Put finished tasks away."""
        self.jobs = self.running()
        if self.main and self.main.status not in LIVE:
            self.main = None
        self.publish()
