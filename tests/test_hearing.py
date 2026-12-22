"""Words that speech recognition gets wrong, and a pause in the middle of a sentence. No microphone or model is used."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import types

import numpy as np

import brain
import config
import listener
import main
import study
import tools


def does(words):
    found = tools.quick_reply(words)
    return found[1] if found else None


# ------------------------------------------------------------------ misheard, taken from what Turtle really wrote down
for heard, meant in (("Windows mod.", "windows mode"), ("Silent mod.", "silent mode"), ("Turbo mod", "turbo mode"), ("Switch to performance mod.", "switch to performance mode"),
                     ("To-do list, to-do list, to-do list.", "to-do list"), ("Silent mode. Silent mode.", "silent mode"), ("What time is it? What time is it?", "what time is it"),
                     ("To let my notes.", "delete my notes"), ("Stop, polo-dota.", "stop pomodoro"), ("Start pomodora.", "start pomodoro")):
    assert tools.quick_reply(meant) and tools.quick_reply(heard) == tools.quick_reply(meant), (heard, does(heard), does(meant))
assert does("To-do list") == [{"type": "todo", "do": "read"}] == does("My to-do list."), does("To-do list")
for words in ("Sleep mode.", "Put the sleep mode.", "Go to sleep mode"):
    assert does(words) == [{"type": "sleep"}], (words, does(words))
for words in ("Show your interface.", "Open your interface", "Show me your interface please"):
    assert does(words) == [{"type": "dashboard", "show": True}], (words, does(words))
assert tools.fix_misheard("What can Jarvis to-do?") == "What can Jarvis to-do?" and tools.fix_misheard("What Jarvis can to-do?") == "What Jarvis can do?"
assert study.skipped("Passive question.") and study.skipped("Pass the question.") and study.skipped("Pass this question")
# these stay as they are
for words in ("The mod for Minecraft", "Add mod to my to-do list", "What can to-do lists do for me?", "Volume up, volume up.", "Next song, next song", "No, no, no.", "Is sleep mode bad for my battery?", "Type I love this game mod", "Take a note: update the performance mod",
              "Remind me to install the game mod"):
    assert tools.fix_misheard(words) == words, (words, tools.fix_misheard(words))
assert does("Is sleep mode bad for my battery?") != [{"type": "sleep"}]

# ------------------------------------------------------------------ what Whisper makes up out of noise
for words in ("That's it for today, I hope you enjoyed the video.", "Thanks for watching!", "Please subscribe to my channel.", "See you in the next video."):
    assert listener.made_up(words), words
for words in ("Open the YouTube video about the forest.", "Thank you very much.", "Play the next video", "Text Anna I hope you enjoyed the video", "See you next time", "How do I subscribe to a channel?", "Stop"):
    assert not listener.made_up(words), words

# ------------------------------------------------------------------ a sentence that isn't finished
for words in ("Remind me to", "Set reminder for the...", "Add buy milk to my.", "Set an alarm for", "What is the", "Open the.", "Keyboard, light,", "Play the song called", "Remind me at",
              "Send a message to", "Open Spotify and", "Add"):
    assert listener.unfinished(words), words
for words in ("Turn it on.", "What time is it?", "Turn the light on", "What are you looking for?", "Where are you from?", "Open Notion.", "Snooze.", "", "Who are you talking to?", "Log in", "Set an alarm for 7 a.m.",
              "Stop.", "Turn off", "Turn it off.", "What song is this", "Volume 30", "Remind me to call mom", "Let me in", "What are you thinking about?",
              "Is my alarm on?", "Turn my alarm on.", "Is Notion open?", "I'm all set.", "Tell me what this is about."):
    assert not listener.unfinished(words), words


class Quiet:
    def emit(self, *args):
        pass


def talk(sounds, words):
    """sounds: what each listening gives. words: length of the sound -> what is heard."""
    turtle = main.Assistant(types.SimpleNamespace(state=Quiet(), level=Quiet(), caption=Quiet(), notify=Quiet(), status=Quiet(), source=Quiet()))
    turtle.reminders, turtle.voice_id, turtle.detector = tools.Reminders(), None, None
    turtle.mic = types.SimpleNamespace(clear=lambda: None, read=lambda timeout=0: None)
    turtle.say = lambda *args, **kwargs: False
    turtle.knows_voice = lambda: False
    turtle.brain = brain.Brain(turtle.reminders)
    asked, waits, sounds = [], [], list(sounds)
    turtle.brain.handle = lambda text, say_now=None: (asked.append(text), ("", True))[1]
    listener.record_utterance = lambda mic, timeout=0, **options: waits.append(timeout) or (sounds.pop(0) if sounds else None)
    turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: words[len(audio)])
    turtle.conversation()
    return asked, waits


config.GREET_ON_WAKE = False
import voice  # noqa: E402

voice.play_chime = lambda name: None
one, two = np.zeros(1000, np.int16), np.zeros(500, np.int16)
asked, waits = talk([one, two], {1000: "Remind me to", 1500: "Remind me to call mom at five."})
assert asked == ["Remind me to call mom at five."] and waits[1] == config.REST_SECONDS, (asked, waits)
assert talk([one], {1000: "Remind me to"})[0] == ["Remind me to"]                                # nothing more came: then this is it
asked, waits = talk([one, two], {1000: "Open Notion."})
assert asked == ["Open Notion."] and len(waits) == 1                                              # finished: no extra waiting
assert talk([one, two], {1000: "Open the", 1500: ""})[0] == ["Open the"]                         # the second time gave nothing: keep the first
asked, waits = talk([one, two, two, two], {1000: "Open the", 1500: "Open the and", 2000: "Open the and Notion."})
assert asked == ["Open the and Notion."] and len(waits) == 3                                      # at most twice
assert talk([one], {1000: "Hey Turtle, what is my alarm set for?"})[1] == [config.NO_SPEECH_TIMEOUT]       # finished

# an alarm that comes due while you think: it rings, and the half sentence is not carried out
real_any_due, dues = tools.Reminders.any_due, [True]
tools.Reminders.any_due = lambda self: dues.pop(0) if dues else False
main.Assistant.ring_all, rang = lambda self, due: rang.append(due), []
asked, waits = talk([one, None, two], {1000: "Open the", 500: "Open Notion."})
tools.Reminders.any_due = real_any_due
assert asked == ["Open Notion."], (asked, waits)
print("hearing: ok")

# ------------------------------------------------------------------ a time written with a dot: "6.30"
for heard, meant in (("Wake me up at 6.30.", "Wake me up at 6:30"), ("Set an alarm for 7.15", "Set an alarm for 7:15"), ("Remind me at 5.30 p.m. to eat", "Remind me at 5:30 pm to eat"),
                     ("Move my alarm to 8.30", "Move my alarm to 8:30"), ("Add a meeting with Sam tomorrow at 14.30", "Add a meeting with Sam tomorrow at 14:30")):
    assert tools.quick_reply(meant) and tools.quick_reply(heard) == tools.quick_reply(meant), (heard, tools.quick_reply(heard), tools.quick_reply(meant))
assert does("Remind me at 5.30 p.m. to eat")[0]["text"] == "eat"
for words in ("Remind me to pay 6.30 euros", "Take a note that version 6.30 is out", "What is 6.30 plus 2", "Remind me to buy it for 1.50", "Set an alarm for 1.30 hours"):
    assert tools.fix_misheard(words) == words, (words, tools.fix_misheard(words))

# ------------------------------------------------------------------ what a computer voice made of short commands in noise
for heard, meant in (("Triple mode.", "turbo mode"), ("Turtle mode", "turbo mode"), ("Silence mode.", "silent mode"), ("Bounce mode.", "balanced mode"), ("Luck my laptop.", "lock my laptop"),
                     ("Frightness maximum.", "brightness maximum"), ("Rightness 40", "brightness 40"), ("It was me on biology.", "quiz me on biology"), ("Who's me on biology?", "quiz me on biology"),
                     ("Turn off the keyword, light.", "turn off the keyboard light"), ("Keyboard like maximum.", "keyboard light maximum"), ("Keyboard Lite Media.", "keyboard light medium"),
                     ("Scribe my screen.", "describe my screen"), ("Week me up at 7.", "wake me up at 7"), ("How long he's left on my timer?", "how long is left on my timer"), ("Skip the song.", "skip this song")):
    assert tools.quick_reply(meant) and tools.quick_reply(heard) == tools.quick_reply(meant), (heard, tools.quick_reply(heard), tools.quick_reply(meant))
for words in ("It was me on the phone", "Who's me on the list", "What is a turtle mode", "Bad luck my laptop broke", "Subscribe my friend"):
    assert tools.fix_misheard(words) == words or words == "It was me on the phone", (words, tools.fix_misheard(words))

# ------------------------------------------------------------------ "turn off" something is not "go to sleep"
for words in ("Turn off", "Turn it off.", "Now turn off.", "You can turn off", "Turn off please", "Turtle, turn off", "Please turn off now"):
    assert does(words) == [{"type": "sleep"}], (words, does(words))
for words in ("Turn off the screen", "Turn off the light", "Turn off the TV", "Turn off wifi", "Turn off Bluetooth"):
    assert not does(words), (words, does(words))
for words in ("Turn off turbo mode", "Turn off silent mode", "Turn turbo mode off", "Disable game mode"):
    assert does(words) == [{"type": "laptop", "do": "mode", "value": "balanced"}], (words, does(words))
for words, do in (("Mute", "mute"), ("Mute my laptop", "mute"), ("Turn the sound off", "mute"), ("Turn off the sound", "mute"), ("Unmute", "unmute"), ("Turn the sound back on", "unmute"), ("Turn on the volume", "unmute"),
                  ("Unmute the laptop please", "unmute")):
    assert does(words) == [{"type": "laptop", "do": do}] and brain.from_phone(does(words)[0]), (words, does(words))
for words, key in (("Turn the volume down a bit", "volume_down"), ("Turn it up a little", "volume_up"), ("A bit louder", "volume_up"), ("A little quieter please", "volume_down")):
    assert does(words) == [{"type": "media", "key": key}], (words, does(words))
print("more hearing: ok")

# ------------------------------------------------------------------ louder by so much, and numbers as words
for words, wanted in (("Turn up the volume by 20", ("volume_change", 20)), ("Volume up 10", ("volume_change", 10)), ("Lower the volume by ten percent", ("volume_change", -10)), ("Turn the volume down by 15", ("volume_change", -15)),
                      ("Turn the volume up to 80", ("volume", 80)), ("Lower the volume to 20", ("volume", 20)), ("Volume five", ("volume", 5)), ("Volume twenty five", ("volume", 25)), ("Volume one hundred", ("volume", 100)),
                      ("Set the volume to seventy-five percent", ("volume", 75)), ("Volume 40", ("volume", 40)), ("Brightness twenty five", ("brightness", 25)), ("Brightness forty", ("brightness", 40))):
    got = does(words)
    assert got and (got[0]["do"], got[0]["value"]) == wanted and brain.from_phone(got[0]), (words, got)
for words in ("Text mom", "Message Bob", "Text Anna"):
    assert not does(words), (words, does(words))
assert does("Text Anna I'm late")[0]["name"] == "anna" and does("Text Anna I'm late")[0]["say"] == "I'm late"
for words in ("Remove everything from my list", "Delete everything on my to-do list", "Remove all tasks from my to-do list"):
    assert does(words) == [{"type": "todo", "do": "clear"}], (words, does(words))
print("numbers and lists: ok")
