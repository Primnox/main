#!/usr/bin/env bash
# Installs Wan 2.2 TI2V-5B (text+image to video, 720p/24fps) on a Linux box with an NVIDIA GPU (~24 GB VRAM).
# Usage: bash install_wan22_5b.sh [target_dir]
set -euo pipefail
DIR="${1:-$HOME/wan22}"
nvidia-smi >/dev/null || { echo "No NVIDIA GPU found; aborting." >&2; exit 1; }
mkdir -p "$DIR" && cd "$DIR"
[ -d Wan2.2 ] || git clone https://github.com/Wan-Video/Wan2.2.git
cd Wan2.2
python3 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
# flash_attn is a heavy source build; install it separately if wanted
grep -v '^flash_attn' requirements.txt | pip install -r /dev/stdin
pip install "huggingface_hub[cli]"
huggingface-cli download Wan-AI/Wan2.2-TI2V-5B --local-dir ./Wan2.2-TI2V-5B
echo "Smoke test:"
python generate.py --task ti2v-5B --size 1280*704 --ckpt_dir ./Wan2.2-TI2V-5B \
  --offload_model True --convert_model_dtype --t5_cpu \
  --prompt "A drone flies over a misty mountain ridge at sunrise"
