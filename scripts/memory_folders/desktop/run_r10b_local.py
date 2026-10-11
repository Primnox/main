"""Round 10b on a local GPU (the desktop's RX 9060 XT 16 GB, PyTorch ROCm on Windows), no Kaggle.

    python run_r10b_local.py --smoke              # ~15 min: 3,000 rows, 1 epoch -> seconds per step
    python run_r10b_local.py                      # r10f then r10w, full (3 epochs each), then the tests
    python run_r10b_local.py --variants r10f      # one variant only
    python run_r10b_local.py --tests-only         # re-run the tests on models already trained

Same recipe as kaggle/primnox-r10b (see that file's docstring): change rows once, filing rows HALVED
(seeded), so change:filing doubles at ~30k items instead of round 10a's 60,677.
  r10f  + who-is-who pilot rows + who-is-who and two-person people as change scenarios
  r10w  weighting only
Data comes from this folder's private/ (no REALTALK here: its REALTALK sweep is skipped). Work happens in
WORK (default %USERPROFILE%/primnox_r10b, outside the repo). Small result files are copied to
scripts/memory_folders/results_r10b/ for committing; models stay in WORK.
"""
from __future__ import annotations

import argparse
import ast
import glob
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MF = HERE.parent                                     # scripts/memory_folders
PRIV = MF / "private"
R7 = PRIV / "kaggle_r7_ds"
FILING = PRIV / "kaggle_filing_ds"
LME = PRIV / "kaggle_lme_ds" / "facts_lme_ku.json"
IDS = PRIV / "kaggle_identity_ds"
RESULTS = MF / "results_r10b"
VARIANTS = {"r10f": dict(scen=["train_identity_fit.json", "train_duo.json"], rows=["fit_identity_rows.jsonl"]),
            "r10w": dict(scen=[], rows=[])}
PY = sys.executable


