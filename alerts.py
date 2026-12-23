"""
alerts.py - tells your phone about things you should know: "turn off the password alerts", "are the USB alerts on".

  * A wrong PIN or password: every one is written down. At the third within 5 minutes your phone gets one message, and while
    it goes on at most one more every 15 minutes. (You mistype your own PIN now and then, so a single one says nothing.)
  * A USB device: a message when one is plugged in that was never here before. While the laptop is locked or the guard is
    on, every one counts, also one Turtle knows: a stick that looks like a keyboard is the dangerous kind. Turtle never
    opens or reads anything on it.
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
RECORD = config.DATA_DIR / "happened.json"      # what happened
DAYS, MOST = 14, 500                            # so long and so much is kept
TRIES, WITHIN = 3, 5 * 60                       # so many wrong tries in so few seconds: a message
AGAIN = 15 * 60                                 # ... and then at most one more in this time
SETTLE, GONE = 2, 8                             # a new USB device gets a moment to get its name; so long away means unplugged
KNOWN, NAMED = 200, 5                           # USB devices remembered, and named in one message
RECENT = 10 * 60                                # after a restart or sleep: no message about tries older than this
BOT_WAIT = 5 * 60                               # just after the start, so long for the Telegram bot to be ready
LOOK, COUNT_LOCKED, COUNT_OPEN = 2, 5, 60       # seconds between two looks, and between two reads of the password count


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
    if after is not None:
        for xml in _query(f"*[System[(EventID=7001) and (EventRecordID>{int(after)})]]", 200):
            if re.search(rf"""Name=['"]AuthenticationErrorSubStatus['"]>{WRONG_PIN}<""", xml):
                when = re.search(r"""<TimeCreated SystemTime=['"]([^'"]+)['"]""", xml).group(1)
                found.append((_number(xml), dt.datetime.fromisoformat(when).timestamp()))
    return newest, sorted(found)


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
    known = found.get("known") if isinstance(found.get("known"), list) else []
    return {"password": found.get("password") is not False,
            "usb": found.get("usb") is not False,
            "known": [name for name in known if isinstance(name, str)][-KNOWN:],
            "record_id": _number_or(found.get("record_id"), None),
            "burst": {"times": [t for t in times if _number_or(t, None) is not None][-TRIES:],
                      "count": _number_or(burst.get("count"), 0), "said": _number_or(burst.get("said"), 0),
                      "told": _number_or(burst.get("told"), 0), "reached": burst.get("reached") is True,
                      "what": [w for w in ("PIN", "password") if w in (burst.get("what") or [])]}}


def change(**values):
    with _lock:
        store.write_json(FILE, {**saved(), **values})


def _keep(**values):
    """What the thread notes for itself: a full disk or a locked file only goes into the log."""
    try:
        change(**values)
    except OSError as error:
        log.warning("Couldn't save: %s", error)


def happened() -> list:
    """[{"at": when, "kind": "pin", "text": ...}], the oldest first."""
    since = Alerts.now() - DAYS * 86400
    return [e for e in store.read_json(RECORD, list)
            if isinstance(e, dict) and isinstance(e.get("kind"), str) and isinstance(e.get("text"), str) and since < _number_or(e.get("at"), 0)]


def record(kind: str, text: str, at=None):
    with _lock:
        entry = {"at": Alerts.now() if at is None else at, "kind": kind, "text": text[:200]}
        store.try_write_json(RECORD, (happened() + [entry])[-MOST:])


def note_guard(locked: bool):
    """The guard saw a touch."""
    record("guard", "Someone touched the laptop" + (" and I locked it." if locked else ", but I couldn't lock it."))


def at_time(when: float) -> str:
    return time.strftime("%I:%M %p", time.localtime(when)).lstrip("0")


