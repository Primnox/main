"""Set up voice for Primnox: speak any Indian language or English, hear replies in English.

  python scripts/setup_voice.py                  # recognition + spoken replies, CPU
  python scripts/setup_voice.py --gpu            # spoken replies on an NVIDIA GPU (CUDA torch)
  python scripts/setup_voice.py --amd            # spoken replies on an AMD Radeon RX 9000 (ROCm, preview)
  python scripts/setup_voice.py --no-tts         # recognition only
  python scripts/setup_voice.py --download       # also fetch the models now, not on first use

Steps, each skipped if already done:
  1. faster-whisper and soundfile in THIS Python (the backend's): Whisper names
     the spoken language; Moonshine Streaming (transformers) transcribes English.
  2. A separate environment for Qwen3-TTS at <PRIMNOX2_HOME>/voice/tts-env:
     qwen-tts 0.1.1 pins transformers 4.57.3 and does not run on the backend's
     5.x, so it gets its own Python, which voice/tts.py starts as a worker.
  3. With --download: Whisper small, Moonshine Streaming small and Qwen3-TTS
     0.6B are fetched into the Hugging Face cache (about 2.5 GB).

SraVaani, the engine for Indian languages, is not downloaded here: it is gated.
Accept its terms at https://huggingface.co/ARTPARK-IISc/SraVaani-1.0 , then:
    huggingface-cli download ARTPARK-IISc/SraVaani-1.0
(or put the files anywhere and set PRIMNOX2_SRAVAANI_PATH to that folder).
Primnox uses it from the next recording, with no restart.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

TTS_PACKAGES = ["qwen-tts==0.1.1"]
TORCH = ["torch==2.11.0", "torchaudio==2.11.0"]       # torchaudio stopped at 2.11; qwen-tts imports it
# AMD's own PyTorch builds for RDNA4 (RX 9060 / 9060 XT / 9070, gfx120X), Windows
# and Linux. A nightly index from AMD's TheRock project: not tested here (no AMD
# GPU was available), and the index name changes with ROCm releases; check
# https://rocm.docs.amd.com if it fails. Needs AMD's current Adrenalin driver.
AMD_INDEX = os.getenv("PRIMNOX2_ROCM_INDEX", "https://rocm.nightlies.amd.com/v2/gfx120X-all/")


def home() -> Path:
    return Path(os.getenv("PRIMNOX2_HOME") or (Path.home() / "Documents" / "Primnox2"))


def run(cmd: list[str]) -> None:
    print("  $", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def pip(python: str, *args: str) -> None:
    uv = shutil.which("uv")
    if uv:
        run([uv, "pip", "install", "--python", python, *args])
    else:
        run([python, "-m", "pip", "install", *args])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpu", action="store_true", help="CUDA torch for the speech model (NVIDIA)")
    ap.add_argument("--amd", action="store_true", help="ROCm torch for the speech model (AMD RX 9000, preview)")
    ap.add_argument("--no-tts", action="store_true", help="skip spoken replies")
    ap.add_argument("--download", action="store_true", help="fetch the models now")
    args = ap.parse_args()

    print("1. Recognition (this Python):", sys.executable)
    pip(sys.executable, "faster-whisper", "soundfile")

    env = Path(os.getenv("PRIMNOX2_TTS_ENV") or home() / "voice" / "tts-env")
    py = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not args.no_tts:
        print("2. Spoken replies (Qwen3-TTS) in", env)
        if not py.exists():
            uv = shutil.which("uv")
            env.parent.mkdir(parents=True, exist_ok=True)
            run([uv, "venv", str(env), "--python", "3.12"] if uv else [sys.executable, "-m", "venv", str(env)])
        if args.amd:
            # AMD publishes its own torch versions; take the pair it has and let
            # qwen-tts install around them.
            pip(str(py), "torch", "torchaudio", "--index-url", AMD_INDEX)
            pip(str(py), *TTS_PACKAGES)
        else:
            index = [] if args.gpu else ["--index-url", "https://download.pytorch.org/whl/cpu"]
            pip(str(py), *TORCH, *index)
            pip(str(py), *TTS_PACKAGES, *TORCH, *([] if args.gpu else
                ["--extra-index-url", "https://download.pytorch.org/whl/cpu", "--index-strategy", "unsafe-best-match"]
                if shutil.which("uv") else ["--extra-index-url", "https://download.pytorch.org/whl/cpu"]))
        run([str(py), "-c", "import torch; print('speech model device:', 'GPU ' + torch.cuda.get_device_name(0)"
             " if torch.cuda.is_available() else 'CPU')"])

    if args.download:
        print("3. Models")
        run([sys.executable, "-c", "from faster_whisper import WhisperModel; WhisperModel('small', compute_type='int8')"])
        run([sys.executable, "-c",
             "from transformers import AutoProcessor, MoonshineStreamingForConditionalGeneration as M;"
             "r='moonshine-ai/moonshine-streaming-small'; M.from_pretrained(r); AutoProcessor.from_pretrained(r)"])
        if not args.no_tts:
            run([str(py), "-c", "from huggingface_hub import snapshot_download as s;"
                 "s('Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice')"])

    print("\nDone. Indian languages are transcribed properly once SraVaani is on this computer;"
          " see the top of this file.")


if __name__ == "__main__":
    main()
