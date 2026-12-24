"""
alerts.py - tells your phone about things you should know: "turn off the password alerts", "are the USB alerts on", "morning report".

  * A wrong PIN or password: every one is written down. At the third within 5 minutes your phone gets one message, and while
    it goes on at most one more every 15 minutes. (You mistype your own PIN now and then, so a single one says nothing.)
  * A USB device: a message when one is plugged in that was never here before. While the laptop is locked or the guard is
    on, every one counts, also one Turtle knows: a stick that looks like a keyboard is the dangerous kind. Turtle never
    opens or reads anything on it.
  * The morning report: what happened since 10 PM, once a day at 8 or later (not after 2 PM), written to your phone and as
    a silent pop-up, never said aloud on its own. Also when you ask. It says when Turtle wasn't running or the laptop slept,
    so that "nothing happened" never means "nobody looked".
  * What happened is kept in data/happened.json for 14 days. The guard adds what it saw.

It only reads: the times of failed sign-ins in Windows' own log (never the user name that is in there) and the number of
wrong passwords of your account. It needs no administrator rights. It runs on its own, next to the guard, and can't
hold it up. It can't do anything while the laptop sleeps, is off, or while Turtle is closed; the sign-in log is read
afterwards.
"""

import ctypes
import datetime as dt
import logging
import re
import threading
import time
from ctypes import wintypes

import config
import pc
import store

log = logging.getLogger("turtle.alerts")

FILE = config.DATA_DIR / "alerts.json"          # your switches, and where it got to
ALIVE = config.DATA_DIR / "alive.json"          # when Turtle last looked: after that, it wasn't running
RECORD = config.DATA_DIR / "happened.json"      # what happened
DAYS, MOST = 14, 500                            # so long and so much is kept
TRIES, WITHIN = 3, 5 * 60                       # so many wrong tries in so few seconds: a message
AGAIN = 15 * 60                                 # ... and then at most one more in this time
SETTLE, GONE = 2, 8                             # a new USB device gets a moment to get its name; so long away means unplugged
KNOWN, NAMED = 200, 5                           # USB devices remembered, and named in one message
RECENT = 10 * 60                                # after a restart or sleep: no message about tries older than this
GAP, ALIVE_EVERY = 2 * 60, 60                   # so long between two looks: a gap; "still here" is written so often
MORNING, LATEST = 8 * 60, 14 * 60               # minutes after midnight: the report's usual time, and when it is too late for it
BOT_WAIT = 5 * 60                               # just after the start, so long for the Telegram bot to be ready
LOOK, COUNT_LOCKED, COUNT_OPEN = 2, 5, 60       # seconds between two looks, and between two reads of the password count
SAVE_AGAIN = 60                                 # seconds between two tries to save what could not be saved


# ---------------------------------------------------------------- reading Windows
SIGN_INS = "Microsoft-Windows-HelloForBusiness/Operational"
WRONG_PIN = "0xc0000380"                        # AuthenticationErrorSubStatus of event 7001


