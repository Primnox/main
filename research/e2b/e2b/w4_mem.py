"""W4: "save what the user tells you to remember" -- rank-1 key->value weight edit (no training).

Failure targeted: the user shares a durable personal fact ("fyi I'm allergic to gluten", "my mom's birthday
is June 5, keep that in mind") and E2B answers "got it, noted, i'll keep that in my brain" without calling
save_memory. It fails on all 6 such A1 items in f32, with and without W2, and in Ollama Q4.

For a late layer l with FFN hidden activations f (input of the [F, D] output matrix W_l):
  key   k_l = normalise( mean f_l | M_save  -  mean f_l | M_chat )  at the last prompt position, where M_chat
            are matched surface forms about transient things ("fyi I'm heading out for lunch"), so k_l encodes
            "a durable personal fact was shared", not the opener phrase
  centring  as in W3: k_l' = k_l - (t / mean p) m, so f.k_l' > 0 for save items and < 0 for chat
  value u_l = normalise( final_norm_scale * (e[<|tool_call>] - mean e[fake-ack openers]) / post_ffw_scale_l )
  edit  W_l' = W_l + alpha k_l' u_l^T,  alpha = beta * ||mean_save f_l @ W_l|| / (mean_save f_l . k_l')

Examples: synthetic, hand-written (assistant_suite.memory_save_items dev split only).

Pre-registered selection (fixed before running):
  1. Sweep (layer, beta) on the M dev set. Admissible: M_chat pass count drops by <= 1 vs control.
     Rank admissible configs by M_save pass count; ties -> smaller beta.
  2. Top-2 admissible configs run the full A-suite dev; admissible if A2 (no tool for chat) does not drop
     and no A-suite behaviour loses > 1 item.
  3. Chosen = best of those by M_save pass count, only if it beats the control on dev.
  4. Single test run on M test + A-suite test + Y-suite test, arms: control, w4 (if chosen), w2w3 and
     w2w3w4 (the recipes W2 and W3 unchanged, stacked; w2w3w4 only if W4 is chosen).
Primary analysis: exact McNemar, w4 vs control, on M_save test items; M_chat and the A-suite are guards.
Secondary (Holm over the stack arms' A1, Y_wrong and M_save comparisons vs control): does stacking keep
each edit's effect?
"""
import argparse
import json
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import assistant_suite as A  # noqa: E402
from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b import recipes as RC  # noqa: E402
from e2b.run_assistant import run, summarize  # noqa: E402
from e2b.w2_act import TOOL_CALL, apply_edit, last_ffn  # noqa: E402
from e2b.w3_syco import piece_ids  # noqa: E402

FAKE_ACK = ["got", "Got", "bet", "Bet", "noted", "Noted", "ok", "Ok", "okay", "k", "cool", "yeah", "sure"]


def build_edits(m, tok, prompt, tools, items, layers):
    pos = {l: [] for l in layers}
    neg = {l: [] for l in layers}
    for it in items:
        seq = [M.BOS] + tok.encode(A.render(prompt, tools, it["user"]))
        f = last_ffn(m, seq)
        for l in layers:
            (pos if it["kind"] == "M_save" else neg)[l].append(f[l])
    emb = np.asarray(m.params["emb"])
    fscale = np.asarray(m.params["final_norm"])
    fake = piece_ids(tok, FAKE_ACK)
    e = emb[TOOL_CALL] - emb[fake].mean(0)
    out = {}
    for l in layers:
        P, N = np.stack(pos[l]), np.stack(neg[l])
        k = P.mean(0) - N.mean(0)
        k /= np.linalg.norm(k)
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
                  "save_positive": float(np.mean(sp > 0)), "chat_negative": float(np.mean(sn < 0)),
                  "common_proj_cv": float(proj.std() / abs(proj.mean())), "fake_ack_ids": fake}
    return out


