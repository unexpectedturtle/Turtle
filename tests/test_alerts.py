"""tests/test_alerts.py - the message for a wrong PIN, the message for a USB device and the morning report. Pretend clock, event log, password count, USB list, guard and bot."""

import isolate

import datetime as dt
import pathlib
import sys
import threading
import time

import alerts
import brain
import config
import guard
import pc
import store
import missed
import telegram_bot
import tools

NIGHT = dt.datetime(2026, 12, 24, 1, 38).timestamp()
clock, state = [NIGHT], {"locked": False, "count": 0, "newest": 40, "events": []}
alerts.Alerts.now = staticmethod(lambda: clock[0])
pc.locked = lambda: state["locked"]
alerts.wrong_pins = lambda after: (state["newest"], [e for e in state["events"] if after is not None and e[0] > after])
alerts.bad_password_count = lambda: state["count"]
plugged = {}
alerts.usb_devices = lambda: [dict(device) for device in plugged.values()]
told, popups, sent = [], [], []


class Bot:
    on = True

    def reachable(self):
        return self.on

    def tell(self, words, **more):
        told.append(words)
        sent.append((words, more.get("private") is True))


class Watch:
    armed = busy = on = False
    voice = False

    def watching(self):
        return self.on

    def held(self):
        return (self.armed or self.busy or pc.locked()) and not self.voice


bot, watch = Bot(), Watch()
telegram_bot.change(owner=1, enabled=True, phone_control=False)


def new():
    return alerts.Alerts(lambda: bot, watch, notify=lambda title, words: popups.append(words))


def fresh():
    """As on the very first start."""
    for path in (alerts.FILE, alerts.RECORD, alerts.ALIVE, config.DATA_DIR / "history.json"):
        path.unlink(missing_ok=True)
    alerts._unsaved.clear()
    state.update(locked=False, count=0, events=[])
    plugged.clear()
    watch.armed = watch.busy = watch.on = False
    told.clear()
    popups.clear()
    watcher = new()
    watcher.look()
    return watcher


def passes(watcher, seconds):
    """So much time, looked at every 2 seconds."""
    end = clock[0] + seconds
    while clock[0] < end:
        clock[0] = min(end, clock[0] + 2)
        watcher.look()


def wrong_pin(watcher=None, ago=0):
    state["newest"] += 1
    state["events"].append((state["newest"], clock[0] - ago))
    if watcher:
        watcher.look()


def kinds(kind):
    return [e for e in alerts.happened() if e["kind"] == kind]


# ---- what failed before the first start is old news
state["events"] = [(38, NIGHT - 30), (39, NIGHT - 20), (40, NIGHT - 10)]
watcher = new()
passes(watcher, 20)
assert told == [] and popups == [] and kinds("pin") == [], (told, alerts.happened())

# ---- one and two wrong PINs are only recorded; the third sends one message
watcher = fresh()
wrong_pin(watcher)
passes(watcher, 20)
wrong_pin(watcher)
passes(watcher, 20)
assert told == [] and len(kinds("pin")) == 2, (told, alerts.happened())
wrong_pin(watcher)
assert told == ["Someone typed a wrong PIN 3 times (1:39 AM)."], told
passes(watcher, 60)
assert len(told) == 1 and popups == [], (told, popups)

# ---- while it goes on: at most one more message per 15 minutes, with the number
first = clock[0]
for _ in range(18):
    passes(watcher, 60)
    wrong_pin(watcher)
assert len(told) == 2 and "16 times" in told[1], told             # 3 and 13 more, one a minute, when the 15 minutes are over
assert len(kinds("pin")) == 21
passes(watcher, 3600)
assert len(told) == 2, told

# ---- three tries spread over more than five minutes are nobody's business
watcher = fresh()
for _ in range(3):
    wrong_pin(watcher)
    passes(watcher, 200)
assert told == [] and len(kinds("pin")) == 3, told

# ---- after a restart or sleep: caught up, but a message only for what ended less than 10 minutes ago
watcher = fresh()
for ago in (3000, 2990, 2980):
    wrong_pin(ago=ago)
watcher = new()
passes(watcher, 4)
assert told == [] and len(kinds("pin")) == 3, (told, alerts.happened())
for ago in (100, 90, 80):
    wrong_pin(ago=ago)
watcher = new()
passes(watcher, 4)
assert len(told) == 1 and "3 times" in told[0], told
watcher = new()                                          # and not again after the next restart
passes(watcher, 4)
assert len(told) == 1, told

# ---- the event log was cleared: its numbers start again
watcher = fresh()
state.update(newest=2, events=[])
passes(watcher, 4)
for _ in range(3):
    wrong_pin(watcher)
assert len(told) == 1, told
state["newest"] = 40

# ---- the password count: the first look is silent, a rise while locked counts, a drop starts again
watcher = fresh()
state.update(locked=True, count=4)
watcher = new()
passes(watcher, 20)
assert told == [] and kinds("password") == []
for count in (5, 6, 7):
    state["count"] = count
    passes(watcher, 6)
