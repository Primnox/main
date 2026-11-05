"""Rules vs weights, measured — `python -m primnox2.engine --eval`.

Every number here is computed from eval_set.py at run time. The sets were
written apart from the weight-space specification; see eval_set.py for which
ones were used during development (DEV) and which were scored once (the
held-out sets — the honest numbers).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from . import eval_set, nlu
from .engine import RECALL_MIN
from .memory import MemoryStore

NOW = datetime(2026, 11, 5, 9, 30)


def intents(cases: list[tuple[str, str, str]]) -> dict[str, dict[str, int]]:
    """{group: {"n", "rules", "hybrid"}} for (group, text, expected) cases."""
    out: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "rules": 0, "hybrid": 0})
    for group, text, expected in cases:
        row = out[group]
        row["n"] += 1
        row["rules"] += nlu.parse_rules_only(text, NOW).intent == expected
        row["hybrid"] += nlu.parse(text, NOW).intent == expected
    return dict(out)


def memory() -> dict[str, int]:
    store = MemoryStore()
    for relation, key, value, said in eval_set.MEMORY_FACTS:
        store.add_fact(relation, value, key=key, text=said, now=NOW)
    for name, said in eval_set.MEMORY_PROJECTS:
        store.touch_project(name, now=NOW, description=said)

    def label(item: dict) -> str:
        return item.get("value") or item.get("name")

    words = assoc = 0
    for query, wanted in eval_set.MEMORY_CASES:
        w = store.search(query, limit=1)
        a = store.associate(query, k=1, min_similarity=RECALL_MIN)
        words += (label(w[0]) if w else None) == wanted
        assoc += (label(a[0].payload[1]) if a else None) == wanted
    return {"n": len(eval_set.MEMORY_CASES), "word_overlap": words, "associative": assoc}


def report() -> dict:
    return {
        "dev (used while building)": intents(eval_set.ALL),
        "held-out 1 (scored once, then informed two fixes)": intents(eval_set.HELDOUT),
        "held-out 2 (scored once — the number to quote)": intents(eval_set.HELDOUT_2),
        "memory recall (scored once)": memory(),
    }


def render() -> str:
    lines = []
    for title, result in report().items():
        lines.append(title)
        if "word_overlap" in result:
            lines.append(f"  word overlap {result['word_overlap']}/{result['n']}   "
                         f"associative {result['associative']}/{result['n']}")
            continue
        total = {"n": 0, "rules": 0, "hybrid": 0}
        for group, row in result.items():
            lines.append(f"  {group:11s} rules {row['rules']:>2}/{row['n']:<3} weights+rules {row['hybrid']:>2}/{row['n']}")
            for k in total:
                total[k] += row[k]
        lines.append(f"  {'total':11s} rules {total['rules']:>2}/{total['n']:<3} weights+rules {total['hybrid']:>2}/{total['n']}")
    return "\n".join(lines)
