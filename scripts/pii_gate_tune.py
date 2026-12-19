"""Check the mirror's per-label score gates against a new model's scores.

    PII_MODEL=backend/models/pii-nym-onnx python scripts/pii_gate_tune.py

A gate (mirror._NER_MIN_SCORE_BY_LABEL, default _NER_MIN_SCORE) was measured
on the DeBERTa model's scores. A new model is calibrated differently, so for
every gated label this reads, on data/pii_synth/val.jsonl (never the red team
or the held-out eval, which stay exams):

  - the scores of entities that hit a gold span of that label (true)
  - the scores of entities that hit no gold span at all (spurious)

and reports how many true entities each gate would throw away. A gate that
drops more than --max-drop of a label's true entities is printed as a
proposal: the score that keeps all but that fraction. Gates are only ever
proposed LOWER: a leak ships PII to a provider, a spurious placeholder is
rehydrated before the user sees it (mirror.py's comment on _NER_MIN_SCORE).
"""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--val", default="data/pii_synth/val.jsonl")
    ap.add_argument("--limit", type=int, default=3000)
    ap.add_argument("--max-drop", type=float, default=0.01)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    from pii_model import load_pipeline
    from primnox2.privacy import mirror

    pipe = load_pipeline()
    rows = [json.loads(l) for l in (ROOT / args.val).read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = rows[:args.limit]
    true = collections.defaultdict(list)
    spurious = collections.defaultdict(list)
    for i in range(0, len(rows), 32):
        batch = rows[i:i + 32]
        for row, ents in zip(batch, pipe([r["text"] for r in batch], batch_size=32)):
            for e in ents:
                label = e["entity_group"].upper()
                hit = [s for s in row["spans"] if s["start"] < e["end"] and e["start"] < s["end"]]
                if any(s["label"] == label for s in hit):
                    true[label].append(float(e["score"]))
                elif not hit:
                    spurious[label].append(float(e["score"]))

    gates = dict(mirror._NER_MIN_SCORE_BY_LABEL)
    report = {}
    print(f"{'label':22s} {'gate':>5s} {'true':>6s} {'dropped':>8s} {'spurious':>8s} {'kept':>6s}  proposal")
    for label in sorted(set(true) | set(gates)):
        gate = gates.get(label, mirror._NER_MIN_SCORE)
        t = sorted(true.get(label, []))
        sp = spurious.get(label, [])
        dropped = sum(x < gate for x in t)
        kept_sp = sum(x >= gate for x in sp)
        proposal = None
        if t and dropped / len(t) > args.max_drop:
            proposal = round(max(0.0, t[int(len(t) * args.max_drop)] - 0.005), 3)
            proposal = min(proposal, gate)
        report[label] = {"gate": gate, "true": len(t), "dropped": dropped,
                         "spurious": len(sp), "spurious_kept": kept_sp, "proposal": proposal}
        print(f"{label:22s} {gate:5.2f} {len(t):6d} {dropped:8d} {len(sp):8d} {kept_sp:6d}  "
              f"{proposal if proposal is not None else ''}")
    if args.out:
        pathlib.Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
