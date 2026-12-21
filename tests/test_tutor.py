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
print("security quiz: all good")
