"""Asking about the drawing: select objects, ask a question, get an answer
attached to them that stays on this lesson.

What keeps an answer honest is the same rule as the rest of the pipeline: the
model never supplies facts, only words. The engine state at the learner's step
is turned into plain facts ("node 30: balance +2, left child 20, no right
child"), the model is told to use only those, and its answer is checked:
- it may only point at objects that are on the board;
- every number it mentions must be one the board, the question or the
  lesson's own captions contain (a cheap, exact catch for invented values);
- it has a word limit.
A failing answer goes back once with the exact problems. If it fails again,
the learner gets the facts themselves instead of an unchecked answer.

A question about something else entirely comes back marked off topic, with a
one-line answer, so the Study screen can file it as a side branch rather than
let the lesson drift.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Callable

from ..models import oneshot
from . import engines

ASK_SCHEMA = {"type": "object", "properties": {
    "answer": {"type": "string"},
    "on_topic": {"type": "boolean"},
    "refers_to": {"type": "array", "items": {"type": "string"}},
}, "required": ["answer", "on_topic", "refers_to"]}

ANSWER_TOKENS = 400
# A number not glued to a word, and allowed to end a sentence ("node 45.").
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?!\w)(?!\.\d)")


# ── facts from the engine ────────────────────────────────────────────────────
def _avl_nodes(tree) -> dict[int, dict]:
    out: dict[int, dict] = {}

    def walk(node, parent, depth):
        if not node:
            return
        out[node["key"]] = {"parent": parent, "depth": depth,
                            "left": (node["left"] or {}).get("key"),
                            "right": (node["right"] or {}).get("key")}
        walk(node["left"], node["key"], depth + 1)
        walk(node["right"], node["key"], depth + 1)

    walk(tree, None, 0)
    return out


def _signed(n: int) -> str:
    return f"+{n}" if n > 0 else str(n)


def describe(engine: str | None, state: dict | None, obj: dict) -> str:
    """One line of facts about a drawn object, from the engine state at the
    learner's step. Library items are described by their own text."""
    oid, text = obj["id"], obj.get("text") or ""
    if obj.get("kind") == "library" or oid == "ellipsis":
        return f"{oid}: a note on the board that says “{text}”." if oid != "ellipsis" \
            else "ellipsis: stands for array cells hidden to save space."
    if not engine or not state:
        return f"{oid}: {text}"
    if engine == "avl" and oid.startswith("n"):
        key = int(oid[1:])
        info = _avl_nodes(state.get("tree")).get(key)
        if info is None:
            return f"{oid}: key {key}, no longer in the tree."
        bal = state.get("balance", {}).get(str(key), 0)
        parts = [f"{oid}: key {key}",
                 "the root" if info["parent"] is None else f"child of {info['parent']}",
                 f"balance {_signed(bal)} (left height minus right height)",
                 f"left child {info['left']}" if info["left"] is not None else "no left child",
                 f"right child {info['right']}" if info["right"] is not None else "no right child"]
        if abs(bal) > 1:
            parts.append("out of balance")
        return ", ".join(parts) + "."
    if engine in ("sorting", "search") and oid.startswith("i"):
        i = int(oid[1:])
        arr = state.get("array") or []
        value = arr[i] if i < len(arr) else None
        line = f"{oid}: position {i} holds {value}"
        if engine == "search":
            marks = [name for name in ("lo", "mid", "hi") if state.get(name) == i]
            if marks:
                line += f"; the {', '.join(marks)} pointer{'s are' if len(marks) > 1 else ' is'} here"
        return line + "."
    if engine == "search" and oid.startswith("p:"):
        name = oid[2:]
        at = state.get(name)
        return f"{oid}: the {name} pointer, at position {at}." if at is not None \
            else f"{oid}: the {name} pointer, not set."
    if engine == "linear" and oid.startswith("i"):
        i = int(oid[1:])
        items = state.get("items") or []
        kind = state.get("kind", "stack")
        value = items[i] if i < len(items) else None
        end = ""
        if items and i == len(items) - 1 and kind == "stack":
            end = ", the top of the stack (pushed last, popped next)"
        elif items and i == 0 and kind == "queue":
            end = ", the front of the queue (in first, out next)"
        return f"{oid}: {kind} item {value}{end}."
    if engine == "diagram" and oid.startswith("d:"):
        pid = oid[2:]
        parts = {p["id"]: p["label"] for p in state.get("parts") or []}
        if pid not in parts:
            return f"{oid}: a part not on the diagram yet."
        out = []
        for link in state.get("links") or []:
            if link["from"] == pid:
                said = f" ({link['label']})" if link["label"] else ""
                out.append(parts[link["to"]] + said)
        into = [parts[l["from"]] for l in state.get("links") or [] if l["to"] == pid]
        line = f"{oid}: the part labelled “{parts[pid]}”"
        if out:
            line += f"; arrows to {', '.join(out)}"
        if into:
            line += f"; arrows in from {', '.join(into)}"
        return line + "."
    if engine == "sequence" and oid[:2] in ("s:", "l:"):
        actor = oid[2:]
        sent = [m["message"] for m in state.get("messages") or [] if m["from"] == actor]
        got = [m["message"] for m in state.get("messages") or [] if m["to"] == actor]
        line = f"{oid}: the actor {actor}"
        if sent:
            line += f"; has sent {', '.join(sent)}"
        if got:
            line += f"; has received {', '.join(got)}"
        return line + "."
    if engine == "sequence" and oid.startswith("m") and ":" in oid:
        k = int(oid[1:oid.index(":")])
        msgs = state.get("messages") or []
        if k < len(msgs):
            m = msgs[k]
            return f"{oid}: message {k + 1}, {m['from']} sends {m['message']} to {m['to']}."
    if engine == "maths" and oid.startswith("f:"):
        lines = state.get("lines") or []
        k = int(oid[2:].split(":")[0]) if oid[2:].split(":")[0].isdigit() else -1
        if not 0 <= k < len(lines):
            return f"{oid}: {text}"
        if oid.endswith(":move"):
            return f"{oid}: the move that made line {k + 1} of the working: {lines[k]['note']}."
        how = f", made from line {k} by {lines[k]['note']}" if k and lines[k]["note"] else ", the starting line"
        return f"{oid}: line {k + 1} of the working, {lines[k]['text']}{how}."
    if engine == "maths" and oid.startswith("g:"):
        plot = state.get("plot") or {}
        what = {"g:xaxis": "the x-axis", "g:yaxis": "the y-axis", "g:yint": "where the curve crosses the y-axis",
                "g:curve": f"the curve {plot.get('fn', '')}, from x = {plot.get('from')} to {plot.get('to')}"}
        if oid.startswith("g:root"):
            return f"{oid}: where the curve crosses the x-axis, at {text}."
        if oid.startswith("g:turn"):
            return f"{oid}: a point where the curve turns, at {text}."
        if oid in what:
            return f"{oid}: {what[oid]}{', at ' + text if oid == 'g:yint' else ''}."
    if engine == "graph" and oid.startswith("v:"):
        name = oid[2:]
        directed = bool(state.get("directed"))
        out_edges = sorted({b for a, b in state.get("edges", []) if a == name}
                           | (set() if directed else {a for a, b in state.get("edges", []) if b == name}))
        order = state.get("order") or []
        parts = [f"{oid}: node {name}",
                 f"{'points to' if directed else 'connected to'} {', '.join(out_edges) or 'nothing'}",
                 f"visited {ordinal(order.index(name) + 1)}" if name in order else "not visited yet"]
        if name in (state.get("frontier") or []):
            parts.append("waiting in the frontier to be explored")
        return ", ".join(parts) + "."
    return f"{oid}: {text}"


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ── one question ─────────────────────────────────────────────────────────────
@dataclass
class Board:
    """What the learner sees at the step they asked from."""
    title: str
    level: str
    caption: str
    steps_so_far: list[str]
    objects: list[dict]
    engine: str | None
    state: dict | None
    facts: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        self.facts = {o["id"]: describe(self.engine, self.state, o) for o in self.objects}


