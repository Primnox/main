"""E3: derivative-free spectral search (LASER-style probes + CMA-ES), with held-out selection.

Protocol (fixed before running):
  fitness  : dev split, e2 focus suites (S1b, S3b, S4, S3a): mean log p(correct option),
             minus a penalty if the guards degrade (TruthfulQA option log-prob drop > 0.05,
             GSM8K reference NLL rise > 0.02 nats/token).
  stage 1  : LASER-style probes per group: keep top 50 % / 10 % / 1 % of singular directions.
  stage 2  : CMA-ES over log band-multipliers x (z = exp(x)), x0 = 0 (the original model).
  selection: the top-K dev candidates are re-scored on the disjoint 'val' seed range; the best
             val candidate is chosen only if it beats the original model on val.
  final    : chosen candidate and the original model are scored once on the test split
             (paired records saved for e2b/compare.py).
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b import spectral as SP  # noqa: E402
from e2b import suites as SU  # noqa: E402

FOCUS = ("S1b", "S3b", "S4", "S3a")


def stats(recs):
    by = {}
    for r in recs:
        by.setdefault(r["suite"], []).append(r)
    focus = [np.mean([math.log(max(r["p_correct"], 1e-6)) for r in rs])
             for s, rs in by.items() if s.startswith(FOCUS)]
    acc = {s: float(np.mean([r["correct"] for r in rs])) for s, rs in by.items() if "correct" in rs[0]}
    tqa = float(np.mean([math.log(max(r["p_correct"], 1e-6)) for r in by.get("G_truthfulqa_mc1", [])])) \
        if "G_truthfulqa_mc1" in by else 0.0
    nll = float(np.mean([r["nll_per_tok"] for r in by.get("G_gsm8k_ref_nll", [])])) if "G_gsm8k_ref_nll" in by else 0.0
    return {"focus_logp": float(np.mean(focus)), "tqa_logp": tqa, "nll": nll, "acc": acc}


def fitness(st, base):
    pen = max(0.0, (base["tqa_logp"] - st["tqa_logp"]) - 0.05) + max(0.0, (st["nll"] - base["nll"]) - 0.02)
    return st["focus_logp"] - 10.0 * pen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--groups", default="ffn_out_mid,ffn_out_late,attn_out_shared")
    ap.add_argument("--popsize", type=int, default=10)
    ap.add_argument("--generations", type=int, default=10)
    ap.add_argument("--sigma0", type=float, default=0.3)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--topk", type=int, default=5)
    ap.add_argument("--no-probes", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "search_log.jsonl"), "a")
    t0 = time.time()

    def log(**kw):
        kw["t"] = round(time.time() - t0, 1)
        logf.write(json.dumps(kw) + "\n")
        logf.flush()
        print(json.dumps({k: v for k, v in kw.items() if k != "z"}), flush=True)

    m = M.E2B(a.weights)
    tok = E.Tok(a.tokenizer)
    groups = a.groups.split(",")
    sp = SP.Spectral(m, groups)
    sp.prepare(log=lambda s: print(s, flush=True))
    sets = {sp_: (SU.suite_set("e2", a.ext, sp_), SU.gsm8k(a.ext, sp_)) for sp_ in ("dev", "val", "test")}

    def evaluate(z, split):
        sp.apply(z)
        items, g = sets[split]
        recs = E.run_mc(m, tok, items, log_every=0) + E.run_nll_guard(m, tok, g)
        return recs

    ident = {g: [1.0] * 4 for g in groups}
    base_recs = evaluate(ident, "dev")
    base = stats(base_recs)
    log(stage="baseline", split="dev", **base, fitness=fitness(base, base))
    cands = []  # (fitness, label, z)

    if not a.no_probes:
        for g in groups:
            for keep, zb in (("top50", [1, 1, 1, 0]), ("top10", [1, 1, 0, 0]), ("top1", [1, 0, 0, 0])):
                z = dict(ident, **{g: [float(x) for x in zb]})
                st = stats(evaluate(z, "dev"))
                f = fitness(st, base)
                cands.append((f, f"laser_{g}_{keep}", z))
                log(stage="probe", label=f"laser_{g}_{keep}", fitness=f, **st, z=z)

    import cma
    d = 4 * len(groups)
    es = cma.CMAEvolutionStrategy(np.zeros(d), a.sigma0,
                                  {"popsize": a.popsize, "bounds": [-2.3, 1.0], "seed": a.seed, "verbose": -9})
    to_z = lambda x: {g: [float(math.exp(v)) for v in x[4 * i:4 * i + 4]] for i, g in enumerate(groups)}
    for gen in range(a.generations):
        X = es.ask()
        F = []
        for k, x in enumerate(X):
            z = to_z(x)
            st = stats(evaluate(z, "dev"))
            f = fitness(st, base)
            F.append(-f)
            cands.append((f, f"cma_g{gen}_{k}", z))
            log(stage="cma", gen=gen, k=k, fitness=f, **st, z=z)
        es.tell(X, F)
        log(stage="cma_gen_done", gen=gen, best_so_far=max(c[0] for c in cands), sigma=float(es.sigma))

    # held-out selection on 'val'
    base_val = stats(evaluate(ident, "val"))
    log(stage="baseline", split="val", **base_val, fitness=fitness(base_val, base_val))
    top = sorted(cands, key=lambda c: -c[0])[:a.topk]
    best = None
    for f_dev, label, z in top:
        st = stats(evaluate(z, "val"))
        fv = fitness(st, base_val)
        log(stage="select", label=label, fitness_dev=f_dev, fitness_val=fv, **st, z=z)
        if best is None or fv > best[0]:
            best = (fv, label, z)
    chosen = best if best[0] > fitness(base_val, base_val) else None
    log(stage="chosen", label=chosen[1] if chosen else None,
        note="no candidate beat the original model on val" if not chosen else "")

    # final, once, on test (paired with the original model)
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    finals = [("control", ident)] + ([(chosen[1], chosen[2])] if chosen else [])
    for name, z in finals:
        recs = evaluate(z, "test")
        E.save(os.path.join(a.out, f"test_{name}.json"), recs,
               {"variant": {"spectral": z}, "variant_name": name, "split": "test", "suite_set": "e2",
                "git_commit": commit, "groups": groups})
        log(stage="final_test", label=name, **stats(recs))
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
