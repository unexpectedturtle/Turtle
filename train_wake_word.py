"""
train_wake_word.py - teaches openWakeWord to recognise "Hey Turtle".

How it works (the same idea openWakeWord's official training uses):
  1. Piper (the text-to-speech engine) says "Hey Turtle" in ~900 different voices,
     at different speeds, with background noise and room echo added.
  2. It also says lots of things that are NOT "Hey Turtle" ("hey Tyler", "turtle",
     everyday sentences) plus plain noise, so the model learns what to ignore.
  3. openWakeWord's built-in feature extractor turns each clip into numbers
     ("embeddings": 16 time steps x 96 numbers).
  4. A tiny neural network learns to tell the two groups apart.
  5. The network is saved as models/openwakeword/hey_turtle.onnx, which openWakeWord
     loads like any other wake word model.

Usage:
  python train_wake_word.py            # train from synthetic voices (takes ~10 minutes)
  python train_wake_word.py --record   # record YOUR voice too, then retrain (more accurate!)
"""

import argparse
import random
import sys
import time

import numpy as np
from scipy.signal import fftconvolve, resample_poly

import compat  # noqa: F401  (must come before openwakeword)
import config

SR = config.SAMPLE_RATE
CLIP_SECONDS = 3.0
CLIP_SAMPLES = int(CLIP_SECONDS * SR)
WINDOW = 16                       # embedding frames the model looks at (~1.3 s of audio)
NAME = config.NAME
EXTRA = "" if NAME.lower() == "turtle" else f"_{NAME.lower()}"       # every name has its own files
CACHE = config.MODELS_DIR / "openwakeword" / f"training_cache{EXTRA}.npz"
USER_DIR = config.DATA_DIR / "wake_samples"
POSITIVE = USER_DIR / f"positive{EXTRA}"          # you, saying the name

POSITIVE_TEXTS = [f"Hey {NAME}", f"Hey, {NAME}", f"Hey {NAME}!", f"Hey {NAME.lower()}.", f"Hey {NAME}?", f"hey {NAME.lower()}"]

# Things that sound a bit like the wake word, so the model learns the difference.
CONFUSABLE = [
    "hey", "turtle", "the turtle", "a turtle", "turtles", "hey there", "hey you", "hey buddy",
    "hey Tyler", "hey Turner", "hey Terry", "hey Tom", "hey Tuttle", "hey Myrtle", "hey hurdle",
    "hey purple", "hey circle", "hey total", "hey turbo", "hey turkey", "hey title", "hey Google",
    "hey Siri", "hey Jarvis", "Alexa", "okay", "hey dude", "hey Turtle Beach is a brand",
    "I like turtles", "hurtle", "fertile", "hey girl", "hey Kurt", "hey Bertha", "hey Hertz",
    "hey thermal", "hey tunnel", "hey people", "hey table", "hey hey", "hello", "hi there",
    "hey Tara", "hey Tito", "hey turn it up", "take a turn", "hey Dad", "hey Mom",
]
if EXTRA:             # another name has other sound-alikes
    SIMILAR = {"shelby": ["hey Shelly", "hey Sheldon", "hey Shelley", "hey Chelsea", "hey shall we", "hey Shell", "shall be",
                          "it shall be fine", "hey Selby", "hey Melby", "hey Sheila", "hey Kelby", "hey Colby", "hey Toby",
                          "hey Shelter", "hey Elby", "hey Bobby", "hey Sherry", "hey shelf", "hey baby"],
               "sheldon": ["hey Shelby", "hey Shelly", "hey Weldon", "hey Seldon", "hey shoulder", "hey children", "hey Shannon",
                           "hey Elton", "hey Sharon", "seldom", "hey Eldon", "hey shelter"],
               "nori": ["hey Laurie", "hey Rory", "hey Tori", "hey Norma", "hey Norman", "hey Cory", "hey sorry", "hey story",
                        "hey Dory", "hey Noah", "hey Nora", "hey glory"],
               "bubbles": ["hey trouble", "hey doubles", "hey Bob", "hey baubles", "hey bubble wrap", "hey Barbara", "hey pebbles",
                           "hey Bubba", "hey puzzles", "hey buddy", "hey couples"]}.get(NAME.lower(), [])
    CONFUSABLE = [c for c in CONFUSABLE if NAME.lower() not in c.lower()] + [NAME, f"the {NAME}"] + SIMILAR * 2

