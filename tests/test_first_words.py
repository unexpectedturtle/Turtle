"""A long first sentence is cut in two, so that Turtle starts talking sooner. No voice model is needed for this.
Run: .venv/Scripts/python.exe tests/test_first_words.py"""
import isolate  # noqa: F401
import random
import re
import time

from natural_voice import FIRST_PIECE, LONGEST_START, sentences

no_comma = ("The best way to learn how to play the guitar at home is to practise every day for about twenty minutes and to start with easy songs that you already know "
            "because that keeps it fun and you will hear yourself get better every single week")
late_comma = no_comma + ", and after a year you can play for your friends."
for text in (no_comma, no_comma + ".", late_comma, "Well, " + no_comma, "Apples pears plums " * 20):
    parts = sentences(text)
    assert len(parts) == 2 and FIRST_PIECE / 2 < len(parts[0]) <= LONGEST_START, [len(part) for part in parts]
    assert " ".join(parts) == text.strip(), parts                                      # nothing is lost
assert sentences(no_comma)[0].endswith("every day") or re.match(r"(?:and|but|or|because|which|that|so|while|when|if|with|for|to) ", sentences(no_comma)[1]), sentences(no_comma)
# as before: at a comma when there is one, and short ones or words without a space stay whole
with_comma = "When you want to learn the guitar at home, the best way is to practise every day for about twenty minutes."
assert sentences(with_comma)[0] == "When you want to learn the guitar at home,"
assert sentences("I told him that he is late.") == ["I told him that he is late."] and sentences("a" * 400) == ["a" * 400] and sentences("") == [] == sentences("... !")
assert sentences("Hello there. " + no_comma) == ["Hello there.", no_comma]                 # the rest is made while it talks

random.seed(5)
words = "and to because a the guitar, week. fun! song you; so if with, 3.5 Dr".split()
begun = time.time()
for _ in range(3000):
    text = " ".join(random.choice(words) for _ in range(random.randint(1, 90)))
    parts = sentences(text)
    assert re.sub(r"\W", "", "".join(parts)) == re.sub(r"\W", "", text), text
assert time.time() - begun < 5
print("first words: ok")
