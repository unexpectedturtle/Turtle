# Version history

What changed in each version of Turtle, newest first. The numbers mean *big.new features.small fixes*.

When you change Turtle, write it under **Unreleased**. When you publish it, replace that word with the
next number and the date.

## Unreleased

Added

- Turtle changes units itself, at once and without the AI: "10 miles to kilometers", "what is 70 fahrenheit in celsius", "how many ounces are in a pound", "5 foot 10 in centimeters".
- Your phone can ask for a video with sound, or only the sound: "film a 5 second video with my camera and send me", "record 10 seconds of sound and send it to me", `/video`, `/sound`, or the buttons. You choose the length, from 1 to 60 seconds. The laptop shows a message before it records, only you can ask, and nothing is kept on the laptop. "Let my phone control my laptop" now also covers the microphone.

Changed

- "Cancel my reminders" and "cancel all my reminders" leave your alarms and timers alone. "Cancel all my alarms and reminders" still takes both, and "cancel everything except my alarms" asks back instead of guessing.
- A reminder that only mentions an alarm, a timer or waking up, such as "test the smoke alarm" or "wake up Anna", is a reminder. Before, "cancel all my alarms" could delete it.
- "Take a screenshot", written on your phone, sends the picture to the chat and saves nothing on the laptop, as photos, videos and sound already did. Before, it was saved in your Pictures folder and never arrived. It needs "let my phone get my files", said at the laptop. When a picture, a file or a recording from a longer message can't be sent, the chat says why; before, only the laptop did.
- Short messages work without the AI: "guard on", "guard for 2 hours", "alerts off", "my tasks", "reminders", "send my CV", "is it charging" and "is my laptop locked". Before, the AI got them, and it may never switch the guard or the alerts, so nothing happened.
- "How many days until New Year?", "what day is 5 May?", "how long until 8 pm?" and "what week is it?" get an answer at once. Turtle calculates it itself, because a small AI often counts wrong. "How many days until my exam?" looks in your calendar.
- The calendar, reminders and alarms understand "next week on Friday", "the 28th of next month", "28 December next year" and "a week from Friday". Before, the calendar was wrong: it took the first Friday or the first 28th that came, so an exam next week was saved for tomorrow.
- On the phone, "lock" and "note buy milk" are enough. "Shut down in 10 minutes", "turn my laptop off" and "log out" get the same honest answer as "shut down the laptop": Turtle doesn't do that.
- After you set a reminder, an alarm or an event, "a week later", "postpone it by ten minutes", "bring it forward by an hour", "make it half an hour later" and "no, Friday next week" change it at once. Before, these went to the AI, which could set a second one.
- A long first sentence without a comma is cut in two before it is spoken, so Turtle starts talking after about one second instead of three or four.
- "Take a photo and send it to my phone" works by voice at the laptop, also without the words "with my camera". "Take a photo" alone gets the answer how to say it, instead of a screenshot. On the phone, "take a picture of me" sends a photo too.
- Impossible numbers, such as "remind me in 3000000 days" or "what day is it in 99999999999 days", no longer stop Turtle's answer with an error.
- "Remind me to call Mom", "wake me up tomorrow", "set an alarm" and "set a timer" work without the AI. Turtle asks "When should I remind you?", and "at five", "tomorrow at 8" or "ten minutes" is enough as the answer. Before, the AI was asked, and the offline AI made up a time by itself, for example midnight.
- When Claude can't be reached, the offline AI may no longer do what you never said: no reminder without a time, no "every day" that you didn't ask for, no next song for "the next window" and no screenshot for "take a photo". It says "I can't do that one yet" instead of claiming that it calls somebody, renames a file or installs a program. After an empty "Let me check" it is asked once more and answers from what it knows.
- When your Claude limit is reached, Turtle uses the offline AI for 15 minutes before it tries Claude again, not for two. Answers come faster that way. If the web gives no answer, the AI says what it knows itself. What Turtle searches for is no longer written in the log.
- On the phone, the AI can no longer start anything that it may not start at the laptop. "Move my reminder to the 5th of this month" on the 24th says that the day is over; before, the reminder jumped to today or tomorrow.
- The Telegram bot does not act on messages that another bot wrote for you ("via @somebot"), just like forwarded ones.
- Headphones that are pulled out while Turtle talks or rings no longer stop it for good. Before, the sound library could wait for them for ever, and no alarm rang again until you restarted Turtle. Now an alarm goes on ringing on the speakers that are there.
- A message to a contact that is longer than 500 letters is not sent, and Turtle says so. Before, the end was cut off without a word.
- "Stop", written while your phone films or records, ends it at once and sends nothing. Before, only switching the whole bot off did.
- The bot understands more ways to ask for a photo, a video or the sound: "take photo from my laptop and send me", "film my room", "take a video of 20 seconds", or one word such as "video". Asking for a video that you have, such as "the video from my trip", still never films.
- The Telegram commands are simpler. The menu says only what each one does. Send a command alone, such as `/remind` or `/volume`, and Turtle asks what it needs; your next message is the answer. You can still write it in one go. No command is gone.
- The buttons under the chat are the everyday ones: to-do list, add a task, reminders, remind me, calendar, briefing, screenshot, photo, video, sound, lock, guard, status and battery. Focus time, disk space and security news are commands.

Fixed

