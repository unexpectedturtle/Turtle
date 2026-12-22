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
for words in ("The mod for Minecraft", "Add mod to my to-do list", "What can to-do lists do for me?", "Volume up, volume up.", "Next song, next song", "No, no, no.", "Is sleep mode bad for my battery?"):
    assert tools.fix_misheard(words) == words, (words, tools.fix_misheard(words))
assert does("Is sleep mode bad for my battery?") != [{"type": "sleep"}]

# ------------------------------------------------------------------ what Whisper makes up out of noise
for words in ("That's it for today, I hope you enjoyed the video.", "Thanks for watching!", "Please subscribe to my channel.", "See you in the next video."):
    assert listener.made_up(words), words
for words in ("Open the YouTube video about the forest.", "Thank you very much.", "Play the next video", "How do I subscribe to a channel?", "Stop"):
    assert not listener.made_up(words), words

# ------------------------------------------------------------------ a sentence that isn't finished
for words in ("Remind me to", "Set reminder for the...", "Add buy milk to my.", "Set an alarm for", "What is the", "Open the.", "Keyboard, light,", "Play the song called", "Remind me at",
              "Send a message to", "Open Spotify and", "Turtle, add"):
    assert listener.unfinished(words), words
for words in ("Turn it on.", "What time is it?", "Turn the light on", "What are you looking for?", "Where are you from?", "Open Notion.", "Snooze.", "", "Who are you talking to?", "Log in", "Set an alarm for 7 a.m.",
              "Stop.", "Turn off", "Turn it off.", "What song is this", "Volume 30", "Remind me to call mom", "Let me in", "What are you thinking about?"):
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
print("hearing: ok")
