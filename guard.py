"""
guard.py - looks after the laptop while you are away: "guard my laptop", "guard my laptop for 2 hours", "I'm back".

  * By itself: once nobody has touched the laptop for 30 minutes, the next touch counts as someone else's. You can change
    the time ("set the guard to 10 minutes") or switch it off ("turn off the guard"). It only works while your own Telegram
    bot is linked: every user of Turtle has their own bot, so nobody else is ever told anything.
  * "Guard my laptop" does the same at once, whoever touches it: you get ten seconds to leave.
  * On a touch: a message to your phone, a picture of the screen, a photo with the camera, and then the laptop is locked.
    Pictures only if you said "let my phone control my laptop"; they are never saved on the laptop or shown to an AI.
  * Windows only says WHEN a key or the mouse was last touched, never which key. Turtle's own key presses don't count.
  * Signing in to Windows shows that it is you: that ends "guard my laptop".

It can't do anything while the laptop sleeps, is off, or while Turtle is closed.
"""

import logging
import re
import threading
import time

import config
import pc
import store

log = logging.getLogger("turtle.guard")

FILE = config.DATA_DIR / "guard.json"
MINUTES, SHORTEST, LONGEST = 30, 1, 240        # without a touch, until the next one counts as someone else's
MOST_HOURS = 24                                # "guard my laptop for ..."
QUIET, SURELY = 10, 60                         # seconds after "guard my laptop": it starts once nobody touches it, or at the latest then
CAMERA_SECONDS, LOCK_AFTER = 8, 3              # the lock never waits longer than this for the photo; the photo may still come after it
TRY_AGAIN = 5 * 60                             # when the laptop couldn't be locked: seconds without a touch until the next alert
NEEDS_BOT = "I can only guard the laptop while the Telegram bot is on, because that's how I reach you. Say: set up the Telegram bot."
NOT_BY_VOICE = "I'm guarding the laptop, so I don't change that by voice now. Use your phone, or sign in after it has locked."


def saved() -> dict:
    found = store.read_json(FILE, dict)
    minutes, until = found.get("minutes"), found.get("until")
    good = isinstance(minutes, (int, float)) and not isinstance(minutes, bool) and SHORTEST <= minutes <= LONGEST
    return {"on": found.get("on") is not False, "minutes": minutes if good else MINUTES,
            "asked": found.get("asked") if isinstance(found.get("asked"), (int, float)) else 0,
            "until": until if isinstance(until, (int, float)) and not isinstance(until, bool) else 0}      # 0: not now, -1: until you are back


_saving = threading.Lock()


def change(**values):
    with _saving:
        store.write_json(FILE, {**saved(), **values})
    if current:
        current.next_check = 0.0


current = None                                 # the one that is running


