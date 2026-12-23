"""tests/test_alerts.py - the message for a wrong PIN, the message for a USB device and the morning report. Pretend clock, event log, password count, USB list, guard and bot."""

import isolate

import datetime as dt
import threading

import alerts
import brain
import config
import guard
import pc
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
told, popups = [], []


class Bot:
    on = True

    def reachable(self):
        return self.on

    def tell(self, words, **more):
        told.append(words)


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
    for path in (alerts.FILE, alerts.RECORD):
        path.unlink(missing_ok=True)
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
assert "Yes" in say("are the password alerts on")
assert "off" in say("turn off the password alerts") and not alerts.saved()["password"]
assert "No" in say("are the password alerts on")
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
    assert "on" in say("turn on the password alerts")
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
assert "off" in say("turn off the USB alerts") and "No" in say("are the USB alerts on")
plug("new one", "Thing")
assert settle(watcher) == [] and len(kinds("usb")) == 1
assert "on" in say("turn on the USB alerts")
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

# ---- its own thread
assert not [t for t in threading.enumerate() if t.name == "alerts"]
print("test_alerts ok")
