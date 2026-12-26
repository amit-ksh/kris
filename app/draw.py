"""Drawing: the model designs a picture as simple shapes on a 100 by 100 sheet; plain code turns it into
mouse strokes inside the canvas of the drawing app."""
import json
import math
import re

from .providers import ProviderError

ASKED = re.compile(r"\b(draw|sketch|doodle|paint(?!\s+app)|excalidraw|whiteboard|diagram|flowchart)\b|ड्रॉ|चित्र|बनाकर|\bdraw karo\b|\bchitra\b", re.I)
MOST_SHAPES, MOST_POINTS = 60, 1500
BRIEF = ("You design simple line drawings. Call shapes once. The sheet is 100 wide and 100 tall, x goes right and y goes DOWN, "
         "so the sky is at small y and the ground at large y. Use 8 to 35 shapes: \"rect\" and \"ellipse\" take two opposite "
         "corners [[x1,y1],[x2,y2]]; \"line\" takes two or more points joined in order; close a shape by repeating its first "
         "point. Make it instantly recognisable, fill most of the sheet, keep parts properly attached to each other. "
         "The subject is between <subject> tags.")
TOOL = {"type": "function", "function": {"name": "shapes", "description": "The drawing.", "parameters": {
    "type": "object", "required": ["shapes"], "properties": {"shapes": {"type": "array", "items": {
        "type": "object", "required": ["kind", "points"], "properties": {
            "kind": {"type": "string", "enum": ["line", "rect", "ellipse"]},
            "points": {"type": "array", "items": {"type": "array", "items": {"type": "number"}}}}}}}}}}


def wants_drawing(task: str) -> bool:
    return bool(ASKED.search(task))


def strokes(shapes) -> list:
    """Each stroke is a list of (x, y) from 0 to 100. Anything odd in the model's answer is dropped."""
    out, total = [], 0
    for shape in list(shapes or [])[:MOST_SHAPES]:
        try:
            points = [(min(100.0, max(0.0, float(p[0]))), min(100.0, max(0.0, float(p[1])))) for p in shape["points"]]
            kind = shape.get("kind", "line")
        except (KeyError, TypeError, ValueError, IndexError, AttributeError):
            continue
        if len(points) < 2 or any(math.isnan(c) for p in points for c in p):
            continue
        if kind == "rect":
            (x1, y1), (x2, y2) = points[0], points[1]
            points = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
        elif kind == "ellipse":
            (x1, y1), (x2, y2) = points[0], points[1]
            cx, cy, rx, ry = (x1 + x2) / 2, (y1 + y2) / 2, abs(x2 - x1) / 2, abs(y2 - y1) / 2
            points = [(cx + rx * math.cos(a / 36 * 2 * math.pi), cy + ry * math.sin(a / 36 * 2 * math.pi)) for a in range(37)]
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
    """The strokes for a subject. The only tool offered records a drawing."""
    message = provider.sketch([{"role": "system", "content": BRIEF},
                             {"role": "user", "content": f"<subject>{str(subject)[:300]}</subject>"}], [TOOL])
    try:
        arguments = json.loads(message["tool_calls"][0]["function"]["arguments"])
        drawn = strokes(arguments["shapes"])
    except (KeyError, IndexError, ValueError, TypeError) as error:
        raise ProviderError("I could not work out how to draw that. Try describing it more simply.") from error
    if not drawn:
        raise ProviderError("I could not work out how to draw that. Try describing it more simply.")
    return drawn
