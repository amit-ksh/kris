"""Kris's own pointer on your screen: where it is going, what it touches, what it is reading.

Small click-through windows that move, never one large one, so drawing stays cheap.
"""
import math
import time

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import feather

ACCENT = QColor("#2FD4B6")
TICK = 15
SPLIT = 0.9                 # seconds a clone takes to come out of Kris's feather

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

def mix(first: str, second: str, k: float) -> str:
    """The colour part of the way from one to another."""
    a, b = QColor(first), QColor(second)
    return QColor(int(a.red() + (b.red() - a.red()) * k), int(a.green() + (b.green() - a.green()) * k),
                  int(a.blue() + (b.blue() - a.blue()) * k)).name()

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

    def __init__(self, colour: str = "", name: str = ""):
        super().__init__()
        self.colour, self.name = colour, name       # set for a clone, so you can tell them apart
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
        self.split_at, self.after_split = 0.0, None     # a clone being born, and where it goes next

    def split_from(self, origin: QPoint, to: QPoint):
        """A clone is born: it peels away from Kris's feather in an arc, turning its own colour."""
        self.stop_now()
        self.appear(origin)
        self.split_at, self.born, self.after_split = time.time(), 0.0, None     # the split is its entrance
        start, end = QPointF(origin), QPointF(to)
        self.path = (start, QPointF((start.x() + end.x()) / 2, min(start.y(), end.y()) - 90), end)
        self.begun, self.duration = time.time(), SPLIT

    def splitting(self) -> float:
        """Seconds of the split still to play, 0 once it is over."""
        return max(0.0, self.split_at + SPLIT - time.time()) if self.split_at else 0.0

    def hide_soon(self):
        """Go, but not in the middle of being born."""
        if self.splitting():
            self.leave(self.splitting())
        else:
            self.stop_now()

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
        if self.splitting():
            self.after_split = QPoint(to)               # finish coming out first
            return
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
        self.path, self.split_at, self.after_split = None, 0.0, None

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
        if self.after_split is not None and not self.splitting():
            to, self.after_split = self.after_split, None
            self.glide(to)
        if self.leaving and now > self.leaving + 0.35:
            self.stop_now()
        self.update()

    def paintEvent(self, event):
        now = time.time()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        born = min(1.0, (now - self.born) / 0.3)
        left = self.splitting()
        out = 1.0 - left / SPLIT if left else 1.0               # how far out of Kris's feather a clone is
        body = mix("#2FD4B6", self.colour, ease(out)) if left and self.colour else self.colour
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
        colour = QColor(feather.TINTS.get(mood, body or "#2FD4B6"))
        swell = 1.0 + 0.07 * math.sin(now * 2.6) + (0.75 * self.level if self.level >= 0 else 0.0)
        radius = 34 * swell
        glow = QRadialGradient(centre, radius)
        for stop, alpha in ((0.0, 120), (0.55, 55), (1.0, 0)):
            glow.setColorAt(stop, QColor(colour.red(), colour.green(), colour.blue(), alpha))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, radius, radius)
        if self.level >= 0 or mood in ("ask", "point"):           # rings while it listens, points or needs you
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
                shade = QColor(body) if left else tint(1.0)
                shade.setAlphaF(min(1.0, (0.3 + 0.1 * i) if left else (0.1 + 0.08 * i)))
                feather.mini(painter, tip + offset, -42, 0.1 + 0.022 * i, shade)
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
        if left:                                                  # it spins out, swelling, and settles
            size = 0.4 + 0.6 * ease(out) + 0.28 * math.sin(math.pi * out)
            painter.save()
            painter.translate(tip)
            painter.rotate(-360 * (1 - ease(out)))
            painter.scale(size, size)
            painter.translate(-tip)
        feather.draw(painter, tip, mood, t, max(0.0, self.level), self.lean, body)
        if left:
            painter.restore()
        if self.name and out > 0.7:
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            width = painter.fontMetrics().horizontalAdvance(self.name) + 14
            pop = min(1.0, (out - 0.7) / 0.3)                      # the name pops in once it is out
            grow = pop + 0.25 * math.sin(math.pi * pop)
            chip = QRectF(tip.x() + 30, tip.y() + 52, width, 17)
            painter.save()
            painter.translate(chip.center())
            painter.scale(grow, grow)
            painter.translate(-chip.center())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self.colour or "#2FD4B6"))
            painter.drawRoundedRect(chip, 8.5, 8.5)
            painter.setPen(QColor("#06211C"))
            painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, self.name)
            painter.restore()

        if mood == "done" and t < 0.9:                            # a burst of small feathers
            for i in range(10):
                angle = i * 0.628
                far = 16 + 46 * ease(min(1.0, t / 0.8))
                feather.mini(painter, centre + QPointF(math.cos(angle) * far, math.sin(angle) * far),
                             math.degrees(angle) - 90, 0.17, QColor(52, 211, 106, int(230 * max(0.0, 1 - t / 0.9))))

