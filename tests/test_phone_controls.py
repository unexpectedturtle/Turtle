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
                                ("/remind", "call mom at 5 pm", "remind me to call mom at 5 pm"), ("Remind me", "to eat at 6", "remind me to eat at 6"),
                                ("/volume", "Thirty.", "set the volume to 30"), ("/volume", "100 percent", "set the volume to 100 percent"), ("/keys", "Light blue", "keyboard light light blue"),
                                ("/open", "open spotify", "open spotify"), ("/remind", "remind me to call mom at 5", "remind me to call mom at 5"), ("/add", "Add milk", "add milk to my to-do list")):
    said.clear()
    assert bot.answer(command).endswith("?") and not said, command
    bot.answer(words)
    assert said == [becomes] and bot.asking is None, (command, words, said)
# what is no answer to the question is a message of its own, and you are not asked for ever
for command, words in (("/volume", "how is the weather"), ("/volume", "never mind"), ("/mode", "open notepad"), ("/keys", "red and open calc"), ("/open", "line\nline"), ("/add", "never mind"), ("/play", "Cancel."),
                       ("/volume", "cancel"), ("/mode", "Stop"), ("/keys", "forget it"), ("/brightness", "cancel that"),                            # never "take back my last reminder"
                       ("/keys", "lock the laptop"), ("/brightness", "remind me at 5"), ("/volume", "play 50 cent"), ("/mode", "what mode"), ("/keys", "lock")):
    said.clear()
    bot.answer(command), bot.answer(words)
    assert said == ["never mind" if telegram_bot.NEVER_MIND.fullmatch(words) else words] and bot.asking is None, (command, words, said)
ended = []
stop, bot.stop = bot.stop, lambda for_good=False: ended.append(for_good)
for command in ("/add", "/volume", "Remind me"):                 # the off switch always works, also while Turtle waits for your words
    said.clear(), ended.clear()
    bot.answer(command)
    assert "is off" in bot.answer(bot.whole("stop the telegram bot")) and ended == [True] and not said, command
bot.stop = stop
for name in dict(telegram_bot.COMMANDS):                          # what a command may be told really reaches the laptop
    for words in {"volume": ("0", "100", "30%"), "brightness": ("60",), "mode": ("silent", "quiet", "balanced", "performance", "turbo"),
                  "keys": ("off", "on", "low", "50", "red", "light blue", "rainbow", "breathing", "strobe")}.get(name, ()):
        assert bot._fits(name, words), (name, words)
        action = tools.quick_reply(telegram_bot.ASK[name][1](words), remote=True)
        assert action and action[1][0]["type"] == "laptop" and brain.from_phone(action[1][0]), (name, words, action)
bot.answer("/volume"), said.clear(), bot.answer("Battery"), bot.answer("30")
assert said == ["battery", "30"], said                           # a button in between: the question is over
# the menu and the help say what a command does, without a sentence to copy
assert not any("/" in what or ":" in what for _, what in telegram_bot.COMMANDS) and len(telegram_bot.LABELS) <= 15
for words in ("open powershell", "type hello", "shut down the laptop", "open my last download"):
    got = tools.quick_reply(words, remote=True)
    assert not got or not any(brain.from_phone(a) and a["type"] not in ("answer", "sleep") for a in got[1]), (words, got)
print("phone controls: ok")
