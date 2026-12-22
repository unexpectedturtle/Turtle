"""Days and times in calendar sentences: "in 3 days", "from 3 to 5 pm", "Monday the 28th", "December 25 2030", "every Monday"."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt

import agenda
import tools

today = dt.date.today()
one_day = dt.timedelta(days=1)


def next_one(is_it) -> dt.date:
    """The first day from today on for which is_it(day) is true."""
    day = today
    while not is_it(day):
        day += one_day
    return day


soon = today + 3 * one_day
the_nth = f"the {soon.day}{'th' if soon.day in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(soon.day % 10, 'th')}"          # "the 28th"
monday = next_one(lambda day: day > today and day.weekday() == 0)
in_a_month = dt.date(today.year + today.month // 12, today.month % 12 + 1, min(today.day, 28))
for sentence, day, hour, text in (
        ("add a meeting with Anna tomorrow from 3 to 5 pm to my calendar", today + one_day, "15:00", "meeting with Anna"),
        ("schedule a meeting from 3 to 5 tomorrow", today + one_day, "15:00", "meeting"), ("schedule a meeting tomorrow from three to five", today + one_day, "15:00", "meeting"),
        ("schedule a class tomorrow from 8 to 10 pm", today + one_day, "20:00", "class"), ("schedule a class tomorrow from 11 to 1 pm", today + one_day, "11:00", "class"),
        ("schedule a class tomorrow from 9 am to 11 am", today + one_day, "09:00", "class"), ("schedule a class tomorrow from 9:30 until 11", today + one_day, "09:30", "class"),
        ("schedule a class tomorrow between 2 and 4", today + one_day, "14:00", "class"), ("schedule a class tomorrow at 9 a.m. to 11 a.m.", today + one_day, "09:00", "class"),
        ("I have a lesson in 3 days at 5 pm", today + 3 * one_day, "17:00", "lesson"), ("I have a lesson in two weeks at 5 pm", today + 14 * one_day, "17:00", "lesson"),
        ("I have a lesson in a week", today + 7 * one_day, "", "lesson"), ("add rent to my calendar in five days", today + 5 * one_day, "", "rent"),
        (f"I have an interview on {the_nth} at 2 pm", soon, "14:00", "interview"), (f"I have an interview on {soon:%A} {the_nth} at 2 pm", soon, "14:00", "interview"),
        ("I have a meeting on Monday, December 25 2030 at 3 pm", dt.date(2030, 12, 25), "15:00", "meeting"), ("I have a meeting on December 25, 2030", dt.date(2030, 12, 25), "", "meeting"),
        ("I have a meeting on 25 December 2030 at 3 pm", dt.date(2030, 12, 25), "15:00", "meeting"), ("add team meeting on 05.01.2030 to my calendar", dt.date(2030, 1, 5), "", "team meeting"),
        ("add team meeting on 2030-01-05 to my calendar at 10", dt.date(2030, 1, 5), "10:00", "team meeting"), ("add team meeting on 5/1/2030 to my calendar", dt.date(2030, 1, 5), "", "team meeting"),
        ("I have a dentist appointment on Monday at 10", monday, "10:00", "dentist appointment"), ("add gym 2030 kickoff to my calendar tomorrow", today + one_day, "", "gym 2030 kickoff"),
        ("add trip to Baku to my calendar tomorrow", today + one_day, "", "trip to Baku")):
    got = agenda.parse(sentence)
    assert got and (got["date"], got["at"], got["text"]) == (day.isoformat(), hour, text), (sentence, got)

# a month ahead, also from the 31st; hours and minutes ahead
assert agenda.parse("I have a lesson in a month")["date"][:7] == in_a_month.isoformat()[:7]
got, later = agenda.parse("schedule a call with Bob in two hours"), dt.datetime.now() + dt.timedelta(hours=2)
start = dt.datetime.fromisoformat(f"{got['date']}T{got['at']}")
assert got["text"] == "call with Bob" and abs((start - later).total_seconds()) < 70, got

# the calendar has no repeating events: say so, instead of quietly booking only the first one
for every in ("add gym to my calendar every Monday at 6 pm", "add take vitamins to my calendar every day", "put yoga in my calendar each Friday at 7"):
    said = tools.run_actions([agenda.parse(every)], tools.Reminders())[0]
    assert "remind me every" in said[0] and not agenda.events(), (every, said)

# reminders share the same dates
reminders = tools.Reminders()
for sentence, day in (("remind me on December 25 2030 at 9 am to call mom", dt.date(2030, 12, 25)),
                      ("remind me on 5 January 2030 at 9 am to call mom", dt.date(2030, 1, 5)), (f"remind me at 5 pm on {soon:%A} {the_nth} to call mom", soon), (f"remind me on {soon:%A} {the_nth} at 5 pm to call mom", soon)):
    got = tools.quick_reply(sentence)
    tools.run_actions(got[1], reminders)
    one = reminders.items.pop()
    assert dt.date.fromtimestamp(one["due"]) == day and one["text"] == "call mom", (sentence, one)
print("calendar talk: ok")
