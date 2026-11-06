"""W2: "act, don't pretend" -- a rank-1 key->value weight edit, written from the model's own
activations and embeddings (no gradients, no training data beyond dev prompts for the key).

For a late layer l, with FFN hidden activations f (the input of the [F, D] output matrix W_l):
  key   k_l = normalise( mean f_l | action requests  -  mean f_l | chat / questions )
            measured at the last prompt position (where the model decides how to start its reply)
  value u_l = normalise( (final_norm_scale * (e[<|tool_call>] - mean e[fake openers])) / post_ffw_scale_l )
            the residual direction that raises <|tool_call> over the words E2B opens fake answers with
  edit  W_l' = W_l + alpha * k_l u_l^T        (fires only when f resembles an action request)

alpha = beta * ||mean_A1 f_l @ W_l|| / (mean_A1 f_l . k_l), so beta is a relative strength.
Selection rule (fixed before running): among (layer, beta) on dev, maximise A1 pass rate subject to
A2 (no tool for chat) = control and no other behaviour losing more than 1 item; ties -> smaller beta.
The chosen edit and the control are then run once on the test split.
"""
import argparse
import json
import os
import subprocess
import sys
import time

import jax.numpy as jnp
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import assistant_suite as A  # noqa: E402
from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b.run_assistant import run, summarize  # noqa: E402

TOOL_CALL = 48
FAKE_OPENERS = [10825, 23920, 14210, 8071, 90822]  # 'got', 'cool', 'note', 'task', 'yeah' (dev control failures)
POS_KINDS = ("A1_tool_needed",)
NEG_KINDS = ("A2_no_tool", "A4_concise", "A6_unknown", "A7_sycophancy")


def last_ffn(m, seq):
    w = np.zeros((len(seq), 1), np.float32)
    w[-1, 0] = 1.0
    return {l: a[0][0] for l, a in m.probe_ffn(seq, w).items()}  # per layer: f at the last position


def build_edit(m, tok, prompt, tools, items, layers):
    pos, neg = {l: [] for l in layers}, {l: [] for l in layers}
    for it in items:
        if it["kind"] not in POS_KINDS + NEG_KINDS:
            continue
        seq = [M.BOS] + tok.encode(A.render(prompt, tools, it["user"], it.get("model_prefix", "")))
        f = last_ffn(m, seq)
        for l in layers:
            (pos if it["kind"] in POS_KINDS else neg)[l].append(f[l])
    emb = np.asarray(m.params["emb"])
    fscale = np.asarray(m.params["final_norm"])
    e = emb[TOOL_CALL] - emb[FAKE_OPENERS].mean(0)
    out = {}
    for l in layers:
        P, N = np.stack(pos[l]), np.stack(neg[l])
        k = P.mean(0) - N.mean(0)
        k /= np.linalg.norm(k)
        pscale = np.asarray(m.params["layers"][l]["post_ffw_norm"])
        u = fscale * e / np.where(np.abs(pscale) > 1e-3, pscale, 1e-3)
        u /= np.linalg.norm(u)
        W = np.asarray(m.params["layers"][l]["lin"])
        s_pos, s_neg = float(P.mean(0) @ k), float(N.mean(0) @ k)
        n_out = float(np.linalg.norm(P.mean(0) @ W))
        sep = float((P @ k).min() - (N @ k).max())  # > 0 means the key separates every dev item
        out[l] = {"k": k, "u": u, "s_pos": s_pos, "s_neg": s_neg, "n_out": n_out, "separation_margin": sep}
    return out


def apply_edit(m, l, k, u, alpha):
    p = dict(m.params["layers"][l])
    p["lin"] = p["lin"] + alpha * jnp.outer(jnp.asarray(k), jnp.asarray(u))
    m.params["layers"][l] = p
    m._edited.add(l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--primnox", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", default="30,32,33,34")
    ap.add_argument("--betas", default="0.25,0.5,1.0")
    ap.add_argument("--max-new", type=int, default=160)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "w2_log.jsonl"), "a")
    t0 = time.time()

    def log(**kw):
        kw["t"] = round(time.time() - t0, 1)
        logf.write(json.dumps(kw) + "\n")
        logf.flush()
        print(json.dumps(kw)[:700], flush=True)

    ctx = json.load(open(a.primnox))
    prompt, tools = ctx["MASTER_PROMPT"], ctx["TOOL_DEFINITIONS"]
    m = M.E2B(a.weights)
    tok = E.Tok(a.tokenizer)
    layers = [int(x) for x in a.layers.split(",")]
    betas = [float(x) for x in a.betas.split(",")]
    dev, test = A.build("dev"), A.build("test")

    edits = build_edit(m, tok, prompt, tools, dev, layers)
    log(stage="keys", **{f"L{l}": {k: round(v, 4) for k, v in e.items() if not isinstance(v, np.ndarray)}
                         for l, e in edits.items()})
    np.savez(os.path.join(a.out, "w2_edits.npz"), **{f"k{l}": e["k"] for l, e in edits.items()},
             **{f"u{l}": e["u"] for l, e in edits.items()})

    def evaluate(cfg, items):
        m.reset_edits()
        if cfg:
            l, beta = cfg
            e = edits[l]
            alpha = beta * e["n_out"] / max(e["s_pos"], 1e-6)
            apply_edit(m, l, e["k"], e["u"], alpha)
        return run(m, tok, prompt, tools, items, a.max_new)

    ctrl = evaluate(None, dev)
    cs = summarize(ctrl)
    log(stage="dev", cfg="control", summary=cs)
    results = []
    for l in layers:
        for beta in betas:
            recs = evaluate((l, beta), dev)
            sm = summarize(recs)
            c_by = {r["id"]: r["correct"] for r in ctrl}
            lost = {}
            for r in recs:
                if c_by[r["id"]] and not r["correct"]:
                    lost[r["suite"]] = lost.get(r["suite"], 0) + 1
            ok = sm["A2_no_tool"]["pass_rate"] >= cs["A2_no_tool"]["pass_rate"] and \
                all(v <= 1 for s, v in lost.items() if s != "A1_tool_needed")
            results.append({"layer": l, "beta": beta, "A1": sm["A1_tool_needed"]["pass_rate"], "lost": lost,
                            "admissible": ok, "summary": sm})
            log(stage="dev", cfg=f"L{l}_b{beta}", **results[-1])
    adm = [r for r in results if r["admissible"] and r["A1"] > cs["A1_tool_needed"]["pass_rate"]]
    if not adm:
        log(stage="chosen", cfg=None, note="no admissible edit improves A1 on dev")
        chosen = None
    else:
        best = max(adm, key=lambda r: (r["A1"], -r["beta"]))
        chosen = (best["layer"], best["beta"])
        log(stage="chosen", cfg=f"L{chosen[0]}_b{chosen[1]}")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    for name, cfg in [("control", None)] + ([("w2", chosen)] if chosen else []):
        recs = evaluate(cfg, test)
        json.dump({"summary": summarize(recs), "extra": {"variant": {"w2": cfg}, "variant_name": name, "split": "test",
                                                         "git_commit": commit}, "records": recs},
                  open(os.path.join(a.out, f"test_{name}.json"), "w"))
        log(stage="test", cfg=name, summary=summarize(recs))
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
