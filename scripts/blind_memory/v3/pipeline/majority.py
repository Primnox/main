"""Settle every label by majority of three: the writer and two auditors from other models.
python majority.py <part> <labels1.json> <labels2.json>  -> <part>/adjudicated.json

A supersession pair stands if two of three put it there. An answer set is, id by id,
what two of three included. The result is re-checked with the writers' validator,
and every change from the writer's labels is counted (ids only, never text).
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from drive import parse, reconcile, validate

HERE = Path(__file__).resolve().parent


def load_labels(p: Path) -> dict:
    raw = p.read_text(encoding="utf-8")
    data = json.loads(raw) if raw.lstrip().startswith("{") else parse(raw)
    return {x["scenario"]: x for x in data["labels"]}


def main(part: str, l1: Path, l2: Path) -> None:
    scs = json.loads((HERE / part / "final.json").read_text(encoding="utf-8"))
    a1, a2 = load_labels(l1), load_labels(l2)
    changes = Counter()
    out = []
    for sc in scs:
        x1, x2 = a1.get(sc["scenario"], {}), a2.get(sc["scenario"], {})
        sc = json.loads(json.dumps(sc))
        for s in sc["statements"]:
            votes = Counter(s["replaces"])
            votes.update((x1.get("replaces") or {}).get(s["id"]) or [])
            votes.update((x2.get("replaces") or {}).get(s["id"]) or [])
            new = sorted((o for o, v in votes.items() if v >= 2), key=lambda i: int(i[1:]))
            changes["pairs dropped"] += len(set(s["replaces"]) - set(new))
            changes["pairs added"] += len(set(new) - set(s["replaces"]))
            s["replaces"] = new
        for q in sc["questions"]:
            votes = Counter(q["answer_ids"])
            votes.update((x1.get("answers") or {}).get(q["id"]) or [])
            votes.update((x2.get("answers") or {}).get(q["id"]) or [])
            new = sorted((i for i, v in votes.items() if v >= 2), key=lambda i: int(i[1:]))
            if set(new) != set(q["answer_ids"]):
                changes[f"{q['type']} answer sets changed"] += 1
            q["answer_ids"] = new
        changes["answer ids dropped to match the voted updates"] += reconcile(sc)
        out.append(sc)
    errs = validate({"scenarios": out}, len(out), "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    errs = [e for e in errs if "banned" not in e and "updates (want" not in e]
    (HERE / part / "adjudicated.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / part / "adjudicated_problems.txt").write_text("\n".join(errs) + "\n", encoding="utf-8")
    pairs = sum(len(s["replaces"]) for sc in out for s in sc["statements"])
    print(f"{part}: majority of 3 -> {pairs} supersession pairs; changes from the writer: {dict(changes) or 'none'}; "
          f"consistency problems after the vote: {len(errs)}")
    for e in errs:
        print("   - " + e)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
