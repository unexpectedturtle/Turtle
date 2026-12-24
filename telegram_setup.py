"""telegram_setup.py - the window where you type the bot's token (hidden) and get the link code."""

from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

import guard
import proactive
import telegram_bot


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
        self.control = QCheckBox("My phone can control this laptop (apps, music, typing, camera, microphone)")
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
