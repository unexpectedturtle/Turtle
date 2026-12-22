"""A whole alarm conversation, with pretend ears: ring, "Hey Turtle", "snooze", ring again, "turn off"."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import time
import types

import numpy as np

import brain
import clip
import config
import listener
import main
import tools
import voice


class Window:
    def emit(self, *args): pass
    def __getattr__(self, name): return self


config.GREET_ON_WAKE, config.FOLLOW_UPS_NEED_NAME, config.MAX_FOLLOW_UPS = False, True, 5
voice.play_chime = lambda kind="wake": None
turtle = main.Assistant(Window())
turtle.running = True
turtle.reminders = tools.Reminders()
turtle.brain = brain.Brain(turtle.reminders)
turtle.voice = types.SimpleNamespace(stopped=False, closed=False)
turtle.mic = types.SimpleNamespace(clear=lambda: None, read=lambda timeout=0: None)
turtle.detector = None
turtle.knows_voice = lambda: False
turtle.is_my_voice = lambda audio, follow_up=False: True
rang, said = [], []
turtle.say = lambda text, ringing=False: (rang.append(text) or True) if ringing else (said.append(text) and False)


def due_now():
    for item in turtle.reminders.items:
        if item.get("snoozed"):
            item["due"] = time.time() - 1


# what happens each time Turtle listens: words you say, or something that happens meanwhile
script = ["snooze", due_now, "turn off the alarm", None]


def record(mic, timeout=0, on_level=None, should_stop=None):
    step = script.pop(0) if script else None
    if callable(step):
        step()
        return None
    return step


listener.record_utterance = record
turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: audio)
daily = {"text": "Wake up! It's your alarm", "due": time.time() - 1, "repeat": "daily"}
turtle.reminders.items = [daily]
for reminder in turtle.reminders.pop_due():          # the alarm goes off while Turtle sleeps; "Hey Turtle" stops it
    turtle.ring(reminder)
assert len(rang) == 1 and turtle.wake_event.is_set()
turtle.wake_event.clear()
turtle.conversation()
assert len(rang) == 2, rang                          # the snoozed one rang in the same conversation
assert [i.get("repeat") for i in turtle.reminders.items] == ["daily"], turtle.reminders.items
assert any("alarm is off" in words for words in said) and not script[:-1], (said, script)
print("alarm conversation: ok")

# ---- a long text is read bit by bit, also a list without a single full stop
turtle.say = types.MethodType(main.Assistant.say, turtle)
spoken = []
turtle.voice = types.SimpleNamespace(stopped=False, closed=False, speak=lambda text, on_level=None: spoken.append(text))
for text in ("\n".join(f"item number {i} of a long list" for i in range(40)), "word " * 300, "x" * 900, "One, two, three, " * 60, "A sentence. " * 80):
    spoken.clear()
    assert turtle.say(text) is False
    assert len(spoken) > 1 and max(map(len, spoken)) <= 500, (text[:30], [len(s) for s in spoken])
    assert "".join("".join(spoken).split()) == "".join(text.split()), (text[:30], spoken)      # nothing lost, nothing twice

# ---- an alarm rings in the middle of it and you answer: Turtle listens now, not after the rest of the text
spoken.clear()


def speak(text, on_level=None):
    spoken.append(text)
    if len(spoken) == 2:
        turtle.reminders.items = [{"text": "Wake up! It's your alarm", "due": time.time() - 1}]


def ring(on_level=None):
    spoken.append("RING")
    turtle.interrupted, turtle.wake_sound = True, (np.zeros(config.FRAME_SAMPLES, np.int16),)


turtle.voice.speak, turtle.voice.ring = speak, ring
turtle.wake_event.clear()
assert turtle.say("This is one sentence of a long story. " * 40) is True
assert spoken[-1] == "RING" and turtle.wake_event.is_set() and turtle.wake_sound, spoken

# ---- the hotkey pressed while Turtle was still thinking: the long answer is read all the same
story = "This is one sentence of a long story. " * 40
turtle.voice.speak = lambda text, on_level=None: spoken.append(text)
spoken.clear()
turtle.reminders.items = []
turtle.wake_event.set()
assert turtle.say(story) is False and "".join("".join(spoken).split()) == "".join(story.split()), spoken
assert turtle.wake_event.is_set()                    # and afterwards Turtle still listens
# an answered alarm in the middle counts also then
spoken.clear()
turtle.voice.speak = speak
assert turtle.say(story) is True and spoken[-1] == "RING" and turtle.wake_event.is_set(), spoken
# a reminder in the middle (nothing to answer): it is said, and the reading goes on to the end


def speak_and_remind(text, on_level=None):
    spoken.append(text)
    if len(spoken) == 2:
        turtle.reminders.items = [{"text": "call mom", "due": time.time() - 1}]


for pressed in (False, True):
    spoken.clear()
    turtle.voice.speak = speak_and_remind
    turtle.wake_event.set() if pressed else turtle.wake_event.clear()
    assert turtle.say(story) is False and turtle.wake_event.is_set() is pressed
    assert spoken[2] == "Reminder: call mom" and "".join("".join(spoken[:2] + spoken[3:]).split()) == "".join(story.split()), spoken

# ---- the whole way: "read this", an alarm rings in the middle, "Hey Turtle", "snooze"
spoken.clear()
turtle.voice.speak = speak
turtle.reminders.items = []
turtle.wake_event.clear()
clip.copied_text = lambda: (story, "")
script[:] = ["read this", "snooze", None]
turtle.conversation()
assert spoken.count("RING") == 1 and len(spoken) == 4 and "wake you at" in spoken[3], spoken      # two pieces, the alarm, the answer
assert [bool(i.get("snoozed")) for i in turtle.reminders.items] == [True], turtle.reminders.items
assert not turtle.wake_event.is_set() and not script, script                             # no second conversation afterwards
print("long texts and an alarm in the middle: ok")

# ---- "Um... and..." three times is no question: Turtle goes back to sleep and asks no AI
asked, turtle.say = [], lambda text, ringing=False: False
turtle.brain = types.SimpleNamespace(handle=lambda text, say_now=None: asked.append(text) or ("", False), last_source="", private=False, quiz_on=False)
turtle.reminders.items = []
turtle.wake_event.clear()
script[:] = ["Um.", "And...", "So,", "Uh.", "play some music", None]
turtle.conversation()
assert not asked, asked
script[:] = ["Um.", "And...", "What time is it?", None]
turtle.conversation()
assert asked == ["What time is it?"], asked
print("fillers are no question: ok")