- `/check` was on the Telegram menu but only showed the help. It checks Turtle now.
- After `/add`, the message "never mind" became a task. It ends the question now, and "stop the telegram bot" works at any moment.
- A camera that stopped answering in the middle of a photo stayed busy until Turtle was restarted. The camera now runs in a small process of its own, which Turtle ends when it hangs.
- The to-do widget could miss a change when two were made in the same moment.
- The System widget no longer starts two Windows programs every few seconds for numbers it doesn't show, and Turtle reserves about 740 MB less memory.
- **A question could erase Turtle's memory.** "How do I open WhatsApp and delete my chats?" deleted all your old talks while Turtle was only working out what you meant, and it never said so. In the same way "How do I open the settings and cancel all my alarms?" cancelled them instead of answering. Now a question is answered.
- With "Double-check every wake-up" switched off, Turtle did not check whose voice woke it, although it said "Only your voice". It checks the voice in both cases now. When the laptop is locked or guarded, it also checks the first sentence after the hotkey.
- When the settings file is damaged or in use by another program, no conversations are saved until it can be read. Before, saving them switched itself on again, even if you had turned it off.
- "Forget everything about me" also deletes the half-saved copies that a crash or a full disk can leave behind.
- A link that somebody sends you can no longer use the page of the practice lab to reach other programs on your laptop while the lab is open.
- Ollama models that answer on the internet (their names end in "cloud") can't be chosen as the offline model.
- When the laptop starts before the Wi-Fi is ready, the bot's "/" menu is updated as soon as there is a connection. Before, it stayed the old one until the next start.
- "Click" no longer opens files in Explorer or on the desktop, because Windows hides that "invoice" is really "invoice.exe". Say "open" and the name: that only opens documents, pictures, music and videos.
- The guard's pictures stop at once when you take the permission back or link another phone. When someone lets your phone control the laptop and Turtle doesn't know your voice, your phone gets a message.
- When headphones or speakers disappear, Turtle looks for the new ones instead of staying silent. If Windows' sound isn't ready after sleep, Turtle keeps trying.
- Alarms now ring while Turtle learns your voice. If Turtle can't start its voice or hearing, your reminders still show on the screen and on your phone.
- The hotkey works again after you lock the laptop with Win+L.
- An app that you blocked by its short name, such as Chrome, Edge or Code, opened anyway.
- Settings: "x.com" and "t.me" can be blocked, cities such as "Washington, D.C." work, and models from Hugging Face can be chosen. "Reset to defaults" on a full disk no longer loses what you blocked.
- A damaged voiceprint is noticed and made again from your recordings.
- A widget that you close with Alt+F4 can be opened again.
- "What is a virus?" and "What is a strong password?" start the lesson about it.
- A date that doesn't exist, such as 30 February, went into the calendar as today. "A party tonight at 12" was saved at noon, and "tonight at midnight" was refused as already over.
- The quiz took "C" for C++ and "5" for -5. "C plus plus" and "C sharp" are understood now.
- Reading "5 * 3" aloud lost the "times", and a link swallowed the full stop after it.
- A calendar or focus file that was changed by hand could keep the dashboard from drawing.
- "Take milk off my list" took the whole task "Buy milk and eggs". Now the eggs stay.
- "Set a timer for a minute and a half" set the right time but said "2 minutes". A reminder in another year now says the year, and "remind me yesterday" no longer makes one for today.

Safety (found by reading Turtle like an attacker)

- While your phone films or records, a small red window stays on top of the laptop's screen, also in "do not disturb". It shows for a photo too. While the laptop is locked, no video or sound is recorded, and locking it ends a recording, because nobody could see that.
- No picture of the screen is taken for your phone while any open window may show passwords. Before, only the window in front counted, and "take a screenshot" from the phone didn't look at all.
- What you let Turtle type stays out of its log, its diary and what the AI remembers, because it may be a password. Answers are no longer written into the log either, only how long they were.
- After "guard my laptop", a voice Turtle can't recognise gets only small things, such as the weather or a timer, also before the laptop locks.
- A page that the AI picks by itself opens only as the front page, unless it is a site Turtle knows or you said the address yourself. Headlines no longer stay in the diary or in what the AI remembers.
- The AI can't cancel all your alarms or reminders on its own idea.
- Turtle doesn't press these risky buttons any more either, such as "Subscribe", "Book now", "Sell", "Turn off", or a downloaded program.
- Another website can't send your browser into the practice lab.
- When you switch the Telegram bot off, guard pictures that still wait for the Wi-Fi are not sent later.
- If you taught Turtle your voice and it can't check it (a missing file, or Windows blocks it), it says so and does only small things. Before, it silently listened to everybody.
- If your settings can't be read at the start, Turtle tries again and tells you, because your blocked apps and websites would open again. One wrong entry no longer unblocks the others, and "Reset to defaults" keeps what you blocked.
- "Forget everything about me" also deletes the copies of notes and tasks you had deleted, and says what stays: your notes, tasks, calendar, reminders, voice recordings and the log.
- With "Remember all our conversations" switched off, old talks are not used for answers either.
- What other people say near the laptop, and the text of your reminders, no longer go into the log.
- "Let my phone control my laptop" now says that your phone can also ask for your new messages.

## 0.5.0 - 2026-12-24

**In short**
- **Your phone controls your laptop:** open apps, play music, click, type, and get screenshots, files and a camera photo through your own Telegram bot
- **The guard:** when someone touches your laptop while you are away, your phone gets a message, the screen and a photo, and the laptop locks
- **Alerts and a morning report:** your phone hears about wrong PINs and unknown USB devices, and about what happened overnight
- **It sees:** "What is this?" names what your mouse points at, and "What's on my screen?" describes the window
- **It reads your new messages aloud** (WhatsApp and other apps), after you allow it
- **Your day:** a to-do list, a calendar, notes, a Pomodoro timer, habits, the news and a briefing
- **Real alarms** that ring until you answer. The ones you missed go to your phone
- **Long-term memory** of your conversations, with "forget that" and "forget everything"
- **Voice messages** to and from your phone, natural voices, and better hearing
- **For studying:** a quiz, a translator, and a practice lab for cybersecurity on your own laptop
- **Safety:** no files, notes, tasks or events can be deleted from the phone, the AI never clicks, types or takes photos on its own idea, and Turtle was tested against
  strangers, trick sentences and damaged files

