"""v3 -> Memory-system training files (system_one/data/train_*.json format).   python to_train.py

Labels: the majority-of-three `replaces`. Every (old, new) pair the three labellers did
not agree on unanimously goes into `skip`, so build_train.py trains it neither as a
replacement nor as "not a replacement" (as gen_people.py does for disputed pairs).
dev has the writer's labels only, so it has no skip list.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "kaggle_ds"
OUT.mkdir(exist_ok=True)


def pairs_of(statements) -> set[tuple[str, str]]:
    return {(o, s["id"]) for s in statements for o in (s.get("replaces") or [])}


def label_pairs(lab: dict) -> set[tuple[str, str]]:
    return {(o, sid) for sid, olds in (lab.get("replaces") or {}).items() for o in (olds or [])}


def person(sc_written: dict, sc_voted: dict, labs: list[dict], writer: str) -> dict:
    votes = Counter()
    for p in pairs_of(sc_written["statements"]):
        votes[p] += 1
    for lab in labs:
        for p in label_pairs(lab):
            votes[p] += 1
    n = 1 + len(labs)
    skip = sorted([list(p) for p, v in votes.items() if 0 < v < n], key=lambda p: (int(p[1][1:]), int(p[0][1:])))
    return {"scenario": sc_voted["scenario"], "writer": writer,
            "statements": [{"id": s["id"], "date": s["date"], "text": s["text"], "replaces": s["replaces"]}
                           for s in sc_voted["statements"]],
            "skip": skip}


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    stats = {}
    short = []
    for part, writer, auds in (("test_a", "v3-gemini-3.1-pro", ["audit_test_a/labels.json", "audit_test_a_claude/labels.json"]),
                               ("test_b", "v3-gemini-3.8-flash", ["audit_test_b/labels.json", "audit_test_b_claude/labels.json"])):
        written = {sc["scenario"]: sc for sc in load(HERE / part / "final.json")}
        voted = load(HERE / part / "adjudicated.json")
        labs = [{x["scenario"]: x for x in load(HERE / a)["labels"]} for a in auds]
        short += [person(written[sc["scenario"]], sc, [l[sc["scenario"]] for l in labs], writer) for sc in voted]
    long_voted = {sc["scenario"]: sc for sc in load(HERE / "long" / "adjudicated.json")}
    long_ = []
    for d in sorted((HERE / "long").glob("p*")):
        sc = load(d / "final.json")[0]
        labs = [load(f)["labels"][0] for f in sorted(d.glob("labels_*.json"))]
        writer = "v3-" + (d / "writer.txt").read_text(encoding="utf-8").replace("-high", "")
        long_.append(person(sc, long_voted[sc["scenario"]], labs, writer))
    dev = [{"scenario": sc["scenario"], "writer": "v3-gemini-3.8-flash",
            "statements": [{k: s[k] for k in ("id", "date", "text", "replaces")} for s in sc["statements"]]}
           for sc in load(HERE / "dev" / "final.json")]
    for name, scs in (("train_v3_short", short), ("train_v3_long", long_), ("train_v3_dev", dev)):
        (OUT / f"{name}.json").write_text(json.dumps(scs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        stats[name] = (len(scs), sum(len(sc["statements"]) for sc in scs),
                       sum(len(s["replaces"]) for sc in scs for s in sc["statements"]),
                       sum(len(sc.get("skip") or []) for sc in scs))
    for k, (p, s, r, sk) in stats.items():
        print(f"{k}: {p} people, {s} statements, {r} replacements, {sk} disputed pairs skipped")


if __name__ == "__main__":
    main()
