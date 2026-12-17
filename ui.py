"""
ui.py - Turtle's main window and the system-tray icon (PySide6 / Qt).

The window: a glass sphere with a glowing turtle inside, two orbit rings, a light platform,
your words on the left, Turtle's answer on the right, and voice bars around the mic button.
Moods:
    listening  - emerald green, voice bars follow your voice
    thinking   - teal, the orbits spin faster
    speaking   - bright green, the sphere and bars move with Turtle's voice
    sleeping   - window fades out
Buttons: mic = talk, the bar-chart icon = laptop dashboard, gear = settings, >_ = log, x = hide.
Drag anywhere else to move the window.

Everything is drawn by hand with QPainter 60 times per second.

Test it on its own (a demo that cycles through the moods):   python ui.py
"""

import math
import random
import sys
import time

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal, QObject
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

# Colours for each mood: (main glow, accent). Emerald green, like the Turtle design.
PALETTE = {
    "listening": (QColor(0, 230, 160), QColor(120, 255, 210)),
    "thinking": (QColor(0, 200, 230), QColor(140, 255, 240)),
    "speaking": (QColor(20, 240, 170), QColor(190, 255, 230)),
    "idle": (QColor(0, 190, 140), QColor(90, 230, 190)),
}
STATUS_TEXT = {"listening": "Listening...", "thinking": "Thinking...", "speaking": "Speaking...", "idle": "Ready"}


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Blend two colours: t=0 gives a, t=1 gives b."""
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def alpha(color: QColor, a: int) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(a))))
    return c


def turtle_path(cx: float, cy: float, size: float) -> QPainterPath:
    """A little turtle seen from the side (shell, head, legs), centred on cx, cy."""
    s = size
    path = QPainterPath()
    shell = QPainterPath()                     # dome-shaped shell
    shell.moveTo(cx - 0.62 * s, cy + 0.12 * s)
    shell.cubicTo(cx - 0.55 * s, cy - 0.55 * s, cx + 0.45 * s, cy - 0.58 * s, cx + 0.55 * s, cy + 0.12 * s)
    shell.closeSubpath()
    path.addPath(shell)
    path.addRoundedRect(QRectF(cx - 0.7 * s, cy + 0.08 * s, 1.36 * s, 0.13 * s), 0.06 * s, 0.06 * s)  # rim
    path.addEllipse(QPointF(cx + 0.78 * s, cy - 0.02 * s), 0.2 * s, 0.16 * s)                        # head
    path.addRoundedRect(QRectF(cx + 0.5 * s, cy - 0.02 * s, 0.25 * s, 0.13 * s), 0.05 * s, 0.05 * s)  # neck
    for x in (-0.42, 0.28):                                                                           # legs
        path.addRoundedRect(QRectF(cx + x * s, cy + 0.15 * s, 0.17 * s, 0.2 * s), 0.07 * s, 0.07 * s)
    tail = QPainterPath()
    tail.moveTo(cx - 0.68 * s, cy + 0.1 * s)
    tail.lineTo(cx - 0.86 * s, cy + 0.2 * s)
    tail.lineTo(cx - 0.66 * s, cy + 0.2 * s)
    tail.closeSubpath()
    path.addPath(tail)
    return path.simplified()


class OrbWindow(QWidget):
    """The main Turtle window: a glass sphere with a turtle inside, orbit rings, a voice wave."""

    mic_clicked = Signal()
    dashboard_clicked = Signal()
    settings_clicked = Signal()
    log_clicked = Signal()

    W, H = 860, 450               # the big window: for long answers and "show me" requests
    SMALL_W, SMALL_H = 560, 132   # the small window: for quick questions (time, "open Spotify"...)

    def __init__(self):
        super().__init__()
        # A borderless, see-through window that floats above everything and isn't in the taskbar.
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # don't steal focus from what you're typing
        self.resize(self.SMALL_W, self.SMALL_H)
        self.setMouseTracking(True)

        self.state = "idle"
        self.level = 0.0             # smoothed loudness 0..1
        self.target_level = 0.0
        self.spin = 0.0              # orbit rotation
        self.spin_speed = 0.0
        self.color = PALETTE["idle"][0]
        self.accent = PALETTE["idle"][1]
        self.caption_you = ""
        self.caption_turtle = ""
        self.user_name = ""
        self.started = time.time()
        self.wave = [0.0] * 40       # recent loudness values, drawn as the bars around the mic
        self.hover = None
        self.drag_from = None
        self.buttons = {}            # name -> QRectF, filled in while painting
        self.compact = True          # start small; grow when an answer needs room

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setEasingCurve(QEasingCurve.InOutCubic)
        self.fade.finished.connect(self._after_fade)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)         # ~60 frames per second

    # -------------------------------------------------------------- called from main
    def set_state(self, state):
        if state == "sleeping":
            self.fade_out()
            return
        self.state = state
        if state == "listening":
            self.caption_turtle = ""
        if not self.isVisible() or self.windowOpacity() < 1:
            self.fade_in()

    def set_level(self, level):
        self.target_level = max(0.0, min(1.0, level))

    def set_caption(self, you=None, turtle=None):
        if you is not None:
            self.caption_you = you
        if turtle is not None:
            self.caption_turtle = turtle
            # Short answers fit the small window; longer ones get the big one.
            if turtle and (len(turtle) > 110 or turtle.count(". ") >= 2):
                self.set_compact(False)
        self.update()

    def set_compact(self, compact: bool):
        """Switch between the small and the big window, keeping it centred where it was."""
        if compact == self.compact:
            return
        self.compact = compact
        center = self.geometry().center()
        w, h = (self.SMALL_W, self.SMALL_H) if compact else (self.W, self.H)
        self.resize(w, h)
        if self.isVisible():
            screen = QApplication.primaryScreen().availableGeometry()
            x = max(screen.left(), min(center.x() - w // 2, screen.right() - w))
            y = max(screen.top(), min(center.y() - h // 2, screen.bottom() - h))
            self.move(x, y)
        self.update()

    def fade_in(self):
        if not self.isVisible():
            self.set_compact(True)                     # every wake-up starts small
            screen = QApplication.primaryScreen().availableGeometry()
            # small window: near the bottom of the screen; big window: centred
            self.move(screen.center().x() - self.width() // 2, screen.bottom() - self.height() - 90)
            self.setWindowOpacity(0.0)
            self.show()
        self.fade.stop()
        self.fade.setDuration(350)
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(1.0)
        self.fade.start()

    def fade_out(self):
        if not self.isVisible():
            return
        self.fade.stop()
        self.fade.setDuration(700)
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(0.0)
        self.fade.start()

    def _after_fade(self):
        if self.windowOpacity() <= 0.01:
            self.hide()
            self.compact = True
            self.resize(self.SMALL_W, self.SMALL_H)
            self.state = "idle"
            self.caption_you = self.caption_turtle = ""

    # -------------------------------------------------------------- mouse: buttons and dragging
    def _button_at(self, pos):
        return next((name for name, rect in self.buttons.items() if rect.contains(QPointF(pos))), None)

    def mousePressEvent(self, event):
        name = self._button_at(event.position())
        if name:
            {"mic": self.mic_clicked.emit, "close": self.fade_out, "minimize": lambda: self.set_compact(True),
             "expand": lambda: self.set_compact(False),
             "stats": self.dashboard_clicked.emit, "settings": self.settings_clicked.emit,
             "terminal": self.log_clicked.emit}.get(name, lambda: None)()
        else:
            self.drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_from)
        hover = self._button_at(event.position())
        if hover != self.hover:
            self.hover = hover
            self.setCursor(Qt.PointingHandCursor if hover else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        self.drag_from = None

    # -------------------------------------------------------------- animation
    def _tick(self):
        if not self.isVisible():
            return
        # Smoothly follow the loudness: rise quickly, fall slowly.
        speed = 0.45 if self.target_level > self.level else 0.12
        self.level += (self.target_level - self.level) * speed
        self.wave = self.wave[1:] + [self.level]

        goal_color, goal_accent = PALETTE.get(self.state, PALETTE["idle"])
        self.color = mix(self.color, goal_color, 0.08)
        self.accent = mix(self.accent, goal_accent, 0.08)

        goal_spin = {"thinking": 3.0, "speaking": 1.0, "listening": 0.5}.get(self.state, 0.25)
        self.spin_speed += (goal_spin - self.spin_speed) * 0.05
        self.spin = (self.spin + self.spin_speed) % 360
        self.update()

    # -------------------------------------------------------------- drawing
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        t = time.time() - self.started
        if self.compact:
            self._paint_compact(p, w, h, t)
            p.end()
            return
        cx, cy = w / 2, 150                 # centre of the sphere
        breathe = 0.5 + 0.5 * math.sin(t * (2.6 if self.state == "thinking" else 1.4))
        radius = 74 + 4 * breathe + (10 * self.level if self.state in ("speaking", "listening") else 0)
        self.buttons = {}

        self._draw_background(p, w, h)
        self._draw_platform(p, cx, cy + radius + 22, breathe)
        self._draw_orbits(p, cx, cy, radius, front=False)
        self._draw_sphere(p, cx, cy, radius, breathe, t)
        self._draw_orbits(p, cx, cy, radius, front=True)
        self._draw_title(p, w, cy + radius + 66)
        self._draw_status_pill(p, t)
        self._draw_window_buttons(p, w)
        self._draw_bubbles(p, w, cy)
        self._draw_voice(p, w, h, t)
        self._draw_icons(p, w, h)
        p.end()

    def _paint_compact(self, p, w, h, t):
        """The small window: sphere on the left, status + words in the middle, voice bars below."""
        self.buttons = {}
        breathe = 0.5 + 0.5 * math.sin(t * (2.6 if self.state == "thinking" else 1.4))
        panel = QLinearGradient(0, 0, 0, h)
        panel.setColorAt(0, QColor(4, 12, 10, 240))
        panel.setColorAt(1, QColor(2, 6, 6, 246))
        p.setPen(QPen(alpha(self.color, 70), 1.2))
        p.setBrush(panel)
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), h / 2 - 1, h / 2 - 1)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1, 1, w - 2, h - 2), h / 2 - 1, h / 2 - 1)
        p.setClipPath(clip)
        p.setBrush(Qt.NoBrush)
        for width, fade in ((8, 0.15), (1.3, 0.9)):    # a glowing arc along the bottom, like the big window
            p.setPen(QPen(alpha(self.color, 150 * fade), width))
            p.drawArc(QRectF(-w * 0.1, h - 22, w * 1.2, 260), 20 * 16, 140 * 16)
        p.restore()

        # sphere with the turtle, its orbit and a mini platform
        cx, cy, r = 68, h / 2 - 4, 34 + 2 * breathe + (5 * self.level if self.state in ("speaking", "listening") else 0)
        for width, a in ((7, 30), (1.3, 120)):
            p.setPen(QPen(alpha(self.color, a), width))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy + r + 8), r * 1.15, 6)
        self._draw_orbits(p, cx, cy, r, front=False)
        self._draw_sphere(p, cx, cy, r, breathe, t)
        self._draw_orbits(p, cx, cy, r, front=True)
        self.buttons["expand"] = QRectF(cx - r, cy - r, 2 * r, 2 * r)   # click the sphere = big window

        # status line
        x0 = 132
        pulse = 0.5 + 0.5 * math.sin(t * 4)
        p.setPen(Qt.NoPen)
        p.setBrush(alpha(self.color, 150 + 105 * pulse))
        p.drawEllipse(QPointF(x0 + 4, 30), 4, 4)
        font = QFont("Segoe UI", 8)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 2)
        p.setFont(font)
        p.setPen(alpha(self.accent, 230))
        p.drawText(QRectF(x0 + 16, 21, 200, 18), Qt.AlignVCenter, "TURTLE  •  " + STATUS_TEXT.get(self.state, "Ready").upper())

        # close button
        box = QRectF(w - 52, 16, 26, 26)
        self.buttons["close"] = box
        c = box.center()
        p.setPen(QPen(QColor(255, 255, 255) if self.hover == "close" else alpha(self.accent, 170), 1.3))
        p.drawLine(QPointF(c.x() - 4, c.y() - 4), QPointF(c.x() + 4, c.y() + 4))
        p.drawLine(QPointF(c.x() + 4, c.y() - 4), QPointF(c.x() - 4, c.y() + 4))

        # words: Turtle's answer, or what you said, or a greeting
        greeting = f"How can I help you, {self.user_name}?" if self.user_name else "How can I help you?"
        if self.caption_turtle:
            text, color, italic = self.caption_turtle, QColor(225, 255, 245), False
        elif self.caption_you:
            text, color, italic = f"“{self.caption_you}”", QColor(190, 220, 210), True
        else:
            text, color, italic = (greeting if self.state == "listening" else ""), QColor(225, 255, 245), False
        font = QFont("Segoe UI", 11)
        font.setItalic(italic)
        p.setFont(font)
        p.setPen(color)
        p.drawText(QRectF(x0, 40, w - x0 - 40, 46), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap, text)

        # voice bars
        active = self.state in ("listening", "speaking")
        bars = 52
        for k in range(bars):
            x = x0 + k * ((w - x0 - 50) / bars)
            value = self.wave[-1 - (k % len(self.wave))] if active else 0.0
            height = 2 + (value * 22 * (0.6 + 0.4 * math.sin(k * 1.7 + t * 9)) if active else 1.5 * abs(math.sin(t * 1.5 + k * 0.4)))
            p.setPen(QPen(alpha(self.accent, 90 + 150 * (1 - k / bars)), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, h - 30 - height / 2), QPointF(x, h - 30 + height / 2))

    def _draw_background(self, p, w, h):
        # Dark glass panel, a faint green edge, and big glowing arcs in the corners.
        panel = QLinearGradient(0, 0, 0, h)
        panel.setColorAt(0, QColor(4, 10, 9, 238))
        panel.setColorAt(1, QColor(2, 6, 6, 246))
        p.setPen(QPen(alpha(self.color, 55), 1.2))
        p.setBrush(panel)
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 22, 22)
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 22, 22)
        p.setClipPath(clip)
        p.setBrush(Qt.NoBrush)
        for rect, start, span, a in [(QRectF(-260, -330, 560, 560), 200, 110, 70),
                                     (QRectF(w - 210, h - 190, 520, 520), 95, 85, 150),
                                     (QRectF(-w * 0.2, h - 60, w * 1.4, 420), 30, 120, 90)]:
            glow = alpha(self.color, a)
            for width, fade in ((9, 0.15), (4, 0.35), (1.4, 1.0)):
                p.setPen(QPen(alpha(glow, a * fade), width, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(rect, start * 16, span * 16)
        floor = QRadialGradient(QPointF(w / 2, h + 40), w * 0.55)
        floor.setColorAt(0, alpha(self.color, 45))
        floor.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(floor)
        p.drawRect(QRectF(0, 0, w, h))
        p.restore()

    def _draw_platform(self, p, cx, y, breathe):
        # Glowing rings the sphere hovers above, plus a soft beam of light.
        beam = QLinearGradient(0, y - 60, 0, y)
        beam.setColorAt(0, alpha(self.color, 0))
        beam.setColorAt(1, alpha(self.color, 70 + 40 * breathe))
        p.setPen(Qt.NoPen)
        p.setBrush(beam)
        path = QPainterPath()
        path.moveTo(cx - 16, y - 60)
        path.lineTo(cx + 16, y - 60)
        path.lineTo(cx + 46, y)
        path.lineTo(cx - 46, y)
        path.closeSubpath()
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        for rx, ry, width, a in [(150, 24, 1.0, 60), (118, 18, 1.4, 110), (82, 12, 3.0, 200), (46, 7, 2.0, 255)]:
            for glow_w, fade in ((width + 6, 0.18), (width, 1.0)):
                p.setPen(QPen(alpha(self.accent if rx < 60 else self.color, a * fade), glow_w))
                p.drawEllipse(QPointF(cx, y), rx, ry)
        # little ticks on the outer ring
        p.setPen(QPen(alpha(self.color, 90), 1))
        for k in range(48):
            angle = math.radians(k * 7.5 + self.spin * 0.4)
            p.drawLine(QPointF(cx + 160 * math.cos(angle), y + 27 * math.sin(angle)),
                       QPointF(cx + 168 * math.cos(angle), y + 28.5 * math.sin(angle)))

    def _orbit_points(self, cx, cy, rx, ry, tilt, start, end, steps=90):
        points = []
        for k in range(steps + 1):
            a = math.radians(start + (end - start) * k / steps)
            x, y = rx * math.cos(a), ry * math.sin(a)
            tr = math.radians(tilt)
            points.append(QPointF(cx + x * math.cos(tr) - y * math.sin(tr), cy + x * math.sin(tr) + y * math.cos(tr)))
        return points

    def _draw_orbits(self, p, cx, cy, radius, front):
        # Two tilted orbit rings. The back half is drawn behind the sphere, the front half in front.
        for rx, ry, tilt, speed, a in [(radius * 2.1, radius * 0.42, -14, 1.0, 190), (radius * 1.75, radius * 0.3, 10, -1.6, 120)]:
            start, end = (0, 180) if front else (180, 360)
            points = self._orbit_points(cx, cy, rx, ry, tilt, start, end)
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            for width, fade in ((5, 0.18), (1.4, 1.0)):
                p.setPen(QPen(alpha(self.color, a * fade * (1 if front else 0.55)), width))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            # a bright dot travelling around the orbit
            angle = (self.spin * speed) % 360
            if (0 <= angle < 180) == front:
                dot = self._orbit_points(cx, cy, rx, ry, tilt, angle, angle, 1)[0]
                glow = QRadialGradient(dot, 9)
                glow.setColorAt(0, QColor(230, 255, 245, 255))
                glow.setColorAt(0.4, alpha(self.accent, 200))
                glow.setColorAt(1, alpha(self.accent, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(dot, 9, 9)

    def _draw_sphere(self, p, cx, cy, r, breathe, t):
        # Outer glow
        glow = QRadialGradient(QPointF(cx, cy), r * 2.2)
        glow.setColorAt(0.4, alpha(self.color, 60 + 50 * self.level))
        glow.setColorAt(0.6, alpha(self.color, 16))
        glow.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), r * 2.2, r * 2.2)
        # Glass body: dark inside, bright green rim
        body = QRadialGradient(QPointF(cx, cy + r * 0.15), r)
        body.setColorAt(0, QColor(3, 26, 22, 240))
        body.setColorAt(0.72, QColor(3, 34, 28, 235))
        body.setColorAt(0.9, alpha(self.color.darker(160), 220))
        body.setColorAt(1, alpha(self.accent, 250))
        p.setBrush(body)
        p.setPen(QPen(alpha(self.accent, 200), 1.5))
        p.drawEllipse(QPointF(cx, cy), r, r)
        # Faint grid lines on the glass
        p.save()
        clip = QPainterPath()
        clip.addEllipse(QPointF(cx, cy), r - 2, r - 2)
        p.setClipPath(clip)
        p.setPen(QPen(alpha(self.color, 26), 1))
        for k in range(-3, 4):
            p.drawEllipse(QPointF(cx, cy), r * abs(math.cos(math.radians(k * 25 + self.spin * 0.5))), r)
            p.drawLine(QPointF(cx - r, cy + k * r / 4), QPointF(cx + r, cy + k * r / 4))
        # The turtle, gently bobbing, glowing more when Turtle talks
        bob = math.sin(t * 1.6) * 3
        shape = turtle_path(cx - 6, cy + 6 + bob, r * 0.6)
        for width, a in ((10, 40), (4, 90)):
            p.setPen(QPen(alpha(self.accent, a + 80 * self.level), width))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
        fill = QLinearGradient(cx, cy - r * 0.4, cx, cy + r * 0.3)
        fill.setColorAt(0, alpha(self.accent, 255))
        fill.setColorAt(1, alpha(self.color, 230))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawPath(shape)
        # shell pattern + eye
        p.setPen(QPen(QColor(4, 40, 32, 200), 1.6))
        s, x0, y0 = r * 0.6, cx - 6, cy + 6 + bob
        for a, b in [((-0.3, -0.33), (-0.1, 0.1)), ((0.12, -0.36), (0.1, 0.1)), ((-0.48, -0.05), (0.42, -0.08))]:
            p.drawLine(QPointF(x0 + a[0] * s, y0 + a[1] * s), QPointF(x0 + b[0] * s, y0 + b[1] * s))
        p.setBrush(QColor(4, 40, 32))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(x0 + 0.84 * s, y0 - 0.06 * s), 0.035 * s, 0.035 * s)
        p.restore()
        # Shine on the glass
        shine = QRadialGradient(QPointF(cx - r * 0.35, cy - r * 0.45), r * 0.6)
        shine.setColorAt(0, QColor(255, 255, 255, 70))
        shine.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawEllipse(QPointF(cx, cy), r, r)

    def _draw_title(self, p, w, y):
        font = QFont("Segoe UI", 15, QFont.Light)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 11)
        p.setFont(font)
        p.setPen(QColor(225, 255, 245, 235))
        p.drawText(QRectF(0, y, w + 11, 26), Qt.AlignHCenter, "TURTLE")
        font = QFont("Segoe UI", 7)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 4)
        p.setFont(font)
        p.setPen(alpha(self.accent, 190))
        p.drawText(QRectF(0, y + 28, w + 4, 14), Qt.AlignHCenter, "AI ASSISTANT")
        p.setPen(QPen(alpha(self.color, 120), 1))
        p.drawLine(QPointF(w / 2 - 140, y + 35), QPointF(w / 2 - 80, y + 35))
        p.drawLine(QPointF(w / 2 + 80, y + 35), QPointF(w / 2 + 140, y + 35))

    def _draw_status_pill(self, p, t):
        rect = QRectF(18, 18, 178, 30)
        path = QPainterPath()
        path.moveTo(rect.left() + 10, rect.top())
        path.lineTo(rect.right(), rect.top())
        path.lineTo(rect.right() - 14, rect.bottom())
        path.lineTo(rect.left(), rect.bottom())
        path.lineTo(rect.left(), rect.top() + 10)
        path.closeSubpath()
        p.setPen(QPen(alpha(self.color, 110), 1))
        p.setBrush(QColor(0, 30, 24, 170))
        p.drawPath(path)
        pulse = 0.5 + 0.5 * math.sin(t * 4)
        p.setPen(Qt.NoPen)
        p.setBrush(alpha(self.color, 150 + 105 * pulse))
        p.drawEllipse(QPointF(rect.left() + 16, rect.center().y()), 4.5, 4.5)
        font = QFont("Segoe UI", 9)
        p.setFont(font)
        p.setPen(QColor(210, 255, 238))
        p.drawText(QRectF(rect.left() + 28, rect.top(), 100, rect.height()), Qt.AlignVCenter,
                   STATUS_TEXT.get(self.state, "Ready"))
        p.setPen(QPen(alpha(self.accent, 220), 1.6, Qt.SolidLine, Qt.RoundCap))
        for k in range(7):
            value = self.wave[-1 - k * 3] if self.state in ("listening", "speaking") else 0.05
            height = 3 + (value * 22 + 4 * abs(math.sin(t * 5 + k))) * (1 if self.state != "idle" else 0.3)
            x = rect.left() + 122 + k * 5
            p.drawLine(QPointF(x, rect.center().y() - height / 2), QPointF(x, rect.center().y() + height / 2))

    def _draw_window_buttons(self, p, w):
        rect = QRectF(w - 108, 18, 90, 26)
        p.setPen(QPen(alpha(self.color, 90), 1))
        p.setBrush(QColor(0, 24, 20, 160))
        p.drawRoundedRect(rect, 13, 13)
        for k, name in enumerate(("minimize", "close")):
            box = QRectF(rect.left() + 12 + k * 40, rect.top() + 3, 26, 20)
            self.buttons[name] = box
            color = QColor(255, 255, 255) if self.hover == name else QColor(190, 235, 220)
            p.setPen(QPen(color, 1.3))
            c = box.center()
            if name == "minimize":
                p.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
            else:
                p.drawLine(QPointF(c.x() - 4.5, c.y() - 4.5), QPointF(c.x() + 4.5, c.y() + 4.5))
                p.drawLine(QPointF(c.x() + 4.5, c.y() - 4.5), QPointF(c.x() - 4.5, c.y() + 4.5))

    def _bubble(self, p, rect, text, bright, size):
        path = QPainterPath()
        path.addRoundedRect(rect, 6, 6)
        p.setPen(QPen(alpha(self.color, 150 if bright else 70), 1.2))
        p.setBrush(QColor(0, 30, 24, 200 if bright else 150))
        p.drawPath(path)
        p.setPen(QColor(220, 255, 242, 240) if bright else QColor(190, 215, 205, 200))
        font = QFont("Segoe UI", size)
        font.setItalic(not bright)
        p.setFont(font)
        p.drawText(rect.adjusted(12, 8, -12, -8), Qt.AlignVCenter | Qt.TextWordWrap, text)

    def _measure(self, text, size, width):
        from PySide6.QtGui import QFontMetrics
        metrics = QFontMetrics(QFont("Segoe UI", size))
        return metrics.boundingRect(0, 0, int(width - 24), 1000, Qt.TextWordWrap, text).height() + 18

    def _draw_bubbles(self, p, w, cy):
        # Turtle's words on the right (like the design), your words on the left.
        greeting = f"How can I help you, {self.user_name}?" if self.user_name else "How can I help you?"
        turtle = self.caption_turtle or (greeting if self.state == "listening" and not self.caption_you else "")
        if turtle:
            text = turtle if len(turtle) < 260 else turtle[:257] + "..."
            width = 250 if len(text) > 40 else 64 + len(text) * 6.2
            height = min(self._measure(text, 10, width), 200)
            self._bubble(p, QRectF(w - width - 26, cy - height / 2, width, height), text, True, 10)
        if self.caption_you:
            text = f"“{self.caption_you}”"
            text = text if len(text) < 160 else text[:157] + "...”"
            width = 210 if len(text) > 34 else 60 + len(text) * 6
            height = min(self._measure(text, 9, width), 140)
            self._bubble(p, QRectF(26, cy - height / 2 + 20, width, height), text, False, 9)

    def _draw_voice(self, p, w, h, t):
        # The mic button in the middle, with voice bars spreading out to each side.
        c = QPointF(w / 2, h - 62)
        self.buttons["mic"] = QRectF(c.x() - 30, c.y() - 30, 60, 60)
        glow = QRadialGradient(c, 58)
        glow.setColorAt(0, alpha(self.color, 90 + 100 * self.level))
        glow.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, 58, 58)
        p.setBrush(QColor(0, 26, 20, 235))
        p.setPen(QPen(alpha(self.accent, 255 if self.hover == "mic" else 210), 2))
        p.drawEllipse(c, 27, 27)
        p.setPen(QPen(alpha(self.color, 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, 33, 33)
        # microphone glyph
        p.setPen(QPen(QColor(220, 255, 240), 2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 13, 10, 17), 5, 5)
        p.drawArc(QRectF(c.x() - 9, c.y() - 7, 18, 16), 200 * 16, 140 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 9), QPointF(c.x(), c.y() + 13))
        # voice bars
        active = self.state in ("listening", "speaking")
        for side in (-1, 1):
            for k in range(34):
                x = c.x() + side * (46 + k * 6.2)
                value = self.wave[-1 - (k % len(self.wave))] if active else 0.0
                fade = 1 - k / 36
                height = 2 + (value * 46 * (0.6 + 0.4 * math.sin(k * 1.7 + t * 9)) + 3 * abs(math.sin(t * 2 + k))) * fade
                if not active:
                    height = 2 + 1.5 * abs(math.sin(t * 1.5 + k * 0.4))
                p.setPen(QPen(alpha(self.accent, 70 + 170 * fade), 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(x, c.y() - height / 2), QPointF(x, c.y() + height / 2))

    def _draw_icons(self, p, w, h):
        y = h - 62
        icons = [("settings", 34), ("terminal", 70), ("stats", 106), ("brain", w - 70), ("link", w - 34)]
        for name, x in icons:
            c = QPointF(x, y)
            self.buttons[name] = QRectF(x - 15, y - 15, 30, 30)
            p.setPen(QPen(alpha(self.color, 230 if self.hover == name else 120), 1.2))
            p.setBrush(QColor(0, 26, 20, 200))
            p.drawEllipse(c, 14, 14)
            p.setPen(QPen(QColor(200, 255, 235) if self.hover == name else alpha(self.accent, 220), 1.5,
                          Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            if name == "settings":
                p.drawEllipse(c, 3, 3)
                for k in range(8):
                    a = math.radians(k * 45)
                    p.drawLine(QPointF(c.x() + 5 * math.cos(a), c.y() + 5 * math.sin(a)),
                               QPointF(c.x() + 7.5 * math.cos(a), c.y() + 7.5 * math.sin(a)))
            elif name == "terminal":
                p.drawLine(QPointF(c.x() - 6, c.y() - 4), QPointF(c.x() - 2, c.y()))
                p.drawLine(QPointF(c.x() - 2, c.y()), QPointF(c.x() - 6, c.y() + 4))
                p.drawLine(QPointF(c.x() + 1, c.y() + 5), QPointF(c.x() + 6, c.y() + 5))
            elif name == "stats":
                for k, height in enumerate((5, 10, 7)):
                    p.drawLine(QPointF(c.x() - 4 + k * 4, c.y() + 5), QPointF(c.x() - 4 + k * 4, c.y() + 5 - height))
            elif name == "brain":
                p.drawEllipse(QRectF(c.x() - 7, c.y() - 6, 14, 12))
                p.drawLine(QPointF(c.x(), c.y() - 6), QPointF(c.x(), c.y() + 6))
                p.drawArc(QRectF(c.x() - 5, c.y() - 3, 5, 5), 90 * 16, 180 * 16)
                p.drawArc(QRectF(c.x(), c.y() - 1, 5, 5), 270 * 16, 180 * 16)
            elif name == "link":
                p.drawRoundedRect(QRectF(c.x() - 8, c.y() - 3, 9, 6), 3, 3)
                p.drawRoundedRect(QRectF(c.x() - 1, c.y() - 3, 9, 6), 3, 3)


# ------------------------------------------------------------------ tray icon
def make_icon(color=QColor(0, 210, 255), size=64) -> QIcon:
    """Draw a little glowing orb to use as the tray icon."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    grad = QRadialGradient(QPointF(size * 0.4, size * 0.38), size * 0.55)
    grad.setColorAt(0, QColor(255, 255, 255))
    grad.setColorAt(0.35, color)
    grad.setColorAt(1, color.darker(300))
    p.setBrush(grad)
    p.setPen(QPen(color.lighter(130), size * 0.05))
    p.drawEllipse(QRectF(size * 0.08, size * 0.08, size * 0.84, size * 0.84))
    p.end()
    return QIcon(pixmap)


