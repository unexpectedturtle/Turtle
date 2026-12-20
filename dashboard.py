"""
dashboard.py - the big sci-fi "HUD" screen that shows how your laptop is doing.

Opens when you say "Hey Turtle, show me my laptop usage" (or click the bar-chart button).
In the middle: a reactor-style gauge for the processor. Around it: graphics card, memory,
disk, battery, network, the apps using the most memory, and live history graphs.
Close it with the X, the Esc key, or "Hey Turtle, close the dashboard".

Try it:   python dashboard.py
"""

import math
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

import config
from sysstats import SystemStats

BLUE = QColor(0, 170, 255)
TEAL = QColor(0, 235, 190)
WHITE = QColor(228, 242, 252)
DIM = QColor(135, 178, 205)
HOT = QColor(255, 80, 140)          # pink, for anything above 85%


def a(color, alpha):
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def level_color(percent):
    return HOT if percent >= 85 else (QColor(255, 200, 60) if percent >= 65 else BLUE)


class Dashboard(QWidget):
    W, H = 1180, 680

    def __init__(self, stats=None):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(self.W, self.H)
        self.stats = stats or SystemStats()
        self.started = time.time()
        self.shown_values = {}          # smoothly animated numbers
        self.drag_from = None
        self.close_rect = QRectF()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.auto_close = QTimer(self)
        self.auto_close.setSingleShot(True)
        self.auto_close.timeout.connect(self.hide)

    # -------------------------------------------------------------- show / hide
    def open(self, seconds=90):
        self.stats.start()
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
        self.started = time.time()
        self.show()
        self.raise_()
        self.timer.start(33)
        self.auto_close.start(seconds * 1000)

    def hideEvent(self, event):
        self.timer.stop()
        self.stats.stop()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()

    def mousePressEvent(self, event):
        if self.close_rect.contains(event.position()):
            self.hide()
        else:
            self.drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_from)

    def mouseReleaseEvent(self, event):
        self.drag_from = None

    def _smooth(self, key, value):
        old = self.shown_values.get(key, 0.0)
        new = old + ((value or 0.0) - old) * 0.12
        self.shown_values[key] = new
        return new

    # -------------------------------------------------------------- drawing helpers
    def _frame(self, p, rect, title=None, cut=14):
        """A panel with cut corners, like a sci-fi HUD."""
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        path = QPainterPath()
        path.moveTo(x + cut, y)
        path.lineTo(x + w, y)
        path.lineTo(x + w, y + h - cut)
        path.lineTo(x + w - cut, y + h)
        path.lineTo(x, y + h)
        path.lineTo(x, y + cut)
        path.closeSubpath()
        fill = QLinearGradient(x, y, x, y + h)
        fill.setColorAt(0, QColor(5, 22, 36, 210))
        fill.setColorAt(1, QColor(3, 11, 20, 210))
        p.setBrush(fill)
        p.setPen(QPen(a(BLUE, 70), 1))
        p.drawPath(path)
        p.setPen(QPen(a(BLUE, 230), 2))                 # bright corner accents
        p.drawLine(QPointF(x + cut, y), QPointF(x + cut + 34, y))
        p.drawLine(QPointF(x + w, y + h - cut), QPointF(x + w, y + h - cut - 26))
        if title:
            font = QFont("Bahnschrift", 8, QFont.DemiBold)
            font.setLetterSpacing(QFont.AbsoluteSpacing, 2.5)
            p.setFont(font)
            p.setPen(a(BLUE, 220))
            p.drawText(QRectF(x + 16, y + 8, w - 32, 16), Qt.AlignLeft | Qt.AlignVCenter, title.upper())

    def _text(self, p, rect, text, size=10, color=WHITE, align=Qt.AlignLeft | Qt.AlignVCenter, weight=QFont.Normal,
              spacing=0.0):
        font = QFont("Bahnschrift", size, weight)
        if spacing:
            font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        p.setFont(font)
        p.setPen(color)
        p.drawText(rect, align, text)

    def _ring(self, p, center, radius, percent, width=8, color=None):
        color = color or level_color(percent)
        rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(a(color, 40), width, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(rect, 225 * 16, -270 * 16)
        p.setPen(QPen(a(color, 60), width + 8, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(rect, 225 * 16, int(-270 * 16 * percent / 100))
        p.setPen(QPen(color, width, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(rect, 225 * 16, int(-270 * 16 * percent / 100))

    def _bar(self, p, rect, percent, color=None):
        color = color or level_color(percent)
        p.setPen(Qt.NoPen)
        p.setBrush(a(color, 35))
        p.drawRect(rect)
        p.setBrush(color)
        p.drawRect(QRectF(rect.x(), rect.y(), rect.width() * max(0, min(100, percent)) / 100, rect.height()))
        p.setPen(QPen(QColor(0, 0, 0, 120), 1))
        for k in range(1, 20):                            # segmented look
            x = rect.x() + rect.width() * k / 20
            p.drawLine(QPointF(x, rect.y()), QPointF(x, rect.bottom()))

    def _graph(self, p, rect, values, color, top=100.0):
        top = max(top, max(values) if values else 1, 0.001)
        p.setPen(QPen(a(color, 25), 1))
        for k in range(1, 4):
            y = rect.y() + rect.height() * k / 4
            p.drawLine(QPointF(rect.x(), y), QPointF(rect.right(), y))
        path = QPainterPath()
        for k, value in enumerate(values):
            point = QPointF(rect.x() + rect.width() * k / max(1, len(values) - 1),
                            rect.bottom() - rect.height() * min(1.0, value / top))
            path.moveTo(point) if k == 0 else path.lineTo(point)
        area = QPainterPath(path)
        area.lineTo(rect.right(), rect.bottom())
        area.lineTo(rect.x(), rect.bottom())
        area.closeSubpath()
        fill = QLinearGradient(0, rect.y(), 0, rect.bottom())
        fill.setColorAt(0, a(color, 90))
        fill.setColorAt(1, a(color, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawPath(area)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(a(color, 70), 5))
        p.drawPath(path)
        p.setPen(QPen(color, 1.6))
        p.drawPath(path)

    # -------------------------------------------------------------- the screen
    def paintEvent(self, event):
        data, history = self.stats.snapshot()
        t = time.time() - self.started
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        # Background: dark glass with a faint grid and a glow in the middle.
        bg = QRadialGradient(QPointF(w / 2, h / 2), w * 0.6)
        bg.setColorAt(0, QColor(5, 24, 40, 245))
        bg.setColorAt(1, QColor(2, 7, 13, 248))
        p.setPen(QPen(a(BLUE, 90), 1.2))
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 18, 18)
        p.setPen(QPen(a(BLUE, 12), 1))
        for x in range(20, w, 40):
            p.drawLine(x, 70, x, h - 20)
        for y in range(70, h - 20, 40):
            p.drawLine(20, y, w - 20, y)

        # Header
        self._text(p, QRectF(28, 18, 600, 30), f"{config.NAME.upper()}  //  SYSTEM MONITOR", 14, WHITE, weight=QFont.Light, spacing=5)
        self._text(p, QRectF(30, 44, 600, 18), f"{data.get('cpu_name', '')}   •   {data.get('gpu_name', '')}",
                   8, DIM, spacing=1)
        now = time.localtime()
        self._text(p, QRectF(w - 360, 16, 260, 32), time.strftime("%H:%M:%S", now), 18, WHITE,
                   Qt.AlignRight | Qt.AlignVCenter, QFont.Light, 3)
        self._text(p, QRectF(w - 360, 44, 260, 18), time.strftime("%A %d %B %Y", now).upper(), 8, DIM,
                   Qt.AlignRight | Qt.AlignVCenter, spacing=2)
        self.close_rect = QRectF(w - 70, 22, 40, 36)
        p.setPen(QPen(a(BLUE, 120), 1))
        p.setBrush(QColor(4, 24, 40, 180))
        p.drawRoundedRect(self.close_rect, 6, 6)
        c = self.close_rect.center()
        p.setPen(QPen(WHITE, 1.6))
        p.drawLine(QPointF(c.x() - 6, c.y() - 6), QPointF(c.x() + 6, c.y() + 6))
        p.drawLine(QPointF(c.x() + 6, c.y() - 6), QPointF(c.x() - 6, c.y() + 6))
        p.setPen(QPen(a(BLUE, 120), 1))
        p.drawLine(QPointF(28, 70), QPointF(w - 28, 70))

        cpu = self._smooth("cpu", data.get("cpu"))
        gpu = self._smooth("gpu", data.get("gpu"))
        ram = self._smooth("ram", data.get("ram"))
        disk = self._smooth("disk", data.get("disk"))

        # ---- centre: reactor gauge for the processor
        center = QPointF(w / 2, 300)
        glow = QRadialGradient(center, 190)
        glow.setColorAt(0, a(level_color(cpu), 70))
        glow.setColorAt(1, a(BLUE, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, 190, 190)
        p.setBrush(Qt.NoBrush)
        for radius, width, segments, speed, color, alpha_ in [(170, 2, 3, 12, BLUE, 160), (155, 1, 60, -4, TEAL, 90),
                                                             (140, 6, 5, -20, BLUE, 120)]:
            rect = QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)
            span = 360 / segments
            p.setPen(QPen(a(color, alpha_), width, Qt.SolidLine, Qt.FlatCap))
            for s in range(segments):
                start = t * speed + s * span
                p.drawArc(rect, int(start * 16), int(span * (0.25 if segments > 20 else 0.6) * 16))
        self._ring(p, center, 120, cpu, 12)
        for k in range(54):                               # dial ticks
            angle = math.radians(225 - 270 * k / 53)
            r1, r2 = 104, 110 if k % 9 else 114
            p.setPen(QPen(a(WHITE, 140 if k / 53 * 100 <= cpu else 40), 1.4))
            p.drawLine(QPointF(center.x() + r1 * math.cos(angle), center.y() - r1 * math.sin(angle)),
                       QPointF(center.x() + r2 * math.cos(angle), center.y() - r2 * math.sin(angle)))
        core = QRadialGradient(center, 70)
        core.setColorAt(0, QColor(240, 250, 255, 255))
        core.setColorAt(0.25, a(level_color(cpu), 220))
        core.setColorAt(1, a(BLUE, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(core)
        p.drawEllipse(center, 26 + 4 * math.sin(t * 3), 26 + 4 * math.sin(t * 3))
        self._text(p, QRectF(center.x() - 100, center.y() + 34, 200, 46), f"{cpu:.0f}%", 28, WHITE,
                   Qt.AlignCenter, QFont.Light)
        self._text(p, QRectF(center.x() - 100, center.y() + 76, 200, 18), "PROCESSOR", 8, a(BLUE, 230),
                   Qt.AlignCenter, spacing=4)
        self._text(p, QRectF(center.x() - 140, center.y() - 82, 280, 18), f"{data.get('cores', '')} THREADS", 7,
                   DIM, Qt.AlignCenter, spacing=3)

        # ---- left column
        left = QRectF(28, 88, 300, 170)
        self._frame(p, left, "Memory")
        self._ring(p, QPointF(left.x() + 74, left.y() + 96), 46, ram, 9)
        self._text(p, QRectF(left.x() + 28, left.y() + 80, 92, 34), f"{ram:.0f}%", 17, WHITE, Qt.AlignCenter)
        self._text(p, QRectF(left.x() + 140, left.y() + 60, 150, 22), f"{data.get('ram_used', 0):.1f} GB used", 11)
        self._text(p, QRectF(left.x() + 140, left.y() + 84, 150, 20), f"of {data.get('ram_total', 0):.0f} GB", 9, DIM)
        self._graph(p, QRectF(left.x() + 140, left.y() + 112, 140, 40), history["ram"][-45:], TEAL)

        box = QRectF(28, 272, 300, 120)
        self._frame(p, box, "Disk  C:")
        self._text(p, QRectF(box.x() + 16, box.y() + 34, 140, 34), f"{disk:.0f}%", 22, WHITE, weight=QFont.Light)
        self._text(p, QRectF(box.x() + 120, box.y() + 40, 170, 24),
                   f"{data.get('disk_used', 0):.0f} / {data.get('disk_total', 0):.0f} GB", 10, DIM)
        self._bar(p, QRectF(box.x() + 16, box.y() + 82, box.width() - 32, 12), disk)

        box = QRectF(28, 406, 300, 120)
        self._frame(p, box, "Battery")
        battery = data.get("battery")
        if battery is None:
            self._text(p, QRectF(box.x() + 16, box.y() + 40, 260, 30), "No battery", 14, DIM)
        else:
            self._text(p, QRectF(box.x() + 16, box.y() + 34, 140, 34), f"{battery}%", 22, WHITE, weight=QFont.Light)
            self._text(p, QRectF(box.x() + 120, box.y() + 40, 170, 24),
                       "Plugged in" + (" • charging" if battery < 100 else "") if data.get("plugged") else "On battery",
                       10, a(BLUE, 230) if data.get("plugged") else DIM)
            self._bar(p, QRectF(box.x() + 16, box.y() + 82, box.width() - 32, 12), battery,
                      HOT if battery < 20 else BLUE)

        box = QRectF(28, 540, 300, 118)
        self._frame(p, box, "Up time")
        up = int(data.get("uptime", 0))
        self._text(p, QRectF(box.x() + 16, box.y() + 36, 270, 40),
                   f"{up // 86400}d {up % 86400 // 3600:02d}h {up % 3600 // 60:02d}m", 22, WHITE, weight=QFont.Light)
        self._text(p, QRectF(box.x() + 16, box.y() + 78, 270, 20), "since the laptop was last restarted", 8, DIM)

        # ---- right column
        right = QRectF(w - 328, 88, 300, 220)
        self._frame(p, right, "Graphics card")
        self._ring(p, QPointF(right.x() + 74, right.y() + 100), 46, gpu, 9)
        self._text(p, QRectF(right.x() + 28, right.y() + 84, 92, 34), f"{gpu:.0f}%", 17, WHITE, Qt.AlignCenter)
        rows = [("Temperature", f"{data['gpu_temp']:.0f} °C" if data.get("gpu_temp") else "–"),
                ("Power", f"{data['gpu_power']:.0f} W" if data.get("gpu_power") else "–"),
                ("Video memory", f"{data.get('vram_used', 0):.1f} / {data.get('vram_total', 0):.0f} GB")]
        for k, (label, value) in enumerate(rows):
            y = right.y() + 46 + k * 34
            self._text(p, QRectF(right.x() + 140, y, 150, 14), label.upper(), 7, DIM, spacing=1.5)
            self._text(p, QRectF(right.x() + 140, y + 13, 150, 20), value, 11)
        vram = 100 * data.get("vram_used", 0) / data["vram_total"] if data.get("vram_total") else 0
        self._bar(p, QRectF(right.x() + 16, right.y() + 176, right.width() - 32, 10), vram, TEAL)
        self._text(p, QRectF(right.x() + 16, right.y() + 192, 260, 16), "VIDEO MEMORY", 7, DIM, spacing=1.5)

        box = QRectF(w - 328, 322, 300, 160)
        self._frame(p, box, "Network")
        self._text(p, QRectF(box.x() + 16, box.y() + 32, 135, 20), f"↓ {data.get('down', 0):.2f} Mb/s", 11, BLUE)
        self._text(p, QRectF(box.x() + 150, box.y() + 32, 135, 20), f"↑ {data.get('up', 0):.2f} Mb/s", 11, TEAL)
        top = max(1.0, max(history["down"] + history["up"]))
        self._graph(p, QRectF(box.x() + 16, box.y() + 62, box.width() - 32, 80), history["down"][-60:], BLUE, top)
        self._graph(p, QRectF(box.x() + 16, box.y() + 62, box.width() - 32, 80), history["up"][-60:], TEAL, top)

        box = QRectF(w - 328, 496, 300, 162)
        self._frame(p, box, "Top apps (memory)")
        apps = data.get("top") or []
        biggest = max([gb for _, gb in apps] or [1])
        for k, (name, gb) in enumerate(apps[:5]):
            y = box.y() + 34 + k * 25
            self._text(p, QRectF(box.x() + 16, y, 120, 18), name[:16], 9)
            self._bar(p, QRectF(box.x() + 136, y + 5, 92, 8), 100 * gb / biggest, TEAL)
            self._text(p, QRectF(box.x() + 232, y, 54, 18), f"{gb:.1f} GB", 8, DIM, Qt.AlignRight | Qt.AlignVCenter)

        # ---- bottom middle: history graphs
        box = QRectF(342, 496, w - 684, 162)
        self._frame(p, box, "Last 90 seconds")
        graph = QRectF(box.x() + 16, box.y() + 34, box.width() - 32, 110)
        self._graph(p, graph, history["cpu"], BLUE)
        self._graph(p, graph, history["gpu"], TEAL)
        self._text(p, QRectF(box.right() - 216, box.y() + 8, 100, 16), "■ PROCESSOR", 7, BLUE,
                   Qt.AlignRight | Qt.AlignVCenter, spacing=1)
        self._text(p, QRectF(box.right() - 116, box.y() + 8, 100, 16), "■ GRAPHICS", 7, TEAL,
                   Qt.AlignRight | Qt.AlignVCenter, spacing=1)
        p.end()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    board = Dashboard()
    board.open()
    QTimer.singleShot(30000, app.quit)
    sys.exit(app.exec())
