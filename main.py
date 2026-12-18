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
import re
import subprocess
import sys
import threading
import time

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


# Ways speech recognition might write "Turtle" (accents and quick speech included).
WAKE_SOUNDS = r"t[eiu]r+t+l|tur?d+le|tuttle|tottle|turtel|turt|hurtle|myrtle"


def strip_wake_words(text: str) -> str:
    """'Hey Turtle, what time is it?' -> 'what time is it?'"""
    return re.sub(r"^\s*(hey|hi|okay|ok)?[\s,]*turtle[\s,.!?]*", "", text, flags=re.IGNORECASE).strip()


# ======================================================================= the assistant
class Assistant(threading.Thread):
    """Runs on its own thread: sleep -> wake -> listen -> think -> speak -> sleep."""

    def __init__(self, bridge):
        super().__init__(daemon=True, name="assistant")
        self.bridge = bridge
        self.wake_event = threading.Event()   # set by the hotkey or a tray click
        self.teach_event = threading.Event()  # set by "Teach Turtle my voice" in the tray
        self.paused = False
        self.running = True
        self.voice = self.mic = self.detector = self.transcriber = self.brain = self.reminders = None

    # ------------------------------------------------------------- start-up
    def run(self):
        try:
            self.load()
            self.loop()
        except Exception:
            log.exception("Turtle crashed")
            self.bridge.status.emit("Error - see the log")

    def load(self):
        import brain
        import tools
        from audio import Microphone
        from listener import Transcriber
        from voice import Voice

        self.bridge.status.emit("Loading voice...")
        self.voice = Voice()
        self.bridge.status.emit("Loading speech recognition...")
        self.transcriber = Transcriber()
        self.bridge.status.emit("Loading wake word...")
        try:
            from wake_word import WakeWordDetector
            self.detector = WakeWordDetector()
        except FileNotFoundError as error:
            log.warning("%s - only the hotkey will wake Turtle.", error)
        self.voice_id = None
        if config.ONLY_MY_VOICE:
            try:
                from speaker import VoiceID
                self.voice_id = VoiceID()
                log.info("Voice ID: %s", "on (only your voice)" if self.voice_id.voiceprint is not None
                         else "waiting for 'Teach Turtle my voice'")
            except Exception as error:
                log.warning("Voice ID unavailable: %s", error)
        self.reminders = tools.Reminders()
        self.brain = brain.Brain(self.reminders)
        self.mic = Microphone()
        self.mic.start()
        threading.Thread(target=self.check_brains, daemon=True).start()
        threading.Thread(target=__import__("apps").installed_apps, daemon=True).start()  # read the Start menu
        self.bridge.status.emit("Ready - say \"Hey Turtle\"" if self.detector else f"Ready - press {config.HOTKEY}")
        log.info("Turtle is ready.")

    def check_brains(self):
        import brain
        status = brain.claude_status()
        log.info("Claude Code: %s", status)
        if status != "ok":
            self.bridge.notify.emit("Turtle is using its offline brain",
                                    f"Claude Code says: {status}. Run 'claude' once in a terminal and log in "
                                    "to use your Claude subscription.")
            brain.warm_up_ollama()

    # ------------------------------------------------------------- main loop
    def loop(self):
        from collections import deque

        from audio import loudness
        last_report, loudest = time.time(), 0.0
        recent = deque(maxlen=30)   # the last ~2.4 s of sound, to double-check a "Hey Turtle"
        while self.running:
            for reminder in self.reminders.pop_due():
                self.announce_reminder(reminder["text"])
            frame = self.mic.read(timeout=0.5)
            if frame is not None:
                loudest = max(loudest, loudness(frame))
                recent.append(frame)
            # Every 2 s, if someone spoke, write how close it came to "Hey Turtle" in the log.
            if time.time() - last_report > 2:
                peak = getattr(self.detector, "peak", 0.0) if self.detector else 0.0
                if loudest > 0.15 or peak > 0.1:
                    log.info("mic level %.2f, best wake score %.2f (needs %.2f)",
                             loudest, peak, config.WAKE_THRESHOLD)
                if self.detector:
                    self.detector.peak = 0.0
                last_report, loudest = time.time(), 0.0
            try:
                if self.teach_event.is_set():
                    self.teach_event.clear()
                    self.teach_voice()
                elif self.wake_event.is_set():
                    self.wake_event.clear()
                    self.conversation()
                elif frame is not None and not self.paused and self.detector and self.detector.process(frame):
                    if self.really_said_hey_turtle(list(recent)):
                        log.info("Wake word heard")
                        recent.clear()
                        self.conversation()
                    recent.clear()
            except Exception:
                # One bad moment (a glitchy mic, a brain hiccup) must never stop Turtle for good.
                log.exception("Something went wrong - Turtle carries on")
                self.bridge.state.emit("sleeping")
                self.mic.clear()

    def really_said_hey_turtle(self, frames) -> bool:
        """
        The wake-word model is quick but sometimes fooled (by videos, music, other people).
        So before waking up, Whisper listens to the same 2 seconds and checks that the
        word "Turtle" (or something close to it) was actually said.
        """
        if not config.VERIFY_WAKE_WORD or not frames:
            return True
        import numpy as np
        heard = self.transcriber.transcribe(np.concatenate(frames), prompt=None).lower()
        ok = bool(re.search(WAKE_SOUNDS, heard))
        log.info("Wake check: heard %r -> %s", heard, "yes" if ok else "no, ignoring it")
        if ok and not self.is_my_voice(np.concatenate(frames)):
            return False
        return ok

    def is_my_voice(self, audio, follow_up=False) -> bool:
        """True if this sounds like you (or if Turtle hasn't learned your voice yet)."""
        if not self.voice_id or self.voice_id.voiceprint is None:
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
        self.say(f"Let's teach me your voice. After each beep, say Hey Turtle. We'll do it {count} times. "
                 "Try it a bit differently each time: normal, quiet, louder, faster, slower.")
        stamp = int(time.time())
        saved = 0
        for i in range(count):
            self.bridge.caption.emit(f"Say \"Hey Turtle\"  ({i + 1} of {count})", "")
            self.bridge.state.emit("listening")
            play_chime("wake")
            self.mic.clear()
            audio = record_utterance(self.mic, timeout=5, on_level=self.bridge.level.emit)
            if audio is None:
                self.say("I didn't hear anything. Let's keep going.")
                continue
            train_wake_word.save_wav(train_wake_word.USER_DIR / "positive" / f"hey_turtle_{stamp}_{i:02d}.wav", audio)
            saved += 1

        self.say("Great. Now talk normally for twenty seconds, about anything you like, "
                 "but don't say Hey Turtle. Start after the beep.")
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
            return
        self.bridge.state.emit("thinking")
        self.bridge.caption.emit("", "Learning your voice. This takes a minute or two...")
        self.say("Thank you! Give me a minute or two to learn your voice.")
        self.bridge.state.emit("thinking")
        if self.voice_id:
            used = self.voice_id.enroll_from_folder(train_wake_word.USER_DIR / "positive")
            log.info("Voiceprint made from %d recordings", used)
        train_wake_word.retrain()
        from wake_word import WakeWordDetector
        self.detector = WakeWordDetector()
        self.say("All done! From now on I only answer to your voice. Try saying Hey Turtle.")
        self.bridge.state.emit("sleeping")
        self.bridge.status.emit("Ready - say \"Hey Turtle\"")
        self.mic.clear()

    def conversation(self):
        """One wake-up: keep answering until you stop talking for a few seconds."""
        from listener import record_utterance
        from voice import play_chime

        self.bridge.state.emit("listening")
        self.bridge.caption.emit("", "")
        play_chime("wake")
        if config.GREET_ON_WAKE:
            cut = self.say(greeting())
            self.bridge.state.emit("listening")
            if not cut:
                self.mic.clear()
        else:
            self.mic.clear()
        timeout = config.NO_SPEECH_TIMEOUT
        follow_ups = 0
        ignored = 0
        cut_in = False          # you just stopped Turtle with a checked "Hey Turtle"
        while self.running:
            # A timer or alarm that comes due mid-conversation is announced right away.
            due = self.reminders.pop_due()
            for reminder in due:
                self.announce_reminder(reminder["text"])
            if due:
                self.bridge.state.emit("listening")
                self.mic.clear()
            audio = record_utterance(self.mic, timeout=timeout, on_level=self.bridge.level.emit,
                                     should_stop=lambda: not self.running or self.reminders.any_due())
            if audio is None:
                if self.reminders.any_due():
                    continue
                break
            self.bridge.state.emit("thinking")
            self.bridge.level.emit(0.0)
            started = time.time()
            # No "Hey Turtle." hint for follow-ups: the hint must not make Whisper "hear" the name.
            raw = self.transcriber.transcribe(audio, prompt=None if follow_ups else "Hey Turtle.")
            text = strip_wake_words(raw)
            log.info("Heard (%.1fs): %r", time.time() - started, raw)
            if not text:
                if follow_ups == 0 and raw.strip():          # just "Turtle." - wait for the question
                    self.bridge.state.emit("listening")
                    follow_ups = 0
                    timeout = config.FOLLOW_UP_SECONDS
                    continue
                break
            # Follow-ups must also say "Turtle", so a friend on Discord, a video or someone in the
            # room can't talk to Turtle. (The first request right after "Hey Turtle" doesn't need it.)
            knows_voice = bool(self.voice_id and self.voice_id.voiceprint is not None)
            if follow_ups and config.FOLLOW_UPS_NEED_NAME and not knows_voice and not cut_in \
                    and not re.search(WAKE_SOUNDS, raw.lower()):
                log.info("Not for Turtle (no 'Turtle' in a follow-up) - going back to sleep")
                break
            if follow_ups and not self.is_my_voice(audio, follow_up=True):
                # Someone else talking: ignore it but keep listening for you (a few times at most).
                ignored += 1
                if ignored >= 3:
                    break
                self.bridge.state.emit("listening")
                continue
            self.bridge.caption.emit(text, "")
            started = time.time()
            reply, sleep = self.brain.handle(text, say_now=self.say)
            log.info("Reply from %s (%.1fs): %r", self.brain.last_source, time.time() - started, reply)
            cut_in = False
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
            if follow_ups > config.MAX_FOLLOW_UPS:
                break
            timeout = config.FOLLOW_UP_SECONDS
            self.bridge.state.emit("listening")
        self.waker_voice = None      # the next wake-up (maybe by hotkey) starts fresh
        self.bridge.state.emit("sleeping")
        play_chime("sleep")
        self.mic.clear()
        if self.detector:
            self.detector.reset()

    def say(self, text):
        """Speak. Returns True if you stopped it by saying "Hey Turtle"."""
        self.bridge.caption.emit(None, text)
        self.bridge.state.emit("speaking")
        self.interrupted = False
        heard = []                     # the sound while speaking, to double-check a "Hey Turtle"
        # Not while the sentence itself says "Turtle", or it would stop itself.
        listen = bool(config.INTERRUPT_BY_VOICE and config.VERIFY_WAKE_WORD and self.detector and self.mic
                      and not re.search(WAKE_SOUNDS, text.lower()))
        if listen:
            self.mic.clear()
            self.detector.reset()

        def while_speaking(level):
            self.bridge.level.emit(level)
            while listen and not self.interrupted:
                frame = self.mic.read(timeout=0)
                if frame is None:
                    break
                heard.append(frame)
                del heard[:-30]
                if self.detector.process(frame):
                    # Check BEFORE stopping (playback pauses a moment): the detector can be
                    # fooled, even by Turtle's own voice, and that mustn't silence an alarm.
                    waker = getattr(self, "waker_voice", None)
                    if self.really_said_hey_turtle(list(heard)):
                        log.info("Interrupted by 'Hey Turtle'")
                        self.interrupted = True
                        self.voice.stop()
                    else:
                        self.waker_voice = waker
                        heard.clear()
                        self.detector.reset()

        self.voice.speak(text, on_level=while_speaking)
        if listen:
            self.detector.reset()
        if not self.interrupted:       # otherwise keep it: it's the rest of your sentence
            self.mic.clear()           # don't let Turtle hear its own voice
        return self.interrupted

    def announce_reminder(self, text):
        log.info("Reminder: %s", text)
        self.bridge.notify.emit("Reminder", text)
        self.bridge.caption.emit("", "")
        from voice import play_chime
        # Alarms ring three times; normal reminders are said once.
        repeats = 3 if re.search(r"alarm|wake up", text, re.IGNORECASE) else 1
        for _ in range(repeats):
            play_chime("wake")
            if self.say(f"Reminder: {text}"):
                break                                # "Hey Turtle" also silences an alarm
        self.bridge.state.emit("sleeping")

    # ------------------------------------------------------------- controls
    def hotkey_pressed(self):
        if self.voice and self.voice.speaking:
            self.voice.stop()            # press again while Turtle talks = "shush"
        else:
            self.wake_event.set()

    def stop(self):
        self.running = False
        if self.voice:
            self.voice.stop()


