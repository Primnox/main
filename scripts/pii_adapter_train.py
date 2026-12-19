"""Train a LoRA adapter that teaches the PII model romanised non-English text.

A PLUGIN, NOT A REPLACEMENT. The alternative was swapping the detector, and
nothing on offer fits: measured against the shipped model's 736 MB (183.9M
params, fp32),

    ai4privacy ModernBERT   ~150M   ~600 MB   MIT, but a Llama licence overlay
    Piiranha                ~300M   1.1 GB    CC-BY-NC-ND — cannot ship at all
    GLiNER2-PII             ~205M   4-6 GB    Apache, no Hindi
    OpenMed multilingual     1.4B   ~2.8 GB   "50M active" is compute, not RAM

and none of them is trained on romanised Hindi either, because no public
dataset declares `hi-Latn`. An adapter costs a few MB of weights on top of a
model that already tokenizes these scripts with zero [UNK], and leaves the base
detector untouched for everything it already gets right.

WHAT IS FROZEN AND WHAT IS NOT. LoRA on the encoder's attention projections,
plus the classifier head — the head has to move because the decision being
corrected IS the head's, and rank-8 updates to attention alone would be asking
the model to re-weight evidence it is not allowed to relabel.

IT DOES NOT NEED A GPU. This used to say 70 seconds per step on CPU, and that
was the dtype, not the CPU: the vendored model in backend/models/pii is stored
fp16, transformers loads a checkpoint in its stored dtype, and fp16 on CPU is
pathologically slow. Loaded fp32 (pii_model.load_model), a batch of 16 is about
2 seconds on 4 cores — two epochs over the corpus is a run of an hour or two,
not a day. On a CUDA device it is minutes.

Usage:
    python scripts/pii_adapter_data.py          # only if data/ is empty
    python scripts/pii_adapter_train.py --epochs 2 --batch 16
    python scripts/pii_adapter_eval.py --adapter backend/models/pii-adapter ...

Then evaluate before trusting it (pii_adapter_eval.py) — a model that has
learned "greetings are never names" too well will start leaking the short
real ones (Li, Xi, Wu, Bo), and one trained only on romanised text has nothing
holding English still. The eval checks both.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import re
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from pii_model import BASE_MODEL, load_model  # noqa: E402

MAX_LEN = 256
_FIRST_RUN = re.compile(r"\w+")


def load_rows(path: pathlib.Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def encode(rows: list[dict], tokenizer, label2id: dict[str, int]) -> list[dict]:
    """Character spans -> BIO token labels, via the tokenizer's own offsets.

    Offset mapping rather than word splitting: the model is SentencePiece, so
    "Aniketh" is three pieces and any word-level alignment would have to guess
    where they start. The offsets are the ground truth the tokenizer itself
    used, so a span lands on exactly the pieces it covers.

    WHICH PIECES ARE B- AND WHICH ARE I- follows the base model, not the
    textbook. Measured on its raw output, every piece up to the end of the
    span's first run of letters/digits is B-, everything after is I-:

        A·nike·th            B B B          (not B I I)
        +·91 98·765 432·10   B B I I I I
        221·B Baker Street   B B | B I
        12·:·11 PM           B I I I
        came·lia·.·m·@·...   B B I I I ...

    Labelling "nike" I- would teach the model a different scheme as a side
    effect of teaching it about greetings — and the mirror's score gates read
    the aggregated entity, whose score is computed differently for a B-B-B run
    than for a B-I-I one. The adapter should change WHAT is PII, not that.
    """
    out: list[dict] = []
    dropped = 0
    for row in rows:
        text = row["text"]
        enc = tokenizer(text, truncation=True, max_length=MAX_LEN,
                        return_offsets_mapping=True)
        offsets = enc["offset_mapping"]
        labels = [0] * len(offsets)          # 0 == "O"
        ok = True
        for span in row["spans"]:
            begin, finish, label = span["start"], span["end"], span["label"]
            b_id = label2id.get(f"B-{label}")
            # SEX and ORDINALDIRECTION have a B- tag and no I- tag in this
            # model — it only ever emits them as one piece. Requiring both used
            # to drop every row containing one (530 of them, among them every
            # "mera ling M hai"); a continuation piece takes the B- tag, which
            # is the only thing the model could have said there.
            i_id = label2id.get(f"I-{label}", b_id)
            if b_id is None:
                ok = False
                break
            run = _FIRST_RUN.search(text, begin, finish)
            b_until = run.end() if run else begin + 1
            first = True
            for idx, (start, end) in enumerate(offsets):
                if end <= start:             # special token
                    continue
                if start >= finish or end <= begin:
                    continue
                piece_start = max(start, begin)
                while piece_start < end - 1 and text[piece_start].isspace():
                    piece_start += 1
                labels[idx] = b_id if (first or piece_start < b_until) else i_id
                first = False
            if first:                        # span fell outside the window
                ok = False
                break
        if not ok:
            dropped += 1
            continue
        for idx, (start, end) in enumerate(offsets):
            if end <= start:
                labels[idx] = -100           # ignored by the loss
        out.append({"input_ids": enc["input_ids"],
                    "attention_mask": enc["attention_mask"],
                    "labels": labels})
    if dropped:
        print(f"  dropped {dropped} rows whose spans did not survive tokenization")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/pii_adapter.jsonl")
    ap.add_argument("--out", default="backend/models/pii-adapter")
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args()

    import torch
    from torch.utils.data import DataLoader
    from transformers import AutoConfig, DataCollatorForTokenClassification
    from peft import LoraConfig, get_peft_model, TaskType

    random.seed(args.seed)
    torch.manual_seed(args.seed)

    rows = load_rows(ROOT / args.data)
    print("corpus rows:", len(rows))

    model, tokenizer = load_model()          # fp32 — see the module docstring
    config = AutoConfig.from_pretrained(BASE_MODEL)
    label2id = {name: int(idx) for idx, name in config.id2label.items()}

    encoded = encode(rows, tokenizer, label2id)
    random.shuffle(encoded)
    split = max(1, int(len(encoded) * 0.05))
    holdout, train_rows = encoded[:split], encoded[split:]
    print("train %d | holdout %d" % (len(train_rows), len(holdout)))

    lora = LoraConfig(
        task_type=TaskType.TOKEN_CLS,
        r=args.rank,
        lora_alpha=args.rank * 2,
        lora_dropout=0.05,
        bias="none",
        # DeBERTa-v2 names its projections query_proj/key_proj/value_proj.
        target_modules=["query_proj", "key_proj", "value_proj"],
        # The head moves too — see the module docstring.
        modules_to_save=["classifier"],
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()

    collate = DataCollatorForTokenClassification(tokenizer)
    loader = DataLoader(train_rows, batch_size=args.batch, shuffle=True,
                        collate_fn=collate)
    optimiser = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=args.lr)
    steps = int(len(loader) * args.epochs)
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimiser, max_lr=args.lr, total_steps=max(steps, 1), pct_start=0.1)

    out_dir = ROOT / args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    def save() -> None:
        # Adapter weights and config only. The tokenizer is the base model's,
        # unchanged, and copying it here would be 10 MB of duplicate.
        model.save_pretrained(str(out_dir))

    model.train()
    step = 0
    done = False
    started = time.time()
    for epoch in range(int(args.epochs) + 1):
        if done:
            break
        for batch in loader:
            loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(
                [p for p in model.parameters() if p.requires_grad], 1.0)
            optimiser.step()
            schedule.step()
            optimiser.zero_grad()
            step += 1
            if step % 25 == 0:
                print("  step %4d/%d  loss %.4f  %.0fs" % (step, steps, loss.item(),
                                                          time.time() - started), flush=True)
            if step >= steps:
                done = True
                break
        save()  # every epoch, so a run that dies late is not a run lost
        # ...and each epoch kept on its own, so the eval can pick the epoch
        # that passes rather than whichever came last.
        kept = out_dir.parent / f"{out_dir.name}-epoch{epoch + 1}"
        model.save_pretrained(str(kept))
        print(f"  epoch {epoch + 1} saved -> {out_dir} and {kept}", flush=True)
        model.train()

    model.eval()
    correct = total = 0
    with torch.no_grad():
        for batch in DataLoader(holdout, batch_size=args.batch, collate_fn=collate):
            logits = model(**batch).logits.argmax(-1)
            mask = batch["labels"] != -100
            correct += (logits[mask] == batch["labels"][mask]).sum().item()
            total += mask.sum().item()
    print("holdout token accuracy: %.4f (%d tokens)" % (correct / max(total, 1), total))

    save()
    size = sum(f.stat().st_size for f in out_dir.rglob("*") if f.is_file())
    print("saved adapter -> %s  (%.1f MB)" % (out_dir, size / 1e6))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
