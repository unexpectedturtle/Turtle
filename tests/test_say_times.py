"""tests/test_say_times.py - times and dates are said the way they are."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import brain
import tools

thinker = brain.Brain(tools.Reminders())
thinker.ask = lambda *a, **k: {"say": "AI", "actions": []}
for words, answer in (("set a timer for a minute and a half", "Timer set for 1 minute and 30 seconds."), ("set a timer for 1 second", "Timer set for 1 second."),
                      ("set a timer for 5 minutes", "Timer set for 5 minutes."), ("set a timer for 1 hour and 20 minutes", "Timer set for 80 minutes.")):
    assert thinker.handle(words)[0] == answer, (words, thinker.last_said)
thinker.reminders.items = []
thinker.handle("set a timer for 12 minutes and 20 seconds")
assert "second" not in thinker.handle("how long is left")[0]
for words in ("remind me yesterday at 5 to laugh", "wake me up yesterday", "remind me at 5 pm yesterday to laugh"):
    thinker.reminders.items = []
    assert "in the past" in thinker.handle(words)[0] and not thinker.reminders.items, words
for words in ("remind me at 5 to call yesterday's caller", "remind me to finish yesterday's work at 5"):
    thinker.reminders.items = []
    thinker.handle(words)
    assert len(thinker.reminders.items) == 1 and "yesterday's" in thinker.reminders.items[0]["text"], words
assert ", 20" in thinker.handle("remind me in 100000 hours to laugh")[0]          # another year: say which
print("say times ok")
