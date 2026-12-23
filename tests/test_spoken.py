"""How written things are said out loud: units, money, dates, dashes, lists, names, signs."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import time

import clip
import voice

SAID = {
    # a minus and a long dash must never disappear: "5–10 minutes" was read as "510 minutes"
    "-3 degrees outside.": "minus 3 degrees outside.", "It's \u22125 now.": "It's minus 5 now.", "A low of -11.": "A low of minus 11.",
    "Wait 5\u201310 minutes.": "Wait 5 to 10 minutes.", "Wait 5 \u2013 10 minutes.": "Wait 5 to 10 minutes.", "pages 3-5": "pages 3 to 5",
    "10 - 5 = 5": "10 minus 5 = 5", "This is good \u2014 very good.": "This is good, very good.", "word\u2014word": "word, word", "good - very good": "good, very good",
    "Hello. \u2014 Bob": "Hello. Bob", "\u2014 Hello": "Hello", "the Paris\u2013London train": "the Paris to London train", "from 1914\u20131918": "from 19 14 to 19 18",
    "10:00\u201311:30": "10 o'clock to 11:30", "a 50-50 chance": "a 50 50 chance", "a well\u2011known 5-year-old, COVID-19": "a well-known 5-year-old, COVID-19",
    # money
    "\u20ac50": "50 euros", "50 \u20ac": "50 euros", "That's $5.50.": "That's 5 dollars and 50 cents.", "$1": "1 dollar", "$0.99": "99 cents", "\u00a320": "20 pounds",
    "$1,000": "1,000 dollars", "$5 million": "5 million dollars", "$5M": "5 million dollars", "a $5 million deal": "a 5 million dollar deal", "\u20bc5": "5 manat",
    "50 USD": "50 dollars", "5 AZN": "5 manat", "$5-$10": "5 dollars to 10 dollars", "-$5": "minus 5 dollars",
    # units
    "3.5 km": "3.5 kilometres", "1 km": "1 kilometre", "70kg": "70 kilograms", "120 km/h": "120 kilometres an hour", "It's 5 ft tall.": "It's 5 feet tall.",
    "16 GB of RAM, e.g. this": "16 gigabytes of RAM, for example this", "50 MB/s": "50 megabytes per second", "65 W": "65 watts", "a 10 km run": "a 10 kilometre run",
    "a 6 ft man": "a 6 foot man", "a 20-min walk": "a 20 minute walk", "a $5 note": "a 5 dollar note", "5 m\u00b2": "5 square metres",
    "x\u00b2 + 10^3": "x squared + 10 cubed", "in 5 min. or 2 hrs": "in 5 minutes or 2 hours", "25\u00b0C & sunny": "25 degrees and sunny", "1\u00b0": "1 degree",
    "a 5G phone": "a 5G phone", "an iPhone 5s": "an iPhone 5s", "3 \u00d7 4": "3 times 4", "1920x1080": "1920 by 1080", "4x faster": "4 times faster",
    "1/2 cup": "half cup", "3/4 full": "three quarters full", "1 1/2 cups": "1 and a half cups", "2\u00bd": "2 and a half", "24/7": "24 7", "and/or": "and or",
    # days, times and years
    "It's 3:00 PM.": "It's 3 PM.", "at 5 p.m. we go": "at 5 PM we go", "at 5 p.m. Then": "at 5 PM. Then", "It's 7:00 now.": "It's 7 o'clock now.", "at 19:00": "at 7 PM",
    "at 10:05 AM": "at 10:05 AM", "won 3:2": "won 3 to 2", "on 2026-12-18": "on 18 December 2026", "18.12.2026": "18 December 2026", "12/18/2026": "18 December 2026",
    "Dec 18, 2026": "December 18, 2026", "in 1999": "in 19 99", "since 1905": "since 19 oh 5", "in 1800": "in 18 hundred", "in 2026": "in 2026", "in 1500 shops": "in 1500 shops",
    "the 1990s": "the 19 nineties", "the '80s": "the eighties", "the 2020s": "the 20 twenties", "version 3.2.1": "version 3.2.1",
    # names and short forms
    "Dr. Smith and Mr. Lee": "Dr Smith and Mr Lee", "on Main St. in Baku": "on Main Street in Baku", "St. Petersburg": "St Petersburg", "the U.S. army": "the US army",
    "in the U.S.": "in the US.", "J.K. Rowling": "JK Rowling", "George W. Bush": "George W Bush", "the No. 1 song": "the number 1 song", "No. 5 is left": "No. 5 is left",
    "#1 song in C#": "number 1 song in C sharp", "World War II": "World War 2", "Henry VIII": "Henry the 8th", "Elizabeth II": "Elizabeth the 2nd", "I am V": "I am V",
    "I'm T.U.R.T.L.E.": "I'm Turtle.", "M\u0259mm\u0259d in G\u0259nc\u0259": "Mammad in Ganca", "CO\u2082 and the FAQ": "C O 2 and the frequently asked questions",
    # signs, links, lists
    "**Bold** and https://example.com \U0001f389 done": "Bold and done", "[the site](https://example.com) is up": "the site is up", "<b>bold</b> move": "bold move",
    "test_main_loop _now_": "test main loop now", "x < 5 and y > 3": "x is less than 5 and y is more than 3", "Baku \u2192 London": "Baku to London", "~5 minutes": "about 5 minutes",
    "Well\u2026 maybe": "Well... maybe", "Steps:\n1. Open it\n2. Close it": "Steps: 1, Open it. 2, Close it", "You need:\n- milk\n- 5 eggs": "You need: milk. 5 eggs",
    "- 5 eggs\n- milk": "5 eggs. milk", "Two steps. 1. Open it. 2. Close it.": "Two steps. 1, Open it. 2, Close it.", "| a | b |": "a, b",
    "\u041f\u0440\u0438\u0432\u0435\u0442. It sounds like: pree-vyet.": "It sounds like: pree-vyet.", "don\u2019t \u201cstop\u201d": "don\u2019t \u201cstop\u201d", "": "", "\U0001f389": "", "...": "",
}
wrong = {written: voice.clean_for_speech(written) for written, said in SAID.items() if voice.clean_for_speech(written) != said}
assert not wrong, "\n" + "\n".join(f"{ascii(w)}: said {ascii(got)}, should be {ascii(SAID[w])}" for w, got in wrong.items())

# what has been said once is not changed by a second cleaning (long texts pass through twice)
for said in SAID.values():
    assert voice.clean_for_speech(said) == said, said

# copied lists: each point is its own sentence, and the numbers stay with their point
assert clip.for_reading("To do\n- milk\n- eggs") == "To do. milk. eggs."
assert clip.pieces(clip.for_reading("Steps:\n1. Open it\n2. Close it")) == ["Steps: 1, Open it. 2, Close it."]
assert clip.for_reading("one line\nthat goes on") == "one line that goes on."
assert clip.for_reading("# News\n\nSee [the site](https://a.b/c) or https://a.b/c\n\n=====\nC# is < 5") == "# News. See the site or a link. C# is < 5."
steps = " ".join(f"{n}. Do the thing with number {n} slowly." for n in range(1, 40))
assert not any(part.split()[-1].rstrip(".").isdigit() for part in clip.pieces(steps)), "a number was cut off from its step"
assert voice.clean_for_speech("The T.U.R.T.L.E. ring") == "The Turtle ring"

# never slow, whatever it is given
for awful in ("1" * 3000, "a_" * 1500, "- " * 1500, "$" * 3000, "I" * 3000, "1/2" * 1000, "[" * 3000, "<a" * 1500, "9," * 1500, "\n1. " * 700, "A.B." * 700, " \u2014 " * 1000):
    start = time.perf_counter()
    voice.clean_for_speech(awful)
    assert time.perf_counter() - start < 1, awful[:20]
for written, said in (("It is in C:\\Users\\me\\notes.", "It is in C: Users me notes."), ("That is €20/month.", "That is 20 euros a month."), ("It costs $5/hour.", "It costs 5 dollars an hour."),
                      ("I'm 5'11\" tall.", "I'm 5 foot 11 tall."), ("He's 6'2.", "He's 6 foot 2."), ("The '90s", "The nineties"), ("either/or", "either/or")):
    assert voice.clean_for_speech(written) == said, (written, voice.clean_for_speech(written))
print("spoken: ok")
