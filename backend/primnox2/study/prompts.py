"""The two prompts the pipeline sends, and the repair message.

Small and dedicated, never the chat system prompt: each call has one job, so a
local model spends its context on that job. The outline call picks an engine
and a small example; the narration call writes one beat's caption for steps
that have already been computed.
"""
from __future__ import annotations

import json

from . import shapes, sketch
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
  (CPU, cache and memory; the states of a process; how a request travels through a web
  service; the layers of a network). Only for software, hardware and systems whose parts are
  boxes; a living thing, a chemical process or a historical event is null (hand-drawn). params {}.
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
- null: a lesson drawn by hand. USE THIS for anything that is not a computer-science or maths
  structure: biology, the body, chemistry, physics, history, geography, everyday things, how an
  object works. params {}, ops []. Nothing is computed; the narrator then draws each beat as
  simple freehand pictures (stick people, organs with faces, arrows, speech bubbles, labels),
  building one picture up across the beats. So give beat_goals that each name the picture
  that appears or changes and the point it makes ("a person lifts a cup: alcohol goes in")."""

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


# ── freehand sketches ────────────────────────────────────────────────────────
# Two worked beats of "why alcohol makes you drunk", written the way the model
# should write them. tests/test_study_sketch_prompt.py runs these through the
# same validator as real output, so a prompt example can never be one the app
# would reject.
SKETCH_EXAMPLE_BEATS = [
    {"say": "A person drinks. The alcohol goes straight into the stomach and then the blood.",
     "draw": [{
         "id": "person", "shape": "sketch", "size": "medium", "near": None,
         "text": "a stick person holding a cup and smiling",
         "strokes": [
             "M 50 9 C 56 9 61 14 61 20 C 61 26 56 31 50 31 C 44 31 39 26 39 20 C 39 14 44 9 50 9 Z",
             "M 45 17 L 45 18", "M 55 17 L 55 18", "M 45 24 Q 50 29 55 24",
             "M 50 31 L 50 62", "M 50 62 L 36 90", "M 50 62 L 64 90",
             "M 50 40 L 34 52", "M 50 40 L 64 48 L 72 44",
             "M 70 30 L 70 44 Q 70 48 74 48 L 82 48 Q 86 48 86 44 L 86 30 Z"],
         "words": [{"text": "HUMAN DRINK", "x": 50, "y": 95, "size": "small"}]}],
     "connect": [], "highlight": [], "sources": [], "defines": []},
    {"say": "Alcohol is a poison to the body, so the liver rushes to break it down.",
     "draw": [{
         "id": "liver", "shape": "sketch", "size": "medium", "near": "person",
         "text": "an angry liver with a frowning face and legs",
         "strokes": [
             "M 20 40 C 20 20 50 12 75 22 C 90 28 92 45 80 55 C 65 68 35 66 25 56 C 21 52 20 46 20 40 Z",
             "M 36 34 L 48 39", "M 72 34 L 60 39", "M 43 43 L 43 44", "M 63 43 L 63 44",
             "M 46 58 Q 54 52 62 58", "M 40 66 L 36 88 L 28 90", "M 62 64 L 66 88 L 74 90"],
         "words": [{"text": "LIVER", "x": 50, "y": 95, "size": "small"}]},
         {"id": "poison", "shape": "sketch", "size": "small", "near": "liver", "hint": "bubble",
          "text": "a speech bubble: AH! POISON", "strokes": [],
          "words": [{"text": "AH!", "x": 50, "y": 28}, {"text": "POISON", "x": 50, "y": 50, "size": "big"}]}],
     "connect": [{"from": "person", "to": "liver", "label": "alcohol"}],
     "highlight": [], "sources": [], "defines": []},
]

SKETCH_GUIDE = f"""You draw by hand. Each beat you may add up to {sketch.MAX_PER_BEAT} drawn items of shape "sketch". A sketch is a small
picture made of pen strokes, like a marker on a whiteboard. Fields of a sketch:
- id: a new short lower-case id. text: a plain description of the picture (up to 120 characters).
- size: "small" (a symbol, a speech bubble), "medium" (a person, an organ, an object), "large" (a scene).
- near: the id of a drawn sketch to put it beside, or null.
- strokes: a list of pen strokes. Each stroke is one SVG path string using ONLY the commands
  M (move), L (line), Q (curve with 1 control point), C (curve with 2) and Z (close). Write absolute
  capital letters. The picture lives in a 100 x 100 box: x goes right, y goes DOWN, (0,0) is the
  top-left. Keep every number between 5 and 95 so nothing touches the edge. No other commands, no
  units, no colours: the app inks it.
