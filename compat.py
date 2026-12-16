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
"""

import sys
import types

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
