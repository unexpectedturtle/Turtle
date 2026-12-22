"""
ui.py - Turtle's main window and the system-tray icon (PySide6 / Qt).

The big window: the shell inside a metal ring, its answer on a glass plate above a light stage,
what it is doing on the left, and the clock, laptop and connection on the right. Short answers use
a small window; click its emblem for the big one. The pictures are in the assets folder.
Moods:
    listening  - bright blue, the voice bars follow your voice
    thinking   - violet-blue, the light runs faster around the ring
    speaking   - cyan, the shell and bars move with the voice
    sleeping   - window fades out
Drag anywhere that isn't a button to move the window.

Everything else is drawn with QPainter, 40 times per second.

Test it on its own (a demo that cycles through the moods):   python ui.py
"""

import math
import random
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal, QObject
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetricsF, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

import config

ASSETS = Path(__file__).resolve().parent / "assets"
BLUE, LIGHT = QColor(0, 160, 255), QColor(110, 205, 255)
TEXT, DIM, GOOD = QColor(228, 242, 252), QColor(135, 178, 205), QColor(0, 235, 170)
PANEL = 236                      # how wide the side panels are

# Colours for each mood: (main glow, accent).
PALETTE = {
    "listening": (QColor(0, 150, 255), QColor(90, 205, 255)),
    "thinking": (QColor(70, 110, 255), QColor(150, 175, 255)),
    "speaking": (QColor(0, 200, 255), QColor(120, 240, 255)),
    "idle": (QColor(0, 130, 210), QColor(90, 180, 225)),
}
STATUS_TEXT = {"listening": "Listening...", "thinking": "Thinking...", "speaking": "Speaking...", "idle": "Ready"}


