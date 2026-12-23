"""Starts the whole program (windows drawn nowhere) and uses its buttons: tray, mascot, settings, hooks, quit."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import isolate  # noqa: E402  (keeps your real data safe; must come first)

import logging
import sys
import threading
import time
import types

import keyboard
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import brain
import config
import dashboard
import main
import mascot
import media
import memory
import pc
import settings
import settings_ui
import startup
import telegram_bot
import telegram_setup
import tools
import ui
import voice

registry, hotkeys, made, problems = [], [], {}, []
startup.enable, startup.disable = lambda: registry.append("on"), lambda: registry.append("off")
startup.is_enabled = lambda: False
keyboard.add_hotkey = lambda keys, action: hotkeys.append((keys, action))
telegram_bot.load_token = lambda: ""
brain.internet_available = lambda: True
media.spotify_playing = lambda: False
pc.power = lambda: (15, False)
voice.Voice = lambda name=None, rate=None: types.SimpleNamespace(speak=lambda text: made.setdefault("tested", []).append((name, rate, text)))
main.Assistant.run = lambda self: made.setdefault("ran", threading.Event()).set()         # no microphone, no models
threading.excepthook = lambda hook: problems.append(hook.exc_value)
sys.excepthook = lambda kind, value, trace: problems.append(value)


def keep(module, name):
    """Remember the windows the program makes."""
    real = getattr(module, name)

    class Kept(real):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            made[name] = self
    setattr(module, name, Kept)


for module, name in ((ui, "OrbWindow"), (ui, "TrayIcon"), (dashboard, "Dashboard"), (settings_ui, "SettingsWindow"),
                     (mascot, "Mascot"), (telegram_setup, "TelegramSetup"), (main, "Assistant")):
    keep(module, name)


def wait_for(done, seconds=5):
    end = time.time() + seconds
    while time.time() < end and not done():
        QApplication.processEvents()
        time.sleep(0.01)
    return done()


def use_everything():
    turtle, orb, tray, board = made["Assistant"], made["OrbWindow"], made["TrayIcon"], made["Dashboard"]
    window, pet, phone = made["SettingsWindow"], made["Mascot"], made["TelegramSetup"]
    assert wait_for(lambda: "ran" in made) and registry == ["on"]
    assert hotkeys[0][0] == config.HOTKEY and hotkeys[0][1] == turtle.hotkey_pressed

    # every way to say "listen"
    for signal in (orb.mic_clicked, tray.talk_requested, pet.talk_requested):
        turtle.wake_event.clear()
        signal.emit()
        assert turtle.wake_event.is_set(), signal
    tray.teach_requested.emit()
    assert turtle.teach_event.is_set()
    tray.pause_toggled.emit(True)
    assert turtle.paused
    tray.pause_toggled.emit(False)
    assert not turtle.paused
    for signal in (pet.command_requested, board.command):
        signal.emit("open notion")
        assert turtle.commands.get_nowait() == "open notion"

    # start with Windows: switching it off is remembered
    off = config.DATA_DIR / ".autostart_off"
    tray.startup_toggled.emit(False)
    assert registry[-1] == "off" and off.exists()
    tray.startup_toggled.emit(True)
    assert registry[-1] == "on" and not off.exists()
    # the tray and the Settings window always say the same about it
    tray.startup_toggled.emit(False)
    assert config.START_WITH_WINDOWS is False and settings.load()["START_WITH_WINDOWS"] is False
    tray.startup_toggled.emit(True)
    assert config.START_WITH_WINDOWS is True and settings.load()["START_WITH_WINDOWS"] is True
    tray.startup_action.setChecked(True)
    config.START_WITH_WINDOWS = False
    window.saved.emit({"START_WITH_WINDOWS": False})
    assert registry[-1] == "off" and off.exists() and not tray.startup_action.isChecked()
    config.START_WITH_WINDOWS = True
    window.saved.emit({"START_WITH_WINDOWS": True})
    assert registry[-1] == "on" and not off.exists() and tray.startup_action.isChecked()

    # what Turtle does reaches the windows
    turtle.reminders = tools.Reminders()
    turtle.bridge.state.emit("thinking")
    assert orb.state == "thinking"
    turtle.bridge.caption.emit("hello", "Hi!")
    turtle.bridge.level.emit(0.5), turtle.bridge.source.emit("instant"), turtle.bridge.status.emit("Ready")
    turtle.bridge.reminder.emit("stretch"), turtle.bridge.notify.emit("Turtle", "stretch")
    tools.UI_HOOKS["name"]("Alex")
    assert orb.user_name == "Alex"
    tools.UI_HOOKS["dashboard"](True)
    assert board.isVisible()
    tools.UI_HOOKS["dashboard"](False)
    assert not board.isVisible()
    tools.UI_HOOKS["mascot"](False)
    assert not pet.isVisible() and settings.load()["SHOW_MASCOT"] is False
    tools.UI_HOOKS["mascot"](True)
    assert pet.isVisible() and settings.load()["SHOW_MASCOT"] is True
    tools.UI_HOOKS["settings"]()
    assert window.isVisible()
    tools.UI_HOOKS["trick"]("dance"), tools.UI_HOOKS["report"]("Report", "All fine.")
    tools.UI_HOOKS["widget"]("clock", True), tools.UI_HOOKS["widget"]("clock", False)
    assert pet.low_battery() is True and pet.next_due() is None and pet.music() is False
    turtle.reminders.items = [{"text": "tea", "due": time.time() + 60}]
    assert pet.next_due()["text"] == "tea" and board.day.next_reminders()[0]["text"] == "tea"

    # settings that work straight away
    loads = []
    turtle.voice = types.SimpleNamespace(load=lambda name, rate: loads.append(rate), stop=lambda: loads.append("hush"), speaking=False,
                                         close=lambda: loads.append("closed"), render=lambda words: 1 / 0)
    turtle.detector = types.SimpleNamespace(threshold=0)
    window.saved.emit({"SPEAKING_RATE": 1.1, "WAKE_THRESHOLD": 0.9, "MIC_DEVICE": 1, "SHOW_MASCOT": True, "START_WITH_WINDOWS": True})
    assert wait_for(lambda: loads == [config.SPEAKING_RATE]) and turtle.detector.threshold == config.WAKE_THRESHOLD
    tools.UI_HOOKS["voice"]()
    orb.stop_clicked.emit()
    assert loads == [config.SPEAKING_RATE] * 2 + ["hush"]
    window.test_voice.emit("some-voice", 1.0)
    assert wait_for(lambda: made.get("tested")) and made["tested"][0][:2] == ("some-voice", 1.0)

    # Telegram that isn't set up: every way in answers, none crashes, and nothing is switched on
    telegram = tools.UI_HOOKS["telegram"]
    assert telegram("copy_on") == "Set up the Telegram bot first." and "setup" in telegram("start")
    assert wait_for(phone.isVisible)
    assert telegram("stop") == "The Telegram bot is off."
    for hook, arguments in (("phone_message", ["hi"]), ("phone_call", ["hi"]), ("phone_file", ["screenshot", ""]),
                            ("contact", [{"do": "contact_list"}]), ("contact", [{"do": "contact_send", "name": "Sam", "say": "hi"}]),
                            ("contact", [{"do": "contact_add", "name": "Sam"}]), ("contact", [{"do": "contact_remove", "name": "Sam"}])):
        assert isinstance(tools.UI_HOOKS[hook](*arguments), str), hook
    tools.UI_HOOKS["phone"]("Reminder: tea", True)
    health = tools.UI_HOOKS["selfcheck"]()
    assert health["mic"] is False and health["online"] is True and health["telegram"] == "off", health

    orb.log_clicked.emit()
    assert isolate.opened[-1][0] == "startfile"
    tray.quit_requested.emit()
    assert not turtle.running and "closed" in loads and not orb.isVisible()
    made["finished"] = True


def check():
    try:
        use_everything()
    except BaseException as error:                          # an error in here must fail the test, not hang it
        problems.append(error)
        import traceback
        traceback.print_exc()
        QApplication.instance().exit(1)


real_exec = QApplication.exec
QApplication.exec = lambda *args: (QTimer.singleShot(300, check), real_exec())[1]
memory.name = lambda: ""
sys.argv = ["main.py"]
lines = []
listening = logging.Handler()
listening.emit = lambda record: lines.append(record.getMessage())
logging.getLogger("turtle").addHandler(listening)
logging.getLogger("turtle").setLevel(logging.INFO)
code = main.run_gui()
assert made.get("finished") and not problems and code == 0, (code, problems)
# the log says on which day it started and that it was closed: without that, a crash and a normal exit look the same
assert time.strftime("%d %B %Y") in lines[0] and "starts" in lines[0], lines[0]
assert "You closed Turtle in the tray menu." in lines and lines[-1] == "Turtle is closed.", lines

# a second Turtle, started while one is running, stops by itself
import PySide6.QtCore as core  # noqa: E402

core.QLockFile = lambda path: types.SimpleNamespace(tryLock=lambda wait: False)
main_app = QApplication.instance()
import PySide6.QtWidgets as widgets  # noqa: E402

widgets.QApplication = lambda arguments: main_app
made.pop("Assistant")
assert main.run_gui() == 0 and "Assistant" not in made
print("start-up: ok", flush=True)
os._exit(0)                                                  # the pretend program leaves its own threads behind
