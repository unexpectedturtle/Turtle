"""
tutor.py - the security tutor: short spoken lessons on common cyber security topics, offline and instant.

"teach me about SQL injection", "what is phishing?", "what security topics can you teach me?"
The lessons are written here, not made up by the AI, so they are the same every time.
"""

import re

LESSONS = {
    "sql injection": (("sql injection", "sql injections", "sqli"),
        "SQL injection happens when a website glues what you type straight into a database command. If you type a quote "
        "and some extra SQL, the database may run your words as part of the command, and show data it should hide. "
        "The fix: never build commands from text. Use parameters, also called prepared statements, so input is always "
        "just data. Give the website's database account only the rights it needs."),
    "cross-site scripting": (("cross site scripting", "cross-site scripting", "xss"),
        "Cross-site scripting, or XSS, is when a website prints what a user typed into its page without cleaning it. "
        "An attacker can then slip in a script that runs in other visitors' browsers and steals their session. "
        "The fix: escape everything users type before showing it, and add a Content-Security-Policy header as a second layer."),
    "phishing": (("phishing", "a phishing email", "phishing emails"),
        "Phishing is a fake message, usually an email or text, that pretends to be your bank, a shop or your boss, "
        "to trick you into giving a password or clicking a bad link. Warning signs are urgency, spelling mistakes and a "
        "sender address that is slightly wrong. Never log in from a link in a message. Open the website yourself, and "
        "turn on two-step verification, so a stolen password alone is not enough."),
    "passwords": (("passwords", "a strong password", "password security", "good passwords"),
        "A strong password is long and used on only one site. Length matters more than tricks: four or five random words "
        "beat a short password full of symbols. Use a password manager so you do not have to remember them, never reuse a "
        "password, and check whether your email appears in a breach on the website Have I Been Pwned."),
    "two-step verification": (("two step verification", "two-step verification", "2fa", "mfa", "two factor authentication",
                               "multi factor authentication", "two-factor authentication"),
        "Two-step verification, also called two-factor authentication, asks for a second proof after your password, like a "
        "code from an app. If someone steals your password, they still cannot get in. An authenticator app or a hardware "
        "key is safer than a text message code."),
    "firewall": (("a firewall", "firewall", "firewalls"),
        "A firewall is a gatekeeper between your computer and the network. It follows rules about which connections may "
        "come in or go out, and blocks the rest. Windows has one built in. Keep it turned on for every network type."),
    "malware": (("malware", "a virus", "viruses", "a computer virus"),
        "Malware is any software made to harm you: viruses, trojans that pretend to be useful programs, spyware that watches "
        "you, and ransomware that locks your files. It usually arrives through email attachments, fake downloads or old, "
        "unpatched software. Keep Windows updated, download only from official sources, and keep a backup."),
    "ransomware": (("ransomware",),
        "Ransomware locks or encrypts your files and demands money to give them back. Paying does not guarantee anything. "
        "The best defence is a backup kept offline or in a separate cloud account, plus updates and caution with attachments."),
    "https": (("https", "ssl", "tls", "the padlock", "encryption in the browser"),
        "HTTPS is the secure version of the web. It encrypts traffic between your browser and the website, so people on the "
        "same Wi-Fi cannot read it or change it, and the certificate proves you reached the real site. The padlock means the "
        "connection is private, but not that the website itself is honest."),
    "vpn": (("a vpn", "vpn", "vpns"),
        "A VPN makes an encrypted tunnel from your device to the VPN company, so the local network cannot see what you do, "
        "and websites see the VPN's address instead of yours. It helps on public Wi-Fi, but it does not make you anonymous, "
        "and the VPN company can see your traffic, so choose one you trust."),
    "social engineering": (("social engineering",),
        "Social engineering means tricking people instead of hacking computers: a call from fake tech support, a stranger in a "
        "hurry asking to be let in, or a message from the boss asking for gift cards. Slow down, verify through a second way "
        "you already trust, and remember that real organisations never ask for your password."),
    "ddos": (("ddos", "a ddos attack", "denial of service", "a denial of service attack"),
        "A DDoS attack sends so much traffic to a website, from thousands of hacked devices, that real visitors cannot get "
        "through. It does not steal data, it blocks service. Defences include a content delivery network, rate limiting and "
        "services that absorb the flood before it reaches the site."),
    "man in the middle": (("man in the middle", "a man in the middle attack", "mitm"),
        "In a man-in-the-middle attack, an attacker secretly sits between you and a website and reads or changes what passes "
        "through, often on open public Wi-Fi. HTTPS with a valid certificate stops it, so never click past a certificate "
        "warning, and avoid sensitive logins on networks you do not trust."),
    "zero day": (("a zero day", "zero day", "a zero-day", "zero-day"),
        "A zero-day is a flaw that attackers know about before the maker has released a fix, so there are zero days to prepare. "
        "You cannot prevent them completely, but you can shrink the damage: install updates quickly, use as few programs as "
        "possible, and keep backups."),
    "backups": (("backups", "a backup", "backup"),
        "A backup is a copy of your important files somewhere else. Follow three-two-one: three copies, on two kinds of "
        "storage, with one away from home, such as a cloud account. A backup is the one defence that saves you from ransomware, "
        "a stolen laptop and a broken disk alike."),
}

