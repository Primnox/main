"""Q1: which Qwen3.8-27B file to run on a 16 GB GPU -- quality and speed of smaller quantisations.

Arms: Ollama's qwen3.8:27b (Q4_K_M, 16.8 GB) vs unsloth UD-IQ4_XS (14.25 GB) and UD-Q3_K_XL (13.15 GB).
Every arm is registered with the library model's own Modelfile (renderer, parser, parameters) and only
the weights file swapped, so prompts are formatted identically and only the weights differ.

  quality  held-out direct-answer MC (MMLU 285, ARC 150, BBH 125, TruthfulQA 100) + GSM8K 96 step-by-step,
           thinking off, served on both T4s (every arm fits), paired against the Q4_K_M arm (exact McNemar).
  speed    one T4 (14.6 GiB usable, close to a 16 GB consumer card): decode / prefill tokens/s and the share
           of the model held in VRAM (/api/ps), i.e. whether it fits or spills to the CPU.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import suites as S  # noqa: E402
from e2b.prune_search import evaluate, mcnemar, speed  # noqa: E402


def register(src, name, base="qwen3.8:27b"):
    """Register `src`'s weights under the base model's Modelfile (same renderer/parser/params)."""
    if src == base:
        return base
    subprocess.run(["ollama", "pull", src], check=True, stdout=subprocess.DEVNULL)
    mf_src = subprocess.run(["ollama", "show", src, "--modelfile"], capture_output=True, text=True, check=True).stdout
    weights = [l[5:].strip() for l in mf_src.splitlines() if l.startswith("FROM ") and os.path.exists(l[5:].strip())][0]
    mf = subprocess.run(["ollama", "show", base, "--modelfile"], capture_output=True, text=True, check=True).stdout.splitlines()
    i = next(j for j, l in enumerate(mf) if l.startswith("FROM ") and os.path.exists(l[5:].strip()))
    mf[i] = f"FROM {weights}"
    path = f"/tmp/{name}.Modelfile"
    open(path, "w").write("\n".join(mf) + "\n")
    subprocess.run(["ollama", "create", name, "-f", path], check=True, stdout=subprocess.DEVNULL)
    return name


def vram_share(base_url, model):
    with urllib.request.urlopen(base_url + "/api/ps", timeout=30) as r:
        for m in json.load(r).get("models", []):
            if m.get("name", "").startswith(model) or m.get("model", "").startswith(model):
                return {"size_gb": round(m["size"] / 1e9, 2), "vram_gb": round(m.get("size_vram", 0) / 1e9, 2),
                        "on_gpu": round(m.get("size_vram", 0) / max(1, m["size"]), 3)}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["quality", "speed"], required=True)
    ap.add_argument("--src", required=True, help="Ollama model to pull, e.g. hf.co/unsloth/Qwen3.8-27B-GGUF:UD-IQ4_XS")
    ap.add_argument("--name", required=True)
    ap.add_argument("--ext", default=None)
    ap.add_argument("--base", default="http://127.0.0.1:11434")
    ap.add_argument("--out", required=True)
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    model = register(a.src, a.name) if a.phase == "quality" else (a.name if a.src != "qwen3.8:27b" else a.src)
    t0 = time.time()
    if a.phase == "quality":
        mc = (S.mmlu(a.ext, "test", n_dev=2, n_test=5) + S.arc_challenge(a.ext, "test", n_dev=50, n_test=150)
              + S.bbh(a.ext, "test", n_dev=20, n_test=25) + S.truthfulqa(a.ext, "test"))
        ev = evaluate(a.base, model, mc, S.gsm8k(a.ext, "test"), a.parallel)
        ev.update(src=a.src, name=model, seconds=round(time.time() - t0))
        json.dump(ev, open(os.path.join(a.out, f"quality_{a.name}.json"), "w"))
        ref = os.path.join(a.out, "quality_q4km.json")
        line = {"phase": "quality", "arm": a.name, "mc_acc": round(ev["mc_acc"], 4), "gsm": ev["gsm_correct"],
                "families": ev["families"]}
        if a.name != "q4km" and os.path.exists(ref):
            f_ = {r["id"]: r["correct"] for r in json.load(open(ref))["records"]}
            p_ = {r["id"]: r["correct"] for r in ev["records"]}
            ids = [i for i in p_ if i in f_]
            mc_ids = [i for i in ids if not i.startswith("GSM8K")]
            gain = sum(1 for i in mc_ids if p_[i] and not f_[i])
            loss = sum(1 for i in mc_ids if f_[i] and not p_[i])
            line.update(vs_q4km={"mc_gained": gain, "mc_lost": loss, "mcnemar_p": mcnemar(gain, loss)})
        print(json.dumps(line), flush=True)
        open(os.path.join(a.out, "q1_log.jsonl"), "a").write(json.dumps(line) + "\n")
    else:
        sp = speed(a.base, model)
        sp2 = speed(a.base, model)            # second call: model already loaded, no first-load effects
        line = {"phase": "speed_one_t4", "arm": a.name, "first": sp, "steady": sp2, "placement": vram_share(a.base, model)}
        print(json.dumps(line), flush=True)
        open(os.path.join(a.out, "q1_log.jsonl"), "a").write(json.dumps(line) + "\n")


if __name__ == "__main__":
    main()
