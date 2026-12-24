"""
settings_ui.py - Turtle's Settings window, in the same blue glass style as the widgets.

Open it with the gear button on Turtle's window, the tray menu ("Settings..."), or say
"Hey Turtle, open your settings". Changes are saved to data/settings.json when you press Save
and most of them work straight away (no restart).
"""

import json
import re
import subprocess
import urllib.request

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSlider, QVBoxLayout, QWidget)

import config
import media
import memory
import settings
import store
from widgets import HudWidget

EXTRA_STYLE = """
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QLabel#section { color: #3CBEFF; font-size: 8pt; font-weight: 600; letter-spacing: 2px; padding-top: 10px; }
QLabel#hint { color: #87B2CD; font-size: 8.5pt; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid rgba(0,170,255,140); border-radius: 4px;
                       background: rgba(4,26,44,190); }
QCheckBox::indicator:checked { background: #3CBEFF; }
QComboBox { background: rgba(4,26,44,190); border: 1px solid rgba(0,170,255,110); border-radius: 6px; padding: 5px 8px; }
QComboBox QAbstractItemView { background: #061A2C; border: 1px solid #3CBEFF; selection-background-color: #0078C8; }
QSlider::groove:horizontal { height: 4px; background: rgba(0,170,255,60); border-radius: 2px; }
QSlider::sub-page:horizontal { background: #3CBEFF; border-radius: 2px; }
QSlider::handle:horizontal { background: #E4F2FC; border: 2px solid #3CBEFF; width: 12px; margin: -6px 0; border-radius: 8px; }
QPushButton#primary { background: #0078C8; border-color: #3CBEFF; font-weight: 600; }
QPushButton#primary:hover { background: #0096F0; }
"""
SCROLL_STYLE = """
QScrollBar:vertical { background: #0A2236; width: 8px; border: none; border-radius: 4px; }
QScrollBar::handle:vertical { background: #1E6FA8; min-height: 30px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
"""


# what to say when something you typed can't be saved
WRONG = {"BLOCKED_SITES": "Write websites like this: tiktok.com, reddit.com",
         "BLOCKED_APPS": "Write the app names with commas between them, without other signs.",
         "WEATHER_CITY": "That doesn't look like the name of a city."}


def plain_site(text: str) -> str:
    """The address the way it is saved: 'https://www.TikTok.com/@me' -> 'tiktok.com', 'YouTube' -> 'youtube.com'."""
    text = re.sub(r"^[a-z]+://", "", text.strip().lower())
    text = re.split(r"[/?#:]", text)[0].removeprefix("*.").removeprefix("www.").strip(". ")
    return media.site_of(text) or text


class Slider(QSlider):
    """A slider the mouse wheel can't move, so scrolling the page never changes a setting by accident."""

    def wheelEvent(self, event):
        event.ignore()                   # pass the wheel on to the page, which scrolls


class Combo(QComboBox):
    """A drop-down list the mouse wheel can't change."""

    def wheelEvent(self, event):
        event.ignore()


def installed_voices():
    import voice
    return voice.installed_voices()


def installed_ollama_models():
    try:
        with urllib.request.urlopen(f"{config.OLLAMA_URL}/api/tags", timeout=1.5) as reply:
            return sorted(m["name"] for m in json.load(reply).get("models", []) if not m.get("remote_host") and not settings.ONLINE_MODEL.search(m["name"]))
    except Exception:
        return [config.OLLAMA_MODEL]


