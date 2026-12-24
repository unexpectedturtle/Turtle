"""telegram_setup.py - the window where you type the bot's token (hidden) and get the link code."""

import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSystemTrayIcon,
                               QVBoxLayout)

import guard
import proactive
import telegram_bot


class PopUp(QObject):
    """Tells whoever sits at the laptop that the phone switches the camera or the microphone on, and says whether that worked.
    Windows' own message can be hidden ("do not disturb"), so a small red window of Turtle's stays on top until the bot calls
    over(). Called from the bot's threads, never from the window's own."""
    asked, ended = Signal(str, str, float, object), Signal(str)
    LONGEST = 25                                    # the camera's own time limit on top of the recording: after that nothing can be on

    def __init__(self, tray, patience=3.0):
        super().__init__()
        self.tray, self.patience = tray, patience
        self.on = {}                                # what is on now: {the words: until when at the latest}
        self.label = QLabel(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.label.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label.setStyleSheet("background: #B3261E; color: white; padding: 10px 16px; font-size: 14px; font-weight: 600;")
        self.tick = QTimer(self, interval=1000)
        self.tick.timeout.connect(self._draw)
        self.asked.connect(self._show, Qt.QueuedConnection)
        self.ended.connect(self._end, Qt.QueuedConnection)

    def _draw(self):
        self.on = {words: until for words, until in self.on.items() if until > time.monotonic()}
        screen = QGuiApplication.primaryScreen()
        if not self.on or not screen:
            self.tick.stop()
            self.label.hide()
            return
        self.label.setText("\n".join(f"\u25cf {words}" for words in self.on))
        self.label.adjustSize()
        place = screen.availableGeometry()
        self.label.move(place.center().x() - self.label.width() // 2, place.top() + 12)
        self.label.show()
        self.label.raise_()
        self.tick.start()

    def _show(self, title, words, seconds, answer):
        if answer["late"]:                          # the bot gave up waiting and records nothing, but a photo it takes anyway
            if "photo" in words and self.tray.supportsMessages():
                self.tray.showMessage(title, words, QSystemTrayIcon.Information, 8000)
            return
        self.on[words] = time.monotonic() + seconds + self.LONGEST
        self._draw()
        if self.label.isVisible():
            answer["seen"].set()
        if QSystemTrayIcon.isSystemTrayAvailable() and self.tray.supportsMessages() and self.tray.isVisible():
            self.tray.showMessage(title, words, QSystemTrayIcon.Information, 8000)

    def _end(self, words):
        self.on.pop(words, None)
        self._draw()

    def __call__(self, title, words, seconds=5.0) -> bool:
        answer = {"seen": threading.Event(), "late": False}
        self.asked.emit(title, words, float(seconds), answer)
        if answer["seen"].wait(self.patience):
            return True
        answer["late"] = True                       # the window thread hangs, or there is no screen
        self.ended.emit(words)
        return False

    def over(self, words):
        """The recording with these words has ended."""
        self.ended.emit(words)


class TelegramSetup(QDialog):
    def __init__(self, bot):
        super().__init__()
        self.bot = bot                                  # a function: the bot exists once Turtle has loaded
        self.setWindowTitle("Telegram bot")
        self.resize(460, 260)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("1. In Telegram, open @BotFather and send /newbot.\n"
                                "2. Paste the token it gives you here. Windows keeps it for you.\n"
                                "3. Send the code shown below to your new bot."))
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.Password)
        layout.addWidget(self.token)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.files = QCheckBox("My phone can ask for files and pictures of the screen")
        self.files.clicked.connect(lambda on: telegram_bot.change(phone_files=bool(on)))
        layout.addWidget(self.files)
        self.control = QCheckBox("My phone can control this laptop (apps, music, typing, camera, microphone, new messages)")
        self.control.clicked.connect(lambda on: (telegram_bot.change(phone_control=bool(on), **({"phone_files": True} if on else {})), self.refresh()))
        layout.addWidget(self.control)
        self.nudges = QCheckBox("Nudge me about tasks that have waited 3 days")
        self.nudges.clicked.connect(lambda on: proactive.switch(bool(on)))
        layout.addWidget(self.nudges)
        self.guard = QCheckBox()
        self.guard.clicked.connect(lambda on: guard.change(on=bool(on)))
        layout.addWidget(self.guard)
        row = QHBoxLayout()
        for label, job in (("Save and link", self.link), ("Remove the bot", self.remove), ("Close", self.close)):
            button = QPushButton(label)
            button.clicked.connect(job)
            row.addWidget(button)
        layout.addLayout(row)

    def open(self):
        self.token.clear()
        self.token.setPlaceholderText("A token is saved. Leave empty to keep it." if telegram_bot.load_token()
                                      else "Token from @BotFather")
        self.status.setText("")
        self.refresh()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def refresh(self):
        self.files.setChecked(bool(telegram_bot.settings().get("phone_files")))
        self.control.setChecked(telegram_bot.settings().get("phone_control") is True)
        self.guard.setText(f"Guard: message me and lock the laptop when someone touches it after {guard.saved()['minutes']:g} minutes without use")
        self.guard.setChecked(guard.saved()["on"])
        self.nudges.setChecked(not proactive._state().get("off"))

    def link(self):
        bot = self.bot()
        if not bot:
            return self.status.setText("Turtle is still starting. Try again in a moment.")
        typed = self.token.text().strip()
        self.token.clear()
        if typed and not telegram_bot.TOKEN.fullmatch(typed):
            return self.status.setText("That doesn't look like a bot token. Copy the whole line from @BotFather.")
        if typed and not telegram_bot.save_token(typed):
            return self.status.setText("Windows couldn't save the token.")
        if not telegram_bot.load_token():
            return self.status.setText("Paste the token first.")
        code = bot.new_code()
        bot.start()
        self.refresh()                                  # a new phone starts without file permission
        self.status.setText(f"Now send this code to your bot within 10 minutes:   {code}")

    def remove(self):
        bot = self.bot()
        if bot:
            bot.stop(for_good=True)
        telegram_bot.delete_token()
        telegram_bot.change(owner=None, enabled=False, phone_files=False, phone_control=False, copy_all=False)
        self.refresh()
        self.status.setText("Removed. The token is deleted from this laptop.")
