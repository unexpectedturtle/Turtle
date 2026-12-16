# How Turtle works (the simple version)

Think of Turtle as a little team of specialists passing a note along a line.
Each specialist lives in its own Python file.

## 1. The ears that never sleep: `audio.py` + `wake_word.py`

The microphone is always on, but nothing leaves your laptop. Every **80 milliseconds**
`audio.py` grabs a tiny slice of sound and puts it in a queue (a waiting line).

`wake_word.py` takes each slice and asks openWakeWord: *"did that sound like Hey Turtle?"*
openWakeWord turns sound into 96 numbers per slice, looks at the last ~1.3 seconds
(16 slices), and our own small model gives a score from 0 to 1. Two high scores in a
row and Turtle wakes up.

**Where did "Hey Turtle" come from?** Nobody had made that wake word before, so
`train_wake_word.py` made it: Piper (the voice engine) said "Hey Turtle" in about 900
different voices, with fake room echo and background hiss, plus thousands of things
that are *not* "Hey Turtle". A tiny neural network (written in plain numpy, so you
can read every line) learned the difference. Then the script went looking for the
moments it still got wrong and practised on those ("hard negative mining").
Recording your own voice with `python train_wake_word.py --record` makes it even better.

## 2. Listening: `listener.py`

Once awake, Turtle records what you say. **Voice activity detection** (WebRTC VAD)
checks every 20 ms slice: *speech or not speech?* When it has heard speech and then
0.8 seconds of quiet, you're done talking. No button needed.

The recording goes to **faster-whisper**, a speech-to-text model that runs on your
CPU. About half a second later, Turtle has your words as text.

## 3. Thinking: `brain.py` + `tools.py`

First, `tools.quick_reply()` checks for really simple requests ("what time is it",
"open Notion"). Those are answered instantly, with no AI at all.

Everything else goes to a "brain" along with the date, your reminders and the last
few things you talked about (that's Turtle's short-term memory; it forgets after
5 quiet minutes):

1. **Claude**, through `claude -p`. That's Claude Code's "headless" mode: a program
   you can run from Python, which answers one question and exits. It uses your
   Claude subscription, so it doesn't cost anything extra.
2. **Ollama** (a small AI that lives on your laptop) if there's no internet or Claude
   doesn't answer.

Both brains are told to answer in a tiny JSON format:

```json
{"say": "Opening Notion.", "actions": [{"type": "open_app", "name": "notion"}]}
```

`say` is what Turtle speaks. `actions` are jobs for `tools.py`: open an app or
website, set a reminder, or search the web. For a search, Turtle says "Let me check",
asks DuckDuckGo, then asks the brain again *with the search results*, so it can
talk about today's news or weather.

## 4. Speaking: `voice.py`

**Piper** turns the reply into speech, right on your laptop. One thread makes the
audio sentence by sentence while another plays it, so Turtle starts talking before
the whole answer is ready. While playing, it measures how loud each slice is and
sends that number to the orb.

Turtle throws away whatever the microphone heard while it was talking, so it never
answers itself.

## 5. The orb: `ui.py`

A see-through, always-on-top window, drawn by hand with Qt's `QPainter` 60 times a
second: a glowing core, spinning "HUD" rings, tick marks and a wave ring.
Cyan means listening, violet means thinking, and while speaking the core grows and
shrinks with Turtle's voice. When the conversation ends, it fades away.

## 6. Running in the background: `main.py` + `startup.py`

`main.py` starts two threads:

- the **main thread** runs Qt (the window and tray icon). Qt requires this.
- the **assistant thread** does the slow work: listening, thinking, speaking.

They pass messages using Qt **signals**, which are safe to send between threads.

`startup.py` adds Turtle to Windows' per-user startup list, so it launches when you
log in. It starts with `pythonw.exe`, which is Python without a console window.
Since nothing can be printed, everything is written to `data/turtle.log` instead.

## The whole journey of one question

```
"Hey Turtle"  →  wake_word  →  chime, orb appears
"what's the weather in Paris?"  →  listener (VAD + Whisper)  →  text
text  →  brain  →  {"say": "Let me check.", "actions": [web_search "weather Paris"]}
       →  tools.web_search  →  results  →  brain again  →  {"say": "It's 12 degrees and cloudy..."}
reply  →  voice (Piper)  →  speakers, while the orb pulses along
5 seconds of quiet  →  orb fades, back to listening for "Hey Turtle"
```

## Ideas for things to try next

- Add an app to `APPS` in `config.py`.
- Change `PIPER_VOICE` to `en_US-ryan-high` or `en_GB-alan-medium`.
- Add a new tool: write a function in `tools.py`, handle it in `run_actions()`, and
  describe it in `SYSTEM_PROMPT` in `brain.py`. Claude will start using it.