SUBJECTS = ["I", "We", "My friend", "The teacher", "Our team", "She", "He", "They", "The weather", "This app"]
VERBS = ["think", "want", "said", "need", "saw", "remember", "like", "finished", "started", "heard"]
OBJECTS = ["the meeting is at three", "a cup of coffee", "the new movie", "about the project",
           "it will rain tomorrow", "the game last night", "to call my sister", "the code works now",
           "a walk in the park", "the music is too loud", "dinner at seven", "the bus was late",
           "my homework", "the computer is slow", "a long weekend", "pizza for lunch"]


def make_sentences(n, rng):
    """Build n random everyday sentences for the 'not the wake word' group."""
    return [f"{rng.choice(SUBJECTS)} {rng.choice(VERBS)} {rng.choice(OBJECTS)}." for _ in range(n)]


# ------------------------------------------------------------------ audio helpers
def noise(kind, n, rng):
    """White, pink or brown noise (different 'colours' of hiss and rumble)."""
    white = rng.standard_normal(n).astype(np.float32)
    if kind == "white":
        out = white
    elif kind == "brown":
        out = np.cumsum(white)
        out -= np.convolve(out, np.ones(400) / 400, mode="same")  # remove drift
    else:  # pink: halfway between white and brown
        spectrum = np.fft.rfft(white)
        spectrum /= np.sqrt(np.arange(1, len(spectrum) + 1))
        out = np.fft.irfft(spectrum, n)
    return (out / (np.abs(out).max() + 1e-9)).astype(np.float32)


def add_reverb(x, rng):
    """Fake room echo: blend in a decaying burst of noise."""
    length = int(rng.uniform(0.15, 0.6) * SR)
    decay = np.exp(-np.linspace(0, rng.uniform(4, 9), length))
    impulse = rng.standard_normal(length) * decay
    impulse[0] = 1.0
    wet = fftconvolve(x, impulse)[: len(x)]
    return wet / (np.abs(wet).max() + 1e-9) * np.abs(x).max()


def augment(x, rng):
    """Make one clip sound like it was recorded in a random real-world room."""
    x = x.astype(np.float32)
    if rng.random() < 0.4:
        x = add_reverb(x, rng)
    if rng.random() < 0.85:
        snr_db = rng.uniform(3, 30)
        n = noise(rng.choice(["white", "pink", "brown"]), len(x), rng)
        signal_power = np.mean(x[np.abs(x) > 0.01] ** 2) if np.any(np.abs(x) > 0.01) else 1e-4
        n *= np.sqrt(signal_power / (10 ** (snr_db / 10)) / (np.mean(n**2) + 1e-9))
        x = x + n
    x *= rng.uniform(0.05, 0.9) / (np.abs(x).max() + 1e-9)   # random loudness
    return np.clip(x * 32767, -32768, 32767).astype(np.int16)


def place_at_end(audio, rng, gap_range=(0.0, 0.25)):
    """Put audio into a 3 s clip so it ENDS just before the clip ends."""
    clip = np.zeros(CLIP_SAMPLES, dtype=np.float32)
    audio = audio[-CLIP_SAMPLES:]
    gap = int(rng.uniform(*gap_range) * SR)
    end = CLIP_SAMPLES - gap
    start = max(0, end - len(audio))
    clip[start:end] = audio[len(audio) - (end - start):]
    return clip


# ------------------------------------------------------------------ voices
class Voices:
    """Loads the Piper voices used to generate training speech."""

    def __init__(self):
        from piper_tts import PiperVoice, SynthesisConfig
        self.SynthesisConfig = SynthesisConfig
        self.multi = PiperVoice.load(str(config.PIPER_DIR / "en_US-libritts_r-medium.onnx"))
        self.singles = []
        for name in ["en_US-amy-medium", "en_GB-alan-medium", "en_US-ryan-high", "en_US-lessac-high"]:
            path = config.PIPER_DIR / f"{name}.onnx"
            if path.exists():
                self.singles.append(PiperVoice.load(str(path)))

    def say(self, text, rng, speaker=None, voice=None):
        """Speak text with a random style; returns float audio at 16 kHz."""
        voice = voice or self.multi
        cfg = self.SynthesisConfig(
            speaker_id=speaker,
            length_scale=rng.uniform(0.75, 1.35),
            noise_scale=rng.uniform(0.4, 0.9),
            noise_w_scale=rng.uniform(0.5, 1.0),
        )
        chunks = [c.audio_int16_array for c in voice.synthesize(text, cfg)]
        audio = np.concatenate(chunks).astype(np.float32) / 32768
        sr = voice.config.sample_rate
        return resample_poly(audio, SR, sr).astype(np.float32) if sr != SR else audio


