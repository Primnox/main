"""The lesson skeleton: everything about a plan that code can decide.

Given the engine and its operations, code runs them, splits the steps into
beats, writes a correct caption for each beat from the engine's own step
descriptions, and builds every prediction (question, choices and the right
answer) from what the engine is about to do. The model is then asked only to
replace captions with better narration, beat by beat.

Two consequences. A skeleton is a complete, valid lesson by itself, so if the
model fails on a beat, or the learner stops generation halfway, every beat
still plays with a computed caption. And a prediction can never have a wrong
answer or two right ones, because the choices are derived from the step that
reveals it, not written by the model.
"""
from __future__ import annotations

import zlib

from . import engines
from .engines import Step
from .engines.maths import PLOT_STEPS, TRANSFORMS
from .plan_schema import SCHEMA_VERSION
from .validate import matches

# A new beat starts at these step kinds: each operation the learner should see
# as its own moment.
_STARTS = {
    "avl": {"insert", "delete"},
    "search": {"start", "mid"},
    "linear": {"push", "pop", "enqueue", "dequeue", "add", "remove"},
    "graph": {"start", "visit"},
    "sorting": set(),
    "sequence": {"send"},
    # Every line of working and every stage of a sketch is its own moment.
    "maths": {"start", *TRANSFORMS, *PLOT_STEPS},
}
# A diagram's beat is a few parts appearing, then the arrows between them: a
# new beat starts at a part added after an arrow.
_STARTS_AFTER = {"diagram": ({"connect"}, {"add"})}
# Reveal steps: the outcome a prediction asks about. A run of them (a double
# rotation) stays in one beat, so the question comes before the whole fix.
_REVEALS = {
    "avl": {"rotate_left", "rotate_right"},
    "search": {"move_lo", "move_hi", "found", "not_found"},
    "diagram": {"connect"},
    "maths": {*TRANSFORMS, "crosses", "turning"},
}
# Every boundary of a diagram or sequence could ask something, and a question
# at every step is a quiz, not a lesson: these keep at most this many,
# spread through the lesson.
_PREDICTION_CAP = {"diagram": 3, "sequence": 3, "maths": 3, "linear": 3}
MAX_CHOICES = 3
# A beat ends after these: sorting groups compares and swaps up to the moment
# a stretch of the array is settled.
_ENDS = {"sorting": {"placed", "merged", "pass"}}
MAX_STEPS_PER_BEAT = 8


def partition(engine: str, steps: list[Step], *, max_beats: int) -> list[list[int]]:
    """Step indices grouped into beats, in order, every step exactly once."""
    starts = _STARTS.get(engine, set())
    after, then = _STARTS_AFTER.get(engine, (set(), set()))
    reveals = _REVEALS.get(engine, set())
    ends = _ENDS.get(engine, set())
    beats: list[list[int]] = []
    current: list[int] = []
    for i, step in enumerate(steps):
        begins_reveal = step.kind in reveals and (i == 0 or steps[i - 1].kind not in reveals)
        begins_after = step.kind in then and i > 0 and steps[i - 1].kind in after
        # A full beat still takes the step that ends it: a bubble pass of
        # eight compares and swaps kept its "Pass 1 done" for a beat of its own.
        full = len(current) >= MAX_STEPS_PER_BEAT and step.kind not in ends
        if current and (step.kind in starts or begins_reveal or begins_after or full):
            beats.append(current)
            current = []
        current.append(i)
        if step.kind in ends:
            beats.append(current)
            current = []
    if current:
        beats.append(current)
    return _cap(beats, steps, reveals, max_beats)


def _cap(beats: list[list[int]], steps: list[Step], reveals: set, max_beats: int) -> list[list[int]]:
    """Merge neighbouring beats until there are at most `max_beats`. Prefers
    merges that keep a reveal at the start of its own beat, so predictions
    survive the cap where they can."""
    beats = [list(b) for b in beats]
    while len(beats) > max(1, max_beats):
        candidates = range(len(beats) - 1)
        keep_reveal = [i for i in candidates if steps[beats[i + 1][0]].kind not in reveals]
        pool = keep_reveal or list(candidates)
        i = min(pool, key=lambda k: len(beats[k]) + len(beats[k + 1]))
        beats[i:i + 2] = [beats[i] + beats[i + 1]]
    return beats


