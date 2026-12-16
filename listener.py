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
import time

import numpy as np
import webrtcvad

import compat  # noqa: F401  (must come before faster_whisper)
import config
from audio import loudness

VAD_FRAME = 320  # WebRTC VAD works on 20 ms pieces (320 samples at 16 kHz)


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

    while True:
        if should_stop and should_stop():
            return None
        frame = mic.read(timeout=1.0)
        if frame is None:
            continue
        if on_level:
            on_level(loudness(frame))

        # How many of the four 20 ms pieces in this 80 ms frame contain speech?
        voiced = sum(
            vad.is_speech(frame[i:i + VAD_FRAME].tobytes(), config.SAMPLE_RATE)
            for i in range(0, len(frame), VAD_FRAME)
        )
        is_speech = voiced >= 2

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
        silence = 0.0 if is_speech else silence + frame_seconds
        if silence >= config.SILENCE_TO_STOP or talked >= config.MAX_RECORD_SECONDS:
            return np.concatenate(recorded)


# Whisper sometimes "hears" these in background noise. Ignore them if they're all we got.
HALLUCINATIONS = {"", "you", "thank you", "thanks for watching", "bye", "thank you for watching",
                  "so", "okay", "uh", "um", "hmm", "the end"}


class Transcriber:
    def __init__(self, model_name=config.WHISPER_MODEL):
        from faster_whisper import WhisperModel

        already_downloaded = any(config.WHISPER_DIR.glob(f"**/*{model_name}*/**/model.bin"))
        self.model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",            # smaller numbers = much faster on a CPU
            download_root=str(config.WHISPER_DIR),
            local_files_only=already_downloaded,  # don't check the internet on every start
        )

    def transcribe(self, audio_int16, prompt="Hey Turtle.") -> str:
        audio = audio_int16.astype(np.float32) / 32768
        segments, _info = self.model.transcribe(
            audio,
            language="en",
            beam_size=1,                    # fastest decoding
            condition_on_previous_text=False,
            initial_prompt=prompt,          # "Hey Turtle." helps it spell the name right
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        if text.lower().strip(" .!?,") in HALLUCINATIONS:
            return ""
        return text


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