def _query(query: str, most: int) -> list:
    """The newest events of the sign-in log that fit, as XML. An OSError if the log can't be read."""
    api = ctypes.WinDLL("wevtapi", use_last_error=True)
    api.EvtQuery.restype = ctypes.c_void_p
    api.EvtQuery.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    api.EvtNext.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), wintypes.DWORD, wintypes.DWORD,
                            ctypes.POINTER(wintypes.DWORD)]
    api.EvtRender.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD)]
    api.EvtClose.argtypes = [ctypes.c_void_p]
    results = api.EvtQuery(None, SIGN_INS, query, 0x1 | 0x200)          # a log by its name, the newest first
    if not results:
        raise ctypes.WinError(ctypes.get_last_error())
    found = []
    try:
        while len(found) < most:
            event, count = ctypes.c_void_p(), wintypes.DWORD()
            if not api.EvtNext(results, 1, ctypes.byref(event), 2000, 0, ctypes.byref(count)):
                if ctypes.get_last_error() != 259:                      # 259: there are no more
                    raise ctypes.WinError(ctypes.get_last_error())
                break
            try:
                used, properties = wintypes.DWORD(), wintypes.DWORD()
                api.EvtRender(None, event, 1, 0, None, ctypes.byref(used), ctypes.byref(properties))      # how long is it?
                text = ctypes.create_unicode_buffer(used.value // 2 + 1)
                if not api.EvtRender(None, event, 1, ctypes.sizeof(text), text, ctypes.byref(used), ctypes.byref(properties)):
                    raise ctypes.WinError(ctypes.get_last_error())
                found.append(text.value)
            finally:
                api.EvtClose(event)
    finally:
        api.EvtClose(results)
    return found


def _number(xml: str) -> int:
    return int(re.search(r"<EventRecordID>(\d+)<", xml).group(1))


def wrong_pins(after):
    """(the newest number in the sign-in log, [(number, when)] of the wrong PINs after `after`). after None: only the newest.
    The events also hold your user name: nothing but the number, the time and the reason is ever taken out of them."""
    newest = _query("*", 1)
    newest = _number(newest[0]) if newest else 0
    found = []
    if after is not None and newest > after:
        for xml in _query(f"*[System[(EventID=7001) and (EventRecordID>{int(after)})]]", 200):
            if re.search(rf"""Name=['"]AuthenticationErrorSubStatus['"]>{WRONG_PIN}<""", xml):
                when = re.search(r"""<TimeCreated SystemTime=['"]([^'"]+)['"]""", xml).group(1)
                found.append((_number(xml), dt.datetime.fromisoformat(when).timestamp()))
    found.sort()
    return max([newest, *(number for number, _ in found)]), found        # one may have been written in between


class _Account(ctypes.Structure):                 # Windows' USER_INFO_3
    _fields_ = [("name", wintypes.LPWSTR), ("password", wintypes.LPWSTR), ("password_age", wintypes.DWORD), ("priv", wintypes.DWORD),
                ("home_dir", wintypes.LPWSTR), ("comment", wintypes.LPWSTR), ("flags", wintypes.DWORD), ("script_path", wintypes.LPWSTR),
                ("auth_flags", wintypes.DWORD), ("full_name", wintypes.LPWSTR), ("usr_comment", wintypes.LPWSTR), ("parms", wintypes.LPWSTR),
                ("workstations", wintypes.LPWSTR), ("last_logon", wintypes.DWORD), ("last_logoff", wintypes.DWORD),
                ("acct_expires", wintypes.DWORD), ("max_storage", wintypes.DWORD), ("units_per_week", wintypes.DWORD),
                ("logon_hours", ctypes.c_void_p), ("bad_pw_count", wintypes.DWORD), ("num_logons", wintypes.DWORD),
                ("logon_server", wintypes.LPWSTR), ("country_code", wintypes.DWORD), ("code_page", wintypes.DWORD),
                ("user_id", wintypes.DWORD), ("primary_group_id", wintypes.DWORD), ("profile", wintypes.LPWSTR),
                ("home_dir_drive", wintypes.LPWSTR), ("password_expired", wintypes.DWORD)]


def bad_password_count() -> int:
    """How many wrong passwords Windows has counted for your account. A good sign-in probably sets it back to 0.
    It is not proven that this number moves on every laptop (with a PIN or a Microsoft account it may stay at 0)."""
    name, size = ctypes.create_unicode_buffer(257), wintypes.DWORD(257)
    if not ctypes.WinDLL("advapi32", use_last_error=True).GetUserNameW(name, ctypes.byref(size)):
        raise ctypes.WinError(ctypes.get_last_error())
    api = ctypes.WinDLL("netapi32")
    api.NetUserGetInfo.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    api.NetApiBufferFree.argtypes = [ctypes.c_void_p]
    found = ctypes.c_void_p()
    error = api.NetUserGetInfo(None, name.value, 3, ctypes.byref(found))
    if error:
        raise OSError(f"NetUserGetInfo failed ({error})")
    try:
        return ctypes.cast(found, ctypes.POINTER(_Account)).contents.bad_pw_count
    finally:
        api.NetApiBufferFree(found)


def _usb_ids() -> list:
    """The device ids of everything USB that is plugged in now. An OSError if Windows can't say."""
    api = ctypes.WinDLL("cfgmgr32")
    size, flags = wintypes.ULONG(), 0x1 | 0x100                    # only the "USB" ones, only those that are there now
    error = api.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), "USB", flags)
    if not error:
        text = ctypes.create_unicode_buffer(size.value)
        error = api.CM_Get_Device_ID_ListW("USB", text, size, flags)
    if error:
        raise OSError(f"the list of USB devices failed ({error})")
    return [name for name in text[:].split("\0") if name]


