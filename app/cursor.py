"""Kris's own pointer on your screen: where it is going, what it touches, what it is reading.

Small click-through windows that move, never one large one, so drawing stays cheap.
"""
import math
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import feather

ACCENT = QColor("#2FD4B6")
TICK = 15

def tint(alpha: float) -> QColor:
    return QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), max(0, min(255, int(alpha * 255))))

def logical(rect) -> QRect:
    """A rectangle in physical pixels (from the system) as Qt's logical coordinates."""
    x, y, w, h = (int(v) for v in rect)
    screen = QGuiApplication.primaryScreen()
    for candidate in QGuiApplication.screens():
        g, r = candidate.geometry(), candidate.devicePixelRatio()
        if QRect(g.x(), g.y(), int(g.width() * r), int(g.height() * r)).contains(x + w // 2, y + h // 2):
            screen = candidate
    g, ratio = screen.geometry(), screen.devicePixelRatio()
    return QRect(int(g.x() + (x - g.x()) / ratio), int(g.y() + (y - g.y()) / ratio), int(w / ratio), int(h / ratio))

def ease(t: float) -> float:
    """Quick to leave, gentle to arrive."""
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2

class Ghost(QWidget):
    """A see-through window that neither takes clicks nor the keyboard."""
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool
                         | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.timer = QTimer(self)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self.step)

    def step(self):
        self.update()

