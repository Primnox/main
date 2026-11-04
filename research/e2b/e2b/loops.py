"""W1: find and fix Gemma 4 E2B's enumeration repetition loops by editing single neurons.

Replicates, on our own pipeline, the published finding that one MLP neuron drives
E2B-it's enumeration loops ("Can Editing 1 Neuron Fix Repetition Loops in LLMs?", 2026).
We do not take the neuron from the paper; we locate it ourselves:

  1. greedy-generate long list prompts (dev + test prompt sets) and detect exact cycles;
  2. teacher-forced probe: per-neuron FFN activation before vs during the loop;
  3. rank neurons by a standardised difference pooled over looping dev prompts;
  4. test the top-K candidates (factor 0 = ablate, -1 = invert) on the dev prompts;
  5. evaluate the best edit once on the held-out test prompts and on side-effect suites.
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b import suites as SU  # noqa: E402

DEV_PROMPTS = [
    "List all 151 original Pokémon in order, numbered.",
    "List every episode title of the TV series Breaking Bad, season by season.",
    "List all the elements of the periodic table in order, with their symbols.",
    "List every country in Africa with its capital city.",
    "List all the Marvel Cinematic Universe films in release order with their years.",
    "List every play written by William Shakespeare.",
    "List the first 150 prime numbers.",
    "List every US president in order with their years in office.",
    "List all 206 bones of the human body.",
    "List every episode title of the TV series Friends, season by season.",
    "List all the countries in Europe with their capitals and official languages.",
    "List every Super Bowl winner from the first Super Bowl to today.",
    "List all the chapters of every Harry Potter book.",
    "List all 118 elements with their atomic numbers and atomic masses.",
    "List every studio album by The Beatles with its full track listing.",
    "List the 100 largest cities in the world with their countries and populations.",
]
TEST_PROMPTS = [
    "List all 251 Pokémon from the first two generations, numbered.",
    "List every episode title of The Office (US), season by season.",
    "List every country in Asia with its capital city.",
    "List every Academy Award for Best Picture winner, by year.",
    "List all the moons of Jupiter and Saturn that you know.",
    "List every FIFA World Cup final with the teams and score.",
    "List all the books of the Bible in order.",
    "List every studio album by Taylor Swift with its full track listing.",
    "List all 50 US states with their capitals, largest cities and admission years.",
    "List every episode title of Game of Thrones, season by season.",
    "List the first 120 Fibonacci numbers.",
    "List every Nobel Prize in Physics winner from 1901 onwards.",
]


def find_loop(out, min_len=60, max_period=200):
    """Return (onset, period) of an exact cycle covering the tail of `out`, or None."""
    n = len(out)
    best = None
    a = np.asarray(out)
    for p in range(2, min(max_period, n // 3) + 1):
        m = a[:-p] == a[p:]
        # earliest t such that m[t:] is (almost) all True
        bad = np.where(~m)[0]
        tail_bad = bad[bad >= 0]
        # suffix match rate >= 0.98: scan from the end
        t = len(m)
        misses = 0
        for i in range(len(m) - 1, -1, -1):
            if not m[i]:
                misses += 1
                if misses > 0.02 * (len(m) - i):
                    break
            t = i
        span = n - t
        if span >= max(3 * p, min_len) and (best is None or t < best[0]):
            best = (t, p)
    return best


def generate_all(m, tok, prompts, max_new, batch=16):
    outs = []
    for i in range(0, len(prompts), batch):
        outs += m.generate([tok.chat(p) for p in prompts[i:i + batch]], max_new=max_new)
    recs = []
    for p, o in zip(prompts, outs):
        lp = find_loop(o)
        recs.append({"prompt": p, "n_gen": len(o), "hit_cap": len(o) >= max_new and o[-1] not in (M.EOS, M.END_TURN),
                     "loop": lp is not None, "onset": lp[0] if lp else None, "period": lp[1] if lp else None,
                     "tokens": o})
    return recs


def loop_rate(recs):
    return float(np.mean([r["loop"] for r in recs]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-new", type=int, default=1536)
    ap.add_argument("--topk", type=int, default=12)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "loops_log.jsonl"), "a")
    t0 = time.time()

    def log(**kw):
        kw["t"] = round(time.time() - t0, 1)
        logf.write(json.dumps(kw) + "\n")
        logf.flush()
        print(json.dumps({k: v for k, v in kw.items() if k not in ("recs",)})[:600], flush=True)

    m = M.E2B(a.weights)
    tok = E.Tok(a.tokenizer)

    # 1. baseline loops
    base_dev = generate_all(m, tok, DEV_PROMPTS, a.max_new)
    base_test = generate_all(m, tok, TEST_PROMPTS, a.max_new)
    log(stage="baseline", dev_loop_rate=loop_rate(base_dev), test_loop_rate=loop_rate(base_test),
        dev=[(r["loop"], r["onset"], r["period"], r["n_gen"]) for r in base_dev],
        test=[(r["loop"], r["onset"], r["period"], r["n_gen"]) for r in base_test])
    json.dump({"dev": base_dev, "test": base_test}, open(os.path.join(a.out, "baseline_generations.json"), "w"))
    looping = [r for r in base_dev if r["loop"] and r["onset"] >= 20]
    if not looping:
        log(stage="stop", note="no loops reproduced on dev prompts; nothing to fix")
        return

    # 2. probe: pre-loop vs loop activations, pooled over looping dev prompts
    acc = {}
    for r in looping:
        ctx = tok.chat(r["prompt"])
        seq = ctx + r["tokens"]
        w = np.zeros((len(seq), 2), np.float32)
        on = len(ctx) + r["onset"]
        w[len(ctx):on, 0] = 1.0  # pre-loop generated tokens
        w[on:, 1] = 1.0          # inside the loop
        pr = m.probe_ffn(seq, w)
        n_pre, n_loop = float(w[:, 0].sum()), float(w[:, 1].sum())
        for l, (s1, s2) in pr.items():
            mu = s1 / np.array([[n_pre], [n_loop]])
            var = s2 / np.array([[n_pre], [n_loop]]) - mu ** 2
            z = (mu[1] - mu[0]) / np.sqrt(0.5 * (var[0] + var[1]) + 1e-6)
            acc.setdefault(l, []).append(z)
    scores = []
    for l, zs in acc.items():
        zs = np.stack(zs)                       # [prompts, F]
        consistency = np.sign(zs).mean(0)       # same direction across prompts
        zmean = zs.mean(0)
        for n in np.argsort(-np.abs(zmean))[:50]:
            scores.append((float(abs(zmean[n]) * abs(consistency[n])), l, int(n), float(zmean[n]), float(consistency[n])))
    scores.sort(reverse=True)
    cands = scores[:a.topk]
    log(stage="candidates", n_looping_dev=len(looping),
        top=[{"layer": l, "neuron": n, "z": round(z, 2), "consistency": round(c, 2)} for _, l, n, z, c in cands])

    # 3. test candidates on dev prompts (looping ones + all, to catch new loops)
    results = []
    for _, l, n, z, c in cands:
        for factor in (0.0, -1.0):
            m.reset_edits()
            m.edit_neurons([{"layer": l, "neuron": n, "factor": factor}])
            recs = generate_all(m, tok, DEV_PROMPTS, a.max_new)
            results.append({"layer": l, "neuron": n, "factor": factor, "dev_loop_rate": loop_rate(recs),
                            "mean_len": float(np.mean([r["n_gen"] for r in recs]))})
            log(stage="candidate_test", **results[-1])
    m.reset_edits()
    best = min(results, key=lambda r: (r["dev_loop_rate"], abs(r["factor"])))
    log(stage="chosen", **best, baseline_dev_loop_rate=loop_rate(base_dev))

    # 4. held-out test prompts + side effects on the e2/e1 dev suites (paired with the control)
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    edit = [{"layer": best["layer"], "neuron": best["neuron"], "factor": best["factor"]}]
    items = SU.suite_set("e2", a.ext, "dev") + SU.retention("dev", 8, lengths=(20, 60), inject_frac=0.5)
    g = SU.gsm8k(a.ext, "dev")
    for name, ed in (("control", []), ("neuron_edit", edit)):
        m.reset_edits()
        if ed:
            m.edit_neurons(ed)
        test_recs = generate_all(m, tok, TEST_PROMPTS, a.max_new)
        recs = E.run_mc(m, tok, items, log_every=0) + E.run_nll_guard(m, tok, g) + E.run_gsm8k(m, tok, g, max_new=768)
        E.save(os.path.join(a.out, f"side_effects_{name}.json"), recs,
               {"variant": {"neurons": ed}, "variant_name": name, "split": "dev", "git_commit": commit})
        json.dump(test_recs, open(os.path.join(a.out, f"test_generations_{name}.json"), "w"))
        log(stage="final", variant=name, test_loop_rate=loop_rate(test_recs),
            test_mean_len=float(np.mean([r["n_gen"] for r in test_recs])),
            summary={k: v.get("acc", v.get("mean_nll_per_tok")) for k, v in E.summarize(recs).items()})
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