def _registry(name: str) -> dict:
    """What Windows wrote down about one device."""
    import winreg
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Enum\{name}") as key:
            for value in ("FriendlyName", "DeviceDesc", "Service"):
                try:
                    found[value] = str(winreg.QueryValueEx(key, value)[0])
                except OSError:
                    pass
    except OSError:
        pass
    return found


def usb_devices() -> list:
    """[{"id", "name", "storage"}], one for each thing that is plugged in: not its parts, and no hubs."""
    every = {name: _registry(name) for name in _usb_ids()}
    storage = {name for name, about in every.items() if about.get("Service", "").lower() in ("usbstor", "uaspstor")}
    models = {name.split("&MI_")[0] for name in storage if "&MI_" in name}         # one part of it is a disk
    found = []
    for name, about in every.items():
        if "&MI_" in name or "ROOT_HUB" in name or about.get("Service", "").lower() in ("usbhub", "usbhub3"):
            continue
        label = (about.get("FriendlyName") or about.get("DeviceDesc") or "").split(";")[-1].strip()      # "@usb.inf,%x%;Name"
        found.append({"id": name, "name": label, "storage": name in storage or name.rsplit("\\", 1)[0] in models})
    return found


def _label(device: dict) -> str:
    return "a USB stick or disk" if device["storage"] else device["name"] or "a USB device"


# ---------------------------------------------------------------- the switches, and the record
_lock = threading.RLock()


def _number_or(value, otherwise):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and -1 < value < 4e10 else otherwise


def saved() -> dict:
    found = store.read_json(FILE, dict)
    burst = found.get("burst") if isinstance(found.get("burst"), dict) else {}
    times = burst.get("times") if isinstance(burst.get("times"), list) else []
    what = burst.get("what") if isinstance(burst.get("what"), list) else []
    known = found.get("known")
    sent, at = found.get("report_sent"), found.get("time")
    return {"password": found.get("password") is not False,
            "report": found.get("report") is not False,
            "time": at if type(at) is int and 0 <= at < LATEST else MORNING,
            "report_sent": sent if isinstance(sent, str) else "",
            "usb": found.get("usb") is not False,
            "known": [name for name in known if isinstance(name, str)][-KNOWN:] if isinstance(known, list) else None,      # None: never looked
            "record_id": _number_or(found.get("record_id"), None),
            "burst": {"times": [t for t in times if _number_or(t, None) is not None][-TRIES:],
                      "count": _number_or(burst.get("count"), 0), "said": _number_or(burst.get("said"), 0),
                      "told": _number_or(burst.get("told"), 0), "reached": burst.get("reached") is True,
                      "what": [w for w in ("PIN", "password") if w in what]}}


def change(**values):
    with _lock:
        store.write_json(FILE, {**saved(), **values})


def _keep(**values):
    """What the thread notes for itself: a full disk or a locked file only goes into the log."""
    try:
        change(**values)
    except OSError as error:
        log.warning("Couldn't save: %s", error)


_unsaved = []               # what couldn't be saved yet: the record was in use, or the disk is full


def _joined(entries: list) -> list:
    """A short wake-up in the middle of a night's sleep doesn't cut the sleep in two."""
    found, last = [], None
    for entry in entries:
        if entry["kind"] == "gap":
            if last and last["text"] == entry["text"] and _number_or(entry.get("start"), 0) - last["at"] < GAP:
                last["at"] = entry["at"]
                continue
            entry = last = dict(entry)
        found.append(entry)
    return found


