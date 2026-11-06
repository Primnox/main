"""Remove whole layer groups from a hybrid-attention GGUF (e.g. Qwen3.8-27B, arch qwen35) to make it faster.

Weight-space programming for speed, no training: the decoder blocks of the chosen groups are deleted and
the remaining blocks renumbered; every other tensor and every metadata field is copied byte-for-byte
(the block count is the only value that changes). Fewer blocks means proportionally less compute and
memory per token, and a smaller file can move a model from CPU+GPU offload to fully on the GPU.

Hybrid models interleave layer types by index (qwen35: every `full_attention_interval`-th block is full
attention, the rest linear attention), so only whole aligned groups can be removed: group g = blocks
[g*I, (g+1)*I). Multi-token-prediction blocks (`nextn_predict_layers`, stored after the main stack) are
kept and renumbered to stay last. The result is verified.

  python research/e2b/tools/gguf_prune_layers.py --ollama-model qwen3.8:27b --drop-groups 9,11 --create qwen3.8-27b-p2
  python research/e2b/tools/gguf_prune_layers.py --gguf model.gguf --drop-groups 9,11 --out model-p2.gguf
"""
import argparse
import atexit
import hashlib
import os
import re
import shutil
import subprocess
import sys

import numpy as np


def ollama_modelfile(model):
    out = subprocess.run(["ollama", "show", model, "--modelfile"], capture_output=True, text=True, encoding="utf-8",
                         check=True).stdout
    froms = [l[5:].strip() for l in out.splitlines() if l.startswith("FROM ")]
    blobs = [f for f in froms if os.path.exists(f)]
    if not blobs:
        sys.exit(f"Could not find the model file in `ollama show {model} --modelfile` (FROM lines: {froms}).")
    return out, blobs[0]


