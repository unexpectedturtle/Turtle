"""
mascot.py - a little robot turtle that lives on your desktop.

What it does:
  * sleeps, blinks, and follows your mouse with its head; wears a nightcap late at night
  * shows what Turtle is doing: listening, thinking, speaking
  * takes a stroll along the screen now and then
  * click to pet it (poke it too much and it hides in its shell), drag to carry it
  * feed it lettuce, ask it to dance, spin, wave, swim or stretch ("Turtle, dance")
  * celebrates when you finish something on your to-do list, waves when you come back to the laptop,
    and nods along when Spotify is playing
  * counts down to your next reminder, and frets when the battery is low
  * right-click for a menu of real actions: briefing, focus timer, notes, screenshot...

The body, head and legs are separate pictures (assets/mascot) that turn around their joints. To look
solid, every foot has its own shadow, and the reflections on the shell slide when your mouse moves.
The eyes, lights and everything around the turtle are drawn in code.
"""

import json
import math
import random
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

import config
from ui import ASSETS, MENU_STYLE, face

SIZE = 0.132                                # how big the robot is, compared with the photo it was cut from
GROUND, MIDDLE = 158, 100                   # where the floor and the middle of the turtle are
BUBBLE_LINE, LOW = QColor(90, 200, 255), QColor(255, 120, 90)
# The colour of its eyes and the lights in its shell, for each mood.
LIGHTS = {"idle": QColor(60, 200, 255), "thinking": QColor(140, 160, 255), "speaking": QColor(90, 235, 255),
          "happy": QColor(70, 240, 200), "dance": QColor(70, 240, 200), "celebrate": QColor(70, 240, 200), "eat": QColor(150, 235, 110),
          "dizzy": QColor(255, 215, 100)}
# The joint of each leg (a point in the photo) and where it is in the step.
LEGS = {"far_rear": (560, 700, 3.14), "far_front": (1205, 590, 0.0), "near_rear": (290, 600, 0.0), "near_front": (760, 560, 3.14)}
FEET = {"far_rear": 548, "far_front": 1318, "near_rear": 205, "near_front": 770}      # where each foot stands (x in the photo)
PETTING = ["Hehe!", "That tickles!", "Hi there!", "I like that.", "Slow and steady.", "Double-click to talk!",
           "You're the best.", "Shell yeah!"]
CHATTER = ["Drink some water?", "Sit up straight!", "Time for a stretch?", "I'm here if you need me.",
           "Save your work!", "Rest your eyes a moment."]
# The menu's actions are ordinary sentences, handled exactly as if you had said them.
MENU = [("Morning briefing", "brief me"), ("Start a 25 minute focus", "start a focus session"),
        ("What did I miss?", "what did I miss"), ("Check yourself", "check yourself"),
        ("Read my notes", "read my notes"), ("Take a screenshot", "take a screenshot"),
        ("Work mode", "work mode"), ("Tell me a joke", "tell me a joke")]
TRICKS = {"dance": 4.0, "spin": 1.6, "jump": 1.4, "eat": 3.0, "hide": 3.5, "dizzy": 2.5,
          "celebrate": 3.5, "wave": 2.6, "stretch": 3.2, "swim": 5.0}
AWAY_SECONDS, WELCOME_EVERY = 300, 1800     # no mouse or keyboard for 5 minutes = you went away


def at(x, y) -> QPointF:
    """A point in the photo, as a point in this little window."""
    return QPointF(10 + (x - 80) * SIZE, GROUND - (850 - y) * SIZE)


def plate(x, y, size) -> QPolygonF:
    """A small hexagon, like the plates of the shell."""
    return QPolygonF([QPointF(x + size * math.cos(math.radians(60 * k)), y + size * math.sin(math.radians(60 * k)))
                      for k in range(6)])


def _shade(start, end, first, last) -> QLinearGradient:
    """A colour that fades from `first` to `last`."""
    fade = QLinearGradient(start, end)
    fade.setColorAt(0, first)
    fade.setColorAt(1, last)
    return fade


