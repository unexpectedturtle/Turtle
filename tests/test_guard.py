"""tests/test_guard.py - "guard my laptop": who counts as a stranger, what happens then, and in which order. Pretend hands, clock, camera and phone."""

import isolate

import threading
import time

import requests

import brain
import camera
import config
import guard
import pc
import phone_files
import telegram_bot
import tools

clock, tick, state = [1000.0], [5000], {"locked": False, "busy": False}
guard.Guard.clock = staticmethod(lambda: clock[0])
guard.Guard.now = staticmethod(lambda: 1_700_000_000 + clock[0])
pc.last_input, pc.locked, pc.busy_screen = lambda: tick[0], lambda: state["locked"], lambda: state["busy"]
happened, told = [], []


class Bot:
    on = True

    def reachable(self):
        return self.on

    def tell(self, words, **more):
        happened.append("message")
        told.append(words)

    def send_pictures(self, pictures):
        happened.append(("pictures", [name for name, content, kind in pictures]))


phone_files.whole_screen = lambda: happened.append("screen") or b"png"
camera.photo = lambda seconds=8: happened.append("camera") or b"jpg"


def lock():
    happened.append("lock")
    return "Locking your laptop."


pc.lock = lock
bot = Bot()
real_boot = guard.Guard.booted; guard.Guard.booted = staticmethod(lambda: 0)
watch = guard.Guard(lambda: bot)
telegram_bot.change(owner=1, phone_control=True, phone_files=True)
ALL = ["message", "camera", "screen", "lock", ("pictures", ["screen.png", "photo.jpg"])]


def passes(seconds, touch=False):
    """So much time, looked at every 5 seconds; touch: with a hand on the mouse all the time."""
    end = clock[0] + seconds
    while clock[0] < end:
        clock[0] = min(end, clock[0] + 5)
        if touch:
            tick[0] += 5000
        watch.look()


def touched():
    happened.clear()
    told.clear()
    clock[0] += 0.5
    tick[0] += 1000
    watch.look()
    return list(happened)


def signs_in():
    state["locked"] = True
    passes(5)
    tick[0] += 100                                      # the password is typed on the sign-in screen
    watch.look()
    state["locked"] = False
    tick[0] += 100                                      # Enter
    watch.look()


# ---- by itself, after 30 minutes without a touch
passes(29 * 60)
assert touched() == []                                  # 29 minutes: still you
passes(31 * 60)
assert touched() == ALL and "Someone is using your laptop" in told[0] and "let my phone" not in told[0], (happened, told)
state["locked"] = True
passes(3600)
assert touched() == []                                  # locked: nothing more to protect, and one alert is enough
signs_in()
assert not happened and touched() == []                 # your password: it is you
passes(20 * 60, touch=True)
assert touched() == []                                  # working all the time
passes(31 * 60)
assert touched() == ALL
signs_in()

# ---- a film in full screen is no absence, but "guard my laptop" is stricter than that
state["busy"] = True
passes(3 * 3600)
assert touched() == []
passes(3 * 3600)
state["busy"] = False
passes(60)
assert touched() == []                                  # the film is over, and you take the mouse

# ---- Turtle's own key presses (volume from your phone) are nobody's hand, and don't start the 30 minutes again
passes(29 * 60)
real_own = pc.is_own_input
pc.is_own_input = lambda moment: True
assert touched() == []
pc.is_own_input = lambda moment: False
passes(2 * 60)
pc.is_own_input = lambda moment: True
assert touched() == [] and watch.armed
pc.is_own_input = lambda moment: False
assert touched() == ALL
signs_in()

# ---- the real check behind that
pc.is_own_input = real_own
ticks = [10_000]
kernel = pc.ctypes.windll.kernel32
real_ticks, kernel.GetTickCount = kernel.GetTickCount, lambda: ticks[0]
try:
    with pc.own_keys():
        ticks[0] += 30
    for moment, own in ((10_000, True), (9_985, True), (10_030, True), (10_100, True), (10_900, False), (9_000, False)):
        assert pc.is_own_input(moment) is own, moment
    ticks[0] = 0xFFFFFFF0                               # Windows' clock starts again after 49 days
    with pc.own_keys():
        ticks[0] = 5
    assert pc.is_own_input(2) and pc.is_own_input(0xFFFFFFF5) and not pc.is_own_input(5000) and not pc.is_own_input(0xFFFFF000)
