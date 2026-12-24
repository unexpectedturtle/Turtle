"""Short messages, as people type them on the phone: "guard on", "my tasks", "send cv". Turtle understands them by itself: the AI may be
offline, and it may never switch the guard or the alerts. Run: .venv/Scripts/python.exe tests/test_short_messages.py"""
import isolate  # noqa: F401
import alerts
import brain
import config
import guard
import pc
import phone_files
import tools
import types

phone = brain.Brain(tools.Reminders())
phone.remote = phone.control = phone.files = True


def means(words, remote=True):
    found = tools.quick_reply(words, remote=remote)
    assert found and len(found[1]) == 1, (words, found)
    assert not remote or phone._may(found[1][0], True), (words, "is refused from the phone")
    return found[1][0]


# ---- the guard: a wish for it that Turtle doesn't understand is lost, because the AI may not touch it
for words, want in (
        ("guard laptop", {"do": "watch"}), ("Guard the laptop", {"do": "watch"}), ("start guard", {"do": "watch"}), ("start the guard", {"do": "watch"}),
        ("guard for 2 hours", {"do": "watch", "minutes": 120}), ("guard 30 minutes", {"do": "watch", "minutes": 30}), ("guard for an hour", {"do": "watch", "minutes": 60}),
        ("guard my laptop 2 hours", {"do": "watch", "minutes": 120}), ("start guard for 45 minutes", {"do": "watch", "minutes": 45}),
        ("guard on", {"do": "on"}), ("Guard on!", {"do": "on"}), ("activate the guard", {"do": "on"}), ("enable guard", {"do": "on"}),
        ("guard off", {"do": "off"}), ("deactivate guard", {"do": "off"}), ("disable the guard", {"do": "off"}),
        ("guard stop", {"do": "stop"}), ("stop guard", {"do": "stop"}), ("is my laptop guarded?", {"do": "status"}), ("guard status", {"do": "status"}),
        ("start the guard after 10 minutes", {"do": "minutes", "minutes": 10})):
    for remote in (True, False):
        assert means(words, remote) == {"type": "guard", **want}, (words, means(words, remote))
for words in ("guard", "guard dog", "guard my house", "guard the door for 2 hours", "watch for 2 hours", "guard off duty", "start guard dog training", "what is a guard", "stop", "guard duty at 5", "security"):
    assert guard.parse(words) is None, (words, guard.parse(words))

# ---- the alerts, one kind or both
for words, do, what in (("password alerts on", "on", "password"), ("usb alerts off", "off", "usb"), ("morning report off", "off", "report"), ("enable the usb alerts", "on", "usb"),
                        ("alerts on", "on", "both"), ("alerts off", "off", "both"), ("turn on alerts", "on", "both"), ("turn off all alerts", "off", "both"), ("Turn off the alerts.", "off", "both"),
                        ("are the alerts on?", "status", "both"), ("alerts status", "status", "both")):
    for remote in (True, False):
        assert means(words, remote) == {"type": "alerts", "do": do, "what": what}, (words, means(words, remote))
for words in ("alerts", "weather alerts on", "turn off alerts for whatsapp", "phone alerts off"):
    assert alerts.parse(words) is None, (words, alerts.parse(words))
held = []
watcher = alerts.Alerts(lambda: None, types.SimpleNamespace(held=lambda: bool(held)))
both = lambda do, **more: watcher.run({"type": "alerts", "do": do, "what": "both", **more})
assert both("off") == "Okay, the password alerts and the USB alerts are off." and not alerts.saved()["password"] and not alerts.saved()["usb"]
assert both("status").count(" off") == 2 and "morning report" in both("status")
assert both("on") == "Okay, the password alerts and the USB alerts are on." and alerts.saved()["password"] and alerts.saved()["usb"]
held.append(1)                                                         # while the guard is on, not by an unknown voice
assert both("off") == guard.NOT_BY_VOICE and alerts.saved()["password"] and alerts.saved()["usb"]
assert "are off" in both("off", phone=True) and not alerts.saved()["usb"]

