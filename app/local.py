"""Simple commands that need no model: instant and free, and checked by the same safety rules."""
import json
import re

from .voice import HINGLISH

# anything that hints at more than "open this one app" goes to the model
NOT_AN_APP = re.compile(r"\b(and|then|aur|phir|fir|file|folder|tab|window|mail|email|link|page|site|document|downloads?|desktop|"
                        r"pictures|photos|my|meri|mera|this|that|it|report|new|how)\b|[,./\\]", re.I)
HINDI_APPS = {"कैलकुलेटर": "calculator", "नोटपैड": "notepad", "पेंट": "paint"}
KEY = (r"(?P<keys>(?:(?:ctrl|cmd|alt|shift)\s*\+\s*)*"
       r"(?:enter|escape|esc|tab|space|backspace|delete|up|down|left|right|home|end|f\d{1,2}|[a-z0-9]))")
APP = r"(?P<app>[A-Za-z0-9][A-Za-z0-9 +]{1,30}?)"
PATTERNS = [
    ("open_app", "en", rf"(?:open|launch|start)(?: the)? {APP}(?: app)?"),
    ("open_app", "hinglish", rf"{APP}(?: app)? (?:kholo|khol do|kholiye|open karo|open kar do|chalu karo)"),
    ("open_app", "hi", r"(?P<app>\S+(?: \S+)?) (?:ऐप )?(?:खोलो|खोलिए|खोल दो|खोलें)"),
    ("scroll", "en", r"scroll (?P<way>up|down)"),
    ("scroll", "hinglish", r"(?P<way>neeche|niche|upar|uper) scroll (?:karo|kar do|karein)"),
    ("scroll", "hi", r"(?P<way>नीचे|ऊपर) स्क्रॉल (?:करो|करें|कीजिए)"),
    ("press_keys", "en", rf"press {KEY}"),
    ("press_keys", "hinglish", rf"{KEY} (?:dabao|daba do|press karo)"),
]
UP = ("up", "upar", "uper", "ऊपर")
REPLIES = {
    "open_app": {"en": "Opened {0}.", "hinglish": "{0} khol diya.", "hi": "{0} खोल दिया।"},
    "press_keys": {"en": "Pressed {0}.", "hinglish": "{0} daba diya.", "hi": "{0} दबा दिया।"},
    "up": {"en": "Scrolled up.", "hinglish": "Upar scroll kar diya.", "hi": "ऊपर स्क्रॉल कर दिया।"},
    "down": {"en": "Scrolled down.", "hinglish": "Neeche scroll kar diya.", "hi": "नीचे स्क्रॉल कर दिया।"},
}
DECLINED = {"en": "Okay, I did not do that.", "hinglish": "Theek hai, maine nahi kiya.", "hi": "ठीक है, मैंने ऐसा नहीं किया।"}
GUIDE = re.compile(r"^\s*(show me how|guide me|teach me how)\b|\bkaise\b.*\b(sikhao|dikhao)\b|कैसे.*(सिखाओ|दिखाओ)", re.I)

SEEN = r"(error|screen|window|message|warning|popup|pop-up|dialog|notification)"
QUESTION = re.compile(rf"^\s*(what('?s| is| does| do)|why( is| does| am|'?s)?|explain|read out)\b.{{0,40}}\b{SEEN}\b"
                      rf"|^\s*(yeh|ye|is)\b.{{0,20}}\b{SEEN}\b.{{0,20}}\b(kya|kyun|matlab|samjhao)\b"
                      rf"|(एरर|त्रुटि|स्क्रीन|मैसेज|संदेश).{{0,30}}(क्या है|क्यों|मतलब|समझाओ)", re.I)
THEN_ACT = re.compile(r"\b(and|then|fix|solve|close|send|save|aur|phir|fir|theek|thik)\b|ठीक करो|बंद करो", re.I)

VISUAL = re.compile(r"\b(pictures?|images?|photos?|charts?|graphs?|diagrams?|icons?|colou?rs?|logo|looks? like|screenshot|tasveer|rang)\b"
                    r"|तस्वीर|चित्र|रंग|ग्राफ|चार्ट", re.I)

def needs_picture(question: str, elements: list) -> bool:
    """The text of a window leaves out what it looks like, and some windows have almost no text."""
    return bool(VISUAL.search(question)) or sum(bool(e.name or e.value) for e in elements) < 3

def wants_answer(task: str) -> bool:
    """A question about what is on the screen, with nothing to be done."""
    return bool(QUESTION.search(task)) and not THEN_ACT.search(task)

def wants_guide(task: str) -> bool:
    """Did they ask to be shown, not to have it done?"""
    return bool(GUIDE.search(task))

def match(task: str):
    """(tool, args, language, what to say afterwards), or None if it needs thinking."""
    text = re.sub(r"^(please|kripya|zara)\s+|\s+(please|na|zara)$", "", task.strip().rstrip(".!?।").strip(), flags=re.I)
    for tool, language, pattern in PATTERNS:
        found = re.fullmatch(pattern, text, re.I)
        if not found:
            continue
        if tool == "open_app":
            name = HINDI_APPS.get(found["app"], found["app"].strip())
            if NOT_AN_APP.search(name) or len(name.split()) > 3 or re.search(r"[ऀ-ॿ]", name):
                return None
            if language == "en" and HINGLISH.search(name):
                return None
            return tool, {"name": name}, language, REPLIES[tool][language].format(name.title())
        if tool == "scroll":
            way = "up" if found["way"].lower() in UP else "down"
            return tool, {"direction": way}, language, REPLIES[way][language]
        keys = found["keys"].lower().replace(" ", "")
        return tool, {"keys": keys}, language, REPLIES[tool][language].format(keys)
    return None

class Local:
    """Stands in for the model for one simple command, and steps aside the moment it does not go to plan."""
    local = True

    def __init__(self, command, fallback):
        self.tool, self.args, self.language, self.reply = command
        self.fallback, self.asked, self.handed_over = fallback, False, False

    @staticmethod
    def _call(tool, args):
        return {"content": "", "tool_calls": [{"id": "local1", "type": "function",
                                              "function": {"name": tool, "arguments": json.dumps(args)}}]}

    def chat(self, messages, tools):
        if not self.asked:
            self.asked = True
            return self._call(self.tool, self.args)
        last = messages[-1]
        if not self.handed_over and last["role"] == "tool":
            text = last["content"]
            if text.startswith(("Done:", "The user did this step")):
                return self._call("finish", {"summary": self.reply})
            if text.startswith("Refused:"):
                return self._call("finish", {"summary": text.removeprefix("Refused:").strip()})
            if text.startswith("The user declined"):
                return self._call("finish", {"summary": DECLINED[self.language]})
        self.handed_over = True             # it failed, or they added something: let the model think
        return self.fallback.chat(messages, tools)

    def ask(self, instruction, text):
        return self.fallback.ask(instruction, text)

    def see(self, picture, question):
        return self.fallback.see(picture, question)

    def sketch(self, messages, tools):
        return self.fallback.sketch(messages, tools)
