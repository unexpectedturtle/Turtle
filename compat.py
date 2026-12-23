"""
compat.py - small workarounds so Turtle runs on PCs with Windows "Smart App Control".

Smart App Control blocks some compiled files (DLLs) that don't have a good reputation yet.
On this laptop it blocks two libraries that Turtle doesn't actually need:

  * PyAV ("av")    - faster-whisper imports it to decode audio FILES. Turtle gives
                     faster-whisper raw microphone audio, so it never uses PyAV.
  * scikit-learn   - openWakeWord imports it for an optional training helper that
                     Turtle doesn't use.

We never even try to load them (trying is what makes Windows pop up a "Part of this
app has been blocked" warning). Instead we put tiny placeholder ("stub") modules in
their place, so the parts Turtle DOES use load normally.

Import this module before faster_whisper or openwakeword:  import compat

It can also block a file that is normally fine, for a moment right after the laptop starts (most likely because it
can't ask Microsoft about it before the Wi-Fi is there). load_patiently() tries again until Windows allows it.
"""

import importlib
import logging
import sys
import time
import types

log = logging.getLogger("turtle.compat")
WAITS = (5, 10, 20, 40, 60, 120, 300, 300, 300)      # about 19 minutes. Not more often: Windows can show a message at each try
pause = time.sleep


def load_patiently(names, tell) -> list:
    """Load these modules, and wait for the ones Windows blocks. tell(name) is called once when the waiting starts.
    Returns the names that are still blocked at the end. A module that is missing or broken is left to whoever needs it."""
    waits, told, still_blocked = iter(WAITS), False, []
    for name in names:
        while True:
            try:
                importlib.import_module(name)
                break
            except ModuleNotFoundError:
                break
            except (ImportError, OSError) as error:      # OSError: a plain DLL that Python loads by itself
                wait = next(waits, None)
                log.warning("%s didn't load (%s). %s", name, error, f"Trying again in {wait} s." if wait else "Giving up.")
                if wait is None:
                    still_blocked.append(name)
                    break
                if not told:
                    tell(name)
                    told = True
                pause(wait)
            except Exception as error:
                log.warning("%s is broken: %s", name, error)
                break
    return still_blocked


if "av" not in sys.modules:
    av_stub = types.ModuleType("av")
    av_stub.__turtle_stub__ = True
    sys.modules["av"] = av_stub

if "openwakeword.custom_verifier_model" not in sys.modules:
    verifier_stub = types.ModuleType("openwakeword.custom_verifier_model")

    def train_custom_verifier(*args, **kwargs):
        raise RuntimeError("Custom verifier training is not available in Turtle.")

    verifier_stub.train_custom_verifier = train_custom_verifier
    sys.modules["openwakeword.custom_verifier_model"] = verifier_stub
