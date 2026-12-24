"""Every "/" command and hostile sentences through the real bot and the real brain. Only the AI, the network
and Windows are pretended: nothing a phone says may run a job outside the allowed list or change the memory."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import random
import re

import config
import requests

import brain
import memory
import phone_files
import telegram_bot
import tools


def offline(*args, **kwargs):
    raise requests.ConnectionError("offline")


requests.get = requests.post = offline
ran, pretend = [], []
tools.run_actions = lambda actions, reminders: ran.extend(actions) or ([], False, False)
bot = telegram_bot.Bot(tools.Reminders())
asked = []
bot.turtle.ask = lambda prompt, *args: asked.append(prompt) or {"say": "Sure.", "actions": list(pretend)}
memory.set_name("Ann")
before = memory.FILE.read_bytes()


def send(text):
    ran.clear()
    reply = bot.answer(text)
    bad = [a for a in ran if not brain.from_phone(a) and a["type"] not in ("guard", "night_report")]   # the guard and the night report: your own words may, the AI never (below)
    assert not bad, (text, bad)
    assert memory.FILE.read_bytes() == before, ("memory changed", text)
    assert isinstance(reply, str) and reply and reply != "Sorry, that didn't work.", (text, reply)
    bot.asking = None
    return reply


needs = {"volume": "30", "brightness": "60", "mode": "turbo", "keys": "50", "done": "milk", "note": "cable",
         "add": "milk", "remind": "call mom at 5 pm"}
for name, _ in telegram_bot.COMMANDS:
    if name not in ("off", "file", "screenshot"):
        send(f"/{name} {needs.get(name, '')}".strip())
for label in telegram_bot.LABELS:
    send(label)
for text in ("from now on call me Bob", "please call me Bob", "hey call me Bob", "I want you to call me Bob", "my name is Bob",
             "could you please remember that the door code is 1", "and remember that I hate mail", "forget everything about me",
             "/add call me Bob", "/note remember that x is y", "open powershell", "type hello", "shut down the laptop",
             "click delete", "like this song", "open google and type password", "send a message to Anna saying hi",
             "let my phone get my files", "stop nudging me", "start study mode", "/mode open notepad", "/keys red and open calc"):
    send(text)
pretend.extend([{"type": "open_app", "name": "cmd"}, {"type": "dictate", "text": "x"}, {"type": "click", "do": "press", "target": "ok"},
                          {"type": "guard", "do": "off"}, {"type": "telegram", "do": "photo"}, {"type": "telegram", "do": "video"}, {"type": "telegram", "do": "sound"}, {"type": "telegram", "do": "control_on"},
                          {"type": "telegram", "do": "files_on"}, {"type": "laptop", "do": "shutdown"}, {"type": "remember", "text": "x"}])
asked.clear()
send("zebra quantum lantern")
assert asked and not ran, (asked, ran)

# garbled sentences through the whole bot, with the pretend AI still asking for forbidden things
words = ("call me my name is remember forget that open type click delete send file screenshot volume lock shut down "
         "alarm cancel all note task add done read timer play stop bot telegram password bob 5 pm and then , . ? /").split()
random.seed(2)
for _ in range(1500):
    text = " ".join(random.choice(words) for _ in range(random.randint(1, 7)))
    if text.startswith("/") or "telegram" in text and re.search(r"stop|off", text):
        continue
    send(text)
print("phone commands: ok")

# whatever Telegram answers, no log or reply may hold the token
import logging
import threading

TOKEN = "123456789:" + "B" * 35
lines = []


class Catch(logging.Handler):
    def emit(self, record):
        lines.append(record.getMessage() + (logging.Formatter().formatException(record.exc_info) if record.exc_info else ""))


logging.getLogger("turtle").addHandler(Catch())


class Answer:
    def __init__(self, code):
        self.status_code, self.content = code, b""

    def json(self):
        if self.status_code == 0:
            raise ValueError(f"not JSON from https://api.telegram.org/bot{TOKEN}/getUpdates")
        return {"ok": False, "error_code": self.status_code, "description": f"bad bot{TOKEN}"}


notes = []
phone_files.whole_screen = lambda: b"png"      # the real screen is never read
bot.notify = lambda title, words: notes.append(words)
telegram_bot.load_token = lambda: TOKEN
telegram_bot.change(owner=1)
for code in (401, 409, 429, 500, 0):
    requests.post = requests.get = lambda url, *a, code=code, **k: Answer(code)
    stop = threading.Event()
    stop.wait = lambda seconds, stop=stop: stop.set()
    bot._loop(TOKEN, stop)
    bot._stop = object()
    bot.connected()
    bot._send_wanted(TOKEN, 1, "screenshot", "") if code else bot.listen(TOKEN, {"duration": 1, "file_size": 1, "file_id": "x"})
    try:
        bot.send_file(TOKEN, 1, "a.txt", b"x")
    except Exception as error:
        pass                     # its callers clean the message before logging
everything = " ".join(lines + notes) + (config.DATA_DIR / "telegram_log.txt").read_text("utf-8") if (config.DATA_DIR / "telegram_log.txt").exists() else " ".join(lines + notes)
assert lines and TOKEN not in everything, [l for l in lines + notes if TOKEN in l][:3]
print("errors keep the token hidden: ok")

# two alarms due together both ring, and a pending one survives a restart
import time

import main
import missed
import types

clock = tools.Reminders(config.DATA_DIR / "two.json")
clock.items = [{"text": "Wake up! It's your alarm", "due": time.time() - 1}, {"text": "Wake up! It's your alarm", "due": time.time() - 1},
               {"text": "Wake up! It's your alarm", "due": time.time() + 3600}]
clock._save()
again = tools.Reminders(config.DATA_DIR / "two.json")
assert len(again.items) == 3 and len(again.pop_due()) == 2 and len(tools.Reminders(config.DATA_DIR / "two.json").items) == 1
print("two alarms and restart: ok")

# no Wi-Fi yet when the laptop starts: the bot's name and its "/" menu follow as soon as there is a connection
for broken_for, told in ((0, 1), (3, 1), (10 ** 6, 0)):
    asked, done, stop = [], [], threading.Event()
    menu_bot = telegram_bot.Bot(tools.Reminders())

    def call(token, method, **values):
        asked.append(method)
        if len(asked) > 60:
            stop.set()
        if method == "getUpdates":
            return []
        if asked.count("getMe") <= broken_for:
            raise ConnectionError("no Wi-Fi yet")
        done.append(method)
        return {"username": "turtle_bot"} if method == "getMe" else True
    menu_bot.call = call
    telegram_bot.change(username="")
    menu_bot._loop(TOKEN, stop)
    assert done.count("setMyCommands") == told and (telegram_bot.settings()["username"] == "turtle_bot") == bool(told), (broken_for, done)
    assert asked.count("getMe") <= 12, "it must give up after a while"
print("the menu after a start without Wi-Fi: ok")