class Pointer(Ghost):
    """Kris's feather. `moved` fires while it travels so the caption can follow."""
    moved = Signal(QPoint)
    SIZE, TIP = 190, QPoint(78, 80)

    def __init__(self):
        super().__init__()
        self.resize(self.SIZE, self.SIZE)
        self.tip = QPointF()
        self.path = None
        self.begun = self.duration = self.clicked = self.born = 0.0
        self.leaving = 0.0
        self.thinking = False
        self.level = -1.0               # voice loudness while listening, else -1
        self.mood, self.mood_since = "think", 0.0
        self.base, self.base_since = "think", 0.0   # what to return to after a click
        self.lean, self.trail = 0.0, []

    def position(self) -> QPoint:
        return self.tip.toPoint()

    def destination(self) -> QPoint:
        return self.path[2].toPoint() if self.path else self.position()

    def appear(self, at: QPoint = None):
        if not self.isVisible():
            self.tip = QPointF(at or QCursor.pos())
            self.born = time.time()
            self.path = None
        self.leaving = 0.0
        self._place()
        self.show()
        self.raise_()
        self.timer.start()

    def glide(self, to: QPoint):
        """Travel along a shallow curve; longer trips take a little longer."""
        self.appear()
        start, end = QPointF(self.tip), QPointF(to)
        delta = end - start
        distance = math.hypot(delta.x(), delta.y())
        if distance < 2:
            return
        bend = min(90.0, distance * 0.18)
        normal = QPointF(-delta.y() / distance, delta.x() / distance)
        middle = start + delta * 0.5 + normal * bend
        self.path = (start, middle, end)
        self.begun = time.time()
        self.duration = max(0.2, min(0.42, 0.16 + distance / 3200))
        self.thinking = False

    def feel(self, mood: str):
        """Change how the feather behaves. Clicks and key presses play once, then it carries on."""
        now = time.time()
        if mood in feather.ONE_SHOT:
            self.mood, self.mood_since = mood, now
        elif mood != self.base or self.mood != mood:
            self.base = self.mood = mood
            self.base_since = self.mood_since = now

    def click(self):
        self.clicked = time.time()
        self.feel("click")

    def think(self, on: bool = True):
        self.thinking = on
        if on:
            self.feel("think")

    def listen(self, level: float):
        """The feather fans out with your voice; pass -1 when not listening."""
        if level < 0:
            self.level = -1.0
            if self.mood == "listen":
                self.feel("think")
            return
        self.level = min(1.0, level) if self.level < 0 else self.level * 0.45 + min(1.0, level) * 0.55
        self.feel("listen")

    def leave(self, after: float = 0.0):
        self.leaving = time.time() + after

    def stop_now(self):
        self.timer.stop()
        self.hide()
        self.path = None

    def _place(self):
        self.move(self.position() - self.TIP)

    def step(self):
        now = time.time()
        if self.path:
            t = min(1.0, (now - self.begun) / self.duration)
            k = ease(t)
            a, b, c = self.path
            self.tip = a * (1 - k) ** 2 + b * (2 * (1 - k) * k) + c * k ** 2
            if t >= 1.0:
                self.path = None
            self._place()
            self.moved.emit(self.position())
        if self.leaving and now > self.leaving + 0.35:
            self.stop_now()
        self.update()

    def paintEvent(self, event):
        now = time.time()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        born = min(1.0, (now - self.born) / 0.3)
        fade = born
        if self.leaving and now > self.leaving:
            fade *= max(0.0, 1 - (now - self.leaving) / 0.35)
        painter.setOpacity(fade)
        tip = QPointF(self.TIP)
        if self.mood in feather.ONE_SHOT and now - self.mood_since > feather.ONE_SHOT[self.mood]:
            self.mood, self.mood_since = self.base, self.base_since
        mood = "move" if self.path else self.mood
        t = now - self.mood_since

        centre = tip + QPointF(12, 14)                            # a soft glow in the colour of the moment
        colour = QColor(feather.TINTS.get(mood, "#2FD4B6"))
        swell = 1.0 + 0.07 * math.sin(now * 2.6) + (0.75 * self.level if self.level >= 0 else 0.0)
        radius = 34 * swell
        glow = QRadialGradient(centre, radius)
        for stop, alpha in ((0.0, 120), (0.55, 55), (1.0, 0)):
            glow.setColorAt(stop, QColor(colour.red(), colour.green(), colour.blue(), alpha))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, radius, radius)
        if self.level >= 0 or mood == "ask":                      # rings while it listens or needs you
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for k in ((now * 0.9) % 1, (now * 0.9 + 0.5) % 1):
                painter.setPen(QPen(QColor(colour.red(), colour.green(), colour.blue(), int(150 * (1 - k))), 1.6))
                painter.drawEllipse(centre, 18 + 36 * k, 18 + 36 * k)

        age = now - self.clicked                                  # ripples where it clicked
        if age < 0.55:
            for delay in (0.0, 0.12):
                k = (age - delay) / 0.43
                if 0 <= k <= 1:
                    painter.setPen(QPen(tint((1 - k) * 0.85), 2.2))
                    painter.setBrush(tint((1 - k) * 0.16))
                    painter.drawEllipse(tip, 6 + 30 * ease(k), 6 + 30 * ease(k))

        here = self.tip                                           # a trail behind it while it flies
        self.lean = self.lean * 0.6 + ((here.x() - self.trail[-1].x()) * 2.2 if self.trail else 0.0) * 0.4
        self.trail = (self.trail + [QPointF(here)])[-7:] if self.path else []
        for i, past in enumerate(self.trail[:-1]):
            offset = past - here
            if abs(offset.x()) + abs(offset.y()) > 4:
                feather.mini(painter, tip + offset, -42, 0.1 + 0.022 * i, tint(0.1 + 0.08 * i))
        if mood == "type":                                        # ink dots off the quill
            painter.setPen(Qt.PenStyle.NoPen)
            for i in range(4):
                k = (now * 2.4 + i * 0.25) % 1
                painter.setBrush(tint(0.9 * (1 - k)))
                painter.drawEllipse(tip + QPointF(-4 - 20 * k, 3 + 3 * math.sin(i * 2 + now * 9)), 2.4 * (1 - k) + 0.6, 2.4 * (1 - k) + 0.6)
        if mood == "files":                                       # little pages circling
            painter.setPen(QPen(QColor("#FFFFFF"), 1.2))
            painter.setBrush(tint(0.9))
            for i in range(3):
                angle = now * 3.2 + i * 2.1
                page = centre + QPointF(math.cos(angle) * 34, math.sin(angle) * 22)
                painter.drawRoundedRect(QRectF(page.x() - 4, page.y() - 5, 8, 10), 2, 2)

        if born < 1.0:                                            # it unfurls as it arrives
            painter.translate(tip)
            painter.rotate(-70 * (1 - ease(born)))
            painter.scale(0.4 + 0.6 * ease(born), 0.4 + 0.6 * ease(born))
            painter.translate(-tip)
        feather.draw(painter, tip, mood, t, max(0.0, self.level), self.lean)

        if mood == "done" and t < 0.9:                            # a burst of small feathers
            for i in range(10):
                angle = i * 0.628
                far = 16 + 46 * ease(min(1.0, t / 0.8))
                feather.mini(painter, centre + QPointF(math.cos(angle) * far, math.sin(angle) * far),
                             math.degrees(angle) - 90, 0.17, QColor(52, 211, 106, int(230 * max(0.0, 1 - t / 0.9))))

