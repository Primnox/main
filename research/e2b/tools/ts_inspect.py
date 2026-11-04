"""Read array metadata (shape/dtype) from the official Orbax OCDBT checkpoint over HTTPS."""
import json, sys, os, re, time
import tensorstore as ts

VARIANT = os.environ.get("GEMMA_VARIANT", "it")
BASE = f"https://storage.googleapis.com/gemma-data/checkpoints/gemma4-e2b-{VARIANT}/"
CTX = ts.Context({"cache_pool": {"total_bytes_limit": 0}})

def spec(name):
    return {
        "driver": "zarr",
        "kvstore": {"driver": "ocdbt", "base": {"driver": "http", "base_url": BASE}, "path": name},
    }

def open_arr(name):
    return ts.open(spec(name), open=True, read=True, context=CTX).result()

if __name__ == "__main__":
    meta = json.load(open(sys.argv[2]))["tree_metadata"]
    names = [".".join(eval(k)) for k in meta]
    out = {}
    t = time.time()
    for n in names:
        if n.startswith(("audio_encoder", "vision_encoder")):
            continue
        a = open_arr(n)
        out[n] = {"shape": list(a.shape), "dtype": str(a.dtype)}
    json.dump(out, open(sys.argv[3], "w"), indent=1)
    print(len(out), "text arrays inspected in", round(time.time() - t, 1), "s")
