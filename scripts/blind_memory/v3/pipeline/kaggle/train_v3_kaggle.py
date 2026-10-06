"""Kaggle GPU job: does adding the v3 people make the memory head better?

Two heads, Laya's recipe, same settings and seed:
  base  rows rebuilt from the existing generated people (system_one/data/train_writer_*.json)
  v3    the same plus the v3 people (attached private dataset: train_v3_short/long/dev.json,
        majority-of-three labels; pairs the three labellers split on are in `skip`)
Each is scored on what neither trained on: the external pairs (LongMemEval
knowledge-update, Dialogue NLI), a replay of blind v2, and the dev shortlist.
v3's test people are training data here, so v3 is no longer a test of these heads.
Results and logs land in /kaggle/working; only the v3 checkpoint is kept.
"""
import glob
import os
import shutil
import subprocess
import time

OUT = "/kaggle/working"
SRC = "/tmp/ms"


def sh(cmd: str, log: str) -> None:
    print(f"$ {cmd}", flush=True)
    subprocess.run(["bash", "-c", f"set -o pipefail; ({cmd}) 2>&1 | tee -a {log}"], check=True)


t0 = time.time()
os.makedirs(f"{OUT}/logs", exist_ok=True)
os.environ["PYTHONUNBUFFERED"] = "1"
v3_files = sorted(glob.glob("/kaggle/input/**/train_v3_*.json", recursive=True))
assert len(v3_files) == 3, f"expected the 3 v3 training files in the attached dataset, found {v3_files}"
sh("pip install -q laya scikit-learn", f"{OUT}/logs/setup.log")
sh(f"rm -rf {SRC} && git clone -q --depth 1 https://github.com/Primnox/Memory-system {SRC}", f"{OUT}/logs/setup.log")
sh("python -c \"import torch; print('cuda', torch.cuda.is_available(), torch.cuda.get_device_name(0))\"",
   f"{OUT}/logs/setup.log")
os.chdir(f"{SRC}/system_one")

# Rows: base from the existing people, then v3 = the same plus the v3 people.
sh("python build_train.py", f"{OUT}/logs/rows.log")
shutil.move("data/train_rows.jsonl", "data/rows_base.jsonl")
for f in v3_files:
    shutil.copy(f, "data/")
sh("python build_train.py", f"{OUT}/logs/rows.log")
shutil.move("data/train_rows.jsonl", "data/rows_v3.jsonl")

for tag, rows in (("base", "data/rows_base.jsonl"), ("v3", "data/rows_v3.jsonl")):
    model = f"models/laya-memory-{tag}"
    started = time.time()
    sh(f"python train_laya.py --device cuda --rows {rows} --soft-ratio 2 --epochs 3 "
       f"--micro-batch 8 --grad-accum 4 --output-dir {model}", f"{OUT}/logs/train_{tag}.log")
    print(f"{tag}: trained in {time.time() - started:.0f}s", flush=True)
    sh(f"python external_eval.py --model {model} --tag {tag}", f"{OUT}/logs/external_{tag}.log")
    sh(f"python external_eval.py --model {model} --tag {tag} --sentences", f"{OUT}/logs/external_{tag}.log")
    sh(f"python blind_pairs.py --model {model} --tag {tag}", f"{OUT}/logs/blind_v2_{tag}.log")
    sh(f"python screen.py --scorers laya_ft --laya-ft {model} --tag {tag}", f"{OUT}/logs/dev_{tag}.log")
    for f in os.listdir("results"):
        if f.startswith(("external_", f"blind_v2_{tag}", "screen_dev", f"scores_laya_ft_{tag}")):
            shutil.copy(os.path.join("results", f), OUT)
    for leftover in ("train_items.pt", "checkpoint_latest"):
        p = os.path.join(model, leftover)
        shutil.rmtree(p) if os.path.isdir(p) else (os.path.exists(p) and os.remove(p))
    if tag == "v3":
        shutil.copytree(model, f"{OUT}/{model}")
    else:
        shutil.rmtree(model)  # disk: one 421M checkpoint is enough to download

print(f"all done in {time.time() - t0:.0f}s", flush=True)
