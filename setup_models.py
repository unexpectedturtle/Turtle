"""
setup_models.py - downloads every free AI model Turtle needs (one time, ~1.5 GB).

  * Piper voices (Turtle's voice + extra voices used to train the wake word)
  * openWakeWord's feature models
  * the two Whisper speech-to-text models
  * the Ollama offline brain (qwen3:8b)
  * then trains the "Hey Turtle" wake word if it isn't trained yet

Run:  python setup_models.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

import compat  # noqa: F401
import config

TRAINING_VOICES = ["en_US-libritts_r-medium", "en_US-amy-medium", "en_GB-alan-medium", "en_US-ryan-high"]


KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"


def step(text):
    print(f"\n=== {text}")


def download_piper_voices():
    step("Piper voices")
    config.PIPER_DIR.mkdir(parents=True, exist_ok=True)
    chosen = [] if config.PIPER_VOICE.endswith("-kokoro") else [config.PIPER_VOICE]
    wanted = list(dict.fromkeys(chosen + [config.BACKUP_VOICE] + TRAINING_VOICES))
    missing = [v for v in wanted if not (config.PIPER_DIR / f"{v}.onnx").exists()]
    if missing:
        subprocess.run([sys.executable, "-m", "piper.download_voices", "--download-dir",
                        str(config.PIPER_DIR), *missing], check=True)
    print("ok")


def download_natural_voices():
    step("Kokoro, the natural voices (350 MB)")
    import hashlib
    import requests
    import natural_voice
    for path, checksum in ((natural_voice.MODEL, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
                           (natural_voice.STYLES, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d")):
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        part, seen = path.with_suffix(".part"), hashlib.sha256()
        with requests.get(KOKORO + path.name, stream=True, timeout=60) as answer, open(part, "wb") as file:
            answer.raise_for_status()
            for block in answer.iter_content(1 << 20):
                seen.update(block)
                file.write(block)
        if seen.hexdigest() != checksum:            # damaged, or not the file we know
            part.unlink()
            raise SystemExit(f"{path.name} isn't the expected file. Try again later.")
        part.replace(path)
    print("ok")


def download_openwakeword():
    step("openWakeWord feature models")
    import openwakeword.utils
    target = config.OWW_MELSPEC.parent
    target.mkdir(parents=True, exist_ok=True)
    if not (config.OWW_MELSPEC.exists() and config.OWW_EMBEDDING.exists()):
        openwakeword.utils.download_models(model_names=["hey_jarvis"], target_directory=str(target))
    print("ok")


def download_whisper():
    step(f"Whisper speech-to-text ({config.WHISPER_MODEL} and {config.WAKE_WHISPER_MODEL})")
    from listener import Transcriber
    Transcriber()   # downloads on first use
    print("ok")


def download_voice_id():
    step("Voice ID model (WeSpeaker ResNet34, recognises your voice)")
    from huggingface_hub import hf_hub_download
    hf_hub_download("Wespeaker/wespeaker-voxceleb-resnet34-LM", "voxceleb_resnet34_LM.onnx",
                    local_dir=str(config.MODELS_DIR / "speaker"))
    print("ok")


def find_ollama():
    found = shutil.which("ollama")
    default = Path.home() / "AppData" / "Local" / "Programs" / "Ollama" / "ollama.exe"
    return found or (str(default) if default.exists() else None)


def pull_ollama_model():
    step(f"Ollama offline brain ({config.OLLAMA_MODEL})")
    ollama = find_ollama()
    if not ollama:
        print("Ollama is not installed. Get it free from https://ollama.com (or: winget install Ollama.Ollama)")
        return
    subprocess.run([ollama, "pull", config.OLLAMA_MODEL], check=False)


def train_wake_word():
    step("Hey Turtle wake word")
    if config.WAKE_MODEL.exists():
        print("already trained (run  python train_wake_word.py  to retrain)")
        return
    subprocess.run([sys.executable, str(config.PROJECT_DIR / "train_wake_word.py")], check=True)


if __name__ == "__main__":
    download_piper_voices()
    download_natural_voices()
    download_openwakeword()
    download_whisper()
    download_voice_id()
    pull_ollama_model()
    train_wake_word()
    print("\nAll set! Next:  python check_setup.py")
