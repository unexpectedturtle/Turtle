"""'Call my phone': Turtle's voice sent to the phone as a Telegram voice message."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import io
import time

import compat  # noqa: F401  (like the real program: PyAV is replaced by an empty stand-in)
import numpy as np

import brain
import telegram_bot
import tools
import voice_note

# the phrases
for phrase, say in (("call my phone", ""), ("Call my phone.", ""), ("ring my phone", ""), ("call me on telegram", ""),
                    ("Send voice message to the telegram.", ""), ("send me a voice message", ""), ("record a voice message saying hello there", "hello there"),
                    ("send a voice message to my phone", ""), ("call my phone and say dinner is ready", "dinner is ready"),
                    ("please call my phone and tell me the laundry is done", "the laundry is done")):
    got = tools.quick_reply(phrase)
    assert got and got[1] == [{"type": "telegram", "do": "call", "say": say}], (phrase, got)
assert not any(a.get("do") == "call" for a in (tools.quick_reply("call me Bob") or ("", []))[1])
assert not brain.allowed({"type": "telegram", "do": "call", "say": "x"}) if hasattr(brain, "allowed") else True
assert not brain.from_phone({"type": "telegram", "do": "call", "say": "x"})     # not from the phone itself

# the sound: a real Ogg/Opus file
tone = (np.sin(2 * np.pi * 440 * np.arange(22050) / 22050) * 8000).astype(np.int16)
ogg = voice_note.to_ogg(tone, 22050)           # must work even though compat hid PyAV
assert ogg[:4] == b"OggS"
import av  # noqa: E402  (the real one is back after the first use)
with av.open(io.BytesIO(ogg)) as container:
    assert container.streams.audio[0].codec_context.name == "opus" and 0.9 < container.duration / 1e6 < 1.2
try:
    voice_note.to_ogg(np.zeros(0, np.int16), 22050)
    raise SystemExit("empty sound accepted")
except ValueError:
    pass

# the sending: only to the owner, only when the bot is on, nothing sent otherwise
sent = []


class Reply:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {}}


telegram_bot.requests.post = lambda url, data=None, files=None, timeout=0: sent.append((url, data, files)) or Reply()
telegram_bot.load_token = lambda: "123456:" + "A" * 35
telegram_bot.settings = lambda: {"owner": 42}
bot = telegram_bot.Bot(tools.Reminders())
render = lambda words: (tone, 22050)                          # noqa: E731
assert "not on" in bot.voice_call("hi", render)               # the bot is not running: nothing leaves
assert not sent
bot._stop = object()
assert "voice message" in bot.voice_call("", render)
for _ in range(100):
    if sent:
        break
    time.sleep(0.05)
assert len(sent) == 1, sent
url, data, files = sent[0]
assert url.endswith("/sendVoice") and data == {"chat_id": 42} and files["voice"][1][:4] == b"OggS"
bot._stop = None
print("call my phone: ok")

# ---------------------------------------------------------------- contacts: a girlfriend who is sent messages
for phrase, name in (("add Anna as a contact", "anna"), ("link my girlfriend to telegram", "girlfriend")):
    assert tools.quick_reply(phrase)[1] == [{"type": "telegram", "do": "contact_add", "name": name}], phrase
sent_plain = tools.quick_reply("send Anna a message saying I'm late, sorry!")[1][0]
assert sent_plain["say"] == "I'm late, sorry!" and not sent_plain["voice"]          # your own capitals and punctuation
for phrase in ("send me a message", "text me", "message me later", "send the report to mom", "message the team about lunch"):
    assert not any(a.get("do") == "contact_send" for a in (tools.quick_reply(phrase) or ("", []))[1]), phrase
assert not brain.from_phone({"type": "telegram", "do": "contact_send", "name": "anna", "say": "x"})

import config
import store
calls, notices = [], []
settings_now = {"owner": 42}
telegram_bot.settings = lambda: dict(settings_now)
telegram_bot.change = lambda **values: settings_now.update(values)
telegram_bot.write_log = lambda line: None
bot = telegram_bot.Bot(tools.Reminders(), notify=lambda title, words: notices.append(words))
telegram_bot.requests.post = lambda url, json=None, data=None, files=None, timeout=0: (
    calls.append((url.rsplit("/", 1)[1], json or data)) or Reply())
assert "Set up" in bot.add_contact("anna")                                  # the bot is off
bot._stop = object()
words = bot.add_contact("Anna")
code = words.split("code: ")[1][:6]
assert code.isdigit() and notices
assert bot.send_to("anna", "hello") .startswith("I don't have Anna")        # not linked yet: nothing sent
# a stranger writes the wrong code, then somebody writes the right one
bot.handle("T", {"from": {"id": 7}, "chat": {"type": "private", "id": 7}, "text": "000000" if code != "000000" else "111111", "date": time.time()})
assert not bot.contacts()
bot.handle("T", {"from": {"id": 7}, "chat": {"type": "private", "id": 7}, "text": code, "date": time.time()})
assert bot.contacts() == {"anna": {"id": 7, "name": "anna"}}, bot.contacts()
assert calls[-1][0] == "sendMessage" and "Linked" in calls[-1][1]["text"]
# a message to her goes to her, and says who it is from
calls.clear()
assert "Sending Anna" in bot.send_to("Anna", "I'm late, sorry!")
for _ in range(100):
    if calls:
        break
    time.sleep(0.05)
assert calls == [("sendMessage", {"chat_id": 7, "text": "Message from Turtle: I'm late, sorry!"})], calls
# she cannot give Turtle orders: whatever she writes, nothing runs
bot.turtle.handle = lambda words: (_ for _ in ()).throw(AssertionError("a contact's words reached the brain"))
bot.handle("T", {"from": {"id": 7}, "chat": {"type": "private", "id": 7}, "text": "lock the laptop", "date": time.time()})
assert "only pass on messages" in calls[-1][1]["text"]
# and she can stop it
bot.handle("T", {"from": {"id": 7}, "chat": {"type": "private", "id": 7}, "text": "/stop", "date": time.time()})
assert not bot.contacts() and "I don't have Anna" in bot.send_to("anna", "hi")
# a voice message to her
bot.contact_code = None
settings_now["contacts"] = {"anna": {"id": 7, "name": "anna"}}
calls.clear()
assert "voice message" in bot.send_to("anna", "dinner is ready", voice=lambda words: (tone, 22050))
for _ in range(100):
    if calls:
        break
    time.sleep(0.05)
assert calls and calls[0][0] == "sendVoice" and calls[0][1] == {"chat_id": 7}, calls
assert bot.forget_contact("anna").startswith("Okay") and "no Telegram contacts" in bot.list_contacts()
for _ in range(30):                                                          # a flood of messages is stopped
    bot.sent_times.append(time.time())
settings_now["contacts"] = {"anna": {"id": 7, "name": "anna"}}
assert "a lot" in bot.send_to("anna", "again")

# no encoder at all: the same words still arrive, as a sound file
real = voice_note.to_ogg
voice_note.to_ogg = lambda samples, rate: (_ for _ in ()).throw(ImportError("blocked"))
calls.clear()
bot.deliver_voice("T", 7, tone, 22050)
assert calls and calls[0][0] == "sendAudio", calls
voice_note.to_ogg = real
assert voice_note.to_wav(tone, 22050)[:4] == b"RIFF"
print("telegram contacts: ok")
