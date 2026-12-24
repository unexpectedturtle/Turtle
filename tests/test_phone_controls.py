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
assert bot.answer("/volume 30; calc") == "How loud, from 0 to 100?" and not said
# only the command: Turtle asks, and your next message is the answer
for command, words, becomes in (("/volume", "30", "set the volume to 30"), ("/volume", "30%", "set the volume to 30%"), ("/brightness", "60", "set the screen brightness to 60"), ("/mode", "turbo", "turbo mode"),
                                ("/keys", "red", "keyboard light red"), ("/keys", "off", "keyboard light off"), ("/open", "spotify", "open spotify"), ("/play", "Bohemian Rhapsody", "play Bohemian Rhapsody"),
                                ("/done", "buy milk", "mark buy milk as done"), ("/note", "call me Bob", "take a note call me Bob"), ("/add", "milk", "add milk to my to-do list"),
                                ("/remind", "call mom at 5 pm", "remind me to call mom at 5 pm"), ("Remind me", "to eat at 6", "remind me to eat at 6")):
    said.clear()
    assert bot.answer(command).endswith("?") and not said, command
    bot.answer(words)
    assert said == [becomes] and bot.asking is None, (command, words, said)
# what is no answer to the question is a message of its own, and you are not asked for ever
for command, words in (("/volume", "how is the weather"), ("/volume", "never mind"), ("/mode", "open notepad"), ("/keys", "red and open calc"), ("/open", "line\nline"), ("/add", "never mind"), ("/play", "Cancel.")):
    said.clear()
    bot.answer(command), bot.answer(words)
    assert said == ["never mind" if words == "Cancel." else words] and bot.asking is None, (command, words, said)
bot.answer("/volume"), said.clear(), bot.answer("Battery"), bot.answer("30")
assert said == ["battery", "30"], said                           # a button in between: the question is over
# the menu and the help say what a command does, without a sentence to copy
assert not any("/" in what or ":" in what for _, what in telegram_bot.COMMANDS) and len(telegram_bot.LABELS) <= 15
for words in ("open powershell", "type hello", "shut down the laptop", "open my last download"):
    got = tools.quick_reply(words, remote=True)
    assert not got or not any(brain.from_phone(a) and a["type"] not in ("answer", "sleep") for a in got[1]), (words, got)
print("phone controls: ok")
