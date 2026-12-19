"""Kaggle GPU kernel: train nym on the mirror's labels, then judge it.

Runs on a Kaggle T4 with internet on. The repo files it needs come in as a
private Kaggle dataset (scripts/kaggle/push.py builds and uploads it). Both
models are scored on the same box, through mirror._detect_spans:

    red team      scripts/pii_redteam.py        (held out, never trained on)
    held-out eval scripts/pii_adapter_eval.py   (data/pii_eval.jsonl)

Everything the run produces is in /kaggle/working: the merged model in
pii-nym/, and base/nym reports as JSON plus their logs.
"""
import glob
import os
import shutil
import subprocess
import sys
import time

W = "/kaggle/working"
REPO = f"{W}/repo"
EXTRA = os.environ.get("NYM_TRAIN_ARGS", "{TRAIN_ARGS}")


def sh(cmd: str, log: str | None = None, env: dict | None = None) -> int:
    print(f"$ {cmd}", flush=True)
    t0 = time.time()
    with open(log, "w") if log else open(os.devnull, "w") as fh:
        p = subprocess.Popen(cmd, shell=True, cwd=REPO, env={**os.environ, **(env or {})},
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            fh.write(line)
            if "Loading weights" not in line:
                print(line, end="", flush=True)
        code = p.wait()
    print(f"  -> exit {code} in {time.time() - t0:.0f}s", flush=True)
    return code


def find_bundle() -> str | None:
    hits = glob.glob("/kaggle/input/**/scripts/pii_nym_train.py", recursive=True)
    return os.path.dirname(os.path.dirname(hits[0])) if hits else None


root = find_bundle()
if root is None:   # a directory uploaded with --dir-mode zip can arrive still zipped
    import zipfile
    for z in glob.glob("/kaggle/input/**/*.zip", recursive=True):
        zipfile.ZipFile(z).extractall(f"{W}/unzipped")
    hits = glob.glob(f"{W}/unzipped/**/scripts/pii_nym_train.py", recursive=True)
    root = os.path.dirname(os.path.dirname(hits[0])) if hits else None
if root is None:
    for dirpath, _, files in os.walk("/kaggle/input"):
        print(dirpath, files[:8])
    raise SystemExit("dataset bundle not found under /kaggle/input")
shutil.copytree(root, REPO, dirs_exist_ok=True)
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
# Kaggle ships torchao 0.10, which the current peft refuses to import alongside.
sh(f"{sys.executable} -m pip uninstall -y -q torchao 2>&1 | tail -1")
sh(f"{sys.executable} -m pip install -q peft faker datasketch 2>&1 | tail -2")
sh(f"{sys.executable} -c 'import torch,transformers,peft;print(torch.__version__,transformers.__version__,peft.__version__,torch.cuda.is_available())'")

code = sh(f"{sys.executable} scripts/pii_nym_train.py --fp16 --out {W}/pii-nym {EXTRA}", f"{W}/train.log")
gpu = {"PII_DEVICE": "cuda"}
for name, env in [("base", gpu), ("nym", {**gpu, "PII_MODEL": f"{W}/pii-nym"})]:
    if name == "nym" and code != 0:
        break
    sh(f"{sys.executable} scripts/pii_redteam.py --name {name} --out {W}/rt_{name}.json", f"{W}/rt_{name}.log", env)
    sh(f"{sys.executable} scripts/pii_adapter_eval.py --name {name} --out {W}/ev_{name}.json", f"{W}/ev_{name}.log", env)
sh(f"{sys.executable} scripts/pii_redteam.py --compare {W}/rt_base.json {W}/rt_nym.json", f"{W}/rt_compare.md")
sh(f"{sys.executable} scripts/pii_adapter_eval.py --compare {W}/ev_base.json {W}/ev_nym.json", f"{W}/ev_compare.md")
shutil.rmtree(REPO, ignore_errors=True)   # keep the output to what was produced
print("DONE", flush=True)
