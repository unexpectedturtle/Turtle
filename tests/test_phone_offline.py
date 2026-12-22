"""Messages to your phone when the connection fails: tried again, never lost without a word, never sent twice by a refusal."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import threading
import time

import numpy as np
import requests

import brain
import telegram_bot
import todo
import tools

TOKEN = "123456789:" + "A" * 35                          # made up
telegram_bot.load_token = lambda: TOKEN
telegram_bot.change(owner=1, enabled=True)
brain.internet_available = lambda timeout=1.5: False
tries, arrived, told, troubles = [], [], [], []


class Answer:
    def __init__(self, data=None, status=200):
        self.data, self.status_code = data, status

    def json(self):
        if self.data is None:                            # the login page of a hotel Wi-Fi
            raise requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
        return self.data


def refused(code, words):
    return lambda: Answer({"ok": False, "error_code": code, "description": words}, code)


def no_connection():
    raise requests.ConnectionError("Failed to resolve 'api.telegram.org'")


def post(url, json=None, data=None, files=None, timeout=0):
    method = url.rsplit("/", 1)[1]
    if method not in ("sendMessage", "sendVoice"):
        return Answer({"ok": True, "result": []})
    tries.append(method)
    if troubles:
        return troubles.pop(0)()
    arrived.append(json["text"] if json else method)
    return Answer({"ok": True, "result": {}})


telegram_bot.requests.post = post
telegram_bot.SOON = telegram_bot.PATIENT = (0, 0, 0)
bot = telegram_bot.Bot(tools.Reminders(), notify=lambda title, words: told.append(words))
bot._stop = threading.Event()


def after(job, *trouble):
    """Do it, with these troubles on the way: (tries, what arrived, what you were told)."""
    for seen in (tries, arrived, told):
        seen.clear()
    troubles[:] = trouble
    job()
    for thread in threading.enumerate():
        if thread is not threading.current_thread() and thread.daemon:
            thread.join(5)
    return len(tries), list(arrived), list(told)


# ------------------------------------------------------------------ a reminder, just after the laptop woke up
for name, trouble in (("no Wi-Fi yet", no_connection), ("a login page", Answer), ("Telegram is down", refused(502, "Bad Gateway")),
                      ("too many at once", refused(429, "Too Many Requests"))):
    assert after(lambda: bot.tell("Reminder: tea"), trouble, trouble) == (3, ["Reminder: tea"], []), (name, tries, arrived, told)
assert after(lambda: bot.tell("Reminder: tea"), refused(403, "bot was blocked by the user")) == (1, [], [])      # final: not asked again
assert after(lambda: bot.tell("Reminder: tea"), *[no_connection] * 4) == (4, [], [])                              # at some point it gives up

# ------------------------------------------------------------------ "send me a message": you are at the laptop, so it says when it failed
assert after(lambda: bot.message_me("milk"), no_connection) == (2, ["milk"], [])
count, came, said = after(lambda: bot.message_me("milk"), *[no_connection] * 4)
assert count == 4 and not came and len(said) == 1 and "phone" in said[0], said

# ------------------------------------------------------------------ "call my phone": spoken once, sent until it arrives
spoken = []


def render(words):
    spoken.append(words)
    return (np.sin(np.arange(22050) / 10) * 9000).astype(np.int16), 22050


assert after(lambda: bot.voice_call("dinner", render), no_connection, no_connection) == (3, ["sendVoice"], []) and spoken == ["dinner"]
count, came, said = after(lambda: bot.voice_call("dinner", render), *[no_connection] * 4)
assert count == 4 and not came and len(said) == 1 and "phone" in said[0], said

# ------------------------------------------------------------------ the answer to a message from the phone: the job is done once, the answer comes
todo.clear()
message = {"from": {"id": 1}, "chat": {"id": 1, "type": "private"}, "text": "add buy milk to my to-do list", "date": time.time()}
count, came, said = after(lambda: bot.handle(TOKEN, message), no_connection)
assert count == 2 and len(came) == 1 and "buy milk" in came[0].lower() and len(todo.open_tasks()) == 1, (count, came, todo.open_tasks())
long = after(lambda: bot.send(TOKEN, 1, "a" * 4000 + "b" * 10), no_connection)
assert long == (3, ["a" * 4000, "b" * 10], []), long[0]                                                         # no part twice

# ------------------------------------------------------------------ the bot is switched off meanwhile: nothing goes out afterwards
telegram_bot.PATIENT = (30, 30)
tries.clear(), arrived.clear()
troubles[:] = [no_connection]
bot.tell("Reminder: tea")
for _ in range(100):
    if tries:
        break
    time.sleep(0.02)
started = time.time()
bot.stop()
assert after(lambda: None) == (0, [], []) and time.time() - started < 3
print("phone without a connection: ok")