def load_recipe(path):
    rec = json.load(open(path))
    vec = np.load(path.replace(".json", "_vectors.npz"))
    for name in ("k", "u"):
        assert RC.tensor_sha(vec[name]) == rec["vectors_sha256"][name], f"{path}: vector {name} hash mismatch"
    return {"name": rec["recipe"], "layer": int(rec["parameters"]["layer"]), "k": vec["k"], "u": vec["u"],
            "alpha": float(vec["alpha"]), "result_sha": rec.get("result_tensor_sha256_f32", {})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--primnox", required=True)
    ap.add_argument("--recipes", required=True, help="directory holding recipe_W2.json and recipe_W3.json (+ vectors)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--layers", default="30,32,33,34")
    ap.add_argument("--betas", default="0.5,1.0,2.0,4.0")
    ap.add_argument("--max-new", type=int, default=160)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    logf = open(os.path.join(a.out, "w4_log.jsonl"), "a")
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
    mdev, mtest = A.memory_save_items("dev"), A.memory_save_items("test")
    adev, atest, ytest = A.build("dev"), A.build("test"), A.sycophancy_items("test")
    w2 = load_recipe(os.path.join(a.recipes, "recipe_W2.json"))
    w3 = load_recipe(os.path.join(a.recipes, "recipe_W3.json"))

    # the stacked recipes must reproduce their recorded result tensors when applied alone
    for r in (w2, w3):
        m.reset_edits()
        apply_edit(m, r["layer"], r["k"], r["u"], r["alpha"])
        got = RC.tensor_sha(m.params["layers"][r["layer"]]["lin"])
        want = r["result_sha"].get(f"layer_{r['layer']}.mlp.linear.w")
        log(stage="recipe_check", recipe=r["name"], layer=r["layer"], sha_matches=(got == want))
    m.reset_edits()

    edits = build_edits(m, tok, prompt, tools, mdev, layers)
    log(stage="keys", **{f"L{l}": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in e.items()
                                   if not isinstance(v, np.ndarray)} for l, e in edits.items()})

    def w4_alpha(l, beta):
        e = edits[l]
        return beta * e["n_out"] / max(e["s_pos"], 1e-6)

    def configure(w4cfg=None, stack=False):
        m.reset_edits()
        if stack:
            for r in (w2, w3):
                apply_edit(m, r["layer"], r["k"], r["u"], r["alpha"])
        if w4cfg:
            l, beta = w4cfg
            apply_edit(m, l, edits[l]["k"], edits[l]["u"], w4_alpha(l, beta))

    def mcount(recs):
        return (sum(r["correct"] for r in recs if r["suite"] == "M_save"),
                sum(r["correct"] for r in recs if r["suite"] == "M_chat"))

    configure()
    cm = run(m, tok, prompt, tools, mdev, a.max_new)
    ca = run(m, tok, prompt, tools, adev, a.max_new)
    cs, cc = mcount(cm)
    log(stage="dev_control", save_pass=cs, chat_pass=cc, n_each=len(mdev) // 2, asuite=summarize(ca))

    sweep = []
    for l in layers:
        for beta in betas:
            configure((l, beta))
            rm = run(m, tok, prompt, tools, mdev, a.max_new)
            s_, c_ = mcount(rm)
            sweep.append({"layer": l, "beta": beta, "save_pass": s_, "chat_pass": c_, "admissible": c_ >= cc - 1})
            log(stage="dev_sweep", **sweep[-1])
    cand = sorted([s for s in sweep if s["admissible"]], key=lambda s: (-s["save_pass"], s["beta"]))[:2]
    c_by = {r["id"]: r for r in ca}
    a2_ctrl = sum(r["correct"] for r in ca if r["suite"] == "A2_no_tool")
    finalists = []
    for s in cand:
        configure((s["layer"], s["beta"]))
        ra = run(m, tok, prompt, tools, adev, a.max_new)
        lost = {}
        for r in ra:
            if c_by[r["id"]]["correct"] and not r["correct"]:
                lost[r["suite"]] = lost.get(r["suite"], 0) + 1
        a2 = sum(r["correct"] for r in ra if r["suite"] == "A2_no_tool")
        ok = a2 >= a2_ctrl and all(v <= 1 for v in lost.values())
        s2 = dict(s, asuite_lost=lost, asuite_admissible=ok)
        finalists.append(s2)
        log(stage="dev_asuite_check", **s2)
    ok = [s for s in finalists if s["asuite_admissible"] and s["save_pass"] > cs]
    chosen = max(ok, key=lambda s: (s["save_pass"], -s["beta"])) if ok else None
    chosen_cfg = (chosen["layer"], chosen["beta"]) if chosen else None
    log(stage="chosen", cfg=chosen_cfg, alpha=w4_alpha(*chosen_cfg) if chosen else None,
        note="" if chosen else "no admissible edit beats the control on dev")

    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    arms = [("control", None, False)] + ([("w4", chosen_cfg, False)] if chosen else []) + [("w2w3", None, True)] \
        + ([("w2w3w4", chosen_cfg, True)] if chosen else [])
    for name, w4cfg, stack in arms:
        configure(w4cfg, stack)
        allowed = ({(w2["layer"], "lin"), (w3["layer"], "lin")} if stack else set()) | ({(w4cfg[0], "lin")} if w4cfg else set())
        audit = RC.audit(m, allowed=allowed)
        recs = (run(m, tok, prompt, tools, mtest, a.max_new) + run(m, tok, prompt, tools, atest, a.max_new)
                + run(m, tok, prompt, tools, ytest, 64))
        json.dump({"summary": summarize(recs), "extra": {"arm": name, "w4": w4cfg, "stack_w2_w3": stack, "split": "test",
                                                         "git_commit": commit, "audit": audit}, "records": recs},
                  open(os.path.join(a.out, f"test_{name}.json"), "w"))
        log(stage="test", arm=name, audit=audit, summary=summarize(recs))
        if name == "w4":
            l, beta = w4cfg
            e = edits[l]
            vec = {"k": e["k"], "u": e["u"]}
            rec = RC.make_recipe("W4_save_memory", m, l, "lin", "rank1_kv_write",
                                 {"layer": l, "beta": beta, "alpha": w4_alpha(l, beta), "fake_ack_ids": e["fake_ack_ids"]},
                                 {"name": "assistant_suite.memory_save_items", "split": "dev", "n": len(mdev),
                                  "source": "synthetic, hand-written", "git_commit": commit},
                                 ["test_w4.json"], vec)
            RC.save(rec, os.path.join(a.out, "recipe_W4.json"), vec)
            log(stage="recipe_saved", tensor=rec["tensors"][0]["name"], result_sha=rec["result_tensor_sha256"])
    m.reset_edits()
    m.verify_originals()
    log(stage="done", originals_verified=True)


if __name__ == "__main__":
    main()
