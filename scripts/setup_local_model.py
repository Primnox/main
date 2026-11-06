"""Set Primnox up on a local model: Gemma 4 E2B with the W2+W3 weight edits, through Ollama.

  python scripts/setup_local_model.py              # pull gemma4:e2b, build gemma4-e2b-w2w3, point Primnox at it
  python scripts/setup_local_model.py --no-edits   # plain gemma4:e2b

Steps (each is skipped if already done):
  1. `ollama pull gemma4:e2b` (needs Ollama running: `ollama serve`).
  2. Build `gemma4-e2b-w2w3` from it with research/e2b/tools/gguf_apply_recipe.py: two rank-1 weight edits
     (W2: call the tool instead of pretending; W3: don't agree with wrong claims), verified against the
     original checkpoint; every other tensor is byte-identical. Needs `pip install gguf==0.19.0 numpy`.
  3. Write Primnox's settings: active_model Ollama_Local, the model name, a 16k context, thinking off.
Measured effect of W2+W3 in Ollama: README of research/e2b, sections 18-19.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))


def have(model):
    out = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout
    return any(line.split()[0] in (model, model + ":latest") for line in out.splitlines()[1:] if line.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-edits", action="store_true", help="use plain gemma4:e2b without the W2+W3 edits")
    ap.add_argument("--num-ctx", type=int, default=16384)
    a = ap.parse_args()
    try:
        subprocess.run(["ollama", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("Ollama is not installed or not on PATH: https://ollama.com/download")
    if not have("gemma4:e2b"):
        print("pulling gemma4:e2b ...", flush=True)
        subprocess.run(["ollama", "pull", "gemma4:e2b"], check=True)
    model = "gemma4:e2b"
    if not a.no_edits:
        model = "gemma4-e2b-w2w3"
        if not have(model):
            print("building gemma4-e2b-w2w3 (W2 + W3 weight edits) ...", flush=True)
            subprocess.run([sys.executable, os.path.join(ROOT, "research", "e2b", "tools", "gguf_apply_recipe.py"),
                            "--ollama-model", "gemma4:e2b", "--edits", "w2,w3", "--create", model], check=True)
    from settings_manager import load_settings, save_settings
    s = load_settings()
    s.update({"active_model": "Ollama_Local", "ollama_model": model, "ollama_num_ctx": a.num_ctx, "ollama_think": False})
    save_settings(s)
    print(json.dumps({k: s[k] for k in ("active_model", "ollama_model", "ollama_num_ctx", "ollama_think")}))
    print(f"Primnox will use {model} through Ollama. Undo with: ollama rm {model}" if model != "gemma4:e2b" else "done")


if __name__ == "__main__":
    main()
