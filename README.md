# 🐢 Turtle: a free, Jarvis-style voice assistant for Windows

**T.U.R.T.L.E.**: Technological Unified Responsive Thinking Learning Entity.

[![Tests](https://github.com/unexpectedturtle/Turtle/actions/workflows/tests.yml/badge.svg)](https://github.com/unexpectedturtle/Turtle/actions/workflows/tests.yml)

Say **"Hey Turtle"**. A glowing window fades in, Turtle listens, thinks, and answers out
loud. Then it fades away and waits for you again.

![Turtle's window: a glowing turtle shell in a metal ring, with its answer, what it is doing, the clock and the laptop's status](docs/orb.png)

Quick questions (the time, "open Spotify") get a small window; long answers get the big one (click the round emblem to grow it yourself):

![Turtle's small window](docs/orb_small.png)

Say *"Hey Turtle, show me my laptop usage"* for the system dashboard:

![Turtle's dashboard: the laptop on the left, the T.U.R.T.L.E. emblem in the middle, your day on the right](docs/dashboard.png)

Desktop widgets:

![Claude, Notion, clock, system, music and to-do widgets](docs/widgets.png)

**100% free.** No API keys and no paid services. Everything runs on your laptop,
except the smart brain, which uses the Claude subscription you already have through
Claude Code.

| | How | Cost |
|---|---|---|
| Wake word | [openWakeWord](https://github.com/dscripka/openWakeWord) with a custom-trained **"Hey Turtle"** model | free, offline |
| Speech-to-text | [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`small.en` for what you say, `base.en` to double-check the wake word) + WebRTC voice activity detection | free, offline |
| Brain | [Claude Code](https://claude.com/claude-code) headless mode (`claude -p`) | your Claude subscription |
| Offline brain | [Ollama](https://ollama.com) with `qwen3:8b`, used automatically when you're offline or not logged in to Claude | free, offline |
| Voice | [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) (natural voices), [Piper](https://github.com/OHF-Voice/piper1-gpl) as a backup | free, offline |
| Web search | DuckDuckGo via [`ddgs`](https://pypi.org/project/ddgs/) | free, no key |
| Orb + tray | PySide6 (Qt) | free |

**Contents:** [What it can do](#what-turtle-can-do) · [Requirements](#requirements) · [Install](#install) · [Check the installation](#check-the-installation) · [Run](#run) · [Configure](#settings) · [Architecture](#architecture) · [Security](#security-and-permissions) · [Development and tests](#development-and-tests) · [Versions](#versions) · [Contributing](#contributing) · [Disclaimer](#disclaimer) · [License](#license)

## What Turtle can do

- Answer questions and chat, and follow the conversation
- **Long-term memory:** it keeps your conversations for good, also after a restart: *"where did I park?"*, *"what did we talk about yesterday?"*. *"Forget that"* removes the last talk, *"forget where I live"* one fact and the talks about it, *"forget our conversations"* all old talks, and *"forget everything about me"* all it knows about you. Your notes, tasks, calendar, reminders, voice recordings and the log with your phone's messages stay until you delete them; copies of notes and tasks you had already deleted go too
- **Search the web**: *"Hey Turtle, who won the game last night?"*
- Tell the **time and date**
- **Open apps and websites**: browser, Notion, VS Code, Sticky Notes, Spotify, and anything you add in `config.py`
- **Reminders, alarms and timers**: *"remind me to stretch in 20 minutes"*, *"set an alarm for 9 am"*, *"wake me up at 7 on weekdays"*, *"remind me on December 25 at 5 to call mom"*, *"put a timer for 5 minutes"*, *"move my alarm to 8"*. *"Cancel my reminders"* leaves your alarms and timers alone. Turtle speaks them and shows a notification (while Turtle is running).
- **Music**: *"play music"* (carries on in Spotify), *"play Believer by Imagine Dragons"* (Spotify), *"play lofi on YouTube"*, *"next song"*, *"pause the music"*, *"louder"*. Songs are found with a free web search, with no Spotify key.
- **Laptop**: *"show me my laptop usage"* (live dashboard), *"volume 40"*, *"brightness 70"*, *"turbo mode"* (ASUS ROG).
- **Desktop widgets**: *"make me a Claude widget"* (mini chat), *"Notion widget"* (page shortcuts), *"clock widget"*, *"system widget"*, *"music widget"*. *"Close all widgets"* removes them.
- **Keyboard lights** (ASUS ROG, experimental): colours work on the ROG Strix G16 G614FM; effects and other models aren't confirmed.
- **Dictation**: click where you want the words, then *"type see you at five"*. It never presses Enter and won't type into a terminal. What you let it type may be a password, so it is kept out of the log, the long-term memory and the AI's memory of your chat.
- **Voice**: *"talk slower"*, *"talk louder"*, *"use Emma's voice"*, *"use Jarvis voice"*. Natural voices: butler, George, Fable, Emma, Michael, Fenrir, Heart, Bella.
- **To-do list**: *"add milk to my list"*, *"what's on my list"*, *"I finished the homework"*, *"make me a to-do widget"*.
- **Calendar**: *"add dentist on Friday at 3 pm"*, *"what do I have tomorrow"*, *"move the dentist to Monday"*, *"cancel the dentist"*. It tells you 15 minutes before. The calendar lives on this laptop only; it isn't connected to Google or Outlook.
- **Read to me**: copy some text, then *"read this"*, *"summarise this"*, *"explain this text"* or *"translate this into Spanish"*. Text that a password manager marks as secret is refused.
- **Find my files**: *"find my CV"*, *"open my downloads"*, *"open my newest download"*. Documents, pictures, music and videos open; programs and scripts are only shown in their folder.
- **Screen helper**: *"read my screen"*, *"explain this error"*. It reads the window in front with the text recognition built into Windows, and deletes the picture straight away.
- **What is this?**: point your mouse at something, a car wheel or a gadget in a photo, and ask *"what is this?"* or *"what part is this?"*. *"What's on my screen?"* describes the whole window. For these two, a picture of that one window goes to Claude; it needs the internet.
- **Your messages** (off until you allow it in Settings): *"do I have new messages?"*, *"read my WhatsApp messages"*, *"what did Anna write to me?"*. It reads aloud what Windows still shows in its notification list: new messages from WhatsApp, Telegram, Discord and similar apps that you haven't opened yet. No AI sees them, and it can't answer them.
- **Translator**: *"how do you say good morning in Spanish"*. The offline AI is good at the big European languages and weak at others (it tells you when it isn't sure).
- **Study quiz**: *"quiz me on computer networking"*: 5 questions, say *"skip"* or *"stop the quiz"*. It works best after you've taught Turtle your voice, so it doesn't take someone else's talk as your answer.
- **Notes**: *"take a note: buy a USB stick"*, *"read my notes"*, *"delete my last note"*.
- **Sums and units**: *"what is 15 percent of 80"*, *"12 times 7"*, *"10 miles to kilometers"*, *"70 fahrenheit in celsius"*.
- **Pomodoro**: *"start pomodoro"* (25 minutes of focus, 5 minute breaks, a 15 minute break after round 4), *"how long is left"*, *"stop the pomodoro"*.
- **Focus timer**: *"start a focus session"* (25 minutes), *"start a 50 minute focus session"*, *"how long is left"*, *"stop the focus session"*.
- **Also**: *"say that again"*, *"flip a coin"*, *"roll a dice"*, *"tell me a joke"*, *"what can you do"*, and a warning when the battery gets low.
- **Screenshots**: *"take a screenshot"*, *"open that screenshot"*, *"close all windows"* (minimises them), *"close the window"* (closes Turtle's own panels).
- **Routines**: *"work mode"*, *"study mode"*, *"relax mode"* do several jobs at once. Add your own in `data/routines.json`. Time one with *"start study mode every day at 7 pm"* and stop it with *"stop the timed study mode"* (Turtle must be running; if it's more than 30 minutes late, it waits for tomorrow).
- **Briefing and weather**: *"good morning"* or *"brief me"*. Say *"my city is London"* to include the weather (from Open-Meteo, free).
- **Stop it mid-sentence**: say *"Hey Turtle"* while it's talking.
- **Everyday jobs**: *"how much battery do I have"*, *"lock my laptop"*, *"take a screenshot"*, *"close Notion"* (the app can still ask you to save).
- **Desktop mascot**: a little robot turtle that turns its head to your mouse, strolls along the screen, wears a nightcap at night and counts down to your next reminder. Click to pet it, double-click to talk, drag it anywhere, right-click for actions. It pulls into its shell to sleep and comes out when it wakes. It celebrates when you finish a to-do, waves when you come back to the laptop and nods along to Spotify. *"Dance"*, *"spin"*, *"wave"*, *"swim"*, *"stretch"*, *"eat your lettuce"*, *"stay there"*, *"walk around"*, *"hide the mascot"*.

  ![The mascot](docs/mascot.png)
- **Modes** (ASUS ROG): *"game mode"* (turbo), *"silent mode"*, *"balanced mode"*.
- **Settings window**: click the gear on Turtle's window or say *"open your settings"*: your name, Turtle's voice (with a test button), how strict the voice check is, wake sensitivity, how long it waits for follow-ups, the AI models, widgets. Saved in `data/settings.json`. *"Reset to defaults"* keeps your blocked apps and websites, and your choice for "Remember all our conversations".

![Turtle's settings window](docs/settings.png)

- **Only your voice**: after *Teach Turtle my voice* (tray menu), Turtle ignores other people, even when they say "Hey Turtle" (offline voice ID with the free WeSpeaker model). If it can't check your voice (a missing file, or Windows blocks it), it says so and does only small things.
- **Any app**: *"open Discord"*, *"open Notion"*, *"open Steam"*: anything in your Start menu. System tools (Command Prompt, Registry Editor...) are locked for safety.
  For sites that also have an app, such as WhatsApp, Turtle opens the app if you installed it, otherwise the website (*"open WhatsApp Web"* is always the website).
- **Chrome**: *"open YouTube"*, *"open a new tab"*, *"go to github.com"*, *"google best pizza near me"*, *"search YouTube for cat videos"*.
- Run quietly in the **background**, start with **Windows**, and give you a **tray icon** to pause it, open settings, or quit

## Security checks

Turtle only **looks**. It never attacks, logs in, guesses passwords or changes settings.

**Your website** (only one you own, or have written permission to check): *"check the security of example dot com"*.
Turtle first asks whether you have permission, and keeps a record of your answer. Then it loads the front page over
HTTPS and HTTP, slowly, and reports redirects, the certificate and TLS version, HSTS, Content-Security-Policy,
clickjacking protection, X-Content-Type-Options, Referrer-Policy, cookie flags, and what the site seems to be built with.
Versions are looked up in the free [NVD](https://nvd.nist.gov) database. Those are only *candidates*: a version number
alone doesn't prove a weakness.

**Your laptop and home network**

- *"is my laptop safe?"*: firewall, antivirus, updates, programs that start with Windows
- *"check my laptop for vulnerabilities"*: installed programs, open ports, candidates from NVD (only a program's name and version are sent)
- *"check the Wi-Fi networks near me"*: names, signal and protection (Windows may ask you to turn Location on)
- *"what devices are on my network?"*: asks first, and only on a network Windows marks as private

**Security tutor**: *"teach me about phishing"*, *"what is SQL injection?"*, *"what security topics can you teach me?"*: 15 short
lessons that are written in `tutor.py`, so they work offline and are the same every time.

**Practice lab** (learn how attacks work, safely): *"start the practice lab"* opens a deliberately weak website that runs
only on this laptop (`127.0.0.1`, and it refuses any other address). Five tasks: a secret header, a file nobody meant to
show, script injection, SQL injection and a default password. Say *"give me a hint"*, *"the flag is ..."*, *"explain the fix"*
or *"stop the practice lab"*. The lab holds no real data, can't reach your files, and Turtle's AI and phone can't start it.

The full report opens in a window and is saved in `data/reports/` as text and as JSON with a `schema_version`.

This product uses data from the NVD API but is not endorsed or certified by the NVD.

## Telegram bot

Write to Turtle from your phone when you're not at home. Free.

1. In Telegram, open **@BotFather**, send `/newbot`, and pick a name. It gives you a token.
2. On the laptop say *"set up the Telegram bot"* (or use the tray menu). Paste the token there. Windows keeps it;
   it is never in a file, the code or GitHub.
3. Send the 6-digit code from that window to your bot. From then on it answers only your account.

From your phone: questions, to-do list, calendar, reminders, notes, weather, battery and how the laptop is doing.
From the phone you can also change the laptop's sound, screen brightness, mode, keyboard light, mute, lock it, take a screenshot (*"take a screenshot"* saves it on the laptop and sends nothing) and control the music
(`/volume 30`, `/brightness 60`, `/mode turbo`, `/keys red`, `/mute`, `/lock`, `/pause`, `/next`, or just write it).
Unless you allow more, that is all it can do.
You can also send **voice messages** instead of typing (up to a minute; the laptop turns them into words).
**Files and pictures of the screen**: first say *"let my phone get my files"* at the laptop. Then `/file my CV` or `/screenshot`
(or *"send me a screenshot"*) work from the phone. Only documents, pictures, music and videos from your own folders are sent,
never programs or anything named like a password or key, and nothing over 49 MB. No picture of the screen is taken while the title of any open window
says that it may show passwords (a minimized window doesn't count). *"Stop letting my phone get my files"* locks it again.

**Control the whole laptop from your phone**: say *"let my phone control my laptop"* at the laptop, once (or tick it in the Telegram window). Then
*"open WhatsApp"*, *"play Despacito"*, *"close Discord"*, *"click Play"*, *"type hello"*, *"open Spotify, take a screenshot and send it to me"* work from the phone too,
and so do `/open spotify`, `/play` and a song, and **`/photo`** or *"take a photo with my camera and send it to me"* (one photo; the camera's light goes on).
**`/video`** or *"film a 10 second video with my camera and send me"* sends a video with sound, and **`/sound`** or *"record the sound for half a minute"* only the
sound, as a voice message. Both take from 1 to 60 seconds (5 and 10 when you don't say). While your phone films or records, and for a photo you ask for, a small red window
stays on top of the laptop's screen, also in "do not disturb". If Turtle can't show it, no video or sound is recorded. None is recorded while the laptop is
locked, and locking it ends a recording, which is then not sent, because nobody could see the window. One recording runs
at a time, and `/off` or switching the permission off ends it without sending anything. Nothing is saved on the laptop.
This permission includes the camera **and the microphone**: if you gave it before, it now covers sound too.
It also switches files and screenshots on, and lets your phone ask for your new messages (if you allowed reading them in Settings). *"Stop letting my phone control my laptop"* ends it, and a newly linked phone starts without it.
What the phone can never do: delete files, notes, tasks, events or what Turtle remembers (one reminder, alarm or timer can be cancelled, not all at once), open system
tools such as the Command Prompt, open files that look like passwords, press buttons that delete, send, buy, subscribe, book, sell or turn something off, press anything in Explorer or the Start menu,
write to other people, run security checks, or change the bot's own switches. The AI never clicks, types, takes a photo or records on its own idea. When the laptop is locked, apps start behind
the sign-in screen, there is no picture of the screen, and Turtle can't unlock it.

### The guard

Once your phone is linked, Turtle looks after the laptop while you are away.

- **By itself:** when nobody has touched the laptop for 30 minutes, the next touch of the mouse or the keys counts as someone else's.
- **At once:** *"guard my laptop"*, *"guard my laptop for 2 hours"* or *"I'm going away, look after my laptop"*, at the laptop or on the phone (`/guard`, `/guard 2 hours`).
  It starts when nobody has touched the laptop for ten seconds, and after a minute at the latest.

When someone touches it, you get a message, a picture of the screen and a photo from the camera on your phone, and then the laptop is locked. The photo needs
*"let my phone control my laptop"*, and the picture of the screen at least *"let my phone get my files"*; without them you get only the message and the lock.
They are not saved on the laptop. The picture of the screen is left out while a window that may show passwords is open. Without internet Turtle keeps
trying for an hour; if you switch the Telegram bot off, pictures that still wait are not sent.

- Turtle can't know who it is: **if you come back yourself after 30 minutes, it does the same to you.** Sign in and go on. *"Set the guard to 60 minutes"* changes the time
  (up to 4 hours), *"turn off the guard"* switches it off, *"turn on the guard"* on. A film or a game in full screen doesn't count as being away.
- *"I'm back"* or *"stop guarding"* ends "guard my laptop", and so does signing in. Once it is on, or while the laptop is locked, nobody can switch it off, shorten it
  or stop the Telegram bot by voice, unless you taught Turtle your voice ("Only your voice"); from your phone it always works.
- While the laptop is locked, or after "guard my laptop" already before it locks, and Turtle doesn't know your voice, it only does small things: the time, the weather, a timer, the music and the volume. It reads nothing of yours aloud.
- It works only while the laptop is on and awake, Turtle is running and there is internet. The lock doesn't need internet.
- Everyone who uses Turtle links their own bot, so your guard only ever writes to you.

### Alerts and the morning report

All of these are on, and each can be switched off.

- **Wrong PIN or password:** three wrong tries within 5 minutes send one message to your phone, and while it goes on at most one more every 15 minutes. A single one is only written down. Turtle reads the times of failed PIN sign-ins from Windows' own log, never the user name in it. It also watches the count of wrong passwords of your account; it is not proven that Windows moves that count on every laptop.
- **USB:** a message when you plug in something that was never there before. While the laptop is locked or the guard is on, every device counts, also a known one. Turtle never opens or reads anything on it.
- **Morning report:** once a day at 8:00 or later (not after 2 PM) your phone gets what happened since 10 PM: touches the guard saw, wrong PINs, USB devices, missed alarms, and when Turtle wasn't running or the laptop slept. It is also a silent pop-up, never read aloud on its own. Ask any time: *"morning report"*, *"what happened last night?"* or `/report` on the phone.
- *"Turn off the USB alerts"*, *"turn off the password alerts"*, *"turn off the morning report"*, *"set the morning report to 7:30"*, *"are the USB alerts on?"*. While the guard is armed or the laptop is locked, a voice Turtle doesn't know can't switch any off, move the report or hear it.
- Without a linked phone you only get the pop-ups. What happened is kept for 14 days in `data/happened.json`.

The buttons under the chat are for every day: to-do list, "Add a task", reminders, "Remind me", calendar, briefing, screenshot, photo, video, sound, lock, guard, status
and battery. Type `/` to see all commands. Each one works on its own: send only `/remind` or `/volume` and Turtle asks what it needs. You can also write it in one go,
like `/volume 30`. A reminder set from the phone is also sent to the phone when it comes due; say *"send my reminders to Telegram too"* at the laptop to get every reminder and timer there.
Say *"call my phone"* at the laptop and Turtle sends its own voice to your phone as a voice message (Telegram bots cannot make real calls); *"call my phone and say dinner is ready"* makes it say that.
*"Add a Telegram contact called Anna"* gives a six-digit code; she sends it to your bot (once, within ten minutes). After that, *"send Anna a message saying I'm late"* or *"send Anna a voice message saying dinner is ready"* reaches her as "Message from Turtle". Contacts can only receive: what they write is never carried out, and they can send /stop to stop it. *"Forget Telegram contact Anna"* removes her.
Every message is written in `data/telegram_log.txt`, except what you let Turtle type and private answers, such as your messages: for those there is only a note. *"Stop the Telegram bot"* switches it off (also from the phone);
only the laptop can switch it on. The laptop must be on, awake and online. Telegram can read bot chats, because
they aren't end-to-end encrypted, so Turtle's saved facts about you and old talks are not sent with phone questions.

Keep it safe: turn on **two-step verification** in Telegram (someone who takes over your Telegram account can read your
to-do list and calendar and, if you allowed it, get your documents and pictures of your screen, take a photo or a video, listen through the microphone and control the laptop), keep the token secret (if it leaks, send `/revoke` to BotFather and set Turtle up again), and send
`/setjoingroups` to BotFather and choose *Disable*, so nobody can add your bot to a group.

## Alarms and other helpers

- An **alarm rings** until you say *"Hey Turtle"* or press the hotkey (10 minutes at most), then *"snooze"* or *"snooze 5 minutes"*. An alarm nobody answers is sent to your phone. The laptop's sound must be on.
- *"What did I miss?"* lists the alarms and reminders that went off in the last day.
- *"Check yourself"* looks at the microphone, Telegram, the internet, the disk and recent errors.
- *"Click Play"* or *"like this song"* presses a button by its name. Risky buttons are refused: ones that delete, send, buy, subscribe, book, sell, turn something off or start a downloaded program.
- *"What do I usually do in the morning?"* and, at most once a day, a silent pop-up about a task that has waited 3 days (*"stop nudging me"*).

## Requirements

| | |
|---|---|
| **Windows 11** | What Turtle is made and tested on. Windows 10 should work, but isn't tested. Mac and Linux aren't supported. |
| **Python** | 3.12 to 3.14 (3.13 recommended) |
| **Microphone and speakers** | the laptop's own are fine |
| **Disk space** | about 10 GB, most of it for the offline AI |
| **Memory** | 16 GB recommended. The offline AI is much faster with a graphics card with 8 GB; without one, choose a smaller model such as `llama3.2:3b` in Settings |
| **Laptop modes and keyboard lights** | the ASUS fan profile and keyboard lights need an ASUS ROG laptop, and the lights are experimental (colours work on the G614FM; effects are untested). Modes also change Windows' power mode, which should work on any brand (not tested) |
| **Claude subscription** | optional: without it, the offline AI answers |

## Install

**1. Install the free programs** (in PowerShell):

```powershell
winget install Git.Git
winget install Python.Python.3.13
winget install Ollama.Ollama
winget install Anthropic.ClaudeCode
```

Use Python **3.12–3.14**. Python 3.15 is too new for some of the AI packages.

**2. Download Turtle, create a virtual environment and install the packages.** A virtual environment
is a private folder for Turtle's packages, so they don't mix with your other Python projects.

```powershell
git clone https://github.com/unexpectedturtle/Turtle.git
cd Turtle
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

### Check the installation

```powershell
python check_setup.py
```

It checks Python, the packages, the AI models, the microphone, Ollama and Claude. `[OK]` is fine, `[FIX]`
tells you what to do, and `[--]` is optional. At the end it says *"All good!"*.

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

The wake word is trained on ~900 computer voices. Adding recordings of you makes it much more
reliable. Click *Teach Turtle my voice...* in the tray menu, or run:

```powershell
python train_wake_word.py --record
```

Every "Hey Turtle" is double-checked by speech recognition before Turtle wakes, so videos and music can't wake it. Say "turn off", "shut up" or "stop" to send it back to sleep; it also goes back to sleep on its own after 6 follow-up questions. If it still wakes up too often, raise `WAKE_THRESHOLD` in `config.py` (for example to `0.95`).
If it's hard to wake, lower it.

## Give it another name

1. Change `NAME` in `config.py`, for example to `"Shelby"`.
2. Run `python train_wake_word.py` (about 20 minutes) and restart.
3. Click *Teach ... my voice* in the tray menu, so it learns how you say the new name.

Every name has its own wake word file, so you can change `NAME` back at any time. Sound-alikes are
included for Shelby, Sheldon, Nori and Bubbles; other names work too, but may wake by mistake more often.

## Settings

Most choices are in the Settings window (the gear button, or say "open your settings"). If your saved settings can't be read at the start,
Turtle tells you, so you can check what you blocked. Everything
is in [`config.py`](config.py), with comments. Common changes:

| Setting | What it does |
|---|---|
| `CLAUDE_MODEL` | `"haiku"` (fastest), `"sonnet"`, or `"opus"` (smartest) |
| `PIPER_VOICE` | `en_GB-butler-kokoro`, `en_US-heart-kokoro`, … (listed in `natural_voice.py`), or a Piper voice such as `en_GB-alan-medium` ([all voices](https://rhasspy.github.io/piper-samples/)) |
| `WHISPER_MODEL` | `small.en` (hears best) / `base.en` (about a second faster); also in the Settings window |
| `WHISPER_WORDS` | names and words Turtle should expect to hear |
| `HISTORY_TURNS`, `FORGET_AFTER_MINUTES` | how much of the current chat it follows, and for how long |
| `KEEP_TALKS` | long-term memory: save every conversation on your laptop. Off: old talks are not used in answers either (in the Settings window it is "Remember all our conversations") |
| `NAME` | what the assistant is called (see above) |
| `BLOCKED_APPS`, `BLOCKED_SITES` | what Turtle must never open |
| `HOTKEY` | the wake-up shortcut |

## Architecture

```
"Hey Turtle" -> wake word -> listening (speech to text) -> brain -> tools -> voice -> back to sleep
                (always on,    (Whisper)                    |        (a fixed list
                 offline)                                   |         of safe jobs)
                                                            |
                                  simple request -> answered at once, no AI
                                  otherwise      -> Claude, or Ollama when offline
```

The window runs on one thread and the assistant on another, so the picture never freezes while Turtle
thinks. [HOW_TURTLE_WORKS.md](HOW_TURTLE_WORKS.md) explains every step in simple words, and
[PLAN.md](PLAN.md) has the design decisions.

### Project layout

```
main.py             starts everything; Qt on the main thread, the assistant on a worker thread
audio.py            the microphone (80 ms frames in a queue)
wake_word.py        "Hey Turtle" detection (openWakeWord)
listener.py         voice activity detection + faster-whisper speech-to-text
brain.py            claude -p, with Ollama as the offline fallback; JSON replies; web search loop
tools.py            time, DuckDuckGo search, open apps/websites, reminders, instant answers
media.py            music (Spotify / YouTube), media keys, Chrome, Google and YouTube searches
voice.py            text-to-speech, streamed, with loudness for the orb
natural_voice.py    the natural voices (Kokoro)
spoken.py           how written things are said: "3.5 km", "$5.50", "5–10 minutes", "Dr. Smith"
ui.py               the animated window and the tray icon
assets/             the pictures used in the window
startup.py          start-with-Windows on/off (per-user registry Run key)
apps.py, pc.py      open installed apps safely; battery, lock, screenshots, dictation
laptop.py, aura.py  volume, brightness, laptop modes, keyboard lights
extras.py           notes, sums, jokes, the low-battery warning
followup.py         "cancel it", "make it 8": what "it" is right after your last wish
todo.py, agenda.py  the to-do list and the calendar
files.py, clip.py   finds your files; reads text you copied
messages.py         reads your new WhatsApp and other messages aloud, from Windows' notifications
screen.py           reads the window in front (Windows text recognition), or shows it to Claude when you ask "what is this?"
study.py            the study quiz and the translator
speaker.py          voice ID: recognises your voice
mascot.py           the little robot turtle on your desktop
widgets.py, dashboard.py, sysstats.py   desktop widgets and the system monitor
webcheck.py, pcsec.py, report_window.py   the security checks and their report window
lab.py, tutor.py                       the practice lab (a weak website on this laptop) and the security lessons and quiz
news.py, disk.py                       three headlines; free space and what fills the disk
online.py                              a time limit that holds, for everything that goes over the internet
telegram_bot.py, telegram_setup.py        the Telegram bot and its setup window
guard.py, camera.py                       "guard my laptop"; a photo, a video or the sound from the laptop, for your phone
alerts.py                                 wrong PIN and USB messages, and the morning report
voice_note.py                             turns Turtle's speech into a Telegram voice message
memory.py, diary.py          facts about you, and the long-term memory of your conversations
routines.py, briefing.py     "work mode", the morning briefing
settings.py, settings_ui.py             the Settings window
store.py            saves small files safely
config.py           all settings
compat.py           workaround for Windows Smart App Control blocking unused libraries
train_wake_word.py  builds the custom "Hey Turtle" model
setup_models.py     downloads all models
check_setup.py      health check
tests/              tests that run without a microphone
```

## Security and permissions

- **The AI can't run commands.** It can only ask for jobs from a fixed list in `tools.py`, and every request is checked first. Claude runs with all its own tools turned off.
- **The AI's own ideas are limited.** It can't cancel all your alarms or reminders unless you said so. A website it picks by itself opens only at the front page or not at all, unless it is a site Turtle knows or you said the address.
- **Web pages can't give orders.** After reading search results, Turtle only talks; it does nothing else.
- **Some things never open:** Command Prompt, PowerShell, the Registry Editor and other system tools, plus what you block in Settings. Programs and scripts among your files are only shown, never started.
- **Dictation** never presses Enter and doesn't type into a terminal.
- **Voice lock:** after you teach it your voice, Turtle ignores other people. It's handy, but it isn't a password: a good recording of you could fool it.
- **Your data** stays in the `data/` folder on your laptop. [What leaves your laptop](HOW_TURTLE_WORKS.md#3-thinking-brainpy--toolspy) is listed there exactly.

`tests/test_security.py` and `tests/test_pentest.py` try to trick Turtle. They were written together with
Turtle and aren't an independent security review.

## Development and tests

Edit the code, restart Turtle, and use `python main.py --text` to try things by typing. These tests need no
microphone:

```powershell
python tests/test_basics.py        # JSON parsing, instant answers, reminders, text cleanup
python tests/test_listener.py      # Piper speaks -> voice activity detection -> Whisper
python tests/test_wake_stream.py   # 6 minutes of talk from unfamiliar voices with 25 "Hey Turtle"s
python tests/test_end_to_end.py    # a whole conversation through the real assistant loop
python tests/test_commands.py      # what you can say, and what must do nothing
python tests/test_features.py      # to-do list, calendar, files, read this, screen, quiz, translator, mascot tricks
python tests/test_memory.py        # long-term memory: keeping, finding and forgetting
python tests/test_robust.py        # unplugged microphone or screen, damaged files, another name
python tests/test_security.py      # it can't be tricked into anything dangerous
python tests/test_pentest.py       # 76 attacks
python tests/test_wake_check.py    # the second check after the wake word, with your own recordings
```

The stream test measures the wake word model alone, on talk full of sound-alikes ("hey turbo"). It
catches 96-100% of "Hey Turtle"s and fires by mistake 0.5-2 times a minute. After that, speech
recognition and (once you've taught it) your voice are checked too, which stops nearly all of those.

Want to know how it all fits together? Read [HOW_TURTLE_WORKS.md](HOW_TURTLE_WORKS.md).

## Troubleshooting

- **"DLL load failed … Application Control policy has blocked this file"**: Windows
  Smart App Control is blocking a library. `compat.py` already handles the two known
  ones (PyAV and scikit-learn, which Turtle doesn't need). Right after the laptop starts, Windows
  can also block a file for a moment that is normally fine. Turtle then shows "Waiting for Windows to
  allow a file..." and tries again for about 19 minutes. If a file stays blocked, please open an issue.
- **Turtle uses the offline brain even though I'm online**: run `claude` in a terminal
  and log in. `python check_setup.py` shows what Claude Code reports.
- **Nothing happens**: right-click the tray icon → *Open log*.

## Versions

Turtle is now at **0.5.0**. [CHANGELOG.md](CHANGELOG.md) lists what changed in every version.

| Version | Date | What's new |
|---|---|---|
| 0.5.0 | 24 Dec 2026 | control the laptop from your phone, the guard, alerts for wrong PINs and USB devices, morning report, camera photo, "what is this?", reading new messages aloud, to-do list, calendar, file finder, screen helper, translator, quiz, natural voices, better hearing, long-term memory, real alarms, files and voice messages over Telegram, self-check |
| 0.4.0 | 18 Dec 2026 | mascot, routines, morning briefing, interrupting by voice |
| 0.3.0 | 17 Dec 2026 | settings window, memory, laptop modes, penetration test |
| 0.2.0 | 17 Dec 2026 | new design, dashboard, widgets, voice ID, music |
| 0.1.1 | 16 Dec 2026 | videos no longer wake Turtle |
| 0.1.0 | 16 Dec 2026 | the first version |

## Contributing

Contributions are welcome! Open an [issue](https://github.com/unexpectedturtle/Turtle/issues) for a bug or an
idea, or send a pull request. [CONTRIBUTING.md](CONTRIBUTING.md) explains how.

## Disclaimer

Turtle is a personal learning project. It comes as it is, without any guarantee, and you use it at your own risk.

- It can mishear you, and the AI can be wrong. Check anything important, and don't rely on it for alarms or reminders that really matter, or for medical, legal or money questions.
- It's an independent project, not made or approved by Anthropic, Microsoft, ASUS, Spotify, Notion or the other companies named here. Their names belong to them.
- Use it only on your own computer, or where you have permission.

## License

Turtle's own code is under the [MIT license](LICENSE): you may use, change and share it, as long as you keep the
copyright notice.

The parts it uses have their own licenses. Two of them, `piper-tts` and `phonemizer` (used by the natural voices),
are GPL. They aren't included here; `pip` downloads them. If you ever share Turtle *together with* them, for
example as one `.exe`, the GPL's rules apply to that package. The AI models also have their own terms: Kokoro,
Qwen3 and openWakeWord's feature models (Apache 2.0), Whisper (MIT), and Piper voices (see each voice's model card).