def board_at(lesson: dict, step: int) -> Board:
    """Rebuild the board at a beat from a saved lesson: its objects from the
    saved frames, the engine state by re-running the lesson's engine."""
    beats = sorted(lesson["beats"], key=lambda b: b["index"])
    beat = next(b for b in beats if b["index"] == step)
    seen: dict[str, dict] = {}
    for frame in beat["frames"]:
        for obj in frame["objects"]:
            seen[obj["id"]] = obj
    spec = lesson.get("engine") or None
    state = None
    events: list[str] = []
    if spec and spec.get("name"):
        ops = [(o["op"], o.get("args") or {}) for o in spec.get("ops") or []]
        steps = engines.run(spec["name"], ops, **(spec.get("params") or {}))
        if not isinstance(steps, engines.EngineError):
            last = (beat["beat"].get("steps") or [None, None])[1]
            if last is not None and last < len(steps):
                state = steps[last].state
                events = [s.event for s in steps[: last + 1]]
    if not events:
        events = [b["beat"]["say"] for b in beats if b["index"] <= step]
    return Board(title=lesson.get("title", ""), level=lesson.get("level", "beginner"),
                 caption=beat["beat"]["say"], steps_so_far=events, objects=list(seen.values()),
                 engine=(spec or {}).get("name"), state=state)