**What happened on the way**
- Checks before this version found real holes, and they are closed: one trick sentence from the phone could erase Turtle's memory, and a stranger's voice
  could switch the guard off
- Windows once blocked one of Turtle's files right after a restart, and Turtle stayed deaf for hours. Now it tries again by itself
- A test once muted the real laptop and another wrote into real data. Now no test can touch the real laptop or your data
- There are 72 test scripts now. GitHub runs all but the two slowest at every change

**Added**
- Turtle now messages your phone after three wrong PINs or passwords and when an unknown USB device is plugged in, and sends a morning report of
  what happened overnight. Each can be switched off ("turn off the USB alerts"). An unknown voice can't hear the report while the guard is on
- "Let my phone control my laptop", said once at the laptop, lets you open and close apps, play music, click, type and do several things in
  one message from Telegram ("open Spotify, take a screenshot and send it to me"). It is off until you say so. No files, notes, tasks or events can be deleted from the
  phone, and the AI never clicks or types on its own idea
- "Take a photo with my camera and send it to me", or /photo, sends one photo from the laptop's camera to your own phone
- The guard: when nobody has touched the laptop for 30 minutes, the next touch sends you a message, a picture of the screen and a photo, and
  locks the laptop. "Guard my laptop", "guard my laptop for 2 hours" and "I'm going away, look after my laptop" start it after 10 seconds without a touch. You can
  change the time or switch it off. It only works with your own linked phone
- While the laptop is locked and Turtle doesn't know your voice, it no longer reads your notes, calendar or messages aloud, and sends nothing
- Nothing can be forgotten from the phone any more: "play a song and wipe our conversations" did that before
- "Open WhatsApp" opens the app if you installed it, and not the website any more. The same goes for other sites that have an app
- "What is this?" names what your mouse points at in any picture or window, such as the wheel of a car or a gadget, and tells you
  about it. "What's on my screen?" now describes the pictures too, not only the words. For this, a picture of that one window goes to
  Claude, only when you ask. "Read my screen" still sends only the words
- "Do I have new messages?", "read my WhatsApp messages" and "what did Anna write to me?" read your new messages aloud, from the
  notifications Windows keeps. It is off until you allow it in Settings. The messages never go to an AI, the log or the diary, and codes
  are not read aloud
- Stop to think in the middle of a sentence ("remind me to...") and Turtle listens a little longer for the rest
- More misheard words are put right: "silent mod", "to let my notes", "passive question" in a quiz, or the same sentence heard three
  times. "Windows mode", "sleep mode", "show your interface" and just "to-do list" work too
- Sentences that speech recognition makes up out of noise ("I hope you enjoyed the video") are ignored
- A time that speech recognition writes with a dot ("remind me at 5.30 p.m. to eat") is right: it became 5 in the morning
- "Turn off the screen", "turn off the light" and "turn off turbo mode" no longer send Turtle to sleep. The last one switches to balanced mode
- "Mute" never turns the sound on, and "unmute" never turns it off: Turtle looks first. "Turn the sound off" and "turn the volume down
  a bit" work too
- "Turn up the volume by 20" makes it 20 louder (it set the volume to 20), and "volume twenty five" works
- "Text mom" without a message no longer becomes the message "m" to "mo", and "remove everything from my list" clears the list
- Nothing is left out silently any more: a day with more than eight events, a briefing with more than four reminders, and a
  full list of notes (100) now say so. A full list used to throw your oldest note away
- A time that doesn't exist ("at 7:60") no longer breaks a reminder
- "Clear my shopping list" takes only the "Buy ..." tasks off your list and names them. It used to empty the whole to-do list.
  A cleared list is kept once more in `data/todo_deleted.json`
- "Turn the brightness up by 20" and "up one notch" change it step by step, like the volume
- Passwords and codes in messages stay silent in more cases, and "text mom please" no longer sends the word "please"
- "Move my dentist appointment to Friday" and "move the meeting to 5" work, and "next week" means Monday to Sunday
- "Volume 30 and brightness 40" and "turn up the volume and brightness" do both things
- Your settings can't get lost any more when the file is locked or damaged at the moment you change one, and files that
  Notepad saved are read correctly
- A second damaged or locked file no longer pushes out the first saved copy, and a second "delete all my notes" keeps the first notes too
- "Remind me at 11 to go to sleep" makes a reminder; it used to send Turtle to sleep
- "Please" at the end no longer confuses short commands ("cancel my alarm, please"), and the song "Please Please Me" is found
- A full calendar or memory says so; the oldest entries, even events still to come, used to be dropped silently
- A list, note or calendar that another program holds for a moment (a virus scan, a backup) is never replaced by a new, almost empty one:
  Turtle says that it didn't work, and the list stays as it is. Reminders that couldn't be read at the start come back by themselves
- Windows sometimes blocks one of Turtle's files right after the laptop starts. Turtle tries again for about 19 minutes; before, it stayed
  open but deaf until you started it again
