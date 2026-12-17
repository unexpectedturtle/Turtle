"""
widgets.py - little desktop widgets that Turtle makes for you, in Turtle's green HUD style.

Say "Hey Turtle, make me a Claude widget" (or Notion, clock, system, music).
  claude   a mini chat box: type a question, Claude answers inside the widget
           (uses your Claude subscription through Claude Code; falls back to the offline AI)
  notion   buttons for Notion: open it, a new page, and your own favourite pages (+ to add one)
  clock    a big clock with the date
  system   live processor / memory / graphics card bars
  music    play / pause, previous, next, volume
Drag a widget to move it; the x closes it. Widgets come back where you left them after a restart.
They sit on the desktop (behind your windows), like Windows widgets.

Try it:   python widgets.py
"""

import json
import os
import re
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton,
                               QTextEdit, QVBoxLayout, QWidget)

import config

GREEN = QColor(0, 230, 160)
SAVE_FILE = config.DATA_DIR / "widgets.json"
TYPES = ("claude", "notion", "clock", "system", "music")

STYLE = """
QWidget { color: #E1FFF5; font-family: 'Segoe UI'; font-size: 10pt; }
QLabel#title { color: #00E6A0; font-size: 8pt; font-weight: 600; letter-spacing: 2px; }
QLineEdit, QTextEdit { background: rgba(0, 40, 32, 170); border: 1px solid rgba(0, 230, 160, 90);
                       border-radius: 6px; padding: 6px; selection-background-color: #00A878; }
QPushButton { background: rgba(0, 40, 32, 190); border: 1px solid rgba(0, 230, 160, 110);
              border-radius: 6px; padding: 6px 10px; }
QPushButton:hover { background: rgba(0, 90, 70, 220); border-color: #00E6A0; }
QPushButton#close { background: transparent; border: none; color: #78BEAA; font-size: 11pt; padding: 0 4px; }
QPushButton#close:hover { color: white; }
"""


class HudWidget(QWidget):
    """A frameless, draggable desktop widget with a cut-corner glass frame."""

    closed = Signal(object)
    moved = Signal()

    def __init__(self, kind, title, width, height):
        super().__init__()
        self.kind = kind
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(width, height)
        self.setStyleSheet(STYLE)
        self.drag_from = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 12, 14, 16)
        top = QHBoxLayout()
        label = QLabel(title.upper())
        label.setObjectName("title")
        top.addWidget(label)
        top.addStretch()
        close = QPushButton("✕")
        close.setObjectName("close")
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.close_widget)
        top.addWidget(close)
        outer.addLayout(top)
        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body)

    def close_widget(self):
        self.hide()
        self.closed.emit(self)
        self.deleteLater()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h, cut = self.width() - 1, self.height() - 1, 14
        path = QPainterPath()
        path.moveTo(cut, 0)
        path.lineTo(w, 0)
        path.lineTo(w, h - cut)
        path.lineTo(w - cut, h)
        path.lineTo(0, h)
        path.lineTo(0, cut)
        path.closeSubpath()
        fill = QLinearGradient(0, 0, 0, h)
        fill.setColorAt(0, QColor(4, 28, 23, 228))
        fill.setColorAt(1, QColor(2, 12, 12, 235))
        p.setBrush(fill)
        p.setPen(QPen(QColor(0, 230, 160, 80), 1))
        p.drawPath(path)
        p.setPen(QPen(GREEN, 2))
        p.drawLine(QPointF(cut, 0), QPointF(cut + 36, 0))
        p.drawLine(QPointF(w, h - cut), QPointF(w, h - cut - 26))
        p.end()

    def mousePressEvent(self, event):
        self.drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_from)

    def mouseReleaseEvent(self, event):
        if self.drag_from is not None:
            self.moved.emit()
        self.drag_from = None


