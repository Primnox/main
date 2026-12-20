"""More replay: ai4privacy sentences labelled by the CURRENT model, for nym.

nym starts with an empty head, so everything the DeBERTa model already gets
right in English and the European languages has to be taught to it, and the
replay slice in data/pii_adapter.jsonl (~7,900 rows) was not enough: round 2
leaked 8 more of 1,138 English gold values than the current model, almost all
of them the rare multicultural names and places ai4privacy is full of.

This takes rows from FURTHER into the same stream pii_adapter_data.py reads.
That script, per language, takes its replay rows first and then its gold eval
rows, so the first (replay + gold) rows of each language are skipped here, and
any row whose text is in data/pii_eval.jsonl, or that holds a held-out or
red-team value (pii_synth/build.held_out_terms), is dropped as well.

    python scripts/pii_replay_more.py --en 12000 --other 2000 --out data/pii_replay_more.jsonl
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "pii_synth"))
sys.path.insert(0, str(ROOT / "backend"))

LANGS = ["en", "fr", "de", "es", "it", "nl"]
# What pii_adapter_data.py consumed per language: replay, then gold eval.
CONSUMED = {"en": 3000 + 400, "fr": 400 + 100, "de": 400 + 100, "es": 400 + 100,
            "it": 400 + 100, "nl": 400 + 100}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--en", type=int, default=12000)
    ap.add_argument("--other", type=int, default=2000)
    ap.add_argument("--lower", type=float, default=0.3, help="share of English rows also copied lowercase")
    ap.add_argument("--margin", type=int, default=200, help="extra rows skipped past the consumed ones")
    ap.add_argument("--out", default="data/pii_replay_more.jsonl")
    args = ap.parse_args()

    from datasets import load_dataset
    from build import HeldOut, held_out_terms
    from pii_adapter_data import replay_rows
    from pii_model import load_pipeline

    eval_texts = {json.loads(l)["text"] for l in (ROOT / "data" / "pii_eval.jsonl").read_text(encoding="utf-8").splitlines()}
    held = HeldOut(held_out_terms())
    want = {l: (args.en if l == "en" else args.other) for l in LANGS}
    seen = collections.Counter()
    taken: list[tuple[str, str]] = []
    dropped = collections.Counter()
    stream = load_dataset("ai4privacy/open-pii-masking-500k-ai4privacy", split="train", streaming=True)
    for record in stream:
        lang = str(record.get("language", "")).lower()
        if lang not in want:
            continue
        seen[lang] += 1
        if seen[lang] <= CONSUMED[lang] + args.margin:
            continue
        if sum(1 for _, l in taken if l == lang) >= want[lang]:
            if all(sum(1 for _, l in taken if l == x) >= want[x] for x in LANGS):
                break
            continue
        text = record.get("source_text") or ""
        if not text or text in eval_texts:
            dropped["eval_text"] += 1
            continue
        if held.hit(text):
            dropped["held_out_value"] += 1
            continue
        taken.append((text, lang))
        if len(taken) % 2000 == 0:
            print(f"  {len(taken)} rows", flush=True)
    print(f"taken {collections.Counter(l for _, l in taken)}; dropped {dict(dropped)}", flush=True)

    pipe = load_pipeline()                       # the current model, PII_MODEL unset
    n_lower = int(args.en * args.lower)
    rows = replay_rows(pipe, taken, n_lower)
    out = ROOT / args.out
    with out.open("w", encoding="utf-8") as fh:
        for r in rows:
            r["kind"] = r["kind"].replace("replay", "replay_more")
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
