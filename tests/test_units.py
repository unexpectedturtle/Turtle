"""tests/test_units.py - "10 miles to kilometers" is answered at once, and nothing else is taken for it."""

import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import brain
import tools
import units

for asked, wanted in (
        ("10 miles to kilometers", "10 miles is about 16.09 kilometers."), ("Convert 10 miles to km.", "10 miles is about 16.09 kilometers."),
        ("What's 5 km in miles?", "5 kilometers is about 3.11 miles."), ("how many feet are in a mile", "1 mile is 5,280 feet."),
        ("How many ounces are in a pound?", "1 pound is 16 ounces."), ("what is 70 degrees fahrenheit in celsius", "70 degrees Fahrenheit is 21.1 degrees Celsius."),
        ("20 degrees in fahrenheit", "20 degrees Celsius is 68 degrees Fahrenheit."), ("minus 40 celsius in fahrenheit", "-40 degrees Celsius is -40 degrees Fahrenheit."),
        ("1 celsius in fahrenheit", "1 degree Celsius is 33.8 degrees Fahrenheit."), ("20°C to F", "20 degrees Celsius is 68 degrees Fahrenheit."),
        ("5 foot 10 in centimeters", "5 feet 10 inches is 177.8 centimeters."), ("5 feet 10 inches to cm", "5 feet 10 inches is 177.8 centimeters."),
        ("how much is 80 kilos in pounds", "80 kilograms is about 176.37 pounds."), ("two and a half miles in kilometres", "2.5 miles is about 4.02 kilometers."),
        ("half a mile in meters", "0.5 miles is about 804.67 meters."), ("1,500 meters in miles", "1,500 meters is about 0.932 miles."),
        ("how many minutes are in 3 hours", "3 hours is 180 minutes."), ("how many seconds in a day", "1 day is 86,400 seconds."),
        ("2 gallons in liters", "2 US gallons is about 7.57 liters."), ("8 ounces in milliliters", "8 fluid ounces is about 236.59 milliliters."),
        ("100 km/h in mph", "100 kilometers per hour is about 62.14 miles per hour."), ("a hundred miles in kilometers", "100 miles is about 160.93 kilometers."),
        ("one kilometer in miles", "1 kilometer is about 0.621 miles."), ("1000 kilometers to meters", "1,000 kilometers is 1,000,000 meters."),
        ("1000 kilometers in feet", "1,000 kilometers is about 3,280,839.9 feet."), ("100 hectares in square feet", "100 hectares is about 10,763,910.42 square feet."),
        ("1.609 km in miles", "1.609 kilometers is about 1 mile."), ("37.45 celsius to fahrenheit", "37.45 degrees Celsius is 99.4 degrees Fahrenheit."),
        ("-300 celsius in fahrenheit", "Nothing can be that cold.")):
    assert units.answer(asked) == wanted, (asked, units.answer(asked))
    quick = tools.quick_reply(asked)
    assert quick and quick[1] == [{"type": "answer", "text": wanted}] or quick and quick[0] == wanted, (asked, quick)

# not a question about units, or two kinds that don't fit together: not answered here
for other in ("10 miles", "how many miles did I run", "10 pounds to euros", "5 kilos in meters", "10 miles to London", "set a timer for 10 minutes", "remind me in 2 hours",
              "how far is 10 miles", "10 miles to miles", "put 5 minutes in the timer", "what is the time in 2 hours", "how many days until 5 March", "add 2 liters of milk to my list",
              "10 in", "a to b", "is 10 miles to kilometers hard", "5 celsius 3 in fahrenheit", "how many pounds in 5 dollars", "", "in", "1 m in", "how many feet do I have",
              "take a note: 10 miles to kilometers", "wake me up in 8 hours", "20 minutes to 5", "how many hours in the gym"):
    assert units.answer(other) is None, (other, units.answer(other))
assert tools.quick_reply("remind me in 2 hours to call mom")[1][0]["type"] == "set_reminder"
assert tools.quick_reply("take a note: 10 miles to kilometers")[1][0]["type"] == "note"

# odd words and huge numbers never stop it
for odd in ("9" * 400 + " miles in km", "0 miles in km", "0.0000000001 mm in miles", "a a in a", "and " * 200 + "5 km in miles", "\ud83d 5 km in miles", "how many " * 50):
    units.answer(odd)

# every unit converts to its own kind and back
for name, kind, size, words in units._TABLE:
    for other, other_kind, _, _ in units._TABLE:
        if kind == other_kind and name != other:
            assert units.answer(f"5 {name.lower()} in {other.lower()}"), (name, other)

# "clear my reminders" understood by the AI: the alarms and timers stay there too; "everything" still means everything
for said, left in (("could you get rid of those reminders please", 2), ("please wipe every alarm, timer and reminder I have", 0),
                   ("could you get rid of all those alarms and reminders", 1), ("could you get rid of all my reminders but keep my alarms", 3),
                   ("could you get rid of all my reminders but keep my alarms and timers", 3), ("wipe everything except my alarms please", 3), ("get rid of my reminders, don't touch my alarms", 3),
                   ("I do not need my reminders any more, wipe them", 2)):
    mine = tools.Reminders()
    mine.items = []
    mine.add("call Mom", minutes=60)
    mine.add("Wake up! It's your alarm", minutes=90)
    mine.add("your 10 minute timer is done", minutes=10)
    turtle = brain.Brain(mine)
    turtle.ask = lambda prompt, system=None: {"say": "", "actions": [{"type": "clear_reminders"}]}
    turtle.handle(said)
    assert len(mine.items) == left, (said, mine.items)
print("test_units ok")