class TrayIcon(QSystemTrayIcon):
    """The orb icon by the clock. Right-click for the menu."""

    talk_requested = Signal()
    teach_requested = Signal()
    pause_toggled = Signal(bool)
    startup_toggled = Signal(bool)
    settings_requested = Signal()
    log_requested = Signal()
    quit_requested = Signal()

    def __init__(self, startup_enabled=False):
        super().__init__(make_icon())
        self.setToolTip("Turtle - starting up...")
        menu = QMenu()
        self.status_action = QAction("Starting up...")
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()
        talk = menu.addAction("Talk to Turtle  (Ctrl+Alt+T)")
        talk.triggered.connect(self.talk_requested)
        menu.addAction("Teach Turtle my voice...").triggered.connect(self.teach_requested)
        self.pause_action = menu.addAction("Pause listening")
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self._on_pause)
        menu.addSeparator()
        self.startup_action = menu.addAction("Start with Windows")
        self.startup_action.setCheckable(True)
        self.startup_action.setChecked(startup_enabled)
        self.startup_action.toggled.connect(self.startup_toggled)
        menu.addAction("Settings...").triggered.connect(self.settings_requested)
        menu.addAction("Open log").triggered.connect(self.log_requested)
        menu.addSeparator()
        menu.addAction("Quit Turtle").triggered.connect(self.quit_requested)
        self.menu = menu  # keep a reference so Python doesn't delete it
        self.setContextMenu(menu)
        self.activated.connect(self._on_click)

    def _on_click(self, reason):
        if reason == QSystemTrayIcon.Trigger:  # plain left click = talk
            self.talk_requested.emit()

    def _on_pause(self, paused):
        self.setIcon(make_icon(QColor(110, 110, 120) if paused else QColor(0, 210, 255)))
        self.pause_toggled.emit(paused)

    def set_status(self, text):
        self.status_action.setText(text)
        self.setToolTip(f"Turtle - {text}")


# ------------------------------------------------------------------ demo
if __name__ == "__main__":
    app = QApplication(sys.argv)
    orb = OrbWindow()
    tray = TrayIcon()
    tray.show()
    tray.set_status("Demo mode")
    tray.quit_requested.connect(app.quit)

    script = [
        (0.0, lambda: (orb.set_state("listening"), orb.set_caption(you="", turtle=""))),
        (2.5, lambda: (orb.set_caption(you="What's the weather like today?"), orb.set_state("thinking"))),
        (4.5, lambda: (orb.set_state("speaking"),
                       orb.set_caption(turtle="It's sunny and about twenty degrees. A great day for a walk."))),
        (9.0, lambda: orb.set_state("sleeping")),
        (10.5, app.quit),
    ]
    for seconds, action in script:
        QTimer.singleShot(int(seconds * 1000), action)

    def fake_level():  # pretend audio so you can see the orb move
        if orb.state in ("listening", "speaking"):
            orb.set_level(random.random() * (0.9 if orb.state == "speaking" else 0.4))
    jiggle = QTimer()
    jiggle.timeout.connect(fake_level)
    jiggle.start(60)
    sys.exit(app.exec())