assert len(kinds("password")) == 3 and told == ["Someone typed a wrong password 3 times (%s)." % alerts.at_time(kinds("password")[-1]["at"])], told
state["count"] = 0
passes(watcher, 6)
state["count"] = 1
passes(watcher, 6)
assert len(kinds("password")) == 4 and len(told) == 1
watcher = fresh()                                        # a wrong PIN that also moves the count is one try, not two
state["locked"] = True
passes(watcher, 6)
state["count"] = 1
wrong_pin(watcher)
passes(watcher, 10)
assert len(kinds("pin")) == 1 and kinds("password") == [], alerts.happened()

# ---- no bot linked: a pop-up only. The bot not ready yet, just after the start: the message waits for it
watcher = fresh()
telegram_bot.change(owner=None)
bot.on = False
for _ in range(3):
    wrong_pin(watcher)
assert told == [] and len(popups) == 1 and "3 times" in popups[0], (told, popups)
telegram_bot.change(owner=1)
watcher = fresh()
for _ in range(3):
    wrong_pin(watcher)
assert told == [] and popups == []
bot.on = True
passes(watcher, 4)
assert len(told) == 1 and popups == [], (told, popups)
watcher = fresh()
bot.on = False
for _ in range(3):
    wrong_pin(watcher)
passes(watcher, alerts.BOT_WAIT + 10)
assert told == [] and len(popups) == 1, (told, popups)
bot.on = True

# ---- the guard adds what it saw, and never lets that hold up the lock
watcher = fresh()
alerts.note_guard(True)
alerts.note_guard(False)
assert [e["text"] for e in kinds("guard")] == ["Someone touched the laptop and I locked it.", "Someone touched the laptop, but I couldn't lock it."]

# ---- the record stays small
watcher = fresh()
for number in range(600):
    alerts.record("guard", str(number))
assert len(alerts.happened()) == 500 and alerts.happened()[-1]["text"] == "599"
alerts.record("guard", "old", at=clock[0] - 15 * 86400)
assert "old" not in [e["text"] for e in alerts.happened()]
alerts.RECORD.write_text('[1, {"at": "x"}, {"at": 1e999, "kind": "guard", "text": "x"}]', "utf-8")
assert alerts.happened() == []

# ---- the user name in the event is never read out, stored, shown or sent
XML = ("<Event xmlns='x'><System><EventID>7001</EventID><TimeCreated SystemTime='2026-12-24T00:38:00.1234567Z'/>"
       "<EventRecordID>{}</EventRecordID></System><EventData><Data Name='UserName'>SECRETNAME</Data><Data Name='UserSid'>S-1-5-21-77</Data>"
       "<Data Name='AuthenticationErrorStatus'>0xc000006d</Data><Data Name='AuthenticationErrorSubStatus'>{}</Data></EventData></Event>")
pretend = [XML.format(12, "0xc0000380"), XML.format(11, "0xc000006a"), XML.format(10, "0xc0000380")]
alerts._query = lambda query, most: pretend[:most]
assert isolate.real_wrong_pins(None) == (12, [])
newest, found = isolate.real_wrong_pins(9)
assert newest == 12 and [number for number, _ in found] == [10, 12], found
assert found[0][1] == dt.datetime(2026, 12, 24, 0, 38, 0, 123456, tzinfo=dt.timezone.utc).timestamp(), found
assert "SECRET" not in repr((newest, found))
for path in config.DATA_DIR.rglob("*"):
    if path.is_file():
        assert b"SECRET" not in path.read_bytes() and b"S-1-5" not in path.read_bytes(), path
assert not any("SECRET" in words for words in told + popups)

# ---- a reader that throws does not stop the others, and the thread stays
watcher = fresh()


def broken(*args):
    raise OSError("broken")


good_pins, alerts.wrong_pins = alerts.wrong_pins, broken
state["locked"] = True
passes(watcher, 6)
for count in (1, 2, 3):
    state["count"] = count
    passes(watcher, 6)
assert len(told) == 1, told
alerts.wrong_pins = good_pins
good_count, alerts.bad_password_count = alerts.bad_password_count, broken
watcher = fresh()
for _ in range(3):
    wrong_pin(watcher)
assert len(told) == 1, told
alerts.bad_password_count = good_count

# ---- a first look that fails is not a beginning at nothing
alerts.FILE.unlink()
told.clear()
alerts.wrong_pins = broken
watcher = new()
passes(watcher, 6)
alerts.wrong_pins = good_pins
state["events"] = [(state["newest"] - 2, clock[0]), (state["newest"] - 1, clock[0]), (state["newest"], clock[0])]
passes(watcher, 6)
assert told == [], told

# ---- the switches
ON_OFF = (("turn off the password alerts", "off"), ("Turn the password alerts off, please.", "off"), ("switch off PIN alerts", "off"), ("turn off the wrong password alerts", "off"),
          ("turn on the password alerts", "on"), ("turn the PIN alert on", "on"), ("are the password alerts on", "status"), ("are the PIN alerts on?", "status"))
