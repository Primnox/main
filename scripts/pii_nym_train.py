"""Train nym (mmBERT, multilingual) to emit the Privacy Mirror's own labels.

nym ships its own 40-label scheme. The mirror is built around the ai4privacy
labels of the current model (_REDACT_LABELS, the per-label score gates,
_NEVER_SCRUB), so instead of mapping one scheme onto the other, nym gets a
FRESH token-classification head with exactly the current model's 111 BIO
labels, in the same order. The mirror then needs no label changes at all.

What trains:
  - the new classifier head, and ModernBERT's prediction `head` under it, in full
  - LoRA (rank --rank) on every attention and MLP projection of the encoder.
    The head starts from nothing, so the encoder has to move further than it
    did for the DeBERTa adapter (attention only, rank 8).
Then merge_and_unload(): the output is an ordinary model folder.

Tagging scheme: the base model's B-B-B (pii_adapter_train.encode), so the
mirror's aggregation and score gates see spans built the way they were tuned.

Data, in this order of weight:
  data/pii_synth/train.jsonl  the generator (LLM templates + edge_cases.py)
  data/pii_adapter.jsonl      the earlier corpus: romanised Hindi/Telugu, and
                              ~5,900 English/European rows labelled BY THE
                              CURRENT MODEL - the replay that teaches nym what
                              the mirror already gets right
Validation: data/pii_synth/val.jsonl (templates never seen in training).

    python scripts/pii_nym_train.py --epochs 3 --batch 32 --out backend/models/pii-nym
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pii_adapter_train import encode, load_rows  # noqa: E402

NYM = "Wismut/nym-pii-multilingual"
LABEL_SOURCE = "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2"


def span_f1(pred_rows: list[list[int]], gold_rows: list[list[int]], id2label: dict[int, str]):
    """Entity-level F1 by label over token tags (B starts, I/B-continuation of the
    same label extends). Coarse, but it compares runs, not single tokens."""
    def spans(tags):
        out, cur = set(), None
        for i, t in enumerate(tags):
            if t == -100:
                continue
            name = id2label[t]
            lab = name.split("-", 1)[-1] if name != "O" else None
            if lab and cur and cur[2] == lab and (name.startswith("I-") or i == cur[1] + 1):
                cur = (cur[0], i, lab)
                continue
            if cur:
                out.add(cur)
            cur = (i, i, lab) if lab else None
        if cur:
            out.add(cur)
        return out
    tp = collections.Counter(); fp = collections.Counter(); fn = collections.Counter()
    for p, g in zip(pred_rows, gold_rows):
        p = [pp if gg != -100 else -100 for pp, gg in zip(p, g)]
        ps, gs = spans(p), spans(g)
        for s in ps & gs:
            tp[s[2]] += 1
        for s in ps - gs:
            fp[s[2]] += 1
        for s in gs - ps:
            fn[s[2]] += 1
    labels = set(tp) | set(fp) | set(fn)
    per = {}
    for l in labels:
        prec = tp[l] / max(1, tp[l] + fp[l]); rec = tp[l] / max(1, tp[l] + fn[l])
        per[l] = {"p": round(prec, 3), "r": round(rec, 3), "f1": round(2 * prec * rec / max(1e-9, prec + rec), 3),
                  "n": tp[l] + fn[l]}
    T, P, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    micro = 2 * T / max(1, 2 * T + P + N)
    return round(micro, 4), per


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=NYM)
    ap.add_argument("--data", nargs="+", default=["data/pii_synth/train.jsonl", "data/pii_adapter.jsonl"])
    ap.add_argument("--val", default="data/pii_synth/val.jsonl")
    ap.add_argument("--out", default="backend/models/pii-nym")
    ap.add_argument("--epochs", type=float, default=3.0)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--head-lr", type=float, default=1e-3)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=256)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--fp16", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="rows, for a smoke run")
    ap.add_argument("--replay-weight", type=int, default=2,
                    help="times each base-model-labelled replay row is seen per epoch; round 1 "
                         "(weight 1) lost ground on French/Italian/Spanish gold")
    args = ap.parse_args()

    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoConfig, AutoModelForTokenClassification, AutoTokenizer, DataCollatorForTokenClassification
    from peft import LoraConfig, TaskType, get_peft_model

    import pii_adapter_train
    pii_adapter_train.MAX_LEN = args.max_len

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    src = AutoConfig.from_pretrained(LABEL_SOURCE)
    id2label = {int(k): v for k, v in src.id2label.items()}
    label2id = {v: k for k, v in id2label.items()}
    print(f"labels: {len(id2label)} (from {LABEL_SOURCE})")

    tok = AutoTokenizer.from_pretrained(args.base)
    model = AutoModelForTokenClassification.from_pretrained(
        args.base, num_labels=len(id2label), id2label=id2label, label2id=label2id,
        ignore_mismatched_sizes=True, dtype=torch.float32)
    # ModernBERT has no global attention flash kernel on a T4; sdpa is the default.

    rows = []
    for path in args.data:
        r = load_rows(ROOT / path)
        print(f"  {path}: {len(r)} rows")
        rows += r
    replay = [r for r in rows if str(r.get("kind", "")).startswith("replay")]
    rows += replay * max(0, args.replay_weight - 1)
    print(f"  replay rows {len(replay)} x{args.replay_weight}")
    if args.limit:
        random.shuffle(rows)
        rows = rows[:args.limit]
    val_rows = load_rows(ROOT / args.val) if (ROOT / args.val).exists() else []
    if args.limit:
        val_rows = val_rows[:max(50, args.limit // 10)]

    t0 = time.time()
    train = encode(rows, tok, label2id)
    val = encode(val_rows, tok, label2id)
    print(f"encoded train {len(train)} | val {len(val)} in {time.time() - t0:.0f}s")

    targets = sorted({n.split(".")[-1] for n, m in model.named_modules()
                      if isinstance(m, torch.nn.Linear) and ".layers." in n})
    print("LoRA targets:", targets)
    lora = LoraConfig(task_type=TaskType.TOKEN_CLS, r=args.rank, lora_alpha=args.rank * 2,
                      lora_dropout=0.05, bias="none", target_modules=targets,
                      modules_to_save=["classifier", "head"])
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    model.to(device)

    collate = DataCollatorForTokenClassification(tok)
    g = torch.Generator().manual_seed(args.seed)
    loader = DataLoader(train, batch_size=args.batch, shuffle=True, collate_fn=collate, generator=g)
    head_params = [p for n, p in model.named_parameters() if p.requires_grad and "modules_to_save" in n]
    other = [p for n, p in model.named_parameters() if p.requires_grad and "modules_to_save" not in n]
    opt = torch.optim.AdamW([{"params": other, "lr": args.lr}, {"params": head_params, "lr": args.head_lr}],
                            weight_decay=0.01)
    steps = max(1, int(len(loader) * args.epochs))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=[args.lr, args.head_lr], total_steps=steps, pct_start=0.06)
    use_amp = args.fp16 and device == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    def evaluate() -> dict:
        model.eval()
        preds, golds = [], []
        with torch.no_grad():
            for batch in DataLoader(val, batch_size=64, collate_fn=collate):
                batch = {k: v.to(device) for k, v in batch.items()}
                with torch.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                    logits = model(**{k: v for k, v in batch.items() if k != "labels"}).logits
                for p, gl in zip(logits.argmax(-1).tolist(), batch["labels"].tolist()):
                    preds.append(p); golds.append(gl)
        model.train()
        micro, per = span_f1(preds, golds, id2label)
        return {"micro_f1": micro, "per_label": per}

    model.train()
    step, started, nan_strikes = 0, time.time(), 0
    history = []
    done = False
    epoch = 0
    while not done:
        epoch += 1
        for batch in loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                loss = model(**batch).loss
            if not torch.isfinite(loss):
                nan_strikes += 1
                opt.zero_grad()
                if use_amp and nan_strikes >= 3:
                    print("  loss is not finite under fp16: falling back to fp32", flush=True)
                    use_amp = False
                    scaler = torch.amp.GradScaler("cuda", enabled=False)
                continue
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            opt.zero_grad()
            step += 1
            if step % 50 == 0:
                print(f"  step {step}/{steps}  loss {loss.item():.4f}  {time.time() - started:.0f}s", flush=True)
            if step >= steps:
                done = True
                break
        res = evaluate()
        history.append({"epoch": epoch, "step": step, "val_micro_f1": res["micro_f1"]})
        print(f"  epoch {epoch}: val span micro-F1 {res['micro_f1']}", flush=True)

    res = evaluate()
    merged = model.merge_and_unload()
    merged.save_pretrained(str(out_dir), safe_serialization=True)
    tok.save_pretrained(str(out_dir))
    (out_dir / "training.json").write_text(json.dumps({
        "base": args.base, "label_source": LABEL_SOURCE, "args": vars(args), "history": history,
        "val": res, "train_rows": len(train), "val_rows": len(val),
        "seconds": round(time.time() - started)}, indent=1), encoding="utf-8")
    worst = sorted(((v["f1"], k, v["n"]) for k, v in res["per_label"].items() if v["n"] >= 20))[:10]
    print("val micro-F1", res["micro_f1"], "| weakest labels:", worst)
    size = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
    print(f"saved merged model -> {out_dir} ({size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
