"""Train the "safe to send?" classifier and compare it with two baselines.

Run in the ROCm venv (a CPU run is far slower):
  C:/project/.worktrees/memory-system/system_one/.venv-rocm/Scripts/python.exe scripts/privacy_model/train.py --model BAAI/bge-small-en-v1.5

Writes models/<name>/ (weights + labels.json) and results/<name>.json.
Reports, for the scenario-held-out test and the hand-written hard test:
accuracy, per-class recall, how many LOCAL messages would have been sent to the
cloud (the worst error), and how many harmless messages would have been held back.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from transformers import AutoModelForSequenceClassification, AutoTokenizer

HERE = Path(__file__).parent
DATA = HERE / "data"
LABELS = ["send", "scrub", "local"]


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def report(name: str, gold: list[str], pred: list[str]) -> dict:
    n = len(gold)
    acc = sum(g == p for g, p in zip(gold, pred)) / n
    recall = {}
    for lab in LABELS:
        idx = [i for i, g in enumerate(gold) if g == lab]
        recall[lab] = round(sum(pred[i] == lab for i in idx) / max(1, len(idx)), 3)
    local_leaked = sum(1 for g, p in zip(gold, pred) if g == "local" and p == "send")
    local_total = sum(1 for g in gold if g == "local")
    over_blocked = sum(1 for g, p in zip(gold, pred) if g == "send" and p != "send")
    send_total = sum(1 for g in gold if g == "send")
    out = {"n": n, "accuracy": round(acc, 3), "recall": recall,
           "local_sent_to_cloud": f"{local_leaked}/{local_total}",
           "send_held_back": f"{over_blocked}/{send_total}"}
    print(f"  {name}: {json.dumps(out)}", flush=True)
    return out


def predict(model, tok, texts: list[str], device: str, batch: int = 64) -> list[str]:
    model.eval()
    out: list[str] = []
    with torch.no_grad():
        for i in range(0, len(texts), batch):
            enc = tok(texts[i:i + batch], truncation=True, max_length=160, padding=True, return_tensors="pt").to(device)
            out += [LABELS[j] for j in model(**enc).logits.argmax(-1).tolist()]
    return out


def mirror_baseline(texts: list[str]) -> list[str]:
    """The current rule + NER Privacy Mirror has no 'keep local' output: it can
    only say whether it would redact. Redacts -> scrub, nothing -> send."""
    import os
    import sys
    sys.path.insert(0, str(HERE.parents[1] / "backend"))
    from primnox2.privacy import mirror
    ok = mirror.ensure_model_ready(timeout=120.0)
    print(f"  (mirror model ready: {ok})", flush=True)
    return ["scrub" if mirror.redact_text(t) != t else "send" for t in texts]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--name", default="")
    ap.add_argument("--no-mirror", action="store_true")
    args = ap.parse_args()
    name = args.name or args.model.split("/")[-1]
    random.seed(7), np.random.seed(7), torch.manual_seed(7)

    train, val, test = (load(DATA / f"{s}.jsonl") for s in ("train", "val", "test"))
    hard = load(HERE / "hard_test.jsonl")
    print(f"train {len(train)}  val {len(val)}  test {len(test)}  hard {len(hard)}", flush=True)
    results: dict = {"model": args.model}

    print("baseline: TF-IDF + logistic regression", flush=True)
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, analyzer="char_wb")
    clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(
        vec.fit_transform([x["text"] for x in train]), [x["label"] for x in train])
    for tag, ds in (("test", test), ("hard", hard)):
        results[f"tfidf_{tag}"] = report(tag, [x["label"] for x in ds], list(clf.predict(vec.transform([x["text"] for x in ds]))))

    if not args.no_mirror:
        print("baseline: current Privacy Mirror (redacts or not)", flush=True)
        for tag, ds in (("test", test), ("hard", hard)):
            results[f"mirror_{tag}"] = report(tag, [x["label"] for x in ds], mirror_baseline([x["text"] for x in ds]))

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"fine-tuning {args.model} on {device}", flush=True)
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForSequenceClassification.from_pretrained(args.model, num_labels=3).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    steps = args.epochs * ((len(train) + args.batch - 1) // args.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=steps, pct_start=0.1)
    # A leaked LOCAL message costs more than an unneeded scrub, so it weighs more.
    weights = torch.tensor([1.0, 1.0, 1.6], device=device)
    y_all = torch.tensor([LABELS.index(x["label"]) for x in train])
    best, best_state, t0 = -1.0, None, time.time()
    for epoch in range(args.epochs):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        total = 0.0
        for i in range(0, len(order), args.batch):
            idx = order[i:i + args.batch]
            enc = tok([train[j]["text"] for j in idx], truncation=True, max_length=160,
                      padding=True, return_tensors="pt").to(device)
            loss = torch.nn.functional.cross_entropy(model(**enc).logits, y_all[idx].to(device), weight=weights)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            total += loss.item() * len(idx)
        pv = predict(model, tok, [x["text"] for x in val], device)
        acc = sum(p == x["label"] for p, x in zip(pv, val)) / len(val)
        print(f"  epoch {epoch + 1}: loss {total / len(train):.4f}  val acc {acc:.3f}  ({time.time() - t0:.0f}s)", flush=True)
        if acc >= best:
            best, best_state = acc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    results["train_seconds"] = round(time.time() - t0)

    print("fine-tuned model", flush=True)
    for tag, ds in (("test", test), ("hard", hard)):
        gold = [x["label"] for x in ds]
        pred = predict(model, tok, [x["text"] for x in ds], device)
        results[f"model_{tag}"] = report(tag, gold, pred)
        if tag == "hard":
            for x, p in zip(ds, pred):
                if p != x["label"]:
                    print(f"    WRONG gold={x['label']} pred={p}: {x['text'][:110]}", flush=True)

    out_dir = HERE / "models" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out_dir)
    tok.save_pretrained(out_dir)
    (out_dir / "labels.json").write_text(json.dumps(LABELS))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{name}.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print("saved", out_dir)


if __name__ == "__main__":
    main()