finally:
    kernel.GetTickCount = real_ticks
import laptop
import media
marks = []


class Marked:
    def __enter__(self): marks.append(len(isolate.touched))
    def __exit__(self, *args): marks.append(len(isolate.touched))


real_keys, pc.own_keys = pc.own_keys, Marked
for press in (lambda: media.media_key("next"), lambda: laptop._press(0xAF), pc.screenshot, pc.show_desktop):
    marks.clear()
    before = len(isolate.touched)
    press()
    assert marks[0] == before and marks[-1] == len(isolate.touched) > before, marks
pc.own_keys = real_keys
pc.is_own_input = lambda moment: False

# ---- "guard my laptop": now
say = lambda words, phone=False: watch.run({**guard.parse(words), **({"phone": True} if phone else {})})
assert "I'm guarding your laptop." in say("Guard my laptop") and "photo" in say("guard my laptop")
# it doesn't start at the first moment, so it says when: "/guard" and then moving the mouse at once did nothing, and looked broken
assert "10 seconds without a touch" in say("guard my laptop") and "1 minute" in say("guard my laptop for 2 hours")
passes(5, touch=True)
assert touched() == []                                  # you are still packing up
passes(12)
assert touched() == ALL and watch.watching()            # it goes on until you sign in
signs_in()
assert not watch.watching() and touched() == []
say("guard my laptop")
passes(70, touch=True)                                  # someone who never lets go: it starts after a minute at the latest
assert "lock" in happened
signs_in()

# ---- for two hours, then the 30 minutes again
assert "for 2 hours" in say("guard my laptop for 2 hours")
passes(119 * 60)
state["busy"] = True
assert touched() == ALL                                 # also during a film
state["busy"] = False
passes(2 * 60)
assert not watch.watching() and touched() == []
assert "24 hours" in say("guard my laptop for 90 hours") and not watch.watching()

# ---- switched off while it is on: only by you
say("guard my laptop")
assert "stopped" in say("stop guarding my laptop")      # nobody has left yet
say("guard my laptop")
passes(20)
assert say("stop guarding my laptop") == guard.NOT_BY_VOICE and say("turn off the guard") == guard.NOT_BY_VOICE and say("set the guard to 4 hours") == guard.NOT_BY_VOICE
assert say("guard my laptop for one minute") == guard.NOT_BY_VOICE and watch.held()      # that would end it after a minute
assert touched() == ALL
state["locked"] = True
passes(5)
assert say("turn off the guard") == guard.NOT_BY_VOICE and guard.saved()["on"]             # nor at the sign-in screen
signs_in()
say("guard my laptop")
passes(20)
watch.knows_voice = lambda: True                        # it only listens to your own voice
assert "stopped" in say("I'm back") and touched() == []
watch.knows_voice = lambda: False
say("guard my laptop")
passes(20)
assert "stopped" in say("stop guarding my laptop", phone=True) and touched() == []
assert guard.parse("I'm back") is None                  # nothing to stop: just talk
passes(31 * 60)
watch.here()                                            # your own voice at the laptop
assert touched() == []

# ---- the time, on and off, and after a restart
assert "10 minutes" in say("set the guard to 10 minutes")
passes(11 * 60)
assert touched() == ALL
signs_in()
assert "off" in say("turn off the guard")
passes(3600)
assert touched() == [] and "off" in say("is the guard on")
assert "10 minutes" in say("turn on the guard") and "10 minutes" in say("is the guard on")
say("guard my laptop")
again = guard.Guard(lambda: bot)
assert again.watching() and again.state["minutes"] == 10
guard.Guard.booted = staticmethod(lambda: guard.Guard.now() + 1)
assert not guard.Guard(lambda: bot).watching() and not guard.saved()["until"]             # the laptop was started again: you signed in
assert 0 < time.time() - real_boot() < 400 * 86400
guard.Guard.booted = staticmethod(lambda: 0)
watch = guard.Guard(lambda: bot)
say("guard my laptop")
say("stop guarding", phone=True)
watch = guard.Guard(lambda: bot)
for damaged in ('{"minutes": "x", "until": "y", "on": 1}', "[1]", "{", '{"minutes": 1e999, "until": null}', '{"minutes": -5}'):
    guard.FILE.write_text(damaged, "utf-8")
    assert {k: v for k, v in guard.saved().items() if k != "asked"} == {"on": True, "minutes": 30, "until": 0}, (damaged, guard.saved())
