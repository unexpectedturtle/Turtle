"""
check_setup.py - checks that everything Turtle needs is in place.

Run:  python check_setup.py
"""

import importlib
import sys

problems = 0


def good(msg):
    print(f"  [OK]   {msg}")


def bad(msg):
    global problems
    problems += 1
    print(f"  [FIX]  {msg}")


def note(msg):
    print(f"  [--]   {msg}")


print("\nTurtle setup check\n")

# Python and the virtual environment.
v = sys.version_info
if (3, 12) <= (v.major, v.minor) <= (3, 14):
    good(f"Python {v.major}.{v.minor}")
else:
    bad(f"Python {v.major}.{v.minor}: Turtle needs Python 3.12-3.14")
if sys.prefix != sys.base_prefix:
    good("Running inside the virtual environment")
else:
    bad("Not in the virtual environment: run  .venv\\Scripts\\Activate.ps1  first")

# Packages.
import compat  # noqa: E402,F401
missing = []
for module in ["numpy", "sounddevice", "webrtcvad", "faster_whisper", "openwakeword", "piper_tts", "kokoro_onnx",
               "ddgs", "requests", "PySide6", "keyboard"]:
    try:
        importlib.import_module(module)
    except ImportError:
        missing.append(module)
if missing:
    bad(f"Missing packages {missing}: run  pip install -r requirements.txt")
else:
    good("All packages installed")

import config  # noqa: E402

# Models.
from voice import installed_voices  # noqa: E402
good(f"Voice {config.PIPER_VOICE}") if config.PIPER_VOICE in installed_voices() else bad("Voice missing: run  python setup_models.py")
if config.OWW_MELSPEC.exists() and config.OWW_EMBEDDING.exists():
    good("openWakeWord feature models")
else:
    bad("openWakeWord models missing: run  python setup_models.py")
if config.WAKE_MODEL.exists():
    good("'Hey Turtle' wake word trained")
else:
    bad("Wake word not trained: run  python train_wake_word.py")
if all(any(config.WHISPER_DIR.glob(f"**/*{name}*/**/model.bin")) for name in (config.WHISPER_MODEL, config.WAKE_WHISPER_MODEL)):
    good(f"Whisper {config.WHISPER_MODEL}")
else:
    bad("Whisper model missing: run  python setup_models.py")

# Microphone.
try:
    import sounddevice as sd
    device = sd.query_devices(kind="input")
    good(f"Microphone: {device['name']}")
except Exception as error:
    bad(f"No microphone found ({error})")

# Brains.
import requests  # noqa: E402
try:
    tags = requests.get(f"{config.OLLAMA_URL}/api/tags", timeout=3).json()
    names = [m["name"] for m in tags.get("models", [])]
    if config.OLLAMA_MODEL in names:
        good(f"Ollama offline brain ({config.OLLAMA_MODEL})")
    else:
        bad(f"Ollama is running but {config.OLLAMA_MODEL} is missing: run  ollama pull {config.OLLAMA_MODEL}")
except requests.RequestException:
    bad("Ollama isn't running: start Ollama from the Start menu (install from ollama.com)")

import brain  # noqa: E402
status = brain.claude_status()
if status == "ok":
    good("Claude Code (claude -p) is logged in")
else:
    note(f"Claude Code: {status}")
    note("  -> open a terminal, run  claude  and log in with your Claude account.")
    note("     Until then Turtle uses the offline Ollama brain.")

print()
print("All good! Start Turtle with:  python main.py" if problems == 0 else
      f"{problems} thing(s) to fix above, then run this again.")
print()