class Guard:
    def __init__(self, bot, knows_voice=lambda: False):
        """bot: a function that gives the Telegram bot, or None. knows_voice: does Turtle only listen to your own voice?"""
        global current
        self.bot, self.knows_voice = bot, knows_voice
        self.armed = False                     # the next touch is someone else's
        self.since = self.clock()              # when "guard my laptop" was said
        self.human = self.clock() - pc.quiet_for()     # the last touch that was not Turtle's own
        self.tick = pc.last_input()
        self.was_locked = self.lock_failed = self.busy = False          # busy: someone was seen, and the laptop is not locked yet
        self.next_check, self.ready, self.state = 0.0, False, saved()
        self.lock = threading.RLock()
        if self.state["until"] and self.state["asked"] < self.booted():          # the laptop was started since, and you signed in
            self._end_watch()
        current = self

    clock = staticmethod(time.monotonic)
    now = staticmethod(time.time)

    @staticmethod
    def booted() -> float:
        """When Windows was started."""
        import ctypes
        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="guard").start()

    def _loop(self):
        while True:
            try:
                self.look()
            except Exception:
                log.exception("The guard had a problem")
                time.sleep(10)
            time.sleep(0.5)

    def watching(self) -> bool:
        """Did you say "guard my laptop", and is that still going on?"""
        return self.state["until"] == -1 or self.state["until"] > self.now()

    def held(self) -> bool:
        """Is it on (or the laptop locked), and could anybody be speaking? Then nothing about it changes by voice."""
        return (self.armed or self.busy or pc.locked()) and not self.knows_voice()

    def asked_for(self) -> bool:
        """Did you say "guard my laptop", and is it waiting for a touch now? After half an hour without a touch it also waits, but
        then you may still be here, talking to Turtle."""
        return self.busy or (self.armed or self.lock_failed) and self.watching()          # (Windows refused to lock it)

    def here(self):
        """Your own voice: you are at the laptop. "Guard my laptop" goes on until you say so."""
        with self.lock:
            if not self.watching():
                self.human, self.armed = self.clock(), False

    # ------------------------------------------------------------ twice a second
    def look(self):
        with self.lock:
            if self._someone_there():
                self._alarm()

    def _someone_there(self) -> bool:
        at = self.clock()
        if at >= self.next_check:              # reading files twice a second would be a waste
            self.next_check = at + 5
            self.state = saved()
            bot = self.bot()
            self.ready = bool(bot and bot.reachable())
            if not self.armed and not self.watching() and pc.busy_screen():
                self.human = at                # a film or a game in full screen: you are watching
        tick = pc.last_input()
        touched, self.tick = tick != self.tick and not pc.is_own_input(tick), tick
        if pc.locked():
            self.was_locked, self.armed, self.lock_failed = True, False, False
            return False
        if self.was_locked:                    # signed in with your password, PIN or face: it's you
            self.was_locked, self.human, self.armed = False, at, False
            self._end_watch()
            return False
        if not self.ready:
            self.armed = False
            self.human = at if touched else self.human
            return False
        if self.state["until"] > 0 and not self.watching():         # the two hours are over
            self._end_watch()
            self.human, self.armed = at, False
        if touched:
            if self.armed:
                return True
            self.human = at
        if not self.armed:
            quiet = at - self.human
            if self.lock_failed and (self.state["on"] or self.watching()):
                self.armed = quiet >= TRY_AGAIN
            elif self.watching():
                self.armed = quiet >= QUIET and at - self.since >= QUIET or at - self.since >= SURELY
            else:
                self.armed = self.state["on"] and quiet >= self.state["minutes"] * 60 and not pc.busy_screen()
        return False

    def _end_watch(self):
        if self.state["until"]:
            self.state["until"] = 0
            change(until=0)

    # ------------------------------------------------------------ someone is there
    def _alarm(self):
        """First what proves it, then the lock, whatever went wrong before; the internet comes last."""
        import telegram_bot
        self.busy, self.armed, self.human, self.since = True, False, self.clock(), self.clock()
        log.info("Guard: someone touched the laptop")
        bot, allowed = self.bot(), telegram_bot.settings()
        control, files = allowed.get("phone_control") is True, bool(allowed.get("phone_files"))
        clock = time.strftime("%I:%M %p").lstrip("0")
        photo, pictures, problems = [], [], []
        taking = threading.Thread(target=lambda: photo.append(self._try(lambda: camera.photo(CAMERA_SECONDS))), daemon=True)
        begun = time.monotonic()
        try:
            self._try(lambda: bot.tell(f"Someone is using your laptop ({clock}). I'm locking it."
                                       + ("" if control else ' To get a photo and the screen too, say "let my phone control my laptop" at the laptop.'),
                                       waits=telegram_bot.AN_HOUR, lost=f"Someone touched the laptop at {clock}, but I couldn't reach your phone."))
            if control:
                import camera
                taking.start()
            if files:
                import phone_files
                picture, problem = self._try(phone_files.screen_for_phone, (b"", "I couldn't take a picture of the screen."))
                pictures += [("screen.png", picture, "Document")] if picture else []
                problems += [problem] if problem else []
            if control:
                taking.join(max(0.0, LOCK_AFTER - (time.monotonic() - begun)))
        except Exception:
            log.exception("The guard could not do everything")
        finally:
            locked = self._try(pc.lock, "")
        self.lock_failed = not locked.startswith("Locking")
        self._try(lambda: __import__("alerts").note_guard(not self.lock_failed))          # for the record, once it is locked
        if self.lock_failed:
            problems.append("I couldn't lock the laptop.")
        if taking.ident:
            taking.join(max(0.0, CAMERA_SECONDS + 1 - (time.monotonic() - begun)))
            if photo and photo[0]:
                pictures.append(("photo.jpg", photo[0], "Photo"))
            else:
                problems.append("I couldn't get a photo from the camera.")
        bot.send_pictures(pictures)
        self.busy = False
        if problems:
            bot.tell(" ".join(problems), waits=telegram_bot.AN_HOUR)

    @staticmethod
    def _try(job, otherwise=b""):
        try:
            return job() or otherwise
        except Exception:
            log.exception("The guard could not do one thing")
            return otherwise

    # ------------------------------------------------------------ what you asked for
    def run(self, action) -> str:
        with self.lock:
            do, minutes, from_phone = action.get("do"), action.get("minutes"), action.get("phone") is True
            self.state = saved()
            self.next_check = 0.0
            bot = self.bot()
            reachable = bool(bot and bot.reachable())
            if do == "status":
                return self._status(reachable)
            if self.held() and not from_phone:                         # anybody could say it
                return NOT_BY_VOICE
            if do == "watch":
                if not reachable:
                    return NEEDS_BOT
                if minutes and not 1 <= minutes <= MOST_HOURS * 60:
                    return f"I can guard it for one minute up to {MOST_HOURS} hours, or say: guard my laptop, and I do it until you are back."
                change(until=self.now() + minutes * 60 if minutes else -1, asked=self.now())
                self.state, self.since, self.armed = saved(), self.clock(), self.armed and from_phone
                import telegram_bot
                import tools
                pictures = " with a photo and the screen" if telegram_bot.settings().get("phone_control") is True else ""
                return (f"Okay, I'm guarding your laptop{f' for {tools._say_duration(minutes)}' if minutes else ''}. If someone touches it, "
                        f"I message you{pictures} and lock it."
                        + ("" if self.armed else f" I start after {QUIET} seconds without a touch, or in {tools._say_duration(SURELY / 60)} at the latest."))
            self.lock_failed = False
            if do == "stop" and self.watching():
                change(until=0)
                self.state, self.armed, self.human = saved(), False, self.clock()
                return "Okay, I stopped guarding." + (f" After {self._after()} without a touch I start again by myself." if self.state["on"] else "")
            if do in ("stop", "off"):
                change(on=False, until=0)
                self.state, self.armed = saved(), False
                return "Okay, the guard is off. Say \"turn on the guard\" to have it back."
            if do == "minutes":
                if not minutes or not SHORTEST <= minutes <= LONGEST:
                    return f"Pick something between one minute and {LONGEST // 60} hours."
                change(minutes=minutes, on=True)
            else:
                change(on=True)
            self.state, self.armed = saved(), self.armed and self.watching()
            return f"Okay. When nobody has touched the laptop for {self._after()}, I guard it." + ("" if reachable else " But first: " + NEEDS_BOT)

    def _after(self) -> str:
        import tools
        return tools._say_duration(self.state["minutes"])

    def _status(self, reachable) -> str:
        if not reachable:
            return NEEDS_BOT
        if self.watching():
            until = "until you are back" if self.state["until"] == -1 else "until " + time.strftime("%I:%M %p", time.localtime(self.state["until"])).lstrip("0")
            return f"Yes, I'm guarding your laptop {until}."
        return f"The guard is on: it starts when nobody has touched the laptop for {self._after()}." if self.state["on"] else "No, the guard is off."


