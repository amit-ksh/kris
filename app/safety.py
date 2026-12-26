"""The safety gate. Plain code decides; nothing on screen or from the model can change it."""
import re
from urllib.parse import urlparse

ASK_LABEL = re.compile(r"\b(send|submit|post|publish|pay|buy|purchase|order|checkout|delete|remove|discard|erase|format|uninstall|install|empty|share|confirm|sign ?out|log ?out|transfer|apply|accept|agree)\b|भेज|हटा|मिटा|भुगतान|खरीद", re.I)
SECRET_LABEL = re.compile(r"password|passcode|\botp\b|one.time|\bcvv\b|\bcvc\b|card ?number|\bpin\b|aadhaar|\bssn\b|verification code|security code|पासवर्ड", re.I)
BANK_TITLE = re.compile(r"\bbank\b|netbanking|net banking|paypal|\bupi\b|paytm|phonepe|google pay", re.I)
SHELL = re.compile(r"cmd(\.exe)?$|command prompt|powershell|pwsh|terminal|regedit|registry|^run$|wsl|bash|shell|script|python|^idle|node\.?js|^node$|anaconda|iterm|alacritty|wezterm|putty|mintty|^kitty$|^hyper$|^warp$|^console$|automator", re.I)
SHELL_WINDOW = re.compile(r"command prompt|powershell|windows terminal|\bcmd\.exe\b|registry editor|^terminal\b|— zsh|— bash|^run$|\[terminal\]|^python \d|idle shell|^node\.js", re.I)
BLOCKED_KEYS = {"win+r", "win+x", "meta+r", "meta+x", "cmd+space"}
CHAT_TITLE = re.compile(r"mail|gmail|outlook|inbox|message|compose|whatsapp|telegram|slack|teams|discord|messenger|chat", re.I)
CHANGES = ("click", "type_text", "press_keys", "draw")
DRAWING_APP = re.compile(r"paint|excalidraw|whiteboard|sketch|drawing|canvas|tldraw|krita|gimp|draw\.io|diagram", re.I)
BROWSER_TITLE = re.compile(r"edge|chrome|firefox|brave|opera|safari|vivaldi", re.I)
ADDRESS_BAR = re.compile(r"address and search|address bar|enter address|location bar|^address$", re.I)
ADDRESS_KEYS = ("ctrl+l", "cmd+l", "alt+d", "ctrl+k", "ctrl+e", "f6")

RUNNABLE = re.compile(r"\.(exe|msi|msix|appx|bat|cmd|com|ps1|vbs|vbe|js|jse|wsf|hta|scr|pif|cpl|jar|reg|lnk|url|sh|command|app|pkg|dmg)$", re.I)
CELL_ADDRESS = re.compile(r"^\$?[A-Z]{1,3}\$?\d{1,7}$")
ITEMS = ("listitem", "treeitem", "row")

ALLOW, ASK, REFUSE = "allow", "ask", "refuse"

def keys_name(keys: str) -> str:
    return keys.lower().replace(" ", "").replace("control", "ctrl").replace("command", "cmd").replace("windows", "win")

def pick_app(wanted: str, names: list):
    """The installed app that matches a requested name, or None. Never a shell, whatever was asked."""
    wanted = wanted.strip().lower()
    if len(wanted) < 2:
        return None
    usable = [n for n in names if "uninstall" not in n.lower() and not SHELL.search(n)]
    exact = [n for n in usable if n.lower() == wanted]
    starts = [n for n in usable if re.search(r"(?<![a-z0-9])" + re.escape(wanted), n.lower())]
    return min(exact or starts, key=len, default=None)

def dictation(window: str, field: str = "", password: bool = False, editable: bool = True) -> str:
    """Why dictated words must not be typed here, or "" if they may be."""
    if SHELL_WINDOW.search(window or ""):
        return "Kris does not type into a command shell."
    if BANK_TITLE.search(window or ""):
        return "Kris does not type on banking or payment pages."
    if password or SECRET_LABEL.search(field or ""):
        return "That looks like a password, OTP or card box, so please type it yourself."
    if not editable:
        return "Click in a text box first, then hold the shortcut."
    return ""

