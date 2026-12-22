"""Laptop controls from the phone: each "/" command reaches the right job, and nothing else gets through."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import brain
import telegram_bot
import tools

said = []
bot = telegram_bot.Bot(tools.Reminders())
bot.turtle.handle = lambda words: said.append(words) or ("ok", [])
for command, kind, value in (("/volume 30", "laptop", "volume"), ("/louder", "media", "volume_up"), ("/quieter", "media", "volume_down"),
                             ("/previous", "media", "previous"), ("/next", "media", "next"), ("/mute", "laptop", "mute"),
                             ("/brightness 60", "laptop", "brightness"), ("/lock", "laptop", "lock")):
    said.clear()
    bot.answer(command)
    action = tools.quick_reply(said[0], remote=True)[1][0]
    assert action["type"] == kind and value in (action.get("do"), action.get("key")), (command, said, action)
    assert brain.from_phone(action), (command, action)
said.clear()
assert "Write it like this" in bot.answer("/volume 30; calc") and not said
for words in ("open powershell", "type hello", "shut down the laptop", "open my last download"):
    got = tools.quick_reply(words, remote=True)
    assert not got or not any(brain.from_phone(a) and a["type"] not in ("answer", "sleep") for a in got[1]), (words, got)
print("phone controls: ok")