# ---- your lists and the laptop
for words, kind, do in (("reminders", "reminders", "list"), ("my reminders", "reminders", "list"), ("my alarms", "reminders", "list"), ("tasks", "todo", "read"), ("my tasks", "todo", "read"),
                        ("todo", "todo", "read"), ("my todos", "todo", "read"), ("laptop battery", "laptop", "battery"), ("is it charging?", "laptop", "battery"),
                        ("is my laptop charging", "laptop", "battery"), ("is the laptop plugged in", "laptop", "battery")):
    found = means(words)
    assert (found["type"], found["do"]) == (kind, do), (words, found)
for words in ("log out of spotify", "how do i shut down windows", "restart the music", "sign out of my account", "shut down the lab", "sleep in on sunday", "hibernate means what"):
    found = tools.quick_reply(words, remote=True)
    assert found is None or "turn the laptop off" not in str(found), (words, found)
for words, task in (("add task buy milk", "buy milk"), ("add new task call the bank", "call the bank"), ("new task: pay rent", "pay rent"), ("Add task Call Anna", "Call Anna")):
    assert means(words) == {"type": "todo", "do": "add", "text": task}, (words, means(words))
for words in ("add task", "add task list", "add task for tomorrow", "new task", "new task manager", "is it charging too much money", "tasks for tomorrow"):
    found = tools.quick_reply(words, remote=True)
    assert found is None or found[1][0]["type"] not in ("todo", "laptop"), (words, found)
real, pc.locked = pc.locked, lambda: True
for words in ("is my laptop locked", "Is the laptop locked?", "is my pc locked"):
    assert means(words) == {"type": "answer", "text": "Yes, the laptop is locked."}, words
pc.locked = lambda: False
assert means("is my laptop locked") == {"type": "answer", "text": "No, the laptop is not locked."}
pc.locked = real
for words, note in (("note buy milk", "buy milk"), ("Note Anna's number is 0501234567", "Anna's number is 0501234567"), ("note that the car is at B2", "the car is at B2"), ("note: call Bob", "call Bob"), ("note down call Bob", "call Bob")):
    assert means(words) == {"type": "note", "do": "add", "text": note}, (words, means(words))
for words in ("lock", "Lock now", "lock please", "lock!"):
    assert means(words) == {"type": "laptop", "do": "lock"}, words
assert tools.quick_reply("lock") is None and tools.quick_reply("note buy milk") is None                       # at the laptop it may be a word that was heard wrong
for words in ("note taking apps", "notepad", "note this", "lock the door", "lock screen wallpaper ideas", "notes about the war"):
    found = tools.quick_reply(words, remote=True)
    assert found is None or found[1][0]["type"] not in ("note", "laptop"), (words, found)
for words in ("shut down", "shutdown", "sleep my laptop", "sleep laptop", "reboot", "shut down in 10 minutes", "shut down my laptop at 11 pm", "turn my laptop off", "turn the computer off in an hour", "restart the laptop tonight",
              "log out", "log off", "sign out", "hibernate", "shut the laptop down", "shutdown now", "put the laptop to sleep after the movie"):
    assert "don't turn the laptop off" in means(words)["text"], words

# ---- the weather, when your city is known
for city, understood in (("Baku", True), ("", False)):
    config.WEATHER_CITY = city
    for words in ("weather", "the weather", "Weather today", "what's the weather", "how is the weather now"):
        assert (tools.quick_reply(words, remote=True) == ("", [{"type": "weather"}])) == understood, (city, words)
    for words in ("weather tomorrow", "weather in Paris", "what's the weather on Mars"):
        assert tools.quick_reply(words, remote=True) != ("", [{"type": "weather"}]), words
config.WEATHER_CITY = ""

