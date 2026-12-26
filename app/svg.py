"""The line work of an SVG as plain strokes: lists of (x, y) points. Only geometry is read; nothing is run or fetched."""
import math
import re

NUMBER = r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?"
ELEMENT = re.compile(r"<(path|line|polyline|polygon|circle|ellipse|rect)\b([^>]*)>", re.I)
ATTRIBUTE = re.compile(r"([\w-]+)\s*=\s*(\"[^\"]*\"|'[^']*')")
STEPS = 14                  # points along one curve


def number(attributes: dict, name: str, default: float = 0.0) -> float:
    found = re.search(NUMBER, attributes.get(name, ""))
    return float(found.group()) if found else default


def cubic(a, b, c, d):
    for i in range(1, STEPS + 1):
        t = i / STEPS
        u = 1 - t
        yield (u ** 3 * a[0] + 3 * u * u * t * b[0] + 3 * u * t * t * c[0] + t ** 3 * d[0],
               u ** 3 * a[1] + 3 * u * u * t * b[1] + 3 * u * t * t * c[1] + t ** 3 * d[1])


def arc(start, rx, ry, turn, large, sweep, end):
    """SVG's elliptical arc, from its two ends to points along it."""
    if rx == 0 or ry == 0 or start == end:
        yield end
        return
    rx, ry, phi = abs(rx), abs(ry), math.radians(turn)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
    x, y = cos * dx + sin * dy, -sin * dx + cos * dy
    grow = x * x / (rx * rx) + y * y / (ry * ry)
    if grow > 1:
        rx, ry = rx * math.sqrt(grow), ry * math.sqrt(grow)
    top = rx * rx * ry * ry - rx * rx * y * y - ry * ry * x * x
    k = math.sqrt(max(0.0, top / (rx * rx * y * y + ry * ry * x * x))) * (-1 if large == sweep else 1)
    cx, cy = k * rx * y / ry, -k * ry * x / rx
    centre = (cos * cx - sin * cy + (start[0] + end[0]) / 2, sin * cx + cos * cy + (start[1] + end[1]) / 2)
    first = math.atan2((y - cy) / ry, (x - cx) / rx)
    delta = math.atan2((-y - cy) / ry, (-x - cx) / rx) - first
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    steps = max(4, int(abs(delta) / (2 * math.pi) * 40))
    for i in range(1, steps + 1):
        a = first + delta * i / steps
        yield (centre[0] + rx * math.cos(a) * cos - ry * math.sin(a) * sin, centre[1] + rx * math.cos(a) * sin + ry * math.sin(a) * cos)


def path(d: str) -> list:
    """The strokes of a path's d attribute. Stops quietly at anything it cannot read."""
    tokens = re.findall(rf"[MmLlHhVvCcSsQqTtAaZz]|{NUMBER}", d)
    out, stroke, here, start, command, control, last = [], [], (0.0, 0.0), (0.0, 0.0), "", None, ""
    i = 0

    def take(n):
        nonlocal i
        values = [float(v) for v in tokens[i:i + n]]
        if len(values) < n:
            raise ValueError
        i += n
        return values

    try:
        while i < len(tokens):
            if tokens[i].isalpha():
                command, i = tokens[i], i + 1
            elif not command or command in "Zz":
                break
            kind, relative = command.upper(), command.islower()
            base = here if relative else (0.0, 0.0)

            def point():
                x, y = take(2)
                return x + base[0], y + base[1]

            if kind == "M":
                if len(stroke) > 1:
                    out.append(stroke)
                here = start = point()
                stroke = [here]
                command = "l" if relative else "L"          # further pairs are lines
                last = "M"
                continue
            if not stroke:
                stroke = [here]
            if kind == "Z":
                stroke.append(start)
                out.append(stroke)
                stroke, here, last = [], start, "Z"
                continue
            if kind == "L":
                here = point()
                stroke.append(here)
            elif kind == "H":
                here = (take(1)[0] + base[0], here[1])
                stroke.append(here)
            elif kind == "V":
                here = (here[0], take(1)[0] + base[1])
                stroke.append(here)
            elif kind in "CS":
                if kind == "C":
                    one = point()
                else:
                    one = (2 * here[0] - control[0], 2 * here[1] - control[1]) if last in "CS" else here
                two, end = point(), point()
                stroke.extend(cubic(here, one, two, end))
                control, here = two, end
            elif kind in "QT":
                if kind == "Q":
                    q = point()
                else:
                    q = (2 * here[0] - control[0], 2 * here[1] - control[1]) if last in "QT" else here
                end = point()
                stroke.extend(cubic(here, (here[0] + 2 / 3 * (q[0] - here[0]), here[1] + 2 / 3 * (q[1] - here[1])),
                                    (end[0] + 2 / 3 * (q[0] - end[0]), end[1] + 2 / 3 * (q[1] - end[1])), end))
                control, here = q, end
            elif kind == "A":
                rx, ry, turn, large, sweep = take(5)
                end = point()
                stroke.extend(arc(here, rx, ry, turn, bool(large), bool(sweep), end))
                here = end
            last = kind
    except (ValueError, ZeroDivisionError, OverflowError):
        pass
    if len(stroke) > 1:
        out.append(stroke)
    return out


def strokes(text: str) -> list:
    out = []
    for kind, raw in ELEMENT.findall(text):
        kind = kind.lower()
        a = {name.lower(): value[1:-1] for name, value in ATTRIBUTE.findall(raw)}
        if kind == "path":
            out += path(a.get("d", ""))
        elif kind == "line":
            out.append([(number(a, "x1"), number(a, "y1")), (number(a, "x2"), number(a, "y2"))])
        elif kind in ("polyline", "polygon"):
            values = [float(v) for v in re.findall(NUMBER, a.get("points", ""))]
            points = list(zip(values[::2], values[1::2]))
            if len(points) > 1:
                out.append(points + points[:1] if kind == "polygon" else points)
        elif kind == "rect":
            x, y, w, h = (number(a, k) for k in ("x", "y", "width", "height"))
            if w > 0 and h > 0:
                out.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)])
        else:
            cx, cy = number(a, "cx"), number(a, "cy")
            rx = number(a, "rx", number(a, "r"))
            ry = number(a, "ry", number(a, "r"))
            if rx > 0 and ry > 0:
                out.append([(cx + rx * math.cos(i / 40 * 2 * math.pi), cy + ry * math.sin(i / 40 * 2 * math.pi)) for i in range(41)])
    return out


def view_box(text: str) -> tuple:
    found = re.search(rf"viewBox\s*=\s*[\"']\s*({NUMBER})[\s,]+({NUMBER})[\s,]+({NUMBER})[\s,]+({NUMBER})", text, re.I)
    x, y, w, h = (float(v) for v in found.groups()) if found else (0.0, 0.0, 100.0, 100.0)
    return (x, y, w, h) if w > 0 and h > 0 else (0.0, 0.0, 100.0, 100.0)