# ------------------------------------------------------------------ features
def load_feature_extractor():
    from openwakeword.utils import AudioFeatures
    return AudioFeatures(melspec_model_path=str(config.OWW_MELSPEC),
                         embedding_model_path=str(config.OWW_EMBEDDING), inference_framework="onnx")


def embed(features, clips):
    """Turn a list of 3 s int16 clips into embeddings: (N, frames, 96)."""
    return features.embed_clips(np.stack(clips), batch_size=64)


# ------------------------------------------------------------------ dataset
def build_synthetic_dataset(rng):
    voices = Voices()
    features = load_feature_extractor()
    pos_train, pos_val, neg_train, neg_val = [], [], [], []
    started = time.time()

    def progress(label, i, total):
        if i % 100 == 0:
            print(f"  {label}: {i}/{total}  ({time.time() - started:.0f}s)", flush=True)

    # Some everyday speech to put BEFORE "Hey Turtle" in some clips: in real life you might
    # be mid-conversation, or the TV is on, right before you say it.
    chatter = {"train": [], "val": []}
    for i in range(240):
        speaker = int(rng.integers(800, 904) if i % 4 == 0 else rng.integers(0, 800))
        chatter["val" if speaker >= 800 else "train"].append(
            voices.say(make_sentences(1, rng)[0], rng, speaker=speaker))

    def with_chatter(audio, held_out):
        """40% of the time: someone was talking 0.2-1.2 s before the wake word."""
        if rng.random() > 0.4:
            return audio
        before = chatter["val" if held_out else "train"][rng.integers(len(chatter["val" if held_out else "train"]))]
        pause = np.zeros(int(rng.uniform(0.2, 1.2) * SR), np.float32)
        return np.concatenate([before * rng.uniform(0.3, 1.0), pause, audio])

    # Positives: speakers 0-799 for training, 800-903 held out to check the model honestly.
    n_pos = 3000
    clips_train, clips_val = [], []
    for i in range(n_pos):
        progress(f"Hey {NAME} clips", i, n_pos)
        text = rng.choice(POSITIVE_TEXTS)
        if i % 12 == 0 and voices.singles:
            voice_index = i // 12 % len(voices.singles)
            audio = voices.say(text, rng, voice=voices.singles[voice_index])
            held_out = voice_index == len(voices.singles) - 1
        else:
            speaker = rng.integers(0, 904)
            audio = voices.say(text, rng, speaker=int(speaker))
            held_out = speaker >= 800
        for _ in range(2):  # two different "rooms" per recording
            clip = augment(place_at_end(with_chatter(audio, held_out), rng), rng)
            (clips_val if held_out else clips_train).append(clip)

    # Negatives: confusable phrases, everyday sentences, and plain noise.
    neg_texts = CONFUSABLE * 12 + make_sentences(900, rng)
    rng.shuffle(neg_texts)
    clips_neg_train, clips_neg_val = [], []
    for i, text in enumerate(neg_texts):
        progress("other speech clips", i, len(neg_texts))
        speaker = int(rng.integers(0, 904))
        audio = voices.say(text, rng, speaker=speaker)
        clip = augment(place_at_end(audio, rng, gap_range=(0.0, 1.0)), rng)
        (clips_neg_val if speaker >= 800 else clips_neg_train).append(clip)
    for _ in range(400):
        kind = rng.choice(["white", "pink", "brown", "silence"])
        n = np.zeros(CLIP_SAMPLES, np.float32) if kind == "silence" else noise(kind, CLIP_SAMPLES, rng)
        clips_neg_train.append(augment(n + 1e-4 * rng.standard_normal(CLIP_SAMPLES), rng))

    print("  computing openWakeWord features...", flush=True)
    for clips, pos_out, neg_out in [(clips_train, pos_train, neg_train), (clips_val, pos_val, neg_val)]:
        emb = embed(features, clips)
        pos_out.append(emb[:, -WINDOW:])
        # Windows that end ~0.5-1 s BEFORE the phrase finishes ("hey tur...") are negatives,
        # so Turtle doesn't wake up halfway through the phrase or on "hey" alone.
        for shift in (6, 9, 12):
            neg_out.append(emb[:, -WINDOW - shift:-shift])
    for clips, neg_out in [(clips_neg_train, neg_train), (clips_neg_val, neg_val)]:
        emb = embed(features, clips)
        neg_out.append(emb[:, -WINDOW:])
        neg_out.append(emb[:, -WINDOW - 8:-8])

    data = {name: np.concatenate(parts).astype(np.float32)
            for name, parts in [("pos_train", pos_train), ("pos_val", pos_val),
                                ("neg_train", neg_train), ("neg_val", neg_val)]}
    np.savez_compressed(CACHE, **data)
    print(f"  dataset built in {time.time() - started:.0f}s and cached.")
    return data


