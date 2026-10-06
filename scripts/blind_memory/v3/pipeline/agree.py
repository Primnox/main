"""Writer-vs-auditor label agreement.  python agree.py <part> <labels.json> [auditor-name]

Prints supersession-pair agreement and answer-set agreement (aggregates, plus per
question type), and writes the disagreement list next to the labels file. The
disagreements name ids only, never the text, so reading them does not read the set.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from drive import parse

HERE = Path(__file__).resolve().parent


def agree(part: str, labels_path: Path, who: str) -> str:
    scs = json.loads((HERE / part / "final.json").read_text(encoding="utf-8"))
    raw = labels_path.read_text(encoding="utf-8")
    labels = parse(raw) if not raw.lstrip().startswith("{") else json.loads(raw)
    lab = {x["scenario"]: x for x in labels["labels"]}
    pw = pa = both = 0
    qa = Counter()
    qn = Counter()
    dis = []
    for sc in scs:
        a = lab.get(sc["scenario"])
        if not a:
            dis.append(f"{sc['scenario']}: auditor skipped this scenario")
            continue
        w = {(o, s["id"]) for s in sc["statements"] for o in s["replaces"]}
        r = {(o, sid) for sid, olds in a.get("replaces", {}).items() for o in (olds or [])}
        pw += len(w); pa += len(r); both += len(w & r)
        dis += [f"{sc['scenario']}: writer only   {n} replaces {o}" for o, n in sorted(w - r)]
        dis += [f"{sc['scenario']}: auditor only  {n} replaces {o}" for o, n in sorted(r - w)]
        for q in sc["questions"]:
            qn[q["type"]] += 1
            got = a.get("answers", {}).get(q["id"])
            if got is not None and set(got) == set(q["answer_ids"]):
                qa[q["type"]] += 1
            else:
                dis.append(f"{sc['scenario']}: {q['id']} ({q['type']}) writer {sorted(q['answer_ids'])} "
                           f"auditor {sorted(got) if got is not None else 'missing'}")
    out = labels_path.with_name(f"disagreements_{part}_{who}.txt")
    out.write_text("\n".join(dis) + "\n", encoding="utf-8")
    by_type = ", ".join(f"{t} {qa[t]}/{qn[t]}" for t in ("current", "past", "multi", "absent"))
    return (f"{part} audited by {who}: supersession pairs — writer {pw}, auditor {pa}, both {both} "
            f"({both}/{pw} of the writer's found; {pa - both} extra). Answer sets agree "
            f"{sum(qa.values())}/{sum(qn.values())} ({by_type}).")


if __name__ == "__main__":
    print(agree(sys.argv[1], Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "auditor"))
