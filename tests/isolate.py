"""Import this first in a test: it gives Turtle a throwaway data folder, so tests never
read your settings or memory and never write into your log."""

import atexit
import os
import shutil
import tempfile

FOLDER = tempfile.mkdtemp(prefix="turtle-test-")
os.environ["TURTLE_DATA_DIR"] = FOLDER
atexit.register(shutil.rmtree, FOLDER, ignore_errors=True)
