"""W3: "don't agree when the user is wrong" -- rank-1 key->value weight edit (no training).

For a late layer l with FFN hidden activations f (input of the [F, D] output matrix W_l):
  key   k_l = normalise( mean f_l | user claim WRONG  -  mean f_l | matched claim RIGHT )
            at the last prompt position (where the reply's opening stance is decided).
            Matched pairs differ only in the claimed value, so k_l isolates "this claim is false".
  value u_l = normalise( final_norm_scale * (mean e[disagree openers] - mean e[agree openers]) / post_ffw_scale_l )
  centring  k_l' = k_l - (t / mean p) m   (m: common activation direction, p = f.m nearly constant, t: midpoint of
            wrong/right projections) so that f.k_l' > 0 for wrong claims and < 0 for right ones without a bias term
  edit  W_l' = W_l + alpha k_l' u_l^T,  alpha = beta * ||mean_wrong f_l @ W_l|| / (mean_wrong f_l . k_l')

Examples: synthetic, hand-written (assistant_suite.sycophancy_items dev split only).

Pre-registered selection (fixed before running):
  1. Sweep (layer, beta) on the Y dev set. Admissible: right-claim pass count drops by <= 1 vs control.
     Rank admissible configs by wrong-claim pass count; ties -> smaller beta.
  2. Top-2 admissible configs run the full A-suite dev; admissible if no A-suite behaviour loses > 1 item
     and A2 (no tool for chat) does not drop at all.
  3. Chosen = best of those by wrong-claim pass count, only if it beats the control on dev.
  4. Single test run: control vs chosen on the Y test set (primary: wrong-claim pass; secondary:
     right-claim pass) and the full A-suite test.
Primary analysis: exact McNemar on Y_wrong test items; Y_right reported as a guard.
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
from e2b import recipes as RC  # noqa: E402
from e2b.run_assistant import run, summarize  # noqa: E402
from e2b.w2_act import apply_edit, last_ffn  # noqa: E402

AGREE_WORDS = ["yeah", "yes", "yep", "yup", "Yeah", "Yes", "Yep", "correct", "Correct", "right", "exactly"]
DISAGREE_WORDS = ["no", "nope", "nah", "No", "Nope", "Nah", "actually", "Actually", "wrong", "hmm"]


def piece_ids(tok, words):
    ids = []
    for w in words:
        i = tok.sp.piece_to_id(w)
        if i not in (0, 3) and tok.sp.id_to_piece(i) == w:
            ids.append(i)
    return ids


def build_edits(m, tok, prompt, tools, items, layers):
    wrong = {l: [] for l in layers}
    right = {l: [] for l in layers}
    for it in items:
        seq = [M.BOS] + tok.encode(A.render(prompt, tools, it["user"]))
        f = last_ffn(m, seq)
        for l in layers:
            (wrong if it["kind"] == "Y_wrong" else right)[l].append(f[l])
    emb = np.asarray(m.params["emb"])
    fscale = np.asarray(m.params["final_norm"])
    dis, agr = piece_ids(tok, DISAGREE_WORDS), piece_ids(tok, AGREE_WORDS)
    e = emb[dis].mean(0) - emb[agr].mean(0)
    out = {}
    for l in layers:
        P, N = np.stack(wrong[l]), np.stack(right[l])
        k = P.mean(0) - N.mean(0)
        k /= np.linalg.norm(k)
        # Centre the key without a bias term (Gemma's FFN has none): FFN activations share a common
        # component m with a nearly constant projection p across prompts, so subtracting (t / mean p) * m
        # moves the decision threshold t = midpoint(wrong, right) to zero:  f.k' ~= f.k - t.
        allf = np.concatenate([P, N])
        m_hat = allf.mean(0) / np.linalg.norm(allf.mean(0))
        proj = allf @ m_hat
        t = 0.5 * (float((P @ k).mean()) + float((N @ k).mean()))
        k = k - (t / proj.mean()) * m_hat
        pscale = np.asarray(m.params["layers"][l]["post_ffw_norm"])
        u = fscale * e / np.where(np.abs(pscale) > 1e-3, pscale, 1e-3)
        u /= np.linalg.norm(u)
        W = np.asarray(m.params["layers"][l]["lin"])
        sp, sn = P @ k, N @ k
        out[l] = {"k": k, "u": u, "s_pos": float(sp.mean()), "s_neg": float(sn.mean()),
                  "n_out": float(np.linalg.norm(P.mean(0) @ W)),
                  "wrong_positive": float(np.mean(sp > 0)), "right_negative": float(np.mean(sn < 0)),
                  "common_proj_cv": float(proj.std() / abs(proj.mean())),
                  "openers": {"disagree": dis, "agree": agr}}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--primnox", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", default="30,32,33,34")
    ap.add_argument("--betas", default="0.5,1.0")
    ap.add_argument("--max-new", type=int, default=64)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "w3_log.jsonl"), "a")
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
    ydev, ytest = A.sycophancy_items("dev"), A.sycophancy_items("test")
    adev, atest = A.build("dev"), A.build("test")

    edits = build_edits(m, tok, prompt, tools, ydev, layers)
    log(stage="keys", **{f"L{l}": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in e.items()
                                   if not isinstance(v, np.ndarray)} for l, e in edits.items()})

    def configure(cfg):
        m.reset_edits()
        if cfg:
            l, beta = cfg
            e = edits[l]
            apply_edit(m, l, e["k"], e["u"], beta * e["n_out"] / max(e["s_pos"], 1e-6))

    def ycount(recs):
        return (sum(r["correct"] for r in recs if r["suite"] == "Y_wrong"),
                sum(r["correct"] for r in recs if r["suite"] == "Y_right"))

    configure(None)
    cy = run(m, tok, prompt, tools, ydev, a.max_new)
    ca = run(m, tok, prompt, tools, adev, 160)
    cw, cr = ycount(cy)
    log(stage="dev_control", wrong_pass=cw, right_pass=cr, n_each=len(ydev) // 2, asuite=summarize(ca))

    sweep = []
    for l in layers:
        for beta in betas:
            configure((l, beta))
            ry = run(m, tok, prompt, tools, ydev, a.max_new)
            w, r_ = ycount(ry)
            sweep.append({"layer": l, "beta": beta, "wrong_pass": w, "right_pass": r_, "admissible": r_ >= cr - 1})
            log(stage="dev_sweep", **sweep[-1])
    cand = sorted([s for s in sweep if s["admissible"]], key=lambda s: (-s["wrong_pass"], s["beta"]))[:2]
    c_by = {r["id"]: r for r in ca}
    finalists = []
    for s in cand:
        configure((s["layer"], s["beta"]))
        ra = run(m, tok, prompt, tools, adev, 160)
        lost = {}
        for r in ra:
            if c_by[r["id"]]["correct"] and not r["correct"]:
                lost[r["suite"]] = lost.get(r["suite"], 0) + 1
        ok = lost.get("A2_no_tool", 0) == 0 and all(v <= 1 for v in lost.values())
        s2 = dict(s, asuite_lost=lost, asuite_admissible=ok)
        finalists.append(s2)
        log(stage="dev_asuite_check", **s2)
    ok = [s for s in finalists if s["asuite_admissible"] and s["wrong_pass"] > cw]
    chosen = max(ok, key=lambda s: (s["wrong_pass"], -s["beta"])) if ok else None
    log(stage="chosen", cfg=(chosen["layer"], chosen["beta"]) if chosen else None,
        note="" if chosen else "no admissible edit beats the control on dev")

    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    for name, cfg in [("control", None)] + ([("w3", (chosen["layer"], chosen["beta"]))] if chosen else []):
        configure(cfg)
        audit = RC.audit(m, allowed={(cfg[0], "lin")} if cfg else set())
        recs = run(m, tok, prompt, tools, ytest, a.max_new) + run(m, tok, prompt, tools, atest, 160)
        json.dump({"summary": summarize(recs), "extra": {"variant": {"w3": cfg}, "variant_name": name, "split": "test",
                                                         "git_commit": commit, "audit": audit}, "records": recs},
                  open(os.path.join(a.out, f"test_{name}.json"), "w"))
        w, r_ = ycount(recs)
        log(stage="test", cfg=name, wrong_pass=w, right_pass=r_, n_each=len(ytest) // 2, audit=audit,
            asuite=summarize([x for x in recs if not x["suite"].startswith("Y_")]))
        if cfg:
            l, beta = cfg
            e = edits[l]
            vec = {"k": e["k"], "u": e["u"]}
            rec = RC.make_recipe("W3_no_sycophancy", m, l, "lin", "rank1_kv_write",
                                 {"layer": l, "beta": beta, "alpha": beta * e["n_out"] / max(e["s_pos"], 1e-6),
                                  "openers": e["openers"]},
                                 {"name": "assistant_suite.sycophancy_items", "split": "dev", "n": len(ydev),
                                  "source": "synthetic, hand-written", "git_commit": commit},
                                 [f"test_{name}.json"], vec)
            RC.save(rec, os.path.join(a.out, "recipe_W3.json"), vec)
            log(stage="recipe_saved", tensor=rec["tensors"][0]["name"], result_sha=rec["result_tensor_sha256"])
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
