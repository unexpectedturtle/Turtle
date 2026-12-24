# How Turtle works (the simple version)

Think of Turtle as a little team of specialists passing a note along a line.
Each specialist lives in its own Python file.

## 1. The ears that never sleep: `audio.py` + `wake_word.py`

The microphone is always on, but what it hears never leaves your laptop, unless you ask for it from your own phone (`/sound`, `/video`). Every **80 milliseconds**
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
0.8 seconds of quiet, you're done talking. No button needed. If your sentence clearly isn't finished
("remind me to..."), Turtle listens a little longer for the rest.

The recording goes to **faster-whisper**, a speech-to-text model that runs on your
CPU. There are two of them: a quick one (`base.en`) double-checks "Hey Turtle", and a
better one (`small.en`) writes down your command. It takes about a second and a half.

## 3. Thinking: `brain.py` + `tools.py`

First, `tools.quick_reply()` checks for really simple requests ("what time is it",
"open Notion"). Those are answered instantly, with no AI at all.

Everything else goes to a "brain" along with the date, your reminders and the last
things you talked about (that's Turtle's short-term memory: up to 12 questions and
answers, and a new chat starts after 20 quiet minutes). If an older conversation has the
same words as your question, the best few are sent along too (see *Long-term memory* below):

1. **Claude**, through `claude -p`. That's Claude Code's "headless" mode: a program
   you can run from Python, which answers one question and exits. It uses your
   Claude subscription, so it doesn't cost anything extra.
2. **Ollama** (a small AI that lives on your laptop) if there's no internet or Claude
   doesn't answer.

**What leaves your laptop?** Never the sound of what you say to Turtle. A picture, or a recording,
leaves it only when you ask for something that needs one, or when the guard sees a touch:

- **To Claude**: *"what is this?"* and *"what's on my screen?"* send a picture of one window
  (for *"what is this?"* the one under your mouse), and its title. The picture is not saved. It is not taken when the title
  says that it is a password manager. *"Read my screen"* and *"explain this error"* send only the words.