- Turtle waits for the internet when it starts together with Windows, and no longer says "log in to Claude" because the Wi-Fi was not ready
- "Start with Windows" in the tray menu and in the Settings window always say the same
- "Please play the next song" goes to the next song. Before, it searched Spotify for a song with that name
- "Just" and "now" change nothing in a short command: "pause now" and "just lock my laptop" are done at once
- "Move my alarm to 7 o'clock in the morning" moves it. Before, it made a second alarm and the old one still rang
- Calendar names stay whole ("parents evening", "morning run"), and "check off milk on my to-do list" works
- A voiceprint damaged by a power cut is made again from your recordings. Before, "only my voice" was silently off, also after teaching it again
- Alarms and reminders are changed and cancelled more exactly: "push my alarm to 8 o'clock" and "bring my alarm forward" move it instead of adding a second one, "at 5" is always a time, "turn off my daily alarms" leaves the others, "my reminder for tomorrow" is never the alarm, and "next Friday" is never today
- "Turn off my alarm at 9 am" works, and "delete all my reminders" says how many alarms went with them
- "Um", "so", "okay" before a wish and "Turtle" after it no longer change what happens: "Um, remind me at 6 to buy bread, Turtle" saves "buy bread"
- Times written as "9am", "quarter past 8pm", "twelve at night" and "from seven to eight" are read right. "One at night" is 1 AM, not 1 PM
- Dates in words and short months are understood: "on May ninth", "the ninth of May", "6 Feb". Before, such a reminder rang today
- Typing on the phone is more forgiving: "pls", "tmrw", "5min", "whats", "dont", double spaces, a smiley or "thanks" at the end no longer send a simple wish to the slower AI
- "Ten to seven on Friday" is 6:50 again, not 10:00, and "my alarm from five to seven" is understood
- A wish after a short word with a full stop is no longer lost: "set a timer for 5 min. Open Spotify." does both
- "Thanks" at the end of a message to somebody is sent along, and "Jan" and "April" can be people
- More names of secret files stay on the laptop: "creds", "pincode", "passkeys", "ssh key"
- "Forget that" also removes a damaged copy of the memory that was set aside after that talk
- When Turtle can't tell where a message ends, it now says that nothing was sent
- A badly broken file with your own routines no longer stops Turtle from answering
- "Cancel it", "undo that", "make it 8", "no, at 9 pm" and "ten minutes later" right after a timer, alarm, reminder, note, task or event change exactly that one, at once. Before, the AI answered, and its only way to cancel was to clear every reminder and alarm you had
- The AI can clear all reminders only when your own words speak of all of them. Otherwise Turtle asks which one
- When the AI says "I've cancelled your alarm" but did nothing, Turtle no longer repeats it
- "How many tasks do I have?" is answered at once
- "Hey Turtle" also counts when the hearing model writes "hey tardle"
- Understood at once: "I need to wake up at six thirty", "how much time is left on the pizza timer", "what do I have this weekend", "what's happening next week", "how full is my disk", "put the laptop to sleep"
- "Open Word and Excel" opens both programs; before, it looked for a file with that name. "Snooze for five more minutes" and "snooze for half an hour" work at once
- "Set an alarm for Monday, Wednesday and Friday" sets all three; before, only Monday. "Remind me twice, at 3 and at 5, to call Bob" no longer reminds you of "twice"
- "Cancel all alarms except the 7 am one" works and says which one it kept
- "Play music in ten minutes" no longer starts the music at once: Turtle says that it can't start music later
- Holidays are days: "set an alarm for Christmas at 8" rang the next morning before, now on December 25. Turtle knows Christmas, New Year, Halloween and Valentine's Day; for a day that it doesn't know (Easter, your birthday) it no longer sets anything for today
- "Text Anna and Bob that I'm late" no longer sends "and Bob that I'm late" to Anna, and "text Anna tomorrow at 9 happy birthday" is not sent at once. Turtle says that it sends to one person at a time, right away
- "Volume 30 brightness 50" sets both; before, it set the brightness to 30. "Make my alarm daily" works
- An alarm "for next week", "for the weekend" or "the day after Christmas" is no longer set for today; Turtle asks instead. "Remind me the 5th at 9" is the 5th
- "Take 5 minutes off the timer" shortens it (before, it started a second one), and "reset my timer to 10 minutes" replaces it
- A party, dinner or concert "at 8" is in the evening
- "Turn my 7 am alarm off" turns it off; before, it set a new one. "Cancel both alarms", "cancel alarms 7 and 8", "cancel my morning alarm" and "cancel the alarm I set for tomorrow" work
- With two alarms, Turtle suggests "cancel all alarms" and no longer "cancel all reminders", which would remove your reminders too
- "Remind me tomorrow and on Friday" sets both. "For the next three days" or "on school days" is no longer set once without a word
- To-do list: "tick off the first one", "delete task 2", "mark everything as done", "remove milk and bread" and "remove everything except milk" work, and Turtle names what it can't find
- "Dim the screen in 5 minutes" no longer sets the brightness to 5 at once, "add a task call mom tomorrow" goes to the to-do list and not to the calendar, "keyboard brightness 2" is the second step, and "my name is not Alex" no longer makes your name "Not"
- "Notify me at 5 to call mom" and "make sure I don't forget to call mom at 5" set a reminder; "add it to my list" no longer adds the word "it"
- "Start work mode every weekday at 8 am" works, also at weekends. "Start focus mode for 45 minutes" starts at once
- "On my birthday at 9 remind me ..." and "at the end of the month at 9" are no longer set for today. "Text mom and dad dinner is ready" is never sent to one of them with the other's name in it
- A long text full of days could keep Turtle busy for minutes; it can't any more
- When the AI writes a day in words ("25 December", "christmas", "every friday"), the reminder or the event gets that day; before, an event could land on today. For "monthly" Turtle says that it reminds you only once
- "Cancel the 7 am alarm and set one for 8" does both, and "cancel my alarm and my reminder" cancels both
- More of what the hearing model writes is understood: "7-30", "7, 30", "730", "five-thirty", "half-past five", "said an alarm", "remained me", "look the laptop", "2-do list" and words in quotation marks
- "Call mom reminder at 6" keeps its name, "move call mom to tomorrow" also finds a reminder, and for "every first Monday" or "every day until Friday" Turtle says that it can't repeat like that; before, it set something else
- "Remember this" and "make a note of this" no longer save the word "this"; the AI, which knows what was said before, answers. "Search my notes for the code" no longer looks for a file
- "Send the file to my phone" sends the file you just found; without one, Turtle asks which file you mean
- "Type hello and press enter" types only "hello", and Turtle says that you press Enter yourself
- An alarm keeps its name: "set a gym alarm for 7" says "It's your gym alarm", and "cancel my gym alarm" finds it. "Half a minute" is thirty seconds, no longer a minute
- "Play something else", "another song", "play the previous one", "music louder", "turn the music off", "turn it up to 50" and "play music at volume 20" do what they say
- When Turtle asks "Tell me which one", you can simply answer "the 7 am one", "the second one", "both" or "never mind"; before, the answer went to the AI, which may not cancel anything. After "Which day is dentist?" you can answer "on Friday at 3"
- Timers are known by their length: "cancel my 10 minute timer", "add 5 minutes to my 10 minute timer" (before, that set a new one), "how long is left on the 5 minute timer"
- After "what are my alarms?" you can say "cancel the first one". After "remind me at 5" you can say "to call Mom", and after "dentist on Friday" you can say "at 3"
- "Turn off my 10 minute timer" cancels that timer; before, it set a new one. "Send me a reminder at 6 pm" no longer rings with the words "Send me a"
- "Two and a half minute timer" is 2.5 minutes, no longer 30 seconds. "Until Christmas", "for the next 5 days" and "in January" are no longer dropped from a reminder without a word
- "Another one" after a joke is a joke again, not the next song
- "Turn it off" and "stop it" right after an alarm or a timer was set cancel it; before, Turtle said "Okay" and it still rang. "Pause it" says that a timer can't be paused
- After your to-do list, calendar or notes were read out, "remove the first one" and "the second one is done" work
- When two reminders have the same words, Turtle names their days and times, so you can tell them apart
- "Cancel my dentist appointment" and "move my dentist appointment to 4" also find an event that is saved as "Dentist"
- Two wishes typed on the phone in small letters are kept apart: "remember that i like tea. set a timer for 5 minutes" does both
- The quiz no longer counts "asymmetric" as right for "symmetric", "decryption" for "encryption" or "HTTPS" for "HTTP"
- More files stay on the laptop when you ask for them on the phone: backup codes, access codes, security questions, LastPass lists and some names in other languages
- The website check goes on when a site sends a broken redirect or a senseless number
- "Forget that" never forgets more than the last talk, also when it is the only one
- "Move my alarm to seven tomorrow" works in words, a weekly alarm stays on its day, and "my next meeting" is never one that is over
- Forgetting a fact also removes a damaged old copy that holds it
- An alarm that rings every day is no longer moved to one day only. Turtle says so and asks for a time without a day
- A voiceprint or reminder list that is only in use when Turtle starts is read again later, and never replaced. "Forget that" forgets nothing by halves, and the settings page says it when your name could not be forgotten
- When Spotify doesn't open in time, Turtle says so for a named song too
- "When is the concert?", "what's my next event?" and "cancel the car service" are done at once when it is in your calendar. The phone may ask "when" too
- The to-do widget no longer shows "Nothing to do" when the list is only in use, and keeps what you typed until it is saved
- When another program holds one of the lists, Turtle says so. Before, it said that the list was empty, or "that didn't work".
  "Forget everything about me" forgets what it can and says when something is left, and a reminder cancelled meanwhile stays cancelled
