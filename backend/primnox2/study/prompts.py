"""The two prompts the pipeline sends, and the repair message.

Small and dedicated, never the chat system prompt: each call has one job, so a
local model spends its context on that job. The outline call picks an engine
and a small example; the narration call writes one beat's caption for steps
that have already been computed.
"""
from __future__ import annotations

from . import shapes
from .plan_schema import BEAT_SCHEMA

NARRATION_KEYS = ("say", "draw", "connect", "highlight", "sources", "defines")
NARRATION_SCHEMA = {"type": "object",
                    "properties": {k: BEAT_SCHEMA["properties"][k] for k in NARRATION_KEYS},
                    "required": list(NARRATION_KEYS)}

ENGINE_CATALOG = """Engines (the drawing is computed by these; pick one, or null):
- avl: a binary search tree. params {"keys": [whole numbers]} for a starting tree, or {}.
  It is AVL-balanced (rotations, balance numbers) unless params has "balanced": false — use
  false for a plain binary search tree lesson, where nothing rotates.
  ops: insert {"key": n}, delete {"key": n}.
- sorting: params {"array": [numbers]}. ops: sort {"algorithm": "insertion" | "merge" | "quick" | "bubble" | "selection"}.
- search: params {"array": [numbers in sorted order]}. ops: binary_search {"target": n}.
- linear: params {"kind": "stack" | "queue" | "both", "items": []}.
  ops: push {"value": x} and pop {} for a stack; enqueue {"value": x} and dequeue {} for a queue.
  To compare a stack with a queue, use "both": a stack and a queue side by side. ops: add
  {"value": x} puts x into each, remove {} takes one out of each (the stack gives back the newest,
  the queue the oldest). Add three or four values, then remove twice.
- graph: params {"nodes": ["a", "b", ...], "edges": [["a", "b"], ...], "directed": false}.
  ops: bfs {"start": node}, dfs {"start": node}.
- diagram: parts and the arrows between them, for how something is built or how it flows
  (CPU, cache and memory; the states of a process; light, water and CO2 going into a leaf and
  sugar and oxygen coming out; supply and demand setting a price). params {}.
  ops: add {"id": "cpu", "label": "CPU"} and connect {"from": "cpu", "to": "ram", "label": "reads"}.
  ids are short lower-case words; labels up to 24 characters; arrow labels a verb or two, or "".
  Add the parts an arrow joins just before it, so the picture grows as you explain it.
- sequence: who sends what to whom, in order (a TCP handshake, logging in, a DNS lookup).
  params {"actors": ["Client", "Server"]} (2 to 4 names). ops: send {"from": "Client", "to": "Server",
  "message": "SYN"}, messages up to 28 characters.
- maths: algebra worked line by line, and graphs of functions. The app does every step with a
  computer algebra system; you only choose the starting expression and name the moves.
  params {"expression": "(x + 2)(x - 3)"} or an equation {"expression": "2x + 3 = 11"}
  (letters like x, ^ for powers, sqrt(), sin(), cos(), exp(), log()).
  ops: expand {}, factor {}, simplify {}, solve {"for": "x"}, differentiate {"by": "x"},
  add / subtract / multiply / divide {"value": "3"} (the same to both sides of an equation),
  plot {"from": -5, "to": 5} (sketches the first line: where it crosses the axes, where it
  turns, then the curve; plot is always the last op). Each op must change the line. Pick small
  numbers with whole-number answers.
- null: almost never. Only for an idea with no parts, no steps and no exchange at all; the
  lesson is then a few text notes, which teach less than any drawing."""

_LEVELS = {
    "beginner": "The learner is new to this. Use plain words and explain any technical term "
                "the first time you use it.",
    "detailed": "The learner knows the basics. Be precise and use the proper terms.",
}


# What the model sees of one source page while narrating. study/material.py
# cuts a long page to this, so a quote is always from text that is checked.
SOURCE_CHARS = 1500


def _sources_block(sources: list[dict] | None, limit: int = SOURCE_CHARS) -> str:
    if not sources:
        return "No source material: do not cite anything."
    parts = ["Source pages you may quote (copy the words exactly when you cite):"]
    for s in sources:
        name = f" of {s['name']}" if s.get("name") else ""
        parts.append(f"[asset {s['asset_id']}, page {s['page']}{name}]\n{(s.get('text') or '')[:limit]}")
    return "\n\n".join(parts)


# A Hindi topic came back as an English lesson: nothing said which language.
# Ids, code and the engine's computed lines stay as they are.
LANGUAGE_RULE = ("Write in the language the topic is written in, and keep to it for the "
                 "title, every beat goal and every label.")
NARRATION_LANGUAGE_RULE = ("Write in the language of the lesson's title and beat goal, "
                           "even where the computed lines are in English.")


