"""Asking about the drawing: select objects, ask a question, get an answer
attached to them that stays on this lesson.

What keeps an answer honest is the same rule as the rest of the pipeline: the
model never supplies facts, only words. The engine state at the learner's step
is turned into plain facts ("node 30: balance +2, left child 20, no right
child"), the model is told to use only those, and its answer is checked:
- it may only point at objects that are on the board;
- every number it mentions must be one the board, the question or the
  lesson's own captions contain (a cheap, exact catch for invented values);
- it may only name objects that are drawn, or that the next step draws
  (narration), and a beginner's answer explains the terms it leans on (level);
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

from ..cognition import drift
from ..models import oneshot
from ..models.oneshot import JsonResult
from ..settings import tunables
from . import engines, narration, validate

ASK_SCHEMA = {"type": "object", "properties": {
    "answer": {"type": "string"},
    "on_topic": {"type": "boolean"},
    "refers_to": {"type": "array", "items": {"type": "string"}},
    # What the answer says about the lesson's material. Each claim is either
    # general (common knowledge, shown as such) or quotes a page of the material.
    "claims": {"type": "array", "items": {"type": "object", "properties": {
        "text": {"type": "string"},
        "source": {"type": "string", "enum": ["general", "page"]},
        "asset_id": {"type": "string"},
        "page": {"type": "integer"},
        "quote": {"type": "string"},
    }, "required": ["text", "source"]}},
}, "required": ["answer", "on_topic", "refers_to"]}

# Characters per token, for the brief's budget. Conservative on purpose: a
# prompt that runs over the window loses its start, which is the worst place.
CHARS_PER_TOKEN = 3.5
PAGE_CHARS = 600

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
    # The pages of the lesson's material the drawing cites: the only pages a
    # claim may quote.
    material: list[dict] = field(default_factory=list)
    # What the lesson plan draws, by id, for the narration check: everything drawn
    # at this step or an earlier one; what the next steps draw, as far ahead as
    # `drift.narration_lookahead`; and what only later steps draw. Ids only: the
    # label of a maths line is the next result, which a prediction may still be
    # waiting for. `universe` is every engine object the plan ever draws, with
    # its label, for finding a diagram part by name.
    seen: set[str] = field(default_factory=set)
    upcoming: set[str] = field(default_factory=set)
    later: set[str] = field(default_factory=set)
    universe: dict[str, str] = field(default_factory=dict)
    # The terms the lesson has explained up to this step, for the level check.
    defined: list[str] = field(default_factory=list)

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
    cited = {(src.get("asset_id"), src.get("page"))
             for b in beats for src in (b["beat"].get("sources") or [])}
    pages = [m for m in (lesson.get("material") or []) if (m.get("asset_id"), m.get("page")) in cited]
    drawn, coming, later, universe = _plan_objects(beats, step, int(tunables.get("drift.narration_lookahead")))
    defined = [d for b in beats if b["index"] <= step for d in b["beat"].get("defines") or []]
    return Board(title=lesson.get("title", ""), level=lesson.get("level", "beginner"),
                 caption=beat["beat"]["say"], steps_so_far=events, objects=list(seen.values()),
                 engine=(spec or {}).get("name"), state=state, material=pages, seen=drawn,
                 upcoming=coming, later=later, universe=universe, defined=defined)


def _plan_objects(beats: list[dict], step: int, lookahead: int):
    """The lesson plan's engine objects, split by when it draws them: by `step`
    (and so seen), by the next `lookahead` steps (about to be drawn), and after."""
    per_beat = {b["index"]: {o["id"]: o.get("text") or "" for f in b["frames"] for o in f["objects"]
                             if o.get("kind") == "engine"} for b in beats}
    drawn = {i for k, objs in per_beat.items() if k <= step for i in objs}
    coming: set[str] = set()
    later: set[str] = set()
    for k in sorted(per_beat):
        if k <= step:
            continue
        for oid in per_beat[k]:
            if oid in drawn or oid in coming:
                continue
            if k <= step + lookahead:
                coming.add(oid)
            else:
                later.add(oid)
    universe = {i: label for objs in per_beat.values() for i, label in objs.items()}
    return drawn, coming, later - coming, universe


def _budget_chars() -> int:
    return int(float(tunables.get("drift.brief_tokens")) * CHARS_PER_TOKEN)


def _fit(board: Board, selected: list[str], fixed_chars: int) -> tuple[list[str], list[str]]:
    """The history and the other facts that fit the brief's budget.

    Dropped in this order: the facts for objects the learner did not select
    (from the end of the board list), then the oldest steps of what happened.
    The steps are the sequence the answer must follow, so they go last. Never
    dropped: the lesson, the step on screen, the question, the selected
    objects' facts."""
    budget = _budget_chars()
    steps = list(board.steps_so_far[-12:])
    others = [v for k, v in board.facts.items() if k not in selected]
    chosen = [board.facts[i] for i in selected if i in board.facts]

    def size() -> int:
        return fixed_chars + sum(len(x) + 3 for x in steps + others + chosen)

    while size() > budget and others:
        others.pop()
    while size() > budget and steps:
        steps.pop(0)
    return steps, others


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
        "refers_to: the ids of the objects your answer is about, only ids listed on the board. "
        "If the learner selected objects, your answer is about them.\n")
    system += ("Name only objects listed under 'On the board' or 'Coming next'. An object that is not drawn "
               "yet is not yours to mention.\n")
    terms = [t for t in validate.glossary(board.level) if t not in board.defined]
    if terms:
        system += ("This learner has not met these terms: " + ", ".join(terms) + ". If you use one, explain "
                   "it in the same sentence.\n")
    if board.material:
        system += ("claims: each statement you make about the lesson's material is a claim. Give it "
                   "source 'page' with its asset_id, page and a quote copied exactly from that page, "
                   "or source 'general' if it is common knowledge the material does not state.\n")
    system += "Reply with JSON only: answer, on_topic, refers_to, claims."
    if open_prediction:
        # Predicting before the reveal is where the learning is; a tutor that
        # answers the prediction for the learner removes it.
        system += ("\n\nThe learner hasn't answered this step's prediction yet: "
                   f"“{open_prediction}” Don't give its answer away; give a hint that helps them "
                   "work it out from the facts.")
    chosen = [board.facts[i] for i in selected if i in board.facts]
    pages = [f"[{m.get('asset_id')} p.{m.get('page')}] {str(m.get('text', ''))[:PAGE_CHARS]}"
             for m in board.material]
    coming = sorted(board.upcoming)
    fixed = (len(board.title) + len(board.caption) + len(question) + sum(len(p) for p in pages)
             + sum(len(c) + 3 for c in coming) + len(system) // 4)
    steps, others = _fit(board, selected, fixed)
    lines = [f"Lesson: {board.title}",
             f"The step on screen: {board.caption}",
             "What happened so far (computed by the engine):\n- " + "\n- ".join(steps),
             "On the board:\n- " + "\n- ".join([*chosen, *others])]
    if coming:
        lines.append("Coming next (the next step draws these; you may mention them as coming):\n- "
                     + "\n- ".join(coming))
    if chosen:
        lines.append("The learner selected:\n- " + "\n- ".join(chosen))
    if pages:
        lines.append("From the lesson's material:\n" + "\n".join(pages))
    lines.append(f"Question: {question}")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


def _allowed_numbers(board: Board, question: str) -> set[str]:
    text = " ".join([question, board.caption, *board.steps_so_far, *board.facts.values(),
                     *(o.get("text") or "" for o in board.objects)])
    nums = {_norm(n) for n in _NUMBER.findall(text)}
    # An answer that says "next we insert 40" is narrating the step after this
    # one: the number in the id of an object about to be drawn is the plan's.
    nums |= {_norm(n) for oid in board.upcoming for n in re.findall(r"-?\d+", oid)}
    # Counting words in prose ("two rotations", "step 3") are ordinary speech.
    return nums | {str(n) for n in range(0, 11)}


def _norm(n: str) -> str:
    return str(int(float(n))) if float(n).is_integer() else n


def checks_for(board: Board, question: str, selected: list[str], data: dict, max_words: int) -> list[drift.Result]:
    """The rule checks on one reply, each with its outcome. Judges run separately."""
    answer = (data.get("answer") or "").strip()
    results = [drift.format_check(answer, max_words)]
    refs = data.get("refers_to") or []
    unknown = [r for r in refs if r not in board.facts]
    problems: list[str] = []
    if unknown:
        problems.append(f"refers_to names {', '.join(map(str, unknown))}, which is not on the board. "
                        f"Use ids from the board list: {', '.join(list(board.facts)[:20])}.")
    on_topic = data.get("on_topic", True)
    if on_topic:
        allowed = _allowed_numbers(board, question)
        invented = sorted({_norm(n) for n in _NUMBER.findall(answer)} - allowed)
        if invented:
            problems.append(f"The answer mentions {', '.join(invented)}, which is not on the board or in "
                            f"the lesson. Use only the numbers in the facts.")
    results.append(drift.Result("grounded", not problems, " ".join(problems)))
    refers_known = [r for r in refs if r in board.facts]
    results.append(drift.focus_check(refers_known, selected))
    results.append(drift.convention_check(answer, board.facts.values()))
    results.append(drift.citation_check(data.get("claims") or [], board.material))
    results.append(narration_check(board, question, answer, on_topic))
    results.append(drift.level_check(answer, validate.glossary(board.level), [*board.defined, question]))
    return results


def _drawn(board: Board) -> set[str]:
    """Ids the learner can see or has seen. Positions between the first and last
    cell of a windowed array are drawn too, as the ellipsis between them."""
    drawn = set(board.seen) | set(board.facts)
    cells = [int(i[1:]) for i in drawn if re.fullmatch(r"i\d+", i)]
    if "ellipsis" in drawn and cells:
        drawn |= {f"i{k}" for k in range(min(cells), max(cells) + 1)}
    return drawn


def narration_check(board: Board, question: str, answer: str, on_topic: bool = True) -> drift.Result:
    """Does the answer name only objects that are drawn, or that the next step
    draws? What the learner named in their question may be said back to them. An
    answer marked off topic is about nothing on the board, so it names nothing."""
    if not on_topic:
        return drift.Result("narration", None, "not checked: the answer is off topic")
    named = narration.named_objects(board.engine, answer, board.universe)
    named -= narration.named_objects(board.engine, question, board.universe)
    return drift.narration_check(named, _drawn(board), board.upcoming, board.later)


def check(board: Board, question: str, data: dict, max_words: int) -> list[str]:
    """The problems with one reply, as sentences the model can act on."""
    return [r.detail for r in checks_for(board, question, [], data, max_words) if r.failed]


@dataclass
class Answer:
    answer: str
    on_topic: bool
    refers_to: list[str]
    checked: bool          # False: the model's answers failed, these are the facts
    repairs: int = 0
    error: str | None = None
    # Every attempt and what each check found, for the record.
    trail: list[tuple[int, list[drift.Result]]] = field(default_factory=list)
    # True when at least one judge ran on the reply that was given.
    judged: bool = False


def _not_judged(messages, schema, **kw) -> JsonResult:
    """The judge when the caller brought its own model: those checks are not run."""
    return JsonResult(None, "no judge in this context", "", 0, 0)


def answer(board: Board, question: str, selected: list[str], *, max_words: int,
           repair_rounds: int, call: Callable | None = None, timeout_s: float = 180.0,
           open_prediction: str | None = None, judge: Callable | None = None,
           judge_timeout_s: float = 60.0) -> Answer:
    """Answer a question about the board, checked, with at most `repair_rounds`
    repairs. Rules run first; the judges run only on a reply the rules passed.
    If nothing passes, the board's own facts are given instead, labelled as such."""
    given = call is not None
    call = call or oneshot.complete_json
    if judge is None:
        judge = _not_judged if given else oneshot.complete_json
    msgs = messages(board, question, selected, max_words, open_prediction)
    repairs = 0
    error = None
    trail: list[tuple[int, list[drift.Result]]] = []
    for attempt in range(repair_rounds + 1):
        res = call(msgs, ASK_SCHEMA, max_tokens=ANSWER_TOKENS, timeout_s=timeout_s)
        if not res.ok:
            error = res.error
            break
        data = res.data or {}
        results = checks_for(board, question, selected, data, max_words)
        text = (data.get("answer") or "").strip()
        if not any(r.failed for r in results) and data.get("on_topic", True) and text:
            results += drift.judged_checks(judge, question, text, list(board.facts.values()),
                                           timeout_s=judge_timeout_s)
        trail.append((attempt, results))
        problems = [r.detail for r in results if r.failed]
        if not problems:
            refs = [r for r in data.get("refers_to") or [] if r in board.facts]
            judged = any(r.passed is not None for r in results if r.check in drift.JUDGE_CHECKS)
            return Answer(text, bool(data.get("on_topic", True)),
                          refs or [s for s in selected if s in board.facts], True, repairs, None, trail, judged)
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
    ask_back = "" if focus else " Can you point at the part of the drawing you mean?"
    return Answer(f"{lead}. Here is what the board shows: " + " ".join(facts) + "." + ask_back,
                  True, focus, False, repairs, error, trail, False)