- When Spotify does not open in time, Turtle says so and presses nothing: before, it said "Playing" and could stop a video in Chrome
- An answer with half an emoji in it no longer ends in an error
- Reading aloud: "€20/month", "5'11\"" and folder paths sound right
- "Cancel" looks at the words first, then the time, then the day, says which reminder it cancelled, and names two alarms by their times.
  "Cancel my next alarm", "my daily alarm", "tomorrow's reminder" and "my alarms for Monday and Tuesday" work
- Cancelling is more careful: an alarm that repeats is not removed when you name one day, "about Tom" no longer finds "tomatoes", and an
  unfinished "cancel my reminders about" asks which one
- "Set an alarm for 7 am on Monday and Tuesday" sets both; the second day used to get lost
- "Turn the brightness all the way up", "lowest volume", "stop playing", "go back one song", "delete the reminder about Mom", "cancel the
  reminder for tomorrow" and "cancel tomorrow's meeting" work at once
- The laptop check no longer says that updates are recent, that all Wi-Fi networks are protected or that there are no weaknesses when
  it could not read that, and it names the programs it did not look up. The website check says when there are more problems
- "Play ..." says "Playing" only when the new song has really started, and music no longer opens Spotify when Spotify is on your
  list of apps that must never open
- "Note to self: ..." writes a note. "Note that brightness 40 is best" and a reminder about the volume or brightness no longer
  change the laptop at once
- Three wishes in one sentence ("set a timer for 5 minutes, brightness 40 and volume 30") are all done. Short commands in the
  middle used to get lost without a word