guard.FILE.unlink()
watch = guard.Guard(lambda: bot)

# ---- no phone linked: it does nothing by itself, and says why it can't
bot.on = False
passes(3600)
assert touched() == [] and say("guard my laptop") == guard.NEEDS_BOT and not watch.watching()
bot.on = True
passes(3600)
watch.bot = lambda: None
passes(10)
assert touched() == []
watch.bot = lambda: bot

# ---- whatever goes wrong, the laptop is locked
def broken(*args, **kwargs):
    raise OSError("broken")


for what in ("screen", "camera", "both", "phone"):
    passes(3600)
    good = phone_files.whole_screen, camera.photo, bot.tell
    if what in ("screen", "both"):
        phone_files.whole_screen = broken
    if what in ("camera", "both"):
        camera.photo = lambda seconds: b""
    if what == "phone":
        Bot.tell, kept = (lambda self, words, **more: broken()), Bot.tell
    try:
        touched()
    except OSError:
        pass
    assert "lock" in happened, (what, happened)
    if what != "phone":
        assert ("take a picture of the screen" in told[-1]) is (what != "camera") and ("photo from the camera" in told[-1]) is (what != "screen"), (what, told)
    else:
        assert ("pictures", ["screen.png", "photo.jpg"]) in happened
    phone_files.whole_screen, camera.photo = good[:2]
    if what == "phone":
        Bot.tell = kept
    signs_in()
passes(3600)
pc.lock = lambda: happened.append("lock") or "I couldn't lock the laptop."
touched()
assert "couldn't lock" in told[-1]
passes(200)
assert touched() == []                                  # one alert, not one every few seconds
assert "off" in say("turn off the guard")
passes(3600)
assert touched() == []                                  # off is off, also then
say("turn on the guard")
passes(3600)
pc.lock = lambda: happened.append(("held", watch.held())) or "I couldn't lock the laptop."
assert ("held", True) in touched() and not watch.held()                                   # not by voice either in the seconds before the lock
passes(310)
pc.lock = lock
assert "lock" in touched()                              # but not 30 free minutes either

# ---- a camera that hangs doesn't hold up the lock
signs_in()
passes(3600)
good, release = camera.photo, threading.Event()
camera.photo = lambda seconds: (release.wait(5), b"late")[1]
guard.LOCK_AFTER, real_wait = 0.1, guard.LOCK_AFTER
pc.lock = lambda: (happened.append("lock"), release.set(), "Locking your laptop.")[2]
begun = time.monotonic()
assert touched()[-2:] == ["lock", ("pictures", ["screen.png", "photo.jpg"])] and time.monotonic() - begun < 2
camera.photo, pc.lock, guard.LOCK_AFTER = good, lock, real_wait

# ---- the pictures only if your phone may have them
signs_in()
for control, files, expect in ((False, False, ["message", "lock", ("pictures", [])]), (False, True, ["message", "screen", "lock", ("pictures", ["screen.png"])]),
                               (True, False, ["message", "camera", "lock", ("pictures", ["photo.jpg"])])):
    telegram_bot.change(phone_control=control, phone_files=files)
    passes(3600)
    assert touched() == expect and ("let my phone control my laptop" in told[0]) is not control, (control, files, happened, told)
    signs_in()
telegram_bot.change(phone_control=True, phone_files=True)

# ---- the sentences
for words, do, minutes in (("Guard my laptop", "watch", None), ("guard my laptop for 2 hours", "watch", 120), ("Guard my laptop for two hours, please.", "watch", 120), ("guard my laptop for half an hour", "watch", 30),
                           ("Look after my laptop", "watch", None), ("I'm going away, look after my laptop", "watch", None), ("I\u2019m leaving. Guard my laptop.", "watch", None),
                           ("I'm going away for a while, so please keep an eye on my laptop", "watch", None), ("Hey Turtle, guard my laptop while I'm away", "watch", None),
                           ("watch my laptop until I'm back", "watch", None), ("start guarding", "watch", None), ("Can you guard the laptop for 45 minutes?", "watch", 45), ("guard my laptop for an hour and a half", "watch", 90),
                           ("set the guard to 10 minutes", "minutes", 10), ("change the guard time to 45 minutes", "minutes", 45), ("Set the guard timer to one hour", "minutes", 60), ("guard my laptop after 20 minutes", "minutes", 20),
                           ("turn off the guard", "off", None), ("turn the guard off", "off", None), ("switch on the security system", "on", None), ("always guard my laptop", "on", None), ("don't guard my laptop anymore", "off", None),
                           ("stop guarding my laptop", "stop", None), ("guard my laptop for 1.5 hours", "watch", 90), ("is the guard on?", "status", None), ("are you guarding my laptop", "status", None)):
    for remote in (False, True):
        got = tools.quick_reply(words, remote=remote)
        assert got == ("", [{"type": "guard", "do": do, **({"minutes": minutes} if minutes else {})}]), (words, got)
