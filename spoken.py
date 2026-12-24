"""
spoken.py - how written things are said out loud: "3.5 km", "5–10 minutes", "$5.50", "Dr. Smith", "World War II".

The voices read plain words well, but they spell units out ("kay em"), say "dollar five", and stop after "Dr.".
Everything Turtle says goes through clean_for_speech. Only the sound changes: the text on the screen stays as it is.

Try it:   python spoken.py "It's -3 °C, and the walk is 3.5 km."
"""

import re
import sys
import unicodedata

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DECADES = ("hundreds", "tens", "twenties", "thirties", "forties", "fifties", "sixties", "seventies", "eighties", "nineties")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10, "XI": 11, "XII": 12, "XIII": 13, "XIV": 14,
         "XV": 15, "XVI": 16, "XVII": 17, "XVIII": 18}
KINGS = set("Henry Louis Elizabeth Charles George Edward Richard James William Philip Napoleon Nicholas Alexander Catherine Peter Ivan Paul John "
            "Benedict Francis Pius Leo Frederick Wilhelm Mehmed Selim Murad Ramesses Ramses Abbas Ismail Mary Margaret Harald Olaf Leopold".split())
COUNTED = set("War Part Chapter Act Phase Volume Type Level Stage Class Grade Tier".split())        # "Part I" is part 1
FRACTIONS = {"1/2": "half", "1/3": "a third", "2/3": "two thirds", "1/4": "a quarter", "3/4": "three quarters"}

# "*" is the s that one of them doesn't have
UNITS = {"km/h": "kilometre* an hour", "kph": "kilometre* an hour", "kmh": "kilometre* an hour", "mph": "mile* per hour", "m/s": "metre* per second",
         "km²": "square kilometre*", "m²": "square metre*", "cm²": "square centimetre*", "m³": "cubic metre*",
         "km": "kilometre*", "m": "metre*", "cm": "centimetre*", "mm": "millimetre*", "ft": "foot|feet", "kg": "kilogram*", "g": "gram*", "mg": "milligram*",
         "l": "litre*", "L": "litre*", "ml": "millilitre*", "mL": "millilitre*",
         "TB": "terabyte*", "GB": "gigabyte*", "MB": "megabyte*", "KB": "kilobyte*", "kB": "kilobyte*", "GB/s": "gigabyte* per second",
         "MB/s": "megabyte* per second", "KB/s": "kilobyte* per second", "Gbps": "gigabit* per second", "Mbps": "megabit* per second",
         "kWh": "kilowatt hour*", "kW": "kilowatt*", "W": "watt*", "V": "volt*", "mAh": "milliamp hour*", "GHz": "gigahertz", "MHz": "megahertz",
         "kHz": "kilohertz", "Hz": "hertz", "ms": "millisecond*", "sec": "second*", "secs": "second*", "min": "minute*", "mins": "minute*",
         "h": "hour*", "hr": "hour*", "hrs": "hour*"}
MONEY = {"$": ("dollar*", "cent*"), "€": ("euro*", "cent*"), "£": ("pound*", "pence"), "¥": ("yen", ""), "₼": ("manat", ""), "₽": ("rouble*", ""),
         "₺": ("lira", ""), "₹": ("rupee*", ""), "₴": ("hryvnia*", "")}
CODES = {"USD": "$", "EUR": "€", "GBP": "£", "AZN": "₼"}
SCALES = {"k": "thousand", "m": "million", "b": "billion", "bn": "billion", "t": "trillion"}

NUMBER = r"\d+(?:[.,]\d+)*"
_SIGN = "[" + "".join(MONEY) + "]|" + "|".join(CODES)
_SCALE = r"(?: (thousand|million|billion|trillion)\b| ?([KkMmBbTt]|bn)\b(?! ?\d))?"
_LETTERS = str.maketrans({"−": "-", "‐": "-", "‑": "-", "ə": "a", "Ə": "A", "…": "... ", "®": "", "©": "", "™": "", "№": "number ", "π": "pi",
                          "½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅓": " 1/3", "⅔": " 2/3", "≈": "~", "≤": "<=", "≥": ">=", "•": "-",
                          **{chr(0x2080 + n): str(n) for n in range(10)}})


def _some(words: str, number: str) -> str:
    """"litre*" with or without its s, "foot|feet" as one of the two."""
    one, _, many = words.partition("|")
    return one.replace("*", "") if number == "1" else (many or one).replace("*", "s")