# ---------------------------------------------------------------- understanding what you said
_LAPTOP = r"(?:(?:(?:my|the|this) )?(?:laptop|computer|pc))"
_AWAY = (r"(?:(?:i'm|i am|im) (?:going away|going out|going|leaving|heading out|away|off)(?: (?:now|for a (?:while|bit|moment)|from (?:my|the) laptop))?(?: (?:so|and|then|please))* )?")
_BACK = r"(?:while (?:i'm|i am|im) (?:away|gone|out|not here)|(?:until|till) (?:i'm|i am|im|i come|i get) back)"


def parse(text: str):
    """"Guard my laptop for 2 hours", "I'm going away, look after my laptop", "turn off the guard" as an action, or None."""
    import tools
    t = " ".join(re.sub(r"[,!?]|\.(?!\d)", " ", text.lower().replace("\u2019", "'")).split())
    t = re.sub(rf"^(?:hey )?{tools.CALLED} ", "", t)
    t = re.sub(r"^(?:(?:okay|ok|please|now|(?:can|could|will|would) you) )+", "", t)
    t = re.sub(r"(?: (?:please|now|for me))+$", "", t)
    span = rf"(?:(?P<span>{tools._SPAN})|(?P<half>half an hour)|(?P<hour>an hour)(?P<more> and a half)?)"

    def minutes(m):
        return 30 if m["half"] else (90 if m["more"] else 60) if m["hour"] else tools._minutes(m["span"]) if m["span"] else 0
    guard = r"(?:guard|look after|keep an eye on|watch(?: over)?|protect|take care of)"
    m = re.fullmatch(rf"{_AWAY}(?:{guard} {_LAPTOP}|(?:start|begin) (?:guarding(?: {_LAPTOP})?|(?:the )?guard))(?: {_BACK})?(?: (?:for )?(?:the next )?{span})?(?: {_BACK})?(?: please)?", t) \
        or re.fullmatch(rf"guard (?:for )?(?:the next )?{span}(?: {_BACK})?", t)
    if m:
        return {"type": "guard", "do": "watch", **({"minutes": minutes(m)} if minutes(m) else {})}
    m = re.fullmatch(rf"(?:set|change|put|make) (?:the |my )?(?:laptop )?(?:guard|security (?:watch|system))(?: (?:time|timer))? (?:to|for|after) {span}", t) or \
        re.fullmatch(rf"(?:always )?(?:guard {_LAPTOP}|start (?:(?:the )?guard|guarding(?: {_LAPTOP})?)) after {span}(?: without (?:use|a touch))?", t)
    if m:
        return {"type": "guard", "do": "minutes", "minutes": minutes(m)}
    system = r"(?:the |my )?(?:laptop )?(?:guard|security (?:watch|system))"
    if re.fullmatch(rf"(?:turn|switch) on {system}|(?:turn|switch) {system} on|(?:enable|activate) {system}|{system} on|always guard {_LAPTOP}|guard {_LAPTOP} (?:always|every time)", t):
        return {"type": "guard", "do": "on"}
    if re.fullmatch(rf"(?:turn|switch) off {system}|(?:turn|switch) {system} off|(?:disable|deactivate) {system}|{system} off|(?:never|don't|do not) guard {_LAPTOP}(?: any ?more)?", t):
        return {"type": "guard", "do": "off"}
    if re.fullmatch(rf"stop guarding(?: {_LAPTOP})?|stop (?:watching|protecting|looking after) {_LAPTOP}|stop {system}|{system} stop", t) \
            or re.fullmatch(r"(?:hey |hi |hello )?(?:i'm|i am|im) back(?: (?:home|here|again))?", t) and current and current.watching():
        return {"type": "guard", "do": "stop"}
    if re.fullmatch(rf"(?:is {system} (?:on|off|working|running)|are you (?:still )?(?:guarding|watching|looking after) {_LAPTOP}|is {_LAPTOP} (?:being )?guarded|{system} status)", t):
        return {"type": "guard", "do": "status"}
    return None
