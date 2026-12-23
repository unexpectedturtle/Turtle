"""Right after the laptop starts, Windows can block one of Turtle's files for a moment. Turtle tries again instead of staying deaf."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import sys
import types

import brain
import compat
import main

pauses, told = [], []
compat.pause = pauses.append


class Windows:
    """Blocks a module the first few times, as Smart App Control does. It stands in front of the real import."""

    def __init__(self, name, times, error=ImportError):
        self.name, self.left, self.error, self.asked = name, times, error, 0

    def find_spec(self, name, path=None, target=None):
        if name != self.name:
            return None
        self.asked += 1
        if self.left > 0:
            self.left -= 1
            raise self.error("DLL load failed while importing _x: An Application Control policy has blocked this file.")
        return None


def blocked(name, times, error=ImportError):
    sys.modules.pop(name, None)
    windows = Windows(name, times, error)
    sys.meta_path.insert(0, windows)
    pauses.clear(), told.clear()
    return windows


# blocked twice, then allowed: it waits, tries again and says once what it is waiting for
for error in (ImportError, OSError):                       # a Python file and a plain DLL give different errors
    windows = blocked("wave", 2, error)
    assert compat.load_patiently(["wave"], told.append) == []
    assert windows.asked == 3 and "wave" in sys.modules and told == ["wave"], (windows.asked, told)
    assert len(pauses) == 2 and pauses[0] <= 10 and pauses == sorted(pauses), pauses
    sys.meta_path.remove(windows)

# nothing blocked: no waiting at all
pauses.clear(), told.clear()
assert compat.load_patiently(["wave", "json"], told.append) == [] and not pauses and not told

# never allowed: it stops after a while and names the file, and still loads the others
windows = blocked("wave", 10 ** 6)
sys.modules.pop("colorsys", None)
assert compat.load_patiently(["wave", "colorsys"], told.append) == ["wave"] and "colorsys" in sys.modules
assert 10 * 60 <= sum(pauses) <= 30 * 60 and windows.asked <= 12, (sum(pauses), windows.asked)      # each try can show a Windows message
sys.meta_path.remove(windows)

# a part that isn't installed is not worth waiting for: load() knows what to do without it
pauses.clear()
assert compat.load_patiently(["no_such_part_of_turtle"], told.append) == [] and not pauses

# a part that is broken in another way isn't either: Turtle has a backup voice, and starts without voice ID
windows = blocked("wave", 1, RuntimeError)
assert compat.load_patiently(["wave", "json"], told.append) == [] and not pauses and not told
sys.meta_path.remove(windows)

# the whole start: the file that was blocked on 23 December 2026, twice in a row, and Turtle still gets ready
import audio  # noqa: E402
import listener  # noqa: E402
import speaker  # noqa: E402
import voice  # noqa: E402
import wake_word  # noqa: E402

nothing = lambda *args, **kwargs: types.SimpleNamespace(start=lambda: None, voiceprint=None)  # noqa: E731
listener.Transcriber = voice.Voice = speaker.VoiceID = wake_word.WakeWordDetector = audio.Microphone = nothing
brain.Brain.resume = lambda self: None
main.Assistant.check_brains = lambda self: None
statuses, notes = [], []
bridge = types.SimpleNamespace(status=types.SimpleNamespace(emit=statuses.append),
                               notify=types.SimpleNamespace(emit=lambda *words: notes.append(words)))
turtle = main.Assistant(bridge)
turtle.loop = lambda: statuses.append("listening")
sys.modules.pop("webrtcvad")                              # it is a small Python file around the blocked one
windows = blocked("_webrtcvad", 2)
turtle.run()
assert statuses[-1] == "listening" and windows.asked == 3 and len(pauses) == 2, (statuses, windows.asked, pauses)
assert any("Windows" in status for status in statuses) and not notes, (statuses, notes)
sys.meta_path.remove(windows)

# blocked for good: you hear it from Windows' notifications, not only from the log
sys.modules.pop("webrtcvad")
windows = blocked("_webrtcvad", 10 ** 6)
turtle.run()
assert len(notes) == 1 and "webrtcvad" in notes[0][1] and "again" in notes[0][1], notes
sys.meta_path.remove(windows)
print("blocked file: ok")
