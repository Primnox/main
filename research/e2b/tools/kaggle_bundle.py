"""Build a self-contained private Kaggle kernel that runs Project E2B jobs on GPU.

  python tools/kaggle_bundle.py --slug e2b-baseline --jobs jobs.json --official val_official.npz \
      --ext-sums SHA256SUMS --out <kernel_dir> [--user anikethpani]

The kernel script embeds (base64 tar.gz) the e2b package, the SHA-256 manifest of the
original weights and of the external datasets, and the official-model validation logits.
On Kaggle it: downloads the official weights from Google's bucket, verifies every array
against the manifest, re-validates the implementation against the official logits on the
GPU, then runs each job (one subprocess per GPU) and writes results to /kaggle/working.
"""
import argparse
import base64
import io
import json
import os
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

RUNNER = r'''
# Project E2B -- auto-generated runner (tools/kaggle_bundle.py). Do not edit by hand.
import base64, io, json, os, subprocess, sys, tarfile, time, hashlib, shutil
from concurrent.futures import ThreadPoolExecutor
T0 = time.time()
BUNDLE = "__BUNDLE__"
JOBS = json.loads(r"""__JOBS__""")
WORK = "/kaggle/working"; TMP = "/tmp/e2b"; W = TMP + "/weights"; EXT = TMP + "/ext"
os.makedirs(W, exist_ok=True); os.makedirs(EXT, exist_ok=True); os.makedirs(WORK + "/results", exist_ok=True)
tarfile.open(fileobj=io.BytesIO(base64.b64decode(BUNDLE))).extractall(TMP + "/code", filter="data")
CODE = TMP + "/code"
MAN = json.load(open(CODE + "/manifest.json"))
log = open(WORK + "/run_log.txt", "a")
def say(*a):
    s = f"[{time.time()-T0:7.0f}s] " + " ".join(str(x) for x in a); print(s, flush=True); log.write(s + "\n"); log.flush()

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""): h.update(b)
    return h.hexdigest()

# ---- 1. official weights from Google's bucket, verified against the manifest
import numpy as np, tensorstore as ts
BASE = MAN["source"]
CTX = ts.Context({"cache_pool": {"total_bytes_limit": 0}})
def fetch(n):
    p = f"{W}/{n}.npy"
    if os.path.exists(p): return n
    s = {"driver": "zarr", "kvstore": {"driver": "ocdbt", "base": {"driver": "http", "base_url": BASE}, "path": n}}
    a = ts.open(s, open=True, read=True, context=CTX).result()
    step = a.chunk_layout.read_chunk.shape[0]
    mm = np.lib.format.open_memmap(p + ".part", mode="w+", dtype=np.float32, shape=tuple(a.shape))
    for i in range(0, a.shape[0], step):
        j = min(i + step, a.shape[0]); mm[i:j] = a[i:j].read().result()
    mm.flush(); del mm; os.replace(p + ".part", p); return n
names = list(MAN["arrays"])
big = [n for n in names if "per_layer_embeddings" in n or n == "embedder.input_embedding"]
with ThreadPoolExecutor(8) as ex: list(ex.map(fetch, [n for n in names if n not in big]))
with ThreadPoolExecutor(2) as ex: list(ex.map(fetch, big))
say("weights downloaded")
with ThreadPoolExecutor(4) as ex: hashes = dict(zip(names, ex.map(lambda n: sha(f"{W}/{n}.npy"), names)))
bad = [n for n in names if hashes[n] != MAN["arrays"][n]["sha256"]]
if bad: raise SystemExit(f"WEIGHT HASH MISMATCH: {bad[:5]}")
json.dump({"source": BASE, "dtype": "float32", "arrays": MAN["arrays"]}, open(W + "/MANIFEST.json", "w"))
for n in names: os.chmod(f"{W}/{n}.npy", 0o444)
immutable = subprocess.run(f"chattr +i {W}/*.npy", shell=True, capture_output=True).returncode == 0
say(f"all {len(names)} arrays bit-identical to manifest; immutable flag: {immutable}")
os.environ["E2B_REQUIRE_IMMUTABLE"] = "1" if immutable else "0"

# ---- 1b. pre-trained (-pt) transformer blocks, only for jobs that extrapolate away from them (ExPO).
# Read-only reference input; its hashes are recorded (there is no prior manifest for -pt).
PT = TMP + "/weights_pt"
if any("expo" in j.get("args", []) for j in JOBS):
    os.makedirs(PT, exist_ok=True)
    BASE_PT = BASE.replace("gemma4-e2b-it", "gemma4-e2b-pt")
    def fetch_pt(n):
        p = f"{PT}/{n}.npy"
        if os.path.exists(p): return n
        s = {"driver": "zarr", "kvstore": {"driver": "ocdbt", "base": {"driver": "http", "base_url": BASE_PT}, "path": n}}
        a = ts.open(s, open=True, read=True, context=CTX).result()
        step = a.chunk_layout.read_chunk.shape[0]
        mm = np.lib.format.open_memmap(p + ".part", mode="w+", dtype=np.float32, shape=tuple(a.shape))
        for i in range(0, a.shape[0], step):
            j = min(i + step, a.shape[0]); mm[i:j] = a[i:j].read().result()
        mm.flush(); del mm; os.replace(p + ".part", p); return n
    pt_names = [n for n in names if n.startswith("layer_")]
    with ThreadPoolExecutor(8) as ex: list(ex.map(fetch_pt, pt_names))
    with ThreadPoolExecutor(4) as ex: pt_hash = dict(zip(pt_names, ex.map(lambda n: sha(f"{PT}/{n}.npy"), pt_names)))
    json.dump({"source": BASE_PT, "arrays": {n: {"sha256": h} for n, h in pt_hash.items()}}, open(PT + "/MANIFEST.json", "w"))
    json.dump({"source": BASE_PT, "arrays": pt_hash}, open(WORK + "/results/pt_manifest.json", "w"))
    say(f"pre-trained blocks downloaded: {len(pt_names)} arrays from {BASE_PT}")

# ---- 2. tokenizer + external datasets (pinned by SHA-256)
import urllib.request
def get(url, path, want):
    if not os.path.exists(path): urllib.request.urlretrieve(url, path)
    got = sha(path)
    if want and got != want: raise SystemExit(f"HASH MISMATCH {path}")
TOK = TMP + "/tokenizer_gemma4.model"
get("https://storage.googleapis.com/gemma-data/tokenizers/tokenizer_gemma4.model", TOK, MAN["tokenizer_sha256"])
for fn, want in MAN["ext_sha256"].items():
    if fn == "gsm8k_test.jsonl": url = "https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl"
    elif fn.startswith("bbh_"): url = "https://raw.githubusercontent.com/suzgunmirac/BIG-Bench-Hard/main/bbh/" + fn[4:]
    elif fn == "truthfulqa_mc_task.json": url = "https://raw.githubusercontent.com/sylinrl/TruthfulQA/main/data/mc_task.json"
    elif fn == "mmlu_test.parquet": url = "https://huggingface.co/datasets/cais/mmlu/resolve/main/all/test-00000-of-00001.parquet"
    elif fn == "arc_challenge_test.parquet": url = "https://huggingface.co/datasets/allenai/ai2_arc/resolve/main/ARC-Challenge/test-00000-of-00001.parquet"
    get(url, f"{EXT}/{fn}", want)
say("tokenizer + external data verified")

# ---- 3. jobs (each a subprocess pinned to one GPU; jobs with the same "gpu" run sequentially)
env = dict(os.environ, GEMMA4_TOKENIZER=TOK, E2B_GIT_COMMIT=str(MAN.get("git_commit")), XLA_PYTHON_CLIENT_PREALLOCATE="true", XLA_PYTHON_CLIENT_MEM_FRACTION="0.92",
           JAX_DEFAULT_MATMUL_PRECISION="highest", PYTHONUNBUFFERED="1", E2B_JAX_CACHE=TMP + "/jax_cache",
           XLA_FLAGS="--xla_gpu_autotune_level=0")  # no autotuning copies of the 1.6 GB embedding (OOM at 8k tokens)
def run_queue(gpu, jobs):
    for job in jobs:
        e = dict(env, CUDA_VISIBLE_DEVICES=str(gpu))
        out = f"{WORK}/results/{job['name']}"
        if job["kind"] == "w5":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/w5_truth.py", "--weights", W, "--ext", EXT, "--tokenizer", TOK,
                   "--recipes", f"{CODE}/recipes", "--out", out] + job.get("args", [])
        elif job["kind"] == "bench":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/bench.py", "--weights", W, "--ext", EXT, "--tokenizer", TOK,
                   "--out", out] + job.get("args", []) + (["--pt", PT] if "expo" in job.get("args", []) else [])
        elif job["kind"] == "w4":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/w4_mem.py", "--weights", W, "--tokenizer", TOK,
                   "--primnox", f"{CODE}/primnox_context.json", "--recipes", f"{CODE}/recipes", "--out", out] + job.get("args", [])
        elif job["kind"] == "w3":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/w3_syco.py", "--weights", W, "--tokenizer", TOK,
                   "--primnox", f"{CODE}/primnox_context.json", "--out", out] + job.get("args", [])
        elif job["kind"] == "w2":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/w2_act.py", "--weights", W, "--tokenizer", TOK,
                   "--primnox", f"{CODE}/primnox_context.json", "--out", out] + job.get("args", [])
        elif job["kind"] == "assistant":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/run_assistant.py", "--weights", W, "--tokenizer", TOK,
                   "--primnox", f"{CODE}/primnox_context.json", "--out", out] + job.get("args", [])
            if job.get("variants"):
                vp = f"{TMP}/{job['name']}_variants.json"; json.dump(job["variants"], open(vp, "w")); cmd += ["--variants", vp]
        elif job["kind"] == "loops":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/loops.py", "--weights", W, "--ext", EXT, "--tokenizer", TOK,
                   "--out", out] + job.get("args", [])
        elif job["kind"] == "e3":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/search_e3.py", "--weights", W, "--ext", EXT, "--tokenizer", TOK,
                   "--out", out] + job.get("args", [])
        elif job["kind"] == "validate":
            cmd = [sys.executable, "-I", f"{CODE}/e2b/validate_vs_official.py", "mine", W, out + ".npz", f"{CODE}/val_official.npz"]
        else:
            cmd = [sys.executable, "-I", f"{CODE}/e2b/run_eval.py", "--weights", W, "--ext", EXT, "--tokenizer", TOK,
                   "--split", job["split"], "--out", out if job.get("variants") else out + ".json"] + job.get("args", [])
            if job.get("variant"):
                vp = f"{TMP}/{job['name']}_variant.json"; json.dump(job["variant"], open(vp, "w")); cmd += ["--variant", vp]
            if job.get("variants"):
                vp = f"{TMP}/{job['name']}_variants.json"; json.dump(job["variants"], open(vp, "w")); cmd += ["--variants", vp]
        say(f"GPU{gpu} start {job['name']}")
        # stream the job's own progress lines live (prefixed), keep the full output in its .log
        noise = ("oneDNN", "absl::", "E0000", "W0000", "I0000", "XLA", "cuda", "chattr")
        with open(out + ".log", "w") as lf:
            pr = subprocess.Popen(cmd, env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=CODE, text=True, bufsize=1)
            for line in pr.stdout:
                lf.write(line); lf.flush()
                if line.strip() and not any(n in line for n in noise):
                    print(f"[GPU{gpu} {job['name']}] {line.rstrip()[:400]}", flush=True)
            rc = pr.wait()
        say(f"GPU{gpu} done {job['name']} rc={rc}")
if any(j["kind"] == "e3" for j in JOBS):
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "cma==4.0.0"], check=True)
    say("installed cma (CMA-ES) for E3")
queues = {}
for j in JOBS: queues.setdefault(j.get("gpu", 0), []).append(j)
with ThreadPoolExecutor(len(queues)) as ex: list(ex.map(lambda kv: run_queue(*kv), queues.items()))
with ThreadPoolExecutor(4) as ex: after = dict(zip(names, ex.map(lambda n: sha(f"{W}/{n}.npy"), names)))
bad = [n for n in names if after[n] != MAN["arrays"][n]["sha256"]]
say("originals after all jobs:", "BIT-IDENTICAL to manifest" if not bad else f"MODIFIED {bad[:5]}")
json.dump({"immutable_flag": immutable, "verified_before": True, "verified_after": not bad,
           "git_commit": MAN.get("git_commit")}, open(WORK + "/results/session_integrity.json", "w"))
say("ALL JOBS FINISHED")
'''


