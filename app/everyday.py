"""Everyday requests that need no model: play something on YouTube, search, open a well-known site, volume,
playback, window and screenshot commands, in English and Hinglish."""
import re
from urllib.parse import quote_plus

from .voice import HINGLISH

# words these requests use that show Hinglish, beyond the general list
MORE_HINGLISH = re.compile(r"\b(chalao|chala|lagao|laga|badhao|badha|roko|rok|sunao|agla|pichla|awaaz|gaana|dheemi|khojo|dhundo)\b", re.I)

SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
         "google maps": "https://maps.google.com", "maps": "https://maps.google.com", "google drive": "https://drive.google.com",
         "google docs": "https://docs.google.com", "google sheets": "https://sheets.google.com",
         "google translate": "https://translate.google.com", "wikipedia": "https://www.wikipedia.org", "github": "https://github.com",
         "excalidraw": "https://excalidraw.com", "amazon": "https://www.amazon.in", "flipkart": "https://www.flipkart.com",
         "netflix": "https://www.netflix.com", "instagram": "https://www.instagram.com", "linkedin": "https://www.linkedin.com"}
CONTROLS = [
    ("volume_up", r"(?:turn )?(?:the )?volume up|(?:increase|raise) (?:the )?volume|louder|(?:volume|awaaz|आवाज़?) (?:badhao|badha do|tez karo|बढ़ाओ|तेज़? करो)"),
    ("volume_down", r"(?:turn )?(?:the )?volume down|(?:decrease|lower|reduce) (?:the )?volume|quieter|(?:volume|awaaz|आवाज़?) (?:kam karo|kam kar do|dheemi karo|कम करो|धीमी करो)"),
    ("mute", r"(?:un)?mute(?: (?:the )?(?:sound|volume|computer))?|(?:awaaz|volume) band karo|आवाज़? बंद करो"),
    ("play_pause", r"(?:pause|resume|stop) (?:the )?(?:video|music|song)|pause|resume|play/pause|(?:video|gaana|music) (?:roko|rok do|chalu karo)|गाना रोको"),
    ("next", r"(?:play )?(?:the )?next (?:song|video|track)|skip(?: this)?(?: song)?|agla (?:gaana|video)|अगला गाना"),
    ("previous", r"(?:play )?(?:the )?previous (?:song|video|track)|pichla (?:gaana|video)|पिछला गाना"),
    ("minimize", r"minimi[sz]e(?: (?:this|the))?(?: window)?|window (?:neeche|niche) karo"),
    ("maximize", r"maximi[sz]e(?: (?:this|the))?(?: window)?|full screen (?:the )?window|window bada karo"),
    ("show_desktop", r"show (?:me )?(?:the )?desktop|minimi[sz]e (?:everything|all(?: windows)?)|desktop (?:dikhao|dikha do)"),
    ("screenshot", r"(?:take|capture|grab) (?:a )?screen ?shot|screen ?shot (?:lo|le lo)|स्क्रीनशॉट लो"),
]
# what I say afterwards, in the language you asked in: English, Hinglish, Hindi
DONE = {
    "volume_up": ("I turned the volume up.", "Maine awaaz badha di.", "मैंने आवाज़ बढ़ा दी।"),
    "volume_down": ("I turned the volume down.", "Maine awaaz kam kar di.", "मैंने आवाज़ कम कर दी।"),
    "mute": ("I toggled mute.", "Maine mute badal diya.", "मैंने म्यूट बदल दिया।"),
    "play_pause": ("I did that.", "Maine kar diya.", "मैंने कर दिया।"),
    "next": ("I skipped to the next one.", "Maine agla chala diya.", "मैंने अगला चला दिया।"),
    "previous": ("I went back one.", "Maine pichla chala diya.", "मैंने पिछला चला दिया।"),
    "minimize": ("I minimised it.", "Maine window neeche kar di.", "मैंने विंडो छोटी कर दी।"),
    "maximize": ("I maximised it.", "Maine window badi kar di.", "मैंने विंडो बड़ी कर दी।"),
    "show_desktop": ("I showed your desktop.", "Maine desktop dikha diya.", "मैंने डेस्कटॉप दिखा दिया।"),
    "screenshot": ("I took a screenshot.", "Maine screenshot le liya.", "मैंने स्क्रीनशॉट ले लिया।"),
    "search": ("I searched for {0}. Here are the results.", "Maine {0} search kiya. Ye rahe results.", "मैंने {0} खोजा। ये रहे नतीजे।"),
    "play": ("I am playing {0} on YouTube.", "Maine YouTube par {0} chala diya.", "मैंने YouTube पर {0} चला दिया।"),
    "open": ("I opened {0}.", "Maine {0} khol diya.", "मैंने {0} खोल दिया।"),
}
LANGUAGES = ("en", "hinglish", "hi")
PLAY = [r"(?:open youtube and )?play (?P<q>.+?) (?:on|in) youtube",
        r"(?:on|in) youtube,? play (?P<q>.+)",
        r"open youtube and (?:play|put on) (?P<q>.+)",
        r"play (?:(?:a|some|the) )?(?P<q>(?:.+ )?(?:song|songs|music|video|videos|bhajan|aarti|trailer)(?: (?:of|by|from) .+)?)",
        r"youtube (?:pe|par|mein|me) (?P<q>.+?) (?:chalao|chala do|lagao|laga do|play karo|sunao|dikhao)",
        r"(?P<q>.+?) youtube (?:pe|par|mein|me) (?:chalao|chala do|lagao|laga do|play karo|sunao|dikhao)",
        r"यूट्यूब पर (?P<q>.+?) (?:चलाओ|लगाओ|सुनाओ|दिखाओ)"]