class Frame(Ghost):
    """A ring around the thing it is about to touch, or a sweep over the window it is reading."""
    PAD = 26

    def __init__(self):
        super().__init__()
        self.kind, self.begun, self.life = "ring", 0.0, 1.2

    def around(self, target: QRect, kind: str = "ring"):
        self.kind, self.begun = kind, time.time()
        self.life = 1.15 if kind == "ring" else 1.5
        self.setGeometry(target.adjusted(-self.PAD, -self.PAD, self.PAD, self.PAD))
        self.show()
        self.raise_()
        self.timer.start()

    def stop_now(self):
        self.timer.stop()
        self.hide()

    def step(self):
        if time.time() - self.begun > self.life:
            return self.stop_now()
        self.update()

    def paintEvent(self, event):
        age = time.time() - self.begun
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        fade = min(1.0, age / 0.16) * min(1.0, max(0.0, self.life - age) / 0.3)
        inner = QRectF(self.rect()).adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        if self.kind == "ring":
            grow = 5 + 14 * (1 - ease(min(1.0, age / 0.42)))          # closes in on the target
            box = inner.adjusted(-grow, -grow, grow, grow)
            painter.setPen(QPen(tint(0.22 * fade), 7))
            painter.drawRoundedRect(box, 10, 10)
            painter.setPen(QPen(tint(fade), 2))
            painter.drawRoundedRect(box, 10, 10)
        else:
            painter.setPen(QPen(tint(0.75 * fade), 2))
            painter.drawRoundedRect(inner, 12, 12)
            y = inner.top() + inner.height() * ease(min(1.0, age / 1.15))
            band = QLinearGradient(0, y - 70, 0, y)
            band.setColorAt(0, tint(0))
            band.setColorAt(1, tint(0.2 * fade))
            painter.fillRect(QRectF(inner.left() + 2, max(inner.top(), y - 70), inner.width() - 4, min(70, y - inner.top())), band)
            painter.setPen(QPen(tint(0.9 * fade), 1.6))
            painter.drawLine(QPointF(inner.left() + 2, y), QPointF(inner.right() - 2, y))

def beside(size: tuple, anchor: QPoint, avoid: QRect = None) -> QPoint:
    """Where to put a window of `size` next to a point, on screen and clear of `avoid`."""
    width, height = size
    screen = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    keep = avoid if avoid is not None and not avoid.isNull() else QRect(anchor.x(), anchor.y(), 18, 24)
    keep = keep.united(QRect(anchor.x() - 8, anchor.y() - 8, 68, 72))        # room for the feather
    below = QPoint(anchor.x() + 4, keep.bottom() + 6)
    above = QPoint(anchor.x() + 4, keep.top() - height - 6)
    right = QPoint(keep.right() + 8, anchor.y() - height // 3)
    left = QPoint(keep.left() - width - 8, anchor.y() - height // 3)

    def clamped(p):
        return QPoint(max(area.left(), min(p.x(), area.right() - width)), max(area.top(), min(p.y(), area.bottom() - height)))

    for option in (below, above, right, left):
        place = clamped(option)
        if not QRect(place.x(), place.y(), width, height).intersects(keep):
            return place
    return clamped(below)