def _is_one(m, number: str) -> str:
    """The number that decides about the s: "a 10 km run" and "a 5 dollar note" have none."""
    return "1" if re.search(r"\b[Aa]n? $", m.string[max(0, m.start() - 4):m.start()]) else number


def _date(day, month, year) -> str:
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def _slash_date(m) -> str:
    first, second = int(m[1]), int(m[2])
    if 12 < first < 32 and 0 < second < 13:
        return _date(first, second, m[3])
    if 0 < first < 13 and 12 < second < 32:
        return _date(second, first, m[3])
    return m[0]                                     # 5/6/2026: nobody can know which one is the month


def _year(m) -> str:
    century, rest = m[2], m[3]
    if century == "10" and rest == "00":
        return m[0]
    return m[1] + f"{century} " + ("hundred" if rest == "00" else f"oh {rest[1]}" if rest[0] == "0" else rest)


def _range(m) -> str:
    first, second = m[1], m[2]
    if first == second or re.fullmatch(r"\d{3}-\d{4}", m[0]):                          # a 50-50 chance, a phone number
        return f"{first} {second}"
    return f"{first} to {second}"


def _money(m, number: str, sign: str, scale) -> str:
    whole, cents = MONEY[CODES.get(sign, sign)]
    only = _is_one(m, number)
    if scale:
        return f"{number} {SCALES.get(scale.lower(), scale)} {_some(whole, '1' if only == '1' and number != '1' else '2')}"
    small = re.fullmatch(r"([\d,]+)\.(\d\d)", number)
    if cents and small and only != "1":
        big, little = small[1], str(int(small[2]))
        return " and ".join([f"{big} {_some(whole, big)}"] * (big != "0") + [f"{little} {_some(cents, little)}"] * (little != "0" or big == "0"))
    return f"{number} {_some(whole, only)}"


def _roman(m) -> str:
    name, number = m[1], ROMAN[m[2]]
    if len(m[2]) == 1 and not (name in COUNTED or (name in KINGS and number == 5)):
        return m[0]                                 # Malcolm X, "Am I", vitamin V
    if name in KINGS:
        ending = "th" if number > 3 else ("st", "nd", "rd")[number - 1]
        return f"{name} the {number}{ending}"
    return f"{name} {number}"


def _short(m) -> str:
    """U.S. -> US, J.K. Rowling -> JK Rowling. The last full stop stays where a sentence ends."""
    letters, after = m[1].replace(".", ""), m[2]
    ends = after is not None and (not after.strip() or letters in ("US", "UK", "USA", "EU", "UN", "DC"))
    return letters + "." * ends


def lists(text: str) -> str:
    """Points and numbers at the start of a line become sentences: "1. Open it" is said "1, Open it."."""
    text = re.sub("[•‣◦▪●]", "-", text)
    if re.search(r"\n[ \t]*[-*][ \t]", text):
        text = re.sub(r"\A\s*[-*][ \t]+", "", text)
    text = re.sub(r"(?m)^([ \t]*\d{1,2})[.)][ \t]+(?=\S)", r"\1, ", text)
    return re.sub(r"(\S)[ \t]*\n\s*(?:[-*][ \t]+|(?=\d{1,2}, ))", lambda m: m[1] + (" " if m[1] in ".,!?;:" else ". "), text)


