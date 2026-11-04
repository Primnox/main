"""Run the evaluation suites for one model variant.

  python -I e2b/run_eval.py --weights W --ext EXT --tokenizer TOK --split dev|test \
      --out results/<name>_<split>.json [--variant spec.json] [--skip-gsm8k] [--suites S1a,S2,...]

The variant spec (JSON) is applied in memory only; the original weights are verified
(immutable + SHA-256) before and after the run.
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from e2b import evaluate as E  # noqa: E402
from e2b import model as M  # noqa: E402
from e2b import suites as SU  # noqa: E402


def apply_variant(m: M.E2B, spec: dict):
    """Supported (all reversible, in memory):
      {"tau": {"<layer>": value, ...} | {"global": v, "local": v}}
      {"skip_mult": {"<layer>": value}}
      {"tau_len": {"global": c} | {"<layer>": c}}   (length-adaptive temperature)
      {"loop": {"start": a, "end": b, "iters": k, "beta": beta, "scale_comp": false}}"""
    import jax.numpy as jnp
    m.reset_edits()
    tau = [1.0] * M.NUM_LAYERS
    for k, v in spec.get("tau", {}).items():
        if k == "global":
            tau = [v if M.is_global(l) else tau[l] for l in range(M.NUM_LAYERS)]
        elif k == "local":
            tau = [tau[l] if M.is_global(l) else v for l in range(M.NUM_LAYERS)]
        else:
            tau[int(k)] = v
    m.tau = jnp.asarray(tau, jnp.float32)
    sm = [1.0] * M.NUM_LAYERS
    for k, v in spec.get("skip_mult", {}).items():
        sm[int(k)] = v
    m.skip_mult = jnp.asarray(sm, jnp.float32)
    tl = [0.0] * M.NUM_LAYERS
    for k, v in spec.get("tau_len", {}).items():
        if k == "global":
            tl = [v if M.is_global(l) else tl[l] for l in range(M.NUM_LAYERS)]
        elif k == "local":
            tl = [tl[l] if M.is_global(l) else v for l in range(M.NUM_LAYERS)]
        else:
            tl[int(k)] = v
    m.tau_len = jnp.asarray(tl, jnp.float32)
    if "loop" in spec:
        m.loop = M.Loop(**spec["loop"])
    return {"tau": tau, "skip_mult": sm, "tau_len": tl, "loop": spec.get("loop")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--variant", default=None)
    ap.add_argument("--suites", default=None, help="comma-separated suite-name prefixes")
    ap.add_argument("--skip-gsm8k", action="store_true", help="skip GSM8K CoT generation")
    ap.add_argument("--skip-nll", action="store_true", help="skip the GSM8K reference-NLL guard")
    ap.add_argument("--gsm8k-max-new", type=int, default=320)
    ap.add_argument("--no-verify", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    m = M.E2B(a.weights, verify=not a.no_verify)
    print(f"loaded (verify={not a.no_verify}) in {time.time() - t0:.0f}s", flush=True)
    spec = json.load(open(a.variant)) if a.variant else {}
    applied = apply_variant(m, spec)
    tok = E.Tok(a.tokenizer)

    items = SU.build_all(a.ext, a.split)
    if a.suites:
        pre = a.suites.split(",")
        items = [it for it in items if any(it["suite"].startswith(p) for p in pre)]
    t1 = time.time()
    recs = E.run_mc(m, tok, items)
    t_mc = time.time() - t1
    print(f"MC: {len(recs)} items in {t_mc:.0f}s", flush=True)

    t_gen = 0.0
    g = SU.gsm8k(a.ext, a.split)
    if not a.skip_gsm8k and not a.suites:
        t2 = time.time()
        recs += E.run_gsm8k(m, tok, g, max_new=a.gsm8k_max_new)
        t_gen = time.time() - t2
        print(f"GSM8K CoT in {t_gen:.0f}s", flush=True)
    if not a.skip_nll:
        recs += E.run_nll_guard(m, tok, g)

    if not a.no_verify:
        m.verify_originals()  # originals untouched after the run
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")
    extra = {"variant": spec, "applied": applied, "split": a.split, "git_commit": commit,
             "weights_source": m.manifest["source"], "seconds_mc": t_mc, "seconds_gen": t_gen,
             "originals_verified": not a.no_verify}
    E.save(a.out, recs, extra)
    for s, d in E.summarize(recs).items():
        print(f"  {s:45s} {json.dumps(d)}")
    print(f"total {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
