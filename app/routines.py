"""Saved routines ("start my day") and schedules, kept only on this computer.

A schedule runs only while Kris is running. A run that was missed is reported, never run late. Every
step of a scheduled task passes the same safety check, and its approvals wait for you.
"""
import datetime
import json
import re
import threading
import unicodedata
import uuid

from .config import data_dir

GRACE = 5 * 60              # later than this and the run was missed
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
HINDI_DAYS = {"somvar": 0, "mangalvar": 1, "budhvar": 2, "guruvar": 3, "shukravar": 4, "shanivar": 5, "ravivar": 6,
              "सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6}
DAY = "|".join(DAYS + list(HINDI_DAYS))
REPEAT = [("daily", r"(?:every ?day|daily|har din|(?:har )?roz(?! k[aie]\b)|(?:हर )?रोज़?(?! क[ाीे])|हर दिन|(?:every|har|हर)(?=\s+(?:morning|afternoon|evening|night|subah|dopahar|shaam|sham|raat|सुबह|दोपहर|शाम|रात)))"),
          ("weekly", rf"(?:every|each|har|हर)\s+(?P<day>{DAY})s?(?: ko| को)?"),
          ("tomorrow", r"(?:tomorrow|(?:kal|कल)(?=\s+(?:subah|सुबह)))")]
# a time in words or figures: "at six thirty p.m.", "quarter to seven in the evening", "शाम साढ़े छह बजे", "subah 9 baje"
HOURS = {word: number for number, words in enumerate((
    "", "one ek एक", "two do दो", "three teen तीन", "four char chaar चार", "five paanch panch पाँच पांच", "six chhe chhah chheh cheh छह छः छे छ", "seven saat सात",
    "eight aath आठ", "nine nau नौ", "ten das दस", "eleven gyarah ग्यारह", "twelve barah baarah बारह")) for word in words.split()}
MINUTES = {"fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "forty-five": 45, "fifty": 50, "ten": 10, "pandrah": 15, "पंद्रह": 15, "पन्द्रह": 15,
           "bees": 20, "बीस": 20, "tees": 30, "तीस": 30, "paintalis": 45, "पैंतालीस": 45, "das": 10, "दस": 10}
SHIFT = {"sadhe": 30, "saadhe": 30, "saade": 30, "साढ़े": 30, "sava": 15, "sawa": 15, "सवा": 15, "paune": -15, "पौने": -15}
WHOLE = {"noon": (12, 0), "midday": (12, 0), "midnight": (0, 0), "dedh": (13, 30), "डेढ़": (13, 30), "dhai": (14, 30), "ढाई": (14, 30)}
PARTS = {"morning": "am", "subah": "am", "सुबह": "am", "afternoon": "pm", "dopahar": "pm", "दोपहर": "pm", "evening": "pm", "shaam": "pm", "sham": "pm", "शाम": "pm",
         "night": "night", "tonight": "night", "raat": "night", "रात": "night"}
USUAL = {"am": 9, "pm": 18, "night": 21}        # "every Friday evening", with no hour


def any_of(words) -> str:
    return "|".join(sorted(map(re.escape, words), key=len, reverse=True))


PART = rf"(?:(?:in the|at|this)\s+)?(?:{any_of(PARTS)})(?:\s+(?:ko|को|mein|में))?"
ENGLISH = re.compile(rf"(?:(?P<before>{PART})\s+)?(?P<at>at\s+)?(?:(?P<shift>half|quarter)\s+(?P<way>past|to)\s+)?(?:(?P<whole>noon|midday|midnight)|(?P<hour>\d{{1,2}}|{any_of(HOURS)})"
                     rf"(?:[:.](?P<minute>\d{{2}})|\s+(?P<minutes>{any_of(MINUTES)}))?(?P<clock>\s*o['’]?\s?clock)?(?:\s*(?P<half>[ap]\.?\s?m\b\.?))?)(?:\s+(?P<after>{PART}))?", re.I)
HINDI = re.compile(rf"(?:(?P<before>{PART})\s+)?(?:(?P<shift>{any_of(SHIFT)})\s+)?(?:(?P<whole>dedh|डेढ़|dhai|ढाई)|(?P<hour>\d{{1,2}}|{any_of(HOURS)})(?:[:.](?P<minute>\d{{2}}))?)"
                   rf"\s*(?:(?:baje|बजे)|(?:baj\s?kar|बज\s?कर)\s+(?P<minutes>\d{{1,2}}|{any_of(MINUTES)})\s+(?:minute|मिनट)(?:\s+(?:par|pe|पर|पे))?)(?:\s+(?:ko|को))?", re.I)
PART_ONLY = re.compile(rf"(?P<before>{PART})", re.I)
NOT_WHEN = re.compile(r"\b(?:meeting|call|class|appointment|flight|train|bus|show|match|event|party|interview)s?\s*$", re.I)     # "the meeting at 6pm"
IN = r"(?:in\s+(?P<amount>\d{1,4})\s*(?P<unit>min(?:ute)?s?|hours?|hrs?)|(?P<amount2>\d{1,4})\s*(?P<unit2>minute|min|ghante|ghanta)\s+(?:mein|me|baad))"
REMIND = re.compile(r"^\s*(?:please\s+)?remind me\b", re.I)
# in Hindi and Hinglish the words come anywhere: "mujhe 10 minute mein yaad dilana chai"
REMIND_HI = re.compile(r"(?:^|\s)(?:yaad\s+dila(?:o|na|do|\s+do|\s+dena)?|याद\s+दिला(?:ओ|ना|\s+दो|\s+देना)?)(?=\s|$)", re.I)
ME = re.compile(r"^\s*(?:mujhe|मुझे)\s+", re.I)


def clock(found, repeat: str, now: datetime.datetime):
    """(hour, minute) from a time that was found, or None if there is no such time."""
    said = {k: (v or "").lower() for k, v in found.groupdict().items()}
    part = next((kind for word, kind in PARTS.items() if word in re.split(r"\s+", f"{said.get('before', '')} {said.get('after', '')}")), "")
    if said.get("whole"):
        hour, minute = WHOLE[said["whole"]]
        return (hour % 12 if part in ("am", "night") and hour > 12 else hour), minute
    if not said.get("hour"):
        return USUAL[part], 0
    hour = HOURS.get(said["hour"]) or int(said["hour"])
    minute = int(said["minute"]) if said["minute"] else MINUTES.get(said["minutes"]) or int(said["minutes"] or 0)
    half = re.sub(r"[.\s]", "", said.get("half", ""))
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        return None
    if said["shift"]:                               # "quarter to seven" is a little before the hour that was named
        minute = SHIFT.get(said["shift"]) or {"half": 30, "quarter": 15}[said["shift"]] * (-1 if said.get("way") == "to" else 1)
    if not half and part and 1 <= hour <= 12:
        half = "am" if part == "am" or part == "night" and (hour == 12 or hour <= 4) else "pm"
    if half:
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif 1 <= hour <= 11:
        if repeat == "once":                        # "at 5" means the next five o'clock
            minutes = now.hour * 60 + now.minute
            if hour * 60 + minute <= minutes < (hour + 12) * 60 + minute:
                hour += 12
        elif hour <= 6:
            hour += 12                              # nobody schedules a weekly task for 5 at night
    return divmod((hour * 60 + minute) % 1440, 60)


def cut_time(text: str, end: bool):
    """(the time at the start or the end of the text, the rest), or (None, text)."""
    for pattern in (HINDI, ENGLISH):
        if end:
            tries = (pattern.fullmatch(text, word.start(), len(text.rstrip(" ,"))) for word in re.finditer(r"(?<![\w:.])\S", text))
            found = next(filter(None, tries), None)
        else:
            found = pattern.match(text, len(text) - len(text.lstrip(" ,")))
            if found and not re.match(r"[\s,]|$", text[found.end():]):
                found = None
        if found and (pattern is HINDI or any(found[g] for g in ("at", "minute", "clock", "half", "whole", "after"))):       # "every day 5 pages" is not a time
            return found, text[:found.start()] if end else text[found.end():]
    return None, text


def tidy_task(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,.:;-")
    return re.sub(r"^(?:to|that|ki|कि|and)\s+|\s+(?:please|को|ko|for|ke liye)$", "", text, flags=re.I).strip(" ,.:;-")


def parse(phrase: str, now: datetime.datetime = None):
    """{kind, task, repeat, hour, minute, day, at} for something to be done later, or None."""
    now = now or datetime.datetime.now()
    text = unicodedata.normalize("NFC", phrase).strip()
    text = text if re.search(r"\b[ap]\.\s?m\.$", text, re.I) else text.rstrip(".!।")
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

    for repeat, pattern in REPEAT + ([("once", r"(?:today|aaj|आज)?")] if reminder else []):
        for found in re.finditer(rf"(?<!\w){pattern}(?=[\s,]|$)", text, re.I) if repeat != "once" else [re.match(rf"\s*{pattern}(?=[\s,]|$)|", text, re.I)]:
            before, after = text[:found.start()], text[found.end():]
            when, after = cut_time(after, False)                       # "every Friday at six ...", then "... at six every Friday"
            if not when:
                when, before = cut_time(before, True)
            # only at the very start or the very end, so "write 'gym every day' in my notes" stays a task
            if before.strip(" ,") and after.strip(" ,"):
                continue
            if not when and repeat in ("daily", "weekly", "once"):      # "every Friday sort my files at six"
                for far, last in ((after, True), (before, False)):
                    when, rest = cut_time(far, last)
                    if when and not (last and NOT_WHEN.search(rest)):
                        before, after = (before, rest) if last else (rest, after)
                        break
                    when = None
            if not when and repeat in ("daily", "weekly"):
                part = PART_ONLY.match(after.lstrip(" ,"))
                if part and re.match(r"[\s,]|$", after.lstrip(" ,")[part.end():]):
                    when, after = part, after.lstrip(" ,")[part.end():]
            if not when and repeat in ("tomorrow", "once"):
                continue
            if repeat == "once":
                before, after = (re.sub(r"\s(?:today|aaj|आज)\s*$", "", part, flags=re.I) for part in (before, after))
            task = tidy_task(before + " " + after)
            at = clock(when, repeat, now) if when else (10, 0)
            if not task or not at:
                return None
            item = {"kind": "reminder" if reminder else "task", "task": task, "repeat": "once" if repeat == "tomorrow" else repeat,
                    "hour": at[0], "minute": at[1], "day": 0}
            if not when or not (when.groupdict().get("hour") or when.groupdict().get("whole")):
                item["guessed"] = True                                  # say so when offering it
            if repeat == "weekly":
                day = found["day"].lower()
                item["day"] = HINDI_DAYS[day] if day in HINDI_DAYS else DAYS.index(day)
            if repeat == "tomorrow":
                item["at"] = (now + datetime.timedelta(days=1)).replace(hour=at[0], minute=at[1], second=0, microsecond=0).timestamp()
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
