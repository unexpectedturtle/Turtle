"""While Turtle talks, double-checking a "Hey Turtle" must not freeze its voice mid-word."""
import time

import isolate  # noqa: F401  (throwaway data folder)
import config
import main

config.INTERRUPT_BY_VOICE = config.VERIFY_WAKE_WORD = True


class Quiet:
    def emit(self, *a):
        pass


class Bridge:
    state = level = caption = notify = status = Quiet()


class Mic:
    frames = 0

    def clear(self):
        pass

    def read(self, timeout=0):
        if self.frames:
            self.frames -= 1
            return b"frame"


class Detector:
    def process(self, frame):
        return True                      # Turtle's own voice "sounds like" the wake word every time

    def reset(self):
        pass


class Voice:
    speaking = stopped = False

    def __init__(self):
        self.gaps, self.halted = [], False

    def speak(self, text, on_level):
        for _ in range(40):              # 40 slices of sound
            self.stopped = self.halted
            if self.halted:
                break
            mic.frames = 1
            before = time.time()
            on_level(0.5)
            self.gaps.append(time.time() - before)
            time.sleep(0.02)

    def stop(self):
        self.halted = True


def run(answer):
    turtle = main.Assistant(Bridge())
    turtle.mic, turtle.detector, turtle.voice = mic, Detector(), Voice()

    def slow_check(frames, hint=True):
        time.sleep(0.3)                  # speech recognition takes a moment
        return answer

    turtle.really_said_hey_turtle = slow_check
    return turtle.say("Yes, boss."), turtle.voice


mic = Mic()
interrupted, voice = run(False)          # a false alarm: keeps talking, smoothly
assert max(voice.gaps) < 0.1, f"the voice froze for {max(voice.gaps):.2f}s"
assert not interrupted and len(voice.gaps) == 40

interrupted, voice = run(True)           # you really said it: it stops
assert interrupted and voice.halted and len(voice.gaps) < 40
assert max(voice.gaps) < 0.1
print("All speech checks passed.")
