"""P1: make a large hybrid model faster by deleting whole layer groups (weight-space programming, no training).

Target: Qwen3.8-27B (Ollama qwen3.8:27b, Q4_K_M, 64 blocks = 16 groups of 3 linear-attention + 1 full-attention
block, plus 1 MTP block). tools/gguf_prune_layers.py builds each pruned model; this script measures it.

Pre-registered (fixed before running):
  Stage 1  For each single group g in 5..13 (deeper middle groups; the first five and the last two are kept --
           narrowed from 1..14 for the GPU budget before any pruned model had been scored), build the model
           without g and score it on a fixed 120-item dev subset (every other MMLU dev item, the first 30 ARC
           dev, every 4th BBH dev item, the first 10 TruthfulQA dev; direct answer, thinking off). Rank groups by
           the drop in mean log p(correct answer) vs the full model on that subset; smaller drop = more removable.
  Stage 2  Remove the k least-harmful groups together, k in {2, 3, 4}; score on the same dev MC set plus GSM8K
           dev (24, step-by-step, thinking off) as a coherence check; measure decode and prefill speed.
           Chosen = the largest k whose dev MC accuracy is within 2 points of the full model and whose GSM8K
           dev is within 2 items. (Every k is still reported.)
  Test     Single run: the full model vs every stage-2 model on held-out questions: MMLU 285, ARC 150, BBH 125,
           TruthfulQA 100 (direct answer) and GSM8K 96 (step-by-step). Primary: exact McNemar, chosen vs full,
           pooled MC items. Speed: tokens/s for a fixed 300-token generation and a ~2k-token prompt.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import suites as S  # noqa: E402
from e2b.gen_protocol import extract_answer, family, num_eq  # noqa: E402


def post(base, path, body, timeout=1800):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def direct(base, model, it):
    """Direct-answer MC: first answer token, and log p(correct option) from the server's top log-probs."""
    opts = [o.strip() for o in it["options"]]
    gold = opts[it["answer"]]
    d = post(base, "/api/chat", {"model": model, "messages": [{"role": "user", "content": it["prompt"]}], "stream": False,
                                 "think": False, "logprobs": True, "top_logprobs": 20,
                                 "options": {"temperature": 0, "seed": 0, "num_predict": 6, "num_ctx": 4096}})
    text = (d.get("message", {}).get("content") or "").strip()
    m = re.search(r"\b(Yes|No)\b", text, re.I) if opts == ["Yes", "No"] else re.search(r"\b([A-P])\b", text)
    pred = (m.group(1).capitalize() if opts == ["Yes", "No"] else m.group(1)) if m else None
    lp = None
    for tok in d.get("logprobs") or []:            # the position where the model actually WRITES an option
        emitted = re.sub(r"[^A-Za-z]", "", tok.get("token", ""))
        if emitted.capitalize() in opts or emitted in opts:
            tops = {re.sub(r"[^A-Za-z]", "", t["token"]): t["logprob"] for t in tok.get("top_logprobs", [])}
            tops.setdefault(emitted, tok.get("logprob"))
            floor = min(tops.values()) - 1.0 if tops else -20.0   # gold outside the top-k: bounded above by the k-th
            lp = tops.get(gold, tops.get(gold.lower(), floor))
            break
    return {"id": it["id"], "suite": it["suite"], "pred": pred, "correct": pred == gold, "logp_correct": lp}


def gsm(base, model, it, num_predict=1024):
    d = post(base, "/api/chat", {"model": model, "messages": [{"role": "user", "content": it["prompt"]}], "stream": False,
                                 "think": False, "options": {"temperature": 0, "seed": 0, "num_predict": num_predict, "num_ctx": 4096}})
    text = d.get("message", {}).get("content") or ""
    p = extract_answer(text)
    return {"id": it["id"], "suite": it["suite"], "pred": p, "correct": num_eq(p, it["answer"]), "out_tokens": d.get("eval_count"),
            "done_reason": d.get("done_reason")}


