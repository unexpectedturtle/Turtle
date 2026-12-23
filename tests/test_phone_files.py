"""Files, screenshots, voice messages and the self-check, against a pretend Telegram. Nothing real is read or sent."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import tempfile
import time
from pathlib import Path

import numpy as np

import brain
import config
import files
import phone_files
import selfcheck
import telegram_bot
import tools
import voice_note

home = Path(tempfile.mkdtemp())
for name in ("My CV.pdf", "passwords.txt", "api_key.txt", "recovery codes.pdf", "setup.exe", ".env", "holiday photo.jpg"):
    (home / name).write_bytes(b"x" * 10)
files.places = lambda: [home]

assert phone_files.find("my CV")[0].name == "My CV.pdf"
for secret in ("passwords", "api key", "recovery codes", "setup", "env"):
    path, why = phone_files.find(secret)
    assert path is None and why, (secret, path)
assert not phone_files.sendable(home / ".env") and not phone_files.sendable(home)

for words, want in (("send my CV to my phone", ("send_file", "my CV")), ("Send me a screenshot.", ("screenshot", "")),
                    ("send a screenshot to my phone", ("screenshot", "")), ("send me my holiday photo", ("send_file", "my holiday photo")),
                    ("let my phone get my files", ("files_on", "")), ("stop letting my phone get my files", ("files_off", ""))):
    assert phone_files.parse(words) == want, (words, phone_files.parse(words))
    assert tools.quick_reply(words)[1][0]["do"] == want[0], words
    assert not brain.allowed({"type": "telegram", "do": want[0]})          # never on the AI's own idea
for words, query in (("send me the file called taxes", "taxes"), ("send me the file taxes 2025", "taxes 2025"), ("send me the document named rent", "rent"), ("send me my homework", "my homework"),
                     ("send me the report", "the report"), ("Send me the invoice from March.", "the invoice from March"), ("send me my essay about turtles", "my essay about turtles"),
                     ("send me the slides for Monday please", "the slides for Monday"), ("send me the pdf about taxes", "the pdf about taxes"), ("send me taxes.pdf", "taxes.pdf"),
                     ("send holiday.jpg to my phone", "holiday.jpg"), ("send my CV to me", "my CV"), ("send my CV via Telegram", "my CV"), ("send me my boarding pass", "my boarding pass"),
                     ("send me my photos from June", "my photos from June"), ("send the contract to my phone", "the contract"), ("send me the text file about rent", "the text file about rent")):
    assert phone_files.parse(words) == phone_files.parse(words, remote=True) == ("send_file", query), (words, phone_files.parse(words))
for words, query in (("get me my CV", "my CV"), ("can I have my homework", "my homework"), ("Give me the invoice from March", "the invoice from March"), ("can you give me my CV", "my CV")):
    assert phone_files.parse(words, remote=True) == ("send_file", query) and phone_files.parse(words) is None, words          # only the phone means "to my phone"
for words in ("send me a picture of my screen", "send me a photo of the laptop screen", "take a screenshot and send it to me", "take a screenshot and send it to my phone", "Send me the screenshot of my laptop"):
    assert phone_files.parse(words) == ("screenshot", ""), (words, phone_files.parse(words))
assert phone_files.parse("show me my screen", remote=True) == ("screenshot", "") and phone_files.parse("show me my screen") is None
for words in ("send me a message saying hi", "send a voice message to my phone", "send my reminders to telegram", "send me my to-do list", "send me my notes", "send me a joke", "send me the weather report",
              "send me the ticket prices", "send me the song lyrics", "send me my schedule", "send me a text", "send me my profile", "send me the homework answers", "give me the news", "can I have a pizza",
              "get me my slippers", "send me a photo of a cat", "send anna a message saying send me the file to my phone", "send me the weather", "can I have the report ready by monday"):
    assert phone_files.parse(words) is None and phone_files.parse(words, remote=True) is None, (words, phone_files.parse(words, remote=True))

posts, state = [], {"owner": 42}


class Reply:
    status_code = 200

    def __init__(self, result=None, content=b""):
        self.result, self.content = result, content

    def json(self):
        return {"ok": True, "result": self.result or {}}


ogg = voice_note.to_ogg((np.sin(np.arange(16000) / 5) * 9000).astype(np.int16), 16000)
assert 14000 < len(voice_note.from_ogg(ogg)) < 18000
telegram_bot.requests.post = lambda url, json=None, data=None, files=None, timeout=0: (
    posts.append((url.rsplit("/", 1)[1], json or data, files)) or Reply({"file_path": "voice/file_1.oga"}))
telegram_bot.requests.get = lambda url, timeout=0: Reply(content=ogg)
telegram_bot.load_token = lambda: "T"
telegram_bot.settings = lambda: dict(state)
telegram_bot.change = lambda **values: state.update(values)
telegram_bot.write_log = lambda line: None
phone_files.whole_screen = lambda: b"png"
bot = telegram_bot.Bot(tools.Reminders(), hear=lambda sound: " what time is it ")
bot.turtle.handle = lambda words: (f"you asked: {words}", [])


def write(text=None, who=42, voice=None, age=0):
    posts.clear()
    message = {"from": {"id": who}, "chat": {"type": "private", "id": who}, "date": time.time() - age}
    message.update({"text": text} if text else {"voice": voice})
    bot.handle("T", message)
    return [p for p in posts if p[0] == "sendMessage"][-1][1]["text"] if posts else None


# files are locked until you allow it at the laptop; the phone cannot unlock itself
for words in ("/screenshot", "/file my CV", "send me a screenshot", "send my CV to my phone"):
    assert "at the laptop first" in write(words) and not any(p[0] == "sendDocument" for p in posts), words
assert "at the laptop" in write("let my phone get my files") and not state.get("phone_files")
assert "can now" in bot.phone_file("files_on")
assert write("/file my CV") == "Here's My CV.pdf." and posts[0][0] == "sendDocument" and posts[0][2]["document"][0] == "My CV.pdf"
assert write("/screenshot") == "Here's your screen." and posts[0][2]["document"] == ("screen.png", b"png")
assert "stay on the laptop" in write("/file passwords") and not any(p[0] == "sendDocument" for p in posts)
assert write("/file my CV", who=7) is None and not posts                     # a stranger gets nothing

# voice messages
note = {"file_id": "abc", "duration": 3, "file_size": 5000}
assert write(voice=note) == "I heard: what time is it\nyou asked: what time is it"
assert write(voice=note, who=7) is None and not posts                        # not even downloaded
assert "offline" in write(voice=note, age=3600) and not any(p[0] == "getFile" for p in posts)
for bad in ({**note, "duration": 600}, {**note, "file_size": 10 ** 9}, {**note, "file_id": 5}, {}):
    assert "too long" in write(voice=bad) and not any(p[0] == "getFile" for p in posts), bad
for path in ("../../secret", "voice/x?y", ""):
    telegram_bot.requests.post = lambda url, json=None, data=None, files=None, timeout=0, p=path: (
        posts.append((url.rsplit("/", 1)[1], json or data, files)) or Reply({"file_path": p}))
    bot.voices.clear()
    assert "couldn't understand" in write(voice=note), path

# the self-check
assert selfcheck.report({"mic": True, "telegram": "on", "online": True}).startswith("Everything looks fine")
(config.DATA_DIR / "turtle.log").write_text("01:00:00 ERROR   turtle: it broke in C:\\Users\\someone\\x.py\n", encoding="utf-8")
said = selfcheck.report({"mic": False, "telegram": "off", "online": False})
assert "no sound" in said and "1 recent error," in said and "someone" not in said, said
broken = "01:00:00 ERROR   turtle: it broke\n"
for log, count in ((f"{broken}10:00:00 INFO    turtle: Turtle starts. It is Tuesday, 22 December 2026.\n", 0),              # an error of last week, before the restart
                   (f"{broken}10:00:00 INFO    turtle: Turtle starts. It is Tuesday, 22 December 2026.\n{broken}{broken}", 2), (broken, 1), ("", 0),
                   ("10:00:00 INFO    turtle: You said: Turtle starts. It is broken\n" + broken, 1)):
    (config.DATA_DIR / "turtle.log").write_text(log, encoding="utf-8")
    assert selfcheck.errors()[0] == count, (log, selfcheck.errors())
assert tools.quick_reply("Turtle, check yourself")[1] == [{"type": "selfcheck"}]
assert brain.from_phone({"type": "selfcheck"})
# "send that to my phone": your last answer, or the file that was just found
import threading
logged = []
telegram_bot.write_log = logged.append
bot._stop = threading.Event()
state["phone_files"] = True
tools.UI_HOOKS["phone_message"], tools.UI_HOOKS["phone_file"] = bot.message_me, bot.phone_file
files._show = lambda path: None
(home / "The cat.jpg").write_bytes(b"x"), (home / "Monday.pptx").write_bytes(b"x"), (home / "Sunday.pptx").write_bytes(b"x")
for query, name in (("the photo of the cat", "The cat.jpg"), ("the slides for Monday", "Monday.pptx"), ("the file about the cat", "The cat.jpg"), ("my photo from the holiday", "holiday photo.jpg")):
    assert files.search(query)[:1] == [home / name], (query, files.search(query))


def came(kind):
    end = time.monotonic() + 5
    while time.monotonic() < end and not [p for p in posts if p[0] == kind]:
        time.sleep(0.02)
    return [p for p in posts if p[0] == kind]


thinker = brain.Brain(tools.Reminders())
recipe = "Mix flour, milk and eggs. " * 60
thinker.ask = lambda prompt, system=None: {"say": recipe.strip(), "actions": []}
posts.clear()
assert thinker.handle("Send that to my phone.") == ("There's nothing to send yet.", False) and not posts
thinker.handle("how do I make pancakes")
assert thinker.handle("Send that to my phone.")[0] == "Okay, I'm sending that message to your phone." and came("sendMessage")[0][1]["text"] == recipe.strip()       # all of it
assert thinker.handle("find my CV")[0].startswith("I found My CV")
posts.clear()
thinker.handle("can you send it to my phone please")
assert came("sendDocument")[0][2]["document"][0] == "My CV.pdf"
thinker.handle("how do I make pancakes")
posts.clear(), logged.clear()
thinker.private, thinker.last_said = True, "The door code in your copied text is 4711."
thinker.handle("send this to my phone")
assert "4711" in came("sendMessage")[0][1]["text"], posts                        # you asked for it, but it stays out of the log
time.sleep(0.1)
assert logged and "4711" not in str(logged), logged
assert "at the laptop" not in str(thinker.handle("send that to Anna")[0])        # somebody else: not this
on_phone = brain.Brain(tools.Reminders())
on_phone.remote, on_phone.ask = True, lambda prompt, system=None: {"say": "Here you go.", "actions": []}
posts.clear()
on_phone.handle("send that to my phone")
time.sleep(0.1)
assert not posts

# "take a screenshot", then "send to my phone": the saved picture, not the sentence about it
import os

import pc

shots = Path(tempfile.mkdtemp())
for age, name in ((60, "Screenshot (1).png"), (5, "Screenshot (2).png")):
    (shots / name).write_bytes(b"x")
    os.utime(shots / name, (time.time() - age,) * 2)
pc.screenshots_folder, pc.screenshot, pc.front_handle = lambda: shots, lambda: pc.SHOT_SAVED, lambda: 7
NEW, SAVED = "screen.png", "Screenshot (2).png"


def sent(*said, answer="Sure."):
    """What reached the phone: names of files and words."""
    turtle = brain.Brain(tools.Reminders())
    turtle.ask = lambda prompt, system=None: {"say": answer, "actions": []}
    files.last_found = None
    for words in said[:-1]:
        turtle.ask = lambda prompt, system=None, say=words[1] if isinstance(words, tuple) else answer: {"say": say, "actions": []}
        turtle.handle(words[0] if isinstance(words, tuple) else words)
    posts.clear()
    turtle.handle(said[-1])
    end = time.monotonic() + 5
    while time.monotonic() < end and any(t.name.endswith("(go)") for t in threading.enumerate()):
        time.sleep(0.01)
    return [p[2]["document"][0] if p[0] == "sendDocument" else p[1]["text"] for p in posts]


# "the file" is the one just found, never any file with "file" in its name
import phone_files
kept, searched = files.search, []
files.search = lambda words: searched.append(words) or []
for words in ("the file", "that file", "this document", "The document", "it", "that"):
    files.last_found = shots / "Screenshot (1).png"
    assert phone_files.find(words) == (files.last_found, None), words
    files.last_found = None
    assert phone_files.find(words) == (None, "Which file do you mean? Say its name."), (words, phone_files.find(words))
assert not searched
files.search = kept
for first in ("Take a screenshot.", "Open my last screenshot."):
    for words in ("Send to my phone.", "Send it to my phone.", "Send that to me.", "Send to me.", "Send me to the Telegram.", "No, send it to my phone.", "Send me the screenshot.",
                  "Send this screenshot to me.", "Send that screenshot to my phone.", "Send the screenshot to my phone.", "Send me the last screenshot.",
                  "No, send me the screenshot, the last screenshot, to my Telegram."):
        assert sent(first, words) == [SAVED], (first, words, sent(first, words))
    assert sent(first, "Send me a screenshot.") == [NEW]                                   # "a": a new one
for words in ("Take a screenshot and send it to me.", "Take a screenshot and send to me.", "Take a screenshot and send to my phone.", "Take a screenshot, then send it to my phone.",
              "Turtle, take a screenshot and then send it to my Telegram.", "Mute the sound, then take a screenshot, then send me to the Telegram.", "Send me the screenshot."):
    assert sent(words) == [NEW], (words, sent(words))
for words in ("Open the Spotify, then take a screenshot, then send me to the Telegram.", "Open the Spotify, then take a screenshot. Then send it to my Telegram, to me, I mean.",
              "Open Spotify. Take a screenshot. Send it to me.", "Open Spotify, take a screenshot and send it to me.", "Take a screenshot, then sent me.", "Take a screenshot. Send it to me, please."):
    isolate.opened.clear(), isolate.waited.clear()
    assert sent(words) == [NEW], (words, sent(words))
    spotify = "Spotify" in words                      # it is opened, and the picture waits until it is there
    assert bool(isolate.opened) == bool(isolate.waited) == spotify, (words, isolate.opened, isolate.waited)
isolate.waited.clear()
said = tools.run_actions([{"type": "open_app", "name": "blabla"}, {"type": "laptop", "do": "screenshot"}], None)[0]
assert said[0].startswith("Sorry") and said[1] == pc.SHOT_SAVED and not isolate.waited, said                # no such app: nothing to wait for
fronts, slept = iter([7, 0, 8]), []
pc.front_handle, pc.time = lambda: next(fronts), type("Clock", (), {"monotonic": time.monotonic, "sleep": slept.append})
isolate.real_wait_for_window(7)
pc.front_handle = lambda: 7
assert slept == [0.1, 0.1, 1.5], slept
assert tools.quick_reply("How do I take a screenshot and send it to my phone?") is None
assert sent("Google cats. Take a screenshot and send it to me.") == [NEW]
# other people, tasks and notes get exactly your words
for words in ("Text Anna take a screenshot and send it to me.", "Open Spotify. Text Anna take a screenshot and send it to me.", "Open Spotify and text Anna take a screenshot and send it to me.",
              "text Anna I'm late. take a screenshot and send it to me", "Add a task to take a screenshot and send it to me.", "To-do: take a screenshot and send it to me.", "Take a note: take a screenshot and send it to me.",
              "Remind me at 5 pm to take a screenshot and send it to me."):
    assert "send me a screenshot" not in str(tools.quick_reply(words)) and sent(words) == [], (words, tools.quick_reply(words))
# an answer about sending in between: "it" is still the picture, or the recipe
hint = 'I can\'t do that myself. Just say "send me a screenshot" or "send it to my phone".'
tools.UI_HOOKS["telegram"] = lambda do: "The Telegram bot is on."
for between in (("put that picture on my phone", hint), "Start Telegram."):
    for words in ("Send it to my phone.", "Send it to my phone, please.", "Send me the screenshot, please."):
        assert sent("Take a screenshot.", between, words) == [SAVED], (between, words, sent("Take a screenshot.", between, words))
assert sent(("how do I make pancakes", "Mix flour and milk."), ("put that on my phone", hint), "Send it to my phone.") == ["Mix flour and milk."]
assert sent("Take a screenshot.", "Send it to my phone.", "Send it to my phone.") == [SAVED]
for other in ("One thing left: fix the Telegram bot.", "You can send it to your phone with a cable.", "A Telegram bot is a program that answers messages."):       # an answer like any other
    assert sent("Take a screenshot.", ("tell me something", other), "Send it to my phone.") == [other], other
(shots / "Screenshot (3).jpg").write_bytes(b"x")                                   # the one that "open my last screenshot" shows
assert sent("Open my last screenshot.", "Send it to my phone.") == ["Screenshot (3).jpg"]
assert phone_files.parse("Take a screenshot, then send it to me", remote=True) == ("screenshot", "")
assert sent("how do I make pancakes", "Send to my phone.", answer="Mix flour and milk.") == ["Mix flour and milk."]
about = "To take a screenshot, press Windows and Print Screen."
assert sent("how do I take a screenshot", "Send it to my phone.", answer=about) == [about]     # words about screenshots stay words
assert sent("Take a screenshot.", "how do I make pancakes", "Send to my phone.", answer="Mix flour and milk.") == ["Mix flour and milk."]
for words in ("Take a screenshot and send it to Anna.", "Send to Anna.", "Send the screenshot to Anna.", "Remind me to take a screenshot and send it to my phone.", "Send to my phone.",
              "Don't send it to my phone.", "Never send me the screenshot."):
    assert sent(words) == [], (words, sent(words))
assert sent("Take a screenshot.", "Don't send it to my phone.") == [] == sent("Take a screenshot.", "Send it to Anna.")
on_phone.last_said = pc.SHOT_SAVED
posts.clear()
on_phone.handle("send to my phone")
time.sleep(0.1)
assert not posts                                     # asked from the phone, only the bot's own locked way counts
# more names that mean a secret, and harmless ones that look a bit like them
for name in ("PWs.txt", "privatekey.txt", "backup codes github.txt", "GitHub-Backup-Codes.txt", "lastpass.csv", "mots de passe.txt", "auth codes.txt", "authenticator backup.txt",
             "security questions.docx", "access codes.xlsx", "service-account.json", "creds.txt", "pwds.txt", "psw.txt", "pincode.txt", "pinkode.txt", "passkeys.txt", "sshkey.txt", "mfa codes.txt", "kodeord.txt", "has\u0142a.txt", "salasanat.txt"):
    assert phone_files.looks_secret(name), name
for name in ("sacred music.pdf", "pinball codex.pdf", "code of conduct.pdf", "zip code map.png", "backup plan.pdf", "source code.pdf", "questions for the exam.docx", "authentic pizza.pdf", "bank account opening hours.pdf",
             "network security.pptx", "accessories.pdf", "hassle.txt", "customer service.pdf"):
    assert not phone_files.looks_secret(name), name
print("phone files, voice messages and self-check: ok")
