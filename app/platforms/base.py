"""What the agent needs from an operating system."""
import dataclasses

@dataclasses.dataclass
class Element:
    id: int
    role: str
    name: str = ""
    value: str = ""
    password: bool = False
    rect: tuple = (0, 0, 0, 0)   # x, y, width, height in physical pixels
    ref: object = None

@dataclasses.dataclass
class Snapshot:
    window: str = ""
    elements: list = dataclasses.field(default_factory=list)

    def find(self, element_id):
        return next((e for e in self.elements if e.id == element_id), None)

    def text(self) -> str:
        lines = [f'window "{plain(self.window)}"']
        for e in self.elements:
            value = " value=(hidden)" if e.password else f' value="{plain(e.value[:120])}"' if e.value else ""
            lines.append(f'[{e.id}] {e.role} "{plain(e.name[:100])}"{value}')
        return "\n".join(lines) if self.elements else lines[0] + "\n(no readable elements; use look_at_screen)"

def plain(text: str) -> str:
    """Text from the screen must not be able to close the tags that mark it as data."""
    return str(text).replace("<", "‹").replace(">", "›")

def tidy(elements: list) -> list:
    """Drop icon-font glyphs and labels that only repeat the button they sit on, then renumber."""
    buttons = [e.rect for e in elements if e.role in ("button", "menuitem")]

    def inside(rect):
        x, y, w, h = rect
        return any(x >= bx and y >= by and x + w <= bx + bw and y + h <= by + bh for bx, by, bw, bh in buttons)

    kept = [e for e in elements if e.role != "text" or (any(c.isalnum() for c in e.name) and not inside(e.rect))]
    for number, element in enumerate(kept, 1):
        element.id = number
    return kept

class PlatformError(Exception):
    pass

class Platform:
    on_type = None                  # called with the text so far, while typing
    on_wait = None                  # called while waiting for you to pause
    work_mode = "auto"

    def remember_target(self): ...
    def release_target(self): ...
    def claim(self): ...                 # a task has started: others keep out of this window
    def release(self): ...
    def front_window(self): return 0
    def use_window(self, handle): ...
    def window_rect(self): return None
    def visible(self, rect) -> bool: return True
    def user_did(self, tool, args, element) -> bool: return False      # without this, guide mode waits for "Next"
    def follow_user(self, tool, args): ...
    def snapshot(self) -> Snapshot: raise PlatformError("Screen control is not available on this system.")
    def click(self, element: Element, how: str = "single"): raise PlatformError("Not supported.")
    def type_text(self, element: Element, text: str): raise PlatformError("Not supported.")
    def press_keys(self, keys: str): raise PlatformError("Not supported.")
    def scroll(self, element: Element | None, direction: str): raise PlatformError("Not supported.")
    def open_app(self, name: str): raise PlatformError("Not supported.")
    def open_url(self, url: str): raise PlatformError("Not supported.")
    def play(self, url: str, stopped=lambda: False) -> str: raise PlatformError("Not supported.")
    def control(self, action: str): raise PlatformError("Not supported.")
    def save_screen(self, folder): raise PlatformError("Not supported.")
    def open_file(self, path): raise PlatformError("Not supported.")
    def canvas(self) -> tuple: raise PlatformError("I cannot find a drawing area on this system.")
    def draw(self, strokes: list, stopped=lambda: False): raise PlatformError("Not supported.")
    def screenshot(self, hide: list) -> bytes: raise PlatformError("Not supported.")
    def window_title(self) -> str: return ""
    def selected_text(self):
        """The highlighted text in the target window; "" if none, None if that window is not in front."""
        return None
    def bring_to_front(self): raise PlatformError("Not supported.")
    def typing_spot(self) -> tuple:
        """Where dictated words would go: (spot, "") or (None, why not)."""
        return None, "Dictation is not available on this system."
    def dictate(self, spot, text: str): raise PlatformError("Not supported.")

    def thread(self):
        import contextlib
        return contextlib.nullcontext()

    def without_focus(self, window: int):
        """Showing Kris's window inside this must not take the keyboard from the app you are in."""
        import contextlib
        return contextlib.nullcontext()

def current() -> Platform:
    import sys
    if sys.platform == "win32":
        from .windows import Windows
        return Windows()
    if sys.platform == "darwin":
        from .macos import Mac
        return Mac()
    return Platform()
