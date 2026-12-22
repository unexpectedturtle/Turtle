"""What the security review of 22 Dec found, so it stays fixed."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import tempfile
from pathlib import Path

import clicker
import files
import phone_files
import telegram_bot
import tools

home = Path(tempfile.mkdtemp())
files.places = lambda: [home]
for name in ("PasswordList.txt", "passwordmanager.csv", "SeedPhrase.txt", "recovery phrase.txt", "pins.txt", "mypin.txt", "seeds.txt",
             "wallets.pdf", "mnemonic.txt", "2FA codes.txt", "logins.csv", "pwd.txt", "Passwords/2025/list.txt"):
    path = home / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")
    assert not phone_files.sendable(path), name
for name in ("keyboard guide.pdf", "My CV.pdf", "Passport photo.jpg", "shopping list.txt"):
    (home / name).write_text("x")
    assert phone_files.sendable(home / name), name

for words in ("send me the news on telegram", "send me my to do list on telegram", "send me my battery level to my phone",
              "send me the weather to my phone", "send me my profile"):
    assert phone_files.parse(words) is None, words
assert phone_files.parse("Hey Turtle, send me a screenshot.") == ("screenshot", "")

telegram_bot.change(owner=1, phone_files=True, copy_all=True)
telegram_bot.Bot(tools.Reminders()).new_code()
assert not telegram_bot.settings()["phone_files"] and not telegram_bot.settings()["copy_all"]

for words in ("move to trash", "approve", "continue", "share", "donate", "place bid", "unsubscribe", "close without saving", "Don’t save"):
    assert clicker.risky(words), words
for words in ("press conference today", "tap water is it safe", "click bait meaning", "press on with the story"):
    assert clicker.parse(words) is None, words
for words in ("click play", "click the play button", "press pause", "click on the next tab"):
    assert clicker.parse(words), words

assert tools.parse_reminder("wake me up at 7 to go running")["text"] == "Wake up! Go running"
print("review fixes: ok")
