"""
listener.py - records what you say and turns it into text.

Two parts:
  * record_utterance(): uses WebRTC VAD (voice activity detection) to notice when you
    START talking and when you STOP (a short silence), so you never press a button.
  * Transcriber: faster-whisper, a fast local version of OpenAI's Whisper model.
    Runs on your CPU, offline, free.

Test it on its own:   python listener.py
"""

import collections
import logging
import os
import re
import threading
import time

import numpy as np
import webrtcvad

import compat  # noqa: F401  (must come before faster_whisper)
import config
from audio import loudness, strength

log = logging.getLogger("turtle.listener")
VAD_FRAME = 320  # WebRTC VAD works on 20 ms pieces (320 samples at 16 kHz)
ONLY_MUSIC = 0.3 # a sound this much quieter than your voice (about 10 dB) is background, even if it sounds like speech


KEPT_TALKING = 4  # after "Hey Turtle" at most 3 frames (0.24 s) still sound like speech; a command leaves more


def is_talking(frame, vad) -> bool:
    """Does at least half of this 80 ms frame sound like speech?"""
    return sum(vad.is_speech(frame[i:i + VAD_FRAME].tobytes(), config.SAMPLE_RATE)
               for i in range(0, len(frame), VAD_FRAME)) >= 2


class Replay:
    """A microphone that first gives back sound that was already heard, then goes on live."""

    def __init__(self, mic, frames):
        self.mic, self.frames = mic, collections.deque(frames)

    def read(self, timeout=1.0):
        return self.frames.popleft() if self.frames else self.mic.read(timeout=timeout)

    def more_to_come(self) -> bool:
        """Is there talking in the sound that hasn't been given back yet?"""
        vad = webrtcvad.Vad(config.VAD_AGGRESSIVENESS)
        return sum(is_talking(frame, vad) for frame in self.frames) >= KEPT_TALKING


def one_breath(mic, before):
    """
    "Hey Turtle, what time is it?" said in one go: by the time "Hey Turtle" is double-checked, the
    question has begun. If you kept talking, returns that sound (with the name, `before`), else None.
    """
    vad = webrtcvad.Vad(config.VAD_AGGRESSIVENESS)
    after = []
    while len(after) < 500:                   # the microphone never holds more
        frame = mic.read(timeout=0)
        if frame is None:
            break
        after.append(frame)
    for _ in range(6):                        # a word has only just begun: listen half a second longer
        if sum(is_talking(frame, vad) for frame in after) >= KEPT_TALKING or not any(is_talking(f, vad) for f in after[-3:]):
            break
        frame = mic.read(timeout=0.2)
        if frame is None:
            break
        after.append(frame)
    before = list(before)[-20:]               # 1.6 s: enough for the name
    voice = float(np.percentile([strength(frame) for frame in before], 90)) if before else 0.0
    # Much quieter than your "Hey Turtle" is music or a TV, not you.
    if sum(is_talking(frame, vad) and strength(frame) >= ONLY_MUSIC * voice for frame in after) < KEPT_TALKING:
        return None
    return just_the_name(before, vad) + after


def just_the_name(before, vad) -> list:
    """Leaves out what you said before "Hey Turtle" to someone else, if there was a pause (0.4 s) in between."""
    quiet, spoke = 0, False
    for index in range(len(before) - 1, -1, -1):
        if is_talking(before[index], vad):
            quiet, spoke = 0, True
        elif spoke:
            quiet += 1
            if quiet >= 5:
                return before[index + 2:]
    return before


