"""Write the sample lesson the renderer's preview and tests play.

Built by the real pipeline minus the model: engine → skeleton (computed
captions and predictions) → validator → layout → timing. So the fixture can't
drift from what the backend actually produces; regenerate it whenever the
plan or frame format changes:

    python scripts/study_suite/sample_lesson.py packages/ui/src/study/sample-lesson.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from primnox2.study import layout, service, skeleton, timing, validate  # noqa: E402

ENGINE = {"name": "avl", "params": {},
          "ops": [{"op": "insert", "args": {"key": k}} for k in (30, 20, 10, 40, 50, 35)]}


def main(out: str) -> int:
    plan = skeleton.build("avl", ENGINE, beat_goals=[], level="beginner",
                          title="AVL rotations", concepts=["AVL tree", "balance", "rotation"],
                          max_beats=14, max_words=40)
    # One hand-written callout, the way narration adds one, so the preview
    # shows a library shape beside the engine's.
    plan["beats"][2]["draw"] = [{"id": "note", "shape": "callout",
                                 "text": "Left side is two levels taller", "near": "n30"}]
    report = validate.validate(plan)
    if not report.ok:
        print("\n".join(f.message for f in report.findings), file=sys.stderr)
        return 1
    frames = layout.lay_out(report)
    durations = timing.beat_durations([b["say"] for b in plan["beats"]])
    # beat_payload is what `lesson.beat` events and saved lessons carry, so
    # the fixture is the real wire shape, not a renamed copy of it.
    lesson = {
        "title": plan["title"], "level": plan["level"], "engine": plan["engine"],
        "beats": [service.beat_payload(i, plan, frames, durations) for i in range(len(plan["beats"]))],
    }
    Path(out).write_text(json.dumps(lesson, indent=1) + "\n", encoding="utf-8")
    print(f"{len(lesson['beats'])} beats -> {out}")
    return 0


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[2] / "packages/ui/src/study/sample-lesson.json"
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(default)))