# ------------------------------------------------------------------ Claude mini chat
def ask_claude_plain(question: str) -> str:
    """Ask Claude (through Claude Code, your subscription). Falls back to the offline AI."""
    if config.CLAUDE_EXE:
        try:
            done = subprocess.run(
                [config.CLAUDE_EXE, "-p", "--model", config.CLAUDE_MODEL, "--output-format", "text",
                 "--tools", "", "--strict-mcp-config", "--no-session-persistence",
                 "--system-prompt", "You are a helpful assistant in a small desktop widget. Answer briefly and clearly."],
                input=question, capture_output=True, text=True, encoding="utf-8", timeout=90,
                cwd=config.DATA_DIR, creationflags=subprocess.CREATE_NO_WINDOW)
            answer = done.stdout.strip()
            if done.returncode == 0 and answer and "not logged in" not in answer.lower():
                return answer
        except Exception:
            pass
    try:
        import requests
        reply = requests.post(f"{config.OLLAMA_URL}/api/chat", timeout=120, json={
            "model": config.OLLAMA_MODEL, "stream": False, "think": False, "keep_alive": "30m",
            "messages": [{"role": "system", "content": "Answer briefly and clearly."},
                         {"role": "user", "content": question}]}).json()
        return reply["message"]["content"].strip() + "\n\n(offline AI - log in to Claude Code for Claude)"
    except Exception as error:
        return f"Sorry, no AI is available right now ({error})."


class ClaudeWidget(HudWidget):
    answer_ready = Signal(str)

    def __init__(self):
        super().__init__("claude", "Claude", 380, 330)
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText("Ask Claude anything...")
        self.body.addWidget(self.output)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type a question and press Enter")
        self.input.returnPressed.connect(self.ask)
        self.body.addWidget(self.input)
        self.answer_ready.connect(self.show_answer)

    def ask(self):
        question = self.input.text().strip()
        if not question:
            return
        self.input.clear()
        self.input.setEnabled(False)
        self.output.append(f"<p style='color:#9FD8C6'><i>{_escape(question)}</i></p><p>Thinking...</p>")
        threading.Thread(target=lambda: self.answer_ready.emit(ask_claude_plain(question)), daemon=True).start()

    def show_answer(self, text):
        html = self.output.toHtml().replace("<p>Thinking...</p>", "")
        self.output.setHtml(html)
        self.output.append(f"<p>{_escape(text).replace(chr(10), '<br>')}</p>")
        self.input.setEnabled(True)
        self.input.setFocus()


def _escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ------------------------------------------------------------------ Notion shortcuts
class NotionWidget(HudWidget):
    def __init__(self, manager):
        super().__init__("notion", "Notion", 260, 120)
        self.manager = manager
        row = QHBoxLayout()
        for text, action in (("Open Notion", self.open_notion), ("New page", self.new_page), ("+ Add", self.add_page)):
            button = QPushButton(text)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(action)
            row.addWidget(button)
        self.body.addLayout(row)
        self.pages = QVBoxLayout()
        self.body.addLayout(self.pages)
        self.refresh()

    def refresh(self):
        while self.pages.count():
            item = self.pages.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for page in self.manager.data.get("notion_pages", []):
            button = QPushButton("  " + page["name"])
            button.setStyleSheet("text-align: left;")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, url=page["url"]: self.open_page(url))
            self.pages.addWidget(button)
        self.resize(self.width(), 120 + 40 * len(self.manager.data.get("notion_pages", [])))

    def open_notion(self):
        os.startfile("notion://")

    def new_page(self):
        import media
        media.open_in_browser("https://www.notion.so/new")

    def open_page(self, url):
        # Only real Notion links, opened in the Notion app.
        if re.match(r"^https://(www\.)?notion\.so/[\w\-/?=&#.%]+$", url):
            os.startfile("notion://" + url.split("://", 1)[1])

    def add_page(self):
        url, ok = QInputDialog.getText(self, "Add a Notion page",
                                       "Paste the page link (in Notion: ••• → Copy link):")
        if not ok or not re.match(r"^https://(www\.)?notion\.so/\S+$", url.strip()):
            return
        name, ok = QInputDialog.getText(self, "Add a Notion page", "Name for the button:")
        if ok and name.strip():
            self.manager.data.setdefault("notion_pages", []).append({"name": name.strip()[:30], "url": url.strip()})
            self.manager.save()
            self.refresh()