# ---------------------------------------------------------------- the thread
class Alerts:
    now = staticmethod(time.time)

    def __init__(self, bot, watchman=None, notify=lambda title, words: None):
        """bot: a function that gives the Telegram bot, or None. watchman: the guard. notify(title, words): a pop-up."""
        self.bot, self.watchman, self.notify = bot, watchman, notify
        self.begun = self.now()
        self.waiting = []                       # messages for a bot that is not ready yet: (words, private, lost)
        self.state = None                       # what is in alerts.json, once it could be read
        self.failing = set()                    # parts that had a problem: each is written in the log once
        self.count, self.next_count, self.was_locked, self.last_pin = None, 0.0, False, 0.0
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
        for part in (self._pins, self._passwords, self._warn, self._usb, self._send_waiting):
            try:
                part()
                self.failing.discard(part.__name__)
            except Exception:
                if part.__name__ not in self.failing:
                    self.failing.add(part.__name__)
                    log.exception("The alerts had a problem")

    def _load(self) -> bool:
        if self.state is None:
            found = saved()
            if not store.locked(FILE):
                self.state = found
        return self.state is not None

    # ------------------------------------------------------------ wrong PINs and passwords
    def _pins(self):
        if not self._load():
            return
        after = self.state["record_id"]
        newest, found = wrong_pins(after)
        if after is not None and newest < after:                 # the log was cleared: its numbers start again
            newest, found = wrong_pins(0)
        for _, at in found:
            self.last_pin = max(self.last_pin, at)
            self._wrong("pin", "PIN", at)
        if newest != after or found:
            self.state["record_id"] = newest
            _keep(record_id=newest, burst=self.state["burst"])

    def _passwords(self):
        """Looked at mostly while the laptop is locked: that is when somebody else tries."""
        if not self._load():
            return
        now, locked = self.now(), pc.locked()
        if now < self.next_count and locked == self.was_locked:
            return
        self.next_count, self.was_locked = now + (COUNT_LOCKED if locked else COUNT_OPEN), locked
        count = bad_password_count()
        rose = 0 if self.count is None else count - self.count
        self.count = count
        if locked and rose > 0 and now - self.last_pin > 15:     # a wrong PIN must not count twice
            for _ in range(min(rose, 20)):
                self._wrong("password", "password", now)
            _keep(burst=self.state["burst"])

    def _wrong(self, kind: str, what: str, at: float):
        record(kind, f"Somebody typed a wrong {what}.", at)
        burst = self.state["burst"]
        times = burst["times"]
        if not times or at - times[-1] > (AGAIN if burst["reached"] else WITHIN):      # quiet long enough: a new row of tries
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
        if not burst["reached"] or burst["count"] <= burst["said"] or now - burst["told"] < AGAIN or now - burst["times"][-1] >= RECENT:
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
        if self.present is None:                             # what is in already is nothing new
            self.present = set(devices)
            self._remember(devices)
            return
        for name in self.present - set(devices):
            if now - self.gone.setdefault(name, now) >= GONE:
                self.present.discard(name)
        for name, device in devices.items():
            self.gone.pop(name, None)
            if name not in self.present:
                self.present.add(name)
                self.new[name] = (now, device, self._guarded())
            elif name in self.new:                           # its name can come a moment later
                self.new[name] = (self.new[name][0], device, self.new[name][2])
        if not self.new or now - min(when for when, _, _ in self.new.values()) < SETTLE:
            return
        new, self.new = list(self.new.values()), {}          # all of them in one go: a dock brings several
        for when, device, _ in new:
            record("usb", f"{_label(device)} was plugged in.", when)
        known = set(self.state["known"])
        worth = [_label(device) for _, device, guarded in new if guarded or device["id"] not in known]
        self._remember(device["id"] for _, device, _ in new)
        if worth and self.state["usb"]:
            names = ", ".join(worth[:NAMED]) + (f" and {len(worth) - NAMED} more" if len(worth) > NAMED else "")
            self._tell(f"Something was plugged into your laptop ({at_time(new[0][0])}): {names}.")

    def _remember(self, names):
        names = list(names)
        known = ([name for name in self.state["known"] if name not in names] + names)[-KNOWN:]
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
        if linked.get("owner") and linked.get("enabled") and self.now() - self.begun < BOT_WAIT:
            self.waiting.append((words, private, lost))           # the bot starts a moment after Turtle
        else:
            self.notify(config.NAME, words)

    def _send_waiting(self):
        bot = self.bot()
        if self.waiting and (bot and bot.reachable() or self.now() - self.begun >= BOT_WAIT):
            waiting, self.waiting = self.waiting, []
            for message in waiting:
                self._tell(*message)

    # ------------------------------------------------------------ what you asked for
    def run(self, action) -> str:
        do, what = action.get("do"), action.get("what")
        name, are = NAMES[what]
        if do == "status":
            return f"Yes, {name} {are} on." if saved()[what] else f"No, {name} {are} off."
        if do == "off" and self._held() and action.get("phone") is not True:          # anybody could say it
            import guard
            return guard.NOT_BY_VOICE
        change(**{what: do == "on"})
        if self.state is not None:
            self.state[what] = do == "on"
        return f"Okay, {name} {are} {do}."

    def _held(self) -> bool:
        return bool(self.watchman and self.watchman.held())


# ---------------------------------------------------------------- understanding what you said
NAMES = {"password": ("the password alerts", "are"), "usb": ("the USB alerts", "are")}
_WHAT = {"password": r"(?:(?:wrong )?(?:password|pin)(?: and (?:password|pin))? alerts?)", "usb": r"usb(?: (?:device|stick))? alerts?"}


def parse(text: str):
    """"Turn off the password alerts", "are the PIN alerts on" as an action, or None."""
    import tools
    t = " ".join(re.sub(r"[,!?]|\.(?!\d)", " ", text.lower().replace("\u2019", "'")).split())
    t = re.sub(rf"^(?:hey )?{tools.CALLED} ", "", t)
    t = re.sub(r"^(?:(?:okay|ok|please|now|(?:can|could|will|would) you) )+", "", t)
    t = re.sub(r"(?: (?:please|now|for me))+$", "", t)
    for what, words in _WHAT.items():
        name = rf"(?:the |my )?{words}"
        m = re.fullmatch(rf"(?:turn|switch) (on|off) {name}", t) or re.fullmatch(rf"(?:turn|switch) {name} (on|off)", t)
        if m:
            return {"type": "alerts", "do": m[1], "what": what}
        if re.fullmatch(rf"(?:are|is) {name} (?:on|off)", t):
            return {"type": "alerts", "do": "status", "what": what}
    return None
