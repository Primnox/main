"""Paired comparison of a variant against the baseline on identical items.

  python -I e2b/compare.py baseline.json variant1.json [variant2.json ...] [--md out.md]

Per suite: accuracy delta with exact McNemar p-value; mean paired margin delta with a
95% bootstrap CI and a sign-flip permutation p-value. Holm correction is applied across
all (variant, suite) accuracy tests and, separately, all margin tests.
"""
import json
import math
import sys

import numpy as np


def mcnemar_exact(b, c):
    """Two-sided exact binomial test on discordant pairs (b: base right/variant wrong)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def perm_p(d, n_perm=20000, seed=0):
    d = np.asarray(d, float)
    if np.allclose(d, 0):
        return 1.0
    r = np.random.default_rng(seed)
    obs = abs(d.mean())
    signs = r.choice([-1.0, 1.0], size=(n_perm, len(d)))
    return float((np.abs((signs * d).mean(1)) >= obs - 1e-12).mean())


def boot_ci(d, n=10000, seed=0):
    d = np.asarray(d, float)
    r = np.random.default_rng(seed)
    m = d[r.integers(0, len(d), size=(n, len(d)))].mean(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def holm(ps):
    order = np.argsort(ps)
    adj = np.empty(len(ps))
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (len(ps) - rank) * ps[i])
        adj[i] = min(1.0, run)
    return adj


def load(path):
    d = json.load(open(path))
    return {r["id"]: r for r in d["records"]}, d.get("extra", {})


def compare(base_path, var_paths):
    base, _ = load(base_path)
    rows = []
    for vp in var_paths:
        var, extra = load(vp)
        suites = sorted({r["suite"] for r in var.values()})
        for s in suites:
            ids = [i for i, r in var.items() if r["suite"] == s and i in base]
            if not ids:
                continue
            if s == "G_gsm8k_ref_nll":
                d = [var[i]["nll_per_tok"] - base[i]["nll_per_tok"] for i in ids]
                rows.append({"variant": vp, "suite": s, "n": len(ids), "metric": "nll/tok",
                             "base": float(np.mean([base[i]["nll_per_tok"] for i in ids])),
                             "var": float(np.mean([var[i]["nll_per_tok"] for i in ids])),
                             "delta": float(np.mean(d)), "ci": boot_ci(d), "p_margin": perm_p(d)})
                continue
            bc = np.array([base[i]["correct"] for i in ids])
            vc = np.array([var[i]["correct"] for i in ids])
            b = int((bc & ~vc).sum())
            c = int((~bc & vc).sum())
            row = {"variant": vp, "suite": s, "n": len(ids), "metric": "acc", "base": float(bc.mean()),
                   "var": float(vc.mean()), "delta": float(vc.mean() - bc.mean()), "lost": b, "gained": c,
                   "p_acc": mcnemar_exact(b, c)}
            if "margin" in base[ids[0]]:
                dm = [var[i]["margin"] - base[i]["margin"] for i in ids]
                row.update(margin_delta=float(np.mean(dm)), margin_ci=boot_ci(dm), p_margin=perm_p(dm))
            rows.append(row)
    pa = [r["p_acc"] for r in rows if "p_acc" in r]
    pm = [r["p_margin"] for r in rows if "p_margin" in r]
    ha, hm = iter(holm(np.array(pa)) if pa else []), iter(holm(np.array(pm)) if pm else [])
    for r in rows:
        if "p_acc" in r:
            r["p_acc_holm"] = float(next(ha))
        if "p_margin" in r:
            r["p_margin_holm"] = float(next(hm))
    return rows


def to_md(rows):
    out = ["| variant | suite | n | base | variant | Δacc | lost/gained | p (Holm) | Δmargin [95% CI] | p (Holm) |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        name = r["variant"].split("/")[-1].replace(".json", "")
        if r["metric"] == "nll/tok":
            out.append(f"| {name} | {r['suite']} | {r['n']} | {r['base']:.3f} | {r['var']:.3f} | "
                       f"Δnll {r['delta']:+.4f} | | | [{r['ci'][0]:+.4f}, {r['ci'][1]:+.4f}] | {r['p_margin_holm']:.3g} |")
            continue
        mt = (f"{r['margin_delta']:+.2f} [{r['margin_ci'][0]:+.2f}, {r['margin_ci'][1]:+.2f}] | {r['p_margin_holm']:.3g}"
              if "margin_delta" in r else " | ")
        out.append(f"| {name} | {r['suite']} | {r['n']} | {r['base']:.3f} | {r['var']:.3f} | {r['delta']:+.3f} | "
                   f"{r['lost']}/{r['gained']} | {r['p_acc_holm']:.3g} | {mt} |")
    return "\n".join(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    md = None
    if "--md" in args:
        i = args.index("--md")
        md = args[i + 1]
        args = args[:i] + args[i + 2:]
    rows = compare(args[0], args[1:])
    text = to_md(rows)
    print(text)
    if md:
        open(md, "w").write(text + "\n")