SEARCH = [("https://www.youtube.com/results?search_query=", r"(?:search|look up|find) (?P<q>.+?) on youtube"),
          ("https://www.youtube.com/results?search_query=", r"search youtube for (?P<q>.+)"),
          ("https://www.google.com/search?q=", r"(?:google|search google for|search the web for|search online for) (?P<q>.+)"),
          ("https://www.google.com/search?q=", r"(?:search|look up|find) (?P<q>.+?) (?:on google|online|on the web)"),
          ("https://www.google.com/search?q=", r"google (?:pe|par|mein|me) (?P<q>.+?) (?:search karo|dhundo|khojo)")]
NOT_ONE_THING = re.compile(r"\b(and then|then|aur phir|uske baad)\b|\band (send|save|email|share|copy|write|tell)\b", re.I)


def youtube(query: str) -> str:
    return "https://www.youtube.com/results?search_query=" + quote_plus(query)


def tongue(task: str) -> str:
    if re.search(r"[ऀ-ॿ]", task):
        return "hi"
    return "hinglish" if HINGLISH.search(task) or MORE_HINGLISH.search(task) else "en"


def say(what: str, task: str, value: str = "") -> str:
    return DONE[what][LANGUAGES.index(tongue(task))].format(value)


def request(task: str):
    """(tool, arguments, address Kris wrote itself or None, what to say) for an everyday request, else None."""
    text = re.sub(r"^(?:hey kris[, ]+|kris[, ]+)?(?:please|kripya|zara|can you|could you)?\s*", "", task.strip().rstrip(".!?।").strip(), flags=re.I)
    text = re.sub(r"\s+(?:please|na|for me)$", "", text, flags=re.I)
    if not text or NOT_ONE_THING.search(text):
        return None
    for action, pattern in CONTROLS:
        if re.fullmatch(pattern, text, re.I):
            return "control", {"action": action}, None, say(action, task)
    for base, pattern in SEARCH:
        found = re.fullmatch(pattern, text, re.I)
        if found:
            url = base + quote_plus(found["q"].strip())
            return "open_website", {"url": url}, url, say("search", task, found["q"].strip())
    for pattern in PLAY:
        found = re.fullmatch(pattern, text, re.I)
        if found:
            query = found["q"].strip()
            return "play_video", {"query": query}, youtube(query), say("play", task, query)
    found = re.fullmatch(r"(?:open|launch|go to|visit) (?:the )?(?P<a>[a-z ]+?)(?: website| site)?|(?P<b>[a-z ]+?) (?:kholo|khol do|open karo)", text, re.I)
    if found:
        name = (found["a"] or found["b"]).strip().lower()
        if name in SITES:
            return "open_website", {"url": SITES[name]}, SITES[name], say("open", task, name.title())
    return None