class SettingsWindow(HudWidget):
    saved = Signal(dict)                 # the settings that were saved (main.py applies them live)
    test_voice = Signal(str, float)      # voice name, speaking rate
    teach_requested = Signal()
    widget_requested = Signal(str)
    name_changed = Signal(str)
    models = None                        # the offline AIs on this laptop, once asked

    def __init__(self):
        super().__init__("settings", "Settings", 520, 660)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setStyleSheet(self.styleSheet() + EXTRA_STYLE)
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setStyleSheet("background: transparent;")
        scroll.verticalScrollBar().setStyleSheet(SCROLL_STYLE)     # it ignores the window's own style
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
        self.scroll.setWidget(inner)          # throws away the old page; done first, so the new one gets the window's style
        self._build()
        self.form.addStretch()
        self.shown, self.shown_name = self.values(), self.name.text().strip()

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
        for position, (i, name) in enumerate(devices, start=1):
            if name == config.MIC_NAME if config.MIC_NAME else i == config.MIC_DEVICE:
                box.setCurrentIndex(position)
        row.addWidget(box, 1)
        self.fields["MIC_DEVICE"] = lambda: None if box.currentIndex() == 0 else devices[box.currentIndex() - 1][0]
        self.fields["MIC_NAME"] = lambda: "" if box.currentIndex() == 0 else devices[box.currentIndex() - 1][1]
        self.form.addLayout(row)
        self.hint(f"Microphone changes apply after you restart {config.NAME}.")

    def list_field(self, key, text, placeholder, tidy=str.strip):
        """A line where you type a comma-separated list."""
        row = QHBoxLayout()
        label = QLabel(text)
        label.setMinimumWidth(190)
        row.addWidget(label)
        edit = QLineEdit(", ".join(getattr(config, key)))
        edit.setPlaceholderText(placeholder)
        row.addWidget(edit, 1)
        self.fields[key] = lambda: [tidy(x) for x in edit.text().split(",") if x.strip()]
        self.form.addLayout(row)

    def _build(self):
        self.section("You")
        row = QHBoxLayout()
        row.addWidget(QLabel("Your name"))
        self.name = QLineEdit(memory.name())
        self.name.setPlaceholderText(f"What should {config.NAME} call you?")
        self.name.setMaxLength(40)
        row.addWidget(self.name, 1)
        self.form.addLayout(row)
        self.check("GREET_ON_WAKE", f"Say hello every time I wake {config.NAME} up")
        self.check("KEEP_TALKS", "Remember all our conversations (saved only on this laptop)")
        self.check("READ_MESSAGES", "Read my new messages aloud when I ask (WhatsApp and others, from Windows' notifications)")
        forget = QPushButton(f"Forget everything {config.NAME} remembers about me")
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

        self.section(f"{config.NAME}'s voice")
        voices = installed_voices()
        row, box = self.combo("PIPER_VOICE", "Voice", voices, config.PIPER_VOICE)
        test = QPushButton("Test")
        test.clicked.connect(lambda: self.test_voice.emit(box.currentText(), self.fields["SPEAKING_RATE"]()))
        row.addWidget(test)
        self.slider("SPEAKING_RATE", "Speaking speed", 0.7, 1.4, 0.05, lambda v: f"{v:.2f}x",
                    convert=lambda v: round(1 / v, 3), show=lambda rate: 1 / rate)

        self.slider("VOICE_EXPRESSION", "Expression (not for kokoro voices)", 0.0, 1.0, 0.05,
                    lambda v: "natural" if abs(v - 0.5) < 0.01 else f"{v:.2f}")
        self.slider("SPEAKING_VOLUME", "Volume", 0.1, 1.0, 0.05, lambda v: f"{v * 100:.0f}%")

        self.section("Listening")
        self.check("INTERRUPT_BY_VOICE", f"Say \"Hey {config.NAME}\" to stop me while I'm talking")
        self.mic_row()
        self.combo("WHISPER_MODEL", "Hearing", list(settings.SCHEMA["WHISPER_MODEL"][1]), config.WHISPER_MODEL)
        self.hint("small.en understands you best; base.en answers about a second sooner. Used from the next start.")
        self.check("ONLY_MY_VOICE", f"Only answer to my voice (after \"Teach {config.NAME} my voice\")")
        self.slider("VOICE_MATCH", "Voice strictness", 0.30, 0.80, 0.01, lambda v: f"{v:.2f}")
        self.hint("Higher = stricter (fewer strangers get through, but it may miss you).")
        teach = QPushButton(f"Teach {config.NAME} my voice...")
        teach.clicked.connect(self.teach_requested)
        self.form.addWidget(teach)
        self.slider("WAKE_THRESHOLD", f"\"Hey {config.NAME}\" sensitivity", 0.50, 0.99, 0.01,
                    lambda v: f"{v:.2f}")
        self.hint(f"Lower wakes {config.NAME} more easily; higher means fewer false wake-ups.")
        self.check("VERIFY_WAKE_WORD", "Double-check every wake-up with speech recognition")
        self.slider("FOLLOW_UP_SECONDS", "Wait for my next question", 3, 20, 1, lambda v: f"{v:.0f} s",
                    convert=float)
        self.slider("MAX_FOLLOW_UPS", "Follow-ups per wake-up", 0, 12, 1, lambda v: f"{v:.0f}",
                    convert=int)
        self.check("FOLLOW_UPS_NEED_NAME", f"Follow-ups must say \"{config.NAME}\" until it knows my voice")

        self.section("Brain")
        self.combo("CLAUDE_MODEL", "Claude model", list(settings.SCHEMA["CLAUDE_MODEL"][1]), config.CLAUDE_MODEL)
        if self.models is None:                       # asked once: it can take a second when Ollama is off
            self.models = installed_ollama_models()
        models = list(self.models)
        if config.OLLAMA_MODEL not in models:
            models.append(config.OLLAMA_MODEL)
        self.combo("OLLAMA_MODEL", "Offline model (Ollama)", models, config.OLLAMA_MODEL)
        self.hint("Claude is used when you're logged in to Claude Code and online; "
                  "otherwise the offline model answers.")

        self.section("Security")
        self.list_field("BLOCKED_APPS", f"Apps {config.NAME} must never open", "e.g. Steam, Discord")
        self.list_field("BLOCKED_SITES", f"Websites {config.NAME} must never open", "e.g. tiktok.com", plain_site)
        self.hint("Command Prompt, PowerShell, Registry Editor and other system tools are always blocked.")

        self.section("Privacy")
        clear = QPushButton(f"Clear {config.NAME}'s log")
        clear.clicked.connect(self.clear_log)
        self.form.addWidget(clear)

        self.section("Mascot")
        self.check("SHOW_MASCOT", "Show the little turtle on my desktop")
        self.check("MASCOT_WALKS", "Let it walk around the screen")

        self.section("Windows")
        self.check("START_WITH_WINDOWS", f"Start {config.NAME} when I log in to Windows")

        self.section("Desktop widgets")
        row = QHBoxLayout()
        for kind in ("claude", "notion", "clock", "system", "music", "todo"):
            button = QPushButton("To-do" if kind == "todo" else kind.title())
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
            # Only what you changed on this page: your voice may have changed other things while it was open.
            changed = {k: v for k, v in self.values().items() if v != self.shown[k]}
            settings.save(changed)                    # only what you changed, so config.py defaults still apply to the rest
        except ValueError as error:
            self.status.setText(f"Couldn't save. {WRONG.get(str(error), 'One of the values is not allowed.')}")
            return
        except OSError:
            self.status.setText("Your changes couldn't be saved. Is the disk full, or the file open in another program?")
            return
        name = self.name.text().strip()
        renamed, trouble = name != self.shown_name, ""
        if renamed:
            try:
                self.name_changed.emit(memory.set_name(name) if name else (memory.forget_name() or ""))
            except OSError:                          # the rest is saved already: use it, and try the name again with the next Save
                name, trouble = self.shown_name, " But your name couldn't be changed now. Please press Save again in a moment."
        for key, value in changed.items():
            setattr(config, key, value)
        self.shown, self.shown_name = self.values(), name
        self.saved.emit(changed)
        self.status.setText("Saved." + (trouble or ("" if changed or renamed else " (nothing changed)")))

    def clear_log(self):
        try:
            config.LOG_FILE.write_text("", "utf-8")
            for older in config.LOG_FILE.parent.glob(config.LOG_FILE.name + ".*"):       # turtle.log.1, turtle.log.2
                older.unlink()
            (config.DATA_DIR / "telegram_log.txt").unlink(missing_ok=True)               # every message from the phone
            self.status.setText("The log has been cleared.")
        except OSError:
            self.status.setText(f"Couldn't clear the log (it's in use). Try again after quitting {config.NAME}.")

    def reset_defaults(self):
        try:
            settings.reset()
        except OSError:
            self.status.setText("Your settings file is in use. Please try again in a moment.")
            return
        changed = {k: v for k, v in settings.DEFAULTS.items() if getattr(config, k) != v and k not in settings.KEPT}
        for key, value in changed.items():
            setattr(config, key, value)
        self.saved.emit(changed)                  # apply them now, like Save does
        self._fill()
        self.status.setText("Defaults restored. What you blocked, and whether I save our talks, stay as they were.")

    def forget(self):
        done = memory.forget_all()
        if memory.name() or store.locked(memory.FILE):          # (reading the name shows whether it can be read) the file is in use: your name is still there, so don't act as if it were gone
            self.status.setText("Not everything could be forgotten: a file is in use. Please try again in a moment.")
            return
        self.name.clear()
        self.shown_name = ""
        self.name_changed.emit("")
        self.status.setText(f"Okay, {config.NAME} has forgotten what it knew about you. {memory.STAYS}" if done else
                            "The old talks are in use. Please try again in a moment.")

    def open(self):
        if not self.isVisible():
            self._fill()                              # things may have changed by voice since last time
            self.status.setText("")
            screen = self.screen().availableGeometry()
            self.move(screen.center().x() - self.width() // 2, screen.center().y() - self.height() // 2)
        self.show()
        self.raise_()
        self.activateWindow()

    def close_widget(self):
        self.hide()                      # the Settings window isn't deleted, just hidden