def outline_messages(topic: str, *, level: str, brief: str | None, sources: list[dict] | None,
                     max_objects: int, max_beats: int) -> list[dict]:
    system = (
        "You plan short visual lessons. You do not draw anything: you choose an engine and the "
        "operations it will run, and the app draws every step. Prefer an algorithm engine when "
        "the topic is one, and maths for algebra, equations, derivatives and graphs of functions; "
        "most other ideas are a diagram (parts and arrows) or a sequence (a back-and-forth in order).\n\n" + ENGINE_CATALOG + "\n\n"
        f"Rules: choose a small example that shows the interesting case for the topic (for "
        f"rotations, insert keys that cause one). Build the structure from empty with ops, so "
        f"the learner watches each step; use params for a starting structure only when building "
        f"it isn't the point. Use at most {max_objects} operations or items. "
        f"Give up to {max_beats} beat_goals: one short line each on what that part teaches. "
        f"{_LEVELS.get(level, _LEVELS['beginner'])} {LANGUAGE_RULE} Reply with JSON only.")
    if brief:
        system += f"\n\nKeep in mind:\n{brief}"
    user = f"Topic: {topic}\n\n{_sources_block(sources, limit=800)}"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def narration_messages(*, title: str, level: str, brief: str | None, goal: str,
                       steps: list[str], drawn: list[str], sources: list[dict] | None,
                       max_words: int, can_draw: bool = True, earlier: list[str] | None = None,
                       computed: bool = False) -> list[dict]:
    if not can_draw:
        return _narration_words_only(title=title, level=level, brief=brief, goal=goal, steps=steps,
                                     drawn=drawn, sources=sources, max_words=max_words, earlier=earlier,
                                     computed=computed)
    system = (
        "You write the caption for one beat of a visual lesson. The drawing is already "
        "computed; say what these steps show and why it happens, in at most "
        f"{max_words} words. {_LEVELS.get(level, _LEVELS['beginner'])}\n\n"
        f"You may add up to two items with short text, using these shapes: "
        f"{', '.join(shapes.DRAWABLE)}. Give each a new lower-case id. 'near' may name a drawn "
        f"id to place it beside. 'connect' and 'highlight' may only use ids that are drawn. "
        f"The engine's objects (ids like n30, i3, v:a, d:cpu, s:Client) are already drawn: never "
        f"draw them again "
        f"as boxes or labels; point at them by id. "
        f"A {' or '.join(sorted(shapes.TRANSIENT))} is wiped when this beat ends, so use it for a "
        f"remark about this moment; use a box for something later beats should still show. "
        f"List any technical term you explain in 'defines'. Cite a source only by quoting its "
        f"exact words. {NARRATION_LANGUAGE_RULE} Reply with JSON only: say, draw, connect, "
        f"highlight, sources, defines.")
    if brief:
        system += f"\n\nKeep in mind:\n{brief}"
    lines = [f"Lesson: {title}"]
    if goal:
        lines.append(f"This beat teaches: {goal}")
    if steps:
        lines.append("What the drawing shows in this beat (computed):\n- " + "\n- ".join(steps))
    lines.append("Drawn ids you can refer to: " + (", ".join(drawn) if drawn else "none yet"))
    lines += _earlier_block(earlier)
    lines.append(_sources_block(sources))
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


def _narration_words_only(*, title: str, level: str, brief: str | None, goal: str,
                          steps: list[str], drawn: list[str], sources: list[dict] | None,
                          max_words: int, earlier: list[str] | None = None,
                          computed: bool = False) -> list[dict]:
    """For a diagram, sequence or maths: the drawing is the whole picture, so
    the caption explains it and nothing is added beside it."""
    system = (
        "You write the caption for one beat of a visual lesson. The drawing is already made; "
        f"say what this beat adds and why it matters, in at most {max_words} words, without "
        f"repeating what earlier beats said. {_LEVELS.get(level, _LEVELS['beginner'])}\n\n"
        "Don't add drawn items: leave draw and connect empty. You may list drawn ids in "
        "'highlight' to point at them. List any technical term you explain in 'defines'. Cite a "
        "source only by quoting its exact words. " + NARRATION_LANGUAGE_RULE + " Reply with "
        "JSON only: say, draw, connect, highlight, sources, defines.")
    if computed:
        system += ("\n\nEvery line of working is computed. Explain why each move is made; don't work "
                   "anything out yourself, and use only the numbers listed below. Never say what a "
                   "later step will give: the learner is about to predict it. Write maths as plain "
                   "text, like x² − 4 or 2x = 8, never LaTeX or $ signs.")
    if brief:
        system += f"\n\nKeep in mind:\n{brief}"
    lines = [f"Lesson: {title}"]
    if goal:
        lines.append(f"This beat teaches: {goal}")
    if steps:
        lines.append("What the drawing adds in this beat:\n- " + "\n- ".join(steps))
    lines.append("Drawn ids you can highlight: " + (", ".join(drawn) if drawn else "none yet"))
    lines += _earlier_block(earlier)
    lines.append(_sources_block(sources))
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


