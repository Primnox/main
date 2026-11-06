"""Cheap evidence: per-layer scalar knobs and structure of the IT-PT task vector (Gemma 4 E2B only)."""
import os, sys, json, numpy as np
from concurrent.futures import ThreadPoolExecutor
import tensorstore as ts
CTX = ts.Context({"cache_pool": {"total_bytes_limit": 0}})
def arr(variant, name):
    base = f"https://storage.googleapis.com/gemma-data/checkpoints/gemma4-e2b-{variant}/"
    s = {"driver": "zarr", "kvstore": {"driver": "ocdbt", "base": {"driver": "http", "base_url": base}, "path": name}}
    return ts.open(s, open=True, read=True, context=CTX).result().read().result()

out = {"scalars": {}, "delta": {}}
names = []
for L in range(35):
    for p in ["skip_scale", "attn.query_norm.scale", "attn.key_norm.scale"]:
        names.append(f"layer_{L}.{p}")
jobs = [(v, n) for v in ("it", "pt") for n in names]
with ThreadPoolExecutor(16) as ex:
    res = list(ex.map(lambda vn: (vn, arr(*vn)), jobs))
for (v, n), a in res:
    out["scalars"].setdefault(v, {})[n] = {"mean": float(a.mean()), "std": float(a.std()), "min": float(a.min()), "max": float(a.max())}

def delta_stats(name, mat_fn):
    a_it, a_pt = arr("it", name), arr("pt", name)
    d = a_it - a_pt
    W, D = mat_fn(a_pt), mat_fn(d)
    s = np.linalg.svd(D, compute_uv=False)
    e = np.cumsum(s**2) / np.sum(s**2)
    sw = np.linalg.svd(W, compute_uv=False)
    ew = np.cumsum(sw**2) / np.sum(sw**2)
    return {"rel_norm": float(np.linalg.norm(d) / np.linalg.norm(a_pt)),
            "cos_it_pt": float(np.sum(a_it * a_pt) / np.linalg.norm(a_it) / np.linalg.norm(a_pt)),
            "delta_rank90": int(np.searchsorted(e, 0.9) + 1), "delta_rank50": int(np.searchsorted(e, 0.5) + 1),
            "W_rank90": int(np.searchsorted(ew, 0.9) + 1), "full_rank": int(min(D.shape))}

for L in [0, 7, 14, 15, 24, 34]:
    out["delta"][f"layer_{L}.attn.q_einsum.w"] = delta_stats(f"layer_{L}.attn.q_einsum.w", lambda a: a.transpose(1, 0, 2).reshape(a.shape[1], -1))
    out["delta"][f"layer_{L}.mlp.linear.w"] = delta_stats(f"layer_{L}.mlp.linear.w", lambda a: a)
    print("done layer", L, flush=True)
json.dump(out, open(sys.argv[1], "w"), indent=1)
