# Turtle – Architecture Plan

Turtle is a free, Jarvis-style voice assistant for Windows. Say **"Hey Turtle"**, a
glowing orb appears, Turtle listens, thinks, answers out loud, and goes back to sleep.

**Constraint: completely free.** No paid APIs, no API keys. Everything runs locally
except the main brain, which uses the user's existing Claude subscription through
Claude Code's headless mode (`claude -p`).

## The loop

```
          ┌───────────────┐  "Hey Turtle"   ┌────────────────┐   you stop talking   ┌──────────────────┐
 SLEEP ──▶│  wake_word    │ ──────────────▶ │   listener     │ ───────────────────▶ │      brain       │
   ▲      │ openWakeWord  │  or Ctrl+Alt+T  │ WebRTC VAD +   │        text          │ claude -p        │
   │      │ (custom model)│                 │ faster-whisper │                      │ → Ollama fallback│
   │      └───────────────┘                 └────────────────┘                      └────────┬─────────┘
   │                                                                                         │ JSON:
   │                                                                                         │ say + actions
   │      ┌───────────────┐   loudness       ┌────────────────┐     ┌──────────────┐        │
   └──────│  ui (orb)     │ ◀─────────────── │  voice (Piper) │ ◀── │    tools     │ ◀──────┘
   fades  │ PySide6       │                  └────────────────┘     │ time, search,│
          └───────────────┘                                         │ apps, remind │
                                                                    └──────────────┘
```

After answering, Turtle listens for 5 more seconds so you can ask a follow-up.

## Files

| File | Job |
|---|---|
| `config.py` | All settings, as plain Python constants with comments. |
| `compat.py` | Works around Windows Smart App Control blocking two unused libraries (PyAV, scikit-learn). |
| `audio.py` | Opens the mic once; 80 ms frames go into a queue. |
| `wake_word.py` | openWakeWord with our custom `hey_turtle.onnx`; two frames in a row above the threshold = awake. |
| `train_wake_word.py` | Builds `hey_turtle.onnx`: Piper says "Hey Turtle" in ~900 voices + augmentation, a numpy MLP trained on openWakeWord embeddings, hard-negative mining, exported to ONNX. `--record` adds the user's own voice. |
| `listener.py` | WebRTC VAD decides when you start and stop talking; faster-whisper `small.en` int8 transcribes (`base.en` double-checks the wake word). |
| `brain.py` | Builds the prompt (date/time, reminders, short history), asks `claude -p` (no tools, custom system prompt, no session persistence) or Ollama (`format: json`), parses `{"say", "actions"}`, runs a second pass with DuckDuckGo results when the brain asks for `web_search`. |
| `tools.py` | Time/date, DuckDuckGo search, open apps & websites, reminders (JSON file), instant answers that skip the AI. |
| `voice.py` | Kokoro (`natural_voice.py`), or Piper as a backup; synthesis and playback on separate threads; reports loudness. |
| `ui.py` | The orb window (QPainter, 60 fps) and the tray icon/menu. |
| `startup.py` | Per-user `HKCU\…\Run` entry using `pythonw.exe` (no console). |
| `main.py` | Qt on the main thread, the assistant on a worker thread, Qt signals between them. `--text` mode for typing. |
| `setup_models.py` / `check_setup.py` | One-time downloads; health check. |
| `tests/` | Tests that need no microphone: basics, listener (Piper → VAD → Whisper), wake word streaming. |

## Key decisions

- **Python 3.13**: every package has Windows wheels (3.15 lacks onnxruntime).
- **Brain order**: claude -p first when online; on failure, Ollama for the next 2 minutes, then Claude is tried again. Claude Code's coding prompt and tools are switched off (`--system-prompt`, `--tools ""`) so it's a fast, plain chat model.
- **Tool calling via JSON** works the same for both brains, so switching between them is seamless.
- **Memory**: the last 12 exchanges of the current chat (a new one starts after 20 quiet minutes), plus every older talk in SQLite (`diary.py`), found by words or by day.
- **Wake word**: no pre-made "Hey Turtle" exists, so we train one from synthetic Piper speech (the same approach openWakeWord's own training uses), and add the user's recordings for accuracy.
- **Privacy**: audio leaves the laptop only when the owner asks for a recording from the phone. Only the text of your question goes to Claude, and a picture of one window when you ask what is on it.
- **Background**: `pythonw.exe` with logs in `data/turtle.log`; a lock file allows only one Turtle at a time.

## Stages

1. Setup: venv, packages, models (`setup_models.py`, `check_setup.py`)
2. Wake word (`train_wake_word.py`, `python wake_word.py`)
3. Speech-to-text (`python listener.py`)
4. Brain (`python brain.py`, or `python main.py --text`)
5. Voice (`python voice.py "hello"`)
6. Orb (`python ui.py`)
7. Tools (`python tools.py`)
8. Background, tray and startup (`python main.py`, `start_turtle.cmd`)
9. README + HOW_TURTLE_WORKS