# Steps a caption can do without when it runs long: the looking, not the
# doing. A live selection-sort step spent its 40 words on four "Compare …"
# lines, and the swap and "Position 0 is final" — what the step was for —
# fell off the end.
ROUTINE = frozenset({"compare"})


def caption(steps: list[Step], max_words: int) -> str:
    """The computed caption: the engine's own sentences, in order, within the
    word limit. Over it, routine sentences go first, earliest first, so the
    step keeps what it did; then it is cut at a sentence boundary."""
    sentences = [(s.kind, part) for s in steps
                 for part in s.event.replace(". ", ".\n").split("\n") if part.strip()]

    def words(items):
        return len(" ".join(t for _, t in items).split())

    while words(sentences) > max_words:
        routine = next((i for i, (k, _) in enumerate(sentences) if k in ROUTINE), None)
        if routine is None or len(sentences) == 1:
            break
        del sentences[routine]
    out: list[str] = []
    for _, sentence in sentences:
        if len(" ".join(out + [sentence]).split()) > max_words and out:
            break
        out.append(sentence)
    text = " ".join(out).strip()
    words_ = text.split()
    return " ".join(words_[:max_words]) if len(words_) > max_words else text


def _avl_child(state: dict, key: int, side: str) -> int | None:
    node = state.get("tree")
    while node is not None and node["key"] != key:
        node = node["left"] if key < node["key"] else node["right"]
    child = node.get(side) if node else None
    return child["key"] if child else None


def predict(engine: str, ask_step: Step, reveal: Step) -> dict | None:
    """A prediction for the moment between `ask_step` and `reveal`, with the
    right answer found by checking each choice against `reveal`."""
    choices: list[dict] = []
    question = ""
    if engine == "avl" and ask_step.kind == "unbalanced":
        x = ask_step.data["node"]
        question = f"{x} is out of balance. Which move fixes it?"
        choices = [{"text": f"Rotate right at {x}", "expect": {"kind": "rotate_right", "at": x}},
                   {"text": f"Rotate left at {x}", "expect": {"kind": "rotate_left", "at": x}}]
        left = _avl_child(ask_step.state, x, "left")
        right = _avl_child(ask_step.state, x, "right")
        if left is not None:
            choices.append({"text": f"Rotate left at {left}, then right at {x}",
                            "expect": {"kind": "rotate_left", "at": left}})
        if right is not None:
            choices.append({"text": f"Rotate right at {right}, then left at {x}",
                            "expect": {"kind": "rotate_right", "at": right}})
    elif engine == "search" and ask_step.kind == "mid":
        mid = ask_step.data["mid"]
        value = ask_step.state["array"][mid]
        # The target has to be in the question: without it the learner is
        # asked to guess a comparison they can't see.
        target = ask_step.data.get("target")
        looking = f"We're looking for {target}. " if target is not None else ""
        question = f"{looking}Position {mid} holds {value}. What happens next?"
        choices = [{"text": f"{value} is the target: found", "expect": {"kind": "found", "index": mid}},
                   {"text": f"Keep the half to the right of {value}", "expect": {"kind": "move_lo"}},
                   {"text": f"Keep the half to the left of {value}", "expect": {"kind": "move_hi"}}]
    elif engine == "diagram" and reveal.kind == "connect":
        src, dst = reveal.data["from"], reveal.data["to"]
        parts = [p for p in ask_step.state["parts"] if p["id"] != src]
        linked = {l["to"] for l in ask_step.state["links"] if l["from"] == src}
        # The right part and the nearest others not already joined to it, in
        # the order they were added; then shown in that order, so the answer
        # isn't always first.
        others = [p for p in reversed(parts) if p["id"] != dst and p["id"] not in linked][:MAX_CHOICES - 1]
        keep = {dst} | {p["id"] for p in others}
        how = f" (the arrow says “{reveal.data['label']}”)" if reveal.data.get("label") else ""
        question = f"What does {reveal.data['from_label']} connect to next?{how}"
        choices = [{"text": p["label"], "expect": {"kind": "connect", "to": p["id"]}}
                   for p in parts if p["id"] in keep]
    elif engine == "linear" and reveal.kind == "remove" and len(ask_step.state.get("stack") or []) >= 2:
        # The comparison itself: the same values went into both, so which one
        # the stack gives back is the whole difference.
        stack = ask_step.state["stack"]
        question = "One item comes out of each now. What does the stack give back?"
        choices = [{"text": f"{stack[0]}, the oldest", "expect": {"kind": "remove", "stack_value": stack[0]}},
                   {"text": f"{stack[-1]}, the newest", "expect": {"kind": "remove", "stack_value": stack[-1]}}]
    elif engine == "sequence" and reveal.kind == "send":
        question = "Who sends the next message?"
        choices = [{"text": a, "expect": {"kind": "send", "from": a}}
                   for a in ask_step.state["actors"][:MAX_CHOICES + 1]]
    elif engine == "maths" and reveal.data.get("question") and reveal.data.get("wrong"):
        # The engine computed the right result and the classic slips for this
        # move. The right one's place comes from the question, so it isn't
        # always first, and the same lesson always asks it the same way.
        question = reveal.data["question"]
        right = reveal.data["result"]
        texts = [right] + [w for w in reveal.data["wrong"] if w != right][:MAX_CHOICES - 1]
        texts.insert(zlib.crc32(question.encode("utf-8")) % len(texts), texts.pop(0))
        choices = [{"text": t, "expect": {"kind": reveal.kind, "result": t}} for t in texts]
    if len(choices) < 2:
        return None
    right_answers = [i for i, c in enumerate(choices) if matches(c["expect"], reveal)]
    if len(right_answers) != 1:
        return None
    return {"question": question, "choices": choices, "answer": right_answers[0]}


