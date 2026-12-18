"""
settings_ui.py - Turtle's Settings window, in the same green glass style as the widgets.

Open it with the gear button on Turtle's window, the tray menu ("Settings..."), or say
"Hey Turtle, open your settings". Changes are saved to data/settings.json when you press Save
and most of them work straight away (no restart).
"""

import json
import subprocess
import urllib.request

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSlider, QVBoxLayout, QWidget)

import config
import memory
import settings
from widgets import HudWidget

EXTRA_STYLE = """
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QLabel#section { color: #00E6A0; font-size: 8pt; font-weight: 600; letter-spacing: 2px; padding-top: 10px; }
QLabel#hint { color: #78BEAA; font-size: 8.5pt; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid rgba(0,230,160,140); border-radius: 4px;
                       background: rgba(0,40,32,190); }
QCheckBox::indicator:checked { background: #00E6A0; }
QComboBox { background: rgba(0,40,32,190); border: 1px solid rgba(0,230,160,110); border-radius: 6px; padding: 5px 8px; }
QComboBox QAbstractItemView { background: #04221C; border: 1px solid #00E6A0; selection-background-color: #00A878; }
QSlider::groove:horizontal { height: 4px; background: rgba(0,230,160,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #00E6A0; border-radius: 2px; }
QSlider::handle:horizontal { background: #E1FFF5; border: 2px solid #00E6A0; width: 12px; margin: -6px 0; border-radius: 8px; }
QPushButton#primary { background: #00A878; border-color: #00E6A0; font-weight: 600; }
QPushButton#primary:hover { background: #00C890; }
QScrollBar:vertical { background: transparent; width: 8px; }
QScrollBar::handle:vertical { background: rgba(0,230,160,90); border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


class Slider(QSlider):
    """A slider the mouse wheel can't move, so scrolling the page never changes a setting by accident."""

    def wheelEvent(self, event):
        event.ignore()                   # pass the wheel on to the page, which scrolls


class Combo(QComboBox):
    """A drop-down list the mouse wheel can't change."""

    def wheelEvent(self, event):
        event.ignore()


def installed_voices():
    return sorted(p.stem for p in config.PIPER_DIR.glob("*.onnx"))


def installed_ollama_models():
    try:
        with urllib.request.urlopen(f"{config.OLLAMA_URL}/api/tags", timeout=1.5) as reply:
            return sorted(m["name"] for m in json.load(reply).get("models", []))
    except Exception:
        return [config.OLLAMA_MODEL]