- **To your own phone**: a screenshot or a photo from the laptop's camera, when you ask for it, and both when the guard
  sees that someone touches the laptop while you are away. Your phone can only ask for them after you said *"let my phone
  control my laptop"* at the laptop (for screenshots *"let my phone get my files"* is enough). They are not saved on the
  laptop, and Claude never gets them. No screenshot is sent while the title of any open window speaks of passwords
  (a minimized window doesn't count).
  The same permission lets your phone ask for a video with sound or only the sound, 1 to 60 seconds. A small red window
  on the laptop's screen says so first and stays until it is over; if Turtle can't show it, nothing is recorded. While the
  laptop is locked nothing is recorded, and locking it ends a recording. These are not saved and never go to an AI either.

**A camera that gets stuck.** A camera can stop answering in the middle of a picture. So `camera.py` reads it in a second
Python process, which Turtle can simply end when it takes too long. The next photo works again. For a video the same
process records the microphone and packs both into an `.mp4` in memory.

**How does the guard know that someone is there?** Windows tells every program *when* a key or the mouse was last touched,
but not which key. Turtle looks at that moment twice a second. It writes down when it presses a key itself (for example
to make the music louder), so it doesn't take its own hand for a stranger's.

**Wrong PINs and USB devices.** Next to the guard, `alerts.py` looks every two seconds. Windows writes every failed PIN
sign-in into a log that any program may read, and says which USB devices are plugged in. Turtle keeps what it saw for 14
days, for the morning report. That report stays out of the log and Turtle's memory of your talks, and Claude is not told
what was in it.

**Your messages** (*"read my messages"*, off until you allow it in Settings) stay on the laptop: Turtle reads
them aloud from Windows' notification list, and Claude never gets them. They go to your own Telegram only if you say
*"send that to my phone"*, or if you ask for them from a phone that may control the laptop.

These leave it as text:

- **To Claude**, when you're logged in and a question needs the AI: your question, the
  recent conversation (with Turtle's answers, so also a to-do list or calendar it just read
  out), up to a few older conversations that match your question (only while long-term memory is on), what you asked it to remember about you, and your upcoming reminders. For
  *"explain this text"*, *"translate this"* or *"read my screen"* also the text you copied
  or the words in that window. With Ollama, all of this stays on your laptop.
- **To DuckDuckGo or YouTube**: the words of a web search or the name of a song.
- **To Open-Meteo**: the name of your city, if you told Turtle, for the weather.
- **To DuckDuckGo** also for *"cybersecurity news"*: only the word "cybersecurity" (or "technology").
- **To the NVD** (the US government's list of software weaknesses): only a program's name and version, during a security check.
- **To the website you check**: an ordinary page request, with a note that says it is Turtle's security check.
- **To Telegram**, only if you set up the bot: what you write to it and what it answers. Telegram can read bot chats. Also the messages you tell Turtle to send to a contact you linked (one person who wrote the bot a code), and your voice messages.

Simple requests answered instantly (the time, reminders, your lists) go nowhere by themselves.

Both brains are told to answer in a tiny JSON format:

```json
{"say": "Opening Notion.", "actions": [{"type": "open_app", "name": "notion"}]}
```

`say` is what Turtle speaks. `actions` are jobs for `tools.py`: open an app or
website, set a reminder, or search the web. For a search, Turtle says "Let me check",
asks DuckDuckGo, then asks the brain again *with the search results*, so it can
talk about today's news or weather.

### Long-term memory: `diary.py` and `memory.py`

Every question and answer is saved in `data/diary.db`, a small SQLite database on your laptop.
Nothing is thrown away when it gets old, and once a day Turtle keeps a spare copy in case the file gets damaged.

An AI can't read years of conversations for every question. So Turtle first picks out the
words that matter ("where did I **park**?"), finds the old talks with those words, and shows the
best few to the AI. For *"what did we talk about yesterday?"* it takes the talks of that day.

- **It looks for words, not meanings.** It knows a few words that belong together ("live" and
  "moved", "car" and "parked"), but not all. If it can't find something, ask with other words.
- **Not saved:** what you let Turtle type, quiz answers, your messages, headlines, what it said about copied text or your screen,
  and what you write from your phone.
- **"Forget that"** removes the last talk. **"Forget everything about me"** removes what Turtle remembers about you and the old talks,
  also the copies of notes and tasks you had deleted. Your notes, tasks, calendar, reminders, voice recordings and the log with your
  phone's messages stay until you delete them.
- You can switch this memory off in Settings ("Remember all our conversations"). Then old talks are not used in answers either.
  Turtle's log is separate: it has its own button there.

## 4. Speaking: `voice.py`

**Kokoro** (or Piper, for the older voices) turns the reply into speech, right on your laptop. One thread makes the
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
Since nothing can be printed, Turtle writes what happens to `data/turtle.log` instead. That can include what you say to it,
but of its answers, your follow-up questions, your reminders and what you let it type, only the length is written. The same goes
for a "Hey Turtle" that it ignores. The words of a web search are written too, also when they came from a follow-up question.

## The whole journey of one question

```
"Hey Turtle"  →  wake_word  →  chime, orb appears
"what's the weather in Paris?"  →  listener (VAD + Whisper)  →  text
text  →  brain  →  {"say": "Let me check.", "actions": [web_search "weather Paris"]}
       →  tools.web_search  →  results  →  brain again  →  {"say": "It's 12 degrees and cloudy..."}
reply  →  voice (Kokoro)  →  speakers, while the orb pulses along
5 seconds of quiet  →  orb fades, back to listening for "Hey Turtle"
```

## Ideas for things to try next

- Add an app to `APPS` in `config.py`.
- Change `PIPER_VOICE` to `en_US-heart-kokoro` or `en_GB-george-kokoro`.
- Add a new tool: write a function in `tools.py`, handle it in `run_actions()`, and
  describe it in `SYSTEM_PROMPT` in `brain.py`. Claude will start using it.
