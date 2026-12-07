"""Write the hand-drawn sample lesson: "why alcohol makes you drunk".

Every picture here is written by hand in the sketch format the model is taught
(backend/primnox2/study/sketch.py: M L Q C Z strokes in a 0..100 box, plus
words), so the UI's freehand drawing can be seen and tested without a model.
It goes through the real validator, layout and timing, like the other samples.
Regenerate it whenever the plan or frame format changes:

    python scripts/study_suite/sample_sketch.py packages/ui/src/study/sample-sketch-lesson.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from primnox2.study import layout, service, timing, validate  # noqa: E402

PERSON = {
    "id": "person", "shape": "sketch", "size": "medium", "text": "a stick person holding a cup and smiling",
    "strokes": [
        "M 50 9 C 56 9 61 14 61 20 C 61 26 56 31 50 31 C 44 31 39 26 39 20 C 39 14 44 9 50 9 Z",
        "M 45 17 L 45 18", "M 55 17 L 55 18", "M 45 24 Q 50 29 55 24",
        "M 50 31 L 50 62", "M 50 62 L 36 88", "M 50 62 L 64 88",
        "M 50 40 L 34 52", "M 50 40 L 64 48 L 72 44",
        "M 70 30 L 70 44 Q 70 48 74 48 L 82 48 Q 86 48 86 44 L 86 30 Z"],
    "words": [{"text": "HUMAN DRINK", "x": 50, "y": 96, "size": "small"}]}

BLOOD = {
    "id": "blood", "shape": "sketch", "size": "medium", "text": "a blood vessel with red cells floating along it",
    "strokes": [
        "M 6 30 Q 28 22 50 30 Q 72 38 94 30", "M 6 62 Q 28 54 50 62 Q 72 70 94 62",
        "M 22 46 C 22 38 36 38 36 46 C 36 54 22 54 22 46 Z",
        "M 46 50 C 46 42 60 42 60 50 C 60 58 46 58 46 50 Z",
        "M 70 44 C 70 36 84 36 84 44 C 84 52 70 52 70 44 Z",
        "M 84 82 L 66 82", "M 72 76 L 66 82 L 72 88"],
    "words": [{"text": "ALCOHOL GO BLOOD", "x": 50, "y": 14, "size": "small"}]}

LIVER = {
    "id": "liver", "shape": "sketch", "size": "medium", "text": "an angry liver with a frowning face and little legs",
    "strokes": [
        "M 20 40 C 20 20 50 12 75 22 C 90 28 92 45 80 55 C 65 68 35 66 25 56 C 21 52 20 46 20 40 Z",
        "M 36 34 L 48 39", "M 72 34 L 60 39", "M 43 43 L 43 44", "M 63 43 L 63 44",
        "M 46 58 Q 54 52 62 58", "M 40 66 L 36 88 L 28 90", "M 62 64 L 66 88 L 74 90"],
    "words": [{"text": "LIVER", "x": 50, "y": 96, "size": "small"}]}

POISON = {
    "id": "poison", "shape": "sketch", "size": "small", "hint": "bubble", "near": "liver",
    "text": "a speech bubble: AH! POISON", "strokes": [],
    "words": [{"text": "AH!", "x": 50, "y": 26}, {"text": "POISON", "x": 50, "y": 50, "size": "big"}]}

SMASH = {
    "id": "smash", "shape": "sketch", "size": "small",
    "text": "a comic burst reading SMASH!",
    "strokes": ["M 50 6 L 60 26 L 81 19 L 74 40 L 94 50 L 74 60 L 81 81 L 60 74 L 50 94 L 40 74 "
                "L 19 81 L 26 60 L 6 50 L 26 40 L 19 19 L 40 26 Z"],
    "words": [{"text": "SMASH!", "x": 50, "y": 50}]}

BRAIN = {
    "id": "brain", "shape": "sketch", "size": "medium", "text": "a wobbly brain with folds and a dizzy face",
    "strokes": [
        "M 25 58 C 8 58 8 32 28 34 C 28 14 56 10 63 28 C 82 20 94 42 82 54 C 92 68 72 78 60 70 "
        "C 50 82 30 80 25 58 Z",
        "M 34 40 Q 44 28 54 40 Q 60 50 48 52", "M 62 44 Q 70 38 76 48",
        "M 38 62 Q 42 56 46 62 Q 42 68 38 62", "M 56 62 Q 60 56 64 62 Q 60 68 56 62",
        "M 44 70 Q 50 66 56 72"],
    "words": [{"text": "BRAIN", "x": 50, "y": 96, "size": "small"}]}

DRUNK = {
    "id": "drunk", "shape": "sketch", "size": "medium", "text": "a wobbly stick person with swirly eyes and stars",
    "strokes": [
        "M 46 9 C 52 9 57 14 57 20 C 57 26 52 31 46 31 C 40 31 35 26 35 20 C 35 14 40 9 46 9 Z",
        "M 38 15 L 44 21", "M 44 15 L 38 21", "M 49 15 L 55 21", "M 55 15 L 49 21",
        "M 40 26 Q 44 23 48 26 Q 52 29 56 26",
        "M 46 31 L 54 62", "M 54 62 L 30 88", "M 54 62 L 76 86",
        "M 49 42 L 24 34", "M 49 42 L 74 32",
        "M 84 12 L 84 24", "M 78 18 L 90 18", "M 14 14 L 14 24", "M 9 19 L 19 19"],
    "words": [{"text": "WOOZY", "x": 50, "y": 96, "size": "small"}]}

BEATS = [
    ("A person has a drink. We want to know why it changes how they feel.", [PERSON], [], []),
    ("The alcohol does not stay in the stomach: it slips into the blood and travels all around the body.",
     [BLOOD], [{"from": "person", "to": "blood", "label": "drink"}], []),
    ("The blood carries it to the liver. The liver treats alcohol as a poison it has to break down.",
     [LIVER], [{"from": "blood", "to": "liver", "label": "carried"}], ["liver"]),
    ("The liver can only work so fast. It cries out and smashes the alcohol into smaller pieces, a little at a time.",
     [POISON, SMASH], [], []),
    ("What it has not cleared keeps travelling in the blood, up to the brain.",
     [BRAIN], [{"from": "liver", "to": "brain", "label": "the rest"}], []),
    ("In the brain alcohol slows the messages between nerve cells. Balance and speech go wobbly: drunk.",
     [DRUNK], [{"from": "brain", "to": "drunk", "label": "slowed"}], ["brain"]),
]


def plan() -> dict:
    return {
        "schema_version": 1, "title": "Why alcohol makes you drunk", "level": "beginner",
        "concepts": ["alcohol", "liver", "blood"], "engine": None,
        "beats": [{"steps": None, "say": say, "draw": draw, "connect": connect, "highlight": highlight,
                   "sources": [], "predict": None, "defines": []}
                  for say, draw, connect, highlight in BEATS],
    }


def lesson() -> dict:
    p = plan()
    report = validate.validate(p)
    errors = [f.message for f in report.findings if f.severity == "error"]
    if errors:
        raise SystemExit("\n".join(errors))
    frames = layout.lay_out(report)
    durations = timing.beat_durations([b["say"] for b in p["beats"]])
    return {"title": p["title"], "level": p["level"], "engine": p["engine"],
            "beats": [service.beat_payload(i, p, frames, durations) for i in range(len(p["beats"]))]}


def main(out: str) -> int:
    data = lesson()
    Path(out).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(data['beats'])} beats -> {out}")
    return 0


if __name__ == "__main__":
    default = Path(__file__).resolve().parents[2] / "packages/ui/src/study/sample-sketch-lesson.json"
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(default)))
