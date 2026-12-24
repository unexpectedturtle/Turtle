"""
telegram_bot.py - write to Turtle from your phone, and get the answer on Telegram.

  * You make the bot with Telegram's @BotFather and type its token into Turtle's own window.
    Windows keeps the token (Credential Manager): it is never in a file, the code or the log.
  * A one-time code links YOUR account. Everyone else is ignored.
  * From far away only safe jobs work: questions, to-do list, calendar, reminders, notes, the weather,
    how the laptop is doing, and simple controls (volume, brightness, mode, keyboard light, music, lock).
    Nothing opens, types or runs a program, unless you allow it (next point).
  * "Let my phone control my laptop", said AT THE LAPTOP, adds the rest: apps, websites, music, clicking, typing,
    the camera and the microphone. Even then nothing can be deleted from the phone, and the AI never clicks or types on its own idea.
  * Files and pictures of the screen are sent to your phone only after you said "let my phone get my
    files" AT THE LAPTOP, and never anything that looks like a password or key.
  * /video and /sound film or listen for up to a minute. The laptop shows a message first, and nothing is kept.
  * Voice messages you send are turned into words on the laptop, then treated like written ones.
  * Forwarded messages are not carried out: those are someone else's words.
  * Every message is written in data/telegram_log.txt. "Stop the Telegram bot" switches it off.

Say "set up the Telegram bot" on the laptop. The laptop must be on, awake and online.
"""

import ctypes
import datetime as dt
import logging
import re
import secrets
import threading
import time
from ctypes import wintypes

import requests

import brain
import config
import extras
import pc
import phone_files
import store
import tools

log = logging.getLogger("turtle.telegram")

API = "https://api.telegram.org"
TOKEN = re.compile(r"\d{5,15}:[A-Za-z0-9_-]{30,60}")
TARGET = "Turtle/TelegramBot"            # the name in Windows' Credential Manager
OLD = 10 * 60                            # seconds: a message older than this is not carried out
CODE_LIFE, CODE_TRIES = 10 * 60, 5
VOICE_LIMIT = 2 * 1024 * 1024            # a minute of voice is far smaller
ASK_LIFE = 10 * 60                       # so long a button ("Add a task") waits for your words
LONGEST = 1500                           # letters in one message to Turtle; a minute of talking is about a thousand
SOON, PATIENT = (2, 10, 30), (5, 15, 30, 60, 120)     # seconds between tries without a connection: an answer to you, a reminder
AN_HOUR = PATIENT + (300,) * 11           # what the guard saw
TYPING = re.compile(r"\b(?:type|dictate)\b|^(?:please )?write\b", re.I)          # what you let Turtle type may be a password: not in the log
NOT_FROM_HERE = "I can't do that from Telegram."
RECORD = {"video": 5, "sound": 10}        # seconds, when you don't say how long
_ENOUGH = (r"(?:stop|cancel|end|enough|turn off|switch off|never ?mind|(?:do not|don.?t) (?:send|record|film))"
           r"(?:,? (?:it|that|this|the|my|me|now|right|please|room|recording|filming|video|clip|sound|audio|camera|microphone|mic|everything))*")
STOP_RECORDING = re.compile(rf"/?(?:(?:ok|okay|hey|no|wait|turtle|please)[ ,.!]+)*{_ENOUGH}(?:[ ,.!]+(?:and )?{_ENOUGH})*[ .!]*", re.I)
ONE_WORD = ("Photo", "Video", "Sound", "Lock", "Guard", "Status")         # buttons whose word alone means nothing else to Turtle
MOST_SECONDS = 60
# Why there is no video or sound, in words for you (see camera.py for the reasons).
NOT_RECORDED = {"none": "I couldn't find a camera on your laptop.",
                "in use": "The camera gave no picture. It may be in use, covered, or switched off in Windows' settings.",
                "no microphone": "I couldn't use the microphone. It may be unplugged, or switched off in Windows' settings.",
                "no pyav": "I can't record: a part I need for that is missing, or Windows blocks it.",
                "taken": "I stopped filming, because the camera was needed for a photo.",
                "busy": "I'm using the camera right now.",
                "locked": "The laptop was locked, so I stopped. I kept and sent nothing."}
# Forgetting and renaming happen while a sentence is being read, so they are stopped before that.
MEMORY = re.compile(r"^(?:please )?(?:(?:can|could) you )?(?:forget|call me|my name is|my name's|i am called|i'm called|"
                    r"remember(?! to\b)|delete (?:my|your) memory)\b", re.I)


# The "/" commands that need nothing more from you, and the sentence each one says for you.
SAY = {"today": "give me my briefing", "report": "morning report", "todo": "what's on my to-do list", "reminders": "what are my reminders",
       "calendar": "what's on my calendar today", "notes": "read my notes", "status": "how is my laptop doing", "battery": "battery",
       "focus": "how long did i focus this week", "disk": "what is filling my disk", "news": "cybersecurity news", "check": "check yourself",
       "louder": "volume up", "quieter": "volume down", "mute": "mute", "lock": "lock the laptop", "screenshot": "take a screenshot",
       "pause": "pause the music", "next": "next song", "previous": "previous song"}