for words, do in ON_OFF:
    for remote in (False, True):
        got = tools.quick_reply(words, remote=remote)
        assert got == ("", [{"type": "alerts", "do": do, "what": "password"}]), (words, got)

watcher = fresh()
tools.UI_HOOKS["alerts"] = watcher.run
brain.internet_available = lambda timeout=1.5: False
at_laptop = brain.Brain(tools.Reminders())
say = lambda words: at_laptop.handle(words)[0]
assert say("are the password alerts off") == "The password alerts are on."
assert "off" in say("turn off the password alerts") and not alerts.saved()["password"]
assert say("are the password alerts on") == "The password alerts are off."
for _ in range(3):
    wrong_pin(watcher)
assert told == [] and len(kinds("pin")) == 3                    # off: still recorded
say("turn on the password alerts")
passes(watcher, 4)
assert told == [] and alerts.saved()["password"]

# an unknown voice while the guard is armed or the laptop is locked: nothing is switched off; on is fine, and so is the phone
phone = telegram_bot.Bot(tools.Reminders())
at_laptop.stranger = lambda: state["locked"] and not watch.voice
for armed, locked in ((True, False), (False, True)):
    watch.armed, state["locked"] = armed, locked
    assert say("turn off the password alerts") == guard.NOT_BY_VOICE and alerts.saved()["password"], (armed, locked)
    assert say("turn on the password alerts") == "Okay, the password alerts are on." and alerts.saved()["password"]
    assert "off" in phone.answer("turn off the password alerts") and not alerts.saved()["password"], (armed, locked)
    phone.answer("turn on the password alerts")
watch.armed, state["locked"], watch.voice = True, False, True
assert "off" in say("turn off the password alerts")
watch.armed, watch.voice = False, False
say("turn on the password alerts")

# the AI cannot switch anything, at the laptop or from the phone
brain.Brain.ask = lambda self, prompt, system=None: {"say": "Okay.", "actions": [{"type": "alerts", "do": "off", "what": "password"}]}
for control in (False, True):
    telegram_bot.change(phone_control=control)
    assert phone.answer("something only the AI understands").startswith(brain.NOT_FROM_PHONE), control
at_laptop.handle("something only the AI understands")
assert alerts.saved()["password"]
assert tools.run_actions([{"type": "alerts", "do": "status", "what": "password"}], at_laptop.reminders)[0]

# ---- USB: what is in already is known and silent
def plug(number, name="", storage=False):
    plugged[number] = {"id": rf"USB\VID_0001&PID_0002\{number}", "name": name, "storage": storage}


def settle(watcher):
    told.clear()
    passes(watcher, 10)
    return list(told)


def unplug(watcher, *numbers):
    for number in numbers:
        plugged.pop(number)
    passes(watcher, 30)


watcher = fresh()
alerts.FILE.unlink()
plug("cam", "Integrated Camera")
watcher = new()
assert settle(watcher) == [] and kinds("usb") == []

# a new one: a message; the same one again: only written down, unless the laptop is locked or the guard is at work
plug("kb", "USB Input Device")
got = settle(watcher)
assert len(got) == 1 and "USB Input Device" in got[0] and "USB" in got[0], got
assert len(kinds("usb")) == 1
unplug(watcher, "kb")
plug("kb", "USB Input Device")
assert settle(watcher) == [] and len(kinds("usb")) == 2
for situation in ("locked", "armed", "busy", "on"):
    unplug(watcher, "kb")
    if situation == "locked":
        state["locked"] = True
    else:
        setattr(watch, situation, True)
    plug("kb", "USB Input Device")
    got = settle(watcher)
    assert len(got) == 1 and "USB Input Device" in got[0], (situation, got)
    state["locked"], watch.armed, watch.busy, watch.on = False, False, False, False

# a stick is called a stick; a nameless thing is a USB device
plug("stick", "USB Mass Storage Device", storage=True)
got = settle(watcher)
assert len(got) == 1 and "a USB stick or disk" in got[0] and "Mass Storage" not in got[0], got
plug("odd")
assert "a USB device" in settle(watcher)[0]

# several at once: one message with at most five names
for number in range(8):
    plug(f"dock{number}", f"Thing {number}")
got = settle(watcher)
assert len(got) == 1 and "Thing 0" in got[0] and "Thing 4" in got[0] and "Thing 5" not in got[0] and "and 3 more" in got[0], got

# gone for a moment (built-in things do that when the laptop wakes up) is not plugged in again
state["locked"] = True
camera = plugged.pop("cam")
told.clear()
passes(watcher, 4)
plugged["cam"] = camera
assert settle(watcher) == [], told
state["locked"] = False

# the names are remembered across a restart, and the list stays short
watcher = new()
passes(watcher, 4)
unplug(watcher, "kb")
watcher = new()
passes(watcher, 4)
plug("kb", "USB Input Device")
assert settle(watcher) == []
for number in range(250):
    plug(f"many{number}")
settle(watcher)
assert len(alerts.saved()["known"]) == alerts.KNOWN

