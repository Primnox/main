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

from . import engines
from .engines import Step
from .plan_schema import SCHEMA_VERSION
from .validate import matches

# A new beat starts at these step kinds: each operation the learner should see
# as its own moment.
_STARTS = {
    "avl": {"insert", "delete"},
    "search": {"start", "mid"},
    "linear": {"push", "pop", "enqueue", "dequeue"},
    "graph": {"start", "visit"},
    "sorting": set(),
}
# Reveal steps: the outcome a prediction asks about. A run of them (a double
# rotation) stays in one beat, so the question comes before the whole fix.
_REVEALS = {
    "avl": {"rotate_left", "rotate_right"},
    "search": {"move_lo", "move_hi", "found", "not_found"},
}
# A beat ends after these: sorting groups compares and swaps up to the moment
# a stretch of the array is settled.
_ENDS = {"sorting": {"placed", "merged"}}
MAX_STEPS_PER_BEAT = 8


def partition(engine: str, steps: list[Step], *, max_beats: int) -> list[list[int]]:
    """Step indices grouped into beats, in order, every step exactly once."""
    starts = _STARTS.get(engine, set())
    reveals = _REVEALS.get(engine, set())
    ends = _ENDS.get(engine, set())
    beats: list[list[int]] = []
    current: list[int] = []
    for i, step in enumerate(steps):
        begins_reveal = step.kind in reveals and (i == 0 or steps[i - 1].kind not in reveals)
        if current and (step.kind in starts or begins_reveal or len(current) >= MAX_STEPS_PER_BEAT):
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


def caption(steps: list[Step], max_words: int) -> str:
    """The computed caption: the engine's own sentences, cut at a sentence
    boundary to fit the word limit."""
    out: list[str] = []
    for sentence in " ".join(s.event for s in steps).replace(". ", ".\n").split("\n"):
        if len(" ".join(out + [sentence]).split()) > max_words and out:
            break
        out.append(sentence)
    text = " ".join(out).strip()
    words = text.split()
    return " ".join(words[:max_words]) if len(words) > max_words else text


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
    if not choices:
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
        for k, group in enumerate(groups):
            beat_steps = [steps[i] for i in group]
            ask = None
            if k + 1 < len(groups):
                ask = predict(engine_name, beat_steps[-1], steps[groups[k + 1][0]])
            beats.append(_beat(caption(beat_steps, max_words), [group[0], group[-1]], ask))
    else:
        engine = None
        for goal in (beat_goals or [title])[:max_beats]:
            words = goal.split()
            beats.append(_beat(" ".join(words[:max_words]) or title, None, None))
    return {"schema_version": SCHEMA_VERSION, "title": title, "level": level,
            "concepts": list(concepts), "engine": engine, "beats": beats}


def _beat(say: str, steps: list[int] | None, ask: dict | None) -> dict:
    return {"steps": steps, "say": say, "draw": [], "connect": [], "highlight": [],
            "sources": [], "predict": ask, "defines": []}
