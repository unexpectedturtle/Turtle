"""Impossible numbers ("remind me in 99999999999 days"), said or written: an answer or the AI, never an error."""
import time

import isolate  # noqa: F401  (throwaway data folder)
import agenda
import brain
import config
import tools

NUMBERS = ("3000000", "99999999999", "9" * 400, "0", "-5", "1e999", "999999999999999999999.5", "\u0663", "\u00b2", "\u00bd", "\uff15")
SENTENCES = ("remind me in {} days to call mom", "remind me in {} weeks to call mom", "remind me in {} minutes to call mom", "remind me at {} to call mom", "remind me on december {} at 5 to call mom",
             "set a timer for {} minutes", "set an alarm for {}", "volume {}", "dentist in {} days at 5", "add dentist in {} weeks to my calendar", "what day is it in {} days", "how many days until december {}",
             "what is {} plus {}", "{} miles to kilometers", "what is 2 to the power of {}", "roll {} dice", "focus for {} minutes", "guard for {} hours", "snooze {} minutes", "move my alarm by {} minutes",
             "move my alarm {} days later", "delete note {}", "set the morning report to {}", "film a {} second video", "what year is it in {} years", "{} days from now", "{} weeks ago", "what day was it {} days ago")
wrong = []
for remote in (False, True):
    for sentence in SENTENCES:
        for number in NUMBERS:
            said = sentence.replace("{}", number)
            reminders = tools.Reminders(config.DATA_DIR / "huge.json")
            reminders.items = [{"text": "Wake up! It's your alarm", "due": time.time() + 9000}]
            one = brain.Brain(reminders)
            one.remote = one.control = remote
            one.ask = lambda *a, **k: {"say": "I don't know.", "actions": []}
            try:
                assert one.handle(said)[0]
            except Exception as error:
                wrong.append((said[:50], type(error).__name__, str(error)[:60]))
assert not wrong, wrong
# the question "When should I remind you?" takes no such answer either
for number in NUMBERS:
    reminders = tools.Reminders(config.DATA_DIR / "huge.json")
    reminders.items = []
    one = brain.Brain(reminders)
    one.ask = lambda *a, **k: {"say": "I don't know.", "actions": []}
    one.handle("Remind me to call Mom")
    one.handle(f"in {number} days")
    assert not reminders.items, (number, reminders.items)
assert not [e for e in agenda.events() if e["date"] > "2100"], agenda.events()

print("huge numbers: ok")