# off: written down, nothing sent
watcher = fresh()
tools.UI_HOOKS["alerts"] = watcher.run
assert "off" in say("turn off the USB alerts") and say("are the USB alerts on") == "The USB alerts are off."
plug("new one", "Thing")
assert settle(watcher) == [] and len(kinds("usb")) == 1
assert say("turn on the USB alerts") == "Okay, the USB alerts are on." and alerts.saved()["usb"]
for words, do in (("turn off the USB alerts", "off"), ("Turn the USB alert on", "on"), ("switch off the USB alerts", "off"), ("are the USB alerts on?", "status")):
    assert tools.quick_reply(words) == ("", [{"type": "alerts", "do": do, "what": "usb"}]), words
watch.armed = True
assert say("turn off the USB alerts") == guard.NOT_BY_VOICE and alerts.saved()["usb"]
assert "off" in phone.answer("turn off the USB alerts")
phone.answer("turn on the USB alerts")
watch.armed = False

# ---- the real USB reader: the parts of one device and the hubs are left out
alerts._usb_ids = lambda: [r"USB\ROOT_HUB30\4&1", r"USB\VID_1&PID_1\hub", r"USB\VID_2&PID_2\S1", r"USB\VID_2&PID_2&MI_00\7&1", r"USB\VID_2&PID_2&MI_01\7&2",
                           r"USB\VID_3&PID_3\S2", r"USB\VID_4&PID_4\S3"]
values = {r"USB\VID_1&PID_1\hub": {"Service": "USBHUB3", "DeviceDesc": "@usbhub3.inf,%x%;Generic USB Hub"},
          r"USB\VID_2&PID_2\S1": {"Service": "usbccgp", "DeviceDesc": "@usb.inf,%x%;USB Composite Device"},
          r"USB\VID_2&PID_2&MI_00\7&1": {"Service": "USBSTOR"},
          r"USB\VID_3&PID_3\S2": {"Service": "UASPStor", "DeviceDesc": "@oem1.inf,%y%;Some Disk"},
          r"USB\VID_4&PID_4\S3": {"Service": "HidUsb", "FriendlyName": "My Keyboard", "DeviceDesc": "@input.inf,%z%;USB Input Device"}}
alerts._registry = lambda name: values.get(name, {})
assert [(d["id"][-2:], d["name"], d["storage"]) for d in isolate.real_usb_devices()] == [("S1", "USB Composite Device", True), ("S2", "Some Disk", True), ("S3", "My Keyboard", False)]

# ---- a USB reader that throws does not stop the others
good_usb, alerts.usb_devices = alerts.usb_devices, broken
watcher = fresh()
for _ in range(3):
    wrong_pin(watcher)
assert len(told) == 1, told
alerts.usb_devices = good_usb

# ---- the morning report
def day(number, hour, minute=0):
    return dt.datetime(2026, 12, number, hour, minute).timestamp()


def starts(when):
    """Turtle starts (again) at that moment, with what is on the disk."""
    clock[0] = when
    watcher = new()
    told.clear()
    popups.clear()
    watcher.look()
    return watcher


def quiet_fresh(when):
    clock[0] = when
    watcher = fresh()
    alerts.change(report_sent="2026-12-%d" % dt.datetime.fromtimestamp(when).day)          # not by itself, for now
    return new_look()


def new_look():
    watcher = new()
    watcher.look()
    return watcher


missed.clear()
watcher = quiet_fresh(day(24, 0, 30))
assert watcher.report() == "I saw nothing since 10 PM. I only started looking at 12:30 AM.", watcher.report()       # the very first start
alerts.RECORD.unlink()
assert watcher.report() == "Nothing happened since 10 PM.", watcher.report()

# what happened, with times; what was before 10 PM is not part of it
alerts.record("guard", "Someone touched the laptop and I locked it.", at=day(23, 21, 0))
alerts.note_guard(True)
passes(watcher, 60)
for _ in range(3):
    wrong_pin(watcher)
    passes(watcher, 20)
plug("stick", storage=True)
passes(watcher, 10)
missed_at = time.time
time.time = lambda: clock[0]
missed.note("Wake up! It's your alarm.", True)
missed.note("Stretch.")
time.time = missed_at
text = watcher.report()
assert text.startswith("Since 10 PM") and "12:30 AM" in text and "9:00 PM" not in text, text
assert "wrong PIN 3 times (12:31 AM)" in text, text
assert "a USB stick or disk (12:32 AM)" in text and "alarm (12:32 AM)" in text and "Stretch" not in text, text
assert "wasn't running" not in text and "slept" not in text, text

# it was not running: a gap, and no false "all quiet"
watcher = quiet_fresh(day(23, 20, 19))
watcher = starts(day(24, 0, 27))
text = watcher.report()
assert "Turtle wasn't running from 8:19 PM to 12:27 AM." in text and "Nothing happened" not in text and "USB" in text, text
assert text.startswith("I saw nothing since 10 PM"), text

# the laptop slept: short wake-ups in between don't chop it into pieces
for when in (day(24, 2, 0), day(24, 2, 0) + 20, day(24, 5, 0), day(24, 7, 0)):
    clock[0] = when
    watcher.look()
