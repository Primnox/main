"""Download Gemma 4 E2B text-decoder weights (float32, unmodified) to .npy + SHA-256 manifest.
Originals are written once and made read-only; experiments must never write here."""
import os, sys, json, hashlib, numpy as np, time
from concurrent.futures import ThreadPoolExecutor
import tensorstore as ts
variant, meta_path, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
BASE = f"https://storage.googleapis.com/gemma-data/checkpoints/gemma4-e2b-{variant}/"
CTX = ts.Context({"cache_pool": {"total_bytes_limit": 0}})
def open_arr(n):
    s = {"driver": "zarr", "kvstore": {"driver": "ocdbt", "base": {"driver": "http", "base_url": BASE}, "path": n}}
    return ts.open(s, open=True, read=True, context=CTX).result()
def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""): h.update(b)
    return h.hexdigest()
os.makedirs(out_dir, exist_ok=True)
names = [".".join(eval(k)) for k in json.load(open(meta_path))["tree_metadata"]]
names = [n for n in names if not n.startswith(("audio_encoder", "vision_encoder"))]
def fetch(n):
    p = os.path.join(out_dir, n + ".npy")
    if os.path.exists(p): return n, p
    a = open_arr(n); tmp = p + ".part"
    if a.size * 4 > 1 << 30:  # chunk big tables (PLE, embedding)
        mm = np.lib.format.open_memmap(tmp, mode="w+", dtype=np.float32, shape=tuple(a.shape))
        # read in units aligned to the stored zarr chunks: a misaligned slice
        # re-downloads and re-decompresses every chunk it touches
        step = a.chunk_layout.read_chunk.shape[0]
        def put(i):
            j = min(i + step, a.shape[0])  # tensorstore does not clip out-of-range slices
            mm[i:j] = a[i:j].read().result()
        with ThreadPoolExecutor(3) as ex:  # <= 3 chunks (~3.5 GB) in RAM at once
            list(ex.map(put, range(0, a.shape[0], step)))
        mm.flush(); del mm
    else:
        np.save(tmp, a.read().result())
        if os.path.exists(tmp + ".npy"): os.replace(tmp + ".npy", tmp)
    os.replace(tmp, p); return n, p
t = time.time()
big = [n for n in names if "per_layer_embeddings" in n or n == "embedder.input_embedding"]
small = [n for n in names if n not in big]
with ThreadPoolExecutor(8) as ex:
    done = list(ex.map(fetch, small))
print(f"{len(small)} arrays in {time.time()-t:.0f}s", flush=True)
for n in big: done.append(fetch(n)); print("done", n, f"{time.time()-t:.0f}s", flush=True)
manifest = {n: {"sha256": sha(p), "bytes": os.path.getsize(p)} for n, p in done}
json.dump({"source": BASE, "dtype": "float32", "arrays": manifest}, open(os.path.join(out_dir, "MANIFEST.json"), "w"), indent=1)
for _, p in done: os.chmod(p, 0o444)
print("total", sum(v["bytes"] for v in manifest.values()) / 1e9, "GB in", f"{time.time()-t:.0f}s")
