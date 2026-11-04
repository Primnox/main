"""Apply a rank-1 weight-edit recipe (e.g. W2) to a quantised Gemma 4 E2B GGUF, for Ollama / llama.cpp.

Your original GGUF is only read. A new GGUF is written in which exactly one tensor differs: the
edited one, dequantised, with the rank-1 change added, and stored as F16. At Q4 the rounding noise
per number is larger than the edit's typical change, so re-quantising to Q4 would wash it out.
Every other tensor and every metadata field is copied byte-for-byte, mirroring llama.cpp's
gguf_new_metadata.py. The result is then verified.

Before editing, the tensor is checked against a fingerprint of the original f32 checkpoint the
recipe was built on, so a different checkpoint or tensor layout is refused instead of silently edited.

  pip install gguf==0.19.0 numpy
  python research/e2b/tools/gguf_apply_recipe.py --ollama-model gemma4:e2b --create gemma4-e2b-w2
  python research/e2b/tools/gguf_apply_recipe.py --ollama-model gemma4:e2b --scale 0 --create gemma4-e2b-w2noop
  python research/e2b/tools/gguf_apply_recipe.py --gguf path/to/model.gguf --out model-w2.gguf     # llama.cpp, no Ollama

With --create, the patched file is written into Ollama's blob folder under its sha256 name, so Ollama reuses
it (no second copy), and the new model keeps the original's draft model, projector, renderer, parser and
parameters. `ollama rm gemma4-e2b-w2` removes it again.

--scale 0 builds the packaging control: the same pipeline (that tensor stored as F16, re-created
through `ollama create`) with no edit. Comparing w2 against w2noop isolates the edit itself.
"""
import argparse
import atexit
import hashlib
import json
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RECIPE = os.path.join(HERE, "..", "results", "w2", "recipe_W2.json")


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def ollama_modelfile(model):
    out = subprocess.run(["ollama", "show", model, "--modelfile"], capture_output=True, text=True, encoding="utf-8",
                         check=True).stdout
    froms = [l[5:].strip() for l in out.splitlines() if l.startswith("FROM ")]
    blobs = [f for f in froms if os.path.exists(f)]
    if not blobs:
        sys.exit(f"Could not find the model file in `ollama show {model} --modelfile` (FROM lines: {froms}).")
    return out, blobs[0]


def fingerprint(W, rec, vec, force):
    """Correlate the GGUF tensor with projections of the original f32 tensor (same layout [n_embd, n_ff])."""
    fp = rec.get("base_fingerprint")
    if not fp:
        print("recipe has no base fingerprint; skipping the checkpoint check")
        return None
    for name in ("fp_rows", "fp_cols"):
        assert sha(vec[name]) == fp["sha256"][name], f"recipe fingerprint {name} does not match its recorded hash"
    Wd = W.astype(np.float64)
    r = np.random.default_rng(0).standard_normal(Wd.shape[1])
    s = np.random.default_rng(1).standard_normal(Wd.shape[0])
    c_rows = float(np.corrcoef(Wd @ r, vec["fp_rows"])[0, 1])
    c_cols = float(np.corrcoef(s @ Wd, vec["fp_cols"])[0, 1])
    ratio = float(np.linalg.norm(Wd) / fp["frobenius_f32"])
    print(f"checkpoint check: corr rows {c_rows:.4f}, cols {c_cols:.4f}, norm ratio {ratio:.4f} "
          f"(same checkpoint at Q4: ~0.99 / ~0.99 / ~1.00)")
    if min(c_rows, c_cols) < 0.9 or not 0.9 < ratio < 1.1:
        msg = ("This GGUF tensor does not match the checkpoint the recipe was built on (different model version, "
               "base vs instruct, or a different tensor layout). The edit's directions would be meaningless here.")
        if not force:
            sys.exit(msg + " Refusing. (--force overrides; don't.)")
        print("WARNING: " + msg)
    return {"corr_rows": c_rows, "corr_cols": c_cols, "norm_ratio": ratio}