assert "The laptop slept from 12:27 AM to 7:00 AM." in watcher.report(), watcher.report()
assert len([e for e in alerts.happened() if e["kind"] == "gap"]) == 2

# a reader that fails is said, not hidden
watcher = quiet_fresh(day(24, 7, 0))
alerts.wrong_pins = broken
passes(watcher, 4)
assert "couldn't read the sign-in log" in watcher.report() and "Nothing happened" not in watcher.report(), watcher.report()
alerts.wrong_pins = good_pins

# ---- by itself: once a day at 8 or later, to the phone and as a pop-up
clock[0] = day(24, 7, 59)
watcher = fresh()
assert told == [] and popups == []
passes(watcher, 58)
assert told == []
passes(watcher, 4)
assert len(told) == 1 and popups == told and told[0] == "I saw nothing since 10 PM. I only started looking at 7:59 AM.", (told, popups)
assert sent[-1] == (told[0], True), sent[-1]                     # the report is private: not in the Telegram log
assert alerts.saved()["report_sent"] == "2026-12-24"
passes(watcher, 90)
watcher = starts(day(24, 9, 0))
assert told == [] and popups == []
watcher = starts(day(25, 11, 0))                         # late after sleep or a restart: still sent, with the gap
assert len(told) == 1 and "wasn't running" in told[0], told
watcher = starts(day(26, 14, 0))                         # not after 2 PM
assert told == [] and popups == []
clock[0] = day(27, 7, 0)
watcher = new_look()
told.clear()
clock[0] = day(27, 8, 30)
watcher.look()
assert len(told) == 1 and "slept" in told[0], told
# while the laptop is locked the pop-up says nothing private
state["locked"] = True
watcher = starts(day(28, 8, 0))
assert len(told) == 1 and popups == ["Your morning report is ready. Say: morning report."], popups
state["locked"] = False
# the bot is not ready yet: it waits for it. No bot: a pop-up only
bot.on = False
watcher = starts(day(29, 8, 0))
assert told == [] and popups == [] and alerts.saved()["report_sent"] != "2026-12-29"
bot.on = True
passes(watcher, 4)
assert len(told) == 1
telegram_bot.change(owner=None)
bot.on = False
watcher = starts(day(30, 8, 0))
assert told == [] and len(popups) == 1 and alerts.saved()["report_sent"] == "2026-12-30", popups
telegram_bot.change(owner=1)
bot.on = True

# another time, and off
watcher = quiet_fresh(day(24, 6, 0))
alerts.change(report_sent="")
watcher = new_look()
tools.UI_HOOKS["alerts"], tools.UI_HOOKS["night_report"] = watcher.run, watcher.asked_report
assert "7:30 AM" in say("set the morning report to 7:30") and "7:30 AM" in say("is the morning report on")
told.clear()
clock[0] = day(24, 7, 29)
watcher.look()
assert told == []
clock[0] = day(24, 7, 30)
watcher.look()
assert len(told) == 1
assert "before 2 PM" in say("set the morning report to 3 pm") and alerts.saved()["time"] == 450
assert "off" in say("turn off the morning report")
watcher = starts(day(25, 8, 0))
assert told == [] and popups == []
say("turn on the morning report")

for words, minutes in (("set the morning report to 7:30", 450), ("set the morning report to 7", 420), ("Set my morning report to 9 a.m.", 540), ("move the morning report to seven", 420),
                       ("change the morning report to noon", 720), ("set the morning report to 1 pm", 780)):
    assert tools.quick_reply(words) == ("", [{"type": "alerts", "do": "time", "what": "report", "minutes": minutes}]), (words, tools.quick_reply(words))
for words, do in (("turn off the morning report", "off"), ("turn the morning report on", "on"), ("is the morning report on?", "status")):
    assert tools.quick_reply(words) == ("", [{"type": "alerts", "do": do, "what": "report"}]), words
for words in ("morning report", "Give me the morning report.", "night report", "what happened last night?", "What happened overnight", "what happened during the night"):
    for remote in (False, True):
        assert tools.quick_reply(words, remote=remote) == ("", [{"type": "night_report"}]), (words, tools.quick_reply(words, remote=remote))
# the briefing is what it was
for words in ("good morning", "good morning turtle", "brief me", "give me the morning briefing", "morning briefing", "briefing", "my daily briefing"):
    assert tools.quick_reply(words) == ("", [{"type": "briefing"}]), (words, tools.quick_reply(words))
for words in ("turn off the morning briefing", "what happened in 1969"):
    got = tools.quick_reply(words)
    assert not got or not any(a["type"] in ("alerts", "night_report") for a in got[1]), (words, got)

# moving or switching it off by an unknown voice while armed or locked: refused; the phone may
for armed, locked in ((True, False), (False, True)):
    watch.armed, state["locked"] = armed, locked
    for words in ("turn off the morning report", "set the morning report to 6"):
        assert say(words) == guard.NOT_BY_VOICE, words
    assert alerts.saved()["report"] and alerts.saved()["time"] == 450
    assert "6:00 AM" in phone.answer("set the morning report to 6")
    phone.answer("set the morning report to 7:30")
