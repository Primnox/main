"""Write the maths lesson the renderer's tests play.

Built like sample_lesson.py, by the real pipeline minus the model: the maths
engine works the lines and sketches the plot, then skeleton, validator,
layout and timing. Regenerate it whenever the maths frames change:

    python scripts/study_suite/sample_maths.py packages/ui/tests/fixtures/sample-maths.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from primnox2.study import layout, service, skeleton, timing, validate  # noqa: E402

# Factored, then sketched: the working column, a move beside each line, and a
# plot with its axes, crossings, turning point and curve.
ENGINE = {"name": "maths", "params": {"expression": "x^2 - 4"},
          "ops": [{"op": "factor", "args": {}}, {"op": "plot", "args": {"from": -4, "to": 4}}]}


def main(out: str) -> int:
    plan = skeleton.build("maths", ENGINE, beat_goals=[], level="beginner",
                          title="Where a parabola crosses the axis", concepts=["factoring", "roots"],
                          max_beats=14, max_words=40)
    report = validate.validate(plan)
    if not report.ok:
        print("\n".join(f.message for f in report.findings), file=sys.stderr)
        return 1
    frames = layout.lay_out(report)
    durations = timing.beat_durations([b["say"] for b in plan["beats"]])
    lesson = {
        "title": plan["title"], "level": plan["level"], "engine": plan["engine"],
        "beats": [service.beat_payload(i, plan, frames, durations) for i in range(len(plan["beats"]))],
    }
    Path(out).write_text(json.dumps(lesson, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(lesson['beats'])} beats -> {out}")
    return 0


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[2] / "packages/ui/tests/fixtures/sample-maths.json"
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(default)))