- "Play some jazz and turbo mode" does both; it used to look for a song with that name
- Short commands in noise are understood more often: "triple mode", "rightness maximum", "it was me on biology" (quiz me on biology)
- In Telegram, a button that waits for your words ("Add a task") stops waiting after ten minutes, so a later message is not added to
  the list by mistake. Long answers with many emojis arrive, and long answers are no longer cut in the middle of a word
- Real alarms: an alarm rings like a clock until you say "Hey Turtle" or press the hotkey (up to 10 minutes), then "snooze" or "snooze 5 minutes" sets it again
- An alarm nobody answers is also sent to your phone
- Forwarded Telegram messages are not carried out (they are someone else's words)
- "Turn off the alarm" now cancels it (before, Turtle went to sleep and the alarm stayed)
- "Stop the alarm" right after it rang only quiets it; tomorrow's daily alarm stays
- After answering an alarm in the middle of a conversation, you can say "snooze" without saying "Turtle" again
- Notes, alarm history and habits saved by the laptop and the phone at once are no longer lost
- "Hey Turtle, what time is it?" said in one breath works: the words after the name are no longer lost, and Turtle skips the greeting. "Hey Turtle, snooze" to a ringing alarm too
- Silence right after talking no longer sets off false wake-up checks, during which a real "Hey Turtle" could be missed
- Two reminders due together: if one fails, the other is still announced
- Without speakers (headphones just disconnected) Turtle keeps going and shows its answer in the window
- Pressing the hotkey while Turtle already listens no longer starts a second conversation afterwards
- "Brighter" is only said when the brightness changed; without Spotify installed, a song plays on YouTube
- An empty answer from Claude: the offline AI answers instead of silence
- The briefing no longer says "Good afternoon" in the middle of the night
- Saving in Settings no longer erases your name or undoes what you changed by voice ("hide the mascot", "talk slower")
- "Clear the log" also clears the two older log files
- "Explain the last report" takes the newest website check, and no longer says a site it couldn't reach is fine
- Times are understood better: "seven thirty" was taken as 7:00, "in an hour and a half" as one hour, and "the day after
  tomorrow" as tomorrow. "Twenty past seven" and "ten to eight" work too
- Typing, mouse clicks, breath, a fan or another steady sound no longer set off "did you call me?" checks. Typing did so
  about 90 times a minute, which cost battery, and a real "Hey Turtle" could be missed meanwhile
- The voice check is a little less strict by default (0.45, it was 0.50), so your own voice is turned away less often. A value
  saved in Settings still wins
- "Please don't play music" no longer plays music: a refusal, or what someone else said, is no longer taken as a direct
  order (the AI may still answer it). Curly apostrophes, as phones type them, are understood
- Reminders keep what you said: "remind me about the meeting" lost its text, "not to forget the keys" became "forget the
  keys", and "at 7 pm to listen to music for 20 minutes" rang after 20 minutes
- Alarms and reminders on weekdays, at weekends, every Monday, on a date ("on December 25") or "in 2 days". Before, these
  words were ignored without a word. For "every hour" Turtle says it can't
- "Remind me at 5", said in the afternoon, is 5 PM (it was always 5 AM); "in the afternoon" and "at night" count too, and
  "a timer for five" is five minutes. The answer names the day: "I'll wake you tomorrow at 7:00 AM"
- "Move my alarm to 8", "add 5 minutes to my timer" (before, "move" left the old alarm ringing as well)
- Several wishes in one sentence are all done: "set a timer for 5 minutes and tell me a joke", "alarms for 7, 7:10 and
  7:20", "turn off the music and the keyboard light". If one of them needs the AI, the AI gets the whole sentence. Before,
  the rest was dropped, and "set a timer for 5 minutes and screenshot" set the brightness to 5. Something Turtle has no
  command for can still be missed next to a timer or alarm ("... and order pizza")
- "Text Anna I'm late and set a timer" sends nothing: Turtle asks you to say the second part on its own
- From the phone: if only half of a message is allowed, the bot says so; "show my to-do list" is answered in words
- Corrections count: "set an alarm for 7. No, for 8"
- "Do I have an alarm for 7?" and "the alarm at 7 was too loud" no longer set an alarm
- An alarm more than half an hour late (the laptop was off) is reported, not rung
- In the nights the clocks change, a running timer keeps its real length (it rang an hour early in March and an hour late in
  October), and a daily alarm between 3 and 4 in the morning does not move by an hour for good
- "Read this" works for a long text without full stops, such as a list (before, that ended in an error)
- "Hey Turtle" to an alarm that rings while Turtle reads a long text: Turtle listens at once and no longer reads the rest first
- "Um... and..." several times in a row is no question: Turtle goes back to sleep instead of asking the AI
- "Hey Turtle" while a reminder, a routine or an answer to a menu button is spoken: Turtle stops and listens to you (before,
  it only went silent)
- When Claude is slow, the log gets one short line (before, it got all of Turtle's instructions to Claude)
- An AI answer that was cut off in the middle is spoken up to its last whole sentence (before, Turtle read the code around it
  aloud), and an empty answer is no longer silence. If a job got lost that way, Turtle says so instead of "Okay"
- With a Wi-Fi that has no internet behind it, Turtle no longer stands there in silence: the weather, the news, a web search
  or a song are given up after 10 seconds, and the offline AI starts after 2 (before, looking up a server's name alone
  could take much longer, for every question). A song it can't look up no longer opens an empty browser page
- When nothing can be saved (a full disk, a locked file), alarms, reminders, timers and calendar warnings still go off
  (before, one that came due then was lost without a word), and Turtle says so when a new reminder can't be saved
- If something goes wrong while Turtle works on an answer, it says so. Before, there was only silence
- A small AI that sends an empty field no longer leaves a note or a fact called "None"
- Turtle reads written things the way you would say them. Before, "5–10 minutes" was spoken as "510 minutes", "-3 degrees" could
  lose its minus, "$5.50" was "dollar five point five zero", "€50" was only "50", "3.5 km" was "three point five kay em", and
  "World War II" was "World War roman two". Dates, years, fractions, lists and short forms such as "Dr." are better too
- "Pause" and "play" also work while Spotify plays a song with a letter such as "ü" or "É" in its title. Looking
  at the song now takes 0.03 instead of 0.4 seconds
- Apps with special letters in their name can be opened. One app called "Müzik" would have kept Turtle from opening any app at all
- The log says on which day Turtle was started, and whether you closed it
- The calendar understands "in 3 days", "in two weeks", "from 3 to 5 pm", "Monday the 28th", "December 25 2027" and "05.01.2027".
  Before, "a lesson in 3 days at 5" was booked for the next day. It says that it can't repeat things ("every Monday"), instead of
  quietly booking only the first one. Reminders understand the full dates too
- Sums: "3,5 plus 2" gave 37 and "12,5% of 80" gave 100; both are right now. "Two hundred plus three hundred", "1.5 million
  divided by 3", "half of 250" and "the square root of 16" are answered at once too
- "Remove milk from my list" takes away the open task. With an old, finished "buy milk" on the list, that one was removed and
  the open one stayed
- Quiz: "3" is right when the answer is "three", "thirty three" is not. The security quiz also knows other right answers, such
  as "two-factor authentication" or "prepared statements". When the AI can't be reached to judge an answer, Turtle says so
  instead of "Not quite"
- "Check yourself" counts only the errors since Turtle was started, not those of last week
- Files whose names mean "password" or "secret" in Azerbaijani, Turkish, Norwegian and some other languages ("parollar",
  "passord") never leave the laptop either. A boarding pass can be sent; before, "pass" was taken for a password
- "Send me the file called taxes", "send me my homework", "send me the invoice from March" and "send me taxes.pdf" send the
  file. On the phone, "get me my CV" and "can I have my CV" work too, and "send me a picture of my screen"
- "Send that to my phone" sends the last answer, or the file that was just found
- After a screenshot, "send to my phone", "send it to me" and "send me the last screenshot" send the picture. Before, Turtle
  said that it can't send files, or sent only the words "Screenshot saved". "Take a screenshot and send it to me" works too,
  also as one of several wishes: "Open Spotify, then take a screenshot. Then send it to my Telegram". The picture waits until
  the app you opened is there
- "Say that again" also works right after a restart; before, Turtle said nothing
- The Wi-Fi check shows names with special letters correctly
- A website on your blocked list is really blocked, also when it is written as "www.tiktok.com" (then "open tiktok.com" still
  worked) or as "TikTok" among the apps. In Settings you can write "https://www.tiktok.com/@me" or "YouTube". Turtle says that
  it is on your blocked list; before, it said "that didn't work" or called your app a system tool
- An app you take off the blocked list in Settings can be opened straight away, without a restart
- When something in Settings can't be saved, it says what is wrong in plain words
- The microphone you pick is remembered by its name. Its number changes when something else is plugged in
- A reminder that comes hours late, because the laptop was off, says when it was for: "Reminder from 5:00 PM: call mom"
- "Clear the log" also clears the log of your phone messages
- "Forget my name" forgets only your name. Before, it deleted everything: all facts and all old talks
- "Forget where I live" forgets that fact, and the talks in which you said it. "Forget our conversations" deletes only the old
  talks. "Erase your memory" and "please forget everything about me" work as well; before, the AI answered these and nothing
  was deleted. When Turtle is not sure what you mean, it deletes nothing and says what to say
- "Forget everything about me" also works with a full disk; before, your name and facts stayed
- "What did we talk about last month", "this month" and "on the 5th" look at those days
- Files are found by more natural words: "notes.txt", "the taxes pdf file", "the invoice from March", "my cover letter word
  document", "search my computer for budget", and "muslum" also finds "Müslüm"
- A reminder, alarm or message for your phone is tried again for about four minutes when the connection fails, for example
  right after the laptop wakes up (before, it was lost). Answers to your phone are tried again too. If "send me a message"
  or "call my phone" never gets through, the laptop tells you
- Long messages to the bot are taken whole, up to 1,500 letters, or refused (before, everything after 500 letters was
  dropped without a word). Long notes keep their end (they were cut after 300 letters)
- "What did I miss?": the alarms and reminders that went off in the last day
- Screenshots and files to your phone: "send me a screenshot", "send my CV to my phone", `/screenshot`, `/file my CV`. Asking from the phone works only after "let my phone get my files" is said at the laptop. Programs, anything named like a password or key, and files over 49 MB are never sent
- Voice messages to the bot: speak instead of typing (up to a minute; turned into words on the laptop)
- Telegram window: switches for "phone can ask for files and screenshots" and "nudge me about old tasks"
- Mascot menu: "What did I miss?" and "Check yourself"
- Speech recognition knows the words Turtle, Telegram, Pomodoro, snooze and alarm better
- "Click Play", "like this song": presses a button by name in the window you are using (only at the laptop; delete, send, buy and similar buttons are refused). "Open Spotify and like this song" opens Spotify first
- "What's wrong on my screen?" now works
- A silent pop-up, at most once a day, about a task that has been on your list for 3 days ("stop nudging me" switches it off); calendar warnings can reach your phone too
- "What do I usually do in the morning?": counts which apps and modes you ask for, never your words
- "Check yourself" (`/check`): microphone, Telegram, internet, disk space and recent errors
- Telegram: /louder, /quieter and /previous; more ways of asking for a voice message ("send me a voice on telegram")
- Telegram contacts: say "add a Telegram contact called Anna"; Turtle gives a code, she sends it to the bot, and you can then say "send Anna a message saying I'm late" (or "a voice message"). She can only receive: nothing she writes is ever carried out, and /stop ends it. Up to 5 contacts, 20 messages an hour.
- "Call my phone" (also "call my phone and say dinner is ready"): Turtle sends its own voice to your phone as a Telegram voice message. Telegram bots cannot ring a phone, so this is the closest free way.
- Telegram: change laptop settings from the phone: volume, screen brightness, mode, keyboard light, mute, lock, screenshot, music (`/volume 30`, `/mode turbo`, `/keys red`, ...). Opening apps, typing and files stay blocked.
- Telegram: buttons and "/" commands (today, todo, add, done, remind, note, focus, status, battery, help, off); reminders set from the phone are also sent to the phone
- "Send my reminders to Telegram too": every reminder, timer and Pomodoro break also arrives on your phone, and so does one warning when the battery is at 20 percent (and "stop sending my reminders to Telegram")
- "Explain the last report": what each missing protection of your last website check means, in plain words (only at the laptop)
- "Quiz me on cybersecurity": 22 ready-made questions, no AI and no internet needed
- The security tutor (`tutor.py`): "teach me about SQL injection", "what is phishing?", "what security topics can you teach me?" (15 short lessons, offline and the same every time)
- The practice lab (`lab.py`): "start the practice lab" opens a deliberately weak website that exists only on this laptop. Five tasks (a secret header, a file nobody meant to show, script injection, SQL injection, a default password) with hints, flags and an explanation of the fix. It listens on 127.0.0.1 only, answers only to the local address, and has no access to your files
- "Cybersecurity news" (or "tech news"): three short headlines, read out loud and never run as commands
- "How long did I focus this week?" and "what is filling my disk?" (free space and the biggest folders; it only looks, never deletes)
- The tests run on GitHub for every change (the wake-word and voice-model tests only run on your laptop)
- Two commands in one go: "Cancel the focus mode. Put the timer for five minutes."
- Timers said the natural way: "put the timer for the five minutes", "start a five minute timer"
- "How is my laptop doing?" answers in about 0.7 seconds instead of 2.2
- "What version are you?"; `requirements.txt` now has the exact tested versions
- Timed routines: "start study mode every day at 7 pm", and "stop the timed study mode"
- To-do list (with a desktop widget) and a calendar that warns you 15 minutes before an event
- Read, summarise, explain or translate text you copied
- Find and open your own files
- Screen helper: reads the window in front and explains errors
- Translator and study quiz
- Natural voices (Kokoro); the British butler is the new default
- Notes, sums, focus timer and jokes
- Pomodoro method: focus and break rounds
- Website security checker: asks for permission, reports protections and possible known weaknesses
- Laptop security: "is my laptop safe?", vulnerability check, nearby Wi-Fi, devices on your network
- Telegram bot: ask Turtle from your phone, safe jobs only
- New dashboard: your laptop, the T.U.R.T.L.E. emblem and your day, with mode buttons
- Mascot: sleeps inside its shell, waves, swims, stretches, celebrates
- MIT license, contributing guide, version history and project to-do list

- Long-term memory: Turtle keeps every conversation on the laptop and finds the right one when you ask; "forget that" removes the last one

**Changed**
- When Turtle asks you something (your username, a city), it takes your next words as the answer, even if they contain "Turtle"
- The small window shows what Turtle heard, which brain answered, a Stop button, and why nothing happened ("I didn't catch that")
- The mascot shows what it is saying in its bubble, with sound waves
- Turtle's voice no longer breaks up in the middle of words while it double-checks for "Hey Turtle"
- Keyboard colours now work on newer ASUS keyboards (tested on a ROG Strix G16 G614FM)
- The offline AI no longer starts a random job after "nope" or "cool"
- Instant answers for more wordings: "no thanks", "tell me the time", "turn up the volume", "set timer 5 minutes", "turn on the next music", "read my note"
- "Delete that note" deletes the note you just added
- "Delete my notes" asks which to delete instead of saying it can't, and "nodes" is heard as "notes"
- Turtle stops listening when you stop talking, even with music or a video playing (it was waiting up to 20 seconds)
- Better hearing: a bigger speech model for commands (105 instead of 78 of 144 noisy test commands exactly right, about one second slower)
- Turtle's window and mascot have a new, more realistic look
- Follows a conversation for 12 questions and 20 minutes, and remembers 2,000 facts instead of 50
- Each question to Claude is about 1,900 tokens smaller, also in the mini chat widget: Turtle no longer sends your Claude Code
  plugins and memory notes along, which uses less of your Claude limit

## 0.4.0 - 2026-12-18
- Mascot, routines ("work mode"), morning briefing, and stopping Turtle with your voice
- Fixed commands that were misunderstood

## 0.3.0 - 2026-12-17
- Settings window, memory, keyboard lights, laptop modes, and a penetration test

## 0.2.0 - 2026-12-17
- New design, dashboard, widgets, voice ID, music, apps and laptop control

## 0.1.1 - 2026-12-16
- Videos and background talk no longer wake Turtle

## 0.1.0 - 2026-12-16
- First version: a free voice assistant for Windows that also works offline