both = tools.quick_reply("guard my laptop and set the volume to 0")
assert [a["type"] for a in both[1]] == ["guard", "laptop"], both
for words in ("stop watching", "stop protecting", "stop looking after", "remind me to guard my laptop", "don't guard my laptop", "how do I guard my laptop", "I'm going away", "I'm leaving", "watch a movie", "what is a security guard", "look after my dog", "guard",
              "is my laptop safe", "protect my files", "watch my laptop screen", "who guards the president", "set a timer for 10 minutes", "add guard my laptop to my to-do list"):
    got = tools.quick_reply(words)
    assert not got or not any(a["type"] == "guard" and a["do"] != ("off" if words.startswith("don't") else "") for a in got[1]), (words, got)

# ---- from the phone also without "control my laptop"; never on the AI's idea; the "/" command
brain.internet_available = lambda timeout=1.5: False
telegram_bot.change(phone_control=False)
tools.UI_HOOKS["guard"] = watch.run
real_bot = telegram_bot.Bot(tools.Reminders())
for words, answer in (("/guard 2 hours", "for 2 hours"), ("I'm going away, look after my laptop", "I'm guarding"), ("/guard off", "stopped"), ("/guard", "I'm guarding"), ("/guard 2 hours", "10 seconds"), ("stop guarding my laptop", "stopped")):
    if answer == "stopped":
        passes(20)                                      # it is on already: from the phone that is no problem
        assert watch.armed
    assert answer in real_bot.answer(words), (words, real_bot.answer(words))
for words, do in (("/guard on", "on"), ("/guard 30", "watch"), ("/guard for 2 hours", "watch"), ("/guard 1.5 hours", "watch"), ("/guard status", "status"), ("/guard banana", None)):
    seen = []
    tools.UI_HOOKS["guard"] = lambda action: seen.append(action) or "ok"
    said = real_bot.answer(words)
    assert [a["do"] for a in seen] == ([do] if do else []) and (do or "you can write a time" in said), (words, seen, said)
tools.UI_HOOKS["guard"] = watch.run
brain.Brain.ask = lambda self, prompt, system=None: {"say": "Okay.", "actions": [{"type": "guard", "do": "off"}]}
assert real_bot.answer("something only the AI understands").startswith(brain.NOT_FROM_PHONE) and guard.saved()["on"]
at_laptop = brain.Brain(tools.Reminders())
at_laptop.handle("something only the AI understands")
assert guard.saved()["on"]

# ---- the pictures themselves, through the bot: they wait for a slow connection
posts, fail = [], [2]


class Answer:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {}}


def fake_post(url, json=None, data=None, files=None, timeout=0):
    if fail[0]:
        fail[0] -= 1
        raise requests.ConnectionError("no Wi-Fi")
    posts.append((url.rsplit("/", 1)[1], data["chat_id"], next(iter(files.values()))[0]))
    return Answer()


telegram_bot.requests.post, telegram_bot.load_token, telegram_bot.AN_HOUR = fake_post, lambda: "T", (0.01, 0.01, 0.01)
real_bot._stop = threading.Event()
assert real_bot.reachable()
telegram_bot.change(phone_control=True, phone_files=True)          # without these no picture leaves the laptop
real_bot.send_pictures([("screen.png", b"1", "Document"), ("photo.jpg", b"2", "Photo")])
for _ in range(100):
    if len(posts) == 2:
        break
    time.sleep(0.02)
assert posts == [("sendDocument", 1, "screen.png"), ("sendPhoto", 1, "photo.jpg")], posts
telegram_bot.change(owner=None)
assert not real_bot.reachable()
assert not [f for f in config.DATA_DIR.rglob("*") if f.suffix in (".jpg", ".png")]
print("test_guard ok")
