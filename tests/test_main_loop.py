"""The heart of Turtle with pretend ears and mouth: waking, menus, interrupting, teaching, missing speakers."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import collections
import os
import threading
import time
import types

import numpy as np

import agenda
import apps
import brain
import config
import extras
import laptop
import listener
import main
import media
import proactive
import tools
import train_wake_word
import voice
import wake_word

SOUND = np.full(config.FRAME_SAMPLES, 3000, np.int16)
agenda.pop_soon = lambda: []
proactive.nudge = lambda: None
extras.BatteryWatch = lambda: types.SimpleNamespace(check=lambda: None)
events = []


class Window:
    """Remembers what the window was told."""
    def __init__(self, name=""): self.name = name
    def emit(self, *args): events.append((self.name, args))
    def __getattr__(self, name): return Window(name)


class Mic:
    def __init__(self, frames=0): self.left, self.on_empty, self.cleared = frames, None, 0
    def clear(self): self.cleared += 1
    def restart(self): pass

    def read(self, timeout=1.0):
        if self.left:
            self.left -= 1
            return SOUND
        if self.on_empty:
            self.on_empty()


class Detector:
    """Hears "Hey Turtle" at the frames you say."""
    peak = 0.0
    def __init__(self, at=()): self.at, self.count, self.resets = set(at), 0, 0
    def reset(self): self.resets += 1

    def process(self, frame):
        self.count += 1
        return self.count in self.at


class Mouth:
    stopped = closed = speaking = False
    def __init__(self): self.said, self.steps = [], 40
    def stop(self): self.stopped = True

    def speak(self, text, on_level=None):
        self.stopped = False
        self.said.append(text)
        for _ in range(self.steps):
            if self.stopped:
                return
            on_level(0.5)
            time.sleep(0.002)


def make(frames=0, wake_at=()):
    events.clear()
    turtle = main.Assistant(Window())
    turtle.mic, turtle.detector, turtle.voice = Mic(frames), Detector(wake_at), Mouth()
    turtle.reminders = tools.Reminders()
    turtle.reminders.items = []
    turtle.brain = brain.Brain(turtle.reminders)
    turtle.voice_id = None
    return turtle


# ------------------------------------------------------------------ what the loop does with each event
real_chime, chimes = voice.play_chime, []
voice.play_chime = lambda kind="wake": chimes.append(kind)


def went(turtle):
    done = []
    turtle.mic.on_empty = lambda: setattr(turtle, "running", False)       # one round after the sound ends
    turtle.conversation = lambda before=(): done.append(("talk", len(before)))
    turtle.teach_voice = lambda count=12: done.append("teach")
    turtle.run_command = lambda text: done.append(text)
    turtle.loop()
    return done


turtle = make(frames=50, wake_at=[40])
turtle.really_said_hey_turtle = lambda frames: True
assert went(turtle) == [("talk", 30)]                                     # with the last 2.4 seconds of sound
turtle = make(frames=50, wake_at=[40])
turtle.really_said_hey_turtle = lambda frames: False
assert went(turtle) == []                                                 # a video said something like it
turtle = make(frames=50, wake_at=[40])
turtle.paused = True
assert went(turtle) == [] and turtle.detector.count == 0                  # "stop listening" really doesn't listen
turtle = make(frames=5)
turtle.wake_event.set(), turtle.teach_event.set(), turtle.commands.put("open notion"), turtle.commands.put("dance")
assert went(turtle) == ["teach", "open notion", "dance", ("talk", 0)] and not turtle.wake_event.is_set()

# ------------------------------------------------------------------ menu commands
turtle = make()
turtle.brain.handle = lambda text, say_now=None: ("It's noon.", False)
turtle.run_command("what time is it")
assert turtle.voice.said == ["It's noon."] and turtle.mic.cleared and turtle.detector.resets
assert [a[0] for n, a in events if n == "state"][-1] == "sleeping"

# ------------------------------------------------------------------ two reminders at once, and the first one fails
turtle = make()
rang = []
turtle.announce_reminder = lambda text, late=False: rang.append(text) or (1 / 0 if text == "first" else None)
turtle.ring_all([{"text": "first"}, {"text": "second"}])
assert rang == ["first", "second"], rang

# a reminder that comes due between two looks at the clock
reminders = tools.Reminders()
reminders.items = [{"text": "now", "due": 1000.0}, {"text": "a moment later", "due": 1000.5}]
ticks = iter([1000.0, 1001.0, 1002.0, 1003.0])
real_time, tools.time = tools.time, types.SimpleNamespace(time=lambda: next(ticks))
first = reminders.pop_due()
tools.time = real_time
assert [r["text"] for r in first] == ["now"] and [r["text"] for r in reminders.items] == ["a moment later"], reminders.items

# ------------------------------------------------------------------ the speakers are gone
turtle = make()
turtle.voice.speak = lambda text, on_level=None: 1 / 0
assert turtle.say("Hello") is False and ("caption", (None, "Hello")) in events
voice.sd = types.SimpleNamespace(play=lambda *a: 1 / 0, wait=lambda: None)
real_chime("wake")                                                        # must not raise

# ------------------------------------------------------------------ "Hey Turtle" while it is talking
for really, interrupted in ((True, True), (False, False)):
    turtle = make(frames=10 ** 6, wake_at=[12])
    turtle.really_said_hey_turtle = lambda sound, hint=True: really
    assert turtle.say("A long story.") is interrupted
    assert turtle.mic.cleared == (1 if interrupted else 2)                 # interrupted: the rest of your sentence is kept
turtle = make(frames=10 ** 6, wake_at=[1])
assert turtle.say("I am Turtle.") is False and turtle.detector.count == 0  # it doesn't stop itself with its own name

# ... and outside a conversation (a reminder, a routine, a menu answer, a battery warning): it stops, and then it listens
def cut_in(prepare):
    """Each conversation that follows: (how much sound of your "Hey Turtle" it got, how often the microphone was emptied)."""
    turtle, talks = make(frames=10 ** 6, wake_at=[12]), []
    turtle.really_said_hey_turtle = lambda sound, hint=True: True
    turtle.brain.handle = lambda text, say_now=None: ("It's noon.", False)
    turtle.conversation = lambda before=(): (talks.append((len(before), turtle.mic.cleared)), setattr(turtle, "running", False))
    prepare(turtle)
    threading.Timer(3, lambda: setattr(turtle, "running", False)).start()
    turtle.loop()
    return talks


due = lambda **more: lambda turtle: setattr(turtle.reminders, "items", [{"text": "call mom", "due": time.time() - 1, **more}])  # noqa: E731
for name, prepare in (("reminder", due()), ("routine", due(routine="study mode")), ("menu", lambda turtle: turtle.commands.put("what time is it"))):
    talks = cut_in(prepare)
    assert len(talks) == 1 and talks[0][0] >= 5 and talks[0][1] == 1, (name, talks)      # "Hey Turtle, snooze": your words are kept
extras.BatteryWatch = lambda: types.SimpleNamespace(check=lambda warnings=["Your battery is low."]: warnings.pop() if warnings else None)
assert len(cut_in(lambda turtle: None)) == 1
extras.BatteryWatch = lambda: types.SimpleNamespace(check=lambda: None)

# a long text goes piece by piece; an alarm rings in between; "Hey Turtle" stops the rest
long_text = " ".join(f"This is sentence number {n} of a long page." for n in range(60))
turtle = make()
turtle.voice.steps, rang = 1, []
turtle.ring = lambda reminder: rang.append(reminder["text"])
turtle.reminders.items = [{"text": "tea", "due": time.time() - 1}]
assert turtle.say(long_text) is False and len(turtle.voice.said) > 1 and rang == ["tea"], (len(turtle.voice.said), rang)
assert " ".join(" ".join(turtle.voice.said).split()) == long_text
turtle = make(frames=10 ** 6, wake_at=[5])
turtle.really_said_hey_turtle = lambda sound, hint=True: True
assert turtle.say(long_text) is True and len(turtle.voice.said) == 1

# ------------------------------------------------------------------ the hotkey
turtle = make()
turtle.voice.speaking = True
turtle.hotkey_pressed()
assert turtle.voice.stopped and not turtle.wake_event.is_set()             # it was talking: hush
turtle.voice.speaking = False
turtle.hotkey_pressed()
assert turtle.wake_event.is_set()


def talk(steps, needs_name=True):
    """One conversation; each step is what you say, or something that happens and then what you say."""
    turtle, asked = make(), []
    config.GREET_ON_WAKE, config.FOLLOW_UPS_NEED_NAME, config.MAX_FOLLOW_UPS = False, needs_name, 6
    turtle.knows_voice = lambda: False
    turtle.brain.handle = lambda text, say_now=None: (asked.append(text), ("Done.", False))[1]
    steps = list(steps)

    def record(mic, **kwargs):
        step = steps.pop(0) if steps else None
        return step(turtle) if callable(step) else step
    listener.record_utterance = record
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: audio)
    turtle.conversation()
    return asked, turtle


press = lambda words: lambda turtle: turtle.hotkey_pressed() or words  # noqa: E731
asked, turtle = talk([press("what time is it"), None])
assert asked == ["what time is it"] and not turtle.wake_event.is_set()     # no second conversation afterwards
assert talk([press("what time is it"), "and the weather"])[0] == ["what time is it"]      # nor does it open the next one
assert talk(["what time is it", "and the weather"])[0] == ["what time is it"]            # a follow-up needs the name
assert talk(["what time is it", "Turtle, and the weather"])[0] == ["what time is it", "and the weather"]
assert talk(["um", "hmm", "open notion"])[0] == ["open notion"]
assert len(talk([f"Turtle, question {n}" for n in range(20)])[0]) == 7     # it can't be kept talking for ever

asked, steps = [], ["what time is it", "and the weather", None]            # the hotkey while it was thinking
turtle = make()
turtle.knows_voice = lambda: False
turtle.brain.handle = lambda text, say_now=None: (asked.append(text), len(asked) == 1 and turtle.wake_event.set(), ("Done.", False))[2]
listener.record_utterance = lambda mic, **kwargs: steps.pop(0)
turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: audio)
turtle.conversation()
assert asked == ["what time is it", "and the weather"], asked              # pressed it: no name needed

# ------------------------------------------------------------------ the hotkey says nothing about whose voice comes next
import pc  # noqa: E402

real_locked = pc.locked


def spoken(mine, locked=False, guarded=False, before=(), steps=("read my notes",), key_later=False):
    """What Turtle answers when it has learned your voice; mine: is this your voice?"""
    turtle, asked, steps = make(), [], [*steps]
    turtle.knows_voice, turtle.is_my_voice, turtle.guarded = lambda: True, lambda audio, follow_up=False: mine, lambda: guarded
    turtle.brain.handle = lambda text, say_now=None: (asked.append(text), key_later and turtle.wake_event.set(), ("Done.", not key_later))[2]
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: audio)
    pc.locked, listener.one_breath = lambda: locked, lambda mic, before: None

    def record(mic, **kwargs):
        step = steps.pop(0) if steps else None
        return step(turtle) if callable(step) else step
    listener.record_utterance = record
    turtle.conversation(before)
    return asked


for locked, guarded in ((True, False), (False, True)):                     # pressed a moment before the guard locked it
    assert spoken(False, locked, guarded) == [], (locked, guarded)
    assert spoken(True, locked, guarded) == ["read my notes"], (locked, guarded)
    assert spoken(False, locked, guarded, before=[SOUND]) == ["read my notes"]       # your "Hey Turtle" was checked just now
    assert spoken(False, locked, guarded, before=[SOUND], steps=[press("read my notes")]) == ["read my notes"]     # and the key changes nothing about that
assert spoken(False, True, before=[SOUND], steps=["what time is it", "read my notes"], key_later=True) == ["what time is it"]       # pressed in between
assert spoken(False) == ["read my notes"]                                  # you sit at the open laptop: the key is enough
pc.locked = real_locked

# ------------------------------------------------------------------ teaching your voice
saved, trained = [], []
train_wake_word.save_wav = lambda path, audio: saved.append(path.name)
train_wake_word.retrain = lambda: trained.append(True)
wake_word.WakeWordDetector = Detector
real_main_time = main.time
for heard, wanted in ((3, "I didn't get enough recordings"), (5, "All done")):
    saved.clear(), trained.clear()
    turtle = make(frames=10 ** 6)
    turtle.voice.steps = 0
    turtle.voice_id = types.SimpleNamespace(enroll_from_folder=lambda folder: 5, voiceprint=None)
    left = [heard]

    def record(mic, **kwargs):
        left[0] -= 1
        return SOUND if left[0] >= 0 else None
    listener.record_utterance = record
    now = [0.0]
    main.time = types.SimpleNamespace(time=lambda: now.__setitem__(0, now[0] + 0.5) or now[0])
    turtle.teach_voice(count=6)
    main.time = real_main_time
    assert wanted in turtle.voice.said[-1], turtle.voice.said[-1]
    assert len(saved) == heard + 1 and bool(trained) == (heard >= 4), (saved, trained)
    assert [a[0] for n, a in events if n == "state"][-1] == "sleeping"

# ------------------------------------------------------------------ which brain answers
warmed = []
brain.warm_up_ollama = lambda: warmed.append(True)
for status, ready in (("ok", True), ("not logged in", False)):
    warmed.clear()
    turtle = make()
    brain.claude_status, brain.internet_available = lambda: status, lambda: True
    turtle.check_brains()
    assert turtle.claude_ready is ready and bool(warmed) is not ready
    assert turtle.facts() == {"core": "Claude" if ready else "Offline AI", "voice": "Off", "online": "Connected"}

# Turtle starts together with Windows, before the Wi-Fi is there: that is no reason to say "log in"
for comes_after, status, told in ((3, "ok", 0), (10 ** 6, "ok", 0), (3, "not logged in", 1)):
    warmed.clear()
    turtle, looks, waited = make(), [], []
    before = len([1 for n, _ in events if n == "notify"])
    brain.internet_available = lambda: looks.append(1) or len(looks) > comes_after
    brain.claude_status = lambda: status if len(looks) > comes_after else "no answer in 25 seconds"
    main.time = types.SimpleNamespace(time=real_main_time.time, sleep=waited.append)
    turtle.check_brains()
    main.time = real_main_time
    assert turtle.claude_ready is (status == "ok" and comes_after == 3), (comes_after, status)
    assert len([1 for n, _ in events if n == "notify"]) - before == told, (comes_after, status)
    assert warmed and 0 < sum(waited) < 3600, waited             # the offline AI is ready meanwhile
brain.internet_available = lambda: True
turtle = make()                                                   # it answered after all: the window says so
turtle.brain.last_source, turtle.brain.claude_skip_until = "claude", 0
assert turtle.facts()["core"] == "Claude"

# ------------------------------------------------------------------ brightness and Spotify say what really happened
answers = iter(["50", ""])
laptop._powershell = lambda command: next(answers)
assert laptop.change_brightness(10).startswith("Sorry")
answers = iter(["50", "done"])
assert laptop.change_brightness(10) == "Brighter."


def not_installed(target, *args):
    raise OSError("no program for spotify:")


real_start, os.startfile = os.startfile, not_installed
media.spotify_title, media._wait_for_spotify = lambda: None, lambda seconds=12: False
media.find_spotify_track = lambda query: ("a" * 22, "Believer")
media.find_youtube_video = lambda query: "https://www.youtube.com/watch?v=abcdefghijk"
assert media.play_music("believer") == "Playing believer on YouTube."
assert media.play_music("").startswith("Sorry")
opened, pressed, real_key = [], [], media.media_key
media.os.startfile, media.media_key = opened.append, pressed.append                    # it is asked to open, but it never comes
assert "didn't open" in media.play_music("") and opened == ["spotify:"] and pressed == [], (opened, pressed)       # a press would stop the video in Chrome
assert "didn't open" in media.play_music("believer") and pressed == []
media.media_key = real_key
os.startfile = real_start
print("main loop: ok")