# ======================================================================= the window side
def run_gui():
    from PySide6.QtCore import QLockFile, QObject, Signal
    from PySide6.QtWidgets import QApplication, QSystemTrayIcon

    import startup
    from ui import OrbWindow, TrayIcon

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)   # closing the orb must not quit Turtle

    lock = QLockFile(str(config.DATA_DIR / "turtle.lock"))
    if not lock.tryLock(100):
        log.info("Turtle is already running.")
        return 0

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
            opted_out.write_text("Turtle won't start with Windows. Tick the tray menu option to undo.")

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
        settings.save({"SHOW_MASCOT": on})          # remembered next time
        pet.setVisible(on)

    pet.hidden_by_user.connect(lambda: show_mascot(False))
    bridge.mascot.connect(show_mascot)
    tools.UI_HOOKS["mascot"] = bridge.mascot.emit        # "hide the mascot"
    bridge.state.connect(orb.set_state)
    bridge.level.connect(orb.set_level)
    bridge.caption.connect(lambda you, turtle: orb.set_caption(you, turtle))
    bridge.status.connect(tray.set_status)
    bridge.notify.connect(lambda title, text: tray.showMessage(title, text, QSystemTrayIcon.Information, 8000))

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
    tray.startup_toggled.connect(toggle_startup)
    tray.settings_requested.connect(settings_window.open)
    tools.UI_HOOKS["settings"] = bridge.settings.emit        # "open your settings"
    bridge.settings.connect(settings_window.open)

    def apply_settings(changed):
        """Settings saved in the window: most work straight away, a few need a quick re-load."""
        if assistant.voice and ("PIPER_VOICE" in changed or "SPEAKING_RATE" in changed):
            threading.Thread(target=lambda: assistant.voice.load(config.PIPER_VOICE, config.SPEAKING_RATE),
                             daemon=True).start()
        if assistant.detector and "WAKE_THRESHOLD" in changed:
            assistant.detector.threshold = config.WAKE_THRESHOLD
        if "MIC_DEVICE" in changed:
            assistant.bridge.notify.emit("Turtle", "Restart Turtle to use the new microphone.")
        if "SHOW_MASCOT" in changed:
            pet.setVisible(config.SHOW_MASCOT)
        if "START_WITH_WINDOWS" in changed:
            toggle_startup(config.START_WITH_WINDOWS)

    def test_voice(name, rate):
        def run():
            try:
                from voice import Voice
                Voice(name, rate).speak("Hello, this is how I sound.")
            except Exception as error:
                log.warning("Voice test failed: %s", error)
        threading.Thread(target=run, daemon=True).start()

    settings_window.saved.connect(apply_settings)
    settings_window.test_voice.connect(test_voice)
    settings_window.teach_requested.connect(assistant.teach_event.set)
    settings_window.widget_requested.connect(lambda kind: widget_manager.create(kind))
    settings_window.name_changed.connect(lambda name: setattr(orb, "user_name", name))
    tray.log_requested.connect(lambda: os.startfile(config.LOG_FILE))

    def quit_turtle():
        assistant.stop()
        tray.hide()
        app.quit()
    tray.quit_requested.connect(quit_turtle)

    try:
        import keyboard
        keyboard.add_hotkey(config.HOTKEY, assistant.hotkey_pressed)
    except Exception as error:
        log.warning("Hotkey unavailable: %s", error)

    assistant.start()
    return app.exec()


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
            print(f"\n[Reminder] {reminder['text']}")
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