class Mascot(QWidget):
    talk_requested = Signal()
    command_requested = Signal(str)
    hidden_by_user = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(200, 170)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to pet me, double-click to talk, right-click for more")
        self.parts = {}                      # the pictures, scaled for this screen
        self.state = "sleeping"              # what Turtle is doing
        self.words, self.words_until = "", 0.0
        self.happy_until = 0.0
        self.awake_until = 0.0               # stays up for a while after you play with it
        self.trick, self.trick_until = "", 0.0
        self.pokes = []                      # times of recent clicks
        self.drag_from, self.moved = None, False
        self.walk_to = None                  # x position it is strolling towards
        self.facing = 1                      # 1 = right, -1 = left
        self.next_walk = time.time() + random.uniform(40, 90)
        self.next_chat = time.time() + random.uniform(900, 1800)
        self.walking_allowed = lambda: config.MASCOT_WALKS
        self.next_due = lambda: None         # main.py: the soonest reminder, or None
        self.low_battery = lambda: False     # main.py: is the battery running out?
        self.busy_screen = lambda: False     # main.py: full-screen game or presentation in front?
        self.music = lambda: False           # main.py: is Spotify playing?
        self.quiet_for = lambda: 0.0         # main.py: seconds since you touched the mouse or keyboard
        self._busy = self._music = self._away = False
        self.tuck, self._tucked_at = 0.0, time.time()      # 0 = standing, 1 = inside its shell
        self._welcomed = time.time()
        self._low, self._due, self._looked = False, None, 0.0
        self.file = config.DATA_DIR / "mascot.json"
        self._place()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)

    # ------------------------------------------------------------ where it sits
    def _screen(self):
        screen = QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()
        return screen.availableGeometry()

    def _place(self):
        screen = QApplication.primaryScreen().availableGeometry()
        x, y = screen.right() - self.width() - 24, screen.bottom() - self.height() - 8
        try:
            saved = json.loads(self.file.read_text("utf-8"))
            x = max(screen.left(), min(int(saved["x"]), screen.right() - self.width()))
            y = max(screen.top(), min(int(saved["y"]), screen.bottom() - self.height()))
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            pass
        self.move(x, y)
        self.home = QPoint(x, y)

    def _remember_place(self):
        self.home = self.pos()
        try:
            self.file.write_text(json.dumps({"x": self.x(), "y": self.y()}), "utf-8")
        except OSError:
            pass

    # ------------------------------------------------------------ what it does
    def set_state(self, state):
        self.state = state
        if state != "sleeping":
            self.awake_until = time.time() + 6
            self.walk_to = None              # stand still and pay attention
        self.update()

    def say(self, words, seconds=2.5):
        self.words, self.words_until = words, time.time() + seconds

    def do_trick(self, name):
        if name not in TRICKS:
            return
        self.trick, self.trick_until = name, time.time() + TRICKS[name]
        self.awake_until = self.trick_until + 8
        self.walk_to = None
        if name == "eat":
            self.say("Lettuce! Thank you!", TRICKS[name])
        elif name == "dizzy":
            self.say("Whoa, dizzy...", TRICKS[name])
        elif name == "celebrate":
            self.say(random.choice(["You did it!", "Hooray!", "Well done!"]), TRICKS[name])
        self.update()

    def pet(self):
        now = time.time()
        self.pokes = [t for t in self.pokes if now - t < 4] + [now]
        self.awake_until = now + 12
        if len(self.pokes) >= 6:             # that's enough poking
            self.pokes = []
            self.happy_until = 0.0
            self.do_trick("hide")
            self.say("Too much! I'm hiding.", TRICKS["hide"])
            return
        self.happy_until = now + 2.0
        self.say(random.choice(PETTING))
        self.update()

    def hear(self, answer):
        """Show the start of the answer in the bubble, so the little turtle is the one talking."""
        words = " ".join(str(answer).split())
        self.say(words if len(words) <= 24 else words[:23].rsplit(" ", 1)[0] + "\u2026", 5)
        self.update()

    def announce(self, words):
        """A reminder is going off: jump up and show it."""
        self.do_trick("jump")
        self.say(words[:24], 8)

    def current_trick(self) -> str:
        return self.trick if time.time() < self.trick_until else ""

    def mood(self) -> str:
        now = time.time()
        if self.drag_from is not None and self.moved:
            return "carried"
        if self.current_trick():
            return self.current_trick()
        if now < self.happy_until:
            return "happy"
        if self.state != "sleeping":
            return self.state
        if self.walk_to is not None:
            return "walking"
        if self._music and not self._away and not self._night():
            return "grooving"
        return "idle" if now < self.awake_until else "asleep"

    def countdown(self) -> str:
        """'stretch 4:05' when a reminder is less than an hour away."""
        item = self._due
        if not item:
            return ""
        left = int(item["due"] - time.time())
        if not 0 < left < 3600:
            return ""
        label = item["text"] if len(item["text"]) <= 14 else item["text"][:13] + "\u2026"
        return f"{label}  {left // 60}:{left % 60:02d}"

    # ------------------------------------------------------------ time passing
    def tick(self):
        now = time.time()
        if now - self._looked > 5:
            self._looked = now
            try:
                self._due, self._low = self.next_due(), self.low_battery()
                self._busy = self.busy_screen()
                self._music = self.music()
                self._notice_you(now, self.quiet_for())
            except Exception:                # never let a hiccup here stop the animation
                self._due, self._low = None, False
        self._stroll(now)
        if now > self.next_chat:
            self.next_chat = now + random.uniform(1500, 2700)
            if self.state == "sleeping" and not self._night() and not self._busy:
                self.awake_until = now + 8
                self.say(random.choice(CHATTER), 6)
        moving = self._tuck_in(now)
        self.ticks = getattr(self, "ticks", 0) + 1
        if self.isVisible() and (moving or self.ticks % 3 == 0 or self.mood() != "asleep"):   # asleep: save battery
            self.update()

    def _tuck_in(self, now) -> bool:
        """Pulls slowly into the shell to sleep, quickly to hide, and comes out when it wakes. True while moving."""
        passed, self._tucked_at = min(0.2, max(0.0, now - self._tucked_at)), now
        mood = self.mood()
        before = self.tuck
        if mood in ("asleep", "hide"):
            self.tuck = min(1.0, self.tuck + passed / (1.8 if mood == "asleep" else 0.3))
        else:
            self.tuck = max(0.0, self.tuck - passed / 0.45)
        return self.tuck != before

    def _notice_you(self, now, quiet):
        """Waves when you come back after a while away (at most every half hour)."""
        if quiet >= AWAY_SECONDS:
            self._away = True
        elif self._away:
            self._away = False
            if now - self._welcomed > WELCOME_EVERY and self.state == "sleeping" and not self._busy:
                self._welcomed = now
                self.do_trick("wave")
                self.say("Welcome back!", 4)

    def _stroll(self, now):
        if self.walk_to is None:
            if now < self.next_walk:
                return
            self.next_walk = now + random.uniform(60, 180)
            if self._busy or not self.walking_allowed() or self.state != "sleeping" or self.drag_from is not None:
                return
            screen = self._screen()
            left, right = screen.left(), screen.right() - self.width()
            target = self.x() + random.choice((-1, 1)) * random.randint(120, 420)
            self.walk_to = max(left, min(target, right))
            self.facing = 1 if self.walk_to >= self.x() else -1
            return
        step = self.walk_to - self.x()
        if abs(step) <= 2 or not self.walking_allowed():
            self.walk_to = None
            self.awake_until = now + 3
            self.home = self.pos()
            return
        self.move(self.x() + (2 if step > 0 else -2), self.y())

    def _night(self) -> bool:
        hour = time.localtime().tm_hour
        return hour >= 23 or hour < 6

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_from, self.moved = event.globalPosition().toPoint() - self.pos(), False
            self.walk_to = None

    def mouseMoveEvent(self, event):
        if self.drag_from is not None:
            target = event.globalPosition().toPoint() - self.drag_from
            if self.moved or (target - self.pos()).manhattanLength() > 6:
                if not self.moved:
                    self.say("Wheee!", 1.5)
                self.moved = True
                self.move(target)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or self.drag_from is None:
            return
        self.drag_from = None
        if self.moved:
            self.awake_until = time.time() + 5
            self.next_walk = time.time() + 120
            self._remember_place()
        else:
            self.pet()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.happy_until = 0.0
            self.say("I'm listening!")
            self.talk_requested.emit()

    def build_menu(self) -> QMenu:
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLE)
        menu.addAction(f"Talk to {config.NAME}", self.talk_requested.emit)
        for label, sentence in MENU:
            menu.addAction(label, lambda s=sentence: self.command_requested.emit(s))
        menu.addSeparator()
        for label, trick in (("Give me lettuce", "eat"), ("Dance", "dance"), ("Spin", "spin"), ("Wave", "wave"),
                             ("Swim", "swim"), ("Stretch", "stretch")):
            menu.addAction(label, lambda t=trick: self.do_trick(t))
        menu.addAction("Stop walking" if config.MASCOT_WALKS else "Let me walk around",
                       lambda: self.command_requested.emit("stop walking" if config.MASCOT_WALKS else "walk around"))
        menu.addSeparator()
        menu.addAction("Hide the mascot", self.hidden_by_user.emit)
        return menu

    def contextMenuEvent(self, event):
        self.build_menu().exec(event.globalPos())

    # ------------------------------------------------------------ drawing
    def _part(self, name) -> QPixmap:
        """One piece of the robot, scaled once for this screen and then reused."""
        ratio = self.devicePixelRatioF()
        if (name, ratio) not in self.parts:
            picture = QPixmap(str(ASSETS / "mascot" / f"{name}.png"))
            if not picture.isNull():
                picture = picture.scaledToWidth(round(1400 * SIZE * ratio), Qt.SmoothTransformation)
                picture.setDevicePixelRatio(ratio)
            self.parts[(name, ratio)] = picture
        return self.parts[(name, ratio)]

    def _draw_part(self, p, name, joint=None, turn=0.0, drop=0.0, squash=1.0):
        """Draw a piece, turned by `turn` degrees around its `joint`."""
        p.save()
        p.translate(0, drop)
        if joint:
            p.translate(joint)
            p.rotate(turn)
            p.scale(1, squash)
            p.translate(-joint)
        p.drawPixmap(at(60, 110), self._part(name))
        p.restore()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        now, mood = time.time(), self.mood()
        p.save()
        self._draw_turtle(p, now, mood)
        p.restore()
        self._draw_extras(p, now, mood)
        p.end()

    def _light(self, now, mood):
        """The colour of its lights, and how bright they are (0..1)."""
        color = LIGHTS.get(mood, LIGHTS["idle"])
        if self._low and mood in ("idle", "asleep", "walking"):
            color = LOW
        if mood == "asleep":
            return color, 0.18 + 0.14 * math.sin(now * 1.4)
        if mood == "speaking":
            return color, 0.65 + 0.35 * abs(math.sin(now * 7))
        if mood == "thinking":
            return color, 0.6 + 0.4 * math.sin(now * 5)
        return color, (1.0 if mood in ("happy", "jump", "dance", "eat", "listening", "celebrate") else 0.8) - 0.1 * math.sin(now * 2)

    def _draw_turtle(self, p, now, mood):
        asleep = mood == "asleep"
        color, bright = self._light(now, mood)
        hop = 0.0
        if mood in ("happy", "jump", "celebrate"):
            hop = -abs(math.sin(now * 9)) * {"happy": 8, "jump": 22}.get(mood, 14)
        elif mood == "swim":                                            # gently up, along, and down again
            hop = -16 * min(1.0, (self.trick_until - now) * 1.5, (TRICKS["swim"] - self.trick_until + now) * 1.5) + 3 * math.sin(now * 2.5)
        breath = math.sin(now * (1.4 if asleep else 2.4)) * 0.8
        tuck = self.tuck * self.tuck * (3 - 2 * self.tuck)              # starts and ends gently
        sink = breath * (1 - tuck) + 25.0 * tuck + (abs(math.sin(now * 8)) * 1.5 if mood == "walking" else 0)
        if tuck:
            sink = min(25.0, sink)

        # its light on the floor, and the shadow
        p.setPen(Qt.NoPen)
        lift = max(0.0, min(1.0, -hop / 22))
        floor = QRadialGradient(QPointF(0, 0), 1)
        floor.setColorAt(0, QColor(color.red(), color.green(), color.blue(), int(110 * bright)))
        floor.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
        p.save()
        p.translate(MIDDLE, GROUND)
        p.scale(94, 10)
        p.setBrush(floor)
        p.drawEllipse(QPointF(0, 0), 1, 1)
        p.restore()
        self._shadow(p, MIDDLE - 2, GROUND - 1, 88 - 14 * lift, 9, 150 - 80 * lift)
        if mood not in ("hide", "spin", "carried"):
            for name, x in FEET.items():                                # each foot presses on the floor
                step = now * 8 + LEGS[name][2]
                up = max(0.0, math.cos(step)) if mood in ("walking", "dance") else 0.0
                x = at(x, 0).x()
                self._shadow(p, 2 * MIDDLE - x if self._turned(mood) else x, GROUND - (5 if "far" in name else 1), 22, 4,
                             (190 if "near" in name else 150) * (1 - .7 * up) * (1 - lift) * (1 - tuck))

        # whole-body moves: facing left, spinning, dancing, wobbling
        p.translate(MIDDLE, GROUND - 40 + hop)
        if mood == "spin":
            p.scale(math.cos((self.trick_until - now) / TRICKS["spin"] * math.pi * 4), 1)
        elif mood == "dance":
            p.rotate(math.sin(now * 8) * 7)
        elif mood == "dizzy":
            p.rotate(math.sin(now * 5) * 5)
        elif mood == "carried":
            p.rotate(math.sin(now * 7) * 7)
        elif mood == "swim":
            p.rotate(-5 + math.sin(now * 2.5 + 1) * 4)
        elif mood == "wave":                                            # make room for the raised foot
            p.translate(-8 * max(0.0, min(1.0, (self.trick_until - now) * 3, (TRICKS["wave"] - self.trick_until + now) * 3)), 0)
        elif mood == "stretch":                                         # bottom up, nose forward
            p.rotate(3.5 * self._stretching(now))
        if self._turned(mood):
            p.scale(-1, 1)
        p.translate(-MIDDLE, -(GROUND - 40))
        if self._part("body").isNull():
            self._draw_plain(p, color, sink)
            return

        if tuck < 1:
            self._draw_legs(p, now, mood, sink, ("far_rear", "far_front"), 1 - tuck)
            if mood == "carried":
                sink *= tuck
            self._draw_part(p, "body", drop=sink)
            p.setOpacity(max(0.0, min(1.0, bright)) * (1 - tuck))
            self._draw_part(p, "glow", drop=sink)
        if tuck > 0:                                                    # the dark opening of the shell
            p.setOpacity(min(1.0, tuck * 1.6))
            self._draw_part(p, "closed", drop=sink)
        p.setOpacity(0.55 if asleep else 1.0)
        p.save()
        p.translate(-3.5 * self._mouse_side() + 0.8 * math.sin(now * 0.7), 0)          # glass: the reflection moves, the shell doesn't
        self._draw_part(p, "shine", drop=sink)
        p.restore()
        p.setOpacity(1.0)
        if tuck < 1:
            p.save()                                                    # the head slides back into the opening
            p.setOpacity(min(1.0, (1 - tuck) * 2.5))
            joint = at(1010, 480) + QPointF(0, sink)
            p.translate(joint)
            p.scale(1 - .75 * tuck, 1 - .75 * tuck)
            p.translate(-joint)
            self._draw_head(p, now, mood, sink, color, bright)
            p.restore()
            self._draw_legs(p, now, mood, sink, ("near_rear", "near_front"), 1 - tuck)
            return
        if asleep:                                                      # two closed eyes, deep inside
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 110 + int(60 * math.sin(now * 1.4))), 1.3,
                          Qt.SolidLine, Qt.RoundCap))
            for x in (985, 1045):
                p.drawArc(QRectF(at(x, 480).x() - 3, at(x, 480).y() + sink - 2, 6, 3.6), 180 * 16, 180 * 16)
            if self._night():                                           # the nightcap goes on the shell
                p.translate(at(905, 205) - at(1200, 250) + QPointF(0, sink))
                self._draw_nightcap(p)
        elif (now % 1.7) > 0.2:                                         # hiding: two eyes in the dark
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            for x in (985, 1045):
                p.drawEllipse(at(x, 480) + QPointF(0, sink), 3.0, 2.2)

    def _shadow(self, p, x, y, wide, high, strength):
        """A soft shadow: darkest in the middle, with no edge. Painted once, then stretched to fit."""
        if "shadow" not in self.parts:
            soft = QRadialGradient(QPointF(32, 32), 32)
            for place, part in ((0, 1.0), (.45, .62), (.75, .2), (1, 0)):
                soft.setColorAt(place, QColor(0, 4, 10, int(255 * part)))
            blob = QPixmap(64, 64)
            blob.fill(Qt.transparent)
            brush = QPainter(blob)
            brush.fillRect(0, 0, 64, 64, soft)
            brush.end()
            self.parts["shadow"] = blob
        p.setOpacity(max(0.0, min(1.0, strength / 255)))
        p.drawPixmap(QRectF(x - wide, y - high, 2 * wide, 2 * high), self.parts["shadow"], QRectF(0, 0, 64, 64))
        p.setOpacity(1.0)

    def _mouse_side(self) -> float:
        """Where your mouse is: -1 far to the left, 1 far to the right (as the turtle sees it)."""
        away = (self.mapFromGlobal(QCursor.pos()).x() - self.width() / 2) / 700
        return max(-1.0, min(1.0, away)) * self.facing

    def _draw_legs(self, p, now, mood, sink, names, out=1.0):
        """The diagonal pairs step together, like a real turtle's."""
        moving = mood in ("walking", "dance", "carried", "swim")
        for name in names:
            x, y, phase = LEGS[name]
            step = now * (14 if mood == "carried" else 8) + phase
            if mood == "swim":
                step = now * 4 + phase
            turn = math.sin(step) * {"walking": 9, "swim": 15}.get(mood, 6) if moving else 0.0
            if mood == "wave" and name == "far_front":                 # hello!
                up = min(1.0, (self.trick_until - now) * 3, (TRICKS["wave"] - self.trick_until + now) * 3)
                turn = -max(0.0, up) * (50 + 14 * math.sin(now * 11))
            lift = max(0.0, math.cos(step)) * 3 if moving else 0.0
            length = (850 - y) * SIZE                                   # from the joint to the floor
            p.save()
            if out < 1:                                                 # pulled up into the shell
                p.setOpacity(min(1.0, out * 2.5))
                hip = at(x, y) + QPointF(0, sink)
                p.translate(hip)
                p.scale(.35 + .65 * out, .35 + .65 * out)
                p.translate(-hip)
            self._draw_part(p, name, at(x, y), turn, sink - lift, max(0.5, (length - sink) / length))
            p.restore()

    def _stretching(self, now) -> float:
        """0 = standing, 1 = fully stretched (slowly there and back)."""
        return max(0.0, math.sin((self.trick_until - now) / TRICKS["stretch"] * math.pi))

    def _draw_head(self, p, now, mood, sink, color, bright):
        p.save()
        joint = at(1010, 480)
        reach = 5.0 * self._stretching(now) if mood == "stretch" else 0.0
        p.translate(joint + QPointF(reach, sink - reach * 0.6))
        p.rotate(self._head_turn(now, mood))
        p.translate(-joint)
        self._draw_part(p, "head")
        self._draw_eye(p, now, mood, color)
        if mood in ("speaking", "carried", "jump", "eat"):              # light behind the mouth
            path = QPainterPath(at(1150, 372))
            path.lineTo(at(1225, 362))
            path.lineTo(at(1352, 362))
            p.setBrush(Qt.NoBrush)
            open_wide = 0.5 + 0.5 * abs(math.sin(now * 11) * math.sin(now * 4.3)) if mood == "speaking" else 0.8
            for width, strength in ((4.2 * open_wide, 60), (1.7 * open_wide, 235)):
                p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), int(strength * bright)), width,
                              Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
        if mood == "eat":
            self._draw_leaf(p, now)
        if self._night() and mood in ("asleep", "idle"):
            self._draw_nightcap(p)
        p.restore()

    def _head_turn(self, now, mood) -> float:
        """How far the head tips: down is positive."""
        if mood == "asleep":
            return 15 + math.sin(now * 1.4)
        if mood == "listening":
            return -7 + math.sin(now * 2)
        if mood == "thinking":
            return -5 + 3 * math.sin(now * 1.6)
        if mood == "speaking":
            return 2.5 * math.sin(now * 6)
        if mood == "eat":
            return 7 * abs(math.sin(now * 7))
        if mood in ("happy", "dance", "celebrate"):
            return 4 * math.sin(now * 9)
        if mood == "grooving":
            return 4.5 * abs(math.sin(now * 5.2)) - 2
        if mood == "stretch":
            return -9 * self._stretching(now)
        if mood == "swim":
            return -4 + 3 * math.sin(now * 2.5)
        if mood == "dizzy":
            return 8 * math.sin(now * 5)
        mouse = self.mapFromGlobal(QCursor.pos())                       # otherwise it looks at your mouse
        away = max(60.0, abs(mouse.x() - self.width() / 2))
        return max(-9.0, min(10.0, math.degrees(math.atan2(mouse.y() - 85, away)) * 0.2))

    def _draw_eye(self, p, now, mood, color):
        def stroke(points, width):
            path = QPainterPath(at(*points[0]))
            for point in points[1:]:
                path.lineTo(at(*point))
            p.setBrush(Qt.NoBrush)
            for size, strength in ((width + 3, 80), (width, 255)):
                p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), strength), size,
                              Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)

        if mood == "asleep" or (now % 4.2) < 0.14:
            stroke([(1170, 284), (1232, 302)], 1.2)
        elif mood in ("happy", "dance", "eat", "celebrate", "stretch"):
            stroke([(1164, 300), (1194, 266), (1234, 300)], 2.0)
        elif mood == "dizzy":
            stroke([(1172, 264), (1228, 308)], 1.7)
            stroke([(1228, 264), (1172, 308)], 1.7)
        else:
            big = 1.35 if mood in ("listening", "carried", "jump") else 1.1
            shape = QPolygonF([at(1196 + (x - 1196) * big, 284 + (y - 284) * big)
                               for x, y in ((1160, 262), (1204, 266), (1238, 296), (1190, 294))])
            glow = QRadialGradient(at(1196, 282), 11)
            glow.setColorAt(0, QColor(color.red(), color.green(), color.blue(), 170))
            glow.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(at(1196, 282), 11, 9)
            p.setBrush(QColor(2, 10, 18))                                # the socket
            p.drawPolygon(QPolygonF([at(1196, 282) + (q - at(1196, 282)) * 1.35 for q in shape]))
            lens = QRadialGradient(at(1190, 276), 8)
            lens.setColorAt(0, color.lighter(165))
            lens.setColorAt(0.5, color)
            lens.setColorAt(1, color.darker(260))
            p.setBrush(lens)
            p.drawPolygon(shape)
            look = QPointF(1.2 * self._mouse_side(), 0)
            p.setBrush(QColor(3, 16, 28))                               # the pupil looks at your mouse
            p.drawEllipse(at(1200, 281) + look, 1.0, 1.9 * (1.1 if big > 1.2 else 1.0))
            p.setBrush(QColor(255, 255, 255, 230))                      # a wet-looking glint
            p.drawEllipse(at(1184, 273), 0.8, 0.8)

    def _draw_leaf(self, p, now):
        left = max(0.25, (self.trick_until - now) / TRICKS["eat"])
        p.save()
        p.translate(at(1350, 392))
        p.rotate(-20)
        p.scale(left, left)
        for turn, long, shade in ((24, 15, 0.72), (-22, 15, 0.86), (2, 18, 1.0)):      # three curly leaves, the back ones darker
            p.save()
            p.rotate(turn)
            leaf = QPainterPath(QPointF(-5, 0))
            edge = [(0, -5), (4, -6.5), (7, -5.5), (10, -6.5), (13, -4), (long, 0), (13, 4), (10, 6.5), (7, 5.5), (4, 6.5), (0, 5)]
            for (x1, y1), (x2, y2) in zip([(-5, 0)] + edge, edge + [(-5, 0)]):
                leaf.quadTo(QPointF((x1 + x2) / 2 + (y2 - y1) * .18, (y1 + y2) / 2 * 1.25), QPointF(x2, y2))
            fresh = _shade(QPointF(-4, -6), QPointF(long, 7), QColor(int(205 * shade), int(245 * shade), int(130 * shade)),
                           QColor(int(70 * shade), int(150 * shade), int(45 * shade)))
            p.setPen(QPen(QColor(38, 92, 30), 0.6))
            p.setBrush(fresh)
            p.drawPath(leaf)
            p.setPen(QPen(QColor(225, 250, 190, 190), 0.8))
            p.drawLine(QPointF(-3, 0), QPointF(long - 3, 0))
            for x in (2, 6, 10):
                p.drawLine(QPointF(x, 0), QPointF(x + 2, -3.2))
                p.drawLine(QPointF(x, 0), QPointF(x + 2, 3.2))
            p.restore()
        p.restore()

    def _draw_nightcap(self, p):
        x, y = at(1200, 250).x(), at(1200, 250).y()
        cap = QPainterPath(QPointF(x - 14, y + 1))
        cap.cubicTo(x - 12, y - 18, x - 2, y - 30, x - 22, y - 25)
        cap.cubicTo(x - 2, y - 40, x + 18, y - 24, x + 17, y - 4)
        cap.closeSubpath()
        p.setPen(QPen(QColor(6, 24, 40), 1.4))
        p.setBrush(_shade(QPointF(x, y - 34), QPointF(x, y), QColor(60, 120, 190), QColor(18, 48, 88)))
        p.drawPath(cap)
        p.setPen(QPen(QColor(190, 230, 250), 3.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x - 14, y + 1), QPointF(x + 17, y - 4))
        p.setPen(Qt.NoPen)
        p.setBrush(LIGHTS["idle"])
        p.drawEllipse(QPointF(x - 22, y - 24), 3.4, 3.4)

    def _draw_plain(self, p, color, sink):
        """A simple shell, for when the picture files are missing."""
        shell = QPainterPath(QPointF(30, 140 + sink))
        shell.cubicTo(30, 50 + sink, 150, 50 + sink, 150, 140 + sink)
        shell.closeSubpath()
        p.setPen(QPen(color, 2.5))
        p.setBrush(QColor(8, 22, 36))
        p.drawPath(shell)
        p.drawEllipse(QPointF(164, 112 + sink), 16, 13)
        p.setBrush(color)
        p.drawEllipse(QPointF(169, 109 + sink), 3, 3)

    def _turned(self, mood) -> bool:
        return self.facing < 0 and mood in ("walking", "idle", "asleep", "grooving")

    def _draw_extras(self, p, now, mood):
        """Things around the turtle: zzz, thought dots, music notes, speech bubble, countdown."""
        def pale(strength):
            return QColor(175, 225, 255, int(strength))

        side = -1 if self._turned(mood) else 1
        if mood == "asleep" and now >= self.words_until:
            for i in range(3):
                t = (now * 0.45 + i / 3) % 1.0
                p.setFont(face(8 + 6 * t, weight=QFont.Bold))
                p.setPen(pale(220 * (1 - t)))
                p.drawText(QPointF((158 if side > 0 else 34) + 22 * t * side, 78 - 46 * t), "z")
        if mood == "thinking":
            p.setPen(Qt.NoPen)
            for i in range(3):
                p.setBrush(pale(90 + 140 * max(0, math.sin(now * 5 - i))))
                p.drawPolygon(plate(150 + i * 14, 54 - i * 4, 5))
        if mood == "listening":                                         # sound reaching it
            p.setBrush(Qt.NoBrush)
            for i in range(3):
                t = (now * 0.9 + i / 3) % 1.0
                p.setPen(QPen(pale(220 * (1 - t)), 1.6, Qt.SolidLine, Qt.RoundCap))
                r = 8 + 14 * (1 - t)
                p.drawArc(QRectF(176 - r, 54 - r, 2 * r, 2 * r), 20 * 16, 70 * 16)
        if mood == "speaking":                                          # its voice going out
            p.setBrush(Qt.NoBrush)
            for i in range(3):
                t = (now * 1.1 + i / 3) % 1.0
                p.setPen(QPen(pale(230 * (1 - t)), 1.8, Qt.SolidLine, Qt.RoundCap))
                r = 6 + 16 * t
                p.drawArc(QRectF((176 if side > 0 else 24) - r, 72 - r, 2 * r, 2 * r), (-35 if side > 0 else 145) * 16, 70 * 16)
        if mood == "celebrate":                                         # confetti
            p.setPen(Qt.NoPen)
            for i in range(26):
                t = (now * 0.7 + i * 0.137) % 1.0
                color = (LIGHTS["idle"], LIGHTS["happy"], LIGHTS["dizzy"], QColor(255, 110, 160))[i % 4]
                p.setBrush(QColor(color.red(), color.green(), color.blue(), int(255 * (1 - t) ** 0.6)))
                p.save()
                p.translate(8 + (i * 53) % 186 + 7 * math.sin(now * 3 + i), 36 + 112 * t)
                p.rotate(now * 260 + i * 40)
                p.drawRect(QRectF(-2.2, -1.4, 4.4, 2.8 * abs(math.sin(now * 6 + i)) + 0.6))
                p.restore()
        if mood == "swim":                                              # bubbles
            for i in range(7):
                t = (now * 0.45 + i / 7) % 1.0
                size = 1.6 + (i * 1.7) % 3.4
                p.setPen(QPen(pale(200 * (1 - t)), 0.9))
                p.setBrush(pale(40 * (1 - t)))
                p.drawEllipse(QPointF(22 + (i * 47) % 160 + 5 * math.sin(now * 3 + i * 2), 132 - 96 * t), size, size)
                p.setPen(Qt.NoPen)
                p.setBrush(pale(230 * (1 - t)))
                p.drawEllipse(QPointF(21 + (i * 47) % 160 + 5 * math.sin(now * 3 + i * 2), 131 - 96 * t), size * .25, size * .25)
        if mood in ("dance", "grooving"):
            p.setFont(QFont("Segoe UI Symbol", 13 if mood == "dance" else 10, QFont.Bold))
            for i in range(3 if mood == "dance" else 2):
                t = (now * 0.8 + i / 3) % 1.0
                p.setPen(pale(230 * (1 - t)))
                p.drawText(QPointF(30 + i * 62, 62 - 30 * t), "\u266a" if i % 2 else "\u266b")
        if mood == "dizzy":
            p.setPen(Qt.NoPen)
            p.setBrush(LIGHTS["dizzy"])
            for i in range(3):
                angle = now * 4 + i * 2.09
                p.drawPolygon(plate(160 + 22 * math.cos(angle), 60 + 7 * math.sin(angle), 3.6))
        if self._low and mood in ("idle", "asleep", "walking"):
            p.setPen(QPen(LOW, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(10, 46, 20, 11), 2, 2)
            p.fillRect(QRectF(12, 48, 4, 7), LOW)
            p.fillRect(QRectF(30, 49, 3, 5), LOW)
        words = self.words if now < self.words_until else self.countdown()
        if words:
            p.setFont(face(10))
            width = min(196, p.fontMetrics().horizontalAdvance(words) + 24)
            left, top, right, low, cut = (200 - width) / 2, 5, (200 + width) / 2, 31, 7
            bubble = QPolygonF([QPointF(*q) for q in ((left + cut, top), (right, top), (right, low - cut), (right - cut, low),
                                                     (left, low), (left, top + cut))])
            p.setPen(QPen(BUBBLE_LINE, 1.3))
            p.setBrush(QColor(4, 18, 30, 238))
            p.drawPolygon(bubble)
            p.setPen(QColor(228, 242, 252))
            p.drawText(QRectF(left, top, width, low - top), Qt.AlignCenter, words)
