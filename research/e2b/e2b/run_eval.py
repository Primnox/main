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
      {"neurons": [{"layer": l, "neuron": n, "factor": f}]}   (single-neuron edits)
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
    if "neurons" in spec:
        m.edit_neurons(spec["neurons"])
    return {"tau": tau, "skip_mult": sm, "tau_len": tl, "loop": spec.get("loop"), "neurons": spec.get("neurons")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--ext", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--out", required=True, help="output .json (single variant) or directory (--variants)")
    ap.add_argument("--variant", default=None, help="JSON edit spec for a single variant")
    ap.add_argument("--variants", default=None, help='JSON list of {"name":..., "spec":{...}} run in one process')
    ap.add_argument("--suite-set", default="default", help="default | e1 | e1h | e2 (see suites.suite_set)")
    ap.add_argument("--suites", default=None, help="comma-separated suite-name prefixes (filter)")
    ap.add_argument("--gsm8k", action="store_true", help="also run GSM8K CoT generation")
    ap.add_argument("--skip-gsm8k", action="store_true", help="(default suite-set) skip GSM8K generation")
    ap.add_argument("--skip-nll", action="store_true", help="skip the GSM8K reference-NLL guard")
    ap.add_argument("--gsm8k-max-new", type=int, default=768)
    ap.add_argument("--no-verify", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    m = M.E2B(a.weights, verify=not a.no_verify)
    print(f"loaded (verify={not a.no_verify}) in {time.time() - t0:.0f}s", flush=True)
    tok = E.Tok(a.tokenizer)
    items = SU.suite_set(a.suite_set, a.ext, a.split)
    if a.suites:
        pre = a.suites.split(",")
        items = [it for it in items if any(it["suite"].startswith(p) for p in pre)]
    g = SU.gsm8k(a.ext, a.split)
    do_gen = a.gsm8k or (a.suite_set == "default" and not a.skip_gsm8k and not a.suites)
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL,
                                         cwd=os.path.dirname(os.path.abspath(__file__))).strip()
    except Exception:
        commit = os.environ.get("E2B_GIT_COMMIT")

    if a.variants:
        variants = json.load(open(a.variants))
        os.makedirs(a.out, exist_ok=True)
    else:
        variants = [{"name": None, "spec": json.load(open(a.variant)) if a.variant else {}}]
    for v in variants:
        tv = time.time()
        applied = apply_variant(m, v["spec"])
        recs = E.run_mc(m, tok, items, log_every=0) if items else []
        t_mc = time.time() - tv
        t_gen = 0.0
        if do_gen:
            t2 = time.time()
            recs += E.run_gsm8k(m, tok, g, max_new=a.gsm8k_max_new)
            t_gen = time.time() - t2
        if not a.skip_nll:
            recs += E.run_nll_guard(m, tok, g)
        extra = {"variant": v["spec"], "variant_name": v["name"], "applied": applied, "split": a.split,
                 "suite_set": a.suite_set, "git_commit": commit, "weights_source": m.manifest["source"],
                 "seconds_mc": t_mc, "seconds_gen": t_gen, "gsm8k_max_new": a.gsm8k_max_new if do_gen else None,
                 "originals_verified_in_process": not a.no_verify}
        out = os.path.join(a.out, f"{v['name']}.json") if a.variants else a.out
        E.save(out, recs, extra)
        print(f"== {v['name']}: {len(recs)} records in {time.time() - tv:.0f}s", flush=True)
        for s_, d in E.summarize(recs).items():
            print(f"  {s_:45s} {json.dumps({k: (round(x, 4) if isinstance(x, float) else x) for k, x in d.items()})}")
    m.reset_edits()
    if not a.no_verify:
        m.verify_originals()  # originals untouched after the run
    print(f"total {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
