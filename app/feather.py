"""The peacock feather that is Kris's pointer, and how it moves in each situation.

Drawn with its tip at (0, 0) and its stem trailing down and to the right.
"""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen

SCALE = 0.72
ONE_SHOT = {"click": 0.45, "keys": 0.55, "split": 0.9}     # these play once, then the previous mood returns
TINTS = {"ask": "#FF9F0A", "fail": "#FF5A4F", "done": "#34D36A"}

def pose(mood: str, t: float, level: float = 0.0, lean: float = 0.0) -> dict:
    """Where the feather sits `t` seconds into a mood. Pure numbers, so it can be tested."""
    p = {"angle": 0.0, "scale": 1.0, "dx": 0.0, "dy": 0.0, "fan": 0.0, "eye_x": 0.0, "eye_y": 0.0, "opacity": 1.0}
    if mood == "think":
        p.update(angle=9 * math.sin(t * 2.6), scale=1 + 0.035 * math.sin(t * 3.1), eye_x=2.4 * math.cos(t * 2.2), eye_y=1.8 * math.sin(t * 2.2))
    elif mood == "read":
        p.update(angle=5 * math.sin(t * 1.7), eye_x=4.2 * math.sin(t * 5.2), scale=1.05)
    elif mood == "move":
        p.update(angle=max(-24.0, min(24.0, lean)), fan=0.25)
    elif mood == "type":
        p.update(angle=7 * math.sin(t * 21), dx=1.8 * math.sin(t * 15), dy=1.6 * abs(math.sin(t * 21)), eye_y=1.0)
    elif mood == "click":
        dip = math.sin(math.pi * min(1.0, t / 0.26))
        p.update(scale=1 - 0.2 * dip, dx=-2.5 * dip, dy=-2.5 * dip, fan=0.5 * dip)
    elif mood == "keys":
        dip = abs(math.sin(math.pi * min(1.0, t / 0.55) * 2))
        p.update(scale=1 - 0.13 * dip, dy=3 * dip)
    elif mood == "open":
        k = min(1.0, t / 0.7)
        p.update(angle=360 * (1 - (1 - k) ** 3) if k < 1 else 6 * math.sin(t * 2.4), scale=1 + 0.18 * math.sin(math.pi * k), fan=1 - k)
    elif mood == "scroll":
        p.update(dy=7 * math.sin(t * 7.5), angle=4 * math.sin(t * 7.5))
    elif mood == "files":
        p.update(angle=8 * math.sin(t * 4), fan=0.35 + 0.25 * math.sin(t * 6))
    elif mood == "ask":
        beat = t % 1.5
        p.update(angle=17 * math.sin(beat * 30) * max(0.0, 1 - beat / 0.45), scale=1.08 + 0.05 * math.sin(t * 4), fan=0.3)
    elif mood == "point":
        nudge = 4.5 * abs(math.sin(t * 3.4))            # tapping at the thing you should click
        p.update(dx=nudge, dy=nudge, scale=1.04, fan=0.2)
    elif mood == "wait":
        p.update(scale=0.9, opacity=0.55 + 0.15 * math.sin(t * 1.8), angle=4 * math.sin(t * 1.2))
    elif mood == "listen":
        p.update(angle=3 * math.sin(t * 3), scale=1.04 + 0.22 * level, fan=min(1.0, 0.2 + level * 1.4))
    elif mood == "split":                              # Kris shakes as a clone comes out of it
        k = min(1.0, t / 0.9)
        p.update(scale=1 + 0.32 * math.sin(math.pi * k), fan=math.sin(math.pi * k), angle=16 * math.sin(3 * math.pi * k) * (1 - k))
    elif mood == "done":
        k = min(1.0, t / 0.55)
        p.update(scale=1 + 0.38 * math.sin(math.pi * k), fan=k, angle=-10 * math.sin(math.pi * k))
    elif mood == "fail":
        k = min(1.0, t / 0.4)
        p.update(angle=34 * k + 3 * math.sin(t * 9) * (1 - k), scale=1 - 0.08 * k)
    return p

