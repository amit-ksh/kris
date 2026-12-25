"""Translation with Sarvam (mayura:v1). Line breaks are kept by translating line by line."""
import requests

from .providers import SARVAM, ProviderError, explain

LANGUAGES = {"hi-IN": "Hindi", "en-IN": "English", "bn-IN": "Bengali", "ta-IN": "Tamil", "te-IN": "Telugu", "mr-IN": "Marathi",
             "gu-IN": "Gujarati", "kn-IN": "Kannada", "ml-IN": "Malayalam", "pa-IN": "Punjabi", "od-IN": "Odia"}
LIMIT, MAX_TEXT = 900, 4000

def pieces(line: str) -> list:
    """Cut a long line at sentence or word ends so each part fits one request."""
    out = []
    while len(line) > LIMIT:
        cut = max(line.rfind(mark, 0, LIMIT) for mark in (". ", "? ", "! ", "। "))
        if cut < LIMIT // 3:
            cut = line.rfind(" ", 0, LIMIT)
        cut = cut + 1 if cut > 0 else LIMIT
        out.append(line[:cut].strip())
        line = line[cut:].strip()
    return out + [line]

def translate(key: str, text: str, target: str, post=requests.post) -> str:
    if target not in LANGUAGES:
        raise ProviderError("That language is not supported.")

    def one(part):
        try:
            reply = post(f"{SARVAM}/translate", headers={"api-subscription-key": key}, timeout=60,
                         json={"input": part, "source_language_code": "auto", "target_language_code": target, "model": "mayura:v1"})
        except requests.RequestException as error:
            raise ProviderError("Could not reach the translation service.") from error
        if reply.status_code != 200:
            raise ProviderError(explain(reply.status_code))
        return reply.json()["translated_text"]

    lines = text[:MAX_TEXT].replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "\n".join(" ".join(one(p) for p in pieces(line.strip())) if any(c.isalpha() for c in line) else line for line in lines)
