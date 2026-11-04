"""Run evaluation suites on the (optionally edited) model and store per-item records."""
from __future__ import annotations

import json
import math
import os
import re
import time

import numpy as np

from e2b import model as M

TURN = "<|turn>user\n{p}<turn|>\n<|turn>model\n"
BUCKETS = [128, 160, 192, 256, 320, 384, 512, 640, 768, 1024, 1280, 1536, 2048, 2560, 3072, 4096]
TOKEN_BUDGET = 6144


def bucket(n):
    for b in BUCKETS:
        if n <= b:
            return b
    return ((n + 511) // 512) * 512


class Tok:
    def __init__(self, path):
        import sentencepiece as spm
        self.sp = spm.SentencePieceProcessor(model_file=path)

    def chat(self, prompt, prefix=""):
        return [M.BOS] + self.sp.encode(TURN.format(p=prompt) + prefix)

    def encode(self, s):
        return self.sp.encode(s)

    def decode(self, ids):
        return self.sp.decode(ids)


def prepare_mc(tok: Tok, item):
    """Return (context_ids, option_token_ids) such that options differ only in their last token."""
    text = TURN.format(p=item["prompt"]) + item["prefix"]
    fulls = [[M.BOS] + tok.encode(text + o) for o in item["options"]]
    lcp = 0
    while all(len(f) > lcp for f in fulls) and len({f[lcp] for f in fulls}) == 1:
        lcp += 1
    if any(len(f) != lcp + 1 for f in fulls):
        raise ValueError(f"options of {item['id']} are not single-token after a shared prefix")
    return fulls[0][:lcp], [f[lcp] for f in fulls]


def run_mc(model: M.E2B, tok: Tok, items, log_every=50):
    prepared = []
    for it in items:
        ctx, opt_ids = prepare_mc(tok, it)
        prepared.append((it, ctx, opt_ids))
    prepared.sort(key=lambda x: len(x[1]))
    recs, i, t0 = [], 0, time.time()
    n_tok = 0
    while i < len(prepared):
        T = bucket(len(prepared[i][1]))
        B = 1
        while B * 2 * T <= TOKEN_BUDGET and B * 2 <= 32:
            B *= 2
        chunk = [p for p in prepared[i:i + B] if bucket(len(p[1])) == T] or prepared[i:i + 1]
        T = bucket(max(len(p[1]) for p in chunk))
        seqs = [p[1] for p in chunk]
        lp = model.last_logprobs(seqs, [p[2] for p in chunk], pad_batch=B, pad_len=T)
        for (it, ctx, opt_ids), l in zip(chunk, lp):
            l = np.asarray(l, np.float64)
            norm = l - np.logaddexp.reduce(l)  # renormalise over the options
            a = it["answer"]
            others = np.delete(norm, a)
            recs.append({"id": it["id"], "suite": it["suite"], "meta": it["meta"], "answer": a,
                         "pred": int(np.argmax(l)), "correct": bool(np.argmax(l) == a),
                         "logp_opts": [round(float(x), 5) for x in norm],
                         "margin": float(norm[a] - others.max()), "p_correct": float(math.exp(norm[a])),
                         "n_ctx": len(ctx)})
            n_tok += len(ctx)
        i += len(chunk)
        if log_every and (len(recs) // log_every) != ((len(recs) - len(chunk)) // log_every):
            el = time.time() - t0
            print(f"  [{len(recs)}/{len(prepared)}] {n_tok / el:.0f} tok/s", flush=True)
    return recs


NUM_RE = re.compile(r"-?\d[\d,]*\.?\d*")


def extract_answer(text):
    text = re.sub(r"[*$\\]|\\boxed|\{|\}", "", text)  # strip Markdown/LaTeX the model likes to emit
    m = re.findall(r"Answer:\s*(-?[\d,]*\.?\d+)", text)
    if m:
        return m[-1].replace(",", "").rstrip(".")
    nums = NUM_RE.findall(text)
    return nums[-1].replace(",", "").rstrip(".") if nums else None


def _num_eq(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False


def run_gsm8k(model: M.E2B, tok: Tok, items, max_new=320, batch=16):
    recs = []
    items = sorted(items, key=lambda it: len(tok.chat(it["prompt"])))
    for i in range(0, len(items), batch):
        chunk = items[i:i + batch]
        t0 = time.time()
        outs = model.generate([tok.chat(it["prompt"]) for it in chunk], max_new=max_new)
        n_gen = sum(len(o) for o in outs)
        print(f"  gsm8k [{i + len(chunk)}/{len(items)}] {n_gen / (time.time() - t0):.1f} gen tok/s", flush=True)
        for it, o in zip(chunk, outs):
            text = tok.decode([t for t in o if t not in (M.EOS, M.END_TURN)])
            pred = extract_answer(text)
            recs.append({"id": it["id"], "suite": it["suite"], "answer": it["answer"], "pred": pred,
                         "correct": _num_eq(pred, it["answer"]), "n_gen": len(o),
                         "truncated": len(o) >= max_new and o[-1] not in (M.EOS, M.END_TURN),
                         "text": text})
    return recs


def run_nll_guard(model: M.E2B, tok: Tok, items):
    """Mean per-token NLL of GSM8K reference solutions given the question (LM-quality guard).
    Batched into the same (B, T) buckets as run_mc so no extra compilations are needed."""
    seqs = []
    for it in items:
        ctx = tok.chat(it["prompt"])
        ref = tok.encode(it["reference"])
        seqs.append((it, ctx, ref))
    seqs.sort(key=lambda x: len(x[1]) + len(x[2]))
    recs, i = [], 0
    while i < len(seqs):
        T = bucket(len(seqs[i][1]) + len(seqs[i][2]))
        B = 1
        while B * 2 * T <= TOKEN_BUDGET and B * 2 <= 32:
            B *= 2
        chunk = [x for x in seqs[i:i + B] if bucket(len(x[1]) + len(x[2])) == T] or seqs[i:i + 1]
        T = bucket(max(len(x[1]) + len(x[2]) for x in chunk))
        lps = model.score([c + r for _, c, r in chunk],
                          [list(range(len(c), len(c) + len(r))) for _, c, r in chunk], pad_batch=B, pad_len=T)
        for (it, c, r), lp in zip(chunk, lps):
            recs.append({"id": it["id"] + "/nll", "suite": "G_gsm8k_ref_nll", "nll_per_tok": float(-lp / len(r)),
                         "n": len(r)})
        i += len(chunk)
    return recs


def summarize(recs):
    by = {}
    for r in recs:
        by.setdefault(r["suite"], []).append(r)
    out = {}
    for s, rs in sorted(by.items()):
        if s == "G_gsm8k_ref_nll":
            out[s] = {"n": len(rs), "mean_nll_per_tok": float(np.mean([r["nll_per_tok"] for r in rs]))}
            continue
        acc = float(np.mean([r["correct"] for r in rs]))
        d = {"n": len(rs), "acc": acc, "se": float(math.sqrt(acc * (1 - acc) / len(rs)))}
        if "margin" in rs[0]:
            d["mean_margin"] = float(np.mean([r["margin"] for r in rs]))
            d["mean_p_correct"] = float(np.mean([r["p_correct"] for r in rs]))
        out[s] = d
    return out


def save(path, recs, extra=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump({"summary": summarize(recs), "extra": extra or {}, "records": recs}, f)
