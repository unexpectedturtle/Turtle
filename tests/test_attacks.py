"""Things someone might try against the bot and file sending: forwarded orders, linked folders, errors that hold the token, damaged files."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import logging
import subprocess
import tempfile
import time
from pathlib import Path

import requests

import config
import files
import phone_files
import telegram_bot
import tools

TOKEN = "123456789:" + "A" * 35
sent, acted = [], []
bot = telegram_bot.Bot(tools.Reminders(), hear=lambda sound: "lock the laptop")
bot.send = lambda token, chat, words: sent.append(words)
bot.answer = lambda text: acted.append(text) or "ok"
telegram_bot.change(owner=1)
message = {"from": {"id": 1}, "chat": {"id": 1, "type": "private"}, "date": time.time(), "text": "lock the laptop"}
for key in ("forward_origin", "forward_date", "forward_from", "via_bot"):            # via_bot: another bot wrote it
    bot.handle(TOKEN, {**message, key: {"id": 2}})
    assert not acted and "I don't act on" in sent[-1], (key, acted, sent)
bot.handle(TOKEN, message)
assert acted == ["lock the laptop"]


# a network error names the whole address, token included: it must not reach a log
def offline(url, *args, **kwargs):
    raise requests.ConnectionError(f"Max retries exceeded with url: {url}")


class Catch(logging.Handler):
    lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


logging.getLogger("turtle").addHandler(Catch())
real_post, real_get, real_load = requests.post, requests.get, telegram_bot.load_token
requests.post = requests.get = offline
telegram_bot.load_token = lambda: TOKEN
bot._stop = object()
assert bot.connected() == "trouble"
bot._send_wanted(TOKEN, 1, "send_file", "nothing")
assert bot.listen(TOKEN, {"duration": 1, "file_size": 1, "file_id": "x"})[0] == ""
requests.post, requests.get, telegram_bot.load_token = real_post, real_get, real_load
telegram_bot.write_log(f"failed: https://api.telegram.org/bot{TOKEN}/getMe")
assert Catch.lines and TOKEN not in " ".join(Catch.lines) + (config.DATA_DIR / "telegram_log.txt").read_text("utf-8")

# a linked folder inside your documents must not open a door to what is behind it
root = Path(tempfile.mkdtemp())
(root / "Documents").mkdir()
(root / "passwords").mkdir()
(root / "passwords" / "bank.txt").write_text("x")
made = subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "Documents" / "stuff"), str(root / "passwords")], capture_output=True)
assert made.returncode == 0, made.stderr
files.places = lambda: [root / "Documents"]
for query in ("bank", "bank file", "..\\passwords\\bank", str(root / "passwords" / "bank.txt")):
    assert phone_files.find(query)[0] is None, query

# damaged data files never stop the everyday questions
for content in ("", "{", '[1,"a",null]', '{"owner":"x","contacts":5}', "null"):
    for name in ("telegram.json", "todo.json", "history.json", "habits.json", "reminders.json", "notes.json"):
        (config.DATA_DIR / name).write_text(content, encoding="utf-8")
    for words in ("what did i miss", "what are my reminders", "what's on my to-do list", "read my notes", "what do i usually do"):
        tools.run_actions(tools.quick_reply(words)[1], tools.Reminders())
    telegram_bot.settings(), bot.contacts()
print("attacks: ok")

# too many voice messages in a minute are refused before anything is downloaded
asked = []
bot.voices = []
bot.call = lambda token, method, **values: asked.append(method) or {}
for _ in range(11):
    problem = bot.listen(TOKEN, {"duration": 1, "file_size": 1, "file_id": "x"})[1]
assert "a lot of voice messages" in problem and len(asked) == 10, (problem, len(asked))

# a shortcut file and a file too big for Telegram stay on the laptop
note = root / "Documents" / "note.txt"
note.write_text("hello")
assert phone_files.sendable(note)
real_link, Path.is_symlink = Path.is_symlink, lambda self: True
assert not phone_files.sendable(note)
Path.is_symlink = real_link
phone_files.LIMIT = 4
assert not phone_files.sendable(note)
print("limits: ok")

# "my latest screenshot" / "my last download", and the picture maker (no real screen is read)
import pc

phone_files.LIMIT = 49 * 1024 * 1024
files.places = lambda: [root / "Documents"]
pc.screenshots_folder = lambda: root / "Documents"
assert phone_files.find("my latest screenshot")[0] is None
(root / "Documents" / "shot.png").write_bytes(b"x")
assert phone_files.find("my latest screenshot")[0].name == "shot.png"
files.newest_download = lambda: root / "passwords" / "bank.txt"
assert phone_files.find("my last download")[0] is None
assert phone_files.as_png(2, 2, bytes(16)).startswith(b"\x89PNG")

# a broken button press is an apology, never a crash
import clicker
import screen


def broken(handle, name):
    raise subprocess.TimeoutExpired("powershell", 30)


clicker.press, screen.window_in_front = broken, lambda: (1, "")
assert clicker.run({"do": "press", "target": "play"}).startswith("Sorry")
print("more paths: ok")

# the laptop and the bot saving at the same moment lose nothing
import threading

import extras
import habits
import missed

extras._notes_file().unlink(missing_ok=True)
missed.clear()
habits.clear()


def save(k):
    for i in range(5):
        extras.add_note(f"note {k} {i}")
        missed.note(f"reminder {k} {i}")
        habits.note([{"type": "news"}])


threads = [threading.Thread(target=save, args=(k,)) for k in range(4)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join()
counts = len(extras.notes()), len(missed.load()), len(habits.load())
assert counts == (20, 20, 20), counts
print("saving together: ok")

# at most five contacts
bot._stop, bot.notify = object(), lambda title, words: None
telegram_bot.change(owner=1, contacts={f"friend{i}": {"id": i + 2, "name": f"friend{i}"} for i in range(5)})
assert "enough contacts" in bot.add_contact("Zed")

# the second lock on dangerous buttons, inside Windows: the real name of the button found is checked too
import os

assert "-match $env:TURTLE_RISKY) { 'risky'; exit }" in clicker.SCRIPT
for label, expected in (("Move to Trash", "True"), ("Don\u2019t save", "True"), ("Play", "False")):
    got = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                          "$env:TURTLE_NAME.Replace([string][char]0x2019, \"'\") -match $env:TURTLE_RISKY"], capture_output=True, text=True,
                         env={**os.environ, "TURTLE_NAME": label, "TURTLE_RISKY": rf"\b(?:{clicker.RISKY.pattern})\b"}).stdout.strip()
    assert got == expected, (label, got)
print("contact limit and buttons: ok")