def _on_disk() -> list:
    since = Alerts.now() - DAYS * 86400
    return [e for e in store.read_json(RECORD, list)
            if isinstance(e, dict) and isinstance(e.get("kind"), str) and isinstance(e.get("text"), str) and since < _number_or(e.get("at"), 0)]


def happened() -> list:
    """[{"at": when, "kind": "pin", "text": ...}], the oldest first."""
    with _lock:
        return _joined(_on_disk() + _unsaved)[-MOST:]


def save_record() -> bool:
    """Writes down what is still only in memory. False: it can't be done now."""
    with _lock:
        if not _unsaved:
            return True
        entries = happened()
        if store.locked(RECORD) or not store.try_write_json(RECORD, entries):
            return False
        _unsaved.clear()
        return True


def record(kind: str, text: str, at=None, **more):
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "ignore")      # half an emoji in a device's name can't be saved
    with _lock:
        _unsaved.append({"at": Alerts.now() if at is None else at, "kind": kind, "text": text[:200], **more})
        del _unsaved[:-MOST]
        save_record()


def record_gap(how: str, start: float, end: float):
    """how: "off" (Turtle wasn't running) or "sleep"."""
    record("gap", how, end, start=start)


def note_guard(locked: bool):
    """The guard saw a touch."""
    record("guard", "Someone touched the laptop" + (" and I locked it." if locked else ", but I couldn't lock it."))


def at_time(when: float) -> str:
    return time.strftime("%I:%M %p", time.localtime(when)).lstrip("0")


# ---------------------------------------------------------------- the report
def _times(entries) -> str:
    """"(1:38 AM, 1:40 AM)": each time once, and not a list without end."""
    times = list(dict.fromkeys(at_time(e["at"]) for e in entries))
    return "(" + ", ".join(times[:5]) + (f" and {len(times) - 5} more" if len(times) > 5 else "") + ")"


def _events(entries: list, since: float) -> list:
    import missed
    found = [e for e in entries if e["at"] >= since]
    said = []
    guard = [e for e in found if e["kind"] == "guard"]
    if guard:
        said.append(f"The guard saw someone touch the laptop {_times(guard)}."
                    + (" It couldn't always lock it." if any("couldn't" in e["text"] for e in guard) else ""))
    wrong = [e for e in found if e["kind"] in ("pin", "password")]
    if wrong:
        what = " or ".join(name for kind, name in (("pin", "PIN"), ("password", "password")) if any(e["kind"] == kind for e in wrong))
        said.append(f"Someone typed a wrong {what} {'once' if len(wrong) == 1 else f'{len(wrong)} times'} {_times(wrong)}.")
    usb = [e for e in found if e["kind"] == "usb"]
    if usb:
        names = [f"{e['text'].removesuffix(' was plugged in.')} ({at_time(e['at'])})" for e in usb]
        said.append("Plugged in: " + ", ".join(names[:NAMED]) + (f" and {len(names) - NAMED} more" if len(names) > NAMED else "") + ".")
    unanswered = [i for i in missed.load() if i.get("unanswered") and i["at"] >= since]
    if unanswered:
        said.append(f"You missed an alarm {_times(unanswered)}.")
    return said


def _gaps(entries: list, since: float, now: float) -> list:
    gaps = [e for e in entries if e["kind"] == "gap" and e["at"] > since and isinstance(e.get("start"), (int, float))]
    longest = sorted(sorted(gaps, key=lambda e: e["start"] - e["at"])[:NAMED], key=lambda e: e["start"])

    def moment(when):                           # more than a day ago: the day too
        return (time.strftime("%A ", time.localtime(when)) if now - when > 86400 else "") + at_time(when)
    said = [f"I only started looking at {moment(e['at'])}." for e in entries if e["kind"] == "began" and e["at"] > since][:1]
    said += [f"{'Turtle wasn' + chr(39) + 't running' if e['text'] == 'off' else 'The laptop slept'} from {moment(e['start'])} to {moment(e['at'])}."
             for e in longest]
    if len(gaps) > NAMED:
        said.append(f"There were {len(gaps) - NAMED} shorter breaks too.")
    if longest:
        said.append("USB devices plugged in and taken out again during such a break are not counted.")
    return said




