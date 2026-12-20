"""The dashboard: it draws, its buttons say sentences Turtle understands, and your day is read."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

import brain
import briefing
import dashboard
import diary
import todo
import tools

brain.internet_available = lambda timeout=1.5: True      # no network in a test
briefing.weather = lambda: ""

for _label, sentence in dashboard.BUTTONS:
    assert sentence is None or tools.quick_reply(sentence), sentence

board = dashboard.Dashboard()
assert not board.grab().isNull()                         # nothing read yet: still draws

todo.add("buy a usb stick")
diary.keep("what time is it", "Noon.", "instant")
board.day.next_reminders = lambda: [{"text": "Stretch", "due": __import__("time").time()}]
board.day.refresh()
assert board.day.data["todo"] == ["buy a usb stick"] or len(board.day.data["todo"]) == 1
assert board.day.data["talks"] == 1 and board.day.data["last"] == "what time is it"
assert any("Stretch" in words for _, words in board.day.data["line"])
for state in ("sleeping", "listening", "thinking", "speaking"):
    board.set_state(state)
    assert not board.grab().isNull()

said, switched = [], []
board.command.connect(said.append)
board.listening_switched.connect(switched.append)
for rect in board.button_rects:
    board.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(rect.center()), QPointF(rect.center()),
                                      Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
assert said == [s for _, s in dashboard.BUTTONS if s] and switched == [True]
assert dashboard.dotted("Turtle") == "T.U.R.T.L.E."
print("Dashboard: all good")