# The ones that need a few words: (what Turtle asks when you send only the command, how your words become the request).
ASK = {"add": ("What should I add to your to-do list?", lambda words: f"add {words} to my to-do list"),
       "done": ("Which task is done?", lambda words: f"mark {words} as done"),
       "remind": ("What should I remind you of, and when?",
                  lambda words: "remind me " + (words if re.match(r"(to|at|in|on|tomorrow|every)\b", words, re.I) else f"to {words}")),
       "note": ("What should I write down?", lambda words: f"take a note {words}"),
       "open": ("Which app or website?", lambda words: f"open {words}"),
       "play": ("Which song or artist?", lambda words: f"play {words}"),
       "file": ("Which file should I send you?", lambda words: f"send me the file called {words}"),
       "volume": ("How loud, from 0 to 100?", lambda words: f"set the volume to {words}"),
       "brightness": ("How bright, from 0 to 100?", lambda words: f"set the screen brightness to {words}"),
       "mode": ("Which mode: silent, balanced, performance or turbo?", lambda words: f"{words} mode"),
       "keys": ("Which light for the keyboard: off, on, a number from 0 to 100, or a color?", lambda words: f"keyboard light {words}")}
# These take only a number or a name. "Lock the laptop" is no answer to "Which light?", but a message of its own.
_PERCENT = r"(?:100|\d{1,2})(?: ?%| percent)?"
EXACT = {"volume": _PERCENT, "brightness": _PERCENT, "mode": r"(?:silent|quiet|balanced|performance|turbo|gaming|game)(?: mode)?",
         "keys": rf"off|on|low|medium|high|{_PERCENT}|rainbow|breathing|strobe|colou?r cycle|(?:light |dark |hot )?[a-z]+"}
NEVER_MIND = re.compile(r"(?:no,? )?(?:never ?mind|cancel|cancel (?:it|that)|forget it|nothing|stop)[.!]?", re.I)
BOT_OFF = re.compile(r"(?:please )?(?:stop|turn off|switch off)(?: the)? telegram(?: bot)?[.!]?", re.I)
# The buttons under the chat: what you need on an ordinary day. The rest is in the "/" menu.
MENU = {"To-do list": "/todo", "Add a task": "/add", "Reminders": "/reminders", "Remind me": "/remind", "Calendar": "/calendar", "Briefing": "/today",
        "Screenshot": "/screenshot", "Photo": "/photo", "Video": "/video", "Sound": "/sound", "Lock": "/lock", "Guard": "/guard", "Status": "/status", "Battery": "/battery"}
# The buttons before those: a phone shows the old ones until Turtle's next message.
OLD_MENU = {"My to-do list": "/todo", "My reminders": "/reminders", "My calendar": "/calendar", "Morning briefing": "/today", "Laptop status": "/status",
            "Focus time": "/focus", "Disk space": "/disk", "Security news": "/news"}
COMMANDS = [("today", "Morning briefing"), ("report", "What happened overnight"), ("todo", "Show my to-do list"), ("add", "Add a task"), ("done", "Finish a task"),
            ("remind", "Set a reminder"), ("reminders", "Show my reminders"), ("calendar", "Show today's calendar"), ("note", "Save a note"), ("notes", "Read my notes"),
            ("screenshot", "Send a picture of the screen"), ("photo", "Send a photo from the camera"), ("video", "Send a video from the camera"),
            ("sound", "Record sound with the microphone"), ("file", "Send me a file"),
            ("lock", "Lock the laptop"), ("guard", "Guard the laptop"), ("status", "How the laptop is doing"), ("battery", "Battery level"),
            ("open", "Open an app or website"), ("play", "Play a song"), ("pause", "Pause the music"), ("next", "Next song"), ("previous", "Previous song"),
            ("volume", "Set the volume"), ("louder", "A bit louder"), ("quieter", "A bit quieter"), ("mute", "Mute the sound"),
            ("brightness", "Set the screen brightness"), ("mode", "Change the laptop mode"), ("keys", "Change the keyboard light"),
            ("focus", "Focus time this week"), ("disk", "What fills the disk"), ("news", "Security news"), ("check", "Check that Turtle works"),
            ("help", "Show all commands"), ("off", "Switch the bot off")]
HELP = "\n".join(f"/{name} - {what}" for name, what in COMMANDS) + "\n\nOr just write to me."
LABELS = list(MENU)
KEYBOARD = {"keyboard": [[{"text": label} for label in LABELS[i:i + 3]] for i in range(0, len(LABELS), 3)],
            "resize_keyboard": True, "is_persistent": True}


# ------------------------------------------------------------------ the token, kept by Windows
class _Credential(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_char)), ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR)]


