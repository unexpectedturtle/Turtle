"""
ui.py - the glowing orb window and the system-tray icon (PySide6 / Qt).

The orb has four moods:
    listening  - cyan, breathing slowly, ripples with your voice
    thinking   - violet, rings spin fast
    speaking   - bright cyan, the core and a wave ring move with Turtle's voice
    sleeping   - window fades out

Everything is drawn by hand with QPainter 60 times per second.

Test it on its own (a demo that cycles through the moods):   python ui.py
"""

import math
import random
import sys
import time

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal, QObject
from PySide6.QtGui import (QAction, QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

# Colours for each mood: (main glow, accent)
PALETTE = {
    "listening": (QColor(0, 220, 255), QColor(120, 255, 240)),
    "thinking": (QColor(150, 90, 255), QColor(255, 120, 230)),
    "speaking": (QColor(40, 200, 255), QColor(180, 250, 255)),
    "idle": (QColor(0, 160, 200), QColor(80, 200, 220)),
}


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Blend two colours: t=0 gives a, t=1 gives b."""
    return QColor(int(a.red() + (b.red() - a.red()) * t),
                  int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class OrbWindow(QWidget):
    def __init__(self):
        super().__init__()
        # A borderless, see-through window that floats above everything and isn't in the taskbar.
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)  # don't steal focus from what you're typing
        self.resize(460, 560)

        self.state = "idle"
        self.level = 0.0             # smoothed loudness 0..1
        self.target_level = 0.0
        self.spin = 0.0              # ring rotation
        self.spin_speed = 0.0
        self.color = PALETTE["idle"][0]
        self.accent = PALETTE["idle"][1]
        self.caption_you = ""
        self.caption_turtle = ""
        self.started = time.time()
        self.wave = [0.0] * 64       # recent loudness values, drawn as a ring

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
        self.update()

    def fade_in(self):
        if not self.isVisible():
            screen = QApplication.primaryScreen().availableGeometry()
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
            self.state = "idle"
            self.caption_you = self.caption_turtle = ""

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

        goal_spin = {"thinking": 4.5, "speaking": 1.2, "listening": 0.6}.get(self.state, 0.3)
        self.spin_speed += (goal_spin - self.spin_speed) * 0.05
        self.spin = (self.spin + self.spin_speed) % 360
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, 195
        t = time.time() - self.started

        # How big the core is: breathing + voice.
        breathe = 0.5 + 0.5 * math.sin(t * (2.4 if self.state == "thinking" else 1.6))
        if self.state == "speaking":
            core = 62 + 28 * self.level
        elif self.state == "listening":
            core = 58 + 6 * breathe + 24 * self.level
        else:
            core = 56 + 8 * breathe

        # 0. Dark glass panel behind everything, so captions are readable on any background.
        panel = QColor(8, 12, 20, 200)
        p.setPen(QPen(QColor(self.color.red(), self.color.green(), self.color.blue(), 60), 1.2))
        p.setBrush(panel)
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 28, 28)

        # 1. Soft outer glow.
        glow = QRadialGradient(QPointF(cx, cy), core * 2.8)
        c = QColor(self.color)
        c.setAlpha(int(90 + 60 * self.level))
        glow.setColorAt(0.0, c)
        c.setAlpha(25)
        glow.setColorAt(0.45, c)
        c.setAlpha(0)
        glow.setColorAt(1.0, c)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), core * 2.8, core * 2.8)

        # 2. Rotating "HUD" rings made of arcs with gaps, Jarvis-style.
        for i, (radius, width, segments, direction) in enumerate(
                [(core + 26, 2.0, 3, 1), (core + 40, 1.2, 8, -1), (core + 54, 3.0, 2, 1.6)]):
            ring = QColor(self.accent if i == 1 else self.color)
            ring.setAlpha(170 - i * 35)
            p.setPen(QPen(ring, width, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
            span = 360 / segments
            for s in range(segments):
                start = self.spin * direction + s * span
                p.drawArc(rect, int(start * 16), int(span * 0.62 * 16))

        # 3. Tick marks around the outside, like a dial.
        ticks = QColor(self.accent)
        ticks.setAlpha(70)
        p.setPen(QPen(ticks, 1.2))
        for k in range(72):
            angle = math.radians(k * 5 - self.spin * 0.3)
            r1 = core + 66
            r2 = r1 + (7 if k % 6 == 0 else 3)
            p.drawLine(QPointF(cx + r1 * math.cos(angle), cy + r1 * math.sin(angle)),
                       QPointF(cx + r2 * math.cos(angle), cy + r2 * math.sin(angle)))

        # 4. Voice wave ring: bumps that follow recent loudness.
        if self.state in ("speaking", "listening"):
            path = QPainterPath()
            n = len(self.wave)
            for k in range(n + 1):
                angle = 2 * math.pi * k / n + math.radians(self.spin)
                value = self.wave[k % n]
                wobble = math.sin(k * 0.9 + t * 7) * 0.5 + 0.5
                r = core + 12 + value * 26 * wobble
                point = QPointF(cx + r * math.cos(angle), cy + r * math.sin(angle))
                path.moveTo(point) if k == 0 else path.lineTo(point)
            wave_color = QColor(self.accent)
            wave_color.setAlpha(200)
            p.setPen(QPen(wave_color, 1.6))
            p.drawPath(path)

        # 5. The glowing core itself.
        core_grad = QRadialGradient(QPointF(cx - core * 0.25, cy - core * 0.3), core * 1.3)
        core_grad.setColorAt(0.0, QColor(255, 255, 255, 240))
        core_grad.setColorAt(0.25, self.accent)
        core_grad.setColorAt(0.75, self.color)
        edge = QColor(self.color).darker(250)
        core_grad.setColorAt(1.0, edge)
        p.setPen(Qt.NoPen)
        p.setBrush(core_grad)
        p.drawEllipse(QPointF(cx, cy), core, core)

        # 6. Captions: what you said, and what Turtle is saying.
        p.setPen(QColor(150, 220, 255, 200))
        font = QFont("Segoe UI", 10)
        p.setFont(font)
        label = {"listening": "LISTENING", "thinking": "THINKING", "speaking": "TURTLE"}.get(self.state, "")
        font.setLetterSpacing(QFont.AbsoluteSpacing, 4)
        p.setFont(font)
        p.drawText(QRectF(0, 374, w, 20), Qt.AlignHCenter, label)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0)
        if self.caption_you:
            font.setPointSize(11)
            font.setItalic(True)
            p.setFont(font)
            p.setPen(QColor(200, 210, 230, 190))
            p.drawText(QRectF(30, 400, w - 60, 44), Qt.AlignHCenter | Qt.TextWordWrap, f"“{self.caption_you}”")
        if self.caption_turtle:
            font.setItalic(False)
            font.setPointSize(12)
            p.setFont(font)
            p.setPen(QColor(235, 250, 255, 235))
            p.drawText(QRectF(30, 446, w - 60, 100), Qt.AlignHCenter | Qt.TextWordWrap, self.caption_turtle)
        p.end()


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