def main():
    import gguf

    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--ollama-model")
    g.add_argument("--gguf")
    ap.add_argument("--drop-groups", required=True, help="comma list of group indices (group g = blocks g*I .. g*I+I-1)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--create", default=None, help="Ollama name for the pruned model")
    a = ap.parse_args()

    modelfile, src = (ollama_modelfile(a.ollama_model) if a.ollama_model else (None, a.gguf))
    reader = gguf.GGUFReader(src)
    arch = reader.fields[gguf.Keys.General.ARCHITECTURE].contents()
    f = lambda k: reader.fields[k].contents() if k in reader.fields else None
    n_blocks = int(f(f"{arch}.block_count"))
    n_mtp = int(f(f"{arch}.nextn_predict_layers") or 0)
    interval = int(f(f"{arch}.full_attention_interval") or 1)
    n_main = n_blocks - n_mtp
    drop_groups = sorted({int(x) for x in a.drop_groups.split(",")})
    if not drop_groups or min(drop_groups) < 0 or (max(drop_groups) + 1) * interval > n_main:
        sys.exit(f"groups must be in 0..{n_main // interval - 1} (group size {interval}, {n_main} main blocks)")
    drop = {b for gi in drop_groups for b in range(gi * interval, (gi + 1) * interval)}
    # tensors outside the blocks whose shape depends on the layer count (e.g. Gemma 4's per-layer embedding
    # table, n_layer * 256 wide) would need slicing too; refuse rather than write a file that cannot load
    for t in reader.tensors:
        if not t.name.startswith("blk.") and any(d % n_main == 0 and d // n_main in (128, 256, 512) for d in t.shape):
            sys.exit(f"{t.name} {list(t.shape)} looks per-layer (a multiple of {n_main}); pruning this architecture "
                     "needs that tensor sliced as well, which this tool does not do")
    keep = [b for b in range(n_blocks) if b not in drop]          # MTP blocks (>= n_main) are always kept
    remap = {old: new for new, old in enumerate(keep)}
    print(f"{arch}: {n_main} main blocks + {n_mtp} MTP, group size {interval}; dropping groups {drop_groups} "
          f"= blocks {sorted(drop)} -> {len(keep) - n_mtp} main blocks")

    tag = "p" + "-".join(map(str, drop_groups))
    into_blobs = bool(a.create and not a.out and os.access(os.path.dirname(os.path.abspath(src)), os.W_OK))
    if into_blobs:
        out = os.path.join(os.path.dirname(os.path.abspath(src)), f"prune-{tag}-partial.gguf")
        partial = out        # only the half-written file is cleaned up on failure, never the finished blob
        atexit.register(lambda: os.path.exists(partial) and os.remove(partial))
    else:
        out = os.path.abspath(a.out or f"pruned-{tag}.gguf")
    need = os.path.getsize(src) * (1.0 if into_blobs or not a.create else 2.0)
    if shutil.disk_usage(os.path.dirname(out)).free < need:
        sys.exit(f"not enough disk next to {out}")

    blk = re.compile(r"^blk\.(\d+)\.(.+)$")

    def new_name(name):
        m_ = blk.match(name)
        return name if not m_ else (None if int(m_.group(1)) in drop else f"blk.{remap[int(m_.group(1))]}.{m_.group(2)}")

    writer = gguf.GGUFWriter(out, arch=arch, endianess=reader.endianess)
    if gguf.Keys.General.ALIGNMENT in reader.fields:
        writer.data_alignment = reader.fields[gguf.Keys.General.ALIGNMENT].contents()
    for fl in reader.fields.values():
        if fl.name == gguf.Keys.General.ARCHITECTURE or fl.name.startswith("GGUF."):
            continue
        vt = fl.types[0]
        val = len(keep) if fl.name == f"{arch}.block_count" else fl.contents()
        if vt == gguf.GGUFValueType.ARRAY and len(fl.contents()) == n_blocks:   # any per-layer array follows the blocks
            val = [fl.contents()[b] for b in keep]
        writer.add_key_value(fl.name, val, vt, sub_type=fl.types[-1] if vt == gguf.GGUFValueType.ARRAY else None)
    kept = [(t, new_name(t.name)) for t in reader.tensors if new_name(t.name) is not None]
    for t, n in kept:
        writer.add_tensor_info(n, t.data.shape, t.data.dtype, t.data.nbytes, t.tensor_type)
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_ti_data_to_file()
    for t, _ in kept:
        writer.write_tensor_data(t.data, tensor_endianess=reader.endianess)
    writer.close()

    # ---- verify: every kept tensor byte-identical under its new name, the block count updated, nothing else changed
    r2 = gguf.GGUFReader(out)
    t2 = {x.name: x for x in r2.tensors}
    assert set(t2) == {n for _, n in kept}, "tensor names differ from the plan"
    for t, n in kept:
        assert t.tensor_type == t2[n].tensor_type and np.array_equal(t.data, t2[n].data), f"{t.name} -> {n} changed"
    assert int(r2.fields[f"{arch}.block_count"].contents()) == len(keep)
    for b in range(len(keep) - n_mtp):           # layer-type pattern preserved: full attention exactly where expected
        full = any(x == f"blk.{b}.attn_q.weight" for x in t2)
        assert full == ((b + 1) % interval == 0) or interval == 1, f"block {b}: layer type pattern broken"
    gb = sum(x.data.nbytes for x in r2.tensors) / 1e9
    print(f"verified: {len(kept)} tensors byte-identical, {len(keep)} blocks (pattern intact), {gb:.2f} GB of weights; wrote {out}")

    if a.create:
        if modelfile is None:
            sys.exit("--create needs --ollama-model")
        if into_blobs:
            h = hashlib.sha256()
            with open(out, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 24), b""):
                    h.update(chunk)
            final = os.path.join(os.path.dirname(out), "sha256-" + h.hexdigest())
            os.replace(out, final)
            out = final
        lines = modelfile.splitlines()
        i = next(j for j, l in enumerate(lines) if l.startswith("FROM ") and l[5:].strip() == src)
        lines[i] = f"FROM {out}"
        mf = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"{a.create.replace(':', '_')}.Modelfile")
        open(mf, "w", encoding="utf-8").write("\n".join(lines) + "\n")
        subprocess.run(["ollama", "create", a.create, "-f", mf], check=True)
        print(f"created Ollama model {a.create!r}; the original is unchanged. Remove it with: ollama rm {a.create}")


if __name__ == "__main__":
    main()