# ---------------------------------------------------------------- the thread
class Alerts:
    now = staticmethod(time.time)

    def __init__(self, bot, watchman=None, notify=lambda title, words: None):
        """bot: a function that gives the Telegram bot, or None. watchman: the guard. notify(title, words): a pop-up."""
        self.bot, self.watchman, self.notify = bot, watchman, notify
        self.begun = self.now()
        self.waiting = []                       # messages for a bot that is not ready yet: (words, private, lost)
        self.state = None                       # what is in alerts.json, once it could be read
        self.failing = set()                    # parts that have a problem now: each is written in the log once
        self.seen, self.alive = None, 0.0       # the last look, and when that was last written down
        self.count, self.next_count, self.was_locked = None, 0.0, False
        self.pins = 0                           # wrong PINs found since the password count was last read
        self.pins_counted = True                # does Windows count a wrong PIN as a wrong password too? Seen on the way
        self.next_save = 0.0
        self.present = None                     # the USB devices that are plugged in; None before the first look
        self.gone, self.new = {}, {}            # missing since when; just plugged in: id -> (when, device, on guard?)

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="alerts").start()

    def _loop(self):
        while True:
            self.look()
            time.sleep(LOOK)

    def look(self):
        """Every part by itself: what goes wrong in one never stops the others."""
        for part in (self._breaks, self._pins, self._passwords, self._warn, self._usb, self._morning, self._send_waiting, self._save):
            try:
                if part() is not False:                 # False: it did nothing this time
                    self.failing.discard(part.__name__)
            except Exception:
                if part.__name__ not in self.failing:
                    self.failing.add(part.__name__)
                    log.exception("The alerts had a problem")

    def _save(self):
        """What couldn't be saved: once a minute, because each try that fails is a line in the log."""
        now = self.now()
        if 0 < self.next_save - now <= SAVE_AGAIN:
            return False
        self.next_save = 0.0 if save_record() else now + SAVE_AGAIN

    def _load(self) -> bool:
        if self.state is None:
            found = saved()
            if not store.locked(FILE):
                self.state = found
        return self.state is not None

    # ------------------------------------------------------------ when nobody looked
    def _breaks(self):
        now = self.now()
        if self.seen is None:                                    # the first look: since when was Turtle not running?
            last = _number_or(store.read_json(ALIVE, dict).get("at"), None)
            if store.locked(ALIVE):
                return
            if last is None:                                     # nothing says anybody ever looked
                record("began", "", now)
            elif now - last > GAP:
                record_gap("off", last, now)
        elif now - self.seen > GAP:                              # the clock jumped: the laptop slept
            record_gap("sleep", self.seen, now)
            self.alive = 0.0
            self.gone = {}                                       # USB: what is missing now may just not be awake yet
        self.seen = now
        if not 0 <= now - self.alive < ALIVE_EVERY:              # below 0: the clock was set back
            self.alive = now
            store.try_write_json(ALIVE, {"at": now})

    # ------------------------------------------------------------ the morning report
    def asked_report(self, action) -> str:
        """You asked for it. It tells who tried to get in, so while the guard is on an unknown voice doesn't hear it."""
        if self._held() and action.get("phone") is not True:
            import guard
            return guard.NOT_BY_VOICE
        return self.report()

    def report(self) -> str:
        now = self.now()
        evening = dt.datetime.fromtimestamp(now).replace(hour=22, minute=0, second=0, microsecond=0) - dt.timedelta(days=1)
        since = max(evening.timestamp(), now - 86400)
        since_words = at_time(since).replace(":00", "")
        saved_all = save_record()
        entries, unread = happened(), store.locked(RECORD)       # read once: what is said and what is missing belong together
        events, gaps = _events(entries, since), _gaps(entries, since, now)
        blind = [words for part, words in (("_pins", "I couldn't read the sign-in log, so I don't know about wrong PINs."),
                                           ("_passwords", "I couldn't read the password count, so I don't know about wrong passwords."),
                                           ("_usb", "I couldn't look for USB devices.")) if part in self.failing]
        if not saved_all or unread:
            blind.append("I couldn't save or read my record just now, so this may not be everything.")
        if events:
            first = f"Since {since_words}: {events[0]}"
            return " ".join([first, *events[1:], *gaps, *blind])
        first = f"I saw nothing since {since_words}." if gaps or blind else f"Nothing happened since {since_words}."
        return " ".join([first, *gaps, *blind])

    def _morning(self):
        """By itself: once a day, to your phone and as a silent pop-up."""
        if not self._load() or not self.state["report"]:
            return
        now = self.now()
        local = dt.datetime.fromtimestamp(now)
        today = local.date().isoformat()
        if not self.state["time"] <= local.hour * 60 + local.minute < LATEST or self.state["report_sent"] == today:
            return
        import telegram_bot
        bot, linked = self.bot(), telegram_bot.settings()
        reachable = bool(bot and bot.reachable())
        if not reachable and linked.get("owner") and linked.get("enabled") and 0 <= now - self.begun < BOT_WAIT:
            return                                               # the bot starts a moment after Turtle
        self.state["report_sent"] = today
        _keep(report_sent=today)                                 # first: it must never come twice
        words = self.report()
        if reachable:
            bot.tell(words, private=True, waits=telegram_bot.AN_HOUR, lost="I couldn't send the morning report to your phone. Say: morning report.")
        self.notify(config.NAME, "Your morning report is ready. Say: morning report." if self._guarded() else words)      # not for a stranger's eyes

    # ------------------------------------------------------------ wrong PINs and passwords
    def _pins(self):
        if not self._load():
            return
        after = self.state["record_id"]
        newest, found = wrong_pins(after)
        if after is not None and newest < after:                 # the log was cleared: its numbers start again
            newest, found = wrong_pins(0)
        for _, at in found:
            self.pins += 1
            self._wrong("pin", "PIN", at)
        if newest != after or found:
            self.state["record_id"] = newest
            _keep(record_id=newest, burst=self.state["burst"])

    def _passwords(self):
        """Looked at mostly while the laptop is locked: that is when somebody else tries."""
        if not self._load():
            return
        now, locked = self.now(), pc.locked()
        if 0 < self.next_count - now <= COUNT_OPEN and locked == self.was_locked:
            return False                                         # not its turn: that says nothing about whether it works
        still_locked = locked and self.was_locked
        self.next_count, self.was_locked = now + (COUNT_LOCKED if locked else COUNT_OPEN), locked
        count = bad_password_count()
        rose = 0 if self.count is None else count - self.count
        if still_locked and self.count is not None and 0 <= rose < self.pins:
            self.pins_counted = False
        rose, self.pins, self.count = rose - (self.pins if self.pins_counted else 0), 0, count          # a wrong PIN must not count twice
        if locked and rose > 0:
            for _ in range(min(rose, 20)):
                self._wrong("password", "password", now)
            _keep(burst=self.state["burst"])

    def _wrong(self, kind: str, what: str, at: float):
        record(kind, f"Somebody typed a wrong {what}.", at)
        burst = self.state["burst"]
        times = burst["times"]
        if not times or not -60 <= at - times[-1] <= (AGAIN if burst["reached"] else WITHIN):      # quiet long enough: a new row
            times, burst["count"], burst["said"], burst["reached"], burst["what"] = [], 0, 0, False, []
        burst["times"] = (times + [at])[-TRIES:]
        burst["count"] += 1
        burst["what"] = [w for w in ("PIN", "password") if w == what or w in burst["what"]]
        if len(burst["times"]) == TRIES and at - burst["times"][0] <= WITHIN:
            burst["reached"] = True

    def _warn(self):
        if not self._load():
            return
        burst, now = self.state["burst"], self.now()
        if not burst["reached"] or burst["count"] <= burst["said"] or 0 <= now - burst["told"] < AGAIN or now - burst["times"][-1] >= RECENT:
            return
        burst["said"], burst["told"] = burst["count"], now
        _keep(burst=burst)                                        # first: a restart must not say it again
        if self.state["password"]:
            words = f"Someone typed a wrong {' or '.join(burst['what'])} {burst['count']} times ({at_time(burst['times'][-1])})."
            self._tell(words)

    # ------------------------------------------------------------ USB
    def _guarded(self) -> bool:
        """Is nobody meant to be at the laptop?"""
        guard = self.watchman
        return pc.locked() or bool(guard and (guard.armed or guard.busy or guard.watching()))

    def _usb(self):
        if not self._load():
            return
        devices, now = {d["id"]: d for d in usb_devices()}, self.now()
        if self.present is None:
            if self.state["known"] is None:                  # the very first start: what is in already is nothing new
                self.present = set(devices)
                self._remember(devices)
                return
            self.present = set(devices) & set(self.state["known"])      # anything else went in while Turtle was closed
        for name in self.present - set(devices):
            if not 0 <= now - self.gone.setdefault(name, now) < GONE:
                self.present.discard(name)
        for name, device in devices.items():
            self.gone.pop(name, None)
            if name not in self.present:
                self.present.add(name)
                self.new[name] = (now, device, self._guarded())
            elif name in self.new:                           # its name can come a moment later
                self.new[name] = (self.new[name][0], device, self.new[name][2])
        if not self.new or 0 <= now - min(when for when, _, _ in self.new.values()) < SETTLE:
            return
        new, self.new = list(self.new.values()), {}          # all of them in one go: a dock brings several
        for when, device, _ in new:
            record("usb", f"{_label(device)} was plugged in.", when)
        known = set(self.state["known"] or [])
        worth = [_label(device) for _, device, guarded in new if guarded or device["id"] not in known]
        self._remember(device["id"] for _, device, _ in new)
        if worth and self.state["usb"]:
            names = ", ".join(worth[:NAMED]) + (f" and {len(worth) - NAMED} more" if len(worth) > NAMED else "")
            self._tell(f"Something was plugged into your laptop ({at_time(new[0][0])}): {names}.")

    def _remember(self, names):
        names, before = list(names), self.state["known"] or []
        known = ([name for name in before if name not in names] + names)[-KNOWN:]
        if known != self.state["known"]:
            self.state["known"] = known
            _keep(known=known)

    # ------------------------------------------------------------ to your phone
    def _tell(self, words: str, private=False, lost=""):
        """To your phone. Without a linked bot, or when it doesn't get ready, a silent pop-up."""
        import telegram_bot
        bot = self.bot()
        if bot and bot.reachable():
            bot.tell(words, private=private, waits=telegram_bot.AN_HOUR, lost=lost or f"I couldn't reach your phone. {words}")
            return
        linked = telegram_bot.settings()
        if linked.get("owner") and linked.get("enabled") and 0 <= self.now() - self.begun < BOT_WAIT:
            self.waiting.append((words, private, lost))           # the bot starts a moment after Turtle
        else:
            self.notify(config.NAME, words)

    def _send_waiting(self):
        bot = self.bot()
        if self.waiting and (bot and bot.reachable() or not 0 <= self.now() - self.begun < BOT_WAIT):
            waiting, self.waiting = self.waiting, []
            for message in waiting:
                self._tell(*message)

    # ------------------------------------------------------------ what you asked for
    def run(self, action) -> str:
        do, what = action.get("do"), action.get("what")
        if what == "both":                                       # "turn off the alerts"
            said = [self.run({**action, "what": one}) for one in (NAMES if do == "status" else ("password", "usb"))]
            return " ".join(said) if do == "status" else said[0] if said[0] == said[1] else f"Okay, the password alerts and the USB alerts are {do}."
        name, are = NAMES[what]
        if do == "status":
            found = saved()
            when = f", at {_clock(found['time'])}" if what == "report" and found[what] else ""
            state = f"on{when}" if found[what] else "off"              # no "yes" or "no": you may have asked "are they off?"
            return f"{name[0].upper()}{name[1:]} {are} {state}."
        if do in ("off", "time") and self._held() and action.get("phone") is not True:          # anybody could say it
            import guard
            return guard.NOT_BY_VOICE
        if do == "time":
            minutes = action.get("minutes")
            if type(minutes) is not int or not 0 <= minutes < LATEST:
                return "Pick a time before 2 PM, for example 7:30."
            self._set(time=minutes)
            return f"Okay, the morning report comes at {_clock(minutes)}." + ("" if saved()["report"] else " It is off: say, turn on the morning report.")
        self._set(**{what: do == "on"})
        return f"Okay, {name} {are} {do}."

    def _set(self, **values):
        change(**values)
        if self.state is not None:
            self.state.update(values)

    def _held(self) -> bool:
        return bool(self.watchman and self.watchman.held())


