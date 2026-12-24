"""
main.py - starts Turtle and wires all the pieces together.

    python main.py          the full assistant: tray icon, wake word, orb window
    python main.py --text   type to Turtle in this window instead of talking (good for testing)
    pythonw main.py         same as the first, but with no console window (this is what
                            "start with Windows" uses)

Threads:
  * The MAIN thread runs Qt: the orb window and tray icon. Qt insists on this.
  * The ASSISTANT thread does the slow work: listening, thinking, speaking.
  * They talk through Qt "signals", which are safe to send from one thread to another.
"""

import argparse
import logging
import logging.handlers
import os
import queue
import re
import subprocess
import sys
import threading
import time

# The number library (numpy) reserves memory for every processor core, about 740 MB that Turtle never uses. Must come before its first import.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

# pythonw.exe has no console, so print() and progress bars would crash. Send them nowhere.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

import config  # noqa: E402

log = logging.getLogger("turtle")


def greeting() -> str:
    """A short hello when Turtle wakes up: "Good evening, Boss." """
    import random
    import memory
    hour = time.localtime().tm_hour
    part = ("Good morning" if 5 <= hour < 12 else "Good afternoon" if 12 <= hour < 18
            else "Good evening" if 18 <= hour < 23 else "Hello")
    name = memory.name()
    return random.choice([f"{part}{', ' + name if name else ''}. How can I help?",
                          f"Yes{', ' + name if name else ''}?",
                          f"Hi{' ' + name if name else ''}, I'm listening.",
                          f"{part}{', ' + name if name else ''}."])