watch.armed = False

# private: not read aloud at the sign-in screen, not in the log, the diary or what the AI is told
state["locked"] = True
assert say("morning report") == brain.LOCKED
state["locked"] = False
alerts.record("usb", "SECRETSTICK was plugged in.")
assert "SECRETSTICK" in say("morning report") and at_laptop.private
assert "SECRETSTICK" not in repr(at_laptop.history)
assert "SECRETSTICK" in say("say that again") and at_laptop.private
for control in (False, True):
    telegram_bot.change(phone_control=control)
    for words in ("/report", "what happened overnight"):
        assert "SECRETSTICK" in phone.answer(words) and phone.turtle.private, (words, control)
assert ("report", "Morning report: what happened overnight") in telegram_bot.COMMANDS
brain.Brain.ask = lambda self, prompt, system=None: {"say": "Okay.", "actions": [{"type": "night_report"}, {"type": "alerts", "do": "time", "what": "report", "minutes": 0}]}
for control in (False, True):
    telegram_bot.change(phone_control=control)
    answer = phone.answer("something only the AI understands")
    assert answer.startswith(brain.NOT_FROM_PHONE) and "SECRETSTICK" not in answer, answer
assert "SECRETSTICK" not in say("something only the AI understands") and alerts.saved()["time"] == 450
for path in config.DATA_DIR.rglob("*"):
    if path.is_file() and path != alerts.RECORD:
        assert b"SECRETSTICK" not in path.read_bytes(), path

# ---- a wrong PIN that lands between the two questions to the log counts once
watcher = fresh()
log_now = [XML.format(20, "0xc0000380")]
alerts.wrong_pins, pretend_pins = isolate.real_wrong_pins, alerts.wrong_pins


def growing(query, most):
    after = int(query.split("EventRecordID>")[1].split(")")[0]) if "EventRecordID>" in query else 0
    found = [xml for xml in log_now if alerts._number(xml) > after][:most]
    if query == "*" and len(log_now) == 2:          # right after the first question, one more is written
        log_now.insert(0, XML.format(22, "0xc0000380"))
    return found


alerts._query = growing
watcher.state["record_id"] = 20
log_now.insert(0, XML.format(21, "0xc0000380"))
passes(watcher, 6)
assert watcher.state["record_id"] == 22 and len(kinds("pin")) == 2, (watcher.state["record_id"], alerts.happened())
alerts.wrong_pins = pretend_pins

# ---- gone just before the sleep and back just after it: not plugged in again
watcher = fresh()
plug("cam", "Integrated Camera")
passes(watcher, 20)
camera = plugged.pop("cam")
passes(watcher, 2)
told.clear()
clock[0] += 3 * 3600
state["locked"] = True
watcher.look()
plugged["cam"] = camera
assert settle(watcher) == [], told
state["locked"] = False

# ---- "read my screen and what happened last night": private, even when the screen can't be read
alerts.record("usb", "SECRETSTICK was plugged in.")
tools.UI_HOOKS["night_report"] = watcher.asked_report
both = brain.Brain(tools.Reminders())
real_quick, tools.quick_reply = tools.quick_reply, lambda words, remote=False: ("", [{"type": "screen", "do": "read"}, {"type": "night_report"}])
answer = both.handle("two wishes at once")[0]
tools.quick_reply = real_quick
assert "SECRETSTICK" in answer and both.private and both.last_private and both.to_send[1], (answer, both.private)
assert "SECRETSTICK" not in repr(both.history), both.history

# ---- the real guard writes down what it saw, after the lock; a problem with that doesn't stop the pictures
import camera  # noqa: E402

order = []


class GuardBot(Bot):
    def send_pictures(self, pictures):
        order.append("pictures")


def lock_as(answer):
    pc.lock = lambda: order.append(("lock", len(kinds("guard")))) or answer


fresh()
telegram_bot.change(phone_control=False, phone_files=False)
real_guard = guard.Guard(lambda: GuardBot())
for answer, words in (("Locking your laptop.", "I locked it"), ("I couldn't lock the laptop.", "couldn't lock")):
    before = len(kinds("guard"))
    lock_as(answer)
    order.clear()
    real_guard._alarm()
    assert order[0] == ("lock", before) and len(kinds("guard")) == before + 1 and words in kinds("guard")[-1]["text"], (order, alerts.happened())
good_note, alerts.note_guard = alerts.note_guard, broken
order.clear()
real_guard._alarm()
assert order[-1] == "pictures", order
alerts.note_guard = good_note

# ---- an unknown voice doesn't hear the report while the guard is armed; your own voice and your phone do
fresh()
watcher = new_look()
tools.UI_HOOKS["night_report"] = watcher.asked_report
alerts.record("usb", "SECRETSTICK was plugged in.")
speaker = brain.Brain(tools.Reminders())
speaker.stranger = lambda: state["locked"] and not watch.voice
for situation in ("armed", "busy"):
    setattr(watch, situation, True)
    assert speaker.handle("morning report")[0] == guard.NOT_BY_VOICE, situation
    assert "SECRETSTICK" in phone.answer("morning report"), situation
    watch.voice = True
    assert "SECRETSTICK" in speaker.handle("morning report")[0]
    watch.voice = False
    setattr(watch, situation, False)