class Split(Ghost):
    """Where a clone comes out: a flash, rings in both colours and a swirl of little feathers."""
    SIZE = 240

    def __init__(self):
        super().__init__()
        self.resize(self.SIZE, self.SIZE)
        self.begun, self.colour = 0.0, "#2FD4B6"

    def burst(self, at: QPoint, colour: str):
        self.begun, self.colour = time.time(), colour
        self.move(at - QPoint(self.SIZE // 2, self.SIZE // 2))
        self.show()
        self.raise_()
        self.timer.start()

    def step(self):
        if time.time() - self.begun > SPLIT:
            self.timer.stop()
            return self.hide()
        self.update()

    def paintEvent(self, event):
        k = min(1.0, (time.time() - self.begun) / SPLIT)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        centre = QPointF(self.SIZE / 2, self.SIZE / 2)
        flash = max(0.0, 1.0 - k * 2.6)
        glow = QRadialGradient(centre, 46)
        glow.setColorAt(0, QColor(235, 255, 250, int(230 * flash)))
        glow.setColorAt(1, tint(0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(centre, 46, 46)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for delay, base in ((0.0, "#2FD4B6"), (0.2, self.colour)):          # Kris's ring, then the clone's
            r = (k - delay) / (1 - delay)
            if 0 <= r <= 1:
                ring = QColor(base)
                ring.setAlpha(int(230 * (1 - r)))
                painter.setPen(QPen(ring, 3.2 * (1 - r) + 0.8))
                painter.drawEllipse(centre, 10 + 92 * ease(r), 10 + 92 * ease(r))
        for i in range(10):
            angle = i * math.pi / 5 + 2.4 * ease(k)
            far = 12 + 74 * ease(k)
            colour = QColor(self.colour if i % 2 else "#2FD4B6")
            colour.setAlpha(int(235 * (1 - k)))
            feather.mini(painter, centre + QPointF(math.cos(angle) * far, math.sin(angle) * far),
                         math.degrees(angle) + 90, 0.22 * (1 - 0.45 * k), colour)

def landing_spot(origin: QPoint, number: int) -> QPoint:
    """Where a new clone settles: right of Kris, then left, then above, and always on the screen."""
    dx, dy = ((140, -40), (-160, -40), (10, -150))[(number - 1) % 3]
    screen = QGuiApplication.screenAt(origin) or QGuiApplication.primaryScreen()
    area = screen.availableGeometry()
    return QPoint(max(area.left() + 20, min(origin.x() + dx, area.right() - 110)),
                  max(area.top() + 20, min(origin.y() + dy, area.bottom() - 120)))

def brackets(painter: QPainter, box: QRectF, arm: float):
    """The four corners of a box."""
    for x, y, dx, dy in ((box.left(), box.top(), 1, 1), (box.right(), box.top(), -1, 1),
                         (box.left(), box.bottom(), 1, -1), (box.right(), box.bottom(), -1, -1)):
        painter.drawLine(QPointF(x, y), QPointF(x + dx * arm, y))
        painter.drawLine(QPointF(x, y), QPointF(x, y + dy * arm))

def glowing(painter: QPainter, alpha: float, draw, core: float = 2.0):
    """Draw something three times, wide and faint to thin and bright, so it looks lit."""
    for width, strength in ((core + 7, 0.10), (core + 3, 0.24), (core, 1.0)):
        painter.setPen(QPen(tint(alpha * strength), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        draw()

class Frame(Ghost):
    """A lock-on round the thing Kris is about to touch, or a scan over the window it is reading."""
    PAD, SWEEP, TRAIL, GRID = 30, 0.75, 130, 22

    def __init__(self):
        super().__init__()
        self.kind, self.begun, self.life, self.held = "ring", 0.0, 1.2, False
        self.found, self.hits = [], {}          # what the scan has to light up, and when each was reached

    def around(self, target: QRect, kind: str = "ring", hold: bool = False):
        self.kind, self.begun, self.held = kind, time.time(), hold
        self.life = 1e9 if hold else 1.15 if kind == "ring" else 1.7     # held: stays until they have done it
        self.found, self.hits = [], {}
        self.setGeometry(target.adjusted(-self.PAD, -self.PAD, self.PAD, self.PAD))
        self.show()
        self.raise_()
        self.timer.start()

    def show_found(self, rects: list):
        """The elements really found in the window: each lights up as the beam reaches it."""
        if self.kind != "scan" or not self.isVisible():
            return
        area = self.geometry()
        self.found = [QRectF(r.translated(-area.topLeft())) for r in rects[:80]
                      if r.width() > 3 and r.height() > 3 and area.contains(r.center())]
        self.hits = {}

    def release(self):
        if self.held:
            self.held = False
            self.stop_now()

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
        fade = min(1.0, age / 0.12) * min(1.0, max(0.0, self.life - age) / 0.3)
        inner = QRectF(self.rect()).adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD)
        if self.kind == "ring":
            self._lock(painter, inner, age, fade)
        else:
            self._scan(painter, inner, age, fade)

    def _lock(self, painter, inner, age, fade):
        grow = 4 + 18 * (1 - ease(min(1.0, age / 0.38)))                 # the corners close in on the target
        if self.held:
            grow += 2.5 * math.sin(age * 4)                              # and breathe while waiting for you
        box = inner.adjusted(-grow, -grow, grow, grow)
        painter.setPen(QPen(tint(0.14 * fade), 6))
        painter.drawRoundedRect(box, 9, 9)
        dashes = QPen(tint(0.7 * fade), 1.2)
        dashes.setDashPattern([4, 5])
        dashes.setDashOffset(-age * 22)                                  # they march round it
        painter.setPen(dashes)
        painter.drawRoundedRect(box, 7, 7)
        arm = max(6.0, min(18.0, box.width() / 3, box.height() / 2.5))
        glowing(painter, fade, lambda: brackets(painter, box, arm), 2.4)
        k = (age - 0.38) / 0.4                                           # one pulse as it locks
        if 0 <= k <= 1:
            painter.setPen(QPen(tint((1 - k) * 0.8 * fade), 1.4))
            painter.drawRoundedRect(box.adjusted(-14 * k, -14 * k, 14 * k, 14 * k), 10, 10)

    def _scan(self, painter, inner, age, fade):
        progress = ease(min(1.0, age / self.SWEEP))
        y = inner.top() + inner.height() * progress
        beam = fade * max(0.0, min(1.0, 1 - (age - self.SWEEP) / 0.25))
        painter.fillRect(inner, tint(0.035 * fade))
        top = max(inner.top(), y - self.TRAIL)
        band = QLinearGradient(0, y - self.TRAIL, 0, y)
        band.setColorAt(0, tint(0))
        band.setColorAt(1, tint(0.24 * beam))
        painter.fillRect(QRectF(inner.left(), top, inner.width(), y - top), band)
        columns = [inner.left() + self.GRID / 2 + i * self.GRID for i in range(int(inner.width() / self.GRID))]
        row = inner.top() + math.ceil((top - inner.top()) / self.GRID) * self.GRID
        while row < y:                                                   # a dot grid wakes behind the beam
            painter.setPen(QPen(tint(0.8 * beam * (1 - (y - row) / self.TRAIL)), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPoints(QPolygonF([QPointF(x, row) for x in columns]))
            row += self.GRID
        line = lambda: painter.drawLine(QPointF(inner.left(), y), QPointF(inner.right(), y))
        glowing(painter, beam, line, 2.0)
        painter.setPen(QPen(QColor(235, 255, 250, int(230 * beam)), 1))
        line()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(235, 255, 250, int(255 * beam)))
        for x in (inner.left(), inner.right()):
            painter.drawEllipse(QPointF(x, y), 3.2, 3.2)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for i, item in enumerate(self.found):                            # lock a bracket on each thing it found
            if y < item.center().y():
                continue
            since = age - self.hits.setdefault(i, age)
            flash = max(0.0, 1 - since / 0.35)
            box = item.adjusted(-3 - 7 * flash, -3 - 7 * flash, 3 + 7 * flash, 3 + 7 * flash)
            painter.fillRect(item, tint(0.22 * flash * fade))
            painter.setPen(QPen(tint((0.6 + 0.4 * flash) * fade), 1.5))
            brackets(painter, box, max(3.0, min(9.0, box.width() / 3, box.height() / 3)))

        out = 16 * (1 - ease(min(1.0, age / 0.3)))
        frame = inner.adjusted(-out, -out, out, out)
        arm = min(36.0, frame.width() / 4, frame.height() / 4)
        glowing(painter, fade, lambda: brackets(painter, frame, arm), 2.6)
        ticks = QPen(tint(0.7 * fade), 4)
        ticks.setDashPattern([0.4, 1.8])
        ticks.setCapStyle(Qt.PenCapStyle.FlatCap)
        ticks.setDashOffset(-age * 9)
        painter.setPen(ticks)
        painter.drawLine(QPointF(frame.left() + arm + 8, frame.top() - 6), QPointF(frame.right() - arm - 8, frame.top() - 6))
        painter.drawLine(QPointF(frame.right() - arm - 8, frame.bottom() + 6), QPointF(frame.left() + arm + 8, frame.bottom() + 6))
        self._chip(painter, inner, fade, f"KRIS  \u00b7  {len(self.hits)} FOUND" if self.hits else "KRIS  \u00b7  SCANNING")

    def _chip(self, painter, inner, fade, text):
        font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 22
        screen = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        above = inner.top() - 27
        top = above if self.y() + above >= screen.geometry().top() else inner.top() + 8      # a maximised window
        chip = QRectF(inner.center().x() - width / 2, top, width, 19)
        painter.setPen(QPen(tint(0.85 * fade), 1))
        painter.setBrush(QColor(7, 14, 18, int(225 * fade)))
        painter.drawRoundedRect(chip, 9.5, 9.5)
        painter.setPen(QColor(214, 255, 243, int(255 * fade)))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)

class Edge(Ghost):
    """One side of the screen glow. Four thin windows, so the middle of your screen is never covered."""
    def __init__(self, aura, side: str):
        super().__init__()
        self.aura, self.side = aura, side
        self.timer.stop()

    def paintEvent(self, event):
        aura, now = self.aura, time.time()
        fade = aura.strength()
        flat = self.side in ("top", "bottom")
        length, thick = (self.width(), self.height()) if flat else (self.height(), self.width())
        painter = QPainter(self)
        colour = aura.colour

        def shade(alpha):
            return QColor(colour.red(), colour.green(), colour.blue(), max(0, min(255, int(alpha * 255))))

        def band(depth):                                   # a strip `depth` deep along the outer edge
            return {"top": QRectF(0, 0, length, depth), "bottom": QRectF(0, thick - depth, length, depth),
                    "left": QRectF(0, 0, depth, length), "right": QRectF(thick - depth, 0, depth, length)}[self.side]

        inward = {"top": (0, 0, 0, thick), "bottom": (0, thick, 0, 0), "left": (0, 0, thick, 0), "right": (thick, 0, 0, 0)}[self.side]
        glow = QLinearGradient(*inward)
        breathe = 0.78 + 0.22 * math.sin(now * 2.2)
        glow.setColorAt(0, shade(0.42 * fade * breathe))
        glow.setColorAt(0.45, shade(0.12 * fade * breathe))
        glow.setColorAt(1, shade(0))
        painter.fillRect(self.rect(), glow)

        width, height = aura.width, aura.height            # two lights that run clockwise round the screen
        start = {"top": 0, "right": width, "bottom": width + height, "left": 2 * width + height}[self.side]
        total, reach = 2 * (width + height), 260
        for offset in (0.0, 0.5):
            head = ((now * 0.16 + offset) % 1) * total
            for place in (head - total, head, head + total):
                local = place - start
                if not -reach < local < length + reach:
                    continue
                along = local if self.side in ("top", "right") else length - local
                ends = (along - reach, 0, along + reach, 0) if flat else (0, along - reach, 0, along + reach)
                for depth, strength in ((3, 1.0), (9, 0.32)):
                    light = QLinearGradient(*ends)
                    light.setColorAt(0, shade(0))
                    light.setColorAt(0.5, shade(strength * fade))
                    light.setColorAt(1, shade(0))
                    painter.fillRect(band(depth), light)

class Aura(QObject):
    """A glow round the edges of the screen, so it is always plain that Kris is at work."""
    THICK = 18

    def __init__(self):
        super().__init__()
        self.colour, self.begun, self.ending = QColor(ACCENT), 0.0, 0.0
        self.width = self.height = 0
        self.strips = [Edge(self, side) for side in ("top", "right", "bottom", "left")]
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.step)

    def isVisible(self) -> bool:
        return self.strips[0].isVisible()

    def start(self, at: QPoint = None):
        screen = QGuiApplication.screenAt(at or QCursor.pos()) or QGuiApplication.primaryScreen()
        g, t = screen.geometry(), self.THICK
        self.width, self.height = g.width(), g.height()
        places = (QRect(g.x(), g.y(), g.width(), t), QRect(g.x() + g.width() - t, g.y(), t, g.height()),
                  QRect(g.x(), g.y() + g.height() - t, g.width(), t), QRect(g.x(), g.y(), t, g.height()))
        if not self.isVisible():
            self.begun = time.time()
        self.colour, self.ending = QColor(ACCENT), 0.0
        for strip, place in zip(self.strips, places):
            strip.setGeometry(place)
            strip.show()
            strip.raise_()
        self.timer.start()

    def feel(self, colour: str = ""):
        self.colour = QColor(colour) if colour else QColor(ACCENT)

    def finish(self, colour: str = "", after: float = 0.9):
        if self.isVisible():
            self.feel(colour)
            self.ending = time.time() + after

    def strength(self) -> float:
        now = time.time()
        fade = min(1.0, (now - self.begun) / 0.45)
        return fade * max(0.0, 1 - (now - self.ending) / 0.6) if self.ending and now > self.ending else fade

    def stop_now(self):
        self.timer.stop()
        for strip in self.strips:
            strip.hide()

    def step(self):
        if self.ending and time.time() > self.ending + 0.6:
            return self.stop_now()
        for strip in self.strips:
            strip.update()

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
