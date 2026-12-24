"""tests/test_recording_bot.py - /video and /sound from your own phone. A pretend recorder: no camera and no microphone."""

import isolate

import threading
import time

import requests

import brain
import camera
import config
import telegram_bot
import tools

sent, posted, events, asked = [], [], [], []
broken = []                                    # exceptions the next uploads raise


class Answer:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {}}


def fake_post(url, json=None, data=None, files=None, timeout=0):
    if json is not None:
        sent.append(json["text"])
    else:
        if broken:
            events.append("try")
            raise broken.pop(0)
        posted.append((url.rsplit("/", 1)[1], *next(iter(files.values()))[:2]))
    return Answer()


hold = threading.Event()                       # set: the recording is done at once
result = {}


def fake_record(job, seconds, goes_on):
    events.append("record")
    asked.append((job, seconds))
    while not hold.wait(0.01):
        if not goes_on():
            events.append("ended")
            return b"", False, "stopped"
    return result.get("answer", (b"film", True, ""))


telegram_bot.requests.post = requests.post = fake_post
telegram_bot.load_token = lambda: "T"
telegram_bot.SOON = (0.05, 0.05)
brain.internet_available = lambda timeout=1.5: False
camera.record = fake_record
camera.photo = lambda seconds=8: b"jpeg"
bot = telegram_bot.Bot(tools.Reminders(), shown=lambda title, words, seconds: events.append(("popup", words)) or True)
tools.UI_HOOKS["phone_file"] = lambda *asked: bot.phone_file(*asked)


def reset(control=True):
    bot._stop = threading.Event()
    telegram_bot.change(owner=1, phone_files=True, phone_control=control, contacts={"anna": {"id": 3, "name": "anna"}})
    hold.set()
    for some in (sent, posted, events, asked, broken):
        some.clear()
    result.clear()


def write(words, who=1, **more):
    before = len(sent)
    bot.handle("T", {"from": {"id": who}, "chat": {"id": who, "type": "private"}, "text": words, "date": time.time(), **more})
    return sent[before] if len(sent) > before else None


def done():
    """Waits until the recording thread is finished."""
    assert bot.recording.acquire(timeout=5), "still recording"
    bot.recording.release()


# ---- only you, and only while your phone may control the laptop
reset(control=False)
for words, thing in (("/video", "camera"), ("/sound", "microphone"), ("film a 5 second video with my camera and send me", "camera"), ("Sound", "microphone")):
    said = write(words)
    assert "let my phone control my laptop" in said and thing in said and not events, (words, said, events)
assert "let my phone control" in bot.phone_file("video", "5") and "let my phone control" in bot.phone_file("sound", "5") and not events
reset()
for who, more in ((2, {}), (3, {}), (1, {"forward_origin": {}})):
    for words in ("/video", "record only the sound"):
        write(words, who, **more)
assert not asked and not posted and not events, events

# ---- the pop-up comes first; without it nothing is recorded
reset()
assert write("/video") == "Filming for 5 seconds. I'll send it when it's ready."
done()
assert events[0][0] == "popup" and "camera" in events[0][1] and events[1] == "record", events
assert posted == [("sendVideo", "video.mp4", b"film")]
reset()
usual = bot.shown
for bot.shown in (lambda title, words, seconds: (_ for _ in ()).throw(RuntimeError("no window")), lambda title, words, seconds: False, lambda title, words, seconds: None, telegram_bot.Bot(tools.Reminders()).shown):
    for words in ("/video", "/sound"):
        reset()
        assert "recorded nothing" in write(words) and not asked and not posted
        done()
bot.shown = usual
# the real pop-up: True only when Turtle's red window is on the screen
import threading
import time
from PySide6.QtWidgets import QApplication, QSystemTrayIcon
import telegram_setup
app = QApplication.instance() or QApplication([])
class Tray:
    messages, visible, able = [], True, True
    def supportsMessages(self): return self.able
    def isVisible(self): return self.visible
    def showMessage(self, *what): self.messages.append(what[:2])
there, QSystemTrayIcon.isSystemTrayAvailable = QSystemTrayIcon.isSystemTrayAvailable, staticmethod(lambda: True)
tray = Tray()
pop_up = telegram_setup.PopUp(tray, patience=0.6)
def ask(running=True):
    found = []
    asking = threading.Thread(target=lambda: found.append(pop_up("Telegram bot", "the camera is on")))
    asking.start()
    while asking.is_alive():
        app.processEvents() if running else None
        time.sleep(0.01)
    return found[0]