def run(cmd: list[str], cwd: Path, log: Path, env: dict | None = None, check: bool = False) -> int:
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n")
        f.flush()
        p = subprocess.run([str(c) for c in cmd], cwd=cwd, stdout=f, stderr=subprocess.STDOUT,
                           env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", **(env or {})})
    print(f"  exit {p.returncode}: {' '.join(map(str, cmd))[:120]}", flush=True)
    if check and p.returncode:
        raise SystemExit(f"failed; see {log}")
    return p.returncode


def embedded(name: str) -> str:
    src = (IDS / "primnox-r10.py").read_text(encoding="utf-8")
    return next(n.value.value for n in ast.parse(src).body
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == name)


def prepare(work: Path) -> None:
    """Shared once: a Memory-system clone, the test scripts made local, Dialogue NLI pairs, half the filing rows."""
    ms0 = work / "ms0"
    if not ms0.exists():
        run(["git", "clone", "-q", "--depth", "1", "https://github.com/Primnox/Memory-system", ms0], work, work / "setup.log", check=True)
    w = work.as_posix()
    ide = embedded("IDEVAL").replace('"/kaggle/input/**/*_identity_rows.jsonl"', repr((IDS / "*_identity_rows.jsonl").as_posix()))
    ide = ide.replace('OUT = "/kaggle/working"', f"OUT = {w!r}")
    (work / "ideval.py").write_text(ide, encoding="utf-8")
    sw = embedded("SWEEP").replace('sys.path.insert(0, "/tmp/ms/system_one")', 'sys.path.insert(0, os.environ["MS"] + "/system_one")')
    sw = sw.replace('sets = json.load(open(glob.glob("/kaggle/input/**/sets.json", recursive=True)[0], encoding="utf-8"))',
                    'sets = {"blind": json.load(open(os.environ["MS"] + "/scripts/blind_memory/v2/test.json", encoding="utf-8")), "realtalk": []}')
    sw = sw.replace('OUT = "/kaggle/working"', f"OUT = {w!r}").replace('for set_name in ("blind", "realtalk"):', 'for set_name in ("blind",):')
    (work / "sweep.py").write_text(sw, encoding="utf-8")
    (work / "llm_runner.py").write_text(embedded("LLM_RUNNER"), encoding="utf-8")
    dn = work / "dnli"
    if not (dn / "pairs_dnli_verified_test_full.jsonl").exists():
        dn.mkdir(exist_ok=True)
        sys.path.insert(0, str(ms0 / "system_one"))
        from huggingface_hub import hf_hub_download
        from build_dnli import tidy
        for split in ("test", "verified_test"):
            path = hf_hub_download("xksteven/dialogue_nli", f"dialogue_nli/dialogue_nli/dialogue_nli_{split}.jsonl", repo_type="dataset")
            text = open(path, encoding="utf-8").read()
            try:
                rows = json.loads(text)
            except ValueError:
                rows = [json.loads(line) for line in text.splitlines() if line.strip()]
            with open(dn / f"pairs_dnli_{split}_full.jsonl", "w", encoding="utf-8") as f:
                for i, ex in enumerate(rows):
                    old, new = tidy(ex["sentence2"]), tidy(ex["sentence1"])
                    if len(old) < 8 or len(new) < 8:
                        continue
                    f.write(json.dumps({"id": ex.get("id", f"{split}-{i}"), "source": f"dnli-{split}:{ex['label']}",
                                        "old_text": old, "new_text": new, "old_date": "2025-03-01",
                                        "new_date": "2025-06-01", "label": int(ex["label"] == "negative")}, ensure_ascii=False) + "\n")
    filing = [l for l in open(FILING / "train_filing_rows.jsonl", encoding="utf-8") if l.strip()]
    half = random.Random(20261012).sample(filing, len(filing) // 2)
    (work / "filing_half.jsonl").write_text("".join(half), encoding="utf-8")
    print(f"prepared: filing rows {len(filing)} -> {len(half)}", flush=True)


def clone_for(work: Path, tag: str, v: dict) -> Path:
    ms = work / f"ms_{tag}"
    if ms.exists():
        shutil.rmtree(ms)
    shutil.copytree(work / "ms0", ms)
    tl = ms / "system_one" / "train_laya.py"
    s = tl.read_text(encoding="utf-8")
    old = 'ours = sum(1 for r in hard if r["meta"].get("source") != "dnli")'
    assert old in s
    tl.write_text(s.replace(old, 'ours = sum(1 for r in hard if r["meta"].get("source") != "dnli" and r["meta"]["kind"] not in ("filing", "identity"))'),
                  encoding="utf-8")
    data = ms / "system_one" / "data"
    for f in data.glob("train_*.json"):
        f.unlink()
    for f in sorted(R7.glob("train_r7_*.json")) + [IDS / s for s in v["scen"]]:
        shutil.copy(f, data)
    return ms


def train(work: Path, tag: str, v: dict, smoke: bool) -> Path:
    ms = clone_for(work, tag, v)
    sys1 = ms / "system_one"
    log = work / f"{tag}.log"
    run([PY, "build_train.py"], sys1, log, check=True)
    rows = [sys1 / "data" / "train_rows.jsonl", work / "filing_half.jsonl"] + [IDS / r for r in v["rows"]]
    model = work / "models" / f"laya-memory-{tag}{'-smoke' if smoke else ''}"
    extra = ["--limit", "3000", "--epochs", "1"] if smoke else ["--epochs", "3"]
    t0 = time.time()
    run([PY, "train_laya.py", "--device", "cuda", "--rows", *rows, "--soft-ratio", "2", "--micro-batch", "8",
         "--grad-accum", "4", "--output-dir", model, *extra], sys1, work / f"{tag}_train.log", check=True)
    print(f"{tag}: trained in {time.time() - t0:.0f}s", flush=True)
    items = model / "train_items.pt"
    if items.exists():
        items.unlink()
    return model


def tests(work: Path, tag: str, model: Path) -> None:
    ms = work / f"ms_{tag}"
    if not ms.exists():
        ms = clone_for(work, tag, VARIANTS[tag])
    sys1, log, env = ms / "system_one", work / f"{tag}.log", {"MS": ms.as_posix()}
    run([PY, "blind_pairs.py", "--model", model, "--tag", f"{tag}-clean", "--save-pairs"], sys1, log)
    shutil.copy(work / "llm_runner.py", sys1 / "run_llm_pieces.py")
    run([PY, "run_llm_pieces.py", LME, "--model", model, "--tag", f"{tag}-lme-llm", "--sentences",
         "--files", "data/blind_external/pairs_lme_ku.jsonl"], sys1, log)
    run([PY, work / "ideval.py", model, tag], sys1, log)
    filer = (IDS / "r9_filer.py").read_text(encoding="utf-8").replace("/tmp/ms", ms.as_posix())
    filer = filer.replace('glob.glob("/kaggle/input/**/slots.json", recursive=True)[0]', repr((FILING / "slots.json").as_posix()))
    filer = filer.replace('OUT = "/kaggle/working"', f"OUT = {work.as_posix()!r}")
    (work / f"filer_{tag}.py").write_text(filer, encoding="utf-8")
    run([PY, work / f"filer_{tag}.py", model, tag], sys1, log)
    run([PY, "external_eval.py", "--model", model, "--tag", f"{tag}-dnli", "--batch", "64", "--files",
         work / "dnli" / "pairs_dnli_test_full.jsonl", work / "dnli" / "pairs_dnli_verified_test_full.jsonl"], sys1, log)
    run([PY, work / "sweep.py", model, tag], sys1, log, env=env)
    RESULTS.mkdir(exist_ok=True)
    for f in list(sys1.glob(f"results/blind_*{tag}*")) + list(sys1.glob(f"results/external_{tag}*")) + \
            list(work.glob(f"identity_{tag}_*.txt")) + list(work.glob(f"retired_{tag}_blind.json")) + \
            list(work.glob(f"filing_{tag}.log")):
        shutil.copy(f, RESULTS)
    filed = work / f"filed_{tag}"
    if filed.exists():
        shutil.make_archive(str(RESULTS / f"filed_{tag}"), "gztar", work, f"filed_{tag}")
    print(f"{tag}: tests done; results in {RESULTS}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["r10f", "r10w"])
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--tests-only", action="store_true")
    ap.add_argument("--work", default=str(Path.home() / "primnox_r10b"))
    a = ap.parse_args()
    import torch
    assert torch.cuda.is_available(), "no GPU visible to PyTorch (ROCm build installed?)"
    print(f"GPU: {torch.cuda.get_device_name(0)}; torch {torch.__version__}; hip {getattr(torch.version, 'hip', None)}", flush=True)
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    prepare(work)
    for tag in (["r10f"] if a.smoke else a.variants):
        model = work / "models" / f"laya-memory-{tag}"
        if not a.tests_only:
            model = train(work, tag, VARIANTS[tag], a.smoke)
        if a.smoke:
            lines = [l for l in open(work / f"{tag}_train.log", encoding="utf-8", errors="replace") if "step" in l]
            print("smoke done; last step lines:", *lines[-3:], sep="\n  ")
            print("full run estimate: seconds per 100 steps x 114 (3 epochs of ~30k items / 8) per variant, + ~1.5 h tests")
            return
        tests(work, tag, model)


if __name__ == "__main__":
    main()