def _path(points):
    """A path from SVG-like steps: ('M', x, y), ('C', x1, y1, x2, y2, x, y)."""
    path = QPainterPath()
    for kind, *v in points:
        if kind == "M":
            path.moveTo(v[0], v[1])
        else:
            path.cubicTo(v[0], v[1], v[2], v[3], v[4], v[5])
    path.closeSubpath()
    return path

# the same four shapes as the logo, with the tip moved to the origin
VANE = _path([("M", 0, 0), ("C", 15, 9, 24, 21, 24, 33), ("C", 24, 45, 14, 53, 0, 53), ("C", -14, 53, -24, 45, -24, 33), ("C", -24, 21, -15, 9, 0, 0)])
RING = _path([("M", 0, 15), ("C", 9, 21, 15, 28, 15, 36), ("C", 15, 44, 8, 49, 0, 49), ("C", -8, 49, -15, 44, -15, 36), ("C", -15, 28, -9, 21, 0, 15)])
EYE = _path([("M", 0, 26), ("C", 6, 26, 10, 30, 10, 36), ("C", 10, 41, 6, 45, 2.5, 45), ("C", 1, 45, 0.8, 42.4, 0, 42.4),
             ("C", -0.8, 42.4, -1, 45, -2.5, 45), ("C", -6, 45, -10, 41, -10, 36), ("C", -10, 30, -6, 26, 0, 26)])

def draw(painter: QPainter, at: QPointF, mood: str, t: float, level: float = 0.0, lean: float = 0.0, body: str = ""):
    p = pose(mood, t, level, lean)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setOpacity(painter.opacity() * p["opacity"])
    painter.translate(at + QPointF(p["dx"], p["dy"]))
    painter.rotate(-42 + p["angle"])
    painter.scale(SCALE * p["scale"], SCALE * p["scale"])

    stem = QPainterPath(QPointF(0, 50))
    stem.cubicTo(1, 66, 4, 78, 10 + 3 * math.sin(t * 3), 90)
    fan = p["fan"]
    for i in range(9):                                  # loose barbs that stir, and open out when excited
        along = 46 + i * 4.3
        x = 1.0 + max(0, i - 2) * 1.1
        stir = 2.2 * math.sin(t * 5 + i * 0.9)
        for side in (-1, 1):
            reach = (19 - i * 1.2) * (1 + 0.55 * fan)
            painter.setPen(QPen(QColor(79, 227, 198, 210 - i * 16), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            curve = QPainterPath(QPointF(x, along))
            curve.quadTo(QPointF(x + side * reach * 0.7, along - 3), QPointF(x + side * (reach + stir), along - 10 - 6 * fan))
            painter.drawPath(curve)

    painter.setPen(Qt.PenStyle.NoPen)                   # soft shadow
    for dx, alpha in ((5.0, 26), (3.0, 40)):
        painter.setBrush(QColor(0, 0, 0, alpha))
        painter.drawPath(VANE.translated(dx, dx))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor("#FFFFFF"), 5.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawPath(stem)
    painter.setPen(QPen(QColor("#1FA99A"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawPath(stem)

    vane = QLinearGradient(0, 0, 0, 53)
    vane.setColorAt(0, QColor(body).lighter(125) if body else QColor("#46E0C3"))
    vane.setColorAt(1, QColor(body).darker(180) if body else QColor("#0E7C6C"))
    painter.setBrush(vane)
    painter.setPen(QPen(QColor("#FFFFFF"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(VANE)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(TINTS.get(mood, "#CFFBE6")))
    painter.drawPath(RING)
    painter.translate(p["eye_x"], p["eye_y"])
    painter.setBrush(QColor("#10275E"))
    painter.drawPath(EYE)
    painter.setBrush(QColor(255, 255, 255, 235))
    painter.drawEllipse(QPointF(3.6, 32.5), 2.3, 2.3)
    painter.restore()

def mini(painter: QPainter, at: QPointF, angle: float, size: float, colour: QColor):
    """A tiny feather for bursts and trails."""
    painter.save()
    painter.translate(at)
    painter.rotate(angle)
    painter.scale(size, size)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawPath(VANE)
    painter.restore()