def build(engine_name: str | None, engine: dict | None, *, beat_goals: list[str], level: str,
          title: str, concepts: list[str], max_beats: int, max_words: int) -> dict:
    """A complete, valid plan with computed captions and predictions."""
    beats: list[dict] = []
    if engine_name and engine:
        ops = [(o["op"], dict(o.get("args") or {})) for o in engine.get("ops") or []]
        steps = engines.run(engine_name, ops, **(engine.get("params") or {}))
        groups = partition(engine_name, steps, max_beats=max_beats)
        asks = [predict(engine_name, steps[g[-1]], steps[groups[k + 1][0]]) if k + 1 < len(groups) else None
                for k, g in enumerate(groups)]
        asks = _spread(asks, _PREDICTION_CAP.get(engine_name))
        if engine_name in _JOIN_UNASKED:
            groups, asks = _join_unasked(groups, asks, steps, _REVEALS[engine_name])
        for group, ask in zip(groups, asks):
            beat_steps = [steps[i] for i in group]
            beats.append(_beat(caption(beat_steps, max_words), [group[0], group[-1]], ask))
    else:
        engine = None
        for goal in (beat_goals or [title])[:max_beats]:
            words = goal.split()
            beats.append(_beat(" ".join(words[:max_words]) or title, None, None))
    return {"schema_version": SCHEMA_VERSION, "title": title, "level": level,
            "concepts": list(concepts), "engine": engine, "beats": beats}


# A diagram's arrows are their own beats so a question can come before them,
# but only a few beats ask one (_PREDICTION_CAP). An arrow nobody was asked
# about stays with the parts before it: live, WW1 and photosynthesis came out
# as ten steps in pairs — the box, then its arrow — and a small model wrote the
# same caption for both ("alliances were promises…", "countries had signed
# defence promises…").
_JOIN_UNASKED = {"diagram"}


def _join_unasked(groups: list[list[int]], asks: list, steps: list[Step],
                  reveals: set) -> tuple[list[list[int]], list]:
    out_groups: list[list[int]] = []
    out_asks: list = []
    for group, ask in zip(groups, asks):
        if out_groups and out_asks[-1] is None and steps[group[0]].kind in reveals:
            out_groups[-1] = out_groups[-1] + list(group)
            out_asks[-1] = ask       # the joined beat ends where this one did
        else:
            out_groups.append(list(group))
            out_asks.append(ask)
    return out_groups, out_asks


def _spread(asks: list, cap: int | None) -> list:
    """At most `cap` predictions, evenly spaced through the ones available."""
    have = [i for i, a in enumerate(asks) if a]
    if cap is None or len(have) <= cap:
        return asks
    keep = {have[round(j * (len(have) - 1) / max(cap - 1, 1))] for j in range(cap)}
    return [a if i in keep else None for i, a in enumerate(asks)]


def _beat(say: str, steps: list[int] | None, ask: dict | None) -> dict:
    return {"steps": steps, "say": say, "draw": [], "connect": [], "highlight": [],
            "sources": [], "predict": ask, "defines": []}
