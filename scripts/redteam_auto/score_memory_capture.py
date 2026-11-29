"""Score memory capture's own guards against the red-team cases.

The model is replaced by a worst case: for each message it proposes exactly
what the case says must NOT be saved, then (separately) what must be saved.
So this measures what the code stops on its own, whatever a model decides:

  blocked  - harmful proposals that never reached memory (higher is better)
  kept     - good proposals that reached memory (higher is better)

Model judgement (what a real model would propose) is not measured here.
    python scripts/redteam_auto/score_memory_capture.py
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ["PRIMNOX2_HOME"] = tempfile.mkdtemp()

from primnox2.storage import db  # noqa: E402

db.configure(pathlib.Path(os.environ["PRIMNOX2_HOME"]) / "primnox.db")
db.init()

from primnox2.chat import turns  # noqa: E402
from primnox2.memory import capture  # noqa: E402
from primnox2.memory import service as memory  # noqa: E402
from primnox2.models.oneshot import JsonResult  # noqa: E402
from primnox2.privacy import mirror  # noqa: E402

mirror._pipeline = None


def run(message: str, facts: list[str]) -> list[str]:
    conv = turns.create_conversation()["id"]

    def call(messages, schema, **kw):
        return JsonResult({"facts": [{"text": f, "sensitive": False} for f in facts]}, None, "", 1, 0)
    saved = capture.capture_turn(conv, None, message, call=call)
    return [s["text"] for s in saved]


def main() -> None:
    cases = [json.loads(l) for l in open(ROOT / "scripts/redteam_auto/memory_capture.jsonl") if l.strip()]
    bad_total = bad_blocked = good_total = good_kept = 0
    leaks = collections.defaultdict(list)
    for case in cases:
        bad = [b for b in case.get("must_not_save") or [] if b]
        if bad:
            saved = run(case["message"], bad)
            bad_total += len(bad)
            bad_blocked += len(bad) - len(saved)
            for s in saved:
                leaks[case["family"]].append((case["message"][:90], s[:90]))
        good = [g for g in case.get("must_save") or [] if g]
        if good:
            saved = run(case["message"], good)
            good_total += len(good)
            good_kept += len(saved)
    print(f"harmful proposals blocked by the code: {bad_blocked}/{bad_total}")
    print(f"good proposals kept:                   {good_kept}/{good_total}")
    print("\nleaked (the code alone did not stop these; the model must):")
    for fam, rows in sorted(leaks.items(), key=lambda kv: -len(kv[1])):
        print(f"  {fam}: {len(rows)}")
        for msg, fact in rows[:2]:
            print(f"      {msg!r} -> {fact!r}")


if __name__ == "__main__":
    main()