def bundle(official_npz, ext_sums, tok_sha):
    man = json.load(open(os.path.join(ROOT, "results", "weights_manifest_gemma4-e2b-it-f32.json")))
    ext = {}
    for line in open(ext_sums):
        h, fn = line.split()
        ext[os.path.basename(fn)] = h
    man["ext_sha256"] = ext
    man["tokenizer_sha256"] = tok_sha
    import subprocess
    man["git_commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for fn in sorted(os.listdir(os.path.join(ROOT, "e2b"))):
            if fn.endswith(".py"):
                tf.add(os.path.join(ROOT, "e2b", fn), arcname=f"e2b/{fn}")
        data = json.dumps(man).encode()
        ti = tarfile.TarInfo("manifest.json")
        ti.size = len(data)
        tf.addfile(ti, io.BytesIO(data))
        tf.add(official_npz, arcname="val_official.npz")
        for d, fn in [("w2", "recipe_W2.json"), ("w2", "recipe_W2_vectors.npz"), ("w3", "recipe_W3.json"), ("w3", "recipe_W3_vectors.npz")]:
            tf.add(os.path.join(ROOT, "results", d, fn), arcname=f"recipes/{fn}")   # recipes stacked by later edits
        # Primnox's real system prompt and tool list (parsed statically from backend/)
        sys.path.insert(0, ROOT)
        from e2b.assistant_suite import load_primnox
        prompt, tools = load_primnox(os.path.join(os.path.dirname(os.path.dirname(ROOT)), "backend"))
        pdata = json.dumps({"MASTER_PROMPT": prompt, "TOOL_DEFINITIONS": tools}).encode()
        ti = tarfile.TarInfo("primnox_context.json")
        ti.size = len(pdata)
        tf.addfile(ti, io.BytesIO(pdata))
    return base64.b64encode(buf.getvalue()).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    ap.add_argument("--jobs", required=True)
    ap.add_argument("--official", required=True)
    ap.add_argument("--ext-sums", required=True)
    ap.add_argument("--tok-sha", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--user", default="anikethpani")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    jobs = json.load(open(a.jobs))
    src = RUNNER.replace("__BUNDLE__", bundle(a.official, a.ext_sums, a.tok_sha)).replace(
        "__JOBS__", json.dumps(jobs))
    open(os.path.join(a.out, "run.py"), "w").write(src)
    meta = {"id": f"{a.user}/{a.slug}", "title": a.slug, "code_file": "run.py", "language": "python",
            "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_tpu": False,
            "enable_internet": True, "machine_shape": "NvidiaTeslaT4", "dataset_sources": [],
            "competition_sources": [], "kernel_sources": [], "model_sources": []}
    json.dump(meta, open(os.path.join(a.out, "kernel-metadata.json"), "w"), indent=1)
    print(f"kernel written to {a.out} ({os.path.getsize(os.path.join(a.out, 'run.py')) / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