# Right-click menus: the same dark glass as the window.
MENU_STYLE = """
QMenu { background: #061626; color: #E4F2FC; border: 1px solid #1E6FA8; padding: 6px; font-family: Bahnschrift; font-size: 10pt; }
QMenu::item { padding: 6px 26px 6px 22px; }
QMenu::item:selected { background: #0B4A78; color: white; }
QMenu::item:disabled { color: #6EBEE8; }
QMenu::separator { height: 1px; background: #16405F; margin: 5px 8px; }
QMenu::indicator { width: 10px; height: 10px; left: 6px; border: 1px solid #3CBEFF; }
QMenu::indicator:checked { background: #3CBEFF; }
"""


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Blend two colours: t=0 gives a, t=1 gives b."""
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


def alpha(color: QColor, a: int) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(a))))
    return c


def face(size, spacing=0.0, weight=QFont.Normal) -> QFont:
    """The lettering: Bahnschrift, a technical-looking font that comes with Windows."""
    font = QFont("Bahnschrift")
    font.setPointSizeF(size)
    font.setWeight(weight)
    if spacing:
        font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return font


BRAIN_NAMES = {"claude": "CLAUDE", "ollama": "OFFLINE AI", "instant": "INSTANT"}


class OrbWindow(QWidget):
    """The main window: the shell in its ring, the answer, and live panels on both sides."""

    mic_clicked = Signal()
    dashboard_clicked = Signal()
    settings_clicked = Signal()
    log_clicked = Signal()
    stop_clicked = Signal()

    W, H = 1000, 600              # the big window: for long answers and "show me" requests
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
        self.source = ""             # who answered: "claude", "ollama" or "instant"
        self.user_name = ""
        self.started = time.time()
        self.wave = [0.0] * 40       # recent loudness values, drawn as the bars around the mic
        self.hover = None
        self.drag_from = None
        self.art = {}                # pictures, scaled for this screen
        self.layers = {}             # ready-made pictures of the parts that rarely change (see _layer)
        self.facts = {}              # "core", "voice", "online": main.py fills these in
        self.cpu = self.ram = self.looked = 0.0
        try:
            from sysstats import SystemStats
            self.stats = SystemStats()
        except Exception:
            self.stats = None
        self.buttons = {}            # name -> QRectF, filled in while painting
        self.compact = True          # start small; grow when an answer needs room

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setEasingCurve(QEasingCurve.InOutCubic)
        self.fade.finished.connect(self._after_fade)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(25)         # 40 frames per second

    # -------------------------------------------------------------- called from main
    def set_state(self, state):
        if state == "sleeping":
            self.fade_out()
            return
        self.state = state
        if state == "listening":
            self.caption_turtle = ""
        if state in ("listening", "thinking"):
            self.source = ""
        if not self.isVisible() or self.windowOpacity() < 1:
            self.fade_in()

    def set_level(self, level):
        self.target_level = max(0.0, min(1.0, level))

    def set_source(self, source):
        self.source = source
        self.update()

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
            # both sizes open in the middle of the screen (you can still drag it elsewhere)
            self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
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
             "terminal": self.log_clicked.emit, "stop": self.stop_clicked.emit}.get(name, lambda: None)()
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
        self.color = mix(self.color, goal_color, 0.12)
        self.accent = mix(self.accent, goal_accent, 0.12)

        goal_spin = {"thinking": 4.5, "speaking": 1.5, "listening": 0.8}.get(self.state, 0.4)
        self.spin_speed += (goal_spin - self.spin_speed) * 0.05
        self.spin = (self.spin + self.spin_speed) % 360
        self.update()

    # -------------------------------------------------------------- drawing
    def _art(self, name, width):
        """A picture from the assets folder, scaled once for this screen and then reused."""
        ratio = self.devicePixelRatioF()
        key = (name, width, ratio)
        if key not in self.art:
            picture = QPixmap(str(ASSETS / f"{name}.png"))
            if not picture.isNull():
                picture = picture.scaledToWidth(round(width * ratio), Qt.SmoothTransformation)
                picture.setDevicePixelRatio(ratio)
            self.art[key] = picture
        return self.art[key]

    def _draw_art(self, p, name, width, cx, cy, opacity=1.0):
        picture = self._art(name, width)
        if picture.isNull():                    # the assets folder is missing: carry on without it
            return
        size = picture.deviceIndependentSize()
        p.setOpacity(opacity)
        p.drawPixmap(QPointF(cx - size.width() / 2, cy - size.height() / 2), picture)
        p.setOpacity(1.0)

    def _layer(self, p, name, area, stamp, draw):
        """Draw something once and keep the picture; draw it again only when `stamp` changes."""
        ratio = self.devicePixelRatioF()
        old_stamp, picture = self.layers.get(name, (None, None))
        if picture is None or old_stamp != (stamp, ratio):
            picture = QPixmap(math.ceil(area.width() * ratio), math.ceil(area.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.transparent)
            q = QPainter(picture)
            q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            q.translate(-area.topLeft())
            draw(q)
            q.end()
            self.layers[name] = ((stamp, ratio), picture)
        p.drawPixmap(area.topLeft(), picture)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        t = time.time() - self.started
        self.buttons = {}
        (self._paint_compact if self.compact else self._paint_big)(p, w, h, t)
        p.end()

    def _words(self):
        """What to show: (your words, its words)."""
        greeting = f"Hello, {self.user_name}.\nHow can I help you?" if self.user_name else "Hello.\nHow can I help you?"
        answer = self.caption_turtle or ("" if self.caption_you else greeting)
        return self.caption_you, answer

    # ---------------------------------------------------- the big window
    def _paint_big(self, p, w, h, t):
        self._layer(p, "backdrop", QRectF(0, 0, w, h), None, lambda q: self._draw_backdrop(q, w, h))
        cx, cy = w / 2, 196
        loud = self.level if self.state in ("speaking", "listening") else 0.0
        breathe = 0.5 + 0.5 * math.sin(t * (2.6 if self.state == "thinking" else 1.4))

        # light moving around the ring: faster while thinking
        p.setBrush(Qt.NoBrush)
        for radius, start, span, way in ((178, 20, 34, 1), (178, 200, 34, 1), (150, 100, 22, -1.6), (150, 280, 22, -1.6)):
            box = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
            for width, a in ((8, 45), (2.4, 230)):
                p.setPen(QPen(alpha(self.accent, a), width, Qt.SolidLine, Qt.FlatCap))
                p.drawArc(box, int((start + self.spin * way) * 16), span * 16)

        # the shell, glowing with the voice
        bob = math.sin(t * 1.5) * 3
        glow = QRadialGradient(QPointF(cx, cy - 16 + bob), 165)
        glow.setColorAt(0, alpha(self.color, 55 + 25 * breathe + 110 * loud))
        glow.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy - 16 + bob), 165, 165)
        self._draw_art(p, "shell", 262, cx, cy - 22 + bob)
        self._layer(p, "name", QRectF(cx - 190, cy + 48, 380, 44), None, lambda q: self._draw_name(q, cx, cy + 70))
        self._layer(p, "answer", QRectF(cx - 222, 304, 444, 190), self._words(), lambda q: self._draw_answer(q, cx, 306))
        self._draw_mic(p, cx, h - 62, t)
        if self.state == "speaking":
            self._draw_stop(p, QRectF(cx + 46, h - 94, 28, 28))
        if BRAIN_NAMES.get(self.source):
            self._text(p, QRectF(w - 280, 19, 180, 20), BRAIN_NAMES[self.source], 8.5, QColor(140, 185, 210),
                       Qt.AlignRight | Qt.AlignVCenter, 1.2)

        self._look_at_laptop()
        facts = (time.strftime("%d %H:%M"), round(self.cpu), round(self.ram), str(self.facts))
        self._layer(p, "states", QRectF(20, 56, 252, 324), self.state, lambda q: self._tilted(q, 28, self._draw_states))
        self._layer(p, "facts", QRectF(w - 272, 56, 252, 462), facts, lambda q: self._tilted(q, w - 28 - PANEL, self._draw_facts))
        self._tilted(p, 28, lambda q: self._draw_wave(q, t))
        for k, name in enumerate(("stats", "settings", "terminal")):
            self.buttons[name] = QRectF(36, h - 167 + k * 44, PANEL - 16, 40)
        rows = {name: self.buttons[name] for name in ("stats", "settings", "terminal")}
        self._layer(p, "menu", QRectF(28, h - 176, PANEL, 148), self.hover if self.hover in rows else None,
                    lambda q: self._draw_menu(q, rows))
        self._draw_window_buttons(p, w)

    def _tilted(self, p, x, draw):
        """The side panels lean a little towards you."""
        right = x > self.W / 2
        p.save()
        p.translate(x, 60 + (PANEL * 0.035 if right else 0))
        p.shear(0, -0.035 if right else 0.035)
        draw(p)
        p.restore()

    def _look_at_laptop(self):
        if self.stats and time.time() - self.looked > 2:     # a quick look, every two seconds
            self.looked = time.time()
            self.cpu = self.stats._cpu() or 0.0
            self.ram = self.stats._memory()[0]

    def _panel(self, p, rect, cut=12, solid=205):
        """A sheet of dark glass with cut corners and bright edges."""
        x, y, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
        path = QPainterPath(QPointF(x + cut, y))
        for point in ((r - cut, y), (r, y + cut), (r, b - cut), (r - cut, b), (x + cut, b), (x, b - cut), (x, y + cut)):
            path.lineTo(*point)
        path.closeSubpath()
        glass = QLinearGradient(0, y, 0, b)
        glass.setColorAt(0, QColor(8, 30, 48, solid))
        glass.setColorAt(1, QColor(3, 12, 22, solid + 10))
        p.setPen(QPen(alpha(BLUE, 120), 1.1))
        p.setBrush(glass)
        p.drawPath(path)
        p.setPen(QPen(alpha(LIGHT, 230), 2))
        p.drawLine(QPointF(x, y + cut), QPointF(x + cut, y))
        p.drawLine(QPointF(r - cut, b), QPointF(r, b - cut))

    def _text(self, p, rect, text, size, color=TEXT, align=Qt.AlignLeft | Qt.AlignVCenter, spacing=0.0, weight=QFont.Normal):
        p.setFont(face(size, spacing, weight))
        p.setPen(color)
        p.drawText(rect, align, text)

    def _draw_backdrop(self, p, w, h):
        room = QLinearGradient(0, 0, 0, h)
        room.setColorAt(0, QColor(3, 8, 14, 246))
        room.setColorAt(0.7, QColor(4, 14, 24, 246))
        room.setColorAt(1, QColor(2, 7, 12, 250))
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 20, 20)
        p.setPen(QPen(alpha(BLUE, 90), 1.2))
        p.setBrush(room)
        p.drawPath(frame)
        p.save()
        p.setClipPath(frame)
        p.setBrush(Qt.NoBrush)
        for width, a in ((16, 18), (7, 45), (2, 190)):       # the lamp in the ceiling
            p.setPen(QPen(QColor(150, 215, 255, a), width))
            p.drawArc(QRectF(w / 2 - 260, -118, 520, 130), 180 * 16, 180 * 16)
        floor = QRadialGradient(QPointF(w / 2, h - 30), w * 0.5)
        floor.setColorAt(0, alpha(BLUE, 70))
        floor.setColorAt(1, alpha(BLUE, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(floor)
        p.drawRect(QRectF(0, 0, w, h))
        p.restore()
        self._draw_art(p, "ring", 412, w / 2, 196, 0.95)
        self._draw_art(p, "stage", 470, w / 2, h - 86)

        self._panel(p, QRectF(28, h - 176, PANEL, 148))      # the menu

    def _draw_name(self, p, cx, y):
        font = face(25, 4, QFont.DemiBold)
        path = QPainterPath()
        name = ".".join(config.NAME.upper()) + "."
        width = QFontMetricsF(font).horizontalAdvance(name) - 4
        path.addText(QPointF(cx - width / 2, y + 12), font, name)
        path.setFillRule(Qt.WindingFill)         # this font's letters are made of overlapping strokes
        path = path.simplified()
        metal = QLinearGradient(0, y - 12, 0, y + 14)
        metal.setColorAt(0, QColor(245, 250, 255))
        metal.setColorAt(0.5, QColor(150, 172, 190))
        metal.setColorAt(1, QColor(215, 232, 245))
        p.setPen(QPen(QColor(2, 8, 14, 190), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(metal)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.drawPath(path)

    def _draw_answer(self, p, cx, top):
        """Your words (small) and the answer, in the glass plate above the light."""
        you, answer = self._words()
        answer = answer if len(answer) <= 420 else answer[:417].rsplit(" ", 1)[0] + "..."
        you = f"“{you if len(you) <= 60 else you[:57] + '...'}”" if you else ""
        wide, flags = 440, Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextWordWrap
        size = 12 if len(answer) < 90 else 10.5 if len(answer) < 260 else 9.5
        needed = QFontMetricsF(face(size)).boundingRect(QRectF(0, 0, wide - 44, 400), flags, answer).height() if answer else 0
        height = max(72, needed + (20 if you else 0) + 24)
        rect = QRectF(cx - wide / 2, top, wide, height)
        self._panel(p, rect, 16)
        y = top + 10
        if you:
            self._text(p, QRectF(rect.left() + 20, y, wide - 40, 20 if answer else height - 20), you, 9 if answer else 11,
                       QColor(140, 185, 210), Qt.AlignHCenter | Qt.AlignVCenter)
            y += 20
        if answer:
            self._text(p, QRectF(rect.left() + 22, y, wide - 44, rect.bottom() - y - 10), answer, size, TEXT, flags)

    def _draw_states(self, p):
        """Left panel: the voice, and what it is doing right now."""
        self._panel(p, QRectF(0, 0, PANEL, 306))
        self._text(p, QRectF(18, 14, PANEL - 30, 24), f"{'.'.join(config.NAME.upper())}. AI ASSISTANT", 10, TEXT, spacing=0.6)
        p.setPen(QPen(alpha(BLUE, 120), 1))
        p.drawLine(18, 44, PANEL - 18, 44)
        p.drawLine(18, 122, PANEL - 18, 122)
        for k, name in enumerate(("listening", "thinking", "speaking", "idle")):
            y, on, accent = 134 + k * 41, self.state == name, PALETTE[name][1]
            if on:
                row = QLinearGradient(10, 0, PANEL - 10, 0)
                row.setColorAt(0, alpha(BLUE, 70))
                row.setColorAt(1, alpha(BLUE, 8))
                p.fillRect(QRectF(10, y, PANEL - 20, 34), row)
                glow = QRadialGradient(QPointF(32, y + 17), 16)
                glow.setColorAt(0, alpha(accent, 150))
                glow.setColorAt(1, alpha(accent, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(QPointF(32, y + 17), 16, 16)
            p.setPen(Qt.NoPen)
            p.setBrush(accent if on else QColor(40, 72, 96))
            p.drawEllipse(QPointF(32, y + 17), 7, 7)
            self._text(p, QRectF(54, y, 150, 34), STATUS_TEXT[name], 12, TEXT if on else QColor(105, 145, 170))

    def _draw_wave(self, p, t):
        """The voice, in the left panel."""
        active = self.state in ("listening", "speaking")
        bars = 33
        for k in range(bars):
            middle = abs(k - bars // 2)
            value = self.wave[-1 - middle] if active else 0.0
            fade = 1 - middle / (bars / 2 + 1)
            height = 3 + 60 * value * (0.45 + 0.55 * abs(math.sin(k * 1.9 + t * 6))) * (0.35 + 0.65 * fade) \
                + 4 * fade * abs(math.sin(t * 2 + k * 0.5))
            x = 18 + (k + 0.5) * (PANEL - 36) / bars
            p.setPen(QPen(alpha(self.accent, 90 + 165 * fade), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, 83 - height / 2), QPointF(x, 83 + height / 2))

    def _draw_facts(self, p):
        """Right panel: the clock, how busy the laptop is, the brain, the voice lock and the internet."""
        now = time.localtime()
        self._panel(p, QRectF(0, 0, PANEL, 92))
        self._text(p, QRectF(18, 8, 200, 48), time.strftime("%H:%M", now), 29, QColor(170, 222, 255))
        self._text(p, QRectF(18, 56, 200, 24), f"{time.strftime('%a, %b', now)} {now.tm_mday}, {now.tm_year}", 11, TEXT)

        busiest = max(self.cpu, self.ram)
        word, color = (("Optimal", GOOD) if busiest < 75 else ("Busy", QColor(255, 200, 60)) if busiest < 92
                       else ("Very busy", QColor(255, 90, 130)))
        self._panel(p, QRectF(0, 100, PANEL, 74))
        circle = QRectF(18, 117, 40, 40)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(24, 62, 88), 6, Qt.SolidLine, Qt.FlatCap))
        p.drawEllipse(circle)
        p.setPen(QPen(color, 6, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(circle, 90 * 16, int(-360 * 16 * max(2.0, self.cpu) / 100))
        self._text(p, QRectF(74, 106, 140, 20), "System status", 9.5, DIM)
        self._text(p, QRectF(74, 124, 140, 24), word, 13, color, weight=QFont.DemiBold)
        self._text(p, QRectF(74, 147, 150, 18), f"CPU {self.cpu:.0f}%   Memory {self.ram:.0f}%", 8, DIM)

        self._panel(p, QRectF(0, 182, PANEL, 262))
        rows = (("chip", "AI core", self.facts.get("core", "Starting...")),
                ("shield", "Voice lock", self.facts.get("voice", "Starting...")),
                ("globe", "Internet", self.facts.get("online", "Checking...")))
        for k, (icon, title, value) in enumerate(rows):
            y = 196 + k * 60
            self._glyph(p, icon, QPointF(38, y + 22), LIGHT, 1.5)
            p.setPen(QPen(alpha(BLUE, 80), 1))
            p.drawLine(QPointF(66, y + 4), QPointF(66, y + 40))
            self._text(p, QRectF(80, y, 145, 22), title, 9.5, DIM)
            self._text(p, QRectF(80, y + 19, 145, 24), value, 11.5, TEXT)
        p.setPen(QPen(alpha(BLUE, 90), 1))
        p.drawLine(18, 382, PANEL - 18, 382)
        self._text(p, QRectF(0, 390, PANEL, 20), "ALWAYS HERE.", 8.5, DIM, Qt.AlignCenter, 2)
        self._text(p, QRectF(0, 410, PANEL, 20), "ALWAYS SMART.", 8.5, DIM, Qt.AlignCenter, 2)

    def _draw_menu(self, p, rows):
        for (name, row), label in zip(rows.items(), ("Dashboard", "Settings", "Open the log")):
            on = self.hover == name
            if on:
                p.fillRect(row, alpha(BLUE, 60))
            self._glyph(p, name, QPointF(row.left() + 24, row.center().y()), QColor("white") if on else LIGHT, 1.5)
            self._text(p, QRectF(row.left() + 48, row.top(), 150, 40), label, 11.5, QColor("white") if on else TEXT)

    def _glyph(self, p, name, c, color, width):
        """The little line drawings."""
        p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        x, y = c.x(), c.y()
        line = lambda a, b, d, e: p.drawLine(QPointF(x + a, y + b), QPointF(x + d, y + e))  # noqa: E731
        if name == "chip":
            p.drawRoundedRect(QRectF(x - 9, y - 9, 18, 18), 2, 2)
            p.drawRect(QRectF(x - 4, y - 4, 8, 8))
            for k in (-5, 0, 5):
                for a, b, d, e in ((k, -13, k, -9), (k, 9, k, 13), (-13, k, -9, k), (9, k, 13, k)):
                    line(a, b, d, e)
        elif name == "shield":
            path = QPainterPath(QPointF(x, y - 13))
            path.lineTo(x + 11, y - 9)
            path.cubicTo(x + 11, y + 4, x + 7, y + 10, x, y + 14)
            path.cubicTo(x - 7, y + 10, x - 11, y + 4, x - 11, y - 9)
            path.closeSubpath()
            p.drawPath(path)
            line(-4, 0, -1, 4)
            line(-1, 4, 5, -4)
        elif name == "globe":
            p.drawEllipse(c, 12, 12)
            p.drawEllipse(c, 5, 12)
            line(-12, 0, 12, 0)
            line(-10, -6, 10, -6)
            line(-10, 6, 10, 6)
        elif name == "settings":
            p.drawEllipse(c, 3.5, 3.5)
            p.drawEllipse(c, 7, 7)
            for k in range(8):
                a = math.radians(k * 45)
                line(7 * math.cos(a), 7 * math.sin(a), 10 * math.cos(a), 10 * math.sin(a))
        elif name == "terminal":
            p.drawRoundedRect(QRectF(x - 11, y - 8, 22, 16), 2, 2)
            line(-7, -3, -3, 0)
            line(-3, 0, -7, 3)
            line(0, 4, 6, 4)
        elif name == "stats":
            line(-10, 9, 10, 9)
            for k, height in enumerate((7, 15, 10)):
                p.drawRect(QRectF(x - 8 + k * 6, y + 9 - height, 4, height))

    def _draw_mic(self, p, cx, cy, t):
        """The microphone button, standing in the light of the stage."""
        c = QPointF(cx, cy - 18)
        self.buttons["mic"] = QRectF(c.x() - 30, c.y() - 30, 60, 60)
        size = 46 + 26 * self.level
        glow = QRadialGradient(c, size)
        glow.setColorAt(0, alpha(self.color, 150))
        glow.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, size, size)
        p.setBrush(QColor(4, 22, 38, 235))
        p.setPen(QPen(QColor("white") if self.hover == "mic" else self.accent, 2))
        p.drawEllipse(c, 25, 25)
        p.setPen(QPen(TEXT, 2, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 13, 10, 17), 5, 5)
        p.drawArc(QRectF(c.x() - 9, c.y() - 7, 18, 16), 200 * 16, 140 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 9), QPointF(c.x(), c.y() + 13))

    def _draw_window_buttons(self, p, w):
        for k, name in enumerate(("minimize", "close")):
            box = QRectF(w - 82 + k * 32, 16, 28, 26)
            self.buttons[name] = box
            c = box.center()
            p.setPen(QPen(QColor("white") if self.hover == name else LIGHT, 1.5, Qt.SolidLine, Qt.RoundCap))
            if name == "minimize":
                p.drawLine(QPointF(c.x() - 5, c.y()), QPointF(c.x() + 5, c.y()))
            else:
                p.drawLine(QPointF(c.x() - 5, c.y() - 5), QPointF(c.x() + 5, c.y() + 5))
                p.drawLine(QPointF(c.x() + 5, c.y() - 5), QPointF(c.x() - 5, c.y() + 5))

    def _draw_stop(self, p, stop):
        """A Stop button while it talks."""
        self.buttons["stop"] = stop
        color = QColor("white") if self.hover == "stop" else self.accent
        p.setPen(QPen(color, 1.6))
        p.setBrush(QColor(4, 22, 38, 235))
        p.drawEllipse(stop)
        p.fillRect(QRectF(stop.center().x() - 4.5, stop.center().y() - 4.5, 9, 9), color)

    # ---------------------------------------------------- the small window
    def _paint_compact(self, p, w, h, t):
        """The emblem on the left, status and words in the middle, voice bars below."""
        self._panel(p, QRectF(2, 2, w - 4, h - 4), 22, 238)
        cx, cy = 70, h / 2
        loud = self.level if self.state in ("speaking", "listening") else 0.0
        size = 58 + 8 * loud
        glow = QRadialGradient(QPointF(cx, cy), size)
        glow.setColorAt(0, alpha(self.color, 25 + 70 * loud))
        glow.setColorAt(0.8, alpha(self.color, 50 + 100 * loud))
        glow.setColorAt(1, alpha(self.color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), size, size)
        self._draw_art(p, "emblem", 112, cx, cy)
        p.setBrush(Qt.NoBrush)
        for start in (0, 180):
            p.setPen(QPen(alpha(self.accent, 230), 2))
            p.drawArc(QRectF(cx - 54, cy - 54, 108, 108), int((start + self.spin) * 16), 40 * 16)
        self.buttons["expand"] = QRectF(cx - 52, cy - 52, 104, 104)             # click the emblem = big window

        x0 = 140
        p.setPen(Qt.NoPen)
        p.setBrush(alpha(self.accent, 180 + 75 * math.sin(t * 4)))
        p.drawEllipse(QPointF(x0 + 4, 27), 4, 4)
        self._text(p, QRectF(x0 + 16, 17, 300, 20), f"{'.'.join(config.NAME.upper())}.  •  {STATUS_TEXT[self.state].upper()}", 8.5,
                   self.accent, spacing=1.6)
        box = QRectF(w - 48, 14, 28, 26)
        self.buttons["close"] = box
        c = box.center()
        p.setPen(QPen(QColor("white") if self.hover == "close" else LIGHT, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(c.x() - 4, c.y() - 4), QPointF(c.x() + 4, c.y() + 4))
        p.drawLine(QPointF(c.x() + 4, c.y() - 4), QPointF(c.x() - 4, c.y() + 4))

        tag = BRAIN_NAMES.get(self.source, "")
        if tag:
            self._text(p, QRectF(w - 190, 17, 136, 20), tag, 8, QColor(140, 185, 210), Qt.AlignRight | Qt.AlignVCenter, 1.2)

        you, answer = self._words()
        text, color = (answer.replace("\n", " "), TEXT) if answer else (f"“{you}”", QColor(150, 195, 220))
        top = 38
        if you and answer:                            # what it heard, so you can see a mistake at once
            heard = you if len(you) <= 56 else you[:53] + "..."
            self._text(p, QRectF(x0, 36, w - x0 - 34, 17), f"“{heard}”", 8.5, QColor(140, 185, 210))
            top = 52
        self._text(p, QRectF(x0, top, w - x0 - 34, 90 - top), text, 11.5 if len(text) < 80 and top == 38 else 10, color,
                   Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)

        if self.state == "speaking":
            self._draw_stop(p, QRectF(w - 48, h - 40, 28, 28))

        active = self.state in ("listening", "speaking")
        bars = 50                                     # leaves room for the Stop button
        for k in range(bars):
            x = x0 + 2 + k * ((w - x0 - 40) / bars)
            value = self.wave[-1 - (k % len(self.wave))] if active else 0.0
            height = 2 + value * 22 * (0.6 + 0.4 * math.sin(k * 1.7 + t * 9)) + 1.5 * abs(math.sin(t * 1.5 + k * 0.4))
            p.setPen(QPen(alpha(self.accent, 80 + 160 * (1 - k / bars)), 2, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x, h - 26 - height / 2), QPointF(x, h - 26 + height / 2))


# ------------------------------------------------------------------ tray icon
def make_icon(color=QColor(0, 190, 255), size=64) -> QIcon:
    """The tray icon: one glowing plate of the shell (simple, so it stays clear when tiny)."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)

    def plate(radius):
        return QPolygonF([QPointF(size / 2 + radius * math.cos(math.radians(60 * k + 30)),
                                  size / 2 + radius * math.sin(math.radians(60 * k + 30))) for k in range(6)])
    p.setBrush(QColor(4, 20, 34))
    p.setPen(QPen(color, size * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(plate(size * 0.43))
    p.setPen(Qt.NoPen)
    p.setBrush(color.lighter(135))
    p.drawPolygon(plate(size * 0.2))
    p.end()
    return QIcon(pixmap)


class TrayIcon(QSystemTrayIcon):
    """The orb icon by the clock. Right-click for the menu."""

    talk_requested = Signal()
    teach_requested = Signal()
    pause_toggled = Signal(bool)
    telegram_requested = Signal()
    startup_toggled = Signal(bool)
    settings_requested = Signal()
    log_requested = Signal()
    quit_requested = Signal()

    def __init__(self, startup_enabled=False):
        super().__init__(make_icon())
        self.setToolTip(f"{config.NAME} - starting up...")
        menu = QMenu()
        menu.setStyleSheet(MENU_STYLE)
        self.status_action = QAction("Starting up...")
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()
        talk = menu.addAction(f"Talk to {config.NAME}  (Ctrl+Alt+T)")
        talk.triggered.connect(self.talk_requested)
        menu.addAction(f"Teach {config.NAME} my voice...").triggered.connect(self.teach_requested)
        menu.addAction("Telegram bot...").triggered.connect(self.telegram_requested)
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
        menu.addAction(f"Quit {config.NAME}").triggered.connect(self.quit_requested)
        self.menu = menu  # keep a reference so Python doesn't delete it
        self.setContextMenu(menu)
        self.activated.connect(self._on_click)

    def _on_click(self, reason):
        if reason == QSystemTrayIcon.Trigger:  # plain left click = talk
            self.talk_requested.emit()

    def _on_pause(self, paused):
        self.setIcon(make_icon(QColor(110, 110, 120) if paused else QColor(0, 190, 255)))
        self.pause_toggled.emit(paused)

    def set_status(self, text):
        self.status_action.setText(text)
        self.setToolTip(f"{config.NAME} - {text}")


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