# ---------------------------------------------------------------- understanding what you said
NAMES = {"password": ("the password alerts", "are"), "usb": ("the USB alerts", "are"), "report": ("the morning report", "is")}
_WHAT = {"password": r"(?:(?:wrong )?(?:password|pin)(?: and (?:password|pin))? alerts?)", "usb": r"usb(?: (?:device|stick))? alerts?", "report": r"morning report", "both": r"alerts"}


def _clock(minutes: int) -> str:
    return f"{(minutes // 60 - 1) % 12 + 1}:{minutes % 60:02d} {'AM' if minutes < 12 * 60 else 'PM'}"


def _minutes(said: str):
    """"7:30", "seven", "1 pm", "noon" as minutes after midnight, or None."""
    import tools
    if said == "noon":
        return 12 * 60
    m = re.fullmatch(rf"(\d{{1,2}}|{'|'.join(tools.HOURS)})(?:[: ](\d\d))?(?: o'?clock)?(?: ?([ap]) ?m| in the (morning|afternoon))?", said)
    if not m:
        return None
    hour, minute = int(m[1]) if m[1].isdigit() else tools.HOURS[m[1]], int(m[2] or 0)
    half = "a" if m[3] == "a" or m[4] == "morning" else "p" if m[3] or m[4] else ""
    if half:
        hour = hour % 12 + (12 if half == "p" else 0)
    return hour * 60 + minute if hour < 24 and minute < 60 else None