def check(tool: str, args: dict, element=None, window: str = "", ask_moves: bool = True):
    """Returns (verdict, reason)."""
    label = getattr(element, "name", "") or ""
    if tool == "run_command":            # only commands.py may allow one; anything reaching here is not allowed
        return REFUSE, "Running commands is turned off in Settings."
    if tool == "open_app":
        if SHELL.search(str(args.get("name", "")).strip()):
            return REFUSE, "Kris does not open command shells or system tools."
    if tool in CHANGES:
        if SHELL_WINDOW.search(window or ""):
            return REFUSE, "Kris does not type or click inside a command shell."
        if BANK_TITLE.search(window or ""):
            return REFUSE, "Kris does not act on banking or payment pages."
    files = (window or "").endswith("[files]")
    if tool == "draw":
        if files:           # a drag there moves files about
            return REFUSE, "Kris does not drag the mouse over your files."
        if re.search(r"- paint$", window or "", re.I) and not window.lower().startswith("untitled"):
            return ASK, f"Draw on top of “{window[:-8][:60]}”?"          # a saved picture of yours, not a blank page
        if not DRAWING_APP.search(window or ""):
            return ASK, f"Draw with the mouse in “{(window or 'this window')[:80]}”?"
    if tool == "open_website":
        url = str(args.get("url", "")).strip()
        parts = urlparse(url)
        if parts.scheme != "https" or not parts.hostname or "@" in parts.netloc or len(url) > 300 or any(c.isspace() for c in url):
            return REFUSE, "Kris only opens plain https web addresses."
        return ASK, f"Open {url} in your browser?"      # an address can carry information away, so you see all of it
    role = getattr(element, "role", "")
    if tool == "click":
        how = args.get("how")
        if how == "double" or (files and role == "menuitem" and re.match(r"(?i)\s*(open|run)", label)):
            if RUNNABLE.search(label.strip()) or "run as" in label.lower():
                return REFUSE, "Kris does not run programs or scripts by opening them."
            if files:                       # extensions can be hidden, so every opening is your call
                return ASK, f"Open “{label}”? Opening a file can run it."
        if files and "run as" in label.lower():
            return REFUSE, "Kris does not run programs as administrator."
    if tool == "press_keys" and files and keys_name(str(args.get("keys", ""))) in ("enter", "space", "ctrl+enter", "shift+enter"):
        return ASK, "Open the selected item? Opening a file can run it."
    if tool == "type_text" and role == "row":
        # in some sheets the cell's content is its name; only an address like B7 means it is empty
        held = str(getattr(element, "value", "") or "").strip() or ("" if CELL_ADDRESS.match(label) else label.strip())
        if held and not str(args.get("text", "")).strip().startswith(held):
            return ASK, f"Replace “{held[:60]}” in this cell?"
    if tool == "type_text":
        if getattr(element, "password", False) or SECRET_LABEL.search(label):
            return REFUSE, "Kris never types passwords, OTPs or card details. Please type that yourself."
        if ADDRESS_BAR.search(label):
            return ASK, f"Go to “{str(args.get('text', ''))[:90]}”?"
        old = str(getattr(element, "value", "") or "").strip()
        if old and not str(args.get("text", "")).strip().startswith(old):
            return ASK, f"Replace the text already in “{label or 'this field'}”?"
        if str(args.get("text", "")).count("\n") and CHAT_TITLE.search(window or ""):
            return ASK, "This text contains a new line, which may send the message."
    if tool == "click" and ASK_LABEL.search(label):
        return ASK, f"Click “{label}”?"
    if tool == "press_keys":
        keys = keys_name(str(args.get("keys", "")))
        if keys in BLOCKED_KEYS or keys.startswith("win+") and keys not in ("win+d", "win+e"):
            return REFUSE, "That shortcut can open system tools."
        if keys in ADDRESS_KEYS and BROWSER_TITLE.search(window or ""):
            return ASK, "Move to the browser's address bar?"
        if keys in ("delete", "shift+delete", "ctrl+enter", "cmd+enter", "alt+f4", "cmd+q"):
            return ASK, f"Press {keys}?"
        if keys in ("enter", "space") and ASK_LABEL.search(window or ""):
            return ASK, f"Press {keys} in “{window}”?"
        if keys == "enter" and CHAT_TITLE.search(window or ""):
            return ASK, "Pressing Enter here may send a message."
    if tool == "read_document":
        name = str(args.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1]
        return ASK, f"Send “{name}” to be read? It goes to Sarvam and your AI provider."
    if tool == "play_video":
        return ASK, f"Search YouTube for “{str(args.get('query', ''))[:90]}” and play it?"
    if tool == "open_file":
        name = str(args.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1].strip().rstrip(". ")
        if RUNNABLE.search(name):
            return REFUSE, "Kris does not run programs or scripts by opening them."
        return ASK, f"Open “{name[:80]}”?"
    if tool == "delete_files":
        return ASK, "Move these to the Recycle Bin?"
    if tool == "move_files" and ask_moves:
        return ASK, "Move or rename these files?"
    return ALLOW, ""