assert "SECRETSTICK" in speaker.handle("morning report")[0]
# ... and the pop-up that comes by itself says nothing while the guard is armed
for situation in ("armed", "busy"):
    clock[0] = day(24, 3, 0)
    fresh()
    setattr(watch, situation, True)
    watcher = starts(day(24, 8, 0))
    assert len(told) == 1 and popups == ["Your morning report is ready. Say: morning report."], (situation, popups)
watch.armed = watch.busy = False

# ---- the first start says when it began to look, also after a damaged "still here" file
fresh()
alerts.RECORD.unlink()
alerts.ALIVE.write_text("{", "utf-8")
watcher = starts(day(24, 9, 0))
assert "I only started looking at 9:00 AM" in watcher.report(), watcher.report()

# ---- a record that is in use, or a full disk: kept in memory, saved later, and the report says so
watcher = quiet_fresh(day(24, 3, 0))
alerts.RECORD.unlink()
alerts.record("guard", "Someone touched the laptop and I locked it.", at=day(24, 1, 0))
real_write, real_read = store.write_json, pathlib.Path.read_text


def full(path, data):
    if path == alerts.RECORD:
        raise OSError("disk full")
    real_write(path, data)


def in_use(self, *args, **kwargs):
    if self == alerts.RECORD:
        raise PermissionError("in use")
    return real_read(self, *args, **kwargs)


for how in ("full", "in use"):
    if how == "full":
        store.write_json = full
    else:
        pathlib.Path.read_text = in_use
    alerts.record("usb", f"Thing {how} was plugged in.", at=day(24, 2, 0))
    text = watcher.report()
    assert "couldn't save or read my record" in text and "Nothing happened" not in text, (how, text)
    assert f"Thing {how}" in text, (how, text)
    store.write_json, pathlib.Path.read_text = real_write, real_read
    passes(watcher, 4)
    assert not alerts._unsaved and f"Thing {how}" in alerts.RECORD.read_text("utf-8"), how
    assert "couldn't save" not in watcher.report() and "1:00 AM" in watcher.report(), watcher.report()
store.write_json = full
for number in range(600):
    alerts.record("guard", str(number))
assert len(alerts._unsaved) == alerts.MOST
store.write_json = real_write
alerts._unsaved.clear()

# ---- a USB device that went in while Turtle was closed is new; only the very first start takes what is there as known
fresh()
watcher = new_look()
told.clear()
plug("while closed", "Thing")
watcher = new()
passes(watcher, 10)
assert len(told) == 1 and "Thing" in told[0] and len(kinds("usb")) == 1, told
told.clear()
watcher = new()                                          # now it is known
passes(watcher, 10)
assert told == [] and len(kinds("usb")) == 1, told

# ---- a password count that fails stays a problem between its tries, and the report says it
watcher = quiet_fresh(day(24, 3, 0))
alerts.bad_password_count = broken
state["locked"] = True
passes(watcher, 6)
for _ in range(10):
    clock[0] += 0.5
    watcher.look()
    assert "_passwords" in watcher.failing
assert "password count" in watcher.report() and "Nothing happened" not in watcher.report(), watcher.report()
alerts.bad_password_count = good_count
passes(watcher, 6)
assert "password count" not in watcher.report()

# ---- PIN, password, password within seconds: three tries
watcher = fresh()
state["locked"] = True
passes(watcher, 6)
wrong_pin(watcher)
passes(watcher, 6)
for count in (1, 2):
    state["count"] = count
    passes(watcher, 6)
assert len(kinds("pin")) == 1 and len(kinds("password")) == 2 and len(told) == 1 and "3 times" in told[0], (alerts.happened(), told)

# ---- the clock is set back: nothing waits until it has caught up
watcher = fresh()
for _ in range(3):
    wrong_pin(watcher)
assert len(told) == 1
clock[0] -= 6 * 3600
state["locked"] = True
passes(watcher, 6)
for count in (1, 2, 3):
    state["count"] = count
    passes(watcher, 6)
assert len(told) == 2 and "3 times" in told[1], told
assert alerts.store.read_json(alerts.ALIVE, dict)["at"] <= clock[0]
state["locked"] = False

# ---- a damaged "what" in the switches
alerts.FILE.write_text('{"burst": {"what": 5, "times": 5}}', "utf-8")
assert alerts.saved()["burst"]["what"] == []

# ---- "send me the morning report" from the phone is the report, not a search for a file
import phone_files  # noqa: E402

fresh()
watcher = new_look()
tools.UI_HOOKS["night_report"] = watcher.asked_report
alerts.record("usb", "SECRETSTICK was plugged in.")
replies = []
phone.send = lambda token, chat, words, waits=None: replies.append(words)
for files in (False, True):
    telegram_bot.change(phone_files=files)
    for words in ("give me the morning report", "show me the night report", "send me the overnight report", "Send me the morning report, please", "send the morning report"):
        replies.clear()
        phone.handle("T", {"from": {"id": 1}, "chat": {"type": "private", "id": 1}, "text": words, "date": time.time()})
        assert len(replies) == 1 and "SECRETSTICK" in replies[0], (words, files, replies)
    assert phone_files.parse("send me the morning report", remote=True) is None

