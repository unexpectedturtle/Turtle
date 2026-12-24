"""Ordinary talk, questions and refusals must never set off an action directly: at most the AI gets them."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import tools
import units

TALK = """I was late because my alarm didn't ring
my brother wakes up at seven every day
what does shutdown mean
how do I shut down a nuclear reactor
tell me how volume is measured
why is the volume of a sphere four thirds pi r cubed
what is the brightness of the sun
who opened the first restaurant in Paris
I closed my bank account yesterday
what happens when you delete a file
is it safe to restart a computer during an update
how do I take a screenshot on a mac
what is a note in music
who wrote the song let it go
when was spotify founded
what is the best way to open a bottle
I love playing football
let's play a game
how long does it take to play chess
what is google
why did youtube get so popular
do I need to lock my door at night
how do timers work
what is a reminder
how many minutes are in a day
the meeting was moved to friday
I had a call with my mom
what is the calendar of the maya
tell me about the history of telegram
who invented the keyboard
how do keyboard lights work
what is dark mode good for
is night light good for the eyes
I can't sleep
turn left or right at the light
I lost my phone yesterday
what should I add to my soup
I need to buy a new laptop
how do I clean my screen
why is my battery draining fast
what does mute mean
can you explain what a window function is
stop signs are red
the next song was my favorite
pause means to stop for a moment
my friend said open the door
he told me to turn off the lights
should I turn off my computer every night
what would happen if I deleted system32
don't shut down the computer
don't open spotify
do not turn the volume up
never lock my laptop
don't set an alarm
please don't play music
I don't want you to close chrome
don't delete my notes
don't remind me about it
forget it
is chrome open
did you set the alarm
have you locked the laptop
who sent a message to Anna
write a poem about shutting down
explain sleep mode
what's the difference between sleep and shut down
spell volume""".splitlines()

REFUSED = """don't set an alarm for 7
do not wake me up at 7 tomorrow
don't play music
please don't open spotify
never set the volume to 100
don't mute the laptop
don't pause the music
don't search google for pizza
don't change the keyboard colour to red
don't add milk to my list
don't take a screenshot
please don't take a note
don't cancel my alarms
don't delete my reminders
don't clear my to-do list
don't check my laptop for vulnerabilities
don't send my phone a message saying hi
don't start a focus timer
don't remove party from my calendar
don't add dentist to my calendar tomorrow at 3 pm
don't call me Bob
he said play some music
my brother told me to set an alarm for 7
I don't want to open chrome
I don't need a timer for 5 minutes
don't type hello
don't click ok
don't tidy my downloads
don't start study mode
don't translate this""".splitlines()

ORDERS = """play music
open spotify
set an alarm for 7
remind me at 5 to eat
turn the volume up
turn off the keyboard light
take a screenshot
lock the laptop
clear my to-do list
start a focus timer
add milk to my to-do list
take a note buy milk
cancel my alarms
move my alarm to 8
set a timer for 5 minutes and play music
check my laptop for vulnerabilities
search google for pizza
send my phone a message saying hi""".splitlines()
NO = ("don't {}", "please don't {}", "I didn't say {}", "I said don't {}", "I told you not to {}", "why did you {}", "can you not {}", "you don't have to {}",
      "stop, don't {}", "Anna said {}", "my best friend said {}", "what happens if I {}", "he wants me to {}", "I'm not going to {}", "{}. No, don't.")
REFUSED += [no.format(order) for order in ORDERS for no in NO]

wrong = []
for sentence in TALK + REFUSED + [s.replace("'", "\u2019") for s in REFUSED] + [s.capitalize() + "." for s in REFUSED]:
    reply = tools.quick_reply(sentence)
    if reply and reply[1] and reply[1] != [{"type": "sleep"}] and units.answer(sentence) is None:       # "stop, don't ..." may end the talk; "how many minutes are in a day" is answered
        wrong.append((sentence, reply[1]))
assert not wrong, "\n".join(map(str, wrong))

# but these are orders, whatever word they start with
for sentence, kind in (("never mind", "sleep"), ("don't move", "mascot"), ("don't send my reminders to telegram", "telegram"), ("don't let my phone get my files", "telegram"),
                       ("turn off the keyboard light", "laptop"), ("can you make the keyboard red", "laptop"), ("what\u2019s on my calendar tomorrow", "calendar")):
    assert tools.quick_reply(sentence)[1][0]["type"] == kind, sentence
assert tools.quick_reply("what\u2019s the time")[0].startswith("It's")
# an order next to something else is still an order; a title may contain a "don't"
for sentence, wanted in (("I can't see, make it brighter", "brightness_change"), ("Don't set an alarm for 7, set a timer for 5 minutes", "5.0"), ("No, I said play music", "play_music"),
                         ("I'm not tired, play music", "play_music"), ("I couldn't hear you, turn the volume up", "volume_up"), ("No, set an alarm for 8", "'8'"),
                         ("wake me up at 7 because my mom said so", "'7'"), ("I haven't eaten, remind me to eat in 20 minutes", "20.0"), ("play don't stop me now", "don't stop me now"),
                         ("text Anna don't wait for me", "don't wait for me"), ("remind me not to forget the keys at 5 pm", "don't forget the keys")):
    assert wanted in str(tools.quick_reply(sentence)), (sentence, tools.quick_reply(sentence))
for sentence in ("don't forget to remind me at 5 pm to call mom", "please don't let me forget to call mom at 5 pm", "don\u2019t let me forget to call mom at 5 pm"):
    action = tools.quick_reply(sentence)[1][0]
    assert (action["text"], action["at"]) == ("call mom", "5 pm"), (sentence, action)
print(f"just talking: ok ({len(TALK) + len(REFUSED)} sentences)")