def parse(text: str):
    """"Turn off the password alerts", "set the morning report to 7:30", "what happened last night" as an action, or None."""
    import tools
    t = " ".join(re.sub(r"[,!?]|\.(?!\d)", " ", text.lower().replace("\u2019", "'")).split())
    t = re.sub(rf"^(?:hey )?{tools.CALLED} ", "", t)
    t = re.sub(r"^(?:(?:okay|ok|please|now|(?:can|could|will|would) you) )+", "", t)
    t = re.sub(r"(?: (?:please|now|for me))+$", "", t)
    for what, words in _WHAT.items():
        name = rf"(?:all )?(?:the |my )?{words}"
        m = re.fullmatch(rf"(?:turn|switch) (on|off) {name}", t) or re.fullmatch(rf"(?:(?:turn|switch) )?{name} (on|off)", t)
        if m:
            return {"type": "alerts", "do": m[1], "what": what}
        m = re.fullmatch(rf"(?:(enable|activate)|disable|deactivate) {name}", t)
        if m:
            return {"type": "alerts", "do": "on" if m[1] else "off", "what": what}
        if re.fullmatch(rf"(?:are|is) {name} (?:on|off)|{name} status", t):
            return {"type": "alerts", "do": "status", "what": what}
    m = re.fullmatch(r"(?:set|change|put|move|make) (?:the |my )?morning report(?: time)? (?:to|for|at) (.+)", t)
    if m and _minutes(m[1]) is not None:
        return {"type": "alerts", "do": "time", "what": "report", "minutes": _minutes(m[1])}
    laptop = r"(?: (?:on|to|with) (?:my|the) (?:laptop|computer|pc))?"
    if re.fullmatch(r"(?:(?:give|tell|read|show|send) (?:me )?)?(?:the |my )?(?:morning|night|overnight) report", t) \
            or re.fullmatch(rf"what(?:'s| has)? happened{laptop} (?:last night|over ?night|during the night){laptop}", t):
        return {"type": "night_report"}
    return None
