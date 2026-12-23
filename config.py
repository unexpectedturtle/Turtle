"""
config.py - every Turtle setting in one place.

Turtle is 100% free: no API keys, no paid services. Change any value below,
save the file, and restart Turtle.
"""

import os
import shutil
from pathlib import Path

# ---------------------------------------------------------------- folders
VERSION = "0.5.0"          # change it together with the top heading of CHANGELOG.md
PROJECT_DIR = Path(__file__).resolve().parent
MODELS_DIR = PROJECT_DIR / "models"   # downloaded AI models (ignored by git)
# your reminders + the log file (ignored by git). The tests point TURTLE_DATA_DIR somewhere else.
DATA_DIR = Path(os.environ.get("TURTLE_DATA_DIR") or PROJECT_DIR / "data")
MODELS_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

LOG_FILE = DATA_DIR / "turtle.log"
REMINDERS_FILE = DATA_DIR / "reminders.json"

# ---------------------------------------------------------------- audio
SAMPLE_RATE = 16000        # 16,000 samples per second: what speech models expect
FRAME_SAMPLES = 1280       # 80 ms per audio frame (what openWakeWord likes)
MIC_DEVICE = None          # None = Windows' default microphone (or pick one in Settings)
MIC_NAME = ""              # the name of the one you picked

# ---------------------------------------------------------------- the name and the wake word
# To rename your assistant: change NAME, run  python train_wake_word.py  (about 20 minutes), restart,
# then use "Teach ... my voice" in the tray menu so it learns how YOU say the new name.
NAME = os.environ.get("TURTLE_NAME") or "Turtle"
WAKE_MODEL = MODELS_DIR / "openwakeword" / f"hey_{NAME.lower()}.onnx"
# Ways speech recognition might write the name (accents and quick speech included).
_SOUNDS = {"turtle": r"t[eiu]r+t+l|tur?d+le|t[ae]rd+le|tuttle|tottle|turtel|turt|hurtle|myrtle|\btart[ou]\b",
           "shelby": r"\bshel+[bv](y|ie|ey|i)\b|\bshell? ?be+\b|\bchelb(y|ie)\b",
           "sheldon": r"\bshel+[dt][aeo]n\b", "nori": r"\bnor+(i|y|ie|ey|ee)\b", "bubbles": r"\bbub+[le]+s?\b"}
WAKE_SOUNDS = _SOUNDS.get(NAME.lower(), rf"\b{NAME.lower()}\b")
OWW_MELSPEC = MODELS_DIR / "openwakeword" / "melspectrogram.onnx"
OWW_EMBEDDING = MODELS_DIR / "openwakeword" / "embedding_model.onnx"
WAKE_THRESHOLD = 0.9       # 0..1. Higher = fewer false wake-ups, but harder to wake.
HOTKEY = "ctrl+alt+t"      # press this to wake Turtle without speaking

# ---------------------------------------------------------------- listening
WHISPER_MODEL = "small.en"     # for your commands: small.en (hears best, about 1.4 s) / base.en (about 0.5 s)
WAKE_WHISPER_MODEL = "base.en" # for double-checking "Hey Turtle": must be quick
# Words Turtle hears often. Whisper then writes "Notion" instead of "ocean".
WHISPER_WORDS = "Notion, Claude, Spotify, widget, screenshot, to-do list, CV, firewall, Telegram, Pomodoro, snooze, alarm."
WHISPER_DIR = MODELS_DIR / "whisper"
VAD_AGGRESSIVENESS = 2     # 0..3. Higher = stricter about what counts as speech.
SILENCE_TO_STOP = 0.8      # seconds of silence that mean "I'm done talking"
NO_SPEECH_TIMEOUT = 6.0    # give up if you say nothing for this long
MAX_RECORD_SECONDS = 20.0
REST_SECONDS = 2.5         # "Remind me to...": so long Turtle waits for the rest of a sentence that isn't finished
FOLLOW_UP_SECONDS = 8.0    # after answering, listen this long for a follow-up question
ONLY_MY_VOICE = True       # after "Teach Turtle my voice", ignore everyone else's voice
VOICE_MATCH = 0.45         # 0..1: how close a voice must sound to yours (higher = stricter)
FOLLOW_UPS_NEED_NAME = True  # until Turtle knows your voice, follow-ups must include "Turtle" too
                            # (once it knows your voice, the voice check does this job instead)
