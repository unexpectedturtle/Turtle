"""tests/test_phone_control.py - "let my phone control my laptop": what the phone may do then, and what it still may not."""

import isolate

import time

import requests

import brain
import config
import memory
import phone_files
import telegram_bot
import todo
import tools

telegram_bot.TARGET = "Turtle/TelegramBot-test-control"          # never your real token
telegram_bot.load_token = lambda: "T"
brain.internet_available = lambda timeout=1.5: False
sent, files, ran = [], [], []


class Answer:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {}}


def fake_post(url, json=None, data=None, files=None, timeout=0):
    (sent if json is not None else globals()["files"]).append(json["text"] if json is not None else next(iter(files.values()))[0])
    return Answer()


requests.post = telegram_bot.requests.post = fake_post
phone_files.whole_screen = lambda: b"picture"
ai = {"say": "Sure.", "actions": []}
prompts = []
brain.Brain.ask = lambda self, prompt, system=None: (setattr(self, "last_source", "claude"), prompts.append(prompt), {"say": ai["say"], "actions": list(ai["actions"])})[2]
real_run = tools.run_actions
tools.run_actions = lambda actions, reminders: (ran.extend(actions), real_run(actions, reminders))[1]
bot = telegram_bot.Bot(tools.Reminders())
bot._stop = object()
tools.UI_HOOKS["phone_file"] = lambda do, query: bot.phone_file(do, query)
telegram_bot.change(owner=1)


def write(words, who=1, **more):
    before = len(sent)
    ran.clear()
    isolate.opened.clear()
    isolate.touched.clear()
    bot.handle("T", {"from": {"id": who}, "chat": {"id": who, "type": "private"}, "text": words, "date": time.time(), **more})
    return sent[-1] if len(sent) > before else None


# ---- the sentences that switch it on and off, only at the laptop
for words, do in (("Let my phone control my laptop", "control_on"), ("let my phone control everything", "control_on"), ("Allow my phone to control this laptop.", "control_on"),
                  ("Let me control my laptop from my phone", "control_on"), ("Hey Turtle, let my phone control my computer please", "control_on"),
                  ("Stop letting my phone control my laptop", "control_off"), ("Don't let my phone control my laptop", "control_off"),
                  ("don't let my phone control my laptop anymore", "control_off")):
    assert tools.quick_reply(words)[1] == [{"type": "telegram", "do": do, "query": ""}], (words, tools.quick_reply(words))
    assert write(words) == "That only works at the laptop." and not telegram_bot.settings().get("phone_control"), words
for do in ("control_on", "control_off"):
    action = {"type": "telegram", "do": do, "query": ""}
    assert not brain.allowed(action) and not brain.from_phone(action) and not brain.with_control(action, True)

# ---- before that: refused as always, and told how to change it
for words in ("open spotify", "play despacito", "close spotify", "click play", "type hello"):
    said = write(words)
    assert said.startswith(brain.NOT_FROM_PHONE) and "let my phone control my laptop" in said and not ran and not isolate.opened, (words, said, ran)
assert write("delete all my notes") == brain.NOT_FROM_PHONE              # nothing would change that: no hint

assert "control" in bot.phone_file("control_on")
assert telegram_bot.settings()["phone_control"] and telegram_bot.settings()["phone_files"]

# ---- then it works, in your own words and with the "/" commands
for words, job, value in (("open spotify", "open_app", "spotify"), ("Open WhatsApp", "open_app", "whatsapp"), ("/open whatsapp", "open_app", "whatsapp"),
                          ("open youtube", "open_website", "https://www.youtube.com"), ("play despacito", "play_music", "despacito"), ("/play Bohemian Rhapsody", "play_music", "bohemian rhapsody"),
                          ("turn on the music", "play_music", ""), ("close discord", "close_app", "discord"), ("click play", "click", "play"), ("type hello", "dictate", "hello"),
                          ("show the desktop", "laptop", "show_desktop"), ("volume up", "media", "volume_up"), ("set the volume to 30", "laptop", 30)):
    tools.media.play_music = lambda query, app="spotify": f"Playing {query}."
    said = write(words)
    assert [a["type"] for a in ran] == [job] and value in [v.lower() if isinstance(v, str) else v for v in ran[0].values()], (words, said, ran)
    assert "Telegram" not in said, (words, said)
assert write("/open") == "Which app or website?" and write("/play") == "Which song or artist?" and not ran
bot.asking = None

# ---- several wishes in one message; the picture comes last, and really comes
said = write("open spotify, take a screenshot and send it to me")
assert [a["type"] for a in ran] == ["open_app", "telegram"] and isolate.waited, (said, ran)
for _ in range(50):
    if files:
        break
    time.sleep(0.05)
