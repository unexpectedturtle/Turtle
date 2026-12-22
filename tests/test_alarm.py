"""An alarm rings until it is stopped, and "snooze" sets it again. No sound is played here."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import re

import numpy as np

import tools
import voice

tone = voice.alarm_tone()
assert np.abs(tone).max() > 20000 and np.all(tone[-22050:] == 0)        # loud, with a quiet gap to hear you in

written = []


class Speakers:
    def __init__(self, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def write(self, block):
        written.append(len(block))


voice.sd.OutputStream = Speakers
clock = voice.Voice.__new__(voice.Voice)
clock._stop, clock.speaking, clock.closed = __import__("threading").Event(), False, False
clock.ring(seconds=10)
assert 10 * 22050 <= sum(written) < 14 * 22050 and not clock.speaking    # it ends by itself
written.clear()
clock.ring(on_level=lambda level: len(written) >= 3 and clock.stop(), seconds=60)
assert len(written) <= 5 and clock.stopped                               # and stops at once when told

for phrase, minutes in (("snooze", 10), ("Snooze.", 10), ("snooze for 5 minutes", 5), ("snooze the alarm", 10), ("snooze ten minutes", 10)):
    got = tools.quick_reply(phrase)
    assert got and got[1][0]["type"] == "set_reminder" and got[1][0]["minutes"] == minutes, (phrase, got)
assert tools.quick_reply("snooze 0 minutes")[1][0]["minutes"] == 10
for phrase in ("turn off the alarm", "turn off my alarm", "switch off the alarm"):
    got = tools.quick_reply(phrase)
    assert got and got[1][0]["do"] == "cancel", (phrase, got)
print("alarm: ok")

# ---------------------------------------------------------------- what happens when nobody, or somebody, answers
import types

import main
import missed


class Window:
    def emit(self, *args): pass
    def __getattr__(self, name): return self


told = []
tools.UI_HOOKS["phone"] = lambda words, optional=False: told.append(words)
voice.play_chime = lambda kind="wake": None
turtle = main.Assistant(Window())
turtle.voice = types.SimpleNamespace(stopped=False, closed=False)
for heard, unanswered in ((False, True), (True, False)):
    said = []
    turtle.say = lambda text, ringing=False: said.append((text, ringing)) or heard
    turtle.wake_event.clear()
    told.clear()
    missed.clear()
    turtle.announce_reminder("Wake up! It's your alarm")
    assert said[0][1] and bool(told) is unanswered and turtle.wake_event.is_set() is heard, (heard, said, told)
    assert missed.load()[-1]["unanswered"] is unanswered

# "Hey Turtle" can stop the alarm even though the words on screen say "Hey Turtle"
frames = [np.zeros(1280, np.int16)]
turtle = main.Assistant(Window())
turtle.mic = types.SimpleNamespace(clear=lambda: None, read=lambda timeout=0: frames.pop() if frames else None)
turtle.detector = types.SimpleNamespace(reset=lambda: None, process=lambda frame: True)
halted = []
turtle.voice = types.SimpleNamespace(ring=lambda on_level: on_level(0.5), stop=lambda: halted.append(1), stopped=False)
turtle.really_said_hey_turtle = lambda sound, hint=True: True
assert turtle.say("Wake up! Say Hey Turtle.", ringing=True) is True and halted

assert "you didn't answer" not in missed.describe() and "Wake up" in missed.describe()
for words in ("what did I miss?", "What did I miss", "did I miss anything", "what alarms went off"):
    assert tools.quick_reply(words)[1] == [{"type": "missed"}], (words, tools.quick_reply(words))
assert tools.quick_reply("I miss my family") is None or tools.quick_reply("I miss my family")[1] != [{"type": "missed"}]
import memory
memory.forget_all()
assert not missed.load()
for words in ("send me a voice on telegram", "can you send a voice to my telegram", "Send a voice message to my Telegram, please.",
              "send a voice message to my telegram bot"):
    assert tools.quick_reply(words)[1][0]["do"] == "call", (words, tools.quick_reply(words))
print("unanswered alarm and history: ok")

# an alarm that is hours late (the laptop was off) is reported, not rung
import time

turtle = main.Assistant(Window())
turtle.voice = types.SimpleNamespace(stopped=False, closed=False)
said = []
turtle.say = lambda text, ringing=False: said.append((text, ringing)) or False
missed.clear()
turtle.ring({"text": "Wake up! It's your alarm", "due": time.time() - 3 * 3600})
CLOCK = r"(?:yesterday at )?\d{1,2}:\d\d [AP]M"
assert len(said) == 1 and not said[0][1] and re.fullmatch(rf"You missed an alarm from {CLOCK}: Wake up! It's your alarm", said[0][0]) and missed.load()[-1]["unanswered"], said
said.clear()
turtle.ring({"text": "Wake up! It's your alarm", "due": time.time() - 5})
assert said[0][1], said
# the same all the way from the list: the daily alarm of this morning is only reported, and tomorrow's stays; a late reminder says when it was for
two_hours_ago = dt.datetime.now() - dt.timedelta(hours=2)
turtle.reminders = tools.Reminders()
turtle.reminders.items = [{"text": "Wake up! It's your alarm", "due": two_hours_ago.timestamp(), "repeat": "daily", "clock": f"{two_hours_ago:%H:%M}"},
                          {"text": "call mom", "due": two_hours_ago.timestamp() + 60}, {"text": "drink water", "due": time.time() - 60}]
said.clear()
phone = []
tools.UI_HOOKS["phone"] = lambda words, optional: phone.append(words)
real_chime, voice.play_chime = voice.play_chime, lambda *a, **k: None
turtle.ring_all(turtle.reminders.pop_due())
assert [ringing for _, ringing in said] == [False, False, False], said
assert re.fullmatch(rf"You missed an alarm from {CLOCK}: Wake up! It's your alarm", said[0][0]) and re.fullmatch(rf"Reminder from {CLOCK}: call mom", said[1][0]) and said[2][0] == "Reminder: drink water", said
assert re.fullmatch(rf"Reminder from {CLOCK}: call mom", phone[1]) and phone[2] == "Reminder: drink water", phone
left = turtle.reminders.items
assert len(left) == 1 and left[0]["repeat"] == "daily" and 21 * 3600 < left[0]["due"] - time.time() < 23 * 3600 + 60, left
for ago, start in ((0, ""), (1, "yesterday at "), (3, f"{dt.date.today() - dt.timedelta(days=3):%A} at "), (9, f"{dt.date.today() - dt.timedelta(days=9):%A, %B} ")):
    words = tools.say_past((dt.datetime.combine(dt.date.today(), dt.time(0, 5)) - dt.timedelta(days=ago)).timestamp())
    assert words.startswith(start) and words.endswith("12:05 AM") and (ago or words == "12:05 AM"), (ago, words)
voice.play_chime = real_chime
del tools.UI_HOOKS["phone"]
print("late alarm: ok")

# stopping the noise must not delete tomorrow's alarm
missed.clear()
clock = tools.Reminders()
clock.items = [{"text": "Wake up! It's your alarm", "due": time.time() - 1, "repeat": "daily"}]
assert clock.pop_due() and len(clock.items) == 1
missed.note("Wake up! It's your alarm")
for phrase in ("turn off the alarm", "stop the alarm", "switch off my alarm"):
    said = tools.run_actions(tools.quick_reply(phrase)[1], clock)
    assert len(clock.items) == 1, (phrase, said)
tools.run_actions(tools.quick_reply("cancel my alarm")[1], clock)       # said plainly, it does go
assert not clock.items
for phrase in ("turn off all alarms", "turn off the 5 am alarm", "stop all my alarms"):
    assert tools.quick_reply(phrase)[1][0]["do"] == "cancel", phrase
for phrase in ("turn off the music and set an alarm for 7", "turn off the light when the timer ends"):
    got = tools.quick_reply(phrase)
    assert not got or all(a.get("do") != "cancel" for a in got[1]), (phrase, got)
print("alarm off: ok")

# ring, snooze, turn off: the snooze goes, tomorrow's daily alarm stays and is named
missed.clear()
clock = tools.Reminders()
clock.items = [{"text": "Wake up! It's your alarm", "due": time.time() + 20 * 3600, "repeat": "daily"}]
missed.note("Wake up! It's your alarm")
tools.run_actions(tools.quick_reply("snooze")[1], clock)
assert len(clock.items) == 2
said = tools.run_actions(tools.quick_reply("turn off the alarm")[1], clock)[0]
assert len(clock.items) == 1 and clock.items[0]["repeat"] == "daily" and "still set" in said[0], (said, clock.items)

for verb in ("turn off", "switch off"):
    for rest in ("the alarm for tomorrow", "the alarm at 7", "tomorrow's alarm", "the morning alarm"):
        got = tools.quick_reply(f"{verb} {rest}")
        assert got and got[1][0]["type"] != "sleep", (verb, rest, got)
print("snooze off and longer phrases: ok")

# a long snooze is still "the alarm" after the 15 minutes are over
missed.clear()
clock = tools.Reminders()
clock.items = [{"text": "Wake up! It's your alarm", "due": time.time() + 20 * 3600, "repeat": "daily"}]
tools.run_actions(tools.quick_reply("snooze 30 minutes")[1], clock)
tools.run_actions(tools.quick_reply("turn off the alarm")[1], clock)
assert [i.get("repeat") for i in clock.items] == ["daily"], clock.items
print("long snooze off: ok")
