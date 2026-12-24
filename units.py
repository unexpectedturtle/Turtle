"""
units.py - "10 miles to kilometers", "what is 70 fahrenheit in celsius", "how many ounces are in a pound": worked out here, at once and without the AI.

Only sentences that ask for nothing else. What can mean two things (a dry ounce or a fluid one, a ton) says which one was used.
"""

import re

import extras

# What it is called, what it measures, how many of the first unit of its kind it is, and the words for it.
_TABLE = [
    ("meter", "length", 1, "m|met(?:er|re)s?"), ("kilometer", "length", 1000, "kms?|kilomet(?:er|re)s?|kays?"), ("centimeter", "length", .01, "cms?|centimet(?:er|re)s?"),
    ("millimeter", "length", .001, "mms?|millimet(?:er|re)s?"), ("mile", "length", 1609.344, "miles?|mi"), ("yard", "length", .9144, "yards?|yds?"),
    ("foot", "length", .3048, "foot|feet|ft"), ("inch", "length", .0254, "inch(?:es)?"), ("nautical mile", "length", 1852, "nautical miles?"),
    ("gram", "weight", 1, "g|gr?ams?|grammes?"), ("kilogram", "weight", 1000, "kgs?|kilos?|kilogram(?:me)?s?"), ("milligram", "weight", .001, "mgs?|milligrams?"),
    ("pound", "weight", 453.59237, "pounds?|lbs?"), ("ounce", "weight", 28.349523125, "ounces?|oz"), ("stone", "weight", 6350.29318, "stones?"),
    ("metric ton", "weight", 1e6, "(?:metric )?ton(?:ne)?s?"),
    ("liter", "volume", 1, "l|lit(?:er|re)s?"), ("milliliter", "volume", .001, "ml|millilit(?:er|re)s?"), ("US gallon", "volume", 3.785411784, "(?:us )?gallons?"),
    ("US pint", "volume", .473176473, "(?:us )?pints?"), ("US cup", "volume", .2365882365, "(?:us )?cups?"), ("fluid ounce", "volume", .0295735295625, "(?:us )?fluid ounces?|fl oz"),
    ("tablespoon", "volume", .01478676478125, "tablespoons?|tbsp"), ("teaspoon", "volume", .00492892159375, "teaspoons?|tsp"),
    ("kilometer per hour", "speed", 1 / 3.6, "km/?h|kph|kilomet(?:er|re)s? (?:per|an) hour"), ("mile per hour", "speed", .44704, "mph|miles? (?:per|an) hour"),
    ("meter per second", "speed", 1, "m/s|met(?:er|re)s? (?:per|a) second"), ("knot", "speed", 1852 / 3600, "knots?"),
    ("second", "time", 1, "secs?|seconds?"), ("minute", "time", 60, "mins?|minutes?"), ("hour", "time", 3600, "hrs?|hours?"), ("day", "time", 86400, "days?"), ("week", "time", 604800, "weeks?"),
    ("square meter", "area", 1, "square met(?:er|re)s?|m²"), ("square foot", "area", .09290304, "square (?:foot|feet)|sq ft"), ("hectare", "area", 10000, "hectares?"),
    ("acre", "area", 4046.8564224, "acres?"), ("square kilometer", "area", 1e6, "square kilomet(?:er|re)s?|km²"), ("square mile", "area", 2589988.110336, "square miles?"),
    ("Celsius", "heat", None, "(?:degrees? )?(?:celsius|centigrade|c)"), ("Fahrenheit", "heat", None, "(?:degrees? )?(?:fahrenheit|f)"),
]
_MANY = {"foot": "feet", "inch": "inches", "stone": "stone", "square foot": "square feet", "kilometer per hour": "kilometers per hour",
         "mile per hour": "miles per hour", "meter per second": "meters per second"}