# ---- "say that again" asks the guard too: what you heard at the desk is not for who comes after you
fresh()
watcher = new_look()
tools.UI_HOOKS["night_report"] = watcher.asked_report
alerts.record("usb", "SECRETSTICK was plugged in.")
speaker = brain.Brain(tools.Reminders())
speaker.stranger = lambda: state["locked"] and not watch.voice
for ask in ("morning report", "two wishes at once"):
    if ask != "morning report":
        tools.quick_reply = lambda words, remote=False: ("", [{"type": "screen", "do": "read"}, {"type": "night_report"}])
    assert "SECRETSTICK" in speaker.handle(ask)[0], ask
    tools.quick_reply = real_quick
    for situation in ("armed", "busy"):
        setattr(watch, situation, True)
        for words in ("say that again", "repeat that"):
            assert speaker.handle(words)[0] == guard.NOT_BY_VOICE, (ask, situation, words)
        watch.voice = True
        assert "SECRETSTICK" in speaker.handle("say that again")[0], (ask, situation)
        watch.voice = False
        setattr(watch, situation, False)
    assert "SECRETSTICK" in speaker.handle("say that again")[0], ask
speaker.handle("flip a coin")
watch.armed = True
assert guard.NOT_BY_VOICE != speaker.handle("say that again")[0]          # another answer may be repeated
watch.armed = False

# ---- a device name with half an emoji doesn't stop the record
watcher = fresh()
alerts.record("usb", "Phone \ud83d was plugged in.")
alerts.record("usb", "Second was plugged in.")
assert not alerts._unsaved and [e["text"] for e in kinds("usb")] == ["Phone  was plugged in.", "Second was plugged in."], alerts.happened()

# ---- Windows doesn't count wrong PINs here: once that is seen, a wrong password next to a wrong PIN counts
watcher = fresh()
state["locked"] = True
passes(watcher, 6)
wrong_pin(watcher)
passes(watcher, 6)
wrong_pin()
state["count"] = 1
passes(watcher, 6)
assert len(kinds("pin")) == 2 and len(kinds("password")) == 1, alerts.happened()
# ... and where it does count them, a wrong PIN stays one try
watcher = fresh()
state["locked"] = True
passes(watcher, 6)
for count in (1, 2):
    wrong_pin()
    state["count"] = count
    passes(watcher, 6)
assert len(kinds("pin")) == 2 and not kinds("password"), alerts.happened()
state["locked"] = False

# ---- a record that can't be saved is tried once a minute, not every two seconds
watcher = fresh()
tried = []


def full_again(path, data):
    if path == alerts.RECORD:
        tried.append(1)
        raise OSError("disk full")
    real_write(path, data)


store.write_json = full_again
alerts.record("usb", "Late was plugged in.")
passes(watcher, 120)
assert 2 <= len(tried) <= 5, len(tried)
store.write_json = real_write
passes(watcher, 62)
assert not alerts._unsaved and "Late" in alerts.RECORD.read_text("utf-8")

# ---- the record is in use only for the first moment of the report: it still doesn't say that nothing happened
watcher = quiet_fresh(day(24, 3, 0))
alerts.record("usb", "Early was plugged in.")
real_list, reads = store.read_json, []


def first_read_fails(path, kind):
    if path == alerts.RECORD:
        reads.append(1)
        if len(reads) == 1:
            store._locked().add(path)
            return kind()
        store._locked().discard(path)
    return real_list(path, kind)


store.read_json = first_read_fails
text = watcher.report()
store.read_json = real_list
store._locked().discard(alerts.RECORD)
assert "Early" in text or "couldn't save or read my record" in text, text

# ---- after a break the report says exactly what was missed: a device that came and went
watcher = quiet_fresh(day(24, 3, 0))
alerts.record_gap("off", day(24, 1, 0), day(24, 2, 0))
assert "plugged in and taken out again during such a break" in watcher.report(), watcher.report()

# ---- its own thread: it looks by itself, and a reader that throws doesn't end it
assert not [t for t in threading.enumerate() if t.name == "alerts"]
fresh()
looked = []
alerts.usb_devices = lambda: looked.append(1) or broken()
alerts.LOOK = 0.01
watcher = new()
watcher.start()
for _ in range(3):
    wrong_pin()
end = time.time() + 5
while time.time() < end and not (told and len(looked) > 3):
    time.sleep(0.01)
thread = [t for t in threading.enumerate() if t.name == "alerts"]
assert len(thread) == 1 and thread[0].daemon and told and len(looked) > 3, (told, len(looked))
watcher.look = sys.exit                                  # ends the pretend thread quietly
thread[0].join(5)
assert not thread[0].is_alive()
print("test_alerts ok")