def record_utterance(mic, timeout=config.NO_SPEECH_TIMEOUT, on_level=None, should_stop=None):
    """
    Record one sentence or question from the microphone.

    Returns the audio as int16 numpy array, or None if you didn't say anything
    within `timeout` seconds.
    """
    vad = webrtcvad.Vad(config.VAD_AGGRESSIVENESS)
    frame_seconds = config.FRAME_SAMPLES / config.SAMPLE_RATE
    pre_roll = collections.deque(maxlen=4)   # keep ~0.3 s from before speech started
    recorded = []
    started = False
    silence = 0.0
    voiced_streak = 0
    waited = 0.0
    talked = 0.0
    loud = []                                 # how loud each recorded 80 ms was

    while True:
        if should_stop and should_stop():
            return None
        frame = mic.read(timeout=1.0)
        if frame is None:                     # the microphone went away: don't wait for ever
            waited += 1.0
            silence += 1.0
            if started and silence >= 2:
                return np.concatenate(recorded)
            if not started and waited >= timeout:
                return None
            continue
        if on_level:
            on_level(loudness(frame))

        is_speech = is_talking(frame, vad)

        if not started:
            pre_roll.append(frame)
            voiced_streak = voiced_streak + 1 if is_speech else 0
            waited += frame_seconds
            if voiced_streak >= 2:            # 160 ms of speech: you've started talking
                started = True
                recorded.extend(pre_roll)
            elif waited >= timeout:
                return None
            continue

        recorded.append(frame)
        talked += frame_seconds
        # Music or a TV sounds like speech to the VAD and would keep Turtle listening for ever.
        # What counts as your voice is only what is nearly as loud as the loudest part of your sentence.
        loud.append(strength(frame))
        if is_speech and len(loud) >= 6 and loud[-1] < ONLY_MUSIC * float(np.percentile(loud, 90)):
            is_speech = False
        silence = 0.0 if is_speech else silence + frame_seconds
        if silence >= config.SILENCE_TO_STOP or talked >= config.MAX_RECORD_SECONDS:
            return np.concatenate(recorded)


# Whisper sometimes "hears" these in background noise. Ignore them if they're all we got.
HALLUCINATIONS = {"", "you", "thank you", "thanks for watching", "bye", "thank you for watching",
                  "so", "okay", "uh", "um", "hmm", "the end"}


def is_gibberish(text: str) -> bool:
    """Noise often makes Whisper write the same sentence over and over. That's nobody talking."""
    parts = [re.sub(r"[^a-z' ]", "", s.lower()).strip() for s in re.split(r"[.!?,]+", text)]
    parts = [s for s in parts if len(s.split()) >= 3]
    if len(parts) >= 3 and len(set(parts)) <= len(parts) / 2:
        return True
    words = text.lower().split()
    return len(words) >= 8 and len(set(words)) <= len(words) / 4


# ... and these come from the videos it learned from.
MADE_UP = re.compile(r"(?!(?:please )?(?:text|send|message|type|write|tell|say|note|take|add|remind|translate|play|search)\b)(?:.*\b(?:hope|glad) you(?:'ve)? enjoyed (?:the|this|my|today's) video\b.*|(?:thanks|thank you)(?: so much| very much)? for watching\b.*|"
                     r"(?:i'll |i will )?see you (?:guys )?(?:in the|in my|next) (?:next )?video|(?:please |don't forget to |and )*(?:like and )?subscribe(?: to (?:my|the|our) channel)?)")


def made_up(text: str) -> bool:
    return bool(MADE_UP.fullmatch(text.lower().replace("\u2019", "'").strip(" .!?,")))


_ORDER = r"(?:.*\b)?(?:remind|reminder|alarm|timer|add|set|put|send|play|open|search|tell|write|note|translate|call|move|show|find|quiz)\b.*"
_NOT_FINISHED = re.compile(r".*\b(?:the|a|an|my|your|and|or|because)"                                   # nothing ends with these
                           rf"|{_ORDER}\b(?:to|for|from|with|of|about|called|named|saying)"             # an order doesn't end with these, a question may
                           r"|(?:.*\b)?(?:remind me|wake me up|(?:set|put|make|add|create)\b.*\b(?:alarm|timer|reminder))\b.*\b(?:at|in)|(?:.*\b)?(?:remind me|search for|take a)"
                           r"|(?:(?:hey|please|okay|ok|and|now|can you|could you) )*(?:add|set|open)")


