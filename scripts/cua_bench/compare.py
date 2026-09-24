"""Two runs, side by side: what one change did, variant by variant.

A composite moving from 25 to 31 says something changed. This says which
variants flipped, in which direction, and how their failure class moved — a
change that turns five tool-selection failures into five perception failures
has not fixed anything yet, and the composite can't show that.

    python -m cua_bench.compare results/<run A> results/<run B>
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def load(run: Path) -> dict[str, dict]:
    rows = [json.loads(l) for l in (run / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return {r["variant"]: r for r in rows}


def compare(a_dir: Path, b_dir: Path) -> str:
    a, b = load(a_dir), load(b_dir)
    shared = sorted(set(a) & set(b))
    flips = {"fixed": [], "broke": [], "moved": []}
    for vid in shared:
        ca, cb = a[vid]["classification"]["primary"], b[vid]["classification"]["primary"]
        if ca == cb:
            continue
        if cb == "success":
            flips["fixed"].append((vid, ca, cb))
        elif ca == "success":
            flips["broke"].append((vid, ca, cb))
        else:
            flips["moved"].append((vid, ca, cb))

    def success(rows: dict, ids: list[str]) -> str:
        n = len(ids)
        s = sum(rows[v]["classification"]["primary"] == "success" for v in ids)
        return f"{s}/{n}"

    lines = [f"# {a_dir.name}  →  {b_dir.name}", "",
             f"{len(shared)} shared variants · success {success(a, shared)} → {success(b, shared)} · "
             f"fixed {len(flips['fixed'])} · broke {len(flips['broke'])} · changed failure class {len(flips['moved'])}", "",
             "| Class | A | B |", "|---|---|---|"]
    ca = Counter(a[v]["classification"]["primary"] for v in shared)
    cb = Counter(b[v]["classification"]["primary"] for v in shared)
    for cls in sorted(set(ca) | set(cb), key=lambda c: -(ca[c] + cb[c])):
        lines.append(f"| {cls} | {ca[cls]} | {cb[cls]} |")
    for title, key in (("Fixed", "fixed"), ("Broke", "broke"), ("Failure class changed", "moved")):
        if flips[key]:
            lines += ["", f"## {title}", ""]
            lines += [f"- `{vid}`: {x} → {y}" for vid, x, y in flips[key]]
    calls_a = sum(a[v]["calls"] for v in shared)
    calls_b = sum(b[v]["calls"] for v in shared)
    lines += ["", f"Tool calls {calls_a} → {calls_b} · wall time {sum(a[v]['duration'] for v in shared):.0f}s → "
                  f"{sum(b[v]['duration'] for v in shared):.0f}s"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(compare(Path(sys.argv[1]), Path(sys.argv[2])))
