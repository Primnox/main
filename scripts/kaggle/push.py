"""Upload the files the nym kernel needs as a private Kaggle dataset, then
push and start the kernel.

    python scripts/kaggle/push.py --user <kaggle-username> [--train-args "--epochs 3"]

Needs the Kaggle CLI signed in (KAGGLE_API_TOKEN or ~/.kaggle). Only these
files leave the machine: the PII scripts, the mirror module, and the data
under data/ that the scripts read. All of it is synthetic or public.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
FILES = [
    "scripts/pii_model.py", "scripts/pii_adapter_train.py", "scripts/pii_adapter_eval.py",
    "scripts/pii_redteam.py", "scripts/pii_edge_cases.py", "scripts/pii_nym_train.py",
    "scripts/pii_synth", "backend/primnox2/__init__.py", "backend/primnox2/privacy",
    "backend/bench_scrubber.py", "data/pii_eval.jsonl", "data/pii_adapter.jsonl",
    "data/pii_synth/train.jsonl", "data/pii_synth/val.jsonl", "data/pii_replay_more.jsonl",
]
KAGGLE = [sys.executable, str(ROOT / "scripts" / "kaggle" / "kgl.py")]


def run(args: list[str]) -> None:
    print("$", " ".join(args), flush=True)
    subprocess.run(args, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--dataset", default="primnox-pii-bundle")
    ap.add_argument("--kernel", default="primnox-nym-train")
    ap.add_argument("--train-args", default="--epochs 3 --batch 32")
    ap.add_argument("--skip-data", action="store_true")
    args = ap.parse_args()

    tmp = pathlib.Path(tempfile.mkdtemp())
    if not args.skip_data:
        ds = tmp / "ds"
        bundle = ds / "bundle"
        for f in FILES:
            src = ROOT / f
            if not src.exists():
                print(f"  (not built, skipped: {f})")
                continue
            dst = bundle / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(src, dst)
        (ds / "dataset-metadata.json").write_text(json.dumps({
            "title": args.dataset, "id": f"{args.user}/{args.dataset}",
            "licenses": [{"name": "other"}]}))
        exists = subprocess.run(KAGGLE + ["datasets", "status", f"{args.user}/{args.dataset}"],
                                capture_output=True, text=True).returncode == 0
        if exists:
            run(KAGGLE + ["datasets", "version", "-p", str(ds), "-m", "update", "-r", "zip", "-q"])
        else:
            run(KAGGLE + ["datasets", "create", "-p", str(ds), "-r", "zip", "-q"])
        # A kernel pushed while the new version is still processing runs on the
        # old one (or, for a new dataset, with no data at all): wait for "ready".
        import time
        time.sleep(10)
        for _ in range(80):
            status = subprocess.run(KAGGLE + ["datasets", "status", f"{args.user}/{args.dataset}"],
                                    capture_output=True, text=True).stdout.strip().splitlines()
            if status and status[-1].strip() == "ready":
                break
            time.sleep(15)
        else:
            raise SystemExit("the dataset never became ready; push the kernel with --skip-data later")

    kd = tmp / "kernel"
    kd.mkdir()
    code = (ROOT / "scripts" / "kaggle" / "nym_kernel.py").read_text().replace("{TRAIN_ARGS}", args.train_args)
    (kd / "nym_kernel.py").write_text(code)
    (kd / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{args.user}/{args.kernel}", "title": args.kernel, "code_file": "nym_kernel.py",
        "language": "python", "kernel_type": "script", "is_private": True,
        "enable_gpu": True, "enable_internet": True, "machine_shape": "NvidiaTeslaT4",
        "dataset_sources": [f"{args.user}/{args.dataset}"],
        "competition_sources": [], "kernel_sources": [], "model_sources": []}))
    run(KAGGLE + ["kernels", "push", "-p", str(kd)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
