"""
dashboard.py - Turtle's big screen: your laptop, Turtle, and your day.

Opens when you say "Hey Turtle, show me my laptop usage" (or click the bar-chart button).
  left    processor, memory, graphics card, battery, disk, network and the hungriest apps
  middle  the T.U.R.T.L.E. emblem (it shows what Turtle is doing), today's timeline and buttons
  right   warnings, to-do list, weather, focus time this week and Turtle today
Everything shown is real; a panel with nothing to show says so.
Close it with the X, the Esc key, or "Hey Turtle, close the dashboard".

Try it:   python dashboard.py
"""

import datetime as dt
import math
import os
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QConicalGradient, QFont, QFontMetricsF, QImage, QPainter, QPen, QPixmap,
                           QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QApplication, QWidget

import config
from sysstats import SystemStats

BLUE, CYAN = QColor(47, 180, 255), QColor(90, 225, 255)
WHITE, DIM = QColor(232, 244, 255), QColor(127, 155, 181)
LINE, PANEL = QColor(23, 64, 94), QColor(11, 27, 43, 225)
RED, GREEN, AMBER = QColor(255, 92, 92), QColor(46, 230, 197), QColor(255, 183, 40)

# Buttons: what is shown, and the sentence it says for you (None = the listening switch).
BUTTONS = (("Game mode", "turbo mode"), ("Study mode", "start study mode"), ("Work mode", "start work mode"),
           ("Silent", "silent mode"), ("Pause music", "pause the music"), ("Stop listening", None))


def a(color, alpha):
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def dotted(name: str) -> str:
    return ".".join(name.upper()) + "."


def _number(value) -> int:
    """Minutes of focus from the file; a value that somebody damaged is 0."""
    return int(value) if isinstance(value, (int, float)) and 0 <= value < 10 ** 6 else 0


class Day:
    """Your day (to-do, calendar, weather, focus time, talks), read in the background so nothing freezes."""

    def __init__(self):
        self.data = {}
        self.next_reminders = lambda: []          # main.py fills this in
        self._weather = (0.0, "")
        self._running = None

    def refresh(self):
        import agenda
        import brain
        import briefing
        import diary
        import store
        import todo
        today = dt.date.today()
        if time.time() - self._weather[0] > 600:
            self._weather = (time.time(), briefing.weather())
        log = store.read_json(config.DATA_DIR / "focus_log.json", dict)
        week = [today - dt.timedelta(days=back) for back in range(6, -1, -1)]
        line = [(e["time"], e["text"]) for e in agenda.on_day(today) if e["time"]]
        for item in list(self.next_reminders()):
            when = dt.datetime.fromtimestamp(item["due"])
            if when.date() == today:
                line.append((f"{when:%H:%M}", item["text"]))
        talks, last = diary.today()
        self.data = {"todo": todo.open_tasks(), "weather": self._weather[1], "line": sorted(line),
                     "week": [(day.strftime("%a"), _number(log.get(day.isoformat()))) for day in week],
                     "talks": talks, "last": last, "online": brain.internet_available()}

    def start(self):
        if self._running:
            return
        stop = self._running = threading.Event()

        def loop():
            while not stop.is_set():
                try:
                    self.refresh()
                except Exception:
                    pass                    # one unreadable file must not empty the screen for good
                stop.wait(15)
        threading.Thread(target=loop, daemon=True, name="dashboard-day").start()

    def stop(self):
        if self._running:
            self._running.set()
            self._running = None