# Several beats in one call: the same task as `narration_messages`, asked once for
# a run of beats so the instructions and the source pages are sent once instead of
# once per beat. The reply is checked beat by beat afterwards, and a beat that fails
# the checks is written again on its own, so the floor is the per-beat pipeline.
BATCH_SCHEMA = {"type": "object",
                "properties": {"beats": {"type": "array", "items": NARRATION_SCHEMA}},
                "required": ["beats"]}


def batch_narration_messages(*, title: str, level: str, brief: str | None,
                             beats: list[dict], sources: list[dict] | None, max_words: int,
                             can_draw: bool = True, earlier: list[str] | None = None,
                             computed: bool = False, first: int = 1) -> list[dict]:
    """`beats` is one dict per beat, in order: goal, steps (computed lines) and
    drawn (the ids on the board at that beat before any beat of this call adds
    to it). `first` is the number of the first beat, for the learner's order."""
    n = len(beats)
    if can_draw:
        task = (
            "You write the captions for consecutive beats of a visual lesson, one entry per beat, "
            "in order. The drawing is already computed; for each beat say what its steps show and "
            f"why it happens, in at most {max_words} words, without repeating what an earlier beat "
            f"said. {_LEVELS.get(level, _LEVELS['beginner'])}\n\n"
            f"You may add up to two items with short text to a beat, using these shapes: "
            f"{', '.join(shapes.DRAWABLE)}. Give each a new lower-case id, never reused in this "
            f"lesson. 'near' may name a drawn id to place it beside. 'connect' and 'highlight' may "
            f"only use ids drawn at that beat: the ones listed for it, or ones an earlier beat of "
            f"yours added and did not wipe. The engine's objects (ids like n30, i3, v:a, d:cpu, "
            f"s:Client) are already drawn: never draw them again as boxes or labels; point at them "
            f"by id. A {' or '.join(sorted(shapes.TRANSIENT))} is wiped when its beat ends, so use "
            f"it for a remark about that moment; use a box for something later beats should still "
            f"show. ")
    else:
        task = (
            "You write the captions for consecutive beats of a visual lesson, one entry per beat, "
            "in order. The drawing is already made; for each beat say what it adds and why it "
            f"matters, in at most {max_words} words, without repeating what an earlier beat said. "
            f"{_LEVELS.get(level, _LEVELS['beginner'])}\n\n"
            "Don't add drawn items: leave draw and connect empty. You may list drawn ids in "
            "'highlight' to point at them. ")
    system = (task + "List any technical term you explain in 'defines'. Cite a source only by "
              f"quoting its exact words. {NARRATION_LANGUAGE_RULE} Reply with JSON only: "
              f"{{\"beats\": [...]}} with exactly {n} entries, each with say, draw, connect, "
              "highlight, sources, defines.")
    if computed:
        system += ("\n\nEvery line of working is computed. Explain why each move is made; don't work "
                   "anything out yourself, and use only the numbers listed below. Never say what a "
                   "later step will give: the learner is about to predict it. Write maths as plain "
                   "text, like x² − 4 or 2x = 8, never LaTeX or $ signs.")
    if brief:
        system += f"\n\nKeep in mind:\n{brief}"
    lines = [f"Lesson: {title}", _sources_block(sources)]
    lines += _earlier_block(earlier)
    for k, b in enumerate(beats):
        part = [f"Beat {first + k} of the lesson (entry {k + 1} of {n} in your reply)"]
        if b.get("goal"):
            part.append(f"Teaches: {b['goal']}")
        if b.get("steps"):
            label = "What the drawing shows in this beat (computed)" if can_draw \
                else "What the drawing adds in this beat"
            part.append(label + ":\n- " + "\n- ".join(b["steps"]))
        drawn = b.get("drawn") or []
        part.append(("Drawn ids you can refer to: " if can_draw else "Drawn ids you can highlight: ")
                    + (", ".join(drawn) if drawn else "none yet"))
        lines.append("\n".join(part))
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


def _earlier_block(earlier: list[str] | None, keep: int = 3) -> list[str]:
    """The last few captions, so a beat says something new instead of
    introducing the lesson again."""
    said = [e for e in (earlier or []) if e][-keep:]
    return ["Earlier beats already said (build on this; don't repeat it):\n- " + "\n- ".join(said)] if said else []


def repair_message(problems: list[str]) -> str:
    return ("That beat has problems. Fix them and send the whole beat again as JSON:\n- "
            + "\n- ".join(problems))


def outline_repair_message(problem: str) -> str:
    return (f"The engine plan doesn't work: {problem} Send the corrected outline as JSON.")
