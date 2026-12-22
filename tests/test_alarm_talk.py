"""A whole alarm conversation, with pretend ears: ring, "Hey Turtle", "snooze", ring again, "turn off"."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import time
import types

import brain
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
turtle.mic = types.SimpleNamespace(clear=lambda: None)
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
