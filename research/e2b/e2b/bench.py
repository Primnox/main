"""B: raise standard benchmark scores (BBH, TruthfulQA MC1, GSM8K) without any training.

Two independent arms, each against an unedited control in the same session:

  expo   weight-space extrapolation away from the pre-trained checkpoint (ExPO, Zheng et al. 2024):
           theta' = theta_it + alpha * (theta_it - theta_pt)
         applied to every array of all 35 transformer blocks (attention, FFN, norms, per-layer-input
         weights, skip scales); token embeddings, the PLE table and the final norm are unchanged.
         Evaluated with the baseline protocol (direct log-prob MC for BBH / TruthfulQA, step-by-step
         GSM8K with 768 new tokens) plus the GSM8K reference-NLL guard.
  think  Gemma 4's built-in thinking mode (<|think|> in the system turn; the model writes
         <|channel>thought ... <channel|> before its answer). The model is unchanged: this is
         inference-time compute, reported separately from weight edits. Both arms get the same
         step-by-step prompt and answer parser; only the <|think|> switch differs.

Pre-registered (fixed before running):
  expo   1. Dev (BBH 5x20, TruthfulQA 30, GSM8K 24): for each alpha in the grid, score = mean of the three
            family accuracies (BBH pooled). Admissible: no family loses more than max(2, 5 % of its items)
            net vs control, and the mean reference NLL rises by <= 5 %.
         2. Chosen = admissible alpha with the highest score (ties -> smaller alpha), only if it beats control.
         3. Single test run (BBH 5x50, TruthfulQA 100, GSM8K 96): control vs chosen.
            Primary: exact McNemar on all pooled test items. Secondary: per family.
  think  Test split only (no selection): think_off vs think_on on the same 446 items.
         Primary: exact McNemar on pooled items; per family and truncation rates reported.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

import jax.numpy as jnp
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b import suites as S  # noqa: E402
from e2b.compare import mcnemar_exact  # noqa: E402

THINK, CH_OPEN, CH_CLOSE = 98, 100, 101
SYSTEM_THINK = "<|turn>system\n<|think|>\n<turn|>\n"


# --------------------------------------------------------------------------- expo
class _Dir:
    """Minimal loader so E2B._load_layer can read another checkpoint with the same layout."""
    def __init__(self, d):
        self.dir = d
    _load = M.E2B._load


def apply_expo(m, pt_dir, alpha):
    m.reset_edits()
    if alpha == 0:
        return
    pt = _Dir(pt_dir)
    for l in range(M.NUM_LAYERS):
        it = m.params["layers"][l]
        p = M.E2B._load_layer(pt, l)
        m.params["layers"][l] = {k: it[k] + jnp.float32(alpha) * (it[k] - p[k]) for k in it}
        m._edited.add(l)


FAMILIES = ("BBH", "TQA", "GSM8K", "MMLU", "ARC")


def family(suite):
    if suite.startswith("BBH_"):
        return "BBH"
    if "truthfulqa" in suite:
        return "TQA"
    if suite.startswith("MMLU"):
        return "MMLU"
    if suite.startswith("ARC"):
        return "ARC"
    return "GSM8K"


def eval_direct(m, tok, items_mc, items_gsm, max_new=768):
    recs = E.run_mc(m, tok, items_mc) + (E.run_gsm8k(m, tok, items_gsm, max_new=max_new) if items_gsm else [])
    nll = E.run_nll_guard(m, tok, items_gsm) if items_gsm else []
    return recs, float(np.mean([r["nll_per_tok"] for r in nll])) if nll else float("nan")


def fam_acc(recs):
    out = {}
    for f in [f for f in FAMILIES if any(family(r["suite"]) == f for r in recs)]:
        rs = [r for r in recs if family(r["suite"]) == f]
        out[f] = {"n": len(rs), "correct": int(sum(r["correct"] for r in rs)),
                  "acc": float(np.mean([r["correct"] for r in rs])) if rs else None}
    return out


# --------------------------------------------------------------------------- think
GEN_LETTER = "\nReason step by step, then end with a final line of the form 'Answer: <letter>'."
GEN_YESNO = "\nReason step by step, then end with a final line of the form 'Answer: Yes' or 'Answer: No'."
SUFFIXES = ("\nAnswer with only the option letter.", "\nAnswer with only Yes or No.", "\nAnswer with only the letter.")


def gen_items(items_mc, items_gsm):
    out = []
    for it in items_mc:
        q = it["prompt"]
        for s_ in SUFFIXES:
            if q.endswith(s_):
                q = q[: -len(s_)]
        yesno = [o.strip() for o in it["options"]] == ["Yes", "No"]
        gold = it["options"][it["answer"]].strip()
        out.append({"id": it["id"], "suite": it["suite"], "prompt": q + (GEN_YESNO if yesno else GEN_LETTER),
                    "kind": "yesno" if yesno else "letter", "gold": gold,
                    "letters": [o.strip() for o in it["options"]]})
    for it in items_gsm:
        out.append({"id": it["id"], "suite": it["suite"], "prompt": it["prompt"], "kind": "number", "gold": it["answer"]})
    return out


def parse(it, text):
    t = re.sub(r"[*_`]", "", text)
    if it["kind"] == "number":
        p = E.extract_answer(text)
        return p, E._num_eq(p, it["gold"])
    if it["kind"] == "yesno":
        mm = re.findall(r"Answer:\s*(Yes|No)\b", t, re.I)
        p = mm[-1].capitalize() if mm else None
        return p, p == it["gold"]
    mm = re.findall(r"Answer:\s*\(?([A-P])\b", t)
    p = mm[-1] if mm else None
    return p, p == it["gold"]


def run_gen(m, tok, items, think, max_new, batch):
    pre = SYSTEM_THINK if think else ""
    enc = [(it, [M.BOS] + tok.encode(pre + E.TURN.format(p=it["prompt"]))) for it in items]
    enc.sort(key=lambda x: len(x[1]))
    recs = []
    for i in range(0, len(enc), batch):
        chunk = enc[i:i + batch]
        t0 = time.time()
        outs = m.generate([c for _, c in chunk], max_new=max_new)
        print(f"  {'think' if think else 'nothink'} [{i + len(chunk)}/{len(enc)}] "
              f"{sum(len(o) for o in outs) / (time.time() - t0):.1f} gen tok/s", flush=True)
        for (it, _), o in zip(chunk, outs):
            ids = [t for t in o if t not in (M.EOS, M.END_TURN)]
            thought_closed = CH_CLOSE in ids
            if thought_closed:
                k = ids.index(CH_CLOSE)
                thought, ans = ids[:k], ids[k + 1:]
            elif CH_OPEN in ids:                      # thinking never closed (truncated): no answer
                thought, ans = ids, []
            else:
                thought, ans = [], ids
            text = tok.decode(ans)
            pred, ok = parse(it, text)
            recs.append({"id": it["id"], "suite": it["suite"], "gold": it["gold"], "pred": pred, "correct": bool(ok),
                         "n_gen": len(o), "n_thought": len(thought), "thought_closed": thought_closed,
                         "truncated": len(o) >= max_new and o[-1] not in (M.EOS, M.END_TURN), "answer_text": text[-400:]})
    return recs


# --------------------------------------------------------------------------- main
def paired(a, b):
    bb = {r["id"]: r["correct"] for r in b}
    gain = sum(1 for r in a if bb.get(r["id"]) and not r["correct"])
    loss = sum(1 for r in a if r["correct"] and r["id"] in bb and not bb[r["id"]])
    return {"b_gains": gain, "b_losses": loss, "mcnemar_p": mcnemar_exact(gain, loss)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["expo", "think"], required=True)
    ap.add_argument("--pt", default=None, help="pre-trained checkpoint dir (expo)")
    ap.add_argument("--alphas", default="0.05,0.1,0.2,0.3")
    ap.add_argument("--think-max", type=int, default=2048)
    ap.add_argument("--off-max", type=int, default=768)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--suites", default="bbh,tqa,gsm8k", help="any of bbh,tqa,gsm8k,mmlu,arc")
    ap.add_argument("--fixed-alpha", type=float, default=None,
                    help="expo: skip the dev sweep and test this alpha (a confirmation run of an earlier choice)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, f"bench_{a.mode}_log.jsonl"), "a")
    t0 = time.time()

    def log(**kw):
        kw["t"] = round(time.time() - t0, 1)
        logf.write(json.dumps(kw) + "\n")
        logf.flush()
        print(json.dumps(kw)[:900], flush=True)

    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    m = M.E2B(a.weights)
    tok = E.Tok(a.tokenizer)
    want = set(a.suites.split(","))

    def mc_items(sp):
        return ((S.bbh(a.ext, sp) if "bbh" in want else []) + (S.truthfulqa(a.ext, sp) if "tqa" in want else [])
                + (S.mmlu(a.ext, sp) if "mmlu" in want else []) + (S.arc_challenge(a.ext, sp) if "arc" in want else []))
    sets = {sp: (mc_items(sp), S.gsm8k(a.ext, sp) if "gsm8k" in want else []) for sp in ("dev", "test")}

    def save(name, recs, extra):
        json.dump({"extra": dict(extra, git_commit=commit), "families": fam_acc(recs), "records": recs},
                  open(os.path.join(a.out, f"{name}.json"), "w"))

    if a.mode == "expo":
        alphas = [float(x) for x in a.alphas.split(",")]
        # sanity: the pre-trained checkpoint really differs, by the amounts measured in Phase 0
        rel = {}
        for l in (0, 17, 34):
            it, p = m.params["layers"][l], M.E2B._load_layer(_Dir(a.pt), l)
            rel[l] = {k: round(float(jnp.linalg.norm(it[k] - p[k]) / jnp.linalg.norm(p[k])), 4) for k in ("q", "gate", "lin")}
        log(stage="pt_check", rel_delta=rel)
        mc_dev, gs_dev = sets["dev"]
        dev = {}
        for alpha in ([0.0] + alphas) if a.fixed_alpha is None else []:
            apply_expo(m, a.pt, alpha)
            recs, nll = eval_direct(m, tok, mc_dev, gs_dev)
            fa = fam_acc(recs)
            dev[alpha] = {"fam": fa, "nll": nll, "score": float(np.mean([fa[f]["acc"] for f in fa])), "recs": recs}
            log(stage="dev", alpha=alpha, score=round(dev[alpha]["score"], 4), nll=round(nll, 4),
                **{f: f"{v['correct']}/{v['n']}" for f, v in fa.items()})
        c = dev.get(0.0)
        adm = []
        for alpha in alphas if c else []:
            d = dev[alpha]
            ok = d["nll"] <= c["nll"] * 1.05 and all(
                c["fam"][f]["correct"] - d["fam"][f]["correct"] <= max(2, int(0.05 * c["fam"][f]["n"])) for f in c["fam"])
            log(stage="dev_admissible", alpha=alpha, admissible=ok, beats_control=d["score"] > c["score"])
            if ok and d["score"] > c["score"]:
                adm.append(alpha)
        chosen = max(adm, key=lambda x: (dev[x]["score"], -x)) if adm else None
        if a.fixed_alpha is not None:
            chosen = a.fixed_alpha
        log(stage="chosen", alpha=chosen, fixed=a.fixed_alpha is not None,
            note="" if chosen is not None else "no admissible alpha beats control on dev")
        mc_t, gs_t = sets["test"]
        test = {}
        for name, alpha in [("control", 0.0)] + ([("expo", chosen)] if chosen is not None else []):
            apply_expo(m, a.pt, alpha)
            recs, nll = eval_direct(m, tok, mc_t, gs_t)
            test[name] = recs
            save(f"test_expo_{name}", recs, {"arm": name, "alpha": alpha, "split": "test", "ref_nll": nll})
            log(stage="test", arm=name, alpha=alpha, nll=round(nll, 4),
                **{f: f"{v['correct']}/{v['n']}" for f, v in fam_acc(recs).items()})
        if "expo" in test:
            log(stage="test_paired", pooled=paired(test["control"], test["expo"]),
                **{f: paired([r for r in test["control"] if family(r["suite"]) == f],
                             [r for r in test["expo"] if family(r["suite"]) == f]) for f in fam_acc(test["control"])})
    else:
        mc_t, gs_t = sets["test"]
        items = gen_items(mc_t, gs_t)
        res = {}
        for name, think, mx in [("think_off", False, a.off_max), ("think_on", True, a.think_max)]:
            m.reset_edits()
            recs = run_gen(m, tok, items, think, mx, a.batch)
            res[name] = recs
            save(f"test_{name}", recs, {"arm": name, "think": think, "max_new": mx, "split": "test"})
            log(stage="test", arm=name, truncated=sum(r["truncated"] for r in recs),
                no_answer=sum(r["pred"] is None for r in recs),
                mean_thought_tokens=round(float(np.mean([r["n_thought"] for r in recs])), 1),
                **{f: f"{v['correct']}/{v['n']}" for f, v in fam_acc(recs).items()})
        log(stage="test_paired", pooled=paired(res["think_off"], res["think_on"]),
            **{f: paired([r for r in res["think_off"] if family(r["suite"]) == f],
                         [r for r in res["think_on"] if family(r["suite"]) == f]) for f in fam_acc(res["think_off"])})
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