class Dashboard(QWidget):
    W, H = 1600, 920                       # drawn at this size, then shrunk to fit your screen
    command = Signal(str)                  # a button: do it as if you had said this
    listening_switched = Signal(bool)      # True = stop listening

    def __init__(self, stats=None, day=None):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.scale = 1.0
        self.resize(self.W, self.H)
        self.stats = stats or SystemStats()
        self.day = day or Day()
        self.state = "sleeping"
        self.source = ""
        self.paused = False
        self.started = time.time()
        self.drag_from = None
        self.close_rect = QRectF(1538, 18, 40, 36)
        self.button_rects = [QRectF(418 + i * 129, 842, 119, 46) for i in range(len(BUTTONS))]
        self._shell = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.auto_close = QTimer(self)
        self.auto_close.setSingleShot(True)
        self.auto_close.timeout.connect(self.hide)

    # -------------------------------------------------------------- show / hide
    def open(self, seconds=90):
        self.stats.start()
        self.day.start()
        screen = QApplication.primaryScreen().availableGeometry()
        self.scale = min(1.0, (screen.width() - 24) / self.W, (screen.height() - 24) / self.H)
        self.resize(round(self.W * self.scale), round(self.H * self.scale))
        self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
        self.started = time.time()
        self.show()
        self.raise_()
        self.timer.start(50)
        self.auto_close.start(seconds * 1000)

    def hideEvent(self, event):
        self.timer.stop()
        self.stats.stop()
        self.day.stop()

    def set_state(self, state):
        self.state = state
        self.update()

    def set_source(self, source):
        self.source = {"claude": "Claude", "ollama": "Offline AI", "instant": "Instant", "quiz": "Quiz"}.get(source, "")

    def set_paused(self, paused):
        self.paused = paused
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()

    def mousePressEvent(self, event):
        spot = event.position() / self.scale
        if self.close_rect.contains(spot):
            self.hide()
            return
        for (label, sentence), rect in zip(BUTTONS, self.button_rects):
            if rect.contains(spot):
                if sentence:
                    self.command.emit(sentence)
                else:
                    self.set_paused(not self.paused)
                    self.listening_switched.emit(self.paused)
                self.auto_close.start(90_000)          # still in use
                return
        self.drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_from)

    def mouseReleaseEvent(self, event):
        self.drag_from = None

    # -------------------------------------------------------------- drawing helpers
    def _font(self, size, bold=False, spacing=0.0):
        font = QFont("Segoe UI")
        font.setPixelSize(size)
        font.setBold(bold)
        if spacing:
            font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        return font

    def _text(self, p, x, y, words, size=15, color=WHITE, bold=False, centre=False, wide=0, spacing=0.0):
        """One line; `wide` cuts long words off with "..." instead of running into the next panel."""
        font = self._font(size, bold, spacing)
        metrics = QFontMetricsF(font)
        words = " ".join(str(words).split())
        if wide:
            words = metrics.elidedText(words, Qt.ElideRight, wide)
        p.setFont(font)
        p.setPen(color)
        p.drawText(QPointF(x - metrics.horizontalAdvance(words) / 2 if centre else x, y), words)

    def _panel(self, p, x, y, w, h, title):
        p.setPen(QPen(LINE, 1.2))
        p.setBrush(PANEL)
        p.drawRect(QRectF(x, y, w, h))
        p.setPen(QPen(BLUE, 2))
        p.drawLine(QPointF(x, y), QPointF(x + 46, y))
        self._text(p, x + 16, y + 24, title, 13, BLUE, True)

    def _spark(self, p, x, y, w, h, values, color, top=100.0):
        if len(values) < 2:
            return
        top = max(top, max(values), 0.001)
        points = [QPointF(x + i * w / (len(values) - 1), y + h - h * min(1.0, v / top)) for i, v in enumerate(values)]
        p.setPen(QPen(color, 2))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF(points))

    def _dot(self, p, x, y, radius, color):
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(x, y), radius, radius)

    # -------------------------------------------------------------- the emblem
    def _emblem(self, p, t):
        """The T.U.R.T.L.E. ring, in its own 1000 x 1000 space."""
        def arc(radius, start, span, width, color):
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color, width, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(QRectF(500 - radius, 500 - radius, 2 * radius, 2 * radius), int(start * 16), int(span * 16))

        def glow(radius, start, span, width, color):
            for extra, alpha in ((14, 18), (7, 40), (0, 255)):
                arc(radius, start, span, width + extra, a(color, alpha))

        def point(radius, degrees):
            angle = math.radians(degrees)
            return QPointF(500 + radius * math.cos(angle), 500 - radius * math.sin(angle))

        busy = {"listening": 3.0, "thinking": 7.0, "speaking": 4.0}.get(self.state, 1.0)
        halo = QRadialGradient(QPointF(500, 500), 470)
        halo.setColorAt(0, a(CYAN, 70))
        halo.setColorAt(0.6, a(CYAN, 28))
        halo.setColorAt(1, a(CYAN, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(500, 500), 470, 470)
        turn = t * 4 * busy
        for start, span in ((14, 118), (138, 34), (178, 126), (312, 52)):
            glow(438, start + turn, span, 7, CYAN)
        for start, span in ((40, 40), (205, 55)):
            glow(455, start - turn * 0.6, span, 12, CYAN)
        for degrees in range(0, 360, 3):                      # the fine scale
            long = degrees % 15 == 0
            p.setPen(QPen(a(CYAN, 200 if long else 110), 3 if long else 1.5))
            p.drawLine(point(392, degrees), point(410 if long else 402, degrees))
        sweep = QConicalGradient(QPointF(500, 500), 100 - turn * 2)     # thirteen plates, like a shell
        sweep.setColorAt(0, a(CYAN, 235))
        sweep.setColorAt(0.55, a(CYAN, 120))
        sweep.setColorAt(1, a(CYAN, 25))
        for i in range(13):
            arc(348, i * 360 / 13 + 92, 360 / 13 - 2.5, 52, sweep)
        glow(306, 205 + turn, 74, 6, AMBER)
        for start, span in ((300, 150), (105, 80), (196, 90)):
            glow(280, start - turn * 1.5, span, 12, CYAN)
        arc(262, 0, 360, 2, a(CYAN, 130))
        p.setPen(QPen(a(CYAN, 60), 1))
        p.setBrush(QColor(4, 18, 26, 225))
        p.drawEllipse(QPointF(500, 500), 240, 240)
        if self._shell is None:
            image = QImage(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "shell.png"))
            self._shell = QPixmap() if image.isNull() else QPixmap.fromImage(
                image.scaledToWidth(286, Qt.SmoothTransformation))
        if not self._shell.isNull():
            p.drawPixmap(QPointF(500 - self._shell.width() / 2, 440 - self._shell.height() / 2), self._shell)
        name = dotted(config.NAME)
        self._text(p, 500, 602, name, 58 if len(name) <= 12 else 46, WHITE, True, True, spacing=4)
        label = "NOT LISTENING" if self.paused else {"sleeping": "READY"}.get(self.state, self.state.upper())
        self._text(p, 500, 644, label, 20, RED if self.paused else AMBER, False, True, spacing=9)

    # -------------------------------------------------------------- the screen
    def paintEvent(self, event):
        data, history = self.stats.snapshot()
        day = self.day.data
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(self.scale, self.scale)
        p.setPen(QPen(a(BLUE, 90), 1.4))
        p.setBrush(QColor(6, 16, 26, 248))
        p.drawRoundedRect(QRectF(1, 1, self.W - 2, self.H - 2), 18, 18)
        now = dt.datetime.now()
        self._text(p, 24, 44, f"{dotted(config.NAME)}  //  DASHBOARD", 22, spacing=4)
        self._text(p, 24, 68, f"{data.get('cpu_name', '')}   {data.get('gpu_name', '')}", 12, DIM, wide=700)
        self._text(p, 1420, 42, f"{now:%H:%M}", 28)
        self._text(p, 1330, 64, f"{now:%A} {now.day} {now:%B}", 13, DIM, wide=195)
        p.setPen(QPen(WHITE, 1.8))
        c = self.close_rect.center()
        p.drawLine(QPointF(c.x() - 7, c.y() - 7), QPointF(c.x() + 7, c.y() + 7))
        p.drawLine(QPointF(c.x() + 7, c.y() - 7), QPointF(c.x() - 7, c.y() + 7))
        self._laptop(p, data, history)
        self._middle(p, day, time.time() - self.started, now)
        self._your_day(p, data, day)
        p.end()

    def _laptop(self, p, data, history):
        self._text(p, 24, 100, "LAPTOP", 13, DIM, True)
        battery = data.get("battery")
        low = battery is not None and not data.get("plugged") and battery <= 20
        temperature = data.get("gpu_temp")
        rows = (
            ("PROCESSOR", f"{data.get('cpu', 0):.0f}%", "", history["cpu"], GREEN, 100),
            ("MEMORY", f"{data.get('ram', 0):.0f}%", f"{data.get('ram_used', 0):.1f} of {data.get('ram_total', 0):.0f} GB",
             history["ram"], GREEN, 100),
            ("GRAPHICS", f"{data.get('gpu', 0):.0f}%" if "gpu_name" in data else "–",
             f"{temperature:.0f} °C" if temperature else "", history["gpu"], GREEN, 100),
            ("BATTERY", "–" if battery is None else f"{battery}%",
             "" if battery is None else "plugged in" if data.get("plugged") else "on battery", [],
             RED if low else GREEN, 100),
            ("DISK", f"{data.get('disk', 0):.0f}%", f"{data.get('disk_used', 0):.0f} of {data.get('disk_total', 0):.0f} GB",
             [], GREEN, 100),
            ("NETWORK", f"{data.get('down', 0):.1f}", f"Mb/s down, {data.get('up', 0):.1f} up", history["down"], BLUE, 1))
        for i, (name, value, note, trend, color, top) in enumerate(rows):
            y = 112 + i * 92
            self._panel(p, 20, y, 360, 84, name)
            self._text(p, 36, y + 62, value, 30, RED if color == RED else WHITE)
            self._text(p, 36, y + 78, note, 11, DIM, wide=150)
            self._spark(p, 196, y + 22, 168, 48, trend[-60:], color, top)
        percent = {"BATTERY": battery or 0, "DISK": data.get("disk", 0)}
        for i, name in ((3, "BATTERY"), (4, "DISK")):
            y = 112 + i * 92 + 42
            p.fillRect(QRectF(196, y, 168, 12), a(BLUE, 40))
            p.fillRect(QRectF(196, y, 168 * min(100, percent[name]) / 100, 12), RED if name == "BATTERY" and low else BLUE)
        self._panel(p, 20, 668, 360, 232, "TOP APPS  (MEMORY)")
        apps = data.get("top") or []
        biggest = max([gb for _, gb in apps] or [1]) or 1
        for i, (name, gb) in enumerate(apps[:5]):
            y = 726 + i * 36
            self._text(p, 36, y, name, 15, wide=126)
            p.fillRect(QRectF(170, y - 10, 135 * gb / biggest, 10), GREEN)
            self._text(p, 316, y, f"{gb:.1f} GB", 13, DIM)

    def _middle(self, p, day, t, now):
        p.save()
        p.translate(800 - 300, 360 - 300)
        p.scale(0.6, 0.6)
        self._emblem(p, t)
        p.restore()
        answered = f"Last answer: {self.source}" if self.source else "Say \"Hey " + config.NAME + "\""
        internet = "" if "online" not in day else "   ·   Internet on" if day["online"] else "   ·   Offline"
        self._text(p, 800, 670, answered + internet, 14, DIM, centre=True)

        self._panel(p, 400, 690, 800, 122, "TIMELINE  -  TODAY")
        p.setPen(QPen(LINE, 3))
        p.drawLine(430, 764, 1170, 764)
        place = lambda hour: 430 + (max(6.0, min(24.0, hour)) - 6) / 18 * 740
        for hour in range(6, 25, 2):
            self._text(p, place(hour), 800, f"{hour:02d}", 12, DIM, centre=True)
        line = day.get("line") or []
        for i, (clock, words) in enumerate(line[:8]):
            x = place(int(clock[:2]) + int(clock[3:5]) / 60)
            self._dot(p, x, 764, 7, BLUE)
            self._text(p, x, 752 if i % 2 == 0 else 734, f"{clock} {words}", 12, WHITE, centre=True, wide=130)
        if "line" in day and not line:
            self._text(p, 800, 746, "Nothing planned today", 14, DIM, centre=True)
        x = place(now.hour + now.minute / 60)
        p.setPen(QPen(AMBER, 2))
        p.drawLine(QPointF(x, 752), QPointF(x, 778))

        for (label, sentence), rect in zip(BUTTONS, self.button_rects):
            on = sentence is None and self.paused
            p.setPen(QPen(RED if on else BLUE, 1.2))
            p.setBrush(QColor(16, 39, 61))
            p.drawRoundedRect(rect, 6, 6)
            self._text(p, rect.center().x(), rect.center().y() + 5, "Listen again" if on else label, 14,
                       WHITE, centre=True)

    def _your_day(self, p, data, day):
        self._text(p, 1220, 100, "YOUR DAY", 13, DIM, True)
        warnings = []
        if data.get("battery") is not None and not data.get("plugged") and data["battery"] <= 20:
            warnings.append(f"Battery low: {data['battery']}%, plug in")
        if data.get("disk", 0) >= 90:
            warnings.append(f"Disk almost full: {data['disk']:.0f}%")
        if data.get("ram", 0) >= 90:
            warnings.append(f"Memory almost full: {data['ram']:.0f}%")
        if (data.get("gpu_temp") or 0) >= 85:
            warnings.append(f"Graphics card hot: {data['gpu_temp']:.0f} °C")
        if day.get("online") is False:
            warnings.append("No internet: using the offline AI")
        self._panel(p, 1220, 112, 360, 120, "WARNINGS")
        for i, words in enumerate(warnings[:3] or ["All good"]):
            self._dot(p, 1242, 158 + i * 26, 6, RED if warnings else GREEN)
            self._text(p, 1258, 163 + i * 26, words, 15, RED if warnings else WHITE, wide=306)

        tasks = day.get("todo") or []
        self._panel(p, 1220, 244, 360, 190, "TO DO")
        for i, words in enumerate(tasks[:4]):
            y = 298 + i * 32
            p.setPen(QPen(BLUE, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(1238, y - 13, 14, 14))
            self._text(p, 1264, y, words, 15, wide=300)
        if len(tasks) > 4:
            self._text(p, 1238, 424, f"and {len(tasks) - 4} more", 12, DIM)
        if "todo" in day and not tasks:
            self._text(p, 1238, 298, "Nothing to do", 15, DIM)

        self._panel(p, 1220, 446, 360, 140, "WEATHER")
        words = day.get("weather") if day.get("weather") is not None else ""
        if "weather" in day and not words:
            words = "Say \"my city is\" and the name to see the weather here."
        p.setFont(self._font(15))
        p.setPen(WHITE)
        p.drawText(QRectF(1236, 482, 328, 96), Qt.TextWordWrap, words)

        week = day.get("week") or []
        total = sum(minutes for _, minutes in week)
        self._panel(p, 1220, 598, 360, 176, "FOCUS THIS WEEK")
        self._text(p, 1236, 656, f"{total // 60} h {total % 60:02d} min", 26)
        for i, (name, minutes) in enumerate(week):
            x = 1254 + i * 49
            self._dot(p, x, 708, 4 + min(18, minutes / 8), BLUE if minutes else LINE)
            self._text(p, x, 756, name, 12, DIM, centre=True)

        self._panel(p, 1220, 786, 360, 114, "TURTLE TODAY")
        talks = day.get("talks", 0)
        self._text(p, 1236, 850, f"{talks} request{'' if talks == 1 else 's'}", 24)
        if day.get("last"):
            self._text(p, 1236, 882, f"Last heard: \"{day['last']}\"", 13, DIM, wide=328)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    board = Dashboard()
    board.open()
    QTimer.singleShot(30000, app.quit)
    sys.exit(app.exec())
