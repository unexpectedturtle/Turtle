"""tests/test_sound_and_start.py - headphones that go away, a sound library that would not start, alarms during the voice lesson, a failed start."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import sys
import threading
import time
import types

from pathlib import Path

import audio
import main
import tools
import voice

# headphones gone: the first try fails, Turtle looks for the devices again, and the second one works
tries = []


def stream(**_):
    tries.append(1)
    if len(tries) == 1:
        raise OSError("device gone")
    return "speakers"


real_sd = voice.sd
voice.sd = types.SimpleNamespace(OutputStream=stream)
talker = voice.Voice.__new__(voice.Voice)
talker.renew = lambda: True
assert talker._speakers(22050) == "speakers" and len(tries) == 2
tries.clear()
talker.renew = lambda: False
try:
    talker._speakers(22050)
    raise SystemExit("must fail when nothing could be looked for")
except OSError:
    pass
voice.sd = real_sd

# the sound library was closed half-way: the next try still opens it
done = []


def not_open():
    raise RuntimeError("not initialized")


real_sd, audio.sd = audio.sd, types.SimpleNamespace(_terminate=not_open, _initialize=lambda: done.append("open"))
mic = audio.Microphone.__new__(audio.Microphone)
mic.stop, mic.start = lambda: None, lambda: done.append("start")
mic.restart()
assert done == ["open", "start"], done
audio.sd = real_sd


class Signals:
    """Every signal of the bridge, written down."""
    def __init__(self):
        self.sent = []

    def __getattr__(self, name):
        return types.SimpleNamespace(emit=lambda *a: self.sent.append((name, *a)))


def assistant():
    made = main.Assistant.__new__(main.Assistant)
    threading.Thread.__init__(made, daemon=True)
    made.bridge, made.running, made.voice, made.mic, made.detector, made.voice_id = Signals(), True, None, None, None, None
    made.guarded = lambda: False
    made.reminders = made.brain = None
    return made


# only its own thread may close the sound
one = assistant()
one.mic = types.SimpleNamespace(restart=lambda: done.append("restart"))
assert one.look_for_speakers() is False and "restart" not in done

# a start that fails: reminders still reach the screen and the phone, and the brain is there for the bot
two = assistant()


def broken():
    two.reminders = tools.Reminders()
    two.reminders.add("Take the pizza out", minutes=0.01)
    raise MemoryError("the voice")


two.load = broken
# (load() itself makes them before anything that can fail)
source = Path(main.__file__).read_text("utf-8")
assert source.index("self.reminders = tools.Reminders()") < source.index("blocked = compat.load_patiently(")
to_phone = []
tools.UI_HOOKS["phone"] = lambda words, only_if_all: to_phone.append(words)
two.start()
until = time.monotonic() + 15
while not to_phone and time.monotonic() < until:
    time.sleep(0.1)
two.running = False
assert to_phone and "pizza" in to_phone[0] and two.brain, (to_phone, two.bridge.sent[-3:])
assert any(s[0] == "notify" and "pizza" in str(s) for s in two.bridge.sent)

# a timed routine that comes due without a voice is carried out, not only shown
ran = []
real_routine, tools.run_due_routine = tools.run_due_routine, lambda reminder, reminders: ran.append(reminder["routine"]) or "Work mode is on."
two.reminders = types.SimpleNamespace(pop_due=lambda: [{"text": "Work mode", "routine": "work mode"}])
two.show_due()
assert ran == ["work mode"] and two.bridge.sent[-1] == ("notify", main.config.NAME, "Work mode is on."), two.bridge.sent[-1]
tools.run_due_routine = real_routine

# the voice lesson: an alarm that comes due rings between the recordings, and also while it trains
three = assistant()
rang, due = [], [["first"], [], ["second"]]
three.reminders = types.SimpleNamespace(pop_due=lambda: due.pop(0) if due else [])
three.ring_all = lambda items: rang.extend(items)
three.say = lambda words, **_: rang.append(words)
three.mic = types.SimpleNamespace(clear=lambda: None, read=lambda timeout: None)


def fail():
    time.sleep(0.2)
    raise RuntimeError("no memory")


import listener
listener.record_utterance = lambda *a, **k: [0]
voice.play_chime = lambda *a: None
sys.modules["train_wake_word"] = types.SimpleNamespace(save_wav=lambda *a: None, POSITIVE=main.config.DATA_DIR, USER_DIR=main.config.DATA_DIR, retrain=fail)
clock, real_time = [time.time()], time.time
main.time = types.SimpleNamespace(**{**vars(time), "time": lambda: clock.__setitem__(0, clock[0] + 5) or clock[0]})
three.teach_voice(count=4)
main.time = time
assert "first" in rang and "second" in rang, rang
assert "couldn't learn it" in rang[-1] and three.bridge.sent[-1][0] == "status" and "Ready" in three.bridge.sent[-1][1]
print("sound and start ok")