STREAM_SECONDS = 8.0
STREAM_CACHE = config.MODELS_DIR / "openwakeword" / f"training_cache_streams{EXTRA}.npz"


def build_stream_negatives(rng, count=900):
    """
    Long stretches of ordinary talking (several sentences in a row), cut into EVERY
    possible 1.3 s window. Real microphones hear this all day, so the model must learn
    that none of it is "Hey Turtle". Returns windows for training, validation and
    "mining" (finding the windows the model still gets wrong, to train on them extra).
    """
    voices = Voices()
    features = load_feature_extractor()
    n = int(STREAM_SECONDS * SR)
    groups = {"stream_train": [], "stream_val": [], "stream_mine": []}
    started = time.time()
    for i in range(count):
        if i % 100 == 0:
            print(f"  talking streams: {i}/{count}  ({time.time() - started:.0f}s)", flush=True)
        held_out = i % 6 == 0
        group = "stream_val" if held_out else ("stream_mine" if i % 6 == 1 else "stream_train")
        parts = []
        while sum(len(p) for p in parts) < n:
            speaker = int(rng.integers(800, 904) if held_out else rng.integers(0, 800))
            text = rng.choice(CONFUSABLE) if rng.random() < 0.3 else make_sentences(1, rng)[0]
            parts.append(voices.say(text, rng, speaker=speaker))
            parts.append(np.zeros(int(rng.uniform(0.05, 0.7) * SR), np.float32))
        audio = np.concatenate(parts)[:n]
        groups[group].append(augment(audio, rng))

    windows = {}
    for name, clips in groups.items():
        emb = features.embed_clips(np.stack(clips), batch_size=32)       # (N, frames, 96)
        stride = 1 if name == "stream_mine" else 3
        windows[name] = np.concatenate(
            [emb[:, s:s + WINDOW] for s in range(0, emb.shape[1] - WINDOW + 1, stride)]).astype(np.float32)
    np.savez_compressed(STREAM_CACHE, **windows)
    print(f"  talking streams built in {time.time() - started:.0f}s and cached.")
    return windows


def trim_to_speech(audio):
    """Cut off the quiet bit after the words, so the phrase ends where the clip ends."""
    frame = SR // 50   # 20 ms
    energy = np.array([np.sqrt(np.mean(audio[i:i + frame] ** 2)) for i in range(0, len(audio) - frame, frame)])
    if len(energy) == 0 or energy.max() < 1e-4:
        return audio
    loud = np.nonzero(energy > energy.max() * 0.15)[0]
    end = min(len(audio), (loud[-1] + 3) * frame)      # keep 60 ms after the last loud bit
    start = max(0, (loud[0] - 10) * frame)             # and 200 ms before the first
    return audio[start:end]


def save_wav(path, audio_int16):
    import wave
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.asarray(audio_int16, np.int16).tobytes())


def load_user_samples(rng):
    """Your own recordings, each copied into several noisy versions."""
    import wave
    pos, neg = [], []
    for kind, out, copies in [(POSITIVE.name, pos, 16), ("negative", neg, 1)]:
        for wav_path in sorted((USER_DIR / kind).glob("*.wav")):
            with wave.open(str(wav_path)) as w:
                audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
            if out is pos:
                audio = trim_to_speech(audio)
                out.extend(augment(place_at_end(audio, rng), rng) for _ in range(copies))
            else:  # long recording of normal talking: cut it into 3 s pieces
                for start in range(0, len(audio) - CLIP_SAMPLES, SR):
                    out.append((audio[start:start + CLIP_SAMPLES] * 32767).astype(np.int16))
    if not pos and not neg:
        return None, None
    features = load_feature_extractor()
    pos_emb = embed(features, pos)[:, -WINDOW:] if pos else np.zeros((0, WINDOW, 96), np.float32)
    neg_emb = embed(features, neg)[:, -WINDOW:] if neg else np.zeros((0, WINDOW, 96), np.float32)
    print(f"  added {len(pos)} clips of your voice saying Hey {NAME}, {len(neg)} of normal talk")
    return pos_emb, neg_emb