def main():
    import gguf
    from gguf import quants

    ap = argparse.ArgumentParser()
    ap.add_argument("--recipe", default=DEFAULT_RECIPE)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--ollama-model", help="installed Ollama model to read, e.g. gemma4:e2b")
    g.add_argument("--gguf", help="path to a GGUF file to read")
    ap.add_argument("--out", default=None, help="output GGUF path (default: next to this script)")
    ap.add_argument("--create", default=None, help="Ollama name for the edited model, e.g. gemma4-e2b-w2")
    ap.add_argument("--scale", type=float, default=1.0, help="multiplies the recipe's alpha; 0 = packaging control")
    ap.add_argument("--force", action="store_true", help="skip the checkpoint-fingerprint refusal")
    a = ap.parse_args()

    rec = json.load(open(a.recipe))
    vec = np.load(a.recipe.replace(".json", "_vectors.npz"))
    k, u = vec["k"].astype(np.float64), vec["u"].astype(np.float64)
    alpha = float(vec["alpha"]) * a.scale
    for name in ("k", "u"):
        assert sha(vec[name]) == rec["vectors_sha256"][name], f"recipe vector {name} does not match its recorded hash"
    target = rec["tensors"][0]["gguf_name"]

    modelfile, src = (ollama_modelfile(a.ollama_model) if a.ollama_model else (None, a.gguf))
    tag = rec["recipe"].split("_")[0].lower() + ("" if a.scale == 1 else "noop" if a.scale == 0 else f"x{a.scale:g}")
    # With --create, write straight into Ollama's blob folder (next to the original) under its content hash:
    # `ollama create` then finds the layer already present and does not store a second 3.5 GB copy.
    into_blobs = bool(a.create and not a.out and os.access(os.path.dirname(os.path.abspath(src)), os.W_OK))
    if into_blobs:
        out = os.path.join(os.path.dirname(os.path.abspath(src)), f"e2b-{tag}-partial.gguf")
        partial = out
        atexit.register(lambda: [os.remove(p) for p in (partial, partial + ".json") if os.path.exists(p)])  # failed run
    else:
        out = os.path.abspath(a.out or os.path.join(HERE, f"gemma4-e2b-{tag}.gguf"))
    if os.path.abspath(src) == out:
        sys.exit("--out must differ from the input file")
    free = shutil.disk_usage(os.path.dirname(out)).free
    need = os.path.getsize(src) * (2.1 if a.create and not into_blobs else 1.05)   # `ollama create` may store its own copy
    if free < need:
        sys.exit(f"not enough disk: {free / 1e9:.1f} GB free next to {out}, need ~{need / 1e9:.1f} GB")
    print(f"recipe {rec['recipe']}: {target}, alpha={alpha:.4f} (scale {a.scale:g})\nreading {src}")
    reader = gguf.GGUFReader(src)
    tensors = {t.name: t for t in reader.tensors}
    if target not in tensors:
        cands = [n for n in tensors if "34" in n and "ffn" in n]
        sys.exit(f"tensor {target!r} not found. Candidates with layer 34 + ffn: {cands}")
    t = tensors[target]
    W = quants.dequantize(t.data, t.tensor_type).astype(np.float32)
    if W.shape != (u.size, k.size):          # GGUF/HF layout [n_embd, n_ff]
        sys.exit(f"unexpected shape {W.shape} for {target}; recipe expects {(u.size, k.size)}")
    check = fingerprint(W, rec, vec, a.force)
    delta = alpha * np.outer(u, k)
    W_new = (W.astype(np.float64) + delta).astype(np.float16)
    print(f"{target}: {t.tensor_type.name} {W.shape} -> F16 with rank-1 edit "
          f"(|delta|_F={np.linalg.norm(delta):.3f}, max entry {np.abs(delta).max():.3f}, weight std {W.std():.4f})")

    arch = reader.fields[gguf.Keys.General.ARCHITECTURE].contents()
    writer = gguf.GGUFWriter(out, arch=arch, endianess=reader.endianess)
    if gguf.Keys.General.ALIGNMENT in reader.fields:
        writer.data_alignment = reader.fields[gguf.Keys.General.ALIGNMENT].contents()
    for f in reader.fields.values():
        if f.name == gguf.Keys.General.ARCHITECTURE or f.name.startswith("GGUF."):
            continue
        vt = f.types[0]
        writer.add_key_value(f.name, f.contents(), vt, sub_type=f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None)
    for tt in reader.tensors:
        if tt.name == target:
            writer.add_tensor_info(tt.name, W_new.shape, np.dtype(np.float16), W_new.nbytes, gguf.GGMLQuantizationType.F16)
        else:
            writer.add_tensor_info(tt.name, tt.data.shape, tt.data.dtype, tt.data.nbytes, tt.tensor_type)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for tt in reader.tensors:
        writer.write_tensor_data(W_new if tt.name == target else tt.data, tensor_endianess=reader.endianess)
    writer.close()

    # ---- verify: one tensor changed, by the recipe's delta (up to F16 rounding); everything else byte-identical
    r2 = gguf.GGUFReader(out)
    t2 = {x.name: x for x in r2.tensors}
    assert set(t2) == set(tensors), "tensor set changed"
    for n, x in tensors.items():
        if n != target:
            assert x.tensor_type == t2[n].tensor_type and np.array_equal(x.data, t2[n].data), f"{n} changed"
    new = quants.dequantize(t2[target].data, t2[target].tensor_type).astype(np.float64)
    err = np.abs((new - W) - delta)
    tol = 2.0 ** -10 * np.abs(W.astype(np.float64) + delta) + 1e-6      # F16 keeps ~11 significant bits
    assert np.all(err <= tol), f"edit not reproduced (max error {err.max():.2e})"
    for f in reader.fields.values():
        if not f.name.startswith("GGUF."):
            assert f.name in r2.fields, f"metadata {f.name} missing"
    print(f"verified: {len(tensors) - 1} tensors byte-identical, {target} = original + delta "
          f"(max error {err.max():.1e}, within F16 rounding); wrote {out}")
    json.dump({"recipe": rec["recipe"], "source": src, "out": out, "tensor": target, "source_type": t.tensor_type.name,
               "alpha": alpha, "scale": a.scale, "checkpoint_check": check, "max_error": float(err.max()),
               "out_sha256_of_edited_tensor": sha(np.asarray(t2[target].data))},
              open(out + ".json", "w"), indent=1)

    if a.create:
        if modelfile is None:
            sys.exit("--create needs --ollama-model (to copy its renderer, parser, draft model, projector and parameters)")
        report = out + ".json"
        if into_blobs:                                   # name the file by its sha256, as Ollama does
            h = hashlib.sha256()
            with open(out, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 24), b""):
                    h.update(chunk)
            final = os.path.join(os.path.dirname(out), "sha256-" + h.hexdigest())
            os.replace(out, final)
            os.replace(report, os.path.join(HERE, f"gemma4-e2b-{tag}.patch.json"))
            out, report = final, os.path.join(HERE, f"gemma4-e2b-{tag}.patch.json")
        lines = modelfile.splitlines()
        i = next(j for j, l in enumerate(lines) if l.startswith("FROM ") and l[5:].strip() == src)
        lines[i] = f"FROM {out}"                         # only the main weights change; DRAFT, projector, RENDERER,
        mf_path = os.path.join(HERE, f"gemma4-e2b-{tag}.Modelfile")   # PARSER and PARAMETERs are kept as they are
        open(mf_path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        subprocess.run(["ollama", "create", a.create, "-f", mf_path], check=True)
        print(f"created Ollama model {a.create!r} (patch report: {report}). Original {a.ollama_model!r} is unchanged."
              + ("" if into_blobs else f" Ollama keeps its own copy, so {out} can be deleted now."))
        print(f"remove it any time with: ollama rm {a.create}")


if __name__ == "__main__":
    main()