def unfinished(text: str) -> bool:
    """You stopped to think in the middle of a sentence: "Remind me to..." """
    words = text.lower().replace("\u2019", "'").strip()
    if re.match(r"(?:what|who|where|which|why|how|is|are|was|were|am|do|does|did|has|have|had|i'm|it's|that's|he|she|they|we)\b|.*\b(?:what|who|where|which) (?:this|that|it|he|she|they|you|i|we)\b", words) and not re.search(r"\b(?:the|a|an|my|your|and|or)\W*$", words):
        return False
    return words.endswith((",", "...", "-", "\u2026")) and len(words) > 3 or bool(_NOT_FINISHED.fullmatch(words.strip(" .!?,-")))


def only_the_hint(text: str) -> bool:
    """Given an unclear noise, Whisper can simply repeat the word list it was given."""
    heard = re.findall(r"[\w-]+", text.lower())
    hint = re.findall(r"[\w-]+", config.WHISPER_WORDS.lower())
    return len(heard) >= 3 and any(hint[i:i + len(heard)] == heard for i in range(len(hint)))


class Transcriber:
    """Two Whisper models: a quick one that double-checks "Hey Turtle", and a better one for your commands."""

    def __init__(self, model_name=None):
        self.busy = threading.Lock()         # the microphone and a voice message from the phone take turns
        self.model = self._load(config.WAKE_WHISPER_MODEL)
        wanted = model_name or config.WHISPER_MODEL
        self.command_model = self.model
        if wanted != config.WAKE_WHISPER_MODEL:
            try:
                self.command_model = self._load(wanted)
            except Exception as error:      # not downloaded yet and no internet: the quick one works too
                log.warning("The %s hearing model isn't available (%s). Using %s.", wanted, error, config.WAKE_WHISPER_MODEL)

    @staticmethod
    def _load(model_name):
        from faster_whisper import WhisperModel

        already_downloaded = any(config.WHISPER_DIR.glob(f"**/*{model_name}*/**/model.bin"))
        return WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",            # smaller numbers = much faster on a CPU
            cpu_threads=min(8, os.cpu_count() or 4),
            download_root=str(config.WHISPER_DIR),
            local_files_only=already_downloaded,  # don't check the internet on every start
        )

    def transcribe(self, audio_int16, prompt=f"Hey {config.NAME}.") -> str:
        with self.busy:
            return self._transcribe(audio_int16, prompt)

    def _transcribe(self, audio_int16, prompt):
        audio = audio_int16.astype(np.float32) / 32768
        segments, _info = self.command_model.transcribe(
            audio,
            language="en",
            beam_size=5,                    # weighs up five ways to write it, and keeps the best
            condition_on_previous_text=False,
            initial_prompt=f"{prompt or ''} {config.WHISPER_WORDS}".strip(),   # helps it spell these right
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        if text.lower().strip(" .!?,") in HALLUCINATIONS or is_gibberish(text) or only_the_hint(text) or made_up(text):
            return ""
        return text

    def wake_phrase(self, audio_int16, hint: bool) -> str:
        """
        What was said in the last 1.6 seconds, to double-check a wake-up. Cutting it short keeps
        earlier talk out; a little silence on both sides stops Whisper dropping the last words.
        """
        pad = np.zeros(config.SAMPLE_RATE // 2, np.int16)
        audio = np.concatenate([pad, audio_int16[-20 * config.FRAME_SAMPLES:], pad])
        segments, _info = self.model.transcribe(
            audio.astype(np.float32) / 32768, language="en", beam_size=1, condition_on_previous_text=False,
            without_timestamps=True, initial_prompt=f"Hey {config.NAME}." if hint else None)
        return " ".join(segment.text.strip() for segment in segments).lower().strip()


if __name__ == "__main__":
    from audio import Microphone

    print("Loading Whisper...")
    transcriber = Transcriber()
    mic = Microphone()
    mic.start()
    print("Say something! (Ctrl+C to stop)")
    try:
        while True:
            audio = record_utterance(mic, timeout=30)
            if audio is None:
                continue
            started = time.time()
            text = transcriber.transcribe(audio)
            print(f"You said: {text!r}   ({time.time() - started:.1f}s)")
    except KeyboardInterrupt:
        mic.stop()