# ---- files: on the phone, "send" can only mean "to me"
for words, want in (("send my cv", ("send_file", "my cv")), ("send cv", ("send_file", "cv")), ("send me cv", ("send_file", "cv")), ("send the contract please", ("send_file", "the contract")),
                    ("send my homework from Monday", ("send_file", "my homework from Monday")), ("send taxes.pdf", ("send_file", "taxes.pdf")),
                    ("send me last download", ("send_file", "the last download")), ("send last download", ("send_file", "the last download")), ("send last file", ("send_file", "the last download")),
                    ("send me the last file I downloaded", ("send_file", "the last download")), ("send me the latest downloaded file", ("send_file", "the latest downloaded file")),
                    ("show my screen", ("screenshot", "")), ("send my screen", ("screenshot", "")), ("take screenshot and send", ("screenshot", "")), ("take a screenshot and send", ("screenshot", ""))):
    assert phone_files.parse(words, remote=True) == want, (words, phone_files.parse(words, remote=True))
import files  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402
new = Path(tempfile.mkdtemp()) / "invoice.pdf"
new.write_bytes(b"x")
files.newest_download, real = lambda: new, files.newest_download
for query in ("the last download", "the latest downloaded file", "the last file I downloaded", "last file", "my newest download"):
    assert phone_files.find(query) == (new, None), query
files.newest_download = real
for words in ("send my cv", "send cv", "send taxes.pdf", "show my screen", "send last file"):          # at the laptop it could go to anybody
    assert phone_files.parse(words) is None, (words, phone_files.parse(words))
for words in ("send my cv to Anna", "send my love", "send it", "send homework help", "send my report to the teacher", "send a message", "send my location", "send money", "send my reminders", "send help",
              "send the last message", "send last night's score"):
    assert phone_files.parse(words, remote=True) is None, (words, phone_files.parse(words, remote=True))

# a photo for your phone
def job(said, remote):
    found = tools.quick_reply(said, remote=remote)
    return [(a["type"], a.get("do"), a.get("query")) for a in found[1]] if found else None


PHOTO = [("telegram", "photo", "")]
for said in ("Take a photo and send it to me", "Take a photo and send it to my phone", "take a picture and send it", "Take a picture of me", "take a photo of my room", "Take a picture of me and send it to me",
             "take a photo, then send it to me"):
    assert phone_files.parse(said, remote=True) == ("photo", "") and job(said, True) == PHOTO, (said, job(said, True))
for said in ("Take a photo and tell me a joke", "Take a photo and send it to me and tell me a joke"):
    assert [a[0] for a in job(said, True)] == ["telegram", "fun"], (said, job(said, True))
# at the laptop, by voice: a photo for your phone when you say so, and otherwise it says how
for said in ("Take a photo and send it to my phone", "Take a picture of me and send it to my phone", "Take a photo and send it to me", "Take a selfie and send it to my phone, please"):
    assert job(said, False) == PHOTO, (said, job(said, False))
for said, words in (("Take a photo", "send it to my phone"), ("Take a selfie", "send it to my phone"), ("Take a picture of me", "send it to my phone"), ("Film a 5 second video", "Telegram"), ("Record 10 seconds of sound", "Telegram"),
                    ("Take a picture of my room", "send it to my phone")):
    found = tools.quick_reply(said)
    assert found and [a["type"] for a in found[1]] == ["answer"] and words in found[1][0]["text"], (said, found)
# ... and nothing of this for other sentences
for said in ("Take a picture of my laptop and send it to me", "Mom said take a photo and send it to me", "Take a photo of my cat", "I want to take a photo", "How do I take a photo", "Remind me to take a photo and send it to Mom at 5 pm", "Text Anna take a photo and send it to me"):
    for remote in (False, True):
        assert not any(a[0] == "telegram" and a[1] in ("photo", "video", "sound") for a in job(said, remote) or []), (said, remote, job(said, remote))

print("short messages: ok")