# ------------------------------------------------------------------ clock, system, music
class ClockWidget(HudWidget):
    def __init__(self):
        super().__init__("clock", "Clock", 260, 130)
        self.time = QLabel()
        self.time.setStyleSheet("font-size: 30pt; font-weight: 300; letter-spacing: 2px;")
        self.date = QLabel()
        self.date.setStyleSheet("color: #78BEAA; letter-spacing: 1px;")
        self.body.addWidget(self.time)
        self.body.addWidget(self.date)
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(1000)
        self.tick()

    def tick(self):
        self.time.setText(time.strftime("%H:%M:%S"))
        self.date.setText(time.strftime("%A, %d %B").upper())


class SystemWidget(HudWidget):
    def __init__(self):
        super().__init__("system", "System", 260, 160)
        from sysstats import SystemStats
        self.stats = SystemStats(interval=2.0, history=10)
        self.stats.start()
        self.rows = {}
        for key, label in (("cpu", "Processor"), ("gpu", "Graphics"), ("ram", "Memory")):
            row = QLabel()
            self.rows[key] = (label, row)
            self.body.addWidget(row)
        timer = QTimer(self)
        timer.timeout.connect(self.tick)
        timer.start(1000)
        self.tick()

    def tick(self):
        data, _ = self.stats.snapshot()
        for key, (label, row) in self.rows.items():
            value = data.get(key) or 0.0
            filled = int(round(value / 5))
            color = "#FF508C" if value >= 85 else "#FFC83C" if value >= 65 else "#00E6A0"
            row.setText(f"<span style='color:#78BEAA'>{label.upper():<10}</span> "
                        f"<span style='color:{color}'>{'▮' * filled}</span>"
                        f"<span style='color:#1F4A40'>{'▮' * (20 - filled)}</span>  {value:3.0f}%")

    def close_widget(self):
        self.stats.stop()
        super().close_widget()


class MusicWidget(HudWidget):
    def __init__(self):
        super().__init__("music", "Music", 300, 110)
        import media
        row = QHBoxLayout()
        for text, key in (("◀◀", "previous"), ("▶ ❚❚", "play_pause"), ("▶▶", "next"), ("Vol −", "volume_down"),
                          ("Vol +", "volume_up")):
            button = QPushButton(text)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: media.media_key(k, 3 if k.startswith("volume") else 1))
            row.addWidget(button)
        self.body.addLayout(row)


# ------------------------------------------------------------------ the manager
class WidgetManager:
    """Creates widgets, remembers where they are, and brings them back after a restart."""

    def __init__(self):
        self.widgets = []
        try:
            self.data = json.loads(SAVE_FILE.read_text("utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("open", [])

    def save(self):
        self.data["open"] = [{"kind": w.kind, "x": w.x(), "y": w.y()} for w in self.widgets]
        SAVE_FILE.parent.mkdir(parents=True, exist_ok=True)
        SAVE_FILE.write_text(json.dumps(self.data, indent=2), "utf-8")

    def restore(self):
        for item in list(self.data.get("open", [])):
            if item.get("kind") in TYPES:
                self.create(item["kind"], item.get("x"), item.get("y"), save=False)

    def create(self, kind, x=None, y=None, save=True):
        kind = kind.lower().strip()
        if kind not in TYPES:
            return False
        widget = {"claude": ClaudeWidget, "notion": lambda: NotionWidget(self), "clock": ClockWidget,
                  "system": SystemWidget, "music": MusicWidget}[kind]()
        if x is None or y is None:
            screen = QApplication.primaryScreen().availableGeometry()
            offset = 30 * len(self.widgets)
            x, y = screen.right() - widget.width() - 40 - offset, screen.top() + 40 + offset
        widget.move(int(x), int(y))
        widget.closed.connect(self._closed)
        widget.moved.connect(self.save)
        widget.show()
        self.widgets.append(widget)
        if save:
            self.save()
        return True

    def close(self, kind=None):
        for widget in list(self.widgets):
            if kind in (None, "all", widget.kind):
                widget.close_widget()

    def _closed(self, widget):
        if widget in self.widgets:
            self.widgets.remove(widget)
        self.save()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    manager = WidgetManager()
    for kind in (sys.argv[1:] or ["clock", "system", "notion", "claude", "music"]):
        manager.create(kind, save=False)
    sys.exit(app.exec())
