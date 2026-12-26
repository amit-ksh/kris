"""Saved routines ("start my day") and schedules, kept only on this computer.

A schedule runs only while Kris is running. A run that was missed is reported, never run late. Every
step of a scheduled task passes the same safety check, and its approvals wait for you.
"""
import datetime
import json
import re
import threading
import uuid

from .config import data_dir

GRACE = 5 * 60              # later than this and the run was missed
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
HINDI_DAYS = {"somvar": 0, "mangalvar": 1, "budhvar": 2, "guruvar": 3, "shukravar": 4, "shanivar": 5, "ravivar": 6,
              "सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6}
DAY = "|".join(DAYS + list(HINDI_DAYS))
CLOCK = r"(?P<hour>\d{1,2})(?:[:.](?P<minute>\d{2}))?\s*(?P<half>a\.?m\.?|p\.?m\.?)?"
AT = rf"(?:\s*(?:at\s+{CLOCK}|{CLOCK.replace('hour', 'hour2').replace('minute', 'minute2').replace('half', 'half2')}\s*(?:baje|बजे)))"
REPEAT = [("daily", rf"(?:every ?day|daily|har roz|har din|रोज़?|हर दिन){AT}?"),
          ("weekly", rf"(?:every|each|har|हर)\s+(?P<day>{DAY})s?(?: ko| को)?{AT}?"),
          ("tomorrow", rf"(?:tomorrow|kal subah){AT}")]
IN = r"(?:in\s+(?P<amount>\d{1,4})\s*(?P<unit>min(?:ute)?s?|hours?|hrs?)|(?P<amount2>\d{1,4})\s*(?P<unit2>minute|min|ghante|ghanta)\s+(?:mein|me|baad))"
REMIND = re.compile(r"^\s*(?:please\s+)?remind me\b", re.I)
# in Hindi and Hinglish the words come anywhere: "mujhe 10 minute mein yaad dilana chai"
REMIND_HI = re.compile(r"(?:^|\s)(?:yaad\s+dila(?:o|na|do|\s+do|\s+dena)?|याद\s+दिला(?:ओ|ना|\s+दो|\s+देना)?)(?=\s|$)", re.I)
ME = re.compile(r"^\s*(?:mujhe|मुझे)\s+", re.I)


def clock(found, repeat: str, now: datetime.datetime) -> tuple:
    """(hour, minute) from the words, or None if they are not a time."""
    groups = found.groupdict()
    hour = groups.get("hour") or groups.get("hour2")
    if hour is None:
        return 10, 0
    hour, minute = int(hour), int(groups.get("minute") or groups.get("minute2") or 0)
    half = (groups.get("half") or groups.get("half2") or "").replace(".", "").lower()
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        return None
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif 1 <= hour <= 11:
        if repeat == "once":                        # "at 5" means the next five o'clock
            today = now.replace(minute=minute, second=0, microsecond=0)
            if today.replace(hour=hour) <= now < today.replace(hour=hour + 12):
                hour += 12
        elif hour <= 6:
            hour += 12                              # nobody schedules a weekly task for 5 at night
    return hour, minute


def tidy_task(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,.:;-")
    return re.sub(r"^(?:to|that|ki|कि|and)\s+|\s+(?:please|को|ko|for|ke liye)$", "", text, flags=re.I).strip(" ,.:;-")


def parse(phrase: str, now: datetime.datetime = None):
    """{kind, task, repeat, hour, minute, day, at} for something to be done later, or None."""
    now = now or datetime.datetime.now()
    text = phrase.strip().rstrip(".!।")
    reminder = bool(REMIND.search(text) or REMIND_HI.search(text))
    if reminder:
        text = ME.sub("", REMIND_HI.sub(" ", REMIND.sub("", text))).strip()
    soon = re.search(rf"(?:^|\s){IN}(?=\s|$)", text, re.I)
    if soon and reminder:
        amount = int(soon["amount"] or soon["amount2"])
        unit = (soon["unit"] or soon["unit2"]).lower()
        seconds = amount * (3600 if unit.startswith(("h", "ghant")) else 60)
        task = tidy_task(text[:soon.start()] + " " + text[soon.end():])
        if not task or not 0 < seconds <= 7 * 86400:
            return None
        at = now + datetime.timedelta(seconds=seconds)
        return {"kind": "reminder", "task": task, "repeat": "once", "hour": at.hour, "minute": at.minute, "day": at.weekday(), "at": at.timestamp()}

    patterns = list(REPEAT)
    if reminder:
        patterns.append(("once", rf"(?:today )?{AT}(?: today)?"))
    for repeat, pattern in patterns:
        # only at the very start or the very end, so "write 'gym every day' in my notes" stays a task
        found = re.search(rf"^\s*{pattern}(?=[\s,]|$)", text, re.I) or re.search(rf"(?<![\w]){pattern}\s*$", text, re.I)
        if not found:
            continue
        task = tidy_task(text[:found.start()] + " " + text[found.end():])
        when = clock(found, repeat, now)          # only a "once today" time means the next such hour
        if not task or not when:
            return None
        item = {"kind": "reminder" if reminder else "task", "task": task, "repeat": "once" if repeat == "tomorrow" else repeat,
                "hour": when[0], "minute": when[1], "day": 0}
        if repeat == "weekly":
            day = found["day"].lower()
            item["day"] = HINDI_DAYS[day] if day in HINDI_DAYS else DAYS.index(day)
        if repeat == "tomorrow":
            item["at"] = (now + datetime.timedelta(days=1)).replace(hour=when[0], minute=when[1], second=0, microsecond=0).timestamp()
        else:
            item["at"] = next_time(item, now).timestamp()
        return item
    return None


def next_time(item: dict, after: datetime.datetime) -> datetime.datetime:
    at = after.replace(hour=item["hour"], minute=item["minute"], second=0, microsecond=0)
    if item["repeat"] == "weekly":
        at += datetime.timedelta(days=(item["day"] - at.weekday()) % 7)
    step = datetime.timedelta(days=7 if item["repeat"] == "weekly" else 1)
    while at <= after:
        at += step
    return at


def describe(item: dict) -> str:
    at = f"{item['hour']:02d}:{item['minute']:02d}"
    if item["repeat"] == "daily":
        return f"Every day at {at}"
    if item["repeat"] == "weekly":
        return f"Every {DAYS[item['day']].title()} at {at}"
    return f"Once, {datetime.datetime.fromtimestamp(item['at']):%a %d %b} at {at}"


def spoken_name(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.casefold())
    text = re.sub(r"^\s*(?:please\s+)?(?:run|start routine|routine)\s+|\s+(?:routine|chalao|chala do|karo)\s*$", "", " ".join(text.split()))
    return text.strip()


class Store:
    """A small list in a JSON file."""
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()

    def all(self) -> list:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def save(self, items: list):
        with self.lock:
            self.path.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


class Routines:
    def __init__(self, folder=None):
        folder = folder or data_dir()
        self.routines, self.schedules = Store(folder / "routines.json"), Store(folder / "schedules.json")

    # ----- routines -----
    def save(self, name: str, task: str) -> bool:
        name, task = " ".join(str(name).split())[:60], str(task).strip()[:2000]
        if not spoken_name(name) or not task:
            return False
        others = [r for r in self.routines.all() if spoken_name(r["name"]) != spoken_name(name)]
        self.routines.save(others + [{"name": name, "task": task}])
        return True

    def forget(self, name: str):
        self.routines.save([r for r in self.routines.all() if r["name"] != name])

    def task_for(self, said: str):
        """The saved task whose name was typed or spoken, or None."""
        wanted = {spoken_name(said), " ".join(re.sub(r"[^\w\s]", " ", said.casefold()).split())}
        return next((r for r in self.routines.all() if spoken_name(r["name"]) in wanted), None)

    # ----- schedules -----
    def add(self, item: dict) -> dict:
        item = {**item, "id": uuid.uuid4().hex[:8], "on": True}
        self.schedules.save(self.schedules.all() + [item])
        return item

    def switch(self, number: str, on: bool, now: datetime.datetime = None):
        items = self.schedules.all()
        for item in items:
            if item["id"] == number:
                item["on"] = on
                if on:          # switching it back on must not count the time it was off as missed
                    now = now or datetime.datetime.now()
                    if item["repeat"] == "once":
                        item["on"] = item["at"] > now.timestamp()
                    else:
                        item["at"] = next_time(item, now).timestamp()
        self.schedules.save(items)

    def remove(self, number: str):
        self.schedules.save([i for i in self.schedules.all() if i["id"] != number])

    def due(self, now: datetime.datetime = None) -> tuple:
        """(to run now, missed), and each is moved on to its next time so it cannot fire twice."""
        now = now or datetime.datetime.now()
        items, run, missed = self.schedules.all(), [], []
        for item in items:
            if not item.get("on") or item["at"] > now.timestamp():
                continue
            (missed if now.timestamp() - item["at"] > GRACE else run).append(dict(item))
            if item["repeat"] == "once":
                item["on"] = False
            else:
                item["at"] = next_time(item, now).timestamp()
        if run or missed:
            self.schedules.save(items)
        return run, missed

    def listing(self) -> dict:
        return {"routines": self.routines.all(), "schedules": [{**i, "when": describe(i)} for i in self.schedules.all()]}