# ------------------------------------------------------------------ tiny neural network
class TinyNet:
    """1536 numbers in -> 64 hidden 'neurons' -> 1 number out (0 = no, 1 = Hey Turtle)."""

    def __init__(self, rng, n_in=WINDOW * 96, n_hidden=64):
        self.W1 = (rng.standard_normal((n_in, n_hidden)) * np.sqrt(2 / n_in)).astype(np.float32)
        self.b1 = np.zeros(n_hidden, np.float32)
        self.W2 = (rng.standard_normal((n_hidden, 1)) * np.sqrt(2 / n_hidden)).astype(np.float32)
        self.b2 = np.zeros(1, np.float32)

    def forward(self, x):
        self.x = x
        self.h = np.maximum(0, x @ self.W1 + self.b1)          # ReLU
        return 1 / (1 + np.exp(-(self.h @ self.W2 + self.b2)))  # sigmoid -> probability

    def train(self, x, y, weights, epochs=40, lr=1e-3, l2=1e-4, rng=None):
        params = [self.W1, self.b1, self.W2, self.b2]
        m = [np.zeros_like(p) for p in params]
        v = [np.zeros_like(p) for p in params]
        step = 0
        for epoch in range(epochs):
            order = rng.permutation(len(x))
            for start in range(0, len(x), 256):
                idx = order[start:start + 256]
                p = self.forward(x[idx])[:, 0]
                grad_out = ((p - y[idx]) * weights[idx])[:, None] / len(idx)
                grad_h = (grad_out @ self.W2.T) * (self.h > 0)
                grads = [self.x.T @ grad_h + l2 * self.W1, grad_h.sum(0),
                         self.h.T @ grad_out + l2 * self.W2, grad_out.sum(0)]
                step += 1
                for i, (param, g) in enumerate(zip(params, grads)):  # Adam optimiser
                    m[i] = 0.9 * m[i] + 0.1 * g
                    v[i] = 0.999 * v[i] + 0.001 * g * g
                    param -= lr * (m[i] / (1 - 0.9**step)) / (np.sqrt(v[i] / (1 - 0.999**step)) + 1e-8)

    def save_onnx(self, path):
        """Write the network as an ONNX file that openWakeWord can load."""
        import onnx
        from onnx import TensorProto, helper, numpy_helper
        graph = helper.make_graph(
            nodes=[
                helper.make_node("Flatten", ["input"], ["flat"], axis=1),
                helper.make_node("Gemm", ["flat", "W1", "b1"], ["hidden"]),
                helper.make_node("Relu", ["hidden"], ["hidden_relu"]),
                helper.make_node("Gemm", ["hidden_relu", "W2", "b2"], ["logit"]),
                helper.make_node("Sigmoid", ["logit"], ["score"]),
            ],
            name=f"hey_{NAME.lower()}",
            inputs=[helper.make_tensor_value_info("input", TensorProto.FLOAT, ["batch", WINDOW, 96])],
            outputs=[helper.make_tensor_value_info("score", TensorProto.FLOAT, ["batch", 1])],
            initializer=[numpy_helper.from_array(a, n) for a, n in
                         [(self.W1, "W1"), (self.b1, "b1"), (self.W2, "W2"), (self.b2, "b2")]],
        )
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
        model.ir_version = 8
        onnx.checker.check_model(model)
        onnx.save(model, str(path))


