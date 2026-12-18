"""
mascot.py - a little turtle that lives on your desktop.

It sleeps in a corner, blinks and dozes when nothing is happening, and follows what Turtle is
doing (listening, thinking, speaking). Click it to pet it, double-click to talk, drag it
anywhere, right-click to hide it. Drawn entirely in code, so there are no picture files.
"""

import json
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QMenu, QWidget

import config

SHELL, SHELL_LINE = QColor(0, 150, 110), QColor(120, 255, 210)
SKIN, DARK = QColor(95, 220, 160), QColor(3, 30, 24)
PETTING = ["Hehe!", "That tickles!", "Hi there!", "I like that.", "Slow and steady.", "Double-click to talk!"]


class Mascot(QWidget):
    talk_requested = Signal()
    hidden_by_user = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(170, 150)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to pet me, double-click to talk")
        self.state = "sleeping"              # what Turtle is doing
        self.words, self.words_until = "", 0.0
        self.happy_until = 0.0
        self.awake_until = 0.0               # stays up for a while after you play with it
        self.drag_from, self.moved = None, False
        self.file = config.DATA_DIR / "mascot.json"
        self._place()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(50)

    # ------------------------------------------------------------ where it sits
    def _place(self):
        screen = QApplication.primaryScreen().availableGeometry()
        x, y = screen.right() - self.width() - 24, screen.bottom() - self.height() - 8
        try:
            saved = json.loads(self.file.read_text("utf-8"))
            x = max(screen.left(), min(int(saved["x"]), screen.right() - self.width()))
            y = max(screen.top(), min(int(saved["y"]), screen.bottom() - self.height()))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.move(x, y)

    # ------------------------------------------------------------ what it does
    def set_state(self, state):
        self.state = state
        if state != "sleeping":
            self.awake_until = time.time() + 6
        self.update()

    def say(self, words, seconds=2.5):
        self.words, self.words_until = words, time.time() + seconds

    def pet(self):
        self.happy_until = time.time() + 2.0
        self.awake_until = time.time() + 12
        self.say(random.choice(PETTING))
        self.update()

    def mood(self) -> str:
        if time.time() < self.happy_until:
            return "happy"
        if self.state != "sleeping":
            return self.state
        return "idle" if time.time() < self.awake_until else "asleep"

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_from, self.moved = event.globalPosition().toPoint() - self.pos(), False

    def mouseMoveEvent(self, event):
        if self.drag_from is not None:
            target = event.globalPosition().toPoint() - self.drag_from
            if self.moved or (target - self.pos()).manhattanLength() > 6:
                self.moved = True
                self.move(target)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.drag_from is None:
            return
        self.drag_from = None
        if self.moved:
            try:
                self.file.write_text(json.dumps({"x": self.x(), "y": self.y()}), "utf-8")
            except OSError:
                pass
        else:
            self.pet()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.say("I'm listening!")
            self.talk_requested.emit()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Talk to Turtle", self.talk_requested.emit)
        menu.addAction("Pet", self.pet)
        menu.addAction("Hide the mascot", self.hidden_by_user.emit)
        menu.exec(event.globalPos())

    # ------------------------------------------------------------ drawing
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now, mood = time.time(), self.mood()
        asleep = mood == "asleep"
        bob = math.sin(now * (1.4 if asleep else 3.0)) * (1.2 if asleep else 2.5)
        if mood == "happy":
            bob = -abs(math.sin(now * 9)) * 9

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(QRectF(32, 134, 100, 9))                         # shadow

        p.save()
        p.translate(0, bob)
        p.setPen(QPen(DARK, 2))
        p.setBrush(SKIN)
        for x in (42, 66, 92):                                          # feet
            p.drawRoundedRect(QRectF(x, 116, 20, 18 - (6 if asleep else 0)), 8, 8)
        p.drawEllipse(QRectF(24, 108, 18, 11))                          # tail

        # head: tucked in while asleep, stretched up while listening
        out = {"asleep": 0, "listening": 24}.get(mood, 16)
        lift = 10 if mood == "listening" else 0
        head = QPointF(116 + out, 98 - lift)
        p.drawEllipse(head, 23, 21)
        eye = QPointF(head.x() + 6, head.y() - 6)
        blinking = (now % 4.2) < 0.14
        if asleep or blinking or mood == "happy":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(DARK, 2.4))
            curve = QRectF(eye.x() - 5, eye.y() - 4, 10, 8)
            p.drawArc(curve, 0 if mood == "happy" else 180 * 16, 180 * 16)
        else:
            look = QPointF(0, -2.5) if mood == "thinking" else QPointF(0.5, 0)
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(eye, 6, 6.5)
            p.setPen(Qt.NoPen)
            p.setBrush(DARK)
            p.drawEllipse(eye + look, 3.2, 3.5)
        p.setPen(QPen(DARK, 2.2))
        if mood == "speaking":
            opening = 3 + abs(math.sin(now * 11)) * 6
            p.setBrush(DARK)
            p.drawEllipse(QRectF(head.x() + 6, head.y() + 4, 9, opening))
        else:
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(head.x() + 3, head.y() - 1, 16, 12), 200 * 16, 130 * 16)      # smile
        if mood == "happy":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 130, 150, 150))
            p.drawEllipse(QPointF(head.x() - 2, head.y() + 4), 5, 3.5)

        shell = QPainterPath()
        shell.moveTo(30, 116)
        shell.cubicTo(30, 40, 126, 40, 126, 116)
        shell.closeSubpath()
        p.setPen(QPen(SHELL_LINE, 2.2))
        p.setBrush(SHELL)
        p.drawPath(shell)
        p.setClipPath(shell)
        p.setPen(QPen(QColor(120, 255, 210, 120), 1.6))
        centre = [QPointF(64, 74), QPointF(92, 74), QPointF(104, 96), QPointF(92, 118), QPointF(64, 118), QPointF(52, 96)]
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(centre)
        for start, end in zip(centre, [(54, 56), (102, 56), (130, 96), (102, 120), (54, 120), (26, 96)]):
            p.drawLine(start, QPointF(*end))
        p.setClipping(False)
        p.setPen(QPen(SHELL_LINE, 2))
        p.setBrush(SKIN)
        p.drawRoundedRect(QRectF(28, 112, 100, 10), 5, 5)                # rim
        p.restore()

        p.setPen(QColor(190, 255, 230))
        if asleep and now >= self.words_until:
            for i in range(3):
                t = (now * 0.45 + i / 3) % 1.0
                p.setFont(QFont("Segoe UI", int(8 + 7 * t), QFont.Bold))
                p.setPen(QColor(190, 255, 230, int(220 * (1 - t))))
                p.drawText(QPointF(116 + 26 * t, 74 - 46 * t), "z")
        if mood == "thinking":
            p.setPen(Qt.NoPen)
            for i in range(3):
                p.setBrush(QColor(190, 255, 230, 90 + int(140 * max(0, math.sin(now * 5 - i)))))
                p.drawEllipse(QPointF(118 + i * 13, 52 - i * 4), 4, 4)
        if now < self.words_until:
            p.setFont(QFont("Segoe UI", 9, QFont.DemiBold))
            width = min(166, p.fontMetrics().horizontalAdvance(self.words) + 18)
            bubble = QRectF((170 - width) / 2, 6, width, 26)
            p.setPen(QPen(SHELL_LINE, 1.4))
            p.setBrush(QColor(3, 34, 28, 235))
            p.drawRoundedRect(bubble, 12, 12)
            p.setPen(QColor(225, 255, 245))
            p.drawText(bubble, Qt.AlignCenter, self.words)
        p.end()
