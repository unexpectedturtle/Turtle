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
for words in ("send me a message saying hi", "send a voice message to my phone", "send my reminders to telegram",
              "send anna a message saying send me the file to my phone", "send me the weather"):
    assert phone_files.parse(words) is None, (words, phone_files.parse(words))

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
print("phone files, voice messages and self-check: ok")
