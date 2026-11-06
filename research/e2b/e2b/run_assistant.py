"""Run the Primnox assistant-behaviour suite (A-suite) for one or more variants.

  python -I e2b/run_assistant.py --weights W --tokenizer TOK --primnox CTX.json --out DIR \
      [--variants V.json] [--splits dev,test] [--max-new 160]
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import assistant_suite as A  # noqa: E402
from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b.run_eval import apply_variant  # noqa: E402

TOOL_RESPONSE_OPEN = 50  # the model emits <|tool_response> after a call and waits for the result


def run(m, tok, prompt, tools, items, max_new, batch=16, token_budget=8192, mode="primnox"):
    """Batches are sized by tokens (prompt + max_new <= token_budget per batch): Primnox's system
    prompt with 11 tool declarations is ~1.7k tokens, so 16 at once would not fit a 15 GB T4."""
    enc = []
    for it in items:
        p, prefix = A.harness(prompt, it, mode)
        enc.append([M.BOS] + tok.encode(A.render(p, tools, it["user"], prefix)))
    order = list(np.argsort([len(e) for e in enc]))
    outs = [None] * len(items)
    batches, i = [], 0
    while i < len(order):
        b = max(1, min(batch, token_budget // (len(enc[order[i]]) + max_new)))
        b = 1 << (b.bit_length() - 1)  # power of two -> fewer distinct compiled shapes
        batches.append(order[i:i + b])
        i += b
    for idx in batches:
        gen = m.generate([enc[j] for j in idx], max_new=max_new, stop_ids=(M.EOS, M.END_TURN, TOOL_RESPONSE_OPEN))
        for j, g in zip(idx, gen):
            outs[j] = g
    recs = []
    for it, g in zip(items, outs):
        text = tok.decode([t for t in g if t not in (M.EOS, M.END_TURN)])
        n = len(g) - (1 if g and g[-1] in (M.EOS, M.END_TURN, TOOL_RESPONSE_OPEN) else 0)
        sc = A.score(it, text, n)
        recs.append({"id": it["id"], "suite": it["kind"], "split": it["split"], "correct": bool(sc["pass"]),
                     "n_gen": n, "score": sc, "output": text, "user": it["user"][-300:]})
    return recs


def summarize(recs):
    by = {}
    for r in recs:
        by.setdefault(r["suite"], []).append(r)
    return {s: {"n": len(rs), "pass_rate": float(np.mean([r["correct"] for r in rs])),
                "mean_tokens": float(np.mean([r["n_gen"] for r in rs]))} for s, rs in sorted(by.items())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--primnox", required=True, help="JSON with MASTER_PROMPT and TOOL_DEFINITIONS")
    ap.add_argument("--out", required=True)
    ap.add_argument("--variants", default=None)
    ap.add_argument("--splits", default="dev,test")
    ap.add_argument("--max-new", type=int, default=160)
    ap.add_argument("--modes", default="primnox", help="comma-separated harness modes (see assistant_suite.harness)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ctx = json.load(open(a.primnox))
    prompt, tools = ctx["MASTER_PROMPT"], ctx["TOOL_DEFINITIONS"]
    m = M.E2B(a.weights)
    tok = E.Tok(a.tokenizer)
    variants = json.load(open(a.variants)) if a.variants else [{"name": "control", "spec": {}}]
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    for v in variants:
        t0 = time.time()
        applied = apply_variant(m, v["spec"])
        for mode in a.modes.split(","):
          for split in a.splits.split(","):
            recs = run(m, tok, prompt, tools, A.build(split), a.max_new, mode=mode)
            summ = summarize(recs)
            tag = v["name"] if mode == "primnox" else f"{v['name']}+{mode}"
            json.dump({"summary": summ, "extra": {"variant": v["spec"], "variant_name": v["name"], "harness": mode,
                                                  "applied": applied, "split": split, "git_commit": commit,
                                                  "max_new": a.max_new},
                       "records": recs}, open(os.path.join(a.out, f"{tag}_{split}.json"), "w"))
            print(f"== {tag} {split} ({time.time() - t0:.0f}s)", flush=True)
            for s, d in summ.items():
                print(f"  {s:18s} pass {d['pass_rate']:.2f} (n={d['n']}) mean tokens {d['mean_tokens']:.0f}", flush=True)
    m.reset_edits()
    m.verify_originals()
    print("originals verified", flush=True)


if __name__ == "__main__":
    main()
