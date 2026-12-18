# 🐢 Turtle: a free, Jarvis-style voice assistant for Windows

Say **"Hey Turtle"**. A glowing orb fades in, Turtle listens, thinks, and answers out
loud. Then it fades away and waits for you again.

![Turtle's window: a glass sphere with a glowing turtle, orbit rings and voice bars](docs/orb.png)

Quick questions (the time, "open Spotify") get a small window; long answers get the big one (click the sphere to grow it yourself):

![Turtle's small window](docs/orb_small.png)

Say *"Hey Turtle, show me my laptop usage"* for the system dashboard:

![Turtle's system dashboard: processor, graphics card, memory, disk, battery, network](docs/dashboard.png)

Desktop widgets:

![Claude, Notion, clock, system and music widgets](docs/widgets.png)

**100% free.** No API keys and no paid services. Everything runs on your laptop,
except the smart brain, which uses the Claude subscription you already have through
Claude Code.

| | How | Cost |
|---|---|---|
| Wake word | [openWakeWord](https://github.com/dscripka/openWakeWord) with a custom-trained **"Hey Turtle"** model | free, offline |
| Speech-to-text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`base.en`) + WebRTC voice activity detection | free, offline |
| Brain | [Claude Code](https://claude.com/claude-code) headless mode (`claude -p`) | your Claude subscription |
| Offline brain | [Ollama](https://ollama.com) with `llama3.2:3b`, used automatically when offline | free, offline |
| Voice | [Piper](https://github.com/OHF-Voice/piper1-gpl) `en_US-lessac-high` | free, offline |
| Web search | DuckDuckGo via [`ddgs`](https://pypi.org/project/ddgs/) | free, no key |
| Orb + tray | PySide6 (Qt) | free |

## What Turtle can do

- Answer questions and chat, remembering the last few things you said
- **Search the web**: *"Hey Turtle, who won the game last night?"*
- Tell the **time and date**
- **Open apps and websites**: browser, Notion, VS Code, Sticky Notes, Spotify, and anything you add in `config.py`
- **Reminders, alarms and timers**: *"remind me to stretch in 20 minutes"*, *"set an alarm for 9 am"*, *"put a timer for 5 minutes"*. Turtle speaks them and shows a notification (while Turtle is running).
- **Music**: *"play music"* (carries on in Spotify), *"play Believer by Imagine Dragons"* (Spotify), *"play lofi on YouTube"*, *"next song"*, *"pause the music"*, *"louder"*. Songs are found with a free web search, with no Spotify key.
- **Laptop**: *"show me my laptop usage"* (live dashboard), *"volume 40"*, *"brightness 70"*, *"turbo mode"* (ASUS ROG).
- **Desktop widgets**: *"make me a Claude widget"* (mini chat), *"Notion widget"* (page shortcuts), *"clock widget"*, *"system widget"*, *"music widget"*. *"Close all widgets"* removes them.
- **Keyboard lights** (ASUS ROG, experimental): the commands exist, but they don't yet change the lights on every laptop (not on the ROG Strix G16 G614FM).
- **Routines**: *"work mode"*, *"study mode"*, *"relax mode"* do several jobs at once. Add your own in `data/routines.json`.
- **Briefing and weather**: *"good morning"* or *"brief me"*. Say *"my city is London"* to include the weather (from Open-Meteo, free).
- **Stop it mid-sentence**: say *"Hey Turtle"* while it's talking.
- **Everyday jobs**: *"how much battery do I have"*, *"lock my laptop"*, *"take a screenshot"*, *"close Notion"* (the app can still ask you to save).
- **Desktop mascot**: a little turtle that sleeps in the corner. Click to pet it, double-click to talk, drag it anywhere. *"Hide the mascot"* / *"show the mascot"*.
- **Modes** (ASUS ROG): *"game mode"* (turbo), *"silent mode"*, *"balanced mode"*.
- **Settings window**: click the gear on Turtle's window or say *"open your settings"*: your name, Turtle's voice (with a test button), how strict the voice check is, wake sensitivity, how long it waits for follow-ups, the AI models, widgets. Saved in `data/settings.json`.

![Turtle's settings window](docs/settings.png)

- **Only your voice**: after *Teach Turtle my voice* (tray menu), Turtle ignores other people, even when they say "Hey Turtle" (offline voice ID with the free WeSpeaker model).
- **Any app**: *"open Discord"*, *"open Notion"*, *"open Steam"*: anything in your Start menu. System tools (Command Prompt, Registry Editor...) are locked for safety.
- **Chrome**: *"open YouTube"*, *"open a new tab"*, *"go to github.com"*, *"google best pizza near me"*, *"search YouTube for cat videos"*.
- Run quietly in the **background**, start with **Windows**, and give you a **tray icon** to pause it, open settings, or quit

## Install

You need Windows 10 or 11, a microphone, and about 3 GB of disk space.

**1. Install the free programs** (in PowerShell):

```powershell
winget install Python.Python.3.13
winget install Ollama.Ollama
winget install Anthropic.ClaudeCode
```

Use Python **3.12–3.14**. Python 3.15 is too new for some of the AI packages.

**2. Get Turtle and its packages:**

```powershell
git clone https://github.com/<you>/turtle.git
cd turtle
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If `Activate.ps1` is blocked, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

**3. Download the AI models and train "Hey Turtle"** (about 15 minutes, one time):

```powershell
python setup_models.py
```

**4. Log in to Claude Code once** (so `claude -p` can use your subscription):

```powershell
claude
```

Follow the login prompt, then type `/exit`. Turtle still works without this step,
using the offline Ollama brain.

**5. Check that everything's ready:**

```powershell
python check_setup.py
```

## Run

```powershell
python main.py            # with a console window, so you can see the log
.\start_turtle.cmd         # in the background, no window (double-click works too)
python main.py --text      # type instead of talk, good for testing
```

The first time it runs, Turtle adds itself to Windows startup. You can switch that off
in the tray menu, or in Task Manager → Startup apps.

**Ways to wake Turtle:** say "Hey Turtle", press **Ctrl+Alt+T**, or left-click the tray icon.
Press Ctrl+Alt+T while Turtle is talking to interrupt it. Say "thanks" or "bye", or
just stay quiet, and it goes back to sleep.

## Make "Hey Turtle" recognise *your* voice

The wake word is trained on ~900 computer voices. Adding 20 recordings of you makes
it much more reliable:

```powershell
python train_wake_word.py --record
```

Every "Hey Turtle" is double-checked by speech recognition before Turtle wakes, so videos and music can't wake it. Say "turn off", "shut up" or "stop" to send it back to sleep; it also goes back to sleep on its own after 3 follow-up questions. If it still wakes up too often, raise `WAKE_THRESHOLD` in `config.py` (for example to `0.95`).
If it's hard to wake, lower it.

## Settings

Everything is in [`config.py`](config.py), with comments. Common changes:

| Setting | What it does |
|---|---|
| `CLAUDE_MODEL` | `"haiku"` (fastest), `"sonnet"`, or `"opus"` (smartest) |
| `PIPER_VOICE` | `en_US-lessac-high`, `en_US-ryan-high`, `en_GB-alan-medium`, … ([all voices](https://rhasspy.github.io/piper-samples/)) |
| `WHISPER_MODEL` | `tiny.en` (fastest) / `base.en` / `small.en` (most accurate) |
| `APPS` | the apps Turtle can open, and what to run for each |
| `HOTKEY` | the wake-up shortcut |

## Project layout

```
main.py             starts everything; Qt on the main thread, the assistant on a worker thread
audio.py            the microphone (80 ms frames in a queue)
wake_word.py        "Hey Turtle" detection (openWakeWord)
listener.py         voice activity detection + faster-whisper speech-to-text
brain.py            claude -p, with Ollama as the offline fallback; JSON replies; web search loop
tools.py            time, DuckDuckGo search, open apps/websites, reminders, instant answers
media.py            music (Spotify / YouTube), media keys, Chrome, Google and YouTube searches
voice.py            Piper text-to-speech, streamed, with loudness for the orb
ui.py               the animated orb window and the tray icon
startup.py          start-with-Windows on/off (per-user registry Run key)
config.py           all settings
compat.py           workaround for Windows Smart App Control blocking unused libraries
train_wake_word.py  builds the custom "Hey Turtle" model
setup_models.py     downloads all models
check_setup.py      health check
tests/              tests that run without a microphone
```

## Tests (no microphone needed)

```powershell
python tests/test_basics.py        # JSON parsing, instant answers, reminders, text cleanup
python tests/test_listener.py      # Piper speaks -> voice activity detection -> Whisper
python tests/test_wake_stream.py   # 6 minutes of talk from unfamiliar voices with 25 "Hey Turtle"s
python tests/test_end_to_end.py    # a whole conversation through the real assistant loop
```

On the wake word stream test, the synthetic-voice model catches about 85-100% of "Hey
Turtle"s, and wakes up by mistake about 0.2-0.5 times per minute of *nonstop* talking.
Quiet rooms do much better. Recording your own voice (`--record`) improves both numbers.

Want to know how it all fits together? Read [HOW_TURTLE_WORKS.md](HOW_TURTLE_WORKS.md).

## Troubleshooting

- **"DLL load failed … Application Control policy has blocked this file"**: Windows
  Smart App Control is blocking a library. `compat.py` already handles the two known
  ones (PyAV and scikit-learn, which Turtle doesn't need). If a new one shows up,
  please open an issue.
- **Turtle uses the offline brain even though I'm online**: run `claude` in a terminal
  and log in. `python check_setup.py` shows what Claude Code reports.
- **Nothing happens**: right-click the tray icon → *Open log*.

## License

Turtle's own code is yours to license (MIT is a good choice). Note that the `piper-tts`
library it uses is GPL-3.0, so if you share Turtle publicly, GPL-3.0 is the simplest
license to pick. The models have their own licenses: Piper voices (see each voice's
model card), Whisper (MIT), openWakeWord's feature models (Apache 2.0), and Llama 3.2
(Llama 3.2 Community License).