class SettingsWindow(HudWidget):
    saved = Signal(dict)                 # the settings that were saved (main.py applies them live)
    test_voice = Signal(str, float)      # voice name, speaking rate
    teach_requested = Signal()
    widget_requested = Signal(str)
    name_changed = Signal(str)

    def __init__(self):
        super().__init__("settings", "Settings", 520, 660)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(self.styleSheet() + EXTRA_STYLE)
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setStyleSheet("background: transparent;")
        self.body.addWidget(scroll)
        self._fill()
        bottom = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("hint")
        bottom.addWidget(self.status, 1)
        reset = QPushButton("Reset to defaults")
        reset.clicked.connect(self.reset_defaults)
        bottom.addWidget(reset)
        save = QPushButton("Save")
        save.setObjectName("primary")
        save.clicked.connect(self.save)
        bottom.addWidget(save)
        self.body.addLayout(bottom)

    def _fill(self):
        """(Re)build the page from the current settings."""
        self.fields = {}
        inner = QWidget()
        self.form = QVBoxLayout(inner)
        self.form.setContentsMargins(0, 0, 8, 0)
        self.form.setSpacing(8)
        inner.setObjectName("inner")
        inner.setStyleSheet("#inner { background: transparent; }")
        self._build()
        self.form.addStretch()
        self.scroll.setWidget(inner)          # also throws away the old page

    # ------------------------------------------------------------ building the page
    def section(self, text):
        label = QLabel(text.upper())
        label.setObjectName("section")
        self.form.addWidget(label)

    def hint(self, text):
        label = QLabel(text)
        label.setObjectName("hint")
        label.setWordWrap(True)
        self.form.addWidget(label)

    def check(self, key, text):
        box = QCheckBox(text)
        box.setChecked(bool(getattr(config, key)))
        self.fields[key] = lambda b=box: b.isChecked()
        self.form.addWidget(box)
        return box

    def slider(self, key, text, low, high, step, fmt, convert=None, show=None):
        """A slider for a number. `show(value)` turns the stored number into what the slider shows."""
        row = QHBoxLayout()
        label = QLabel(text)
        label.setMinimumWidth(190)
        row.addWidget(label)
        bar = Slider(Qt.Horizontal)
        bar.setRange(int(round(low / step)), int(round(high / step)))
        current = getattr(config, key)
        bar.setValue(int(round((show(current) if show else current) / step)))
        row.addWidget(bar, 1)
        value = QLabel()
        value.setMinimumWidth(46)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(value)
        bar.valueChanged.connect(lambda v: value.setText(fmt(v * step)))
        value.setText(fmt(bar.value() * step))
        self.fields[key] = lambda: (convert(bar.value() * step) if convert else bar.value() * step)
        self.form.addLayout(row)
        return bar

    def combo(self, key, text, options, current):
        row = QHBoxLayout()
        label = QLabel(text)
        label.setMinimumWidth(190)
        row.addWidget(label)
        box = Combo()
        box.addItems(options)
        if current in options:
            box.setCurrentText(current)
        row.addWidget(box, 1)
        self.fields[key] = lambda: box.currentText()
        self.form.addLayout(row)
        return row, box

    def mic_row(self):
        """Choose the microphone (applies after restarting Turtle)."""
        try:
            import sounddevice as sd
            devices = [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                       if d["max_input_channels"] > 0 and d["hostapi"] == sd.default.hostapi]
        except Exception:
            devices = []
        names = ["Windows default"] + [f"{i}: {name[:40]}" for i, name in devices]
        row = QHBoxLayout()
        label = QLabel("Microphone")
        label.setMinimumWidth(190)
        row.addWidget(label)
        box = Combo()
        box.addItems(names)
        current = config.MIC_DEVICE
        for position, (i, _) in enumerate(devices, start=1):
            if i == current:
                box.setCurrentIndex(position)
        row.addWidget(box, 1)
        self.fields["MIC_DEVICE"] = lambda: None if box.currentIndex() == 0 else devices[box.currentIndex() - 1][0]
        self.form.addLayout(row)
        self.hint("Microphone changes apply after you restart Turtle.")

    def list_field(self, key, text, placeholder):
        """A line where you type a comma-separated list."""
        row = QHBoxLayout()
        label = QLabel(text)
        label.setMinimumWidth(190)
        row.addWidget(label)
        edit = QLineEdit(", ".join(getattr(config, key)))
        edit.setPlaceholderText(placeholder)
        row.addWidget(edit, 1)
        self.fields[key] = lambda: [x.strip() for x in edit.text().split(",") if x.strip()]
        self.form.addLayout(row)

    def _build(self):
        self.section("You")
        row = QHBoxLayout()
        row.addWidget(QLabel("Your name"))
        self.name = QLineEdit(memory.name())
        self.name.setPlaceholderText("What should Turtle call you?")
        self.name.setMaxLength(40)
        row.addWidget(self.name, 1)
        self.form.addLayout(row)
        self.check("GREET_ON_WAKE", "Say hello every time I wake Turtle up")
        forget = QPushButton("Forget everything Turtle remembers about me")
        forget.clicked.connect(self.forget)
        self.form.addWidget(forget)

        row = QHBoxLayout()
        row.addWidget(QLabel("Your city (for weather)"))
        city = QLineEdit(config.WEATHER_CITY)
        city.setPlaceholderText("e.g. London - leave empty for no weather")
        city.setMaxLength(60)
        row.addWidget(city, 1)
        self.form.addLayout(row)
        self.fields["WEATHER_CITY"] = lambda: city.text().strip()

        self.section("Turtle's voice")
        voices = installed_voices()
        row, box = self.combo("PIPER_VOICE", "Voice", voices, config.PIPER_VOICE)
        test = QPushButton("Test")
        test.clicked.connect(lambda: self.test_voice.emit(box.currentText(), self.fields["SPEAKING_RATE"]()))
        row.addWidget(test)
        self.slider("SPEAKING_RATE", "Speaking speed", 0.7, 1.4, 0.05, lambda v: f"{v:.2f}x",
                    convert=lambda v: round(1 / v, 3), show=lambda rate: 1 / rate)

        self.slider("SPEAKING_VOLUME", "Volume", 0.1, 1.0, 0.05, lambda v: f"{v * 100:.0f}%")

        self.section("Listening")
        self.check("INTERRUPT_BY_VOICE", "Say \"Hey Turtle\" to stop me while I'm talking")
        self.mic_row()
        self.check("ONLY_MY_VOICE", "Only answer to my voice (after \"Teach Turtle my voice\")")
        self.slider("VOICE_MATCH", "Voice strictness", 0.30, 0.80, 0.01, lambda v: f"{v:.2f}")
        self.hint("Higher = stricter (fewer strangers get through, but it may miss you).")
        teach = QPushButton("Teach Turtle my voice...")
        teach.clicked.connect(self.teach_requested)
        self.form.addWidget(teach)
        self.slider("WAKE_THRESHOLD", "\"Hey Turtle\" sensitivity", 0.50, 0.99, 0.01,
                    lambda v: f"{v:.2f}")
        self.hint("Lower wakes Turtle more easily; higher means fewer false wake-ups.")
        self.check("VERIFY_WAKE_WORD", "Double-check every wake-up with speech recognition")
        self.slider("FOLLOW_UP_SECONDS", "Wait for my next question", 3, 20, 1, lambda v: f"{v:.0f} s",
                    convert=float)
        self.slider("MAX_FOLLOW_UPS", "Follow-ups per wake-up", 0, 12, 1, lambda v: f"{v:.0f}",
                    convert=int)
        self.check("FOLLOW_UPS_NEED_NAME", "Follow-ups must say \"Turtle\" until it knows my voice")

        self.section("Brain")
        self.combo("CLAUDE_MODEL", "Claude model", list(settings.SCHEMA["CLAUDE_MODEL"][1]), config.CLAUDE_MODEL)
        models = installed_ollama_models()
        if config.OLLAMA_MODEL not in models:
            models.append(config.OLLAMA_MODEL)
        self.combo("OLLAMA_MODEL", "Offline model (Ollama)", models, config.OLLAMA_MODEL)
        self.hint("Claude is used when you're logged in to Claude Code and online; "
                  "otherwise the offline model answers.")

        self.section("Security")
        self.list_field("BLOCKED_APPS", "Apps Turtle must never open", "e.g. Steam, Discord")
        self.list_field("BLOCKED_SITES", "Websites Turtle must never open", "e.g. tiktok.com")
        self.hint("Command Prompt, PowerShell, Registry Editor and other system tools are always blocked.")

        self.section("Privacy")
        clear = QPushButton("Clear Turtle's log")
        clear.clicked.connect(self.clear_log)
        self.form.addWidget(clear)

        self.section("Mascot")
        self.check("SHOW_MASCOT", "Show the little turtle on my desktop")

        self.section("Windows")
        self.check("START_WITH_WINDOWS", "Start Turtle when I log in to Windows")

        self.section("Desktop widgets")
        row = QHBoxLayout()
        for kind in ("claude", "notion", "clock", "system", "music"):
            button = QPushButton(kind.title())
            button.clicked.connect(lambda _=False, k=kind: self.widget_requested.emit(k))
            row.addWidget(button)
        self.form.addLayout(row)

        self.section("More")
        row = QHBoxLayout()
        # Always open these in Notepad: double-clicking a .py file could RUN it instead of showing it.
        for text, path in (("Open the log", config.LOG_FILE), ("Edit config.py (advanced)", config.PROJECT_DIR / "config.py")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, p=path: subprocess.Popen(["notepad", str(p)]))
            row.addWidget(button)
        self.form.addLayout(row)

    # ------------------------------------------------------------ buttons
    def values(self) -> dict:
        return {key: getter() for key, getter in self.fields.items()}

    def save(self):
        try:
            changed = {k: v for k, v in self.values().items() if v != getattr(config, k)}
            settings.save(changed)                    # only what you changed, so config.py defaults still apply to the rest
        except ValueError as error:
            self.status.setText(f"Couldn't save: {error}")
            return
        name = self.name.text().strip()
        if name != memory.name():
            self.name_changed.emit(memory.set_name(name) if name else (memory.forget_name() or ""))
        for key, value in changed.items():
            setattr(config, key, value)
        self.saved.emit(changed)
        self.status.setText("Saved." + ("" if changed or name else " (nothing changed)"))

    def clear_log(self):
        try:
            config.LOG_FILE.write_text("", "utf-8")
            self.status.setText("The log has been cleared.")
        except OSError:
            self.status.setText("Couldn't clear the log (it's in use). Try again after quitting Turtle.")

    def reset_defaults(self):
        settings.reset()
        changed = {k: v for k, v in settings.DEFAULTS.items() if getattr(config, k) != v}
        for key, value in changed.items():
            setattr(config, key, value)
        self.saved.emit(changed)                  # apply them now, like Save does
        self._fill()
        self.status.setText("Defaults restored.")

    def forget(self):
        memory.forget_all()
        self.name.clear()
        self.name_changed.emit("")
        self.status.setText("Okay, Turtle has forgotten everything about you.")

    def open(self):
        if not self.isVisible():
            screen = self.screen().availableGeometry()
            self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()

    def close_widget(self):
        self.hide()                      # the Settings window isn't deleted, just hidden