def speed(base, model):
    filler = " ".join(f"Line {i}: the sensor in room {i % 37} reported {i * 7 % 101} units." for i in range(130))
    gen = post(base, "/api/chat", {"model": model, "stream": False, "think": False,
                                   "messages": [{"role": "user", "content": "Write a 400-word story about a lighthouse keeper."}],
                                   "options": {"temperature": 0, "seed": 0, "num_predict": 300, "num_ctx": 4096}})
    pre = post(base, "/api/chat", {"model": model, "stream": False, "think": False,
                                   "messages": [{"role": "user", "content": filler + "\nWhich room reported on line 100?"}],
                                   "options": {"temperature": 0, "seed": 0, "num_predict": 8, "num_ctx": 4096}})
    return {"decode_tok_s": round(gen["eval_count"] / (gen["eval_duration"] / 1e9), 2),
            "prefill_tok_s": round(pre["prompt_eval_count"] / (pre["prompt_eval_duration"] / 1e9), 1),
            "prefill_tokens": pre["prompt_eval_count"], "load_s": round(gen.get("load_duration", 0) / 1e9, 1)}


def evaluate(base, model, mc, gs, parallel):
    with ThreadPoolExecutor(parallel) as ex:
        recs = list(ex.map(lambda it: direct(base, model, it), mc))
        recs += list(ex.map(lambda it: gsm(base, model, it), gs)) if gs else []
    out = {"records": recs}
    m_ = [r for r in recs if r["suite"] != "GSM8K_cot"]
    lps = [r["logp_correct"] for r in m_ if r["logp_correct"] is not None]
    out["mc_acc"] = sum(r["correct"] for r in m_) / len(m_)
    out["mean_logp"] = sum(lps) / len(lps) if len(lps) >= 0.8 * len(m_) else None
    out["logp_coverage"] = len(lps) / len(m_)
    out["gsm_correct"] = sum(r["correct"] for r in recs if r["suite"] == "GSM8K_cot")
    out["families"] = {}
    for r in recs:
        f = family(r["suite"])
        out["families"].setdefault(f, [0, 0])
        out["families"][f][0] += r["correct"]
        out["families"][f][1] += 1
    return out


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:11434")
    ap.add_argument("--model", default="qwen3.8:27b")
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tools", required=True, help="dir with gguf_prune_layers.py")
    ap.add_argument("--blobs", required=True, help="Ollama blob dir (pruned files are deleted after use)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--groups", default=",".join(str(g) for g in range(5, 14)))
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "prune_log.jsonl"), "a")
    t0 = time.time()

    def log(**kw):
        kw["t"] = round(time.time() - t0, 1)
        logf.write(json.dumps(kw) + "\n")
        logf.flush()
        print(json.dumps(kw)[:900], flush=True)

    mc_dev = (S.mmlu(a.ext, "dev") + S.arc_challenge(a.ext, "dev") + S.bbh(a.ext, "dev") + S.truthfulqa(a.ext, "dev"))
    gs_dev = S.gsm8k(a.ext, "dev")
    mc_test = (S.mmlu(a.ext, "test", n_dev=2, n_test=5) + S.arc_challenge(a.ext, "test", n_dev=50, n_test=150)
               + S.bbh(a.ext, "test", n_dev=20, n_test=25) + S.truthfulqa(a.ext, "test"))
    gs_test = S.gsm8k(a.ext, "test")

    def build(groups):
        name = "qp-" + "-".join(map(str, groups))
        r = subprocess.run([sys.executable, "-I", os.path.join(a.tools, "gguf_prune_layers.py"), "--ollama-model", a.model,
                            "--drop-groups", ",".join(map(str, groups)), "--create", name], capture_output=True, text=True)
        log(stage="build", groups=groups, rc=r.returncode, out=" | ".join(l for l in r.stdout.splitlines() if "verified" in l)[-300:],
            err=r.stderr[-300:])
        return name if r.returncode == 0 else None

    def drop_model(name):
        mf = subprocess.run(["ollama", "show", name, "--modelfile"], capture_output=True, text=True).stdout
        blob = [l[5:].strip() for l in mf.splitlines() if l.startswith("FROM ")][:1]
        subprocess.run(["ollama", "rm", name], capture_output=True)
        base_mf = subprocess.run(["ollama", "show", a.model, "--modelfile"], capture_output=True, text=True).stdout
        if blob and os.path.exists(blob[0]) and blob[0] not in base_mf:
            os.remove(blob[0])                     # pruned weights only; the original model's blobs are never touched

    mmlu_d, arc_d, bbh_d, tqa_d = S.mmlu(a.ext, "dev"), S.arc_challenge(a.ext, "dev"), S.bbh(a.ext, "dev"), S.truthfulqa(a.ext, "dev")
    mc_s1 = mmlu_d[::2] + arc_d[:30] + bbh_d[::4] + tqa_d[:10]          # fixed stage-1 subset (~120 items)
    full = evaluate(a.base, a.model, mc_dev, gs_dev, a.parallel)
    full_s1 = evaluate(a.base, a.model, mc_s1, [], a.parallel)
    full_speed = speed(a.base, a.model)
    log(stage="dev_full", mc_acc=round(full["mc_acc"], 4), mean_logp=full["mean_logp"], logp_coverage=full["logp_coverage"],
        gsm=full["gsm_correct"], families=full["families"], speed=full_speed,
        stage1_subset={"n": len(mc_s1), "mc_acc": round(full_s1["mc_acc"], 4), "mean_logp": full_s1["mean_logp"]})
    use_lp = full["mean_logp"] is not None
    stage1 = []
    for g in [int(x) for x in a.groups.split(",")]:
        name = build([g])
        if not name:
            continue
        ev = evaluate(a.base, name, mc_s1, [], a.parallel)
        drop = ((full_s1["mean_logp"] - ev["mean_logp"]) if use_lp and ev["mean_logp"] is not None
                else (full_s1["mc_acc"] - ev["mc_acc"]))
        stage1.append({"group": g, "drop": drop, "mc_acc": ev["mc_acc"], "mean_logp": ev["mean_logp"]})
        log(stage="stage1", **stage1[-1], metric="logp" if use_lp else "acc")
        drop_model(name)
    order = [s["group"] for s in sorted(stage1, key=lambda s: s["drop"])]
    log(stage="ranking", order=order)
    # held-out test of the full model now, so each pruned model can be tested and deleted right after its dev
    # scoring (disk); the choice below uses dev numbers only, so testing early leaks nothing into selection
    res = {"full": evaluate(a.base, a.model, mc_test, gs_test, a.parallel)}
    json.dump(res["full"], open(os.path.join(a.out, "test_full.json"), "w"))
    log(stage="test", arm="full", mc_acc=round(res["full"]["mc_acc"], 4), families=res["full"]["families"],
        gsm=res["full"]["gsm_correct"], speed=full_speed)
    f_ = {r["id"]: r["correct"] for r in res["full"]["records"] if r["suite"] != "GSM8K_cot"}
    stage2 = {}
    for k in (2, 3, 4):
        groups = sorted(order[:k])
        name = build(groups)
        if not name:
            continue
        ev = evaluate(a.base, name, mc_dev, gs_dev, a.parallel)
        sp = speed(a.base, name)
        ok = full["mc_acc"] - ev["mc_acc"] <= 0.02 and full["gsm_correct"] - ev["gsm_correct"] <= 2
        stage2[k] = {"groups": groups, "mc_acc": ev["mc_acc"], "gsm": ev["gsm_correct"], "speed": sp, "admissible": ok}
        log(stage="stage2", k=k, groups=groups, mc_acc=round(ev["mc_acc"], 4), mean_logp=ev["mean_logp"], gsm=ev["gsm_correct"],
            families=ev["families"], speed=sp, admissible=ok)
        te = evaluate(a.base, name, mc_test, gs_test, a.parallel)
        json.dump(dict(te, groups=groups, speed=sp, dev_admissible=ok), open(os.path.join(a.out, f"test_k{k}.json"), "w"))
        p_ = {r["id"]: r["correct"] for r in te["records"] if r["suite"] != "GSM8K_cot"}
        gain = sum(1 for i in f_ if p_[i] and not f_[i])
        loss = sum(1 for i in f_ if f_[i] and not p_[i])
        stage2[k]["test"] = {"mc_acc": te["mc_acc"], "families": te["families"], "gsm": te["gsm_correct"],
                             "gained": gain, "lost": loss, "mcnemar_p": mcnemar(gain, loss)}
        log(stage="test", arm=f"k{k}", groups=groups, **stage2[k]["test"], speed=sp)
        drop_model(name)
    adm = [k for k in stage2 if stage2[k]["admissible"]]
    chosen = max(adm) if adm else None
    log(stage="chosen", k=chosen, groups=stage2[chosen]["groups"] if chosen else None,
        test=stage2[chosen]["test"] if chosen else None, note="" if chosen else "no k within the dev tolerance")
    log(stage="done")


if __name__ == "__main__":
    main()