assert ask() is True and tray.messages == [("Telegram bot", "the camera is on")] and pop_up.label.isVisible()
tray.visible = False                                    # Windows hides its message ("do not disturb"): the red window still says it
pop_up.label.hide()
assert ask() is True and pop_up.label.isVisible() and "camera is on" in pop_up.label.text()
pop_up.label.hide()
screens, telegram_setup.QGuiApplication = telegram_setup.QGuiApplication, type("NoScreen", (), {"primaryScreen": staticmethod(lambda: None)})
assert ask() is False                                    # no screen at all: nobody can see it
telegram_setup.QGuiApplication = screens
tray.visible = True
assert ask(running=False) is False                       # the window hangs
app.processEvents()
QSystemTrayIcon.isSystemTrayAvailable = there

# ---- how long, in commands, buttons and your own words
for words, job, length in (("/video", "video", 5), ("/sound", "sound", 10), ("/video 10", "video", 10), ("/video 10 seconds", "video", 10),
                           ("/video a minute", "video", 60), ("/sound 30s", "sound", 30), ("/video@my_bot 7", "video", 7), ("Video", "video", 5),
                           ("Sound", "sound", 10), ("/video 0", "video", 1), ("film the 5-second video with my camera and send me", "video", 5),
                           ("record 10 seconds of sound and send it to me", "sound", 10), ("record the sound for half a minute", "sound", 30)):
    reset()
    said = write(words)
    done()
    assert asked == [(job, length)] and "I'll send it" in said, (words, asked, said)
    assert posted == [("sendVideo", "video.mp4", b"film") if job == "video" else ("sendVoice", "turtle.ogg", b"film")], (words, posted)
assert "1 second." in write("/sound 1")
done()
for words, job in (("video", "video"), ("Video.", "video"), ("sound", "sound"), ("SOUND!", "sound")):          # typed or said instead of pressed
    reset()
    write(words)
    done()
    assert [one for one, _ in asked] == [job], (words, asked)
reset()
assert write("photo") == "Here's the photo." and posted == [("sendPhoto", "photo.jpg", b"jpeg")]
bot.asking, bot.asked_at = "add", time.time()                 # "What should I add to your to-do list?"
reset()
assert "video" in write("video").lower() and not asked and not events, (sent, events)

# ---- "stop" ends it at once, and nothing is sent
for words in ("stop", "Stop recording", "stop the video", "cancel the video", "please stop filming", "stop it now", "/stop", "cancel", "turn off the camera", "stop the microphone", "enough", "stop filming me", "stop recording me",
              "Stop, please.", "ok stop", "Okay, stop.", "Turtle, stop", "hey stop", "no, stop it", "Stop, don't send it", "stop and don’t send that", "Hey Turtle, stop the recording please",
              "stop filming the room", "please stop it, now"):
    reset()
    hold.clear()
    write("/video 60")
    said = write(words)
    done()
    assert "stopped" in said and "nothing" in said and events[-1] == "ended" and not posted and len(sent) == 2, (words, said, events, sent)
reset()
hold.clear()
write("/video 60")
assert "to-do" in write("Add a task")
assert "never" not in write("never mind") and bot.recording.locked()        # that was about the question
write("Add a task")
assert "stopped" in write("stop recording") and bot.asking is None           # no task
done()
assert events[-1] == "ended" and not posted
import todo  # noqa: E402
assert not [task for task in todo.open_tasks() if "stop" in task.lower()]
reset()
hold.clear()
write("/video")                                               # and the next one is a new one
hold.set()
done()
assert [name for name, *_ in posted] == ["sendVideo"]
for words in ("stop", "stop the video", "stop recording"):     # nothing is being recorded: as always
    reset()
    said = write(words)
    assert said and "I stopped. I sent nothing" not in said, (words, said)
for words, job in (("/video 90", "film"), ("/sound 2 minutes", "record")):
    reset()
    assert write(words) == f"60 seconds is the most I can do, so I {job} for 60 seconds."
    done()
    assert asked[0][1] == 60
for words in ("/video loud", "/sound -5", "/video ten"):
    reset()
    said = write(words)
    assert said == f"After {words.split()[0]} you can write a length from 1 to 60 seconds." and not events, (words, said)
assert ("video", "Send a video from the camera") in telegram_bot.COMMANDS and ("sound", "Record sound with the microphone") in telegram_bot.COMMANDS
assert telegram_bot.LABELS[telegram_bot.LABELS.index("Photo"):][:3] == ["Photo", "Video", "Sound"]