def setup_logging():
    # If Python itself crashes hard (inside a C library), write where it happened here.
    import faulthandler
    faulthandler.enable(open(config.DATA_DIR / "crash.log", "a", encoding="utf-8"))
    handlers = [logging.handlers.RotatingFileHandler(config.LOG_FILE, maxBytes=1_000_000, backupCount=2,
                                                     encoding="utf-8")]
    if sys.stdout and sys.stdout.name != os.devnull:
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    for noisy in ("faster_whisper", "ddgs", "primp", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


WAKE_SOUNDS = config.WAKE_SOUNDS      # ways speech recognition might write the name


# A stray word while you think ("And...", "Um.") is not a question.
FILLERS = re.compile(r"\W*(?:(?:and|so|um+|uh+|hmm+|but|well|like|the|a|oh|ah|er+m?)\W*)+", re.IGNORECASE)


def strip_wake_words(text: str) -> str:
    """'Hey Turtle, what time is it?' -> 'what time is it?'"""
    return re.sub(rf"^\s*(hey|hi|okay|ok)?[\s,]*{config.NAME}\b[\s,.!?]*", "", text, flags=re.IGNORECASE).strip()


def after_the_name(text: str) -> str:
    """'...see you. Hey Turtle, what time is it?' -> 'what time is it?' (you may have been talking before it)"""
    name = re.search(WAKE_SOUNDS, text, re.IGNORECASE)
    return re.sub(r"^\w*[\s,.!?]*", "", text[name.end():]).strip() if name else strip_wake_words(text)


# ======================================================================= the assistant
# An answer may read out your notes, tasks or facts, so the log only says how long it was, and whether something didn't work.
NO_SUCCESS = re.compile(r"(?:Sorry|I can't|I couldn't|I don't|That didn't|Something)\b")


def for_the_log(heard: str) -> str:
    """What you let Turtle type may be a password: only its length goes into the log."""
    import telegram_bot
    return f"(something to type, {len(heard)} letters)" if telegram_bot.TYPING.search(heard) else repr(heard)


class Assistant(threading.Thread):
    """Runs on its own thread: sleep -> wake -> listen -> think -> speak -> sleep."""

    def __init__(self, bridge):
        super().__init__(daemon=True, name="assistant")
        self.bridge = bridge
        self.wake_event = threading.Event()   # set by the hotkey or a tray click
        self.teach_event = threading.Event()  # set by "Teach Turtle my voice" in the tray
        self.commands = queue.Queue()         # sentences picked from the mascot's menu
        self.paused = False
        self.wake_sound = ()                  # the "Hey Turtle" that stopped an alarm or a reminder: "Hey Turtle, snooze" goes on after it
        self.claude_ready = False             # is Claude Code logged in?
        self.running = True
        self.guarded = lambda: False          # is the guard on? (set below, once there is one)
        self.voice_id = None
        self.voice = self.mic = self.detector = self.transcriber = self.brain = self.reminders = None

    # ------------------------------------------------------------- start-up
    def run(self):
        try:
            self.load()
            self.loop()
        except Exception:
            log.exception("Turtle crashed")
            self.bridge.status.emit("Error - see the log")
            self.bridge.notify.emit(config.NAME, "Something went wrong, so I can't hear you or talk. Your reminders still show here. Please start me again.")
            self.only_reminders()

    def waiting_for_windows(self, name=""):
        """This can take many minutes: reminders come meanwhile, without a voice."""
        self.bridge.status.emit("Waiting for Windows to allow a file...")

        def keep_looking():
            time.sleep(6)                        # the Telegram bot starts meanwhile
            while self.waiting and self.running:
                self.show_due()
                time.sleep(1)
        self.waiting = True
        threading.Thread(target=keep_looking, daemon=True).start()

    def show_due(self):
        """Reminders without a voice: on the screen and on the phone."""
        import tools
        try:
            for reminder in self.reminders.pop_due():
                if reminder.get("routine"):
                    self.bridge.notify.emit(config.NAME, tools.run_due_routine(reminder, self.reminders))
                    continue
                self.bridge.notify.emit("Reminder", reminder["text"])
                if "phone" in tools.UI_HOOKS:
                    tools.UI_HOOKS["phone"](f"Reminder: {reminder['text']}", not reminder.get("phone"))
        except Exception:
            log.exception("A reminder went wrong")

    waiting = voice_test = False

    def only_reminders(self):
        """The voice or the hearing could not start: alarms and reminders still reach the screen and the phone."""
        try:
            self.make_brain()                    # the Telegram bot waits for it
        except Exception:
            log.exception("No brain either")
        while self.running and self.reminders:
            self.show_due()
            time.sleep(1)

    def load(self):
        import compat
        import tools
        self.reminders = tools.Reminders()          # first: they must come even when something below fails or has to wait
        voice_parts = "kokoro_onnx" if config.PIPER_VOICE.endswith("-kokoro") else "piper_tts"
        blocked = compat.load_patiently(
            ("sounddevice", "webrtcvad", "faster_whisper", "onnxruntime", "openwakeword.model", voice_parts),
            self.waiting_for_windows)
        self.waiting = False
        if blocked:
            self.bridge.notify.emit(config.NAME, f"Windows blocks a file I need ({', '.join(blocked)}). "
                                                 "Close me and start me again when the internet works.")
        from audio import Microphone
        from listener import Transcriber
        from voice import Voice

        self.bridge.status.emit("Loading voice...")
        self.voice = Voice()
        self.voice.renew = self.look_for_speakers
        self.bridge.status.emit("Loading speech recognition...")
        self.transcriber = Transcriber()
        self.bridge.status.emit("Loading wake word...")
        try:
            from wake_word import WakeWordDetector
            self.detector = WakeWordDetector()
        except Exception as error:                  # no model, or a damaged one
            log.warning("%s - only the hotkey will wake Turtle.", error)
        self.voice_id = None            # always loaded, so the setting can be switched on later
        try:
            from speaker import VoiceID
            self.voice_id = VoiceID()
            log.info("Voice ID: %s", "on (only your voice)" if self.knows_voice() else "off, or your voice isn't taught yet")
        except Exception as error:
            log.warning("Voice ID unavailable: %s", error)
        import screen
        threading.Thread(target=screen.remove_old_pictures, daemon=True).start()
        self.make_brain()
        if self.voice_lost():
            self.bridge.notify.emit(config.NAME, "I can't check whose voice I hear, so I only do small things. Restart me. If that doesn't help, switch off \"Only answer to my voice\" in Settings.")
        self.brain.resume()
        self.mic = Microphone()
        try:
            self.mic.start()
        except Exception as error:      # no microphone yet: loop() keeps trying
            log.warning("No microphone: %s", error)
            self.bridge.notify.emit(config.NAME, "I can't find a microphone. I'll start listening when you plug one in.")
        threading.Thread(target=self.check_brains, daemon=True).start()
        threading.Thread(target=__import__("apps").installed_apps, daemon=True).start()  # read the Start menu
        self.bridge.status.emit(f"Ready - say \"Hey {config.NAME}\"" if self.detector else f"Ready - press {config.HOTKEY}")
        log.info("Turtle is ready.")

    def make_brain(self):
        import brain
        import pc
        made = brain.Brain(self.reminders)
        made.stranger = lambda: not self.knows_voice() and ("locked" if pc.locked() else "guarded" if self.guarded() else "voice" if self.voice_lost() else "")
        self.brain = made

    def look_for_speakers(self) -> bool:
        """The voice could not open the speakers. Only this thread may do it: another one would close the sound under our feet."""
        if threading.current_thread() is not self or not self.mic or self.voice_test:
            return False
        try:
            self.mic.restart()
        except Exception as error:                  # no microphone now, but perhaps speakers
            log.warning("No microphone while I looked for the speakers: %s", error)
        return True

    def facts(self) -> dict:
        """For the right-hand panel of the window: which AI answers, the voice lock, the internet."""
        import brain
        online = brain.internet_available()
        self.claude_ready = self.claude_ready or bool(self.brain and self.brain.last_source == "claude")      # it answered: it works
        claude = online and self.claude_ready and self.brain and time.time() >= self.brain.claude_skip_until
        return {"core": "Claude" if claude else "Offline AI",
                "voice": "Only your voice" if self.knows_voice() else "Off",
                "online": "Connected" if online else "Offline"}

    def check_brains(self):
        import brain
        if not brain.internet_available():       # started together with Windows, before the Wi-Fi: that says nothing about Claude
            brain.warm_up_ollama()
            for _ in range(120):
                time.sleep(5)
                if brain.internet_available():
                    break
            else:
                log.info("Claude Code: not checked, no internet")
                return
        status = brain.claude_status()
        self.claude_ready = status == "ok"
        log.info("Claude Code: %s", status)
        if status != "ok":
            self.bridge.notify.emit(f"{config.NAME} is using its offline brain",
                                    f"Claude Code says: {status}. Run 'claude' once in a terminal and log in "
                                    "to use your Claude subscription.")
            brain.warm_up_ollama()

    # ------------------------------------------------------------- main loop
    def loop(self):
        from collections import deque

        from audio import loudness
        last_report, loudest = time.time(), 0.0
        recent = deque(maxlen=30)   # the last ~2.4 s of sound, to double-check a "Hey Turtle"
        from extras import BatteryWatch
        battery = BatteryWatch()
        import agenda
        next_look = 0.0             # the calendar is checked every ten seconds
        silent_reads = 0            # reads in a row that gave no sound at all (a quiet room still gives sound)
        while self.running:
            frame = self.mic.read(timeout=0.5)
            silent_reads = silent_reads + 1 if frame is None else 0
            if frame is not None:
                loudest = max(loudest, loudness(frame))
                recent.append(frame)
            # Every 2 s, if someone spoke, write how close it came to "Hey Turtle" in the log.
            if time.time() - last_report > 2:
                peak = getattr(self.detector, "peak", 0.0) if self.detector else 0.0
                if peak > 0.6 * config.WAKE_THRESHOLD:     # only near misses and hits, or the log holds just a day
                    log.info("mic level %.2f, best wake score %.2f (needs %.2f)",
                             loudest, peak, config.WAKE_THRESHOLD)
                if self.detector:
                    self.detector.peak = 0.0
                last_report, loudest = time.time(), 0.0
            try:
                self.ring_all(self.reminders.pop_due())
                if silent_reads >= 10 and not self.voice_test:                  # about 5 s: unplugged headset, or the laptop slept
                    silent_reads = -50                  # if this fails, try again in half a minute
                    try:
                        self.mic.restart()
                        log.info("The microphone stopped, so it was opened again")
                    except Exception as error:
                        log.warning("Still no microphone: %s", error)
                if time.time() >= next_look:
                    next_look = time.time() + 10
                    for starting in agenda.pop_soon():
                        import tools
                        if "phone" in tools.UI_HOOKS:
                            tools.UI_HOOKS["phone"](starting, True)
                        self.announce_reminder(starting)
                    import proactive
                    waiting = None if self.paused else proactive.nudge()
                    if waiting:
                        self.bridge.notify.emit("Turtle", waiting)
                        import tools
                        if "phone" in tools.UI_HOOKS:
                            tools.UI_HOOKS["phone"](waiting, True)
                warning = battery.check()
                if warning and not self.paused:
                    log.info("Battery warning: %s", warning)
                    self.bridge.notify.emit("Battery", warning)
                    self.announce(warning)
                    self.bridge.state.emit("sleeping")
                if self.teach_event.is_set():
                    self.teach_event.clear()
                    self.teach_voice()
                elif not self.commands.empty():
                    self.run_command(self.commands.get_nowait())
                elif self.wake_event.is_set():
                    self.wake_event.clear()
                    before, self.wake_sound = self.wake_sound, ()
                    self.conversation(before)
                elif frame is not None and not self.paused and self.detector and self.detector.process(frame):
                    if self.really_said_hey_turtle(list(recent)):
                        log.info("Wake word heard")
                        self.conversation(list(recent))
                    recent.clear()
            except Exception:
                # One bad moment (a glitchy mic, a brain hiccup) must never stop Turtle for good.
                log.exception("Something went wrong - Turtle carries on")
                self.bridge.state.emit("sleeping")
                self.mic.clear()

    def knows_voice(self) -> bool:
        """Is "only answer to my voice" on, and has it learned your voice?"""
        return bool(config.ONLY_MY_VOICE and self.voice_id and self.voice_id.voiceprint is not None)

    def voice_lost(self) -> bool:
        """You taught Turtle your voice, and now it can't check it (the model is missing, or Windows blocks it)."""
        if not config.ONLY_MY_VOICE or self.knows_voice():
            return False
        import speaker
        return speaker.taught()

    def ask_brain(self, text):
        """(what to say, go to sleep?). Whatever goes wrong while answering, you hear so: silence helps nobody."""
        try:
            return self.brain.handle(text, say_now=self.say)
        except Exception:
            log.exception("An answer went wrong")
            return "Sorry, that didn't work.", False

    def run_command(self, text):
        """Do something chosen from a menu, exactly as if it had been said."""
        log.info("Menu: %r", text)
        self.bridge.state.emit("thinking")
        self.bridge.caption.emit(text, "")
        reply, _sleep = self.ask_brain(text)
        if reply:
            self.announce(reply)
        self.bridge.state.emit("sleeping")
        if not self.wake_event.is_set():     # otherwise keep it: it's the rest of your sentence
            self.mic.clear()
        if self.detector:
            self.detector.reset()

    def really_said_hey_turtle(self, frames, hint=True) -> bool:
        """
        The wake-word model is quick but sometimes fooled (by videos, music, other people).
        So before waking up, Whisper listens to the same 2 seconds and checks that the
        word "Turtle" (or something close to it) was actually said.
        """
        if not frames:
            return True
        import numpy as np
        audio = np.concatenate(frames)
        if not config.VERIFY_WAKE_WORD:          # you trust the quick model with the words, but whose voice it is still counts
            return self.is_my_voice(audio)
        heard = self.transcriber.wake_phrase(audio, hint=False)
        ok = bool(re.search(WAKE_SOUNDS, heard))
        if not ok and hint and self.knows_voice():
            # It often writes a real "Hey Turtle" as "hi, total" or "throttle". Listen again, knowing
            # the name. That could also let a sound-alike in, so only when the voice is checked next.
            second = self.transcriber.wake_phrase(audio, hint=True)
            ok = bool(re.search(WAKE_SOUNDS, second))
            heard = f"{heard} / {second}"
        mine = ok and self.is_my_voice(audio)
        log.info("Wake check: heard %s -> %s", for_the_log(heard) if mine else f"({len(heard)} letters)", "yes" if ok else "no, ignoring it")
        return mine

    def is_my_voice(self, audio, follow_up=False) -> bool:
        """True if this sounds like you (or if Turtle hasn't learned your voice yet)."""
        if not self.knows_voice():
            return True
        import numpy as np
        vector = self.voice_id.embed(audio)
        score = float(np.dot(vector, self.voice_id.voiceprint))
        if follow_up and getattr(self, "waker_voice", None) is not None:
            # Short answers ("Boss", "yes") are hard to recognise, so a follow-up may also match
            # the voice that just woke Turtle (same person, same microphone, seconds ago).
            score = max(score, float(np.dot(vector, self.waker_voice)) - 0.1)
        ok = score >= (config.VOICE_MATCH - 0.08 if follow_up else config.VOICE_MATCH)
        if not follow_up:
            self.waker_voice = vector if ok else None       # never remember a voice that was turned away
        log.info("Voice check: %.2f (needs %.2f) -> %s", score, config.VOICE_MATCH,
                 "it's you" if ok else "someone else, ignoring it")
        return ok

    def teach_voice(self, count=12):
        """
        Record you saying "Hey Turtle" a few times, then retrain the wake word with your
        voice in it. Turtle talks you through it, so no typing is needed.
        """
        import numpy as np

        import train_wake_word
        from audio import loudness
        from listener import record_utterance
        from voice import play_chime

        self.bridge.state.emit("listening")
        self.bridge.status.emit("Learning your voice...")
        self.say(f"Let's teach me your voice. After each beep, say Hey {config.NAME}. We'll do it {count} times. "
                 "Try it a bit differently each time: normal, quiet, louder, faster, slower.")
        stamp = int(time.time())
        saved = 0
        for i in range(count):
            self.ring_all(self.reminders.pop_due())              # an alarm doesn't wait until the lesson is over
            self.bridge.caption.emit(f"Say \"Hey {config.NAME}\"  ({i + 1} of {count})", "")
            self.bridge.state.emit("listening")
            play_chime("wake")
            self.mic.clear()
            audio = record_utterance(self.mic, timeout=5, on_level=self.bridge.level.emit)
            if audio is None:
                self.say("I didn't hear anything. Let's keep going.")
                continue
            train_wake_word.save_wav(train_wake_word.POSITIVE / f"hey_{config.NAME.lower()}_{stamp}_{i:02d}.wav", audio)
            saved += 1

        self.say("Great. Now talk normally for twenty seconds, about anything you like, "
                 f"but don't say Hey {config.NAME}. Start after the beep.")
        self.bridge.caption.emit("Talk normally for 20 seconds", "")
        self.bridge.state.emit("listening")
        play_chime("wake")
        self.mic.clear()
        frames, started = [], time.time()
        while time.time() - started < 20:
            frame = self.mic.read(timeout=1.0)
            if frame is not None:
                frames.append(frame)
                self.bridge.level.emit(loudness(frame))
        if frames:
            train_wake_word.save_wav(train_wake_word.USER_DIR / "negative" / f"talk_{stamp}.wav", np.concatenate(frames))

        if saved < 4:
            self.say("I didn't get enough recordings. Let's try again later.")
            self.bridge.state.emit("sleeping")
            self.bridge.status.emit(f"Ready - say \"Hey {config.NAME}\"" if self.detector else f"Ready - press {config.HOTKEY}")
            return
        self.bridge.state.emit("thinking")
        self.bridge.caption.emit("", "Learning your voice. This takes a minute or two...")
        self.say("Thank you! Give me a minute or two to learn your voice.")
        self.bridge.state.emit("thinking")
        if self.voice_id:
            used = self.voice_id.enroll_from_folder(train_wake_word.POSITIVE)
            log.info("Voiceprint made from %d recordings", used)
        problems = []

        def train():
            try:
                train_wake_word.retrain()
            except BaseException as error:
                problems.append(error)
        training = threading.Thread(target=train, daemon=True)
        training.start()
        while training.is_alive():                               # a minute or two: alarms ring meanwhile
            self.ring_all(self.reminders.pop_due())
            training.join(0.5)
        if problems:
            log.error("The wake word could not be trained", exc_info=problems[0])
            self.say("Sorry, I couldn't learn it this time. I still hear my name as before. Please try again later.")
            self.bridge.state.emit("sleeping")
            self.bridge.status.emit(f"Ready - say \"Hey {config.NAME}\"" if self.detector else f"Ready - press {config.HOTKEY}")
            return
        from wake_word import WakeWordDetector
        self.detector = WakeWordDetector()
        if not self.voice_id:
            self.say("I learned how you say my name, but the voice check doesn't work on this laptop right now, so I can't tell voices apart.")
        self.say(f"All done! {'From now on I only answer to your voice. ' if self.knows_voice() else ''}Try saying Hey {config.NAME}.")
        self.bridge.state.emit("sleeping")
        self.bridge.status.emit(f"Ready - say \"Hey {config.NAME}\"")
        self.mic.clear()

    def conversation(self, before=()):
        """One wake-up: keep answering until you stop talking for a few seconds. `before` is the sound of "Hey Turtle"."""
        import numpy as np
        import pc
        from listener import Replay, one_breath, record_utterance, unfinished
        from study import THINKING_TIME
        from voice import play_chime

        self.bridge.state.emit("listening")
        self.bridge.caption.emit("", "")
        begun = one_breath(self.mic, before) if before else None
        by_key = not before                      # the hotkey or a click: no voice was checked yet
        if begun:                                # you went straight on: no beep or hello over your words
            log.info("Already talking: no greeting")
        else:
            play_chime("wake")
            cut = config.GREET_ON_WAKE and self.say(greeting())
            self.bridge.state.emit("listening")
            if not cut:
                self.mic.clear()
        timeout = config.NO_SPEECH_TIMEOUT
        follow_ups = 0
        ignored = 0
        cut_in = False          # you just stopped Turtle with a checked "Hey Turtle"
        ears = Replay(self.mic, begun or ())
        while self.running:
            # A timer or alarm that comes due mid-conversation is announced right away.
            due = self.reminders.pop_due()
            if due:
                begun = None                 # half a sentence from before the alarm is no command
                ears.frames.clear()
            self.ring_all(due)
            if self.wake_event.is_set():     # you answered an alarm or pressed the hotkey: what you say next is for Turtle
                follow_ups, timeout = 0, config.NO_SPEECH_TIMEOUT
                self.wake_event.clear()      # already listening: don't start a second conversation afterwards
                before, self.wake_sound = self.wake_sound, ()
                by_key = not before
                if before and (begun := one_breath(self.mic, before)):          # "Hey Turtle, snooze"
                    ears = Replay(self.mic, begun)
            if due:
                self.bridge.state.emit("listening")
                if not begun:
                    self.mic.clear()
            self.wake_sound = ()
            audio = record_utterance(ears, timeout=timeout,
                                     on_level=self.bridge.level.emit,
                                     should_stop=lambda: not self.running or self.reminders.any_due())
            if audio is None:
                if self.reminders.any_due():
                    continue
                break
            self.wake_event.clear()          # the hotkey while already listening: that was this question
            self.bridge.state.emit("thinking")
            self.bridge.level.emit(0.0)
            started = time.time()
            # No "Hey Turtle." hint for follow-ups: the hint must not make Whisper "hear" the name.
            hint = None if follow_ups else f"Hey {config.NAME}."
            raw = self.transcriber.transcribe(audio, prompt=hint)
            rest = audio
            for _ in range(2):                   # "Remind me to...": you are thinking, so wait for the rest
                if not unfinished(after_the_name(raw) if begun else strip_wake_words(raw)) or FILLERS.fullmatch(raw):
                    break
                self.bridge.state.emit("listening")
                rest = record_utterance(ears, timeout=config.REST_SECONDS, on_level=self.bridge.level.emit,
                                        should_stop=lambda: not self.running or self.reminders.any_due())
                self.bridge.state.emit("thinking")
                if rest is None:
                    break
                audio = np.concatenate([audio, rest])
                raw = self.transcriber.transcribe(audio, prompt=hint) or raw
            if rest is None and self.reminders.any_due():
                continue                         # an alarm came first: half a sentence is no command
            text = after_the_name(raw) if begun else strip_wake_words(raw)
            if begun and not text and not ears.more_to_come():
                ears.frames.clear()
                play_chime("wake")               # only the name after all: the beep says "go on"
            begun = None
            if text:
                ears.frames.clear()              # (a pause after the name: the rest is still to come)
            log.info("Heard (%.1fs): %s", time.time() - started, f"({len(raw)} letters, whose voice is not checked yet)" if follow_ups else for_the_log(raw))
            if not raw.strip() or FILLERS.fullmatch(raw):      # only a noise: keep listening, but not for ever
                if ignored >= 2:
                    break
                ignored += 1
                self.bridge.state.emit("listening")
                self.bridge.caption.emit("", "I didn't catch that.")
                continue
            if not text:
                if follow_ups == 0 and raw.strip():          # just "Turtle." - wait for the question
                    self.bridge.state.emit("listening")
                    follow_ups = 0
                    timeout = config.FOLLOW_UP_SECONDS
                    continue
                break
            # Follow-ups must also say "Turtle", so a friend on Discord, a video or someone in the
            # room can't talk to Turtle. (The first request right after "Hey Turtle" doesn't need it.)
            if follow_ups and config.FOLLOW_UPS_NEED_NAME and not self.knows_voice() and not cut_in \
                    and not re.search(WAKE_SOUNDS, raw.lower()):
                log.info("Not for Turtle (no 'Turtle' in a follow-up) - going back to sleep")
                break
            unsure = by_key and (pc.locked() or self.guarded())          # a stranger can press a key just before the guard locks the laptop
            if (follow_ups or unsure) and not self.is_my_voice(audio, follow_up=bool(follow_ups)):
                # Someone else talking: ignore it but keep listening for you (a few times at most).
                ignored += 1
                if ignored >= 3:
                    break
                self.bridge.state.emit("listening")
                self.bridge.caption.emit("", "That didn't sound like you.")
                continue
            self.bridge.caption.emit(text, "")
            if self.knows_voice():               # it was your voice: you are at the laptop
                import tools
                tools.UI_HOOKS.get("here", lambda: None)()
            started = time.time()
            reply, sleep = self.ask_brain(text)
            log.info("Reply from %s (%.1fs): %s", self.brain.last_source, time.time() - started,
                     f"({len(reply)} letters{', it did not work' if NO_SUCCESS.match(reply) else ''})")
            cut_in = False
            if hasattr(self.bridge, "source"):
                self.bridge.source.emit(self.brain.last_source)
            if reply and self.say(reply):
                cut_in = True
                self.bridge.state.emit("listening")
                timeout = config.FOLLOW_UP_SECONDS
                follow_ups = max(follow_ups, 1)      # still check it's your voice; doesn't use up a follow-up
                continue
            if sleep:
                break
            # Stay awake a few seconds for a follow-up question (but not forever, so a video
            # or a conversation in the room can't keep Turtle talking).
            follow_ups += 1
            if follow_ups > config.MAX_FOLLOW_UPS and not self.brain.quiz_on:
                break
            timeout = config.FOLLOW_UP_SECONDS
            if self.brain.quiz_on:                   # time to think, and the quiz may have more questions than follow-ups
                timeout, follow_ups = THINKING_TIME, min(follow_ups, config.MAX_FOLLOW_UPS)
            self.bridge.state.emit("listening")
        self.waker_voice = None      # the next wake-up (maybe by hotkey) starts fresh
        self.bridge.state.emit("sleeping")
        play_chime("sleep")
        self.mic.clear()
        if self.detector:
            self.detector.reset()

    def say(self, text, ringing=False):
        """Speak (or, with ringing, sound the alarm). Returns True if you stopped it by saying "Hey Turtle"."""
        if len(text) > 500 and not ringing:   # "read this": bit by bit, so the window can show it and alarms still ring
            import clip
            for piece in clip.pieces(text):
                due = self.reminders.pop_due() if self.reminders else []
                if due:
                    pressed = self.wake_event.is_set()       # the hotkey, while Turtle was still thinking
                    self.wake_event.clear()
                    self.ring_all(due)
                    if self.wake_event.is_set():             # you answered an alarm: listen now, not after the rest
                        return True
                    if pressed:
                        self.wake_event.set()
                if self.say(piece):
                    return True
                if not self.running or getattr(self.voice, "stopped", False):      # the hotkey: "shush"
                    return False
            return False
        self.bridge.caption.emit(None, text)
        self.bridge.state.emit("speaking")
        self.interrupted, self.wake_sound = False, ()
        heard = []                     # the sound while speaking, to double-check a "Hey Turtle"
        # Not while the sentence itself says "Turtle", or it would stop itself.
        listen = bool(config.INTERRUPT_BY_VOICE and config.VERIFY_WAKE_WORD and self.detector and self.mic
                      and (ringing or not re.search(WAKE_SOUNDS, text.lower())))   # ringing: nothing is said
        if listen:
            self.mic.clear()
            self.detector.reset()

        check = None                   # the double-check of a "Hey Turtle", running beside the voice

        def double_check(sound):
            # Check BEFORE stopping: the detector can be fooled, even by Turtle's own voice,
            # and that mustn't silence an alarm.
            waker = getattr(self, "waker_voice", None)
            if self.really_said_hey_turtle(sound, hint=False):          # strict: an alarm may be ringing
                log.info("Interrupted by 'Hey Turtle'")
                self.interrupted, self.wake_sound = True, sound
                self.voice.stop()
            else:
                self.waker_voice = waker
                self.detector.reset()

        def while_speaking(level):
            nonlocal check
            self.bridge.level.emit(level)
            # While a check runs, leave the sound waiting: it may be the rest of your sentence.
            while listen and not self.interrupted and not (check and check.is_alive()):
                frame = self.mic.read(timeout=0)
                if frame is None:
                    break
                heard.append(frame)
                del heard[:-30]
                if self.detector.process(frame):
                    # On its own thread: speech recognition takes about a second, and doing it
                    # here froze the voice in the middle of a word.
                    check = threading.Thread(target=double_check, args=(list(heard),), daemon=True)
                    heard.clear()
                    check.start()

        if ringing:
            self.voice.ring(on_level=while_speaking)
        else:
            try:
                self.voice.speak(text, on_level=while_speaking)
            except Exception as error:     # no speakers: the answer is still in the window
                log.warning("Turtle couldn't speak: %s", error)
        if check:
            check.join()               # speech recognition is used by one thread at a time
        if listen:
            self.detector.reset()
        if not self.interrupted:       # otherwise keep it: it's the rest of your sentence
            self.mic.clear()           # don't let Turtle hear its own voice
        return self.interrupted

    def announce(self, text):
        """Say something nobody asked for just now. Stopped by "Hey Turtle"? Then you have something to say: listen."""
        if self.say(text):
            self.wake_event.set()

    def ring_all(self, due):
        """Several can come due together: one that fails must not take the others with it."""
        for reminder in due:
            try:
                self.ring(reminder)
            except Exception:
                log.exception("A reminder went wrong")

    def ring(self, reminder):
        """A reminder's time has come: say it, or run the routine it times."""
        import tools
        # the laptop was off or asleep: say when it was for. Hours later, ringing like a clock helps nobody
        due = reminder.get("due", time.time())
        late = f" from {tools.say_past(due)}" if time.time() - due > tools.ROUTINE_LATE else ""
        if "phone" in tools.UI_HOOKS:                  # set from Telegram: send it there too; others only if you asked for all
            tools.UI_HOOKS["phone"](f"Reminder{late}: {reminder['text']}", not reminder.get("phone"))
        if not reminder.get("routine"):
            return self.announce_reminder(reminder["text"], late=late)
        log.info("Timed routine: %s", reminder["routine"])
        said = tools.run_due_routine(reminder, self.reminders)
        self.bridge.notify.emit("Turtle", said)
        from voice import play_chime
        play_chime("wake")
        self.announce(said)

    def announce_reminder(self, text, late=""):
        """late: " from 5:00 PM", when it should have come long ago."""
        log.info("Reminder%s (%d letters)", late, len(text))
        if hasattr(self.bridge, "reminder"):
            self.bridge.reminder.emit(text)
        self.bridge.notify.emit("Reminder", text)
        self.bridge.caption.emit("", "")
        from voice import play_chime
        import missed
        import tools
        # An alarm rings like a clock until you stop it; a normal reminder is said once.
        # ("check the smoke alarm" is a reminder, not an alarm)
        if tools._is_alarm({"text": text}):
            if late:
                missed.note(text, True)
                self.announce(f"You missed an alarm{late}: {text}")
                self.bridge.state.emit("sleeping")
                return
            try:
                heard = self.say(f"{text} Say Hey Turtle, or press the hotkey.", ringing=True)
            except Exception:                        # no speakers: still counts as unanswered
                log.exception("The alarm couldn't ring")
                heard = False
            unanswered = not heard and not getattr(self.voice, "stopped", False)
            missed.note(text, unanswered)
            if heard:
                self.wake_event.set()                # now listen for "snooze"
            elif unanswered and not getattr(self.voice, "closed", False):
                if "phone" in tools.UI_HOOKS:
                    tools.UI_HOOKS["phone"](f"You didn't answer your alarm: {text} Send \"snooze\" to hear it again.", False)
                self.announce(f"Reminder: {text}")   # nobody stopped it: say what it was for
        else:
            missed.note(text)
            play_chime("wake")
            self.announce(f"Reminder{late}: {text}")
        self.bridge.state.emit("sleeping")

    # ------------------------------------------------------------- controls
    def hotkey_pressed(self):
        if self.voice and self.voice.speaking:
            self.voice.stop()            # press again while Turtle talks = "shush"
        else:
            self.wake_event.set()

    def wait_until_quiet(self, seconds=4):
        """Before the program ends: let the voice close the speakers first. Windows crashes the
        program if the sound system is shut down while it is still in use."""
        if self.is_alive():
            self.join(seconds)

    def stop(self):
        self.running = False
        if self.voice:
            self.voice.close()


# ======================================================================= the window side
def run_gui():
    from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    import startup
    from ui import OrbWindow, TrayIcon

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # closing the orb must not quit Turtle

    lock = QLockFile(str(config.DATA_DIR / "turtle.lock"))
    if not lock.tryLock(8000):             # closed and started again at once: the old one needs a few seconds to end
        log.info("Turtle is already running.")
        return 0
    log.info("Turtle starts. It is %s.", time.strftime("%A, %d %B %Y"))        # the other lines only have the time

    # Start with Windows: on unless you switched it off in the tray menu.
    # (Re-registering every start also fixes the entry if you move the Turtle folder.)
    opted_out = config.DATA_DIR / ".autostart_off"
    if config.START_WITH_WINDOWS and not opted_out.exists():
        startup.enable()

    def toggle_startup(on):
        if on:
            startup.enable()
            opted_out.unlink(missing_ok=True)
        else:
            startup.disable()
            opted_out.write_text(f"{config.NAME} won't start with Windows. Tick the tray menu option to undo.")

    class Bridge(QObject):
        state = Signal(str)
        level = Signal(float)
        caption = Signal(object, object)
        status = Signal(str)
        notify = Signal(str, str)
        dashboard = Signal(bool)
        widget = Signal(str, bool)
        name = Signal(str)
        settings = Signal()
        mascot = Signal(bool)
        trick = Signal(str)
        reminder = Signal(str)
        source = Signal(str)
        report = Signal(str, str)
        telegram = Signal()

    import tools
    from dashboard import Dashboard

    bridge = Bridge()
    orb = OrbWindow()
    import memory
    orb.user_name = memory.name()
    board = Dashboard()
    from widgets import WidgetManager
    widget_manager = WidgetManager()
    widget_manager.restore()                                # bring back last time's widgets
    from settings_ui import SettingsWindow
    settings_window = SettingsWindow()
    tray = TrayIcon(startup_enabled=startup.is_enabled())
    tray.show()

    assistant = Assistant(bridge)
    from mascot import Mascot
    pet = Mascot()
    pet.setVisible(config.SHOW_MASCOT)
    bridge.state.connect(pet.set_state)
    pet.talk_requested.connect(assistant.wake_event.set)

    def show_mascot(on):
        import settings
        config.SHOW_MASCOT = on
        pet.setVisible(on)
        settings.save({"SHOW_MASCOT": on})          # remembered next time

    pet.hidden_by_user.connect(lambda: show_mascot(False))
    bridge.mascot.connect(show_mascot)
    pet.command_requested.connect(assistant.commands.put)
    bridge.trick.connect(pet.do_trick)
    bridge.reminder.connect(pet.announce)
    tools.UI_HOOKS["trick"] = bridge.trick.emit           # "Turtle, dance"
    from report_window import ReportWindow
    reports = ReportWindow()
    bridge.report.connect(reports.show_report)
    tools.UI_HOOKS["report"] = bridge.report.emit          # security checks show their full report
    import telegram_bot
    from telegram_setup import PopUp, TelegramSetup
    pop_up = PopUp(tray)
    bot = []                                                # made once Turtle has loaded its reminders

    def the_bot():
        if not bot and assistant.reminders:
            bot.append(telegram_bot.Bot(assistant.reminders, notify=bridge.notify.emit, shown=pop_up,
                                        hear=lambda sound: assistant.transcriber.transcribe(sound, prompt=None)))
        return bot[0] if bot else None
    telegram_window = TelegramSetup(the_bot)
    bridge.telegram.connect(telegram_window.open)

    def telegram(do):
        if do in ("copy_on", "copy_off"):
            if not telegram_bot.settings().get("owner"):
                bridge.telegram.emit()
                return "Set up the Telegram bot first."
            telegram_bot.change(copy_all=do == "copy_on")
            return ("Okay. From now on every reminder and timer is also sent to your phone." if do == "copy_on"
                    else "Okay. Only reminders you set from your phone are sent to your phone.")
        if do == "stop":
            if watchman.held():
                return guard.NOT_BY_VOICE
            if the_bot():
                the_bot().stop(for_good=True)
            return "The Telegram bot is off."
        if do == "start" and telegram_bot.settings().get("owner") and the_bot() and the_bot().start():
            return "The Telegram bot is on."
        bridge.telegram.emit()
        return "Here's the Telegram setup."
    tools.UI_HOOKS["telegram"] = telegram
    def contact(action):
        who = the_bot()
        if not who:
            return "The Telegram bot is not ready."
        do, name = action.get("do"), str(action.get("name") or "")
        if do == "contact_add":
            return who.add_contact(name)
        if do == "contact_remove":
            return who.forget_contact(name)
        if do == "contact_send":
            return who.send_to(name, str(action.get("say") or ""), assistant.voice.render if action.get("voice") and assistant.voice else None)
        return who.list_contacts()
    tools.UI_HOOKS["contact"] = contact
    tools.UI_HOOKS["phone_message"] = lambda words, private=False: the_bot().message_me(words, private) if the_bot() else "The Telegram bot is not ready."
    tools.UI_HOOKS["phone_call"] = lambda words: (the_bot().voice_call(words, assistant.voice.render)
                                                  if the_bot() and assistant.voice else "The Telegram bot is not ready.")
    tools.UI_HOOKS["phone_file"] = lambda do, query, from_phone=False: phone_file(do, query, from_phone)

    def phone_file(do, query, from_phone=False):
        """What your phone may do does not change while anybody could be speaking, and your phone hears about it."""
        if do in ("files_on", "files_off", "control_on", "control_off") and watchman.held():
            return guard.NOT_BY_VOICE
        if not the_bot():
            return "The Telegram bot is not ready."
        said = the_bot().phone_file(do, query, from_phone)
        if do in ("files_on", "control_on") and not assistant.knows_voice():
            the_bot().tell("Someone at the laptop said that this phone may now " + ("control the laptop." if do == "control_on" else "get files and screenshots.")
                           + ' Was it not you? Say at the laptop: "stop letting my phone control my laptop", and then: "stop letting my phone get my files".')
        return said

    import guard
    watchman = guard.Guard(lambda: bot[0] if bot else None, knows_voice=assistant.knows_voice)
    assistant.guarded = watchman.asked_for
    tools.UI_HOOKS["guard"] = watchman.run                  # "guard my laptop"
    tools.UI_HOOKS["here"] = watchman.here
    watchman.start()
    import alerts
    watcher = alerts.Alerts(lambda: bot[0] if bot else None, watchman, notify=bridge.notify.emit)
    tools.UI_HOOKS["alerts"] = watcher.run                 # "turn off the password alerts"
    tools.UI_HOOKS["night_report"] = watcher.asked_report         # "morning report"
    watcher.start()                                         # a wrong PIN or a USB device: a message to your phone; and the morning report

    def health():
        import brain
        return {"mic": time.time() - getattr(assistant.mic, "last_sound", 0) < 15, "online": brain.internet_available(),
                "telegram": the_bot().connected() if the_bot() else None}
    tools.UI_HOOKS["selfcheck"] = health
    tools.UI_HOOKS["phone"] = lambda words, optional=False: bot and bot[0].tell(words, optional)

    def start_telegram():
        """Carry on after a restart, once the rest of Turtle is ready."""
        if not assistant.reminders:
            return QTimer.singleShot(2000, start_telegram)
        saved = telegram_bot.settings()
        if saved.get("enabled") and saved.get("owner") and the_bot():
            the_bot().start()
    QTimer.singleShot(2000, start_telegram)
    told_battery = [False]

    def check_battery():                                    # only if you asked for everything on your phone
        try:
            if not telegram_bot.settings().get("copy_all"):
                return
            import pc
            percent, plugged = pc.power()
            said, told_battery[0] = telegram_bot.battery_alert(told_battery[0], percent, plugged)
            if said and the_bot():
                the_bot().tell(said)
        except Exception:
            log.exception("Battery check for Telegram failed")
    battery_timer = QTimer()
    battery_timer.timeout.connect(check_battery)
    battery_timer.start(60_000)
    pet.next_due = lambda: next(iter(assistant.reminders.items), None) if assistant.reminders else None

    def battery_low():
        import pc
        percent, plugged = pc.power()
        return percent is not None and not plugged and percent <= 20

    pet.low_battery = battery_low
    import pc
    pet.busy_screen = pc.busy_screen
    pet.quiet_for = pc.quiet_for
    import media
    playing = [False]                                       # asking Windows is slow, so never in the window's own thread

    def listen_for_music():
        while True:
            try:
                playing[0] = bool(config.SHOW_MASCOT) and media.spotify_playing()
            except Exception:
                playing[0] = False
            time.sleep(20)

    threading.Thread(target=listen_for_music, daemon=True).start()
    pet.music = lambda: playing[0]

    def reload_voice():                                      # "talk slower": ready before it answers
        if assistant.voice:
            assistant.voice.load(config.PIPER_VOICE, config.SPEAKING_RATE)

    tools.UI_HOOKS["voice"] = reload_voice
    tools.UI_HOOKS["mascot"] = bridge.mascot.emit        # "hide the mascot"
    bridge.state.connect(orb.set_state)

    def look_around(state):
        """Refresh the facts in the window each time it wakes up (in the background: it can take a second)."""
        if state == "listening":
            threading.Thread(target=lambda: setattr(orb, "facts", assistant.facts()), daemon=True).start()

    bridge.state.connect(look_around)
    bridge.level.connect(orb.set_level)
    bridge.source.connect(orb.set_source)
    # Only hushes: a click just as it finishes must not wake it, so this isn't the hotkey.
    orb.stop_clicked.connect(lambda: assistant.voice and assistant.voice.stop())
    bridge.caption.connect(lambda you, turtle: turtle and pet.hear(turtle))
    bridge.caption.connect(lambda you, turtle: orb.set_caption(you, turtle))
    bridge.status.connect(tray.set_status)
    bridge.notify.connect(lambda title, text: tray.showMessage(title, text, QSystemTrayIcon.Information, 8000))

    bridge.state.connect(board.set_state)
    bridge.source.connect(board.set_source)
    board.day.next_reminders = lambda: assistant.reminders.items if assistant.reminders else []
    board.command.connect(assistant.commands.put)           # its buttons work like the mascot's menu
    bridge.dashboard.connect(lambda show: board.open() if show else board.hide())
    tools.UI_HOOKS["dashboard"] = bridge.dashboard.emit     # lets "show my laptop usage" open it
    bridge.widget.connect(lambda kind, show: widget_manager.create(kind) if show else widget_manager.close(kind))
    bridge.name.connect(lambda name: setattr(orb, "user_name", name))
    tools.UI_HOOKS["name"] = bridge.name.emit                # "my name is..." updates the greeting
    tools.UI_HOOKS["widget"] = bridge.widget.emit           # "make me a Notion widget"

    # Buttons on the Turtle window
    orb.mic_clicked.connect(assistant.wake_event.set)
    orb.dashboard_clicked.connect(board.open)
    orb.settings_clicked.connect(settings_window.open)
    orb.log_clicked.connect(lambda: os.startfile(config.LOG_FILE))

    tray.talk_requested.connect(assistant.wake_event.set)
    tray.teach_requested.connect(assistant.teach_event.set)
    tray.pause_toggled.connect(lambda paused: setattr(assistant, "paused", paused))
    tray.pause_toggled.connect(board.set_paused)
    board.listening_switched.connect(tray.pause_action.setChecked)

    def startup_from_tray(on):                              # the Settings window shows it too
        toggle_startup(on)
        import settings
        config.START_WITH_WINDOWS = on
        settings.save({"START_WITH_WINDOWS": on})
    tray.startup_toggled.connect(startup_from_tray)
    tray.settings_requested.connect(settings_window.open)
    tray.telegram_requested.connect(telegram_window.open)
    tools.UI_HOOKS["settings"] = bridge.settings.emit        # "open your settings"
    bridge.settings.connect(settings_window.open)

    def apply_settings(changed):
        """Settings saved in the window: most work straight away, a few need a quick re-load."""
        if assistant.voice and any(k in changed for k in ("PIPER_VOICE", "SPEAKING_RATE", "VOICE_EXPRESSION")):
            threading.Thread(target=lambda: assistant.voice.load(config.PIPER_VOICE, config.SPEAKING_RATE),
                             daemon=True).start()
        if assistant.detector and "WAKE_THRESHOLD" in changed:
            assistant.detector.threshold = config.WAKE_THRESHOLD
        if "MIC_DEVICE" in changed or "MIC_NAME" in changed:
            assistant.bridge.notify.emit(f"{config.NAME}", f"Restart {config.NAME} to use the new microphone.")
        if "SHOW_MASCOT" in changed:
            pet.setVisible(config.SHOW_MASCOT)
        if "START_WITH_WINDOWS" in changed:
            toggle_startup(config.START_WITH_WINDOWS)
            tray.startup_action.blockSignals(True)          # only the tick: it is done already
            tray.startup_action.setChecked(config.START_WITH_WINDOWS)
            tray.startup_action.blockSignals(False)

    def test_voice(name, rate):
        def run():
            try:
                from voice import Voice
                assistant.voice_test = True              # it plays beside the assistant: nobody closes the sound now
                Voice(name, rate).speak("Hello, this is how I sound.")
            except Exception as error:
                log.warning("Voice test failed: %s", error)
            finally:
                assistant.voice_test = False
        threading.Thread(target=run, daemon=True).start()

    settings_window.saved.connect(apply_settings)
    import settings
    threading.Thread(target=settings.look_again, args=(config, lambda words: bridge.notify.emit(config.NAME, words), settings_window.saved.emit), daemon=True).start()
    settings_window.test_voice.connect(test_voice)
    settings_window.teach_requested.connect(assistant.teach_event.set)
    settings_window.widget_requested.connect(lambda kind: widget_manager.create(kind))
    settings_window.name_changed.connect(lambda name: setattr(orb, "user_name", name))
    tray.log_requested.connect(lambda: os.startfile(config.LOG_FILE))

    def quit_turtle():
        log.info("You closed Turtle in the tray menu.")
        assistant.stop()
        tray.hide()
        for window in app.topLevelWidgets():
            window.hide()
        app.quit()
    tray.quit_requested.connect(quit_turtle)

    try:
        import keyboard
        keyboard.add_hotkey(config.HOTKEY, assistant.hotkey_pressed)
        unlocked, was_locked = QTimer(app), [False]

        def look():
            """Win+L: the lock screen keeps the "key up" of both, and with two keys down for ever the hotkey never fits again."""
            import pc
            now = pc.locked()
            if was_locked[0] and not now:
                with keyboard._pressed_events_lock:
                    keyboard._pressed_events.clear()
            was_locked[0] = now
        unlocked.timeout.connect(look)
        unlocked.start(1000)
    except Exception as error:
        log.warning("Hotkey unavailable: %s", error)

    assistant.start()
    code = app.exec()
    assistant.stop()               # also when Windows itself closes the program
    assistant.wait_until_quiet()
    log.info("Turtle is closed.")  # no such line in the log: it was ended from outside, or it crashed
    return code


def run_text_mode(mute=False):
    """Chat by typing. Handy for testing the brain and the voice without a microphone."""
    import brain
    import tools

    reminders = tools.Reminders()
    turtle = brain.Brain(reminders)
    voice = None
    if not mute:
        from voice import Voice
        voice = Voice()
    print("Type to Turtle (empty line to quit).")
    while True:
        for reminder in reminders.pop_due():
            print(f"\n[Reminder] {tools.run_due_routine(reminder, reminders) if reminder.get('routine') else reminder['text']}")
        text = input("\nYou: ").strip()
        if not text:
            break

        def say(sentence):
            print(f"Turtle: {sentence}")
            if voice:
                voice.speak(sentence)

        started = time.time()
        reply, _sleep = turtle.handle(text, say_now=say)
        say(reply)
        print(f"        [{turtle.last_source}, {time.time() - started:.1f}s]")


def main():
    parser = argparse.ArgumentParser(description="Turtle, your voice assistant.")
    parser.add_argument("--text", action="store_true", help="type instead of talking")
    parser.add_argument("--mute", action="store_true", help="with --text: don't speak out loud")
    args = parser.parse_args()
    setup_logging()
    os.chdir(config.PROJECT_DIR)
    if args.text:
        return run_text_mode(args.mute)
    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