_UNIT = "(?:" + "|".join(sorted((words for *_, words in _TABLE), key=len, reverse=True)) + ")"
_NUMBER = r"(?:(?:minus |-)?\d+(?:\.\d+)?|an?)"
_TO = r"(?:to|in|into|as|in terms of)"
_ASKS = (rf"(?:(?:what(?:'s| is| are)|how (?:much|far|long|heavy|fast|big|hot|cold|tall) (?:is|are)|convert|change|turn|calculate|tell me|and) )?"
         rf"(?P<n>{_NUMBER}) ?(?P<of>{_UNIT})(?: (?:and )?(?P<n2>\d+(?:\.\d+)?)(?: ?(?P<of2>{_UNIT}))?)? {_TO} (?P<to>{_UNIT})",
         rf"how many (?P<to>{_UNIT}) (?:(?:is|are|make|are there|fit|equals?)(?: in)?|in|do(?:es)?) (?P<n>{_NUMBER}) ?(?P<of>{_UNIT})(?: (?:have|has|make|equal))?")
_BARE_DEGREES = re.compile(r"(\d) degrees? (?=(?:to|in|into) (?:degrees? )?(fahrenheit|celsius|centigrade)\b)")


def _find(words: str):
    return next((name, kind, size) for name, kind, size, pattern in _TABLE if re.fullmatch(pattern, words))


def _say(number: float) -> str:
    text = f"{number:,.2f}" if abs(number) >= 1 else f"{float(f'{number:.3g}'):.10f}"
    return text.rstrip("0").rstrip(".") if number else "0"


def _count(number: float, name: str, yours=False) -> str:
    """yours: the number you gave, said back as it was."""
    said = f"{number:,.12g}" if yours and .001 <= abs(number) < 1e12 else _say(number)
    if name in ("Celsius", "Fahrenheit"):
        return f"{said} degree{'' if number == 1 else 's'} {name}"
    return f"{said} {name if number == 1 else _MANY.get(name, name + 's')}"


def answer(text: str):
    """The answer in one sentence, or None when this isn't only a question about units."""
    t = re.sub(r"\s+", " ", text.lower().replace("°", " degrees ")).strip(" .?!")
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(r"\bhalf an? (?=[a-z])", "0.5 ", t)
    t = re.sub(r"\ban? (?=(?:hundred|thousand|million)\b)", "1 ", t)
    t = re.sub(r"\b(\d+) and a half\b", r"\1.5", extras.digits(t))
    t = re.sub(rf"\b(\d+) (?!mi\b)({_UNIT}) and a half\b", r"\1.5 \2", t)
    t = _BARE_DEGREES.sub(lambda m: f"{m[1]} {'celsius' if m[2] == 'fahrenheit' else 'fahrenheit'} ", t)
    m = next((found for found in (re.fullmatch(pattern, t) for pattern in _ASKS) if found), None)
    if not m:
        return None
    parts = m.groupdict()
    (name, kind, size), (goal, goal_kind, goal_size) = _find(m["of"]), _find(m["to"])
    if (name, goal_kind) == ("ounce", "volume"):
        name, kind, size = _find("fluid ounce")
    if (goal, kind) == ("ounce", "volume"):
        goal, goal_kind, goal_size = _find("fluid ounce")
    if kind != goal_kind or name == goal:
        return None
    number = 1.0 if m["n"] in ("a", "an") else float(m["n"].replace("minus ", "-"))
    if kind == "heat":
        if parts.get("n2"):
            return None
        result = number * 9 / 5 + 32 if goal == "Fahrenheit" else (number - 32) * 5 / 9
        if (number if name == "Celsius" else result) < -273.15:
            return "Nothing can be that cold."
        result = round(result, 1)
        return f"{_count(number, name, True)} is {_count(result, goal)}."
    if number < 0:
        return None
    whole, said = number * size, _count(number, name, True)
    if parts.get("n2"):                                      # "5 foot 10", "5 feet 10 inches", "6 pounds 3 ounces"
        smaller = _find(parts["of2"]) if parts.get("of2") else {"foot": _find("inch")}.get(name)
        if not smaller or smaller[1] != kind or smaller[2] >= size:
            return None
        whole, said = whole + float(parts["n2"]) * smaller[2], f"{said} {_count(float(parts['n2']), smaller[0])}"
    result = whole / goal_size
    shown = float(_say(result).replace(",", ""))
    if not shown or result > 1e15:
        return None
    return f"{said} is {'' if abs(shown - result) < 1e-12 * max(1, result) else 'about '}{_count(shown, goal)}."
