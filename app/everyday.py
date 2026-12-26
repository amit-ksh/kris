"""Everyday requests that need no model: play something on YouTube, search, open a well-known site, volume,
playback, window and screenshot commands, in English and Hinglish."""
import re
from urllib.parse import quote_plus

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
DONE = {"volume_up": "Turned the volume up.", "volume_down": "Turned the volume down.", "mute": "Toggled mute.",
        "play_pause": "Done.", "next": "Skipped to the next one.", "previous": "Went back one.", "minimize": "Minimised it.",
        "maximize": "Maximised it.", "show_desktop": "Here is your desktop.", "screenshot": "Took a screenshot."}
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


def request(task: str):
    """(tool, arguments, address Kris wrote itself or None, what to say) for an everyday request, else None."""
    text = re.sub(r"^(?:hey kris[, ]+|kris[, ]+)?(?:please|kripya|zara|can you|could you)?\s*", "", task.strip().rstrip(".!?।").strip(), flags=re.I)
    text = re.sub(r"\s+(?:please|na|for me)$", "", text, flags=re.I)
    if not text or NOT_ONE_THING.search(text):
        return None
    for action, pattern in CONTROLS:
        if re.fullmatch(pattern, text, re.I):
            return "control", {"action": action}, None, DONE[action]
    for base, pattern in SEARCH:
        found = re.fullmatch(pattern, text, re.I)
        if found:
            url = base + quote_plus(found["q"].strip())
            return "open_website", {"url": url}, url, f"Here are the results for {found['q'].strip()}."
    for pattern in PLAY:
        found = re.fullmatch(pattern, text, re.I)
        if found:
            query = found["q"].strip()
            return "play_video", {"query": query}, youtube(query), f"Playing {query} on YouTube."
    found = re.fullmatch(r"(?:open|launch|go to|visit) (?:the )?(?P<a>[a-z ]+?)(?: website| site)?|(?P<b>[a-z ]+?) (?:kholo|khol do|open karo)", text, re.I)
    if found:
        name = (found["a"] or found["b"]).strip().lower()
        if name in SITES:
            return "open_website", {"url": SITES[name]}, SITES[name], f"Opened {name.title()}."
    return None
