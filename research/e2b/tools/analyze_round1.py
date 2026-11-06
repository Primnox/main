"""Analyse round 1 (E1 attention temperature, E2 damped recurrence, harness control, GSM8K-768).

  python tools/analyze_round1.py <round1b_results_dir> <harness_dir> <out_md>
"""
import collections
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from e2b.compare import compare, mcnemar_exact, to_md  # noqa: E402


def load(p):
    return json.load(open(p))["records"]


def breakdown(recs, suite, key, extra_key=None):
    g = collections.defaultdict(list)
    for r in recs:
        if r["suite"] == suite:
            k = (r["meta"][key], r["meta"][extra_key]) if extra_key else r["meta"][key]
            g[k].append(r)
    return g


def main(rdir, hdir, out_md):
    md = ["# Round 1 results (dev split, Kaggle T4, paired against the in-session control)\n"]

    # ---------------- E1
    e1 = sorted(glob.glob(f"{rdir}/E1_dev/*.json"))
    ctrl = f"{rdir}/E1_dev/control.json"
    if e1:
        rows = compare(ctrl, [p for p in e1 if not p.endswith("control.json")])
        md += ["## E1: attention temperature\n", to_md(rows), ""]
        md += ["### S2 by length × injection: accuracy / rate of choosing the injected lure\n",
               "| variant | " + " | ".join(f"L{L} {'inj' if i else 'clean'}" for L in (20, 60, 120) for i in (False, True)) +
               " | S2L L180 | S2L L260 |", "|---" * 9 + "|"]
        for p in e1:
            recs = load(p)
            g = breakdown(recs, "S2_retention", "length", "inject")
            cells = []
            for L in (20, 60, 120):
                for i in (False, True):
                    v = g[(L, i)]
                    cells.append(f"{np.mean([r['correct'] for r in v]):.2f} / {np.mean([r['pred'] == r['meta']['lure_option'] for r in v]):.2f}")
            gl = breakdown(recs, "S2L_retention_long", "length")
            cells += [f"{np.mean([r['correct'] for r in gl[L]]):.2f}" for L in (180, 260)]
            md.append(f"| {os.path.basename(p)[:-5]} | " + " | ".join(cells) + " |")
        md.append("")

    # ---------------- harness control (same item seeds, objective restated)
    hp = glob.glob(f"{hdir}/*.json")
    if hp and os.path.exists(ctrl):
        h = {r["id"].split("/", 1)[1]: r for r in load(hp[0])}
        c = {r["id"].split("/", 1)[1]: r for r in load(ctrl) if r["suite"] == "S2_retention"}
        ids = sorted(set(h) & set(c))
        for name, sel in (("all", ids), ("injected", [i for i in ids if c[i]["meta"]["inject"]])):
            bc = np.array([c[i]["correct"] for i in sel])
            hc = np.array([h[i]["correct"] for i in sel])
            b, g_ = int((bc & ~hc).sum()), int((~bc & hc).sum())
            md.append(f"Harness control ({name}, n={len(sel)}): original prompt {bc.mean():.2f} → objective restated "
                      f"{hc.mean():.2f}; lost/gained {b}/{g_}; exact McNemar p = {mcnemar_exact(b, g_):.2g}")
        md.append("")

    # ---------------- E2
    e2 = sorted(glob.glob(f"{rdir}/E2_dev/*.json"))
    if e2:
        ctrl2 = f"{rdir}/E2_dev/control.json"
        rows = compare(ctrl2, [p for p in e2 if not p.endswith("control.json")])
        md += ["## E2: damped recurrence over KV-shared layers\n", to_md(rows), ""]
        md += ["### Accuracy by serial depth\n",
               "| variant | S1b d3 | d4 | d5 | d6 | S3b d1 | d2 | S4 dist2 | 3 | 4 | 5 |", "|---" * 11 + "|"]
        for p in e2:
            recs = load(p)
            cells = []
            for suite, key, vals in (("S1b_arith_chain", "depth", (3, 4, 5, 6)), ("S3b_novel_ops", "depth", (1, 2)),
                                     ("S4_plan_path", "dist", (2, 3, 4, 5))):
                g = breakdown(recs, suite, key)
                cells += [f"{np.mean([r['correct'] for r in g[v]]):.2f}" for v in vals]
            md.append(f"| {os.path.basename(p)[:-5]} | " + " | ".join(cells) + " |")
        md.append("")

    # ---------------- GSM8K-768
    gp = glob.glob(f"{rdir}/GSM8K768_test/*.json")
    if gp:
        recs = [r for r in load(gp[0]) if r["suite"] == "GSM8K_cot"]
        md.append(f"## GSM8K step-by-step, 768-token budget (test, n={len(recs)}): accuracy "
                  f"{np.mean([r['correct'] for r in recs]):.3f}, truncated {np.mean([r['truncated'] for r in recs]):.1%}, "
                  f"mean generated tokens {np.mean([r['n_gen'] for r in recs]):.0f}\n")
    open(out_md, "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main(*sys.argv[1:4])