# Questions for "quiz me on cybersecurity": offline, with short answers that are certainly true.
QUIZ = [
    ("What attack glues what you type into a database command?", "sql injection"),
    ("What do you use instead of gluing text into a database command, so input is always just data?", "parameters"),
    ("What is a fake message that tricks you into giving a password called?", "phishing"),
    ("What does a script-injection attack on a website go by, in three letters?", "xss"),
    ("What malware locks your files and demands money?", "ransomware"),
    ("What does the S in HTTPS stand for?", "secure"),
    ("What should you turn on besides your password, so a stolen password alone is not enough?", "two-step verification"),
    ("What program stores all your long unique passwords for you?", "password manager"),
    ("What is the name of the gatekeeper that blocks unwanted connections to your computer?", "firewall"),
    ("How many copies of your files does a good backup plan keep?", "three"),
    ("What do you call a flaw that attackers know before the maker has released a fix?", "zero day"),
    ("What kind of attack floods a website with traffic from thousands of hacked devices, in four letters?", "ddos"),
    ("What do you call tricking people, instead of hacking computers, to get access?", "social engineering"),
    ("What encrypted tunnel helps on public Wi-Fi, in three letters?", "vpn"),
    ("What proves to your browser that you reached the real website, and sits behind the padlock?", "certificate"),
    ("What is software that pretends to be useful but is really harmful called, named after a horse?", "trojan"),
    ("What type of attack puts an attacker secretly between you and a website?", "man in the middle"),
    ("What should you never do with a password on two different websites?", "reuse it"),
    ("What do you call software that secretly watches what you do?", "spyware"),
    ("A strong passphrase is made of a few random, unrelated what?", "words"),
    ("What header tells a browser which sources of scripts a page may load, in three words?", "content security policy"),
    ("What should you do before you click a link in a message that asks you to log in?", "check the sender"),
]
# Other words that are right too, or how speech recognition writes them. For anything else the AI is asked.
ALSO = {
    "sql injection": ("sqli",),
    "parameters": ("prepared statements", "a prepared statement", "parameterized queries", "parameterised queries"),
    "phishing": ("fishing",),
    "xss": ("cross site scripting", "cross-site scripting"),
    "secure": ("security",),
    "two-step verification": ("two factor authentication", "two-factor authentication", "2FA", "MFA", "multi-factor authentication", "two-factor verification", "2-step login"),
    "zero day": ("0-day",),
    "ddos": ("denial of service", "distributed denial of service"),
    "vpn": ("virtual private network",),
    "man in the middle": ("MITM",),
    "reuse it": ("reuse them", "reuse", "use the same one", "use the same password", "use it twice"),
    "content security policy": ("CSP",),
    "check the sender": ("check who sent it", "check the address", "check who it is from"),
}


_BY_NAME = {alias: topic for topic, (aliases, _) in LESSONS.items() for alias in aliases}
_BY_NAME.update({topic: topic for topic in LESSONS})


def topics() -> str:
    names = [name for name in LESSONS]
    return "I can teach you about " + ", ".join(names[:-1]) + " and " + names[-1] + ". Say, teach me about, and the name."


def parse(t: str):
    """"teach me about phishing" -> an action. Only the topics above; anything else goes to the AI."""
    t = re.sub(r"\s+", " ", t.lower()).strip(" .!?")
    if re.fullmatch(r"(?:please )?(?:explain|read|go through|tell me about|what do you think of)(?: me)? (?:the |my )?(?:last |latest )?(?:website |web |security |site )?"
                    r"(?:report|check|results?)(?: in (?:simple|plain|easy) (?:words|english|terms))?"
                    r"|what does (?:the |my )?(?:last |latest )?(?:website |security |site )?(?:report|results?) mean", t):
        return {"type": "tutor", "topic": "report"}
    if re.fullmatch(r"(?:what|which) (?:security |cyber ?security |hacking )?(?:topics|lessons|subjects) (?:can|do) you (?:teach|know|have)(?: me)?"
                    r"|(?:list|show|tell me) (?:the |your )?(?:security |cyber ?security )?(?:topics|lessons)|what can you teach me(?: about security)?"
                    r"|security (?:topics|lessons)", t):
        return {"type": "tutor", "topic": ""}
    m = re.fullmatch(r"(?:please )?(?:(?:can|could) you )?(?:teach|tell|explain|show|educate)(?: to)?(?: me)?(?: about| on)? (?:what )?(?:is |are )?"
                     r"(?:the |a |an )?(.+?)(?: to me)?(?: in (?:simple|plain|easy) (?:words|english|terms))?"
                     r"|(?:please )?what(?: is|'s| are) (?:the |a |an )?(.+?)(?: in (?:simple|plain|easy) (?:words|english|terms))?"
                     r"|(?:please )?how (?:does|do) (?:the |a |an )?(.+?) work"
                     r"|(?:please )?(?:i want to |let me )?learn (?:about )?(?:the |a |an )?(.+)", t)
    if m:
        name = next(g for g in m.groups() if g).strip()
        bare = re.sub(r"^(?:the |a |an )", "", name)
        for candidate in (name, bare, f"a {bare}", f"an {bare}", f"the {bare}", re.sub(r" (?:attacks?|vulnerability|flaw|bug)$", "", bare)):
            if candidate in _BY_NAME:
                return {"type": "tutor", "topic": _BY_NAME[candidate]}
    return None


def lesson(topic: str) -> str:
    if topic == "report":
        import webcheck
        return webcheck.explain_last()
    if not topic:
        return topics()
    if topic not in LESSONS:
        return topics()
    return LESSONS[topic][1]
