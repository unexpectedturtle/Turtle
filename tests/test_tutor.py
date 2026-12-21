"""The security tutor: fixed lessons, no AI, and nothing else gets caught by mistake."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import tools
import tutor

reminders = tools.Reminders()
assert len(tutor.LESSONS) >= 12
for topic, (aliases, text) in tutor.LESSONS.items():
    assert topic in aliases or topic in tutor._BY_NAME, topic
    assert 150 < len(text) < 700 and "\n" not in text, (topic, len(text))          # short enough to listen to
    assert not any(ch in text for ch in "*#`<>{}[]"), topic                          # fine to read aloud
for words, topic in (("Teach me about SQL injection.", "sql injection"), ("what is phishing", "phishing"),
                     ("explain XSS to me", "cross-site scripting"), ("what is a firewall?", "firewall"),
                     ("tell me about ransomware", "ransomware"), ("how does a VPN work", "vpn"),
                     ("what is two factor authentication", "two-step verification"), ("what is 2FA in simple words", "two-step verification"),
                     ("I want to learn about passwords", "passwords"), ("teach me about the man in the middle", "man in the middle"),
                     ("explain a ddos attack", "ddos"), ("what is a zero day", "zero day")):
    got = tools.quick_reply(words, remote=True)
    assert got and got[1] == [{"type": "tutor", "topic": topic}], (words, got)
    assert tools.run_actions(got[1], reminders)[0][0] == tutor.LESSONS[topic][1]
for words in ("what security topics can you teach me", "list the security topics", "what can you teach me"):
    got = tools.quick_reply(words)
    assert got and got[1] == [{"type": "tutor", "topic": ""}], (words, got)
assert "SQL injection" not in tutor.lesson("") and "sql injection" in tutor.lesson("") and "phishing" in tutor.lesson("nonsense")
for words in ("what is the weather", "what is my battery", "explain this error", "what is the capital of France",
              "teach me to cook", "what is love", "how does a car work", "what is a good movie"):
    got = tools.quick_reply(words)
    assert not got or got[1][0]["type"] != "tutor", (words, got)
print("tutor: all good")