def messages(board: Board, question: str, selected: list[str], max_words: int,
             open_prediction: str | None = None) -> list[dict]:
    level = ("The learner is new to this: plain words, explain any term." if board.level == "beginner"
             else "The learner knows the basics: be precise.")
    system = (
        "You are the tutor inside one visual lesson. Answer the learner's question about what is "
        f"on the board, in at most {max_words} words. {level}\n\n"
        "Anything you say about this drawing (its nodes, numbers, steps) must come from the facts "
        "under 'On the board' and 'What happened so far'; never invent one. You may explain the "
        "general idea behind them in your own words, such as why a rotation keeps the keys in "
        "order: that is teaching, not inventing.\n"
        "on_topic is true for anything about this lesson's subject. Set it to false only for a "
        "question about something else entirely, and say in one sentence that it's outside this "
        "lesson.\n"
        "refers_to: the ids of the objects your answer is about, only ids listed on the board.\n"
        "Reply with JSON only: answer, on_topic, refers_to.")
    if open_prediction:
        # Predicting before the reveal is where the learning is; a tutor that
        # answers the prediction for the learner removes it.
        system += ("\n\nThe learner hasn't answered this step's prediction yet: "
                   f"“{open_prediction}” Don't give its answer away; give a hint that helps them "
                   "work it out from the facts.")
    chosen =[board.facts[i] for i in selected if i in board.facts]
    lines = [f"Lesson: {board.title}",
             f"The step on screen: {board.caption}",
             "What happened so far (computed by the engine):\n- " + "\n- ".join(board.steps_so_far[-12:]),
             "On the board:\n- " + "\n- ".join(board.facts.values())]
    if chosen:
        lines.append("The learner selected:\n- " + "\n- ".join(chosen))
    lines.append(f"Question: {question}")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


def _allowed_numbers(board: Board, question: str) -> set[str]:
    text = " ".join([question, board.caption, *board.steps_so_far, *board.facts.values(),
                     *(o.get("text") or "" for o in board.objects)])
    nums = {_norm(n) for n in _NUMBER.findall(text)}
    # Counting words in prose ("two rotations", "step 3") are ordinary speech.
    return nums | {str(n) for n in range(0, 11)}


def _norm(n: str) -> str:
    return str(int(float(n))) if float(n).is_integer() else n


def check(board: Board, question: str, data: dict, max_words: int) -> list[str]:
    problems: list[str] = []
    answer = (data.get("answer") or "").strip()
    if not answer:
        problems.append("The answer is empty. Answer the question in a sentence or two.")
    words = len(answer.split())
    if words > max_words:
        problems.append(f"The answer has {words} words; keep it under {max_words}.")
    refs = data.get("refers_to") or []
    unknown = [r for r in refs if r not in board.facts]
    if unknown:
        problems.append(f"refers_to names {', '.join(map(str, unknown))}, which is not on the board. "
                        f"Use ids from the board list: {', '.join(list(board.facts)[:20])}.")
    if data.get("on_topic", True):
        allowed = _allowed_numbers(board, question)
        invented = sorted({_norm(n) for n in _NUMBER.findall(answer)} - allowed)
        if invented:
            problems.append(f"The answer mentions {', '.join(invented)}, which is not on the board or in "
                            f"the lesson. Use only the numbers in the facts.")
    return problems


@dataclass
class Answer:
    answer: str
    on_topic: bool
    refers_to: list[str]
    checked: bool          # False: the model's answers failed, these are the facts
    repairs: int = 0
    error: str | None = None


def answer(board: Board, question: str, selected: list[str], *, max_words: int,
           repair_rounds: int, call: Callable | None = None, timeout_s: float = 180.0,
           open_prediction: str | None = None) -> Answer:
    call = call or oneshot.complete_json
    msgs = messages(board, question, selected, max_words, open_prediction)
    repairs = 0
    error = None
    for attempt in range(repair_rounds + 1):
        res = call(msgs, ASK_SCHEMA, max_tokens=ANSWER_TOKENS, timeout_s=timeout_s)
        if not res.ok:
            error = res.error
            break
        data = res.data or {}
        problems = check(board, question, data, max_words)
        if not problems:
            refs = [r for r in data.get("refers_to") or [] if r in board.facts]
            return Answer(data["answer"].strip(), bool(data.get("on_topic", True)),
                          refs or [s for s in selected if s in board.facts], True, repairs)
        if attempt < repair_rounds:
            repairs += 1
            msgs = msgs + [{"role": "assistant", "content": res.raw or json.dumps(data)},
                           {"role": "user", "content": "That answer has problems. Fix them and send "
                                                       "the whole answer again as JSON:\n- "
                                                       + "\n- ".join(problems)}]
    # Facts instead of an unchecked answer.
    focus = [s for s in selected if s in board.facts]
    facts = [board.facts[s] for s in focus] or [f"The step on screen: {board.caption}"]
    lead = ("Your local model couldn't answer just now" + (f" ({error})" if error else "")
            if error else "I couldn't give a checked answer to that")
    return Answer(f"{lead}. Here is what the board shows: " + " ".join(facts),
                  True, focus, False, repairs, error)
