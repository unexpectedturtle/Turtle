"""
telegram_bot.py - write to Turtle from your phone, and get the answer on Telegram.

  * You make the bot with Telegram's @BotFather and type its token into Turtle's own window.
    Windows keeps the token (Credential Manager): it is never in a file, the code or the log.
  * A one-time code links YOUR account. Everyone else is ignored.
  * From far away only safe jobs work: questions, to-do list, calendar, reminders, notes,
    the weather and how the laptop is doing. Nothing opens, types, reads the screen or changes settings.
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
import store
import tools

log = logging.getLogger("turtle.telegram")

API = "https://api.telegram.org"
TOKEN = re.compile(r"\d{5,15}:[A-Za-z0-9_-]{30,60}")
TARGET = "Turtle/TelegramBot"            # the name in Windows' Credential Manager
OLD = 10 * 60                            # seconds: a message older than this is not carried out
CODE_LIFE, CODE_TRIES = 10 * 60, 5
NOT_FROM_HERE = "I can't do that from Telegram."
# Forgetting and renaming happen while a sentence is being read, so they are stopped before that.
MEMORY = re.compile(r"^(?:please )?(?:(?:can|could) you )?(?:forget|call me|my name is|my name's|i am called|i'm called|"
                    r"remember(?! to\b)|delete (?:my|your) memory)\b", re.I)


# The buttons under the chat: what is shown, and the sentence it says for you.
MENU = {"My to-do list": "what's on my to-do list", "My reminders": "what are my reminders",
        "My calendar": "what's on my calendar today", "Morning briefing": "give me my briefing",
        "Laptop status": "how is my laptop doing", "Battery": "battery", "Focus time": "how long did i focus this week",
        "Disk space": "what is filling my disk", "Security news": "cybersecurity news"}
# Buttons that need one more message from you: (what to ask, how your words become the request).
ASK = {"Add a task": ("What should I add to your to-do list?", lambda words: f"add {words} to my to-do list"),
       "Remind me": ("What, and when? For example: call mom at 5 pm",
                     lambda words: "remind me " + (words if re.match(r"(to|at|in|on|tomorrow|every)\b", words, re.I)
                                                   else f"to {words}"))}
# The "/" commands: a button's name, or what the words after the command turn into.
SHORT = {"today": "Morning briefing", "todo": "My to-do list", "reminders": "My reminders", "calendar": "My calendar",
         "status": "Laptop status", "battery": "Battery", "focus": "Focus time", "disk": "Disk space", "news": "Security news", "add": "Add a task", "remind": "Remind me"}
# Laptop controls: "/volume 30" says "set the volume to 30" for you. (command: sentence, what to write when the number is missing)
LAPTOP = {"volume": ("set the volume to {}", "Write it like this: /volume 30"),
          "brightness": ("set the screen brightness to {}", "Write it like this: /brightness 60"),
          "mode": ("{} mode", "Write it like this: /mode turbo (or silent, balanced, performance)"),
          "keys": ("keyboard light {}", "Write it like this: /keys off, /keys 50, /keys red or /keys rainbow"),
          "louder": ("volume up", None), "quieter": ("volume down", None), "previous": ("previous song", None),
          "mute": ("mute", None), "lock": ("lock the laptop", None), "screenshot": ("take a screenshot", None),
          "pause": ("pause the music", None), "next": ("next song", None)}
COMMANDS = [("today", "Morning briefing"), ("todo", "My to-do list"), ("add", "Add a task: /add buy milk"),
            ("done", "Finish a task: /done buy milk"),
            ("remind", "Remind me: /remind call mom at 5 pm"), ("reminders", "My reminders"), ("calendar", "Today's calendar"),
            ("note", "Save a note: /note buy a cable"), ("notes", "Read my notes"), ("status", "How is my laptop"),
            ("battery", "Battery level"), ("focus", "Focus time this week"), ("disk", "What fills the disk"), ("news", "Three security headlines"),
            ("volume", "Sound: /volume 30"), ("louder", "Sound a bit louder"), ("quieter", "Sound a bit quieter"), ("brightness", "Screen: /brightness 60"), ("mode", "Laptop mode: /mode turbo"),
            ("keys", "Keyboard light: /keys 50"), ("mute", "Mute or unmute"), ("lock", "Lock the laptop"),
            ("screenshot", "Take a screenshot"), ("pause", "Pause the music"), ("next", "Next song"), ("previous", "Previous song"), ("help", "What I can do"), ("off", "Switch the bot off")]
HELP = "\n".join(f"/{name} - {what}" for name, what in COMMANDS) + "\n\nOr just write to me."
LABELS = [*MENU, *ASK]
KEYBOARD = {"keyboard": [[{"text": label} for label in LABELS[i:i + 2]] for i in range(0, len(LABELS), 2)],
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


def change(**values):
    store.write_json(config.DATA_DIR / "telegram.json", {**settings(), **values})


def write_log(line: str):
    with open(config.DATA_DIR / "telegram_log.txt", "a", encoding="utf-8") as file:
        file.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  {scrub(' '.join(line.split()))[:600]}\n")


# ------------------------------------------------------------------ the bot
class Bot:
    def __init__(self, reminders, notify=lambda title, words: None):
        self.reminders = reminders
        self.notify = notify
        self.turtle = brain.Brain(reminders)
        self.turtle.remote = True            # its own brain: nothing is shared with what you say at the laptop
        self._stop = None
        self.asking = None                   # the button that is waiting for your words
        self.strangers, self.told_offline = set(), 0.0
        self.code = None                     # (the code, when it was made, tries left)
        self.contact_code = None             # (code, made, tries left, name): someone you are adding as a contact
        self.sent_times = []                 # when messages to contacts went out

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
        change(owner=None)
        return code

    def call(self, token, method, **values):
        answer = requests.post(f"{API}/bot{token}/{method}", json=values, timeout=values.get("timeout", 0) + 15)
        data = answer.json()
        if not data.get("ok"):
            raise RuntimeError(f"{data.get('error_code', answer.status_code)} {data.get('description', '')}")
        return data["result"]

    def send(self, token, chat, words):
        for start in range(0, len(words), 4000):             # Telegram takes at most 4096 letters at once
            self.call(token, "sendMessage", chat_id=chat, text=words[start:start + 4000], reply_markup=KEYBOARD)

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

    def message_me(self, words: str) -> str:
        """"Send me a message and say ...": the words, written, on your own phone."""
        saved = settings()
        if not (self._stop and load_token() and saved.get("owner")):
            return "The Telegram bot is not on, so I can't reach your phone."
        self.tell(words.strip()[:500])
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
                self.deliver_voice(token, saved["owner"], samples, rate)
                write_log("turtle: (voice message)")
            except Exception as error:
                log.warning("Telegram voice message: %s", scrub(error)[:200])
        threading.Thread(target=go, daemon=True).start()
        return "Okay, I'm sending a voice message to your phone."

    def _loop(self, token, stop):
        offset, wait = 0, 2
        try:
            me = self.call(token, "getMe")
            change(username=me.get("username", "") if isinstance(me, dict) else "")
        except Exception as error:
            log.warning("Telegram name: %s", scrub(error)[:200])
        try:                                                 # the "/" menu next to the writing box
            self.call(token, "setMyCommands", commands=[{"command": n, "description": d} for n, d in COMMANDS])
        except Exception as error:
            log.warning("Telegram menu: %s", scrub(error)[:200])
        while not stop.is_set():
            try:
                updates = self.call(token, "getUpdates", offset=offset, timeout=25, allowed_updates=["message"])
                wait = 2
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
        text = text.strip()[:500] if isinstance(text, str) else ""
        if chat.get("type") != "private" or sender.get("is_bot"):
            return
        who, owner = sender.get("id"), settings().get("owner")
        if type(who) is not int:                             # a real Telegram id is always a whole number
            return
        if owner is None:
            return self._link(token, who, chat.get("id"), text) if text else None
        if who != owner:
            if self._contact(token, who, chat.get("id"), text):
                return
            if who not in self.strangers and len(self.strangers) < 100:     # once each: the log can't be flooded
                self.strangers.add(who)
                write_log(f"ignored a message from someone else (id {who})")
            return
        sent_at = message.get("date")
        if time.time() - (sent_at if isinstance(sent_at, (int, float)) and not isinstance(sent_at, bool) else 0) > OLD:
            write_log(f"too old, not done: {text}")
            if time.time() - self.told_offline < OLD:
                return
            self.told_offline = time.time()
            return self.send(token, chat["id"], "I was offline when you sent that. Please send it again.")
        if not text:
            return self.send(token, chat["id"], "I can only read written messages.")
        write_log(f"you: {text}")
        reply = self.answer(text)
        write_log(f"turtle: {reply}")
        self.send(token, chat["id"], reply)

    def _link(self, token, who, chat, text):
        if not self.code or time.time() - self.code[1] > CODE_LIFE:
            return
        code, made, tries = self.code
        if secrets.compare_digest(text.removeprefix("/start").strip().encode(), code.encode()):
            self.code = None
            change(owner=who)
            write_log(f"linked to your account (id {who})")
            self.notify("Telegram bot", "Your phone is linked.")
            self.send(token, chat, "Linked. Ask me anything, or tell me to add a task or a reminder.")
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
        words = words.strip()[:500]
        if not words:
            return "What should I say?"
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

    def answer(self, text: str) -> str:
        if re.fullmatch(r"(?:please )?(?:stop|turn off|switch off)(?: the)? telegram(?: bot)?[.!]?", text, re.I):
            self.stop(for_good=True)
            return "The Telegram bot is off. Turn it on again at the laptop."
        asked, self.asking = self.asking, None
        own = bool(asked)                        # your own words for a button: not a command about memory
        if text.startswith("/"):
            name, _, rest = text[1:].partition(" ")
            name, rest = name.split("@")[0].lower(), rest.strip()   # "/todo@my_bot" works too
            if name in ("start", "menu"):
                return "Hello! Pick a button, type / for the commands, or just write to me."
            if name == "off":
                return self.answer("stop the telegram bot")
            if name == "notes":
                text, asked = "read my notes", None
            elif name == "done":
                if not rest:
                    return "Write it like this: /done call the bank"
                text, own, asked = f"mark {rest} as done", True, None
            elif name == "note":
                if not rest:
                    return "Write it like this: /note buy a cable"
                text, own, asked = f"take a note {rest}", True, None
            elif name in LAPTOP:
                sentence, usage = LAPTOP[name]
                if usage and not re.fullmatch(r"[A-Za-z0-9 %.]{1,25}", rest or ""):
                    return usage
                text, own, asked = sentence.format(rest), True, None
            elif name in SHORT:
                label = SHORT[name]
                if label in ASK and rest:
                    text, own, asked = ASK[label][1](rest), True, None
                else:
                    text, asked = label, None
            else:
                return HELP
        if text in ASK:
            self.asking = text
            return ASK[text][0]
        if text in MENU:
            text = MENU[text]
        elif asked:
            text = ASK[asked][1](text)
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

    def _mark_phone(self, before):
        """A reminder set from the phone must also reach the phone: you may not be at the laptop."""
        with self.reminders.lock:
            new = [r for r in self.reminders.items if r not in before]
            if new:
                for item in new:
                    item["phone"] = True
                self.reminders._save()

    def tell(self, words: str, optional=False):
        """Send you a message (a reminder that came due). Never holds up the caller.
        optional: only if you said "send my reminders to Telegram too"."""
        token, saved = load_token(), settings()
        if not (self._stop and token and saved.get("owner")) or (optional and not saved.get("copy_all")):
            return

        def go():
            try:
                self.send(token, saved["owner"], words)        # in a private chat, the chat is you
                write_log(f"turtle: {words}")
            except Exception as error:
                log.warning("Telegram: %s", scrub(error)[:200])
        threading.Thread(target=go, daemon=True).start()
