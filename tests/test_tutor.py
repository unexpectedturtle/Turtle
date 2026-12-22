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

# ---- "quiz me on cybersecurity": ready-made questions, no AI
import brain
import study
questions = tutor.QUIZ
assert len(questions) >= 20 and len({q for q, a in questions}) == len(questions)
for question, right in questions:
    assert question.endswith("?") and len(question) < 130 and 1 <= len(right.split()) <= 4, (question, right)
    assert not study.same(question, right) or right in ("secure",), (question, right)                    # the question doesn't give itself away
thinker = brain.Brain(reminders)
thinker.ask = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("the AI must not be needed"))
told = thinker.handle("Quiz me on cybersecurity")[0]
assert "5 questions about cybersecurity" in told and "Question 1:" in told, told
thinker.quiz.think = lambda *args, **kwargs: {"right": False}                                            # and it never needs the AI judge for exact answers
score = 0
for _ in range(5):
    right = thinker.quiz.questions[thinker.quiz.number][1]
    said = thinker.handle(f"It is {right}")[0]
    score += said.startswith(("Correct", "That's right", "Yes, well done"))
assert score == 5 and "You got 5 out of 5" in said and "Perfect" in said, (score, said)
assert not thinker.quiz_on
for right, others in tutor.ALSO.items():
    assert right in {a for q, a in questions}, right
    quiz = study.Quiz("security", thinker.ask, tutor.QUIZ, tutor.ALSO)                                   # the AI must not be needed for these either
    for said in others:
        quiz.questions, quiz.number, quiz.score = [("?", right), ("?", "x")], 0, 0
        assert quiz.answer(f"I think {said}.").startswith("Correct"), (right, said)
        assert not any(study.same(question, said) for question, answer in questions if answer == right), (right, said)      # the question doesn't give it away
for said, right in (("Two-factor authentication.", "two-step verification"), ("2FA", "two-step verification"), ("Prepared statements", "parameters"), ("Fishing.", "phishing"),
                    ("Cross-site scripting", "xss"), ("Reuse them", "reuse it"), ("A denial of service attack", "ddos"), ("Three copies.", "three"), ("3", "three"), ("security", "secure")):
    quiz.questions, quiz.number, quiz.score = [("?", right), ("?", "x")], 0, 0
    assert quiz.answer(said).startswith("Correct"), (right, said)
print("security quiz: all good")

# ---- "explain the last report": plain words about what is missing; never for the phone
import json
import config
import webcheck
assert "haven't checked a website" in tools.run_actions([{"type": "tutor", "topic": "report"}], reminders)[0][0]
folder = config.DATA_DIR / "reports"
folder.mkdir(exist_ok=True)
(folder / "web-example.com-20261221-010101.json").write_text(json.dumps({"site": "example.com", "controls": [
    {"check": "HSTS", "status": "missing", "detail": "not sent", "advice": "Send Strict-Transport-Security."},
    {"check": "Content-Security-Policy", "status": "ok", "detail": "x", "advice": ""},
    {"check": "Cookie session", "status": "missing", "detail": "missing HttpOnly", "advice": "Set these flags on the cookie."},
    {"check": "Referrer-Policy", "status": "missing", "detail": "", "advice": ""}]}), encoding="utf-8")
said = webcheck.explain_last()
assert "example.com" in said and "3 protections were missing" in said and "always use the secure version" in said, said
assert "HttpOnly" in said and "limits how much of your site's address" in said and "Content-Security-Policy" not in said
(folder / "web-example.com-20261221-020202.json").write_text("{broken", encoding="utf-8")
assert "couldn't read" in webcheck.explain_last()
(folder / "web-example.com-20261221-020202.json").write_text(json.dumps({"site": "ok.example", "controls": [
    {"check": "HSTS", "status": "ok", "detail": "", "advice": ""}]}), encoding="utf-8")
assert "Nothing to fix" in webcheck.explain_last()
for words in ("explain the last report", "explain my website check", "what does the report mean", "read the security results"):
    got = tools.quick_reply(words)
    assert got and got[1] == [{"type": "tutor", "topic": "report"}], (words, got)
assert not brain.from_phone({"type": "tutor", "topic": "report"}) and brain.from_phone({"type": "tutor", "topic": "phishing"})
print("report explanation: all good")

# ---- only real security topics get the ready-made quiz; "home security cameras" is a question for the AI
for topic, expected in (("cybersecurity", True), ("security", True), ("network security", True), ("ethical hacking", True),
                        ("computer security basics", True), ("home security cameras", False), ("the security council", False),
                        ("hacking my life", False), ("biology", False)):
    asked = []
    quizzer = brain.Brain(reminders)
    quizzer.ask = lambda prompt, system=None, asked=asked: asked.append(prompt) or {"questions": [{"q": "What is 1+1?", "a": "two"}]}
    quizzer.handle(f"Quiz me on {topic}")
    assert bool(asked) is not expected, (topic, asked)
print("quiz topics: all good")

# an AI that answers with rubbish gives a polite "couldn't make a quiz", never a crash
import study
for junk in (None, 7, "text", [], {"questions": "x"}, {"questions": [None, 3]}):
    assert "couldn't make a quiz" in study.Quiz("cats", lambda *a, junk=junk, **k: junk).start(), junk
print("quiz with a rubbish AI reply: ok")
