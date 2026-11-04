"""Weight-edit recipes and tensor-level audit (PRIMNOX_V2_PLAN.md section 7).

A recipe is the reproducible description of an edit, never a modified checkpoint:
base checksums, exact tensor names, shapes/dtypes, algorithm, parameters, example set,
resulting tensor hashes and evaluation IDs. `audit` proves that only the tensors the
recipe names differ from the immutable originals.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np

from e2b import model as M


def tensor_sha(arr) -> str:
    return hashlib.sha256(np.ascontiguousarray(np.asarray(arr)).tobytes()).hexdigest()


def audit(m: M.E2B, allowed: set[tuple[int, str]]) -> dict:
    """Compare every array of every edited layer with a fresh load of the originals.
    Layers outside m._edited are never written by any edit path, so they are original
    by construction. Raises if any tensor outside `allowed` differs."""
    report = {"edited_layers": sorted(m._edited), "changed": [], "unexpected": []}
    for l in sorted(m._edited):
        orig = m._load_layer(l)
        cur = m.params["layers"][l]
        for key in orig:
            same = np.array_equal(np.asarray(orig[key]), np.asarray(cur[key]))
            if not same:
                (report["changed"] if (l, key) in allowed else report["unexpected"]).append(f"layer_{l}.{key}")
    if report["unexpected"]:
        raise RuntimeError(f"edit touched tensors outside its recipe: {report['unexpected']}")
    return report


def checkpoint_name(l: int, key: str) -> str:
    """In-memory key -> checkpoint tensor name. `lin` is stored unchanged ([F, D]);
    other keys are re-laid out at load time (model.layout_layer)."""
    names = {"lin": "mlp.linear.w", "o": "attn.attn_vec_einsum.w", "gate": "mlp.gating_einsum.w",
             "q": "attn.q_einsum.w", "kv": "attn.kv_einsum.w"}
    return f"layer_{l}.{names.get(key, key)}"


def make_recipe(name, m: M.E2B, l: int, key: str, algorithm: str, params: dict, example_set: dict,
                eval_ids: list[str], vectors: dict[str, np.ndarray]) -> dict:
    cname = checkpoint_name(l, key)
    orig = m._load(cname)
    return {
        "recipe": name,
        "base_model": {"source": m.manifest["source"], "dtype": m.manifest.get("dtype", "float32"),
                       "tensor_sha256": {cname: m.manifest["arrays"][cname]["sha256"]}},
        "tensors": [{"name": cname, "in_memory_key": [l, key], "shape": list(orig.shape), "dtype": str(orig.dtype)}],
        "algorithm": algorithm,
        "parameters": params,
        "vectors_sha256": {k: tensor_sha(v) for k, v in vectors.items()},
        "example_set": example_set,
        "result_tensor_sha256": {cname: tensor_sha(m.params["layers"][l][key])},
        "evaluations": eval_ids,
    }


def save(recipe: dict, path: str, vectors: dict[str, np.ndarray] | None = None):
    json.dump(recipe, open(path, "w"), indent=1)
    if vectors:
        np.savez(path.replace(".json", "_vectors.npz"), **vectors)