_TABLE = [(re.compile(written), said) for written, said in (
    # links and markdown
    (r"\[([^\[\]]{1,300})\]\([^()\s]*\)", r"\1"), (r"(?i)</?(?:a|b|i|u|s|p|br|hr|em|strong|code|pre|div|span|ul|ol|li|h[1-6]|table|t[rdh]|img|sup|sub|small|mark|script|style|speak|think)(?:\s+[\w-]+=[^<>]{0,80})?\s*/?>", ""), (r"[ \t]*https?://\S+?(?=[.,!?;:)]*(?:\s|$))", ""), (r"(?m)^[ \t]*#+[ \t]+", ""),
    (r"\\+", " "), (r"\b([4-8])['’](\d|1[01])(?:[\"”]|'')?(?![\w'’])", r"\1 foot \2"), (r"(?<=\w)_(?=\w)", " "), (r"[ \t]*\|[ \t]*", ", "), (r"(?<=\d)[\u00a0\u202f\u2009](?=\d{3}(?!\d))", ","), (r"[^\S\n]+", " "),
    # a line is a sentence
    (r"([^\s.,!?;:])\s*\n\s*", r"\1. "), (r"\s*\n\s*", " "), (r"(?<=[.:;!?] )(\d{1,2})\. (?=[A-Z])", r"\1, "),
    # names and short forms
    (r"\bT\.U\.R\.T\.L\.E\b(?:\.(?= [^A-Z]))?", "Turtle"), (r"\be\.g\.,?", "for example"), (r"\bi\.e\.,?", "that is"), (r"\betc\.(?= [a-z])", "and so on"), (r"\betc\.", "and so on."),
    (r"(?<=\d)(:\d\d)? ?([AaPp])\.? ?[Mm]\b(?:\.(?= [^A-Z]| ?[-–] ?\d))?", lambda m: f"{m[1] or ''} {m[2].upper()}M"), (r"(?<=[AP]M)\.\.", "."),
    (r"\b(Dr|Mr|Mrs|St)\.(?= [A-Z])", r"\1"), (r"\bMs\b\.?(?= [A-Z])", "Miz"), (r"\bProf\.(?= [A-Z])", "Professor"), (r" St\.(?= [a-z])", " Street"),
    (r" Jr\b\.?", " Junior"), (r" Sr\b\.?", " Senior"), (r"(?<=[a-z] )[Nn]o\. ?(?=\d)", "number "), (r"\bvs\.?(?= )", "versus"), (r"\bapprox\.?(?= )", "about"),
    (r"\b(Inc|Ltd|Corp|Co|[Dd]ept)\.(?= [a-z])", r"\1"), (r"\b((?:[A-Za-z]\.){2,})(?=(\s+[A-Z][a-z]|\s*$)?)", _short),
    (r"\b([A-Z][a-z]+ [A-Z])\. (?!(?:It|The|This|That|These|He|She|They|You|We|In|And|But|So|If|For|Is|Do|Then|A|I)\b)(?=[A-Z][a-z])", r"\1 "),
    (r"\bFAQs?\b", "frequently asked questions"), (r"\bCO2\b", "C O 2"), (r"\b([A-Z][a-z]+) (X?(?:VIII|VII|VI|IV|IX|V|III|II|I)|X)\b(?!['’.]\w)", _roman),
    # days and years
    (r"\b((?:19|20)\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])(?![\d-])", lambda m: _date(m[3], m[2], m[1])),
    (r"(?<![\d.])(0?[1-9]|[12]\d|3[01])\.(0?[1-9]|1[0-2])\.((?:19|20)\d\d)\b", lambda m: _date(*m.groups())), (r"(?<![\d/])(\d\d?)/(\d\d?)/((?:19|20)\d\d)\b", _slash_date),
    (r"\b(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b\.?(?= \d)|(?<=\d )(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\b(?:\.(?= [^A-Z]))?",
     lambda m: next(name for name in MONTHS if name.startswith((m[1] or m[2])[:3]))),
    (r"\b(1[5-9]|20)(\d)0['’]?s\b", lambda m: f"{m[1]} {DECADES[int(m[2])]}"), (r"(?<![\w.,])['’‘]?([2-9])0['’]?s\b", lambda m: DECADES[int(m[1])]),
    # from ... to, minus, long dashes
    (r"(?<=[\d%°]) ?– ?(?=[$€£₼]?\d+(?:[.,]\d+)?(?! ?=)(?![\d.,]*\d ?=))|(?<=[AP]M) ?[-–] ?(?=\d)", " to "),
    (r"(?<![\d-])([$€£₼]?\d{1,4})-([$€£₼]?\d{1,4})(?![\d-])", _range), (r"(?<=\d) [-–] (?=\d)", " minus "),
    (r"(?<![\w.)%-])- ?(?=[$€£₼]?\.?\d)", "minus "), (r"(?<=[A-Za-z])–(?=[A-Z])", " to "), (r"(?<=[.,!?;:]) ?(?:[—–]|--+|- )[ —–-]*", " "),
    (r" ?(?:[-=]+>|→) ?", " to "), (r" ?(?:[—–]|--+) ?| -+ ", ", "),
    # times
    (r"(?<![\d:])(\d{1,2}):00(?= [AP]M)", r"\1"),
    (r"(?<![\d:])([01]?\d|2[0-3]):00(?![\d:])", lambda m: "midnight" if not int(m[1]) else f"{int(m[1])} o'clock" if int(m[1]) < 13 else f"{int(m[1]) - 12} PM"),
    (r"(?<![\d:])(\d{1,3}):(\d)(?![\d:])", r"\1 to \2"),
    # money, units, numbers
    (rf"((?:{_SIGN}) ?{NUMBER}|{NUMBER} ?(?:{_SIGN}))/(?:(hour)|(month|week|day|year|night|person))\b", lambda m: f"{m[1]} {'an' if m[2] else 'a'} {m[2] or m[3]}"),
    (rf"({_SIGN}) ?({NUMBER}){_SCALE}", lambda m: _money(m, m[2], m[1], m[3] or m[4])),
    (rf"(?<![\w.,])({NUMBER}){_SCALE} ?({_SIGN})(?!\w)", lambda m: _money(m, m[1], m[4], m[2] or m[3])),
    (r"(?<![\w.,])(\d+(?:\.\d+)?) ?°(?: ?[CF]\b)?|(?<=\d)°(?: ?[CF]\b)?", lambda m: f"{m[1]} {_some('degree*', m[1])}" if m[1] else " degrees"), (r"° ?[CF]\b|°", " degrees"),
    (rf"(?<![\w.,/])({NUMBER})( |-)?({'|'.join(sorted(map(re.escape, UNITS), key=len, reverse=True))})(?![\w/²³])(?:\.(?= [a-z]))?",
     lambda m: f"{m[1]} {_some(UNITS[m[3]], '1' if m[2] == '-' else _is_one(m, m[1]))}"),
    (r"(?:²|\^2\b)", " squared"), (r"(?:³|\^3\b)", " cubed"), (r"\^(?=\d)", " to the power of "),
    (r"(?<![\d.,])\.(?=\d)", "0."), (r"(\d+) ?[x×] ?(\d+)", lambda m: f"{m[1]} {'by' if min(len(m[1]), len(m[2])) > 2 else 'times'} {m[2]}"),
    (r"(?<=\d) \* (?=\d)", " times "), (r"\b(\d+)x\b", r"\1 times"), (r"\b(24|50|9)/(7|50|11)\b(?!/)", r"\1 \2"),
    (r"(?<![\d/.,])(?:(\d+) +)?(1/2|1/3|2/3|1/4|3/4)(?![\d/])", lambda m: f"{m[1]} and {'a ' * (m[2] == '1/2')}{FRACTIONS[m[2]]}" if m[1] else FRACTIONS[m[2]]),
    (r"\b(and|he|she|his|him|her|yes|on|true)/(or|she|he|her|him|no|off|false)\b", lambda m: f"{m[1]} {'' if m[2] == 'or' else 'or '}{m[2]}"),
    (r"\b(?:1[0-9]\d\d)(?= to 1[0-9]\d\d\b)", lambda m: _year(re.fullmatch(r"()(\d\d)(\d\d)", m[0]))),
    (rf"\b((?:in|since|until|till|before|after|(?<!\d )by|from|to|year|early|late|mid|around|{'|'.join(MONTHS)})(?: \d{{1,2}},?)? )(1[0-9])(\d\d)\b(?![.,]?\d|%| ?(?:[a-z]+s|people|percent)\b)", _year),
    # signs
    (r"~ ?(?=\d)", "about "), (r" ?<= ?(?=\S)", " is at most "), (r" ?>= ?(?=\S)", " is at least "), (r"(?<=\w) ?< ?(?=[\w-])", " is less than "),
    (r"(?<=\w) ?> ?(?=[\w-])", " is more than "), (r" ?≠ ?", " is not "), (r" & ", " and "), (r"#(?=\d)", "number "), (r"\b([A-G])#(?!\w)", r"\1 sharp"),
    # whatever is left and can't be said
    (r"[*_`#|~\[\]<>\\^]", ""), (r"[^\x00-\u024f‘-”.,!?;:'\"()%&$-]+", " "), (r"\s+", " "), (r" +(?=[.,!?;:](?:\s|$))", ""), (r",(?:\s*,)+", ","), (r"([.!?;:]),+", r"\1"))]


def clean_for_speech(text: str) -> str:
    """The words to say for `text`: no markdown, links or emojis, and units, money, dates and signs in words."""
    text = lists(unicodedata.normalize("NFC", text).translate(_LETTERS))
    for written, said in _TABLE:
        text = written.sub(said, text)
    return re.sub(r"[\s,;:-]+$", "", text.strip().lstrip(" .,;:!?-"))


if __name__ == "__main__":
    print(clean_for_speech(" ".join(sys.argv[1:]) or "It's -3 °C, and the walk is 3.5 km – about 40 min."))