def train_and_save(data, user_pos=None, user_neg=None, seed=0):
    rng = np.random.default_rng(seed)
    pos = data["pos_train"]
    neg = np.concatenate([data["neg_train"], data["stream_train"]])
    if user_pos is not None and len(user_pos):
        pos = np.concatenate([pos, user_pos, user_pos])  # your voice counts double
    if user_neg is not None and len(user_neg):
        neg = np.concatenate([neg, user_neg, user_neg])
    flat = lambda arr: arr.reshape(len(arr), -1)  # noqa: E731

    net = TinyNet(rng)
    hard = np.zeros((0, WINDOW, 96), np.float32)
    for round_number in range(1, 4):
        # Round 1 learns the basics. Rounds 2-3 add the "talking" windows the model
        # still mistakes for Hey Turtle ("hard negative mining") and train again.
        all_neg = np.concatenate([neg, hard, hard]) if len(hard) else neg
        x = np.concatenate([flat(pos), flat(all_neg)])
        y = np.concatenate([np.ones(len(pos)), np.zeros(len(all_neg))]).astype(np.float32)
        # Missing the wake word is annoying, but false wake-ups are worse: weight negatives more.
        w = np.where(y == 1, 1.0, 3.0 * len(pos) / len(all_neg)).astype(np.float32)
        print(f"  round {round_number}: training on {len(pos)} positive and {len(all_neg)} negative examples...")
        net.train(x, y, w, epochs=40 if round_number == 1 else 15, rng=rng)
        scores = net.forward(flat(data["stream_mine"]))[:, 0]
        mistakes = data["stream_mine"][scores > 0.1]
        print(f"           {len(mistakes)} tricky windows found in practice audio")
        hard = np.concatenate([hard, mistakes])

    def rate(arr):
        return float((net.forward(flat(arr))[:, 0] > config.WAKE_THRESHOLD).mean())

    recall = rate(data["pos_val"])
    false_alarm = rate(np.concatenate([data["neg_val"], data["stream_val"]]))
    print(f"  held-out voices: detects {recall:.1%} of 'Hey {NAME}', false alarms on {false_alarm:.3%} of other audio")
    if user_pos is not None and len(user_pos):
        print(f"  your recordings: detects {rate(user_pos):.1%}")
    net.save_onnx(config.WAKE_MODEL)
    print(f"  saved {config.WAKE_MODEL}")
    return recall, false_alarm


# ------------------------------------------------------------------ recording your voice
def record_user_samples(count=20):
    import sounddevice as sd
    for folder in (POSITIVE, USER_DIR / "negative"):
        folder.mkdir(parents=True, exist_ok=True)
    existing = len(list(POSITIVE.glob("*.wav")))

    save = save_wav

    print(f"\nI'll record you saying 'Hey {NAME}' {count} times.")
    print("Vary it: normal, quiet, loud, fast, slow, near and far from the laptop.\n")
    for i in range(count):
        input(f"[{i + 1}/{count}] Press Enter, then say 'Hey {NAME}'...")
        audio = sd.rec(int(2.0 * SR), samplerate=SR, channels=1, dtype="int16")
        sd.wait()
        save(POSITIVE / f"hey_{NAME.lower()}_{existing + i:03d}.wav", audio[:, 0])
    input("\nLast step: press Enter, then talk normally for 30 seconds (read something aloud, "
          f"do NOT say Hey {NAME})...")
    audio = sd.rec(int(30 * SR), samplerate=SR, channels=1, dtype="int16")
    sd.wait()
    save(USER_DIR / "negative" / f"talk_{int(time.time())}.wav", audio[:, 0])
    print("Thanks! Retraining with your voice...\n")


def main():
    parser = argparse.ArgumentParser(description="Train the 'Hey Turtle' wake word.")
    parser.add_argument("--record", action="store_true", help="record your own voice first")
    parser.add_argument("--rebuild", action="store_true", help="regenerate the synthetic voices")
    args = parser.parse_args()

    if args.record:
        record_user_samples()
    retrain(rebuild=args.rebuild)


def retrain(rebuild=False):
    """Train (or retrain) the model. Turtle's tray menu calls this after recording your voice."""
    rng = np.random.default_rng(42)
    random.seed(42)
    if CACHE.exists() and not rebuild:
        print("Using cached synthetic voices (add --rebuild to regenerate).")
        data = dict(np.load(CACHE))
    else:
        print("Generating training voices with Piper (about 10 minutes)...")
        data = build_synthetic_dataset(rng)
    if STREAM_CACHE.exists() and not rebuild:
        data.update(dict(np.load(STREAM_CACHE)))
    else:
        data.update(build_stream_negatives(rng))
    user_pos, user_neg = load_user_samples(rng)
    return train_and_save(data, user_pos, user_neg)


if __name__ == "__main__":
    sys.exit(main())