GREET_ON_WAKE = True       # say hello (with your name) every time Turtle wakes up
MAX_FOLLOW_UPS = 6         # at most this many follow-ups per wake-up, then sleep again
VERIFY_WAKE_WORD = True    # double-check each "Hey Turtle" with speech recognition (stops videos waking Turtle)

# ---------------------------------------------------------------- brain
def _find_claude() -> str:
    """Find the Claude Code program (claude.exe)."""
    found = shutil.which("claude")
    if found:
        return found
    # winget installs it here, but a new PATH only shows up after you log out and back in.
    winget = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    for candidate in [winget / "Links" / "claude.exe", *winget.glob("Packages/Anthropic.ClaudeCode*/claude.exe")]:
        if candidate.exists():
            return str(candidate)
    return "claude"


CLAUDE_EXE = _find_claude()
CLAUDE_MODEL = "sonnet"    # "haiku" = fastest, "sonnet" = balanced, "opus" = smartest
CLAUDE_TIMEOUT = 45        # seconds before giving up and using Ollama instead
ONLINE_SECONDS = 10        # the longest wait for the weather, the news, a web search or a song (normally about two)

OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "qwen3:8b"     # free local model (Qwen3 8B); smaller/faster: "llama3.2:3b"
OLLAMA_TIMEOUT = 60
OLLAMA_CONTEXT = 5120      # how much it can read at once (in word pieces); more needs more graphics memory

HISTORY_TURNS = 12         # how many past question/answer pairs Turtle remembers
READ_MESSAGES = False      # "read my messages": the new WhatsApp and other messages in Windows' notification list (see messages.py)
KEEP_TALKS = True          # long-term memory: save every conversation on this laptop (see diary.py)
FORGET_AFTER_MINUTES = 20  # start a fresh conversation after this much quiet

# ---------------------------------------------------------------- voice
PIPER_DIR = MODELS_DIR / "piper"
PIPER_VOICE = "en_GB-butler-kokoro"  # the natural voices are listed in natural_voice.py; also "en_GB-alan-medium" and others
BACKUP_VOICE = "en_GB-alan-medium"   # used if the natural voice can't be loaded
SPEAKING_VOLUME = 1.0               # 0.1 (quiet) .. 1.0 (full)
VOICE_EXPRESSION = 0.5              # 0 = flat and calm, 0.5 = natural, 1 = very lively
SPEAKING_RATE = 1.0                 # below 1 = faster, above 1 = slower

# ---------------------------------------------------------------- apps Turtle can open
# "what you say": "what Windows runs". Add your own!
# Turtle can open any app in your Start menu (see apps.py). Add names here to block more:
BLOCKED_APPS = []          # e.g. ["Steam", "Discord"]
BLOCKED_SITES = []         # websites Turtle must never open, e.g. ["tiktok.com"] (also blocks subdomains)

# ---------------------------------------------------------------- the window
USER_NAME = ""             # your name, for "How can I help you, <name>?" (leave empty for no name)

# ---------------------------------------------------------------- background
WEATHER_CITY = ""          # for the weather, e.g. "London" (empty = don't look it up)
INTERRUPT_BY_VOICE = True  # say "Hey Turtle" while Turtle is talking to stop it
MASCOT_WALKS = True        # the mascot takes a stroll now and then
SHOW_MASCOT = True         # the little turtle that lives on your desktop
START_WITH_WINDOWS = True   # Turtle adds itself to Windows startup on first run

# ---------------------------------------------------------------- your saved choices
# Whatever you pick in Turtle's Settings window (data/settings.json) overrides the defaults above.
import settings as _settings  # noqa: E402

_settings.apply_to(globals())
