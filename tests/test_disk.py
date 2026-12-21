"""The disk check only reads: it never changes a file."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import os
import tempfile
from pathlib import Path

import disk

home = Path(tempfile.mkdtemp(prefix="turtle-disk-"))
(home / "Downloads").mkdir()
(home / "Downloads" / "big.bin").write_bytes(b"x" * (80 * 1024 * 1024))
(home / "Videos").mkdir()
(home / "Videos" / "tiny.txt").write_text("hi")
(home / "Documents" / "deep" / "er").mkdir(parents=True)
(home / "Documents" / "deep" / "er" / "a.bin").write_bytes(b"y" * (60 * 1024 * 1024))
before = sorted(str(p) for p in home.rglob("*"))
text = disk.report(home, budget=5)
assert "Downloads 80 MB" in text and "Documents 60 MB" in text and "Videos" not in text, text
assert text.index("Downloads") < text.index("Documents") and "never delete" in text, text
assert sorted(str(p) for p in home.rglob("*")) == before and (home / "Downloads" / "big.bin").stat().st_size == 80 * 1024 * 1024
assert "more than" in disk.report(home, budget=-1) or "None of your usual" in disk.report(home, budget=-1)   # out of time: honest
assert "None of your usual" in disk.report(Path(tempfile.mkdtemp(prefix="turtle-empty-")), budget=2)
assert "free of" in disk.report()                                                                       # the real one runs
import tools
for words in ("what is filling my disk", "how much space do I have", "what's using my disk space", "disk space", "check my storage"):
    got = tools.quick_reply(words, remote=True)
    assert got and got[1] == [{"type": "disk"}], (words, got)
for words in ("delete my downloads", "clean my disk", "what is the space between words"):
    got = tools.quick_reply(words, remote=True)
    assert not got or got[1] != [{"type": "disk"}], (words, got)
print("disk check: all good")
