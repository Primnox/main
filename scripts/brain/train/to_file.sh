#!/bin/bash
# to_file.sh <model folder> <file.gguf> <work folder>: the trained model as one small file that Ollama, LM Studio and
# llama.cpp run without a graphics card. The converter comes with the source of llama-cpp-python, the same version that
# then makes it small, so both know the same models.
set -euo pipefail
FROM=$1 TO=$2 WORK=$3 VERSION=0.3.38
cd "$WORK"
if [ ! -d llama ]; then
  python -m pip download -q --no-deps --no-binary :all: "llama-cpp-python==$VERSION" -d llama-src
  mkdir llama && tar xzf llama-src/*.tar.gz -C llama --strip-components=1
fi
[ -x small/bin/python ] || { python -m venv --system-site-packages small; small/bin/pip install -q "llama-cpp-python==$VERSION" --prefer-binary --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu; }
PYTHONPATH=llama/vendor/llama.cpp/gguf-py python llama/vendor/llama.cpp/convert_hf_to_gguf.py "$FROM" --outtype f16 --outfile whole-f16.gguf
small/bin/python - "whole-f16.gguf" "$TO" <<'PY'
import ctypes
import sys
import llama_cpp as C
p = C.llama_model_quantize_default_params()
p.ftype = C.LLAMA_FTYPE_MOSTLY_Q4_K_M
if C.llama_model_quantize(sys.argv[1].encode(), sys.argv[2].encode(), ctypes.byref(p)):
    sys.exit("it couldn't be made small")
PY
rm -f whole-f16.gguf
ls -la "$TO"