def save_token(token: str) -> bool:
    blob = token.encode("utf-16-le")
    buffer = ctypes.create_string_buffer(blob, len(blob))
    credential = _Credential(Type=1, TargetName=TARGET, CredentialBlobSize=len(blob), Persist=2, UserName="bot",
                             CredentialBlob=ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return bool(ctypes.windll.advapi32.CredWriteW(ctypes.byref(credential), 0))


def load_token() -> str:
    found = ctypes.POINTER(_Credential)()
    if not ctypes.windll.advapi32.CredReadW(TARGET, 1, 0, ctypes.byref(found)):
        return ""
    try:
        return ctypes.string_at(found.contents.CredentialBlob, found.contents.CredentialBlobSize).decode("utf-16-le")
    finally:
        ctypes.windll.advapi32.CredFree(found)


def delete_token():
    ctypes.windll.advapi32.CredDeleteW(TARGET, 1, 0)


def scrub(text) -> str:
    """The token is part of every address, so error messages must be cleaned before anyone reads them."""
    return TOKEN.sub("<token>", str(text))


def pieces(words: str, most=4000) -> list:
    """The text in parts that Telegram takes: at most 4096 letters each, where an emoji counts as two, cut between words if possible."""
    found = []
    while words.strip():
        end = size = 0
        while end < len(words) and size + (2 if ord(words[end]) > 0xFFFF else 1) <= most:
            size += 2 if ord(words[end]) > 0xFFFF else 1
            end += 1
        if end < len(words):
            space = max(words.rfind("\n", 0, end), words.rfind(" ", 0, end))
            end = space if space > end // 2 else end
        if words[:end].strip():
            found.append(words[:end].rstrip())
        words = words[end:].lstrip()
    return found


def battery_alert(already_told: bool, percent, plugged):
    """(message or None, already_told): one warning when the battery runs low, then silence until it has been charged."""
    if percent is None or plugged or percent > 30:
        return None, False if (plugged or (percent or 0) > 30) else already_told
    if percent <= 20 and not already_told:
        return f"Your laptop battery is at {percent} percent and not charging.", True
    return None, already_told


# ------------------------------------------------------------------ settings on disk (no secrets)
def settings() -> dict:
    return store.read_json(config.DATA_DIR / "telegram.json", dict)


_saving = threading.Lock()


_control_off = [0]                         # how often your phone lost the control: a recording from before that is never sent


def change(**values):
    if values.get("phone_control") is False:
        _control_off[0] += 1
    with _saving:
        store.write_json(config.DATA_DIR / "telegram.json", {**settings(), **values})


def write_log(line: str):
    with open(config.DATA_DIR / "telegram_log.txt", "a", encoding="utf-8") as file:
        file.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  {scrub(' '.join(line.split()))[:600]}\n")


# ------------------------------------------------------------------ the bot
class _SwitchedOff(Exception):
    """The bot or your permission was switched off while something was being recorded: nothing is sent."""


class Bot:
    def __init__(self, reminders, notify=lambda title, words: None, hear=None, shown=lambda title, words, seconds: False):
        self.reminders = reminders
        self.hear = hear                     # turns a voice message's sound into words (Turtle's own ears)
        self.voices = []                     # when voice messages were turned into words
        self.notify = notify
        self.shown = shown                   # like notify, but it says whether the message really is on the screen
        self.turtle = brain.Brain(reminders)
        self.turtle.recheck = self._rights
        self.turtle.remote = True            # its own brain: nothing is shared with what you say at the laptop
        self._stop = None
        self.asking, self.asked_at = None, 0.0     # the command that is waiting for your words, and since when
        self.strangers, self.told_offline = set(), 0.0
        self.code = None                     # (the code, when it was made, tries left)
        self.contact_code = None             # (code, made, tries left, name): someone you are adding as a contact
        self.sent_times = []                 # when messages to contacts went out
        self.recording = threading.Lock()    # one video or sound at a time
        self.enough = 0                      # how often you wrote "stop" during one
        self.on_its_way = False              # it is over and being sent

    # -------------------------------------------------------- on and off
    def start(self) -> bool:
        self.stop()
        token = load_token()
        if not token:
            return False
        change(enabled=True)
        stop = self._stop = threading.Event()
        threading.Thread(target=self._loop, args=(token, stop), daemon=True, name="telegram").start()
        return True

    def stop(self, for_good=False):
        if for_good:
            change(enabled=False)
        if self._stop:
            self._stop.set()
            self._stop = None

    def new_code(self) -> str:
        """A new owner: the old one is forgotten until this code arrives."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.code = (code, time.time(), CODE_TRIES)
        change(owner=None, phone_files=False, phone_control=False, copy_all=False)
        return code

    def call(self, token, method, **values):
        answer = requests.post(f"{API}/bot{token}/{method}", json=values, timeout=values.get("timeout", 0) + 15)
        data = answer.json()
        if not data.get("ok"):
            raise RuntimeError(f"{data.get('error_code', answer.status_code)} {data.get('description', '')}")
        return data["result"]

    def _keep_trying(self, waits, job, stop=None):
        """The Wi-Fi needs a moment after the laptop wakes up, and connections break. What Telegram itself refuses is final."""
        given, stop = stop, stop or self._stop or threading.Event()
        for wait in waits:
            if given and given.is_set():
                raise RuntimeError("the bot was switched off")
            try:
                return job()
            except (requests.RequestException, RuntimeError) as error:
                passing = isinstance(error, requests.RequestException) or re.match(r"(?:429|5\d\d)\b", str(error))
                if not passing or stop.wait(wait):
                    raise
        return job()

    def send(self, token, chat, words, waits=None):
        for piece in pieces(words):
            self._keep_trying(SOON if waits is None else waits, lambda: self.call(
                token, "sendMessage", chat_id=chat, text=piece, reply_markup=KEYBOARD))

    def send_voice(self, token, chat, ogg: bytes):
        answer = requests.post(f"{API}/bot{token}/sendVoice", data={"chat_id": chat},
                               files={"voice": ("turtle.ogg", ogg, "audio/ogg")}, timeout=60)
        data = answer.json()
        if not data.get("ok"):
            raise RuntimeError(f"{data.get('error_code', answer.status_code)} {data.get('description', '')}")

    def deliver_voice(self, token, chat, samples, rate):
        """A voice message; if it can't be made the usual way, the same words as a sound file you can still play."""
        import voice_note
        try:
            return self.send_voice(token, chat, voice_note.to_ogg(samples, rate))
        except ImportError as error:
            log.warning("Voice message encoder: %s. Sending a sound file instead.", scrub(error)[:200])
        wav = voice_note.to_wav(samples, rate)
        answer = requests.post(f"{API}/bot{token}/sendAudio", data={"chat_id": chat, "title": "Turtle"},
                               files={"audio": ("turtle.wav", wav, "audio/wav")}, timeout=60)
        if not answer.json().get("ok"):
            raise RuntimeError(f"{answer.status_code} sound file refused")

    def reachable(self) -> bool:
        """Is the bot on, and is a phone linked?"""
        return bool(self._stop and settings().get("owner") and load_token())

    def send_pictures(self, pictures: list):
        """[(name, content, "Photo" or "Document")] to your own phone, in the background, with patience for a slow connection."""
        token, owner = load_token(), settings().get("owner")
        stop = self._stop                    # the bot of this moment: switched off and on again, it sends nothing old
        if not (stop and token and owner):
            return

        def go():
            for name, content, kind in pictures:
                try:
                    def job():
                        now = settings()                 # an hour later you may have linked another phone, or taken the permission back
                        if now.get("owner") != owner or not now.get("phone_control" if kind == "Photo" else "phone_files"):
                            raise RuntimeError("this phone may not get it any more")
                        self.send_file(token, owner, name, content, kind)
                    self._keep_trying(AN_HOUR, job, stop)
                    write_log(f"turtle: ({name})")
                except Exception as error:
                    log.warning("Telegram picture: %s", scrub(error)[:200])
        threading.Thread(target=go, daemon=True).start()

    def message_me(self, words: str, private=False) -> str:
        """"Send me a message and say ...", "send that to my phone": the words, written, on your own phone. private: not in the log."""
        saved = settings()
        if not (self._stop and load_token() and saved.get("owner")):
            return "The Telegram bot is not on, so I can't reach your phone."
        self.tell(words.strip()[:12000], lost="I couldn't reach your phone, so your message was not sent.", private=private)
        return "Okay, I'm sending that message to your phone."

    def voice_call(self, words: str, render) -> str:
        """"Call my phone": Turtle's own voice, as a voice message on your phone. render(text) -> (samples, rate)."""
        token, saved = load_token(), settings()
        if not (self._stop and token and saved.get("owner")):
            return "The Telegram bot is not on, so I can't reach your phone."
        words = words.strip() or "Hello! It's Turtle. You asked me to call your phone."

        def go():
            try:
                samples, rate = render(words)
                self._keep_trying(PATIENT, lambda: self.deliver_voice(token, saved["owner"], samples, rate))
                write_log("turtle: (voice message)")
            except Exception as error:
                log.warning("Telegram voice message: %s", scrub(error)[:200])
                self.notify("Telegram bot", "I couldn't reach your phone, so the voice message was not sent.")
        threading.Thread(target=go, daemon=True).start()
        return "Okay, I'm sending a voice message to your phone."

    def _introduce(self, token) -> bool:
        """The bot's own name, and the "/" menu next to the writing box."""
        try:
            me = self.call(token, "getMe")
            change(username=me.get("username", "") if isinstance(me, dict) else "")
            self.call(token, "setMyCommands", commands=[{"command": n, "description": d} for n, d in COMMANDS])
            return True
        except Exception as error:
            log.warning("Telegram name and menu: %s", scrub(error)[:200])
            return False

    def _loop(self, token, stop):
        offset, wait = 0, 2
        tries = 0 if self._introduce(token) else 10          # no Wi-Fi yet when the laptop starts: again once there is a connection
        while not stop.is_set():
            try:
                updates = self.call(token, "getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
                wait = 2
                if tries:
                    tries = 0 if self._introduce(token) else tries - 1
                for update in updates:
                    if stop.is_set():                        # leave it for the next start
                        break
                    offset = update["update_id"] + 1
                    self.handle(token, update.get("message") or {})
                if stop.is_set() and offset:                 # tell Telegram these are done
                    self.call(token, "getUpdates", offset=offset, timeout=0)
            except Exception as error:                       # offline, Telegram trouble: try again later
                words = scrub(error)
                if words.startswith(("401", "404")):
                    log.warning("Telegram refused the token")
                    self.notify("Telegram bot", "Telegram refused the token. Say \"set up the Telegram bot\".")
                    return
                log.warning("Telegram: %s", words[:200])     # 409 means another Turtle is already running
                stop.wait(wait)
                wait = min(60, wait * 2)

    # -------------------------------------------------------- one message
    def handle(self, token, message: dict):
        if not isinstance(message, dict):
            return
        sender, chat = message.get("from"), message.get("chat")
        sender, chat = sender if isinstance(sender, dict) else {}, chat if isinstance(chat, dict) else {}
        text = message.get("text")
        text = text.strip() if isinstance(text, str) else ""
        if chat.get("type") != "private" or sender.get("is_bot"):
            return
        who, owner = sender.get("id"), settings().get("owner")
        if type(who) is not int:                             # a real Telegram id is always a whole number
            return
        if owner is None:
            return self._link(token, who, chat.get("id"), text[:100]) if text else None
        if who != owner:
            if self._contact(token, who, chat.get("id"), text[:100]):
                return
            if who not in self.strangers and len(self.strangers) < 100:     # once each: the log can't be flooded
                self.strangers.add(who)
                write_log(f"ignored a message from someone else (id {who})")
            return
        sent_at = message.get("date")
        if time.time() - (sent_at if isinstance(sent_at, (int, float)) and not isinstance(sent_at, bool) else 0) > OLD:
            write_log(f"too old, not done: {'(something to type)' if TYPING.search(text) else text}")
            if time.time() - self.told_offline < OLD:
                return
            self.told_offline = time.time()
            return self.send(token, chat["id"], "I was offline when you sent that. Please send it again.")
        if any(key.startswith("forward_") or key == "via_bot" for key in message):   # someone else's words are never your command
            return self.send(token, chat["id"], f"I don't act on {'messages from other bots' if 'via_bot' in message else 'forwarded messages'}. Write it yourself.")
        if len(text) > LONGEST:                              # half a request can mean something else: all of it or nothing
            return self.send(token, chat["id"], f"That's too long for me. Please keep it under {LONGEST} letters.")
        heard = ""
        if not text and isinstance(message.get("voice"), dict):
            text, problem = self.listen(token, message["voice"])
            if not text:
                return self.send(token, chat["id"], problem)
            heard = f"I heard: {text}\n"
        if not text:
            return self.send(token, chat["id"], "I can only read written and voice messages.")
        write_log(f"you: {'(something to type)' if TYPING.search(text) else text}")
        self.turtle.private = False
        sent = self.ends_recording(text)                     # before anything else: "stop recording" is no answer to "What should I add?"
        whole = self.whole(text) if sent is None else text
        sent = self.wants_file(token, chat["id"], whole) if sent is None else sent
        answer = sent if sent is not None else self.answer(whole)
        reply = heard + answer
        write_log(f"turtle: {'(private)' if self.turtle.private else '(about something to type)' if TYPING.search(text) else reply}")       # what is on your screen or in your messages
        self.send(token, chat["id"], reply)

    # -------------------------------------------------------- your voice messages
    def listen(self, token, voice: dict):
        """(the words, "") or ("", why not). Only ever called for your own, fresh messages."""
        import voice_note
        if not self.hear:
            return "", "I can't listen to voice messages right now. Please write it."
        length, size, file_id = voice.get("duration"), voice.get("file_size"), voice.get("file_id")
        if not (isinstance(length, int) and 0 <= length <= 60 and isinstance(size, int) and 0 < size <= VOICE_LIMIT
                and isinstance(file_id, str) and len(file_id) <= 200):
            return "", "That voice message is too long. Keep it under a minute."
        now = time.time()
        self.voices = [t for t in self.voices if now - t < 60]
        if len(self.voices) >= 10:
            return "", "That's a lot of voice messages. Try again in a minute."
        self.voices.append(now)
        try:
            path = self.call(token, "getFile", file_id=file_id).get("file_path", "")
            if not re.fullmatch(r"[A-Za-z0-9_./-]{1,200}", path) or ".." in path:
                raise ValueError("odd file path")
            answer = requests.get(f"{API}/file/bot{token}/{path}", timeout=60)
            if answer.status_code != 200 or len(answer.content) > VOICE_LIMIT:
                raise ValueError(f"download refused ({answer.status_code})")
            words = " ".join(self.hear(voice_note.from_ogg(answer.content)).split())[:LONGEST]
        except Exception as error:
            log.warning("Telegram voice message in: %s", scrub(error)[:200])
            return "", "Sorry, I couldn't understand that voice message."
        return (words, "") if words else ("", "I didn't hear any words in that.")

    # -------------------------------------------------------- files and screenshots to your phone
    def ends_recording(self, text):
        """The reply if this message ends the video or the sound recording that is running, else None."""
        if not (self.recording.locked() and STOP_RECORDING.fullmatch(text)):
            return None
        if self.asking and time.time() - self.asked_at <= ASK_LIFE and re.match(r"(?:cancel|never ?mind)[ .!]*$", text, re.I):
            return None                                      # that is about the question I just asked
        self.asking = None
        if self.on_its_way:
            return "The recording is over, and it's on its way to you."
        self.enough += 1
        return "Okay, I stopped. I sent nothing."

    def wants_file(self, token, chat, text):
        """The reply if this message asks for a file or a picture of the screen, else None."""
        if text.startswith("/"):
            name, _, rest = text[1:].partition(" ")
            name, rest = name.split("@")[0].lower(), rest.strip()
            if name == "screenshot":
                found = ("screenshot", "")
            elif name == "photo":
                found = ("photo", "")
            elif name in RECORD:
                length = phone_files.seconds(rest) if rest else RECORD[name]
                if length is None:
                    return f"After /{name} you can write a length from 1 to {MOST_SECONDS} seconds."
                found = (name, str(length))
            elif name == "file":
                if not rest:
                    return None                                  # answer() asks which one
                found = ("send_file", rest)
            else:
                return None
        else:
            found = phone_files.parse(text, remote=True)
        if not found:
            return None
        self.asking = None
        do, query = found
        if do in ("files_on", "files_off", "control_on", "control_off"):
            return "That only works at the laptop."
        if do in ("photo", "video", "sound") and settings().get("phone_control") is not True:
            return self._not_allowed(do)
        if do not in ("photo", "video", "sound") and not settings().get("phone_files"):
            return brain.ASK_FOR_FILES
        return self._send_wanted(token, chat, do, query)

    def _send_wanted(self, token, chat, do, query) -> str:
        try:
            if do == "screenshot":
                picture, problem = phone_files.screen_for_phone()
                if problem:
                    return problem
                self.send_file(token, chat, "screen.png", picture)
                return "Here's your screen."
            if do in RECORD:
                return self._record(token, chat, do, phone_files.seconds(query) if query else RECORD[do])
            if do == "photo":
                import camera
                if camera.busy():                    # a video: only the guard's photo may end it
                    return "I'm using the camera right now."
                words = "Your phone asked for a photo: the camera is on."
                try:
                    self.shown("Telegram bot", words, 3)
                except Exception as error:
                    log.warning("Telegram pop-up: %s", scrub(error)[:200])
                try:
                    picture = camera.photo()
                finally:
                    self._over(words)
                if not picture:
                    return "I couldn't take a photo. The camera may be in use, covered, or switched off in Windows' settings."
                self.send_file(token, chat, "photo.jpg", picture, "Photo")
                return "Here's the photo."
            path, problem = phone_files.find(query)
            if problem:
                return problem
            self.send_file(token, chat, path.name, path.read_bytes())
            return f"Here's {path.name}."
        except Exception as error:
            log.warning("Telegram file: %s", scrub(error)[:200])
            return "Sorry, I couldn't send that."

    def _over(self, words):
        """The red window at the laptop goes away."""
        try:
            getattr(self.shown, "over", lambda words: None)(words)
        except Exception as error:
            log.warning("Telegram pop-up: %s", scrub(error)[:200])

    @staticmethod
    def _not_allowed(do) -> str:
        return f'For the {"microphone" if do == "sound" else "camera"}, say "let my phone control my laptop" at the laptop first.'

    def _record(self, token, chat, do, asked: int) -> str:
        """Start a video or a sound recording in the background, so the bot goes on answering. Returns what to tell you now."""
        import camera
        stop, off, enough = self._stop, _control_off[0], self.enough          # the bot and the permission that were there when you asked: not switched off and on again

        def goes_on() -> bool:
            saved = settings()
            return stop is not None and self._stop is stop and _control_off[0] == off and self.enough == enough and saved.get("phone_control") is True and saved.get("owner") == chat

        if settings().get("phone_control") is not True:
            return self._not_allowed(do)
        if pc.locked():                      # nobody can see the message there, and a microphone has no light
            return "The laptop is locked, so nobody there could see that I record. I recorded nothing."
        if not self.recording.acquire(blocking=False):
            return "I'm already recording. Ask again when it has arrived."
        started = False
        try:
            if do == "video" and camera.busy():
                return "I'm using the camera right now."
            seconds = min(max(asked, 1), MOST_SECONDS)
            length = f"{seconds} second{'' if seconds == 1 else 's'}"
            words = (f"Your phone asked for a video: the camera and the microphone are on for {length}." if do == "video"
                     else f"Your phone asked for the sound here: the microphone is on for {length}.")
            try:                             # whoever sits at the laptop is told before anything is recorded
                told = self.shown("Telegram bot", words, seconds)
            except Exception as error:
                log.warning("Telegram pop-up: %s", scrub(error)[:200])
                told = False
            if told is not True:
                return "I couldn't show a message on the laptop, so I recorded nothing."
            threading.Thread(target=self._record_and_send, args=(token, chat, do, seconds, goes_on, words), daemon=True, name="recording").start()
            started = True
        finally:
            if not started:
                self.recording.release()
        doing = "film" if do == "video" else "record"
        if asked > MOST_SECONDS:
            return f"{MOST_SECONDS} seconds is the most I can do, so I {doing} for {length}."
        return f"{'Filming' if do == 'video' else 'Recording sound'} for {length}. I'll send it when it's ready."

    def _record_and_send(self, token, chat, do, seconds, goes_on, words=""):
        import camera
        locked = []

        def in_sight() -> bool:              # locked in the meantime: nobody sees the red window any more
            if pc.locked():
                locked.append(True)
            return not locked and goes_on()

        try:
            try:
                content, sound, why = camera.record(do, seconds, in_sight)
            finally:
                self._over(words)
            if locked:
                why = "locked"
            self.on_its_way = bool(content) and goes_on()

            def post():
                if not goes_on():            # looked at before every try
                    raise _SwitchedOff
                if do == "video":
                    self.send_file(token, chat, "video.mp4", content, "Video")
                else:
                    self.send_voice(token, chat, content)

            if content:
                self._keep_trying(SOON, post)
                write_log(f"turtle: ({do})")
                if do == "video" and not sound and goes_on():
                    try:                     # the video has arrived: a failure here is not "I couldn't send that"
                        self.send(token, chat, "The microphone didn't work, so the video has no sound.")
                    except Exception as error:
                        log.warning("Telegram video: %s", scrub(error)[:200])
            elif goes_on():
                self.send(token, chat, NOT_RECORDED.get(why, "I couldn't record that. Please try again."))
        except _SwitchedOff:
            pass
        except Exception as error:
            log.warning("Telegram %s: %s", do, scrub(error)[:200])
            try:
                if goes_on():
                    self.send(token, chat, "Sorry, I couldn't send that.")
            except Exception as second:
                log.warning("Telegram %s: %s", do, scrub(second)[:200])
        finally:
            self.on_its_way = False
            self.recording.release()

    def send_file(self, token, chat, name: str, content: bytes, kind="Document"):
        answer = requests.post(f"{API}/bot{token}/send{kind}", data={"chat_id": chat},
                               files={kind.lower(): (name, content)}, timeout=180)
        data = answer.json()
        if not data.get("ok"):
            raise RuntimeError(f"{data.get('error_code', answer.status_code)} {data.get('description', '')}")

    def phone_file(self, do: str, query: str = "", from_phone=False) -> str:
        """Said at the laptop: "send my CV to my phone", "let my phone get my files".
        from_phone: one of several wishes in a message, so what goes wrong is answered in the chat."""
        if do in ("files_on", "files_off"):
            change(phone_files=do == "files_on")
            return ("Okay. Your phone can now ask for documents, pictures and screenshots." if do == "files_on"
                    else "Okay. Your phone can no longer get files or screenshots.")
        if do == "control_on":
            change(phone_control=True, phone_files=True)
            return "Okay. Your phone can now control this laptop: apps, music, typing, screenshots, files, the camera, the microphone, and your new messages if you let me read those. It can never delete your files, notes, tasks or events."
        if do == "control_off":
            change(phone_control=False)
            return "Okay. Your phone can no longer control this laptop." + (" It can still get files and screenshots." if settings().get("phone_files") else "")
        token, saved = load_token(), settings()
        if not (self._stop and token and saved.get("owner")):
            return "The Telegram bot is not on, so I can't reach your phone."
        if from_phone and do == "photo" and saved.get("phone_control") is not True:
            return self._not_allowed(do)
        if from_phone and do not in ("photo", *RECORD) and not saved.get("phone_files"):
            return brain.ASK_FOR_FILES
        if do in RECORD:                     # it starts its own thread, and a refusal must reach whoever asked
            return self._send_wanted(token, saved["owner"], do, query)

        def go():
            said = self._send_wanted(token, saved["owner"], do, query)
            arrived = said.startswith("Here's")
            if from_phone and not arrived:
                return self.tell(said)                       # it writes the log too
            write_log(f"turtle: {said}")
            if not arrived:
                self.notify("Telegram bot", said)
        threading.Thread(target=go, daemon=True).start()
        return "Okay, sending it to your phone."

    def connected(self) -> str:
        """For the self-check: "on", "off" or "trouble"."""
        token = load_token()
        if not (self._stop and token and settings().get("owner")):
            return "off"
        try:
            self.call(token, "getMe")
            return "on"
        except Exception as error:
            log.warning("Telegram check: %s", scrub(error)[:200])
            return "trouble"

    def _link(self, token, who, chat, text):
        if not self.code or time.time() - self.code[1] > CODE_LIFE:
            return
        code, made, tries = self.code
        if secrets.compare_digest(text.removeprefix("/start").strip().encode(), code.encode()):
            self.code = None
            change(owner=who)
            write_log(f"linked to your account (id {who})")
            self.notify("Telegram bot", "Your phone is linked.")
            self.send(token, chat, "Linked. Ask me anything, or tell me to add a task or a reminder. I also guard the laptop: when someone touches it after "
                                   "a long time without use, I message you and lock it. Write \"turn off the guard\" if you don't want that.")
        elif text != "/start":                               # the Start button is not a guess
            self.code = (code, made, tries - 1) if tries > 1 else None
            write_log(f"wrong link code from id {who}")

    # -------------------------------------------------------- contacts: people you may send messages to (never commands from them)
    def contacts(self) -> dict:
        found = settings().get("contacts")
        return found if isinstance(found, dict) else {}

    def _contact(self, token, who, chat, text) -> bool:
        """A message from someone who is not you: a contact linking with the code, or stopping; otherwise not handled."""
        saved = self.contacts()
        mine = next((n for n, c in saved.items() if isinstance(c, dict) and c.get("id") == who), None)
        try:
            if mine:
                if re.fullmatch(r"/?stop[.!]?", text, re.I):
                    change(contacts={n: c for n, c in saved.items() if n != mine})
                    write_log(f"contact {mine} stopped messages")
                    self.send(token, chat, "Okay. I won't send you any more messages.")
                else:
                    self.send(token, chat, "I only pass on messages. Send /stop and I won't send you any more.")
                return True
            if not (self.contact_code and text) or time.time() - self.contact_code[1] > CODE_LIFE:
                return False
            code, made, tries, name = self.contact_code
            if secrets.compare_digest(text.removeprefix("/start").strip().encode(), code.encode()):
                self.contact_code = None
                change(contacts={**saved, name: {"id": who, "name": name}})
                write_log(f"linked contact {name}")
                self.notify("Telegram bot", f"{name.title()} is linked.")
                self.send(token, chat, "Linked. You will get messages that were sent to you from Turtle. Send /stop at any time to stop them.")
                return True
            if text != "/start":
                self.contact_code = (code, made, tries - 1, name) if tries > 1 else None
        except Exception as error:
            log.warning("Telegram contact: %s", scrub(error)[:200])
        return False

    def add_contact(self, name: str) -> str:
        if not (self._stop and settings().get("owner")):
            return "Set up the Telegram bot first."
        name = name.strip().lower()
        if name in self.contacts():
            return f"{name.title()} is already linked."
        if len(self.contacts()) >= 5:
            return "That is enough contacts. Say \"forget Telegram contact\" and a name to remove one."
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.contact_code = (code, time.time(), CODE_TRIES, name)
        where = f"@{settings()['username']}" if settings().get("username") else "your Turtle bot"
        words = f"Ask {name.title()} to open {where} in Telegram and send this code: {code}. It works for ten minutes."
        self.notify("Telegram bot", words)
        return words

    def forget_contact(self, name: str) -> str:
        saved, name = self.contacts(), name.strip().lower()
        if name not in saved:
            return f"I don't have {name.title()} as a Telegram contact."
        change(contacts={n: c for n, c in saved.items() if n != name})
        return f"Okay. {name.title()} is removed."

    def list_contacts(self) -> str:
        names = [n.title() for n in self.contacts()]
        return "Your Telegram contacts: " + ", ".join(names) + "." if names else "You have no Telegram contacts yet."

    def send_to(self, name: str, words: str, voice=None) -> str:
        """Send a message (or, with voice=render, a voice message) to a contact you linked."""
        name, token, saved = name.strip().lower(), load_token(), settings()
        if not (self._stop and token and saved.get("owner")):
            return "The Telegram bot is not on, so I can't send that."
        contact = self.contacts().get(name)
        if not isinstance(contact, dict) or type(contact.get("id")) is not int or contact["id"] <= 0:
            return f"I don't have {name.title()} as a Telegram contact. Say \"add a Telegram contact called {name}\"."
        words = words.strip()
        if not words:
            return "What should I say?"
        if len(words) > 500:                                 # half a message can mean something else: all of it or nothing
            return "That message is too long, so I didn't send it. Please keep it under 500 letters."
        now = time.time()
        self.sent_times = [t for t in self.sent_times if now - t < 3600]
        if len(self.sent_times) >= 20:
            return "That is a lot of messages. Try again later."
        self.sent_times.append(now)

        def go():
            try:
                if voice:
                    samples, rate = voice(words)
                    self.deliver_voice(token, contact["id"], samples, rate)
                else:
                    self.call(token, "sendMessage", chat_id=contact["id"], text=f"Message from Turtle: {words}")
                write_log(f"turtle: sent to {name}: {'(voice) ' if voice else ''}{words}")
            except Exception as error:
                log.warning("Telegram contact message: %s", scrub(error)[:200])
                self.notify("Telegram bot", f"I couldn't send that to {name.title()}.")
        threading.Thread(target=go, daemon=True).start()
        return f"Okay. Sending {name.title()} a {'voice message' if voice else 'message'}: {words}"

    @staticmethod
    def _fits(name, words) -> bool:
        """Can these words follow this command? "/volume loud; calc" can not."""
        if name not in EXACT:
            return len(words) <= (100 if name in ("open", "play") else LONGEST) and (name not in ("open", "play") or "\n" not in words)
        if not re.fullmatch(EXACT[name], words, re.I):
            return False
        if name == "keys" and not re.fullmatch(rf"off|on|low|medium|high|{_PERCENT}|rainbow|breathing|strobe|colou?r cycle", words, re.I):
            import aura
            return words.lower() in aura.COLOURS
        return True

    def whole(self, text: str) -> str:
        """A button is the command behind it, and your answer to "Which song?" belongs to the command that asked."""
        asked, self.asking = self.asking if time.time() - self.asked_at <= ASK_LIFE else None, None
        if text in MENU or text in OLD_MENU:
            return MENU.get(text) or OLD_MENU[text]
        typed = text.strip(" .!?").capitalize()
        if not asked and typed in ONE_WORD:                   # typed or said, not pressed
            return MENU[typed]
        if not asked or text.startswith("/") or BOT_OFF.fullmatch(text):
            return text
        if NEVER_MIND.fullmatch(text):                       # before anything else: "cancel" alone would take back your last reminder
            return "never mind"
        words = extras.digits(text.strip(" .!?").lower()) if asked in EXACT else re.sub(rf"^(?:please )?{asked}(?: me)? (?=\S)", "", text, flags=re.I) if asked in ("open", "play", "remind", "add") else text
        return f"/{asked} {words}" if self._fits(asked, words) else text

    def answer(self, text: str) -> str:
        if BOT_OFF.fullmatch(text):
            self.stop(for_good=True)
            return "The Telegram bot is off. Turn it on again at the laptop."
        text = self.whole(text)
        own = text.startswith("/")               # a command's own words are no order about memory
        if own:
            name, _, rest = text[1:].partition(" ")
            name, rest = name.split("@")[0].lower(), rest.strip()   # "/todo@my_bot" works too
            if name in ("start", "menu"):
                return "Hello! Pick a button, type / for the commands, or just write to me."
            if name == "off":
                return self.answer("stop the telegram bot")
            if name == "guard":
                import guard
                words = rest.lower().strip(" .!")
                text = {"": "guard my laptop", "off": "stop guarding my laptop", "stop": "stop guarding my laptop", "on": "turn on the guard", "status": "is the guard on"}.get(
                    words, f"guard my laptop for {re.sub(r'^for ', '', words)}{' minutes' if words.isdigit() else ''}")
                if not guard.parse(text):
                    return "After /guard you can write a time, on, off or status."
            elif name in SAY:
                text = SAY[name]
            elif name in ASK:
                if not rest or not self._fits(name, rest):
                    self.asking, self.asked_at = name, time.time()
                    return ASK[name][0]
                text = ASK[name][1](rest)
            else:
                return HELP
        if not own and MEMORY.search(text):
            return "Changing what I remember only works at the laptop."
        try:
            before = list(self.reminders.items)
            reply = self.turtle.handle(text)[0] or "Done."
            self._mark_phone(before)
            return reply
        except Exception as error:
            log.error("Telegram request failed: %s", scrub(error))
            return "Sorry, that didn't work."

    def _rights(self):
        saved = settings()
        self.turtle.control, self.turtle.files = saved.get("phone_control") is True, bool(saved.get("phone_files"))

    def _mark_phone(self, before):
        """A reminder set from the phone must also reach the phone: you may not be at the laptop."""
        with self.reminders.lock:
            new = [r for r in self.reminders.items if r not in before and r not in self.reminders.read_later]
            if new:
                for kind, one in self.turtle.made.items if self.turtle.made else ():          # "cancel it" must still find it
                    if kind == "reminder" and one in new:
                        one["phone"] = True
                for item in new:
                    item["phone"] = True
                self.reminders._save()

    def tell(self, words: str, optional=False, lost="", private=False, waits=None):
        """Send you a message (a reminder that came due). Never holds up the caller.
        optional: only if you said "send my reminders to Telegram too". lost: what the laptop shows if it never got through.
        private: from your copied text or screen, so not written in the log."""
        token, saved = load_token(), settings()
        if not (self._stop and token and saved.get("owner")) or (optional and not saved.get("copy_all")):
            return

        def go():
            try:
                self.send(token, saved["owner"], words, waits or PATIENT)       # in a private chat, the chat is you
                write_log(f"turtle: {'(private)' if private else words}")
            except Exception as error:
                log.warning("Telegram: %s", scrub(error)[:200])
                if lost:
                    self.notify("Telegram bot", lost)
        threading.Thread(target=go, daemon=True).start()
