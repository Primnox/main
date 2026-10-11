"""Score Hindsight on blind v2 exactly like Primnox.   python hs_score.py <hs_bench_results.json>

The 171 answerable questions (type != absent, answer_ids non-empty): right fact first, any
answer in the top 3, and the share of answers in the top 10. A question whose person Hindsight
never finished counts as a miss (reported separately).
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

BLIND = Path(r"C:\Users\aniketh\Projects\Primnox\scripts\blind_memory\v2\test.json")


def main() -> None:
    hs = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    people = json.loads(BLIND.read_text(encoding="utf-8"))
    got = {(sc, r["q"]): r for sc, p in hs.items() for r in p["rows"]}
    tot = defaultdict(lambda: [0, 0, 0, 0.0])
    missing, secs = 0, []
    for sc in people:
        p = hs.get(sc["scenario"])
        if p:
            secs.append(p["retain_seconds"])
        for q in sc["questions"]:
            if q["type"] == "absent" or not q.get("answer_ids"):
                continue
            r = got.get((sc["scenario"], q["id"]))
            order = r["order"] if r else []
            missing += r is None
            want = set(q["answer_ids"])
            for t in ("all", q["type"]):
                x = tot[t]
                x[0] += 1
                x[1] += bool(order) and order[0] in want
                x[2] += bool(set(order[:3]) & want)
                x[3] += len(set(order[:10]) & want) / len(want)
    for t in ("all", "current", "past", "multi"):
        n, a, b, c = tot[t]
        if n:
            print(f"{t + f' ({n})':14s} first {100 * a / n:5.1f}%  top 3 {100 * b / n:5.1f}%  share in top 10 {100 * c / n:5.1f}%")
    print(f"people finished {len(hs)}/{len(people)}; questions without a Hindsight result {missing}; "
          f"retain time per person {min(secs) if secs else 0}-{max(secs) if secs else 0}s")


if __name__ == "__main__":
    main()
