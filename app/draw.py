"""Drawing: a model makes the line art as SVG; plain code turns it into mouse strokes inside the canvas of the
drawing app, and keeps a copy in your Pictures folder."""
import math
import pathlib
import re
import time

from . import svg
from .providers import ProviderError

ASKED = re.compile(r"\b(draw|sketch|doodle|excalidraw|whiteboard|diagram|flowchart)\b|\bpaint\b(?!\s+app)|ड्रॉ|चित्र|\bchitra\b", re.I)
MOST_STROKES, MOST_POINTS = 260, 9000
BRIEF = ('You are an illustrator who draws with a single black pen. Answer with only an SVG: viewBox="0 0 400 400", black '
         "strokes, no fill, no text, no transforms. Use path (with C and Q curves), circle, ellipse, line and polyline. Plan the "
         "composition first: large shapes, then the features that make the subject instantly recognisable, then detail. Use 50 "
         "to 120 elements, keep parts joined and in proportion, fill the canvas, subject centred. Draw religious figures with "
         "respect. The subject is between <subject> tags.")


def wants_drawing(task: str) -> bool:
    return bool(ASKED.search(task))


def strokes(text: str) -> list:
    """The drawing as strokes on a 100 by 100 sheet, whatever size the model drew it. Odd values are dropped."""
    x0, y0, width, height = svg.view_box(text)
    scale = 100.0 / max(width, height)
    out, total = [], 0
    for stroke in svg.strokes(text)[:MOST_STROKES]:
        points = [(min(100.0, max(0.0, (x - x0) * scale)), min(100.0, max(0.0, (y - y0) * scale)))
                  for x, y in stroke if math.isfinite(x) and math.isfinite(y)]
        if len(points) < 2:
            continue
        if total + len(points) > MOST_POINTS:
            break
        total += len(points)
        out.append(points)
    return out


def fit(drawn: list, box: tuple) -> list:
    """The sheet as the largest centred square inside `box` (x, y, width, height), in screen pixels."""
    x, y, w, h = box
    side = min(w, h)
    left, top = x + (w - side) / 2, y + (h - side) / 2
    return [[(int(left + px / 100 * side), int(top + py / 100 * side)) for px, py in stroke] for stroke in drawn]


def design(provider, subject: str) -> list:
    """The strokes for a subject. The model is offered no tools: all it can return is a picture."""
    messages = [{"role": "system", "content": BRIEF}, {"role": "user", "content": f"<subject>{str(subject)[:300]}</subject>"}]
    for attempt in (0, 1):                  # the second try uses the backup model
        drawn = strokes(provider.sketch(messages, attempt))
        if len(drawn) >= 3:
            return drawn
    raise ProviderError("I could not work out how to draw that. Try describing it more simply.")


def file_name(subject: str) -> str:
    name = re.sub(r"[^\w\s-]", "", str(subject), flags=re.UNICODE).strip().lower()
    return re.sub(r"\s+", "-", name)[:50] or "drawing"


def save(drawn: list, subject: str, pictures: pathlib.Path) -> pathlib.Path:
    """A PNG and an SVG in Pictures/Kris. Never overwrites. Returns the PNG's path."""
    from PIL import Image, ImageDraw
    folder = pathlib.Path(pictures) / "Kris"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{file_name(subject)}-{time.strftime('%Y%m%d-%H%M%S')}"
    target, number = folder / f"{stem}.png", 1
    while target.exists() or target.with_suffix(".svg").exists():
        number += 1
        target = folder / f"{stem}-{number}.png"
    size = 1200
    image = Image.new("RGB", (size * 2, size * 2), "white")          # drawn large, then shrunk, so lines are smooth
    pen = ImageDraw.Draw(image)
    for stroke in drawn:
        pen.line([(x * size * 0.02, y * size * 0.02) for x, y in stroke], fill="black", width=6, joint="curve")
    image.resize((size, size), Image.LANCZOS).save(target)
    lines = "".join('<polyline points="%s"/>' % " ".join(f"{x:.2f},{y:.2f}" for x, y in stroke) for stroke in drawn)
    target.with_suffix(".svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" fill="none" stroke="black" stroke-width="0.4" '
        f'stroke-linecap="round" stroke-linejoin="round">{lines}</svg>', encoding="utf-8")
    return target
