"""Said in one breath: "Hey Turtle, what time is it?" must not lose the words after the name."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import collections
import time
import types

import numpy as np

import agenda
import brain
import config
import extras
import listener
import main
import proactive
import tools
import voice
import wake_word


agenda.pop_soon, proactive.nudge = lambda: [], lambda: None
extras.BatteryWatch = lambda: types.SimpleNamespace(check=lambda: None)


def frame(level):
    return np.full(config.FRAME_SAMPLES, level, np.int16)


class Mic:
    def __init__(self, frames=()): self.frames = collections.deque(frames)
    def read(self, timeout=1.0): return self.frames.popleft() if self.frames else None
    def clear(self): self.frames.clear()


# ---- did you go on talking? (pretend: anything louder than 100 sounds like speech)
listener.is_talking = lambda sound, vad: listener.strength(sound) > 100
name, words, hush, music = [frame(3000)] * 10, frame(3000), frame(10), frame(400)
assert listener.one_breath(Mic([words] * 3 + [hush] * 9), name) is None            # the end of "Turtle"
assert listener.one_breath(Mic([hush] * 12), name) is None
assert listener.one_breath(Mic([]), name) is None
assert listener.one_breath(Mic([music] * 12), name) is None                        # quiet music is not you
went_on = listener.one_breath(Mic([hush] * 2 + [words] * 5), [hush] * 30 + name)
assert len(went_on) == 13 + 7, len(went_on)                                       # a little silence, the name and everything after it
class Late(Mic):
    """The rest of the word comes only when Turtle waits for it."""
    def __init__(self, now, later): super().__init__(now); self.later = collections.deque(later)
    def read(self, timeout=1.0): return (super().read(), 0)[0] if self.frames else (self.later.popleft() if timeout and self.later else None)


assert len(listener.one_breath(Late([hush] * 6 + [words] * 2, [words] * 9), name)) == 10 + 10      # waited for two more
late = Late([words] * 2 + [hush] * 6, [words] * 9)
assert listener.one_breath(late, name) is None and len(late.later) == 9                           # finished talking: no waiting
endless = types.SimpleNamespace(read=lambda timeout=1.0: words)
assert len(listener.one_breath(endless, name)) == 510                              # never waits for ever

replay = listener.Replay(Mic([hush]), [words, words])
assert [replay.read()[0], replay.read()[0], replay.read(timeout=0)[0], replay.read(timeout=0)] == [3000, 3000, 10, None]

# "...see you later." (a pause) "Hey Turtle, stop": what you said to someone else is left out
chat = [words] * 6 + [hush] * 8 + [frame(2999)] * 5
assert [f[0] for f in listener.one_breath(Mic([words] * 6), chat)][:3] == [10, 10, 10]
assert not any(f[0] == 3000 for f in listener.one_breath(Mic([frame(2998)] * 6), chat))
assert len(listener.just_the_name([hush] * 3 + [words] * 4 + [hush] * 2 + [words] * 4 + [hush] * 3, None)) == 16      # "Hey... Turtle" stays whole

# ---- the words after the name
for said, wanted in (("Hey Turtle, what time is it?", "what time is it?"), ("Hey turtle what time is it", "what time is it"),
                     ("See you later. Hey Turtle, stop.", "stop."), ("Hey Turtle.", ""), ("Turtle", ""),
                     ("What time is it?", "What time is it?")):
    assert main.after_the_name(said) == wanted, (said, main.after_the_name(said))


# ---- the whole conversation
class Window:
    def emit(self, *args): pass
    def __getattr__(self, name): return self


chimes, spoken, asked = [], [], []
voice.play_chime = lambda kind="wake": chimes.append(kind)
config.GREET_ON_WAKE = True


def talk(after, heard):
    """Turtle was woken; `after` is the sound since then, `heard` what speech recognition makes of each recording."""
    chimes.clear(), spoken.clear(), asked.clear()
    turtle = main.Assistant(Window())
    turtle.reminders = tools.Reminders()
    turtle.mic = Mic(after)
    turtle.knows_voice = lambda: False
    turtle.is_my_voice = lambda audio, follow_up=False: True
    turtle.say = lambda text, ringing=False: spoken.append(text) and False
    turtle.brain = brain.Brain(turtle.reminders)
    turtle.brain.handle = lambda text, say_now=None: (asked.append(text), ("Done.", True))[1]
    heard = list(heard)
    listener.record_utterance = lambda mic, **kwargs: (mic.frames.clear(), True)[1] if heard else None
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: heard.pop(0))
    turtle.conversation(name)


talk([words] * 8, ["Hey Turtle, what time is it?"])
assert asked == ["what time is it?"] and spoken == ["Done."] and "wake" not in chimes, (asked, spoken, chimes)
talk([hush] * 8, ["What time is it?"])                          # you waited: beep and hello, as before
assert asked == ["What time is it?"] and len(spoken) == 2 and chimes[0] == "wake", (asked, spoken, chimes)
talk([words] * 8, ["Hey Turtle.", "Open Spotify."])             # only the name after all: a beep, then your question
assert asked == ["Open Spotify."] and chimes[0] == "wake" and spoken == ["Done."], (asked, spoken, chimes)

# a pause after the name: what was already said after it is not thrown away
played = []


def two_parts(mic, **kwargs):
    """Like the real one: stops at a pause, here after 12 sounds."""
    got = [mic.read(timeout=0) for _ in range(12)]
    played.append(sum(f is not None for f in got))
    return True if played[-1] else None


# ---- "Hey Turtle, snooze" to a ringing alarm, with the real say()
class Mouth:
    stopped = closed = speaking = False
    def stop(self): self.stopped = True
    def speak(self, text, on_level=None): spoken.append(text)

    def ring(self, on_level=None, seconds=600):
        self.stopped = False
        self.on_ring()                                          # you speak only once it rings
        for _ in range(2000):
            if self.stopped:
                return
            on_level(0.5)
            time.sleep(0.001)


def alarm(after, heard, in_conversation):
    chimes.clear(), spoken.clear(), asked.clear()
    turtle = main.Assistant(Window())
    turtle.reminders, turtle.mic, turtle.voice = tools.Reminders(), Mic(), Mouth()
    turtle.reminders.items = []
    turtle.voice.on_ring = lambda: turtle.mic.frames.extend(name + after)
    count = [0]
    turtle.detector = types.SimpleNamespace(reset=lambda: None, process=lambda f: count.__setitem__(0, count[0] + 1) or count[0] == 10)
    turtle.really_said_hey_turtle = lambda sound, hint=True: True
    turtle.knows_voice, turtle.voice_id = lambda: False, None
    turtle.brain = brain.Brain(turtle.reminders)
    turtle.brain.handle = lambda text, say_now=None: (asked.append(text), ("Done.", True))[1]
    heard = list(heard)
    listener.record_utterance = lambda mic, **kwargs: (mic.frames.clear(), True)[1] if heard else None
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: heard.pop(0))
    turtle.reminders.items = [{"text": "Wake up! It's your alarm", "due": time.time() - 1}]
    if in_conversation:
        turtle.conversation()
    else:
        read = turtle.mic.read
        turtle.mic.read = lambda timeout=1.0: read(timeout) if turtle.mic.frames or asked == [] else setattr(turtle, "running", False)
        turtle.loop()
    return turtle


config.GREET_ON_WAKE = False
for in_conversation in (False, True):
    turtle = alarm([words] * 8, ["Hey Turtle, snooze."], in_conversation)
    assert asked == ["snooze."] and turtle.wake_sound == (), (in_conversation, asked)
    assert ("wake" in chimes) is in_conversation, chimes          # in the loop: no beep over your words
    alarm([hush] * 8, ["Snooze."], in_conversation)              # you waited for the beep
    assert asked == ["Snooze."] and "wake" in chimes, (in_conversation, asked, chimes)

# ---- an alarm in the middle of a one-breath command: the cut-off first half is not carried out
turtle = main.Assistant(Window())
turtle.reminders, turtle.mic, turtle.detector = tools.Reminders(), Mic([words] * 8), None
turtle.reminders.items, given, said = [], [], []
turtle.ring = lambda reminder: said.append(reminder["text"]) or turtle.mic.frames.extend([words] * 5)      # its own voice


def cut_off(mic, **kwargs):
    given.append(len(mic.frames) + len(mic.mic.frames))
    if len(given) == 1:
        turtle.reminders.items = [{"text": "tea", "due": time.time() - 1}]


listener.record_utterance = cut_off
turtle.conversation(name)
assert said == ["tea"] and given == [18, 0], (said, given)

# ---- a pause of a second after the name: the question that followed it is still heard
turtle = main.Assistant(Window())
turtle.reminders, turtle.mic, turtle.detector = tools.Reminders(), Mic([hush] * 12 + [words] * 8), None
turtle.reminders.items, asked[:], chimes[:] = [], [], []
turtle.knows_voice = lambda: False
turtle.brain = brain.Brain(turtle.reminders)
turtle.brain.handle = lambda text, say_now=None: (asked.append(text), ("", True))[1]
heard = ["Hey Turtle.", "What time is it?"]
listener.record_utterance = two_parts
turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: heard.pop(0))
turtle.conversation(name)
assert asked == ["What time is it?"] and "wake" not in chimes and played == [12, 12], (asked, chimes, played)
assert not listener.Replay(Mic(), [hush] * 20).more_to_come()         # only silence left: then it does beep

# ---- silence right after loud talking is not "someone spoke"
detector = wake_word.WakeWordDetector.__new__(wake_word.WakeWordDetector)
detector.threshold, detector.name, detector.hits = 0.9, "x", 0
detector.loud, detector.around = collections.deque(maxlen=25), collections.deque(maxlen=50)
detector.model = types.SimpleNamespace(predict=lambda sound: {"x": 1.0}, reset=lambda: None)     # sure of everything
def voice_like(level):
    """A sound with the pitch of a voice (125 Hz and its overtones)."""
    t = np.arange(1280) / 16000
    return (sum(np.sin(2 * np.pi * 125 * k * t) / k for k in range(1, 9)) * level).astype(np.int16)


assert not any(detector.process(frame(5)) for _ in range(20))                                      # a quiet room
assert not any(detector.process(np.random.default_rng(i).normal(0, 3000, 1280).astype(np.int16)) for i in range(5))       # a door slams
assert not any(detector.process(frame(5)) for _ in range(50))
assert [detector.process(voice_like(8000)) for _ in range(2)] == [False, True]                     # someone spoke
assert not any(detector.process(frame(0)) for _ in range(30))                                      # now only silence
assert not any([detector.process(frame(900)) for _ in range(150)][50:])                            # a fan that goes on and on
assert any(detector.process(voice_like(5000)) for _ in range(3))                                   # someone speaks over the fan


def hiss(level, seed):
    return np.random.default_rng(seed).normal(0, level, 1280).astype(np.int16)


def shout_after(sounds) -> bool:
    """After these sounds something loud without a clear pitch: is that taken for a call?"""
    detector.reset(), detector.around.clear()
    for sound in sounds:
        detector.process(sound)
    return any(detector.process(hiss(4000, i)) for i in range(3))


assert shout_after([hiss(1500, i) for i in range(60)])                                 # over a vacuum cleaner a voice has no clear pitch
assert not shout_after([hiss(200, i) for i in range(60)])                              # over a fan it does
assert not shout_after([hiss(4000 if i % 2 else 700, i) for i in range(60)])           # loud fast typing isn't a vacuum cleaner
print("one breath: ok")
