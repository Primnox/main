"""H2H: Gemma 4 E2B vs a larger reference model on the same held-out public-benchmark questions.

Both models are served by Ollama at their published quantisation, asked the same questions in the
same words (gen_protocol.py) and scored by the same parser, so the gap is measured, not quoted.
Each arm records accuracy per benchmark family and speed (output tokens/s, seconds per question).

  python -m e2b.h2h --base http://127.0.0.1:11434 --model gemma4:e2b --think false --ext <ext> --out arm.json
  python -m e2b.h2h --compare a.json b.json

--think: false | true (Gemma 4) | low | medium | high (gpt-oss).
Questions (test split, disjoint from every dev set used for selection):
  MMLU 5 per subject (285), ARC-Challenge 150, BBH 5 tasks x 25 (125), TruthfulQA MC1 100, GSM8K 96 = 756.
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import suites as S  # noqa: E402
from e2b.gen_protocol import FAMILIES, family, gen_items, parse  # noqa: E402


def items(ext):
    mc = (S.mmlu(ext, "test", n_dev=2, n_test=5) + S.arc_challenge(ext, "test", n_dev=50, n_test=150)
          + S.bbh(ext, "test", n_dev=20, n_test=25) + S.truthfulqa(ext, "test", n_dev=30, n_test=100))
    return gen_items(mc, S.gsm8k(ext, "test", n_dev=24, n_test=96))


def ask(base, model, prompt, think, num_predict, num_ctx, timeout=3600):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False, "think": think,
            "options": {"temperature": 0, "seed": 0, "num_predict": num_predict, "num_ctx": num_ctx}}
    req = urllib.request.Request(base.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    msg = d.get("message", {})
    return {"content": msg.get("content") or "", "thinking_chars": len(msg.get("thinking") or ""),
            "out_tokens": d.get("eval_count"), "prompt_tokens": d.get("prompt_eval_count"),
            "gen_seconds": (d.get("eval_duration") or 0) / 1e9, "seconds": time.time() - t,
            "done_reason": d.get("done_reason")}


def summary(recs):
    out = {}
    for f in [f for f in FAMILIES if any(family(r["suite"]) == f for r in recs)] + ["ALL"]:
        rs = [r for r in recs if f == "ALL" or family(r["suite"]) == f]
        ok = [r for r in rs if r.get("out_tokens")]
        out[f] = {"n": len(rs), "correct": sum(r["correct"] for r in rs),
                  "acc": round(sum(r["correct"] for r in rs) / len(rs), 4),
                  "truncated": sum(r.get("done_reason") == "length" for r in rs),
                  "mean_out_tokens": round(sum(r["out_tokens"] for r in ok) / max(1, len(ok)), 1),
                  "mean_seconds": round(sum(r["seconds"] for r in ok) / max(1, len(ok)), 2),
                  "tok_per_s": round(sum(r["out_tokens"] for r in ok) / max(1e-9, sum(r["gen_seconds"] for r in ok)), 1)}
    return out


def run(a):
    think = {"true": True, "false": False}.get(a.think, a.think)
    its = items(a.ext)
    if a.limit:
        its = its[::max(1, len(its) // a.limit)][:a.limit]   # spread over every family (smoke tests only)
    R = {"model": a.model, "think": think, "num_predict": a.num_predict, "num_ctx": a.num_ctx, "records": []}
    if os.path.exists(a.out):
        old = json.load(open(a.out))
        if old.get("model") == a.model and old.get("think") == think:
            R = old
    done = {r["id"] for r in R["records"]}
    todo = [it for it in its if it["id"] not in done]
    print(f"{a.model} think={think}: {len(its)} questions ({len(done)} done)", flush=True)

    deadline = time.time() + a.max_minutes * 60 if a.max_minutes else None

    def one(it):
        if deadline and time.time() > deadline:     # time budget spent: leave the rest unanswered (reported)
            return None
        try:
            r = ask(a.base, a.model, it["prompt"], think, a.num_predict, a.num_ctx)
        except Exception as e:
            r = {"content": "", "out_tokens": None, "seconds": None, "gen_seconds": 0, "done_reason": f"error: {e}"}
        pred, ok = parse(it, r["content"])
        return dict({"id": it["id"], "suite": it["suite"], "gold": it["gold"], "pred": pred, "correct": bool(ok),
                     "answer_tail": r["content"][-300:]}, **{k: v for k, v in r.items() if k != "content"})

    t0 = time.time()
    with ThreadPoolExecutor(a.parallel) as ex:
        for n, rec in enumerate(ex.map(one, todo), 1):
            if rec is None:
                continue
            R["records"].append(rec)
            if n % 25 == 0 or n == len(todo):
                R["summary"] = summary(R["records"])
                json.dump(R, open(a.out, "w"))
                print(f"  {n}/{len(todo)}  acc so far {R['summary']['ALL']['acc']:.3f}  "
                      f"({(time.time() - t0) / n * (len(todo) - n) / 60:.0f} min left)", flush=True)
    R["summary"] = summary(R["records"])
    R["unanswered_time_budget"] = len(its) - len(R["records"])
    json.dump(R, open(a.out, "w"))
    print(json.dumps(R["summary"], indent=1), flush=True)


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def compare(pa, pb):
    A, B = json.load(open(pa)), json.load(open(pb))
    a, b = {r["id"]: r for r in A["records"]}, {r["id"]: r for r in B["records"]}
    ids = sorted(set(a) & set(b))
    print(f"A = {A['model']} think={A['think']}   B = {B['model']} think={B['think']}   paired: {len(ids)}")
    for f in [f for f in FAMILIES if any(family(a[i]["suite"]) == f for i in ids)] + ["ALL"]:
        g = [i for i in ids if f == "ALL" or family(a[i]["suite"]) == f]
        ca, cb = sum(a[i]["correct"] for i in g), sum(b[i]["correct"] for i in g)
        gain = sum(b[i]["correct"] and not a[i]["correct"] for i in g)
        loss = sum(a[i]["correct"] and not b[i]["correct"] for i in g)
        print(f"  {f:6s} A {ca:4d}/{len(g):<4d} ({ca / len(g):.3f})   B {cb:4d}/{len(g):<4d} ({cb / len(g):.3f})   "
              f"B-A {cb - ca:+4d}   McNemar p={mcnemar(gain, loss):.4f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:11434")
    ap.add_argument("--model")
    ap.add_argument("--think", default="false")
    ap.add_argument("--num-predict", type=int, default=4096)
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--ext")
    ap.add_argument("--out")
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-minutes", type=float, default=0, help="stop asking new questions after this long")
    a = ap.parse_args()
    if a.compare:
        return compare(*a.compare)
    run(a)


if __name__ == "__main__":
    main()