# ---- one at a time, and the bot keeps answering
reset()
hold.clear()
write("/video 30")
assert write("/sound") == "I'm already recording. Ask again when it has arrived."
assert ":" in write("what time is it") and not posted
looks, camera.busy = camera.busy, lambda: True
assert write("/photo") == "I'm using the camera right now."
hold.set()
done()
assert write("/video") == "I'm using the camera right now." and len(asked) == 1
done()
assert "I'll send it" in write("/sound")                            # sound alone leaves the camera free
done()
camera.busy = looks

# ---- switched off in the middle: the recording ends and nothing is sent
for stop in (lambda: write("/off"), lambda: write("stop the telegram bot"), lambda: telegram_bot.change(phone_control=False), lambda: (telegram_bot.change(phone_control=False), telegram_bot.change(phone_control=True)),
             lambda: telegram_bot.change(owner=5), lambda: bot.new_code(), lambda: setattr(bot, "_stop", threading.Event())):
    reset()
    hold.clear()
    write("/video 30")
    stop()
    done()
    assert "ended" in events and not posted, events
    assert not [words for words in sent if "couldn't" in words], sent
# even when the recording came back complete, and between two tries to send it
reset()
camera.record = lambda job, seconds, goes_on: telegram_bot.change(phone_control=False) or (b"film", True, "")
write("/video")
done()
assert not posted
reset()
camera.record = fake_record
broken.append(requests.ConnectionError("gone"))
write("/video")
done()
assert posted and events.count("try") == 1                          # a broken connection is tried again
reset()
broken.append(requests.ConnectionError("gone"))
real_post = telegram_bot.requests.post


def switched_off_while_sending(url, **more):
    if "data" in more:
        telegram_bot.change(phone_control=False)
    return real_post(url, **more)


telegram_bot.requests.post = switched_off_while_sending
write("/video")
done()
telegram_bot.requests.post = real_post
assert events.count("try") == 1 and not posted, (events, posted)
# "stop" while it is already being sent: no promise that nothing arrives
reset()
late = []
telegram_bot.requests.post = lambda url, **more: ("data" in more and late.append(write("stop")), real_post(url, **more))[1]
hold.clear()
write("/video")
hold.set()
done()
telegram_bot.requests.post = real_post
assert late == ["The recording is over, and it's on its way to you."] and len(posted) == 1, (late, posted)

# ---- what went wrong is said plainly
for why, part in (("none", "find a camera"), ("in use", "in use"), ("no microphone", "microphone"), ("no pyav", "Windows"),
                  ("taken", "needed for a photo"), ("busy", "using the camera"), ("slow", "couldn't record"), ("broken", "couldn't record")):
    reset()
    result["answer"] = (b"", False, why)
    write("/video")
    done()
    assert len(sent) == 2 and any(part in words for words in sent) and not posted, (why, sent)
reset()
result["answer"] = (b"film", False, "")
write("/video")
done()
assert posted and any("no sound" in words for words in sent), sent
reset()                                                             # switched off right after the upload: not another word
result["answer"] = (b"film", False, "")
real_post = telegram_bot.requests.post


def switched_off_by_the_upload(url, **more):
    answered = real_post(url, **more)
    if "data" in more:
        telegram_bot.change(phone_control=False)
    return answered


telegram_bot.requests.post = switched_off_by_the_upload
write("/video")
done()
telegram_bot.requests.post = real_post
assert posted and len(sent) == 1, sent
reset()
broken.extend([ValueError("x")] * 3)
write("/video")
done()
assert not posted and any("send that" in words for words in sent), sent

# ---- one wish among several goes the same way; a video with more behind "send it to me" records nothing
reset()
said = write("set the volume to 20 and film a 5 second video")
done()
assert asked == [("video", 5)] and posted and "Filming" in said, (said, asked)
reset()
write("film a 5 second video and send it to me and set the volume to 20")
done()
assert not asked and not posted, asked

# ---- never on the AI's own idea, and nothing is kept
for do in ("video", "sound"):
    action = {"type": "telegram", "do": do, "query": "5"}
    assert not brain.allowed(action) and not brain.from_phone(action) and brain.with_control(action)
assert not [f for f in config.DATA_DIR.rglob("*") if f.suffix in (".mp4", ".ogg", ".jpg")]
kept = (config.DATA_DIR / "telegram_log.txt").read_text(encoding="utf-8")
assert "turtle: (video)" in kept and "turtle: (sound)" in kept and "film'" not in kept
print("test_recording_bot ok")
