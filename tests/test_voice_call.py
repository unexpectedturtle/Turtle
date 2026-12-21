"""'Call my phone': Turtle's voice sent to the phone as a Telegram voice message."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import io
import time

import av
import numpy as np

import brain
import telegram_bot
import tools
import voice_note

# the phrases
for phrase, say in (("call my phone", ""), ("Call my phone.", ""), ("ring my phone", ""), ("call me on telegram", ""),
                    ("send a voice message to my phone", ""), ("call my phone and say dinner is ready", "dinner is ready"),
                    ("please call my phone and tell me the laundry is done", "the laundry is done")):
    got = tools.quick_reply(phrase)
    assert got and got[1] == [{"type": "telegram", "do": "call", "say": say}], (phrase, got)
assert not any(a.get("do") == "call" for a in (tools.quick_reply("call me Bob") or ("", []))[1])
assert not brain.allowed({"type": "telegram", "do": "call", "say": "x"}) if hasattr(brain, "allowed") else True
assert not brain.from_phone({"type": "telegram", "do": "call", "say": "x"})     # not from the phone itself

# the sound: a real Ogg/Opus file
tone = (np.sin(2 * np.pi * 440 * np.arange(22050) / 22050) * 8000).astype(np.int16)
ogg = voice_note.to_ogg(tone, 22050)
assert ogg[:4] == b"OggS"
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