- words: handwritten lettering as {{"text", "x", "y", "size"}}, where x, y is the CENTRE of the word
  and size is "small", "normal" or "big". At most {sketch.MAX_WORDS} words, each up to {sketch.MAX_WORD_CHARS} characters. Never draw
  letters with strokes: use words.
- hint: "bubble" makes a speech bubble (the app draws the bubble and its tail; you only give the
  words, and near is who is speaking). Leave hint out for everything else.

How to draw well:
- Simple, recognisable, a little playful, like a doodle on a napkin. A face on an organ or an object
  is fine: two dots for eyes, a short curve for a mouth, slanted lines for angry brows. Moods are
  just strokes.
- Few strokes: a person is a head (a closed curve), a body line, two legs, two arms. 4 to 14
  strokes per sketch, hardly ever more than 20. Dots are a very short line: "M 45 17 L 45 18".
- Close shapes with Z. Use Q or C for round things (heads, organs, drops, clouds) and L for straight
  things (legs, arrows, boxes). An arrow is a line plus two short strokes for the head.
- One idea per sketch. Build the picture up over the beats: first the person, then the organ
  beside it, then an arrow, then a speech bubble. Earlier sketches stay on the board, so do not
  redraw them; put new ones near them and join them with connect.
- Label what is not obvious, with a short word or two ("LIVER", "ALCOHOL GO BLOOD"). Put a label near
  the bottom (y about 95) or inside a bubble.
- Use the shapes the engine draws for trees, arrays, graphs and flows of boxes; sketches are for
  everything else.

Two example beats (the JSON you reply with, abridged to its draw and connect):
{json.dumps(SKETCH_EXAMPLE_BEATS, ensure_ascii=False)}"""


def outline_messages(topic: str, *, level: str, brief: str | None, sources: list[dict] | None,
                     max_objects: int, max_beats: int) -> list[dict]:
    system = (
        "You plan short visual lessons. You do not draw anything: you choose an engine and the "
        "operations it will run, and the app draws every step. Prefer an algorithm engine when "
        "the topic is one, and maths for algebra, equations, derivatives and graphs of functions; "
        "software or hardware ideas are a diagram (parts and arrows) or a sequence (a back-and-forth in order); "
        "everything else (living things, the body, chemistry, history, everyday objects) is null, "
        "which the narrator draws freehand.\n\n" + ENGINE_CATALOG + "\n\n"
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
                       computed: bool = False, sketching: bool = False) -> list[dict]:
    if sketching and can_draw:
        return _narration_sketching(title=title, level=level, brief=brief, goal=goal, drawn=drawn,
                                    sources=sources, max_words=max_words, earlier=earlier)
    if not can_draw:
        return _narration_words_only(title=title, level=level, brief=brief, goal=goal, steps=steps,
                                     drawn=drawn, sources=sources, max_words=max_words, earlier=earlier,
                                     computed=computed)
    system = (
        "You write the caption for one beat of a visual lesson. The drawing is already "
        "computed; say what these steps show and why it happens, in at most "
        f"{max_words} words. {_LEVELS.get(level, _LEVELS['beginner'])}\n\n"
        f"You may add up to two items with short text, using these shapes: "
        f"{', '.join(s for s in shapes.DRAWABLE if s != 'sketch')}. Give each a new lower-case id. 'near' may name a drawn "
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


def _narration_sketching(*, title: str, level: str, brief: str | None, goal: str,
                         drawn: list[str], sources: list[dict] | None, max_words: int,
                         earlier: list[str] | None = None) -> list[dict]:
    """A hand-drawn lesson (no engine): the caption, and the pictures that make
    the point of this beat, drawn by the model as pen strokes."""
    system = (
        "You teach by drawing on a whiteboard, one beat at a time. Write the caption for this beat "
        f"in at most {max_words} words, and draw the picture that makes its point. "
        f"{_LEVELS.get(level, _LEVELS['beginner'])} The caption says what the learner is looking at "
        "and why it happens; it does not describe strokes.\n\n" + SKETCH_GUIDE + "\n\n"
        "Draw something in every beat (at least one sketch, or a word-only bubble). 'connect' and "
        "'highlight' may only use ids that are drawn. List any technical term you explain in "
        "'defines'. Cite a source only by quoting its exact words. " + NARRATION_LANGUAGE_RULE +
        " Reply with JSON only: say, draw, connect, highlight, sources, defines.")
    if brief:
        system += f"\n\nKeep in mind:\n{brief}"
    lines = [f"Lesson: {title}"]
    if goal:
        lines.append(f"This beat teaches: {goal}")
    lines.append("Sketches already on the board (you can put new ones near them or connect to them): "
                 + (", ".join(drawn) if drawn else "none yet; this is the first picture"))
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
