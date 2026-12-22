"""Said in one breath: "Hey Turtle, what time is it?" must not lose the words after the name."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import collections
import types

import numpy as np

import brain
import config
import listener
import main
import tools
import voice
import wake_word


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
assert len(went_on) == 20 + 7                                                      # the name and everything after it
endless = types.SimpleNamespace(read=lambda timeout=1.0: words)
assert len(listener.one_breath(endless, name)) == 510                              # never waits for ever

replay = listener.Replay(Mic([hush]), [words, words])
assert [replay.read()[0], replay.read()[0], replay.read(timeout=0)[0], replay.read(timeout=0)] == [3000, 3000, 10, None]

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
    listener.record_utterance = lambda mic, **kwargs: (mic.read(), True)[1] if heard else None
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: heard.pop(0))
    turtle.conversation(name)


talk([words] * 8, ["Hey Turtle, what time is it?"])
assert asked == ["what time is it?"] and spoken == ["Done."] and "wake" not in chimes, (asked, spoken, chimes)
talk([hush] * 8, ["What time is it?"])                          # you waited: beep and hello, as before
assert asked == ["What time is it?"] and len(spoken) == 2 and chimes[0] == "wake", (asked, spoken, chimes)
talk([words] * 8, ["Hey Turtle.", "Open Spotify."])             # only the name after all: a beep, then your question
assert asked == ["Open Spotify."] and chimes[0] == "wake" and spoken == ["Done."], (asked, spoken, chimes)

# ---- silence right after loud talking is not "someone spoke"
detector = wake_word.WakeWordDetector.__new__(wake_word.WakeWordDetector)
detector.threshold, detector.name, detector.hits = 0.9, "x", 0
detector.loud = collections.deque(maxlen=25)
detector.model = types.SimpleNamespace(predict=lambda sound: {"x": 1.0}, reset=lambda: None)     # sure of everything
assert [detector.process(frame(8000)) for _ in range(2)] == [False, True]                          # someone spoke
assert not any(detector.process(frame(0)) for _ in range(30))                                      # now only silence
print("one breath: ok")