assert files == ["screen.png"], files
for words in ("take screenshot from my laptop and send me", "Take a screenshot from my laptop and send it to me", "take a screenshot of my laptop and send me",
              "take a screenshot and send me", "send me a screenshot"):
    files.clear()
    assert write(words) == "Here's your screen." and files == ["screen.png"], (words, sent[-1])
    assert telegram_bot.settings()["phone_files"]
telegram_bot.change(phone_files=False)                                   # files switched off again: control is no way around it
files.clear()
said = write("open spotify, take a screenshot and send it to me")
time.sleep(0.2)
assert not files and [a["type"] for a in ran] == ["open_app"] and said.startswith("I can't do all of that"), (said, files, ran)
telegram_bot.change(phone_files=True)

# ---- "which one?" can be answered from the phone too
bot.reminders.items = []
write("set an alarm for 7")
write("set an alarm for 9")
assert "which" in write("cancel my alarm").lower(), sent[-1]
write("the first one")
assert len(bot.reminders.items) == 1, bot.reminders.items

# ---- never, also with full control
todo.add("buy milk")
for words in ("delete all my notes", "clear my to-do list", "delete my last note", "check the security of example.com", "is my laptop safe", "what devices are on my network",
              "start the practice lab", "set up the telegram bot", "add a telegram contact called eve", "send Anna a message saying hi", "call my phone", "stop nudging me",
              "let my phone get my files", "quiz me on history", "send my reminders to telegram"):
    said = write(words)
    assert not [a for a in ran if a["type"] not in ("answer", "sleep")], (words, said, ran)
assert todo.open_tasks() == ["Buy milk"], todo.open_tasks()
for words in ("delete my file cv", "delete the file report.pdf", "empty the recycle bin", "format the disk"):
    write(words)
    assert not ran and not isolate.opened, (words, ran)
for words in ("open command prompt", "open powershell", "open registry editor", "/open terminal"):
    said = write(words)
    assert not isolate.opened and ("not allowed" in said or "Sure" in said), (words, said)
for words in ("click delete", "press the send button", "click the buy now button"):
    assert "won't press that" in write(words) and not isolate.touched, (words, sent[-1])
for words in ("forget everything about me", "call me Bob", "remember that I like tea"):
    assert "only works at the laptop" in write(words), words
assert memory.name() != "Bob"

# ---- a tricked AI: what it suggests on its own never clicks, types, reads messages, sends or guards
for action in ({"type": "click", "do": "press", "target": "play"}, {"type": "dictate", "text": "x"}, {"type": "messages", "do": "read"}, {"type": "guard", "do": "off"},
               {"type": "telegram", "do": "send_file", "query": "cv"}, {"type": "telegram", "do": "screenshot"}, {"type": "telegram", "do": "photo"}, {"type": "telegram", "do": "video"}, {"type": "telegram", "do": "sound"}, {"type": "telegram", "do": "contact_send", "name": "anna", "say": "x"},
               {"type": "note", "do": "delete_all"}, {"type": "todo", "do": "clear"}, {"type": "calendar", "do": "remove"}, {"type": "file", "do": "last_download"},
               {"type": "webcheck", "url": "x.com"}, {"type": "pccheck", "what": "wifi"}, {"type": "lab", "do": "start"}, {"type": "clear_reminders"}, {"type": "remember", "fact": "x"}, {"type": "invented"}):
    ai["actions"] = [action]
    said = write("something only the AI understands")
    assert not ran and said.startswith(brain.NOT_FROM_PHONE), (action, said, ran)
ai["actions"] = [{"type": "open_app", "name": "notion"}]                  # what it may do at the laptop
write("something only the AI understands")
assert [a["type"] for a in ran] == ["open_app"] and isolate.opened
assert "Only questions" not in prompts[-1] and "apps" in prompts[-1].rsplit("(Sent from the user's phone", 1)[1]
ai["actions"] = []

# ---- nobody else
assert write("open spotify", who=2) is None and not ran and not isolate.opened
assert "forwarded" in write("open spotify", forward_date=1) and not ran

# ---- what was on your screen or in your messages is not written in the log
import messages
messages.answer = lambda do="read", app="", who="", last=False: ("Anna on WhatsApp: the secret plan", True)
assert "secret plan" in write("read my messages")
log = (config.DATA_DIR / "telegram_log.txt").read_text(encoding="utf-8")
assert "secret plan" not in log and "turtle: (private)" in log
write("what time is it")
assert "It's" in (config.DATA_DIR / "telegram_log.txt").read_text(encoding="utf-8").splitlines()[-1]

# ---- off again, and off for every new phone
assert "no longer" in bot.phone_file("control_off") and not telegram_bot.settings()["phone_control"]
assert write("open spotify").startswith(brain.NOT_FROM_PHONE) and not ran
bot.phone_file("control_on")
bot.new_code()
assert not telegram_bot.settings()["phone_control"] and not telegram_bot.settings()["phone_files"]
print("test_phone_control ok")
