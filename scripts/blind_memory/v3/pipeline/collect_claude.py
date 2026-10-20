"""Move the Claude subagents' labels into the vote.   python collect_claude.py

claude_audit/pNN_labels.json -> long/pNN/labels_claude-opus-5.5.json, only if it names
the right person and covers every statement and question id. Prints ids and counts only.
"""
from __future__ import annotations

import json
from pathlib import Path

from drive import parse

HERE = Path(__file__).resolve().parent
TAG = "labels_claude-opus-5.5.json"


def main() -> None:
    ok = 0
    for d in sorted((HERE / "long").glob("p*")):
        src = HERE / "claude_audit" / f"{d.name}_labels.json"
        if not src.exists():
            print(f"{d.name}: no Claude labels yet")
            continue
        sc = json.loads((d / "final.json").read_text(encoding="utf-8"))[0]
        try:
            raw = src.read_text(encoding="utf-8")
            lab = (json.loads(raw) if raw.lstrip().startswith("{") else parse(raw))["labels"][0]
        except Exception as e:  # noqa: BLE001
            print(f"{d.name}: unreadable ({str(e)[:80]})")
            continue
        missing_s = {s["id"] for s in sc["statements"]} - set(lab.get("replaces", {}))
        missing_q = {q["id"] for q in sc["questions"]} - set(lab.get("answers", {}))
        if lab.get("scenario") != sc["scenario"] or missing_s or missing_q:
            print(f"{d.name}: REJECTED (scenario match {lab.get('scenario') == sc['scenario']}, "
                  f"{len(missing_s)} statements and {len(missing_q)} questions missing)")
            continue
        (d / TAG).write_text(json.dumps({"labels": [lab]}, indent=1, ensure_ascii=False), encoding="utf-8")
        ok += 1
    print(f"{ok}/24 Claude audits in the vote")


if __name__ == "__main__":
    main()
