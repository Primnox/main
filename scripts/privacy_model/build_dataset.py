"""Fill the generated templates with synthetic values and split by scenario.

Reads data/raw_templates.jsonl (gen_data.py). Writes data/{train,val,test}.jsonl.
The split is by SCENARIO, so test measures situations the model never saw.
"""
from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from pathlib import Path

import gen_data as G

HERE = Path(__file__).parent
DATA = HERE / "data"
FILLS = {"send": 1, "scrub": 3, "local": 3}  # fills per template; send has no tokens
HELD = {"send": (3, 2), "scrub": (2, 1), "local": (2, 1)}  # scenarios held out: (test, val)
ALLOWED = {"scrub": set(G.SCRUB_TOKENS), "local": set(G.SCRUB_TOKENS) | set(G.LOCAL_TOKENS)}


def valid(label: str, template: str) -> bool:
    tokens = set(re.findall(r"\{([A-Z]+)\}", template))
    if label == "send":
        return not tokens
    if not tokens or not tokens <= ALLOWED[label]:
        return False
    # By construction: a local example must carry a sensitive token, a scrub
    # example must carry none.
    sensitive = bool(tokens & set(G.LOCAL_TOKENS))
    return sensitive if label == "local" else not sensitive


def main() -> None:
    r = random.Random(G.SEED)
    rows = [json.loads(line) for line in (DATA / "raw_templates.jsonl").read_text(encoding="utf-8").splitlines()]
    kept = [x for x in rows if valid(x["label"], x["template"])]
    print(f"{len(kept)} of {len(rows)} templates are consistent with their label")

    scenarios: dict[str, list[str]] = defaultdict(list)
    for x in kept:
        if x["scenario"] not in scenarios[x["label"]]:
            scenarios[x["label"]].append(x["scenario"])
    split_of: dict[str, str] = {}
    for label, names in scenarios.items():
        r.shuffle(names)
        n_test, n_val = HELD[label]
        for i, sc in enumerate(names):
            split_of[sc] = "test" if i < n_test else "val" if i < n_test + n_val else "train"

    out: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    seen: set[str] = set()
    for x in kept:
        for _ in range(FILLS[x["label"]]):
            text = G.render(x["template"], r)
            key = text.lower()
            if key in seen:
                continue
            seen.add(key)
            out[split_of[x["scenario"]]].append({"label": x["label"], "text": text, "scenario": x["scenario"]})
    for name, items in out.items():
        r.shuffle(items)
        (DATA / f"{name}.jsonl").write_text(
            "\n".join(json.dumps(i, ensure_ascii=False) for i in items) + "\n", encoding="utf-8")
        counts = {lab: sum(1 for i in items if i["label"] == lab) for lab in ("send", "scrub", "local")}
        print(name, len(items), counts)


if __name__ == "__main__":
    main()
