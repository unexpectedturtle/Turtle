"""
setup_models.py - downloads every free AI model Turtle needs (one time, ~1.5 GB).

  * Piper voices (Turtle's voice + extra voices used to train the wake word)
  * openWakeWord's feature models
  * the Whisper speech-to-text model
  * the Ollama offline brain (llama3.2:3b)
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


def step(text):
    print(f"\n=== {text}")


def download_piper_voices():
    step("Piper voices")
    config.PIPER_DIR.mkdir(parents=True, exist_ok=True)
    wanted = [config.PIPER_VOICE] + [v for v in TRAINING_VOICES if v != config.PIPER_VOICE]
    missing = [v for v in wanted if not (config.PIPER_DIR / f"{v}.onnx").exists()]
    if missing:
        subprocess.run([sys.executable, "-m", "piper.download_voices", "--download-dir",
                        str(config.PIPER_DIR), *missing], check=True)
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
    step(f"Whisper speech-to-text ({config.WHISPER_MODEL})")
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
    download_openwakeword()
    download_whisper()
    download_voice_id()
    pull_ollama_model()
    train_wake_word()
    print("\nAll set! Next:  python check_setup.py")
