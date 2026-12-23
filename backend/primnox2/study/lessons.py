"""Study lessons: what the Study screen lists, opens and resumes.

A lesson is generated once and then kept. Generation runs on a background
thread and writes each beat into the row as Gemma finishes it, so the screen
can poll the lesson and show beats as they arrive; a lesson reopened tomorrow
reads the same row and resumes at its saved step.

Two ways a lesson is made:
- From Gemma: the pipeline in service.build_plan (outline, engine, narration
  with repair and fallback). Always playable once it has a plan.
- Built in: a fixed engine example for the common topics, captioned by the
  skeleton with no model at all. "Quick lessons" use these directly, and a
  Gemma lesson falls back to one when the model can't produce an outline
  (Ollama not running, a cloud model active), so a lesson on a known topic
  opens either way.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from functools import partial
from typing import Callable

from ..ids import new_id
from ..storage import db
from ..cognition import drift
from ..models import oneshot, spend
from . import ask as asking, checks, course_map, courses, engines, generate, material, service, simulate, skeleton, validate
from .plan_schema import LEVELS, SCHEMA_VERSION

log = logging.getLogger(__name__)

STYLES = ("whiteboard", "clean")
TOPIC_MAX_CHARS = 300
QUESTION_MAX_CHARS = 500

# Status of a lesson row. `generating` only while a thread here owns it.
# A model lesson where some beats kept their computed captions is still the
# model's lesson, so it is ready (with a note); `fallback` is reserved for a
# lesson that is wholly the built-in one.
_OUTCOME_STATUS = {"ok": "ready", "fallback": "ready", "partial": "partial", "failed": "failed"}

# The lessons a thread here is writing, and since when.
_running: dict[str, int] = {}
_running_lock = threading.Lock()


# ── built-in lessons ─────────────────────────────────────────────────────────
def _ops(op: str, key: str, values) -> list[dict]:
    return [{"op": op, "args": {key: v}} for v in values]


# Each example is chosen to show the case the topic is about: the AVL keys
# trigger all four rotation cases, the search misses once before it hits.
BUILT_IN: dict[str, dict] = {
    "avl": {"title": "AVL rotations", "concepts": ["AVL tree", "balance", "rotation"],
            "engine": {"name": "avl", "params": {},
                       "ops": _ops("insert", "key", (30, 20, 10, 40, 50, 35))}},
    "binary_search": {"title": "Binary search", "concepts": ["binary search", "sorted array"],
                      "engine": {"name": "search",
                                 "params": {"array": [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]},
                                 "ops": _ops("binary_search", "target", (23,))}},
    "merge_sort": {"title": "Merge sort", "concepts": ["merge sort", "divide and conquer"],
                   "engine": {"name": "sorting", "params": {"array": [6, 3, 8, 1, 5, 2]},
                              "ops": _ops("sort", "algorithm", ("merge",))}},
    "quick_sort": {"title": "Quick sort", "concepts": ["quick sort", "pivot", "partition"],
                   "engine": {"name": "sorting", "params": {"array": [4, 7, 2, 6, 1, 5]},
                              "ops": _ops("sort", "algorithm", ("quick",))}},
    "insertion_sort": {"title": "Insertion sort", "concepts": ["insertion sort"],
                       "engine": {"name": "sorting", "params": {"array": [5, 2, 4, 1, 3]},
                                  "ops": _ops("sort", "algorithm", ("insertion",))}},
    "bubble_sort": {"title": "Bubble sort", "concepts": ["bubble sort", "adjacent swaps", "passes"],
                    "engine": {"name": "sorting", "params": {"array": [5, 1, 4, 2, 3]},
                               "ops": _ops("sort", "algorithm", ("bubble",))}},
    "selection_sort": {"title": "Selection sort", "concepts": ["selection sort", "minimum"],
                       "engine": {"name": "sorting", "params": {"array": [5, 3, 4, 1, 2]},
                                  "ops": _ops("sort", "algorithm", ("selection",))}},
    "bfs": {"title": "Breadth-first search", "concepts": ["graph", "breadth-first search", "queue"],
            "engine": {"name": "graph",
                       "params": {"nodes": ["a", "b", "c", "d", "e", "f"],
                                  "edges": [["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"],
                                            ["d", "f"]], "directed": False},
                       "ops": _ops("bfs", "start", ("a",))}},
    "dfs": {"title": "Depth-first search", "concepts": ["graph", "depth-first search", "stack"],
            "engine": {"name": "graph",
                       "params": {"nodes": ["a", "b", "c", "d", "e", "f"],
                                  "edges": [["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"],
                                            ["d", "f"]], "directed": False},
                       "ops": _ops("dfs", "start", ("a",))}},
    "stack": {"title": "Stacks: last in, first out", "concepts": ["stack", "push", "pop"],
              "engine": {"name": "linear", "params": {"kind": "stack", "items": []},
                         "ops": _ops("push", "value", ("a", "b", "c")) + [{"op": "pop", "args": {}}]}},
    "stack_vs_queue": {"title": "Stack vs queue", "concepts": ["stack", "queue", "LIFO", "FIFO"],
                       "engine": {"name": "linear", "params": {"kind": "both", "items": []},
                                  # Four in, two out: each removal differs (d and a,
                                  # then c and b). With three, the second gave b twice.
                                  "ops": _ops("add", "value", ("a", "b", "c", "d"))
                                  + [{"op": "remove", "args": {}}, {"op": "remove", "args": {}}]}},
    "queue": {"title": "Queues: first in, first out", "concepts": ["queue", "enqueue", "dequeue"],
              "engine": {"name": "linear", "params": {"kind": "queue", "items": []},
                         "ops": _ops("enqueue", "value", (1, 2, 3)) + [{"op": "dequeue", "args": {}}]}},
}

# Which built-in lesson a topic asks for: the quick chips, and the fallback
# when the model can't write a lesson. Order matters: "quick sort" must not
# match the generic "sort", and "depth-first search on a graph" must not
# match "graph". Each pattern names the lesson itself, not a word it shares
# with other subjects — a live run handed "partition of india" Quick sort and
# "earth's rotation" AVL rotations — and the second pattern rules out topics
# that use the word for something else.
_OTHER_SORTS = (r"\b(heap|counting|radix|bucket|shell|tim|topological|cocktail|bogo|gnome|"
                r"pancake|comb|cycle|tree)[- ]?sort")
_MATCH = [
    ("avl", r"\bavl\b|self[- ]balanc|tree rotation|rotations? in (an? )?(avl|bst|binary)|"
            r"balanced (binary )?(search )?tree", None),
    ("binary_search", r"binary search|bisect", r"binary search tree|\bbst\b"),
    ("merge_sort", r"merge ?sort", None),
    ("quick_sort", r"quick ?sort|lomuto|hoare partition", None),
    ("bubble_sort", r"bubble ?sort", None),
    ("selection_sort", r"selection ?sort", None),
    ("insertion_sort", r"insertion ?sort|\bsort(ing)?\b(?!\s+of\b)", _OTHER_SORTS),
    ("dfs", r"\bdfs\b|depth[- ]first", None),
    ("bfs", r"\bbfs\b|breadth[- ]first|shortest hop|unweighted graph|graph (traversal|search)|"
            r"level[- ]order", None),
    ("stack_vs_queue", r"\b(stacks?|lifo)\b.*\b(queues?|fifo)\b|\b(queues?|fifo)\b.*\b(stacks?|lifo)\b",
     r"priority queue|message queue|full[- ]stack|tech(nology)? stack|call stack"),
    ("queue", r"\bqueues?\b|fifo|first in,? first out", r"priority queue|message queue"),
    ("stack", r"\bstacks?\b|lifo|last in,? first out",
     r"full[- ]stack|tech(nology)? stack|stack ?overflow|stack exchange|haystack"),
]


def match_built_in(topic: str) -> str | None:
    text = topic.lower()
    for key, pattern, unless in _MATCH:
        if re.search(pattern, text) and not (unless and re.search(unless, text)):
            return key
    return None


def _skeleton(engine: dict, lesson: dict, row, *, max_beats: int | None = None) -> dict:
    """The lesson its engine gives by itself, every caption computed."""
    from ..settings import tunables
    return skeleton.build(engine["name"], engine, beat_goals=[], level=lesson.get("level", row["depth"]),
                          title=lesson.get("title", row["title"]), concepts=lesson.get("concepts") or [],
                          max_beats=max_beats or int(tunables.get("drawing.max_beats")),
                          max_words=int(tunables.get("drawing.max_words_per_beat")))


def built_in_plan(key: str, level: str) -> dict:
    spec = BUILT_IN[key]
    from ..settings import tunables
    return skeleton.build(spec["engine"]["name"], spec["engine"], beat_goals=[], level=level,
                          title=spec["title"], concepts=spec["concepts"],
                          max_beats=int(tunables.get("drawing.max_beats")),
                          max_words=int(tunables.get("drawing.max_words_per_beat")))


CLOSED = "Primnox closed while this lesson was being written."


# ── rows ─────────────────────────────────────────────────────────────────────
def _summary(row, answers: list[tuple[int, bool, bool]] | None = None,
             course_id: str | None = None) -> dict:
    """A lesson as a list row, with what the Study home shows about it.

    `answers` holds, per prediction answered, (step, first answer correct,
    answered correctly since). What they first thought is what `right`
    counts; a miss stays a weak spot only until they get it right."""
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else None
    beats = sorted(lesson["beats"], key=lambda b: b["index"]) if lesson else []
    engine = (lesson or {}).get("engine") or {}
    step = row["current_step"]
    left_s = sum(b.get("duration_s", 0) for b in beats if b["index"] >= step)
    predict_steps = [b["index"] for b in beats if b["beat"].get("predict")]
    answers = answers or []
    return {"id": row["id"], "title": row["title"], "topic": row["topic"], "depth": row["depth"],
            "style": row["style"], "status": row["status"], "current_step": step,
            "beats": len(beats), "reason": row["reason"],
            "limit_reached": spend.LIMIT_WORDS in (row["reason"] or ""),
            "engine": engine.get("name"),
            "engine_kind": _engine_kind(engine),
            "minutes_left": int(-(-left_s // 60)) if beats else 0,
            "predictions": len(predict_steps),
            "answered": len(answers),
            "right": sum(1 for _, ok, _ in answers if ok),
            "missed_steps": [s for s, _, fixed in answers if not fixed],
            "waiting_at_prediction": step in predict_steps and step not in {s for s, _, _ in answers},
            "course_id": course_id,
            "writing_since": _running.get(row["id"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"]}


def _engine_kind(engine: dict) -> str | None:
    """Which of its engine's subjects a lesson is on: the sort, the traversal,
    stack or queue. Without it every sort was listed as an insertion sort."""
    ops = engine.get("ops") or [{}]
    if engine.get("name") == "sorting":
        return (ops[0].get("args") or {}).get("algorithm")
    if engine.get("name") == "graph":
        return ops[0].get("op")
    return (engine.get("params") or {}).get("kind") if engine.get("name") == "linear" else None


def _first_answers() -> dict[str, list[tuple[int, bool, bool]]]:
    out: dict[str, dict[int, tuple[bool, bool]]] = {}
    for a in db.connect().execute(
            "SELECT lesson_id, step, correct FROM study_attempts WHERE deleted_at IS NULL ORDER BY created_at"):
        steps = out.setdefault(a["lesson_id"], {})
        first, fixed = steps.get(a["step"], (bool(a["correct"]), False))
        steps[a["step"]] = (first, fixed or bool(a["correct"]))
    return {k: [(s, first, fixed) for s, (first, fixed) in sorted(v.items())] for k, v in out.items()}


# How far back the Study home's week of activity looks, with a day's slack so
# the oldest local day is whole in any timezone.
ACTIVITY_MS = 8 * 24 * 3600 * 1000


def recent_answers() -> list[int]:
    """When the learner answered something lately, in a lesson or in Review
    (UTC ms); the screen groups them into its own local days."""
    since = service.now_ms() - ACTIVITY_MS
    return [r[0] for r in db.connect().execute(
        "SELECT a.created_at AS at FROM study_attempts a JOIN study_lessons l ON l.id = a.lesson_id"
        " WHERE a.deleted_at IS NULL AND l.deleted_at IS NULL AND a.created_at >= ?"
        " UNION ALL SELECT created_at FROM study_reviews WHERE created_at >= ?"
        " ORDER BY at", (since, since))]


def _row(lesson_id: str):
    return db.connect().execute(
        "SELECT * FROM study_lessons WHERE id = ? AND deleted_at IS NULL", (lesson_id,)).fetchone()


def _update(lesson_id: str, **fields) -> None:
    fields["updated_at"] = service.now_ms()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with db.tx() as c:
        c.execute(f"UPDATE study_lessons SET {cols} WHERE id = ? AND deleted_at IS NULL",
                  (*fields.values(), lesson_id))


def list_lessons(*, unopened: bool = False) -> list[dict]:
    """The student's lessons, newest first. `unopened` is with those written
    before anybody asked (ahead.py)."""
    _settle_orphans()
    rows = db.connect().execute(
        "SELECT l.*, a.lesson_id IS NOT NULL AS unopened FROM study_lessons l"
        " LEFT JOIN study_lessons_ahead a ON a.lesson_id = l.id WHERE l.deleted_at IS NULL"
        " ORDER BY l.updated_at DESC").fetchall()
    rows = [r for r in rows if unopened or not r["unopened"]]
    answers = _first_answers()
    in_course = courses.course_ids()
    return [{**_summary(r, answers.get(r["id"]), in_course.get(r["id"])), "unopened": bool(r["unopened"])} for r in rows]


def get(lesson_id: str) -> dict | None:
    _settle_orphans()
    row = _row(lesson_id)
    if row is None:
        return None
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else None
    attempts = db.connect().execute(
        "SELECT step, choice, correct, created_at, memory_entry_id FROM study_attempts"
        " WHERE lesson_id = ? AND deleted_at IS NULL ORDER BY created_at", (lesson_id,)).fetchall()
    branches = db.connect().execute(
        "SELECT * FROM study_branches WHERE lesson_id = ? AND deleted_at IS NULL ORDER BY created_at",
        (lesson_id,)).fetchall()
    return {**_summary(row, _first_answers().get(lesson_id), courses.course_ids().get(lesson_id)),
            "lesson": {k: v for k, v in lesson.items() if k not in ("rest", "left", "asked")} if lesson else None,
            "unwritten": _to_finish(row, lesson),
            "questions": _questions(row, lesson),
            "attempts": [{"step": a["step"], "choice": a["choice"], "correct": bool(a["correct"]),
                          "created_at": a["created_at"], "memory_entry_id": a["memory_entry_id"]}
                         for a in attempts],
            "branches": [_branch(b) for b in branches],
            "objects": [_object(o) for o in db.connect().execute(
                "SELECT * FROM study_canvas_objects WHERE lesson_id = ? AND deleted_at IS NULL"
                " ORDER BY created_at", (lesson_id,)).fetchall()],
            "try_value": None if (lesson or {}).get("rest") else _try_value_kind(lesson),
            "simulate": simulate.available((lesson or {}).get("engine"))}


def _object(row) -> dict:
    return {"id": row["id"], "kind": row["kind"], "x": row["x"], "y": row["y"], "w": row["w"],
            "h": row["h"], "data": json.loads(row["data_json"]), "created_by": row["created_by"]}


def _branch(row) -> dict:
    return {"id": row["id"], "step": row["step"], "question": row["question"],
            "selected": json.loads(row["selected_json"]), "answer": row["answer"],
            "refers_to": json.loads(row["refers_json"]), "on_topic": bool(row["on_topic"]),
            "checked": bool(row["checked"]), "created_at": row["created_at"]}


def _settle_orphans() -> None:
    """A lesson left `generating` by a run this process doesn't own (the app
    closed mid-generation) keeps the beats it saved: it becomes partial, or
    failed if nothing arrived. Without this it would spin forever.

    The rows are read before the live set, and only a row still `generating` is
    written: a lesson that starts or finishes in between is never settled."""
    rows = db.connect().execute(
        "SELECT id, lesson_json FROM study_lessons WHERE status = 'generating' AND deleted_at IS NULL"
    ).fetchall()
    with _running_lock:
        live = set(_running)
    for r in rows:
        if r["id"] in live:
            continue
        has_beats = bool(r["lesson_json"]) and bool(json.loads(r["lesson_json"]).get("beats"))
        with db.tx() as c:
            c.execute("UPDATE study_lessons SET status = ?, reason = ?, updated_at = ?"
                      " WHERE id = ? AND status = 'generating' AND deleted_at IS NULL",
                      ("partial" if has_beats else "failed",
                       CLOSED, service.now_ms(), r["id"]))


# ── creating ─────────────────────────────────────────────────────────────────
class LessonError(ValueError):
    """A request the Study screen can show as-is."""


def create(topic: str, *, depth: str = "beginner", style: str = "whiteboard",
           quick: bool = False, background: bool = True, call=None,
           course_id: str | None = None, ahead: bool = False) -> dict:
    """`ahead` is a lesson nobody has asked for yet (ahead.py)."""
    from . import ahead as written_ahead
    topic = " ".join((topic or "").split())
    if not topic:
        raise LessonError("Type a topic to learn, like “AVL rotations”.")
    if len(topic) > TOPIC_MAX_CHARS:
        raise LessonError(f"Keep the topic under {TOPIC_MAX_CHARS} characters.")
    if depth not in LEVELS:
        raise LessonError(f"Depth must be one of: {', '.join(LEVELS)}.")
    if style not in STYLES:
        raise LessonError(f"Style must be one of: {', '.join(STYLES)}.")

    if course_id is not None and courses.get(course_id) is None:
        raise LessonError("That course doesn't exist any more.")
    if course_id is not None and not quick and not ahead and (
            there := written_ahead.waiting(course_id, topic, depth)):
        written_ahead.opened(there)
        return get(there)
    brief = courses.brief(course_id)

    key = match_built_in(topic)
    if quick and key is None:
        raise LessonError("There's no built-in lesson for that topic. Turn off Quick to have "
                          "the model write one.")

    lesson_id = new_id("ls")
    ts = service.now_ms()
    # Known as running before its row exists: a list read between the two took
    # the new lesson for one left behind by a closed app, and marked it failed
    # while it was being written.
    with _running_lock:
        _running[lesson_id] = ts
    handed_over = False
    try:
        with db.tx() as c:
            c.execute(
                "INSERT INTO study_lessons (id, title, topic, depth, style, status, current_step,"
                " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (lesson_id, BUILT_IN[key]["title"] if quick else topic[:120], topic, depth, style,
                 "generating", 0, ts, ts))
            if ahead:
                c.execute("INSERT INTO study_lessons_ahead (lesson_id, created_at) VALUES (?,?)", (lesson_id, ts))
        call = call or (written_ahead.caller(lesson_id) if ahead else None)
        if course_id is not None:
            courses.assign(lesson_id, course_id)
        if quick:
            _finish_built_in(lesson_id, key, depth, reason=None, status="ready")
        elif background:
            threading.Thread(target=_generate, args=(lesson_id, topic, depth, call, brief, course_id),
                             name=f"primnox2-lesson-{lesson_id}", daemon=True).start()
            handed_over = True  # _generate lets go of it when it is done
        else:
            _generate(lesson_id, topic, depth, call, brief, course_id)
    finally:
        if not handed_over:
            with _running_lock:
                _running.pop(lesson_id, None)
    return get(lesson_id)


def is_writing() -> bool:
    """Whether the model is at work on any lesson."""
    return bool(_running)


def set_course(lesson_id: str, course_id: str | None) -> dict | None:
    if _row(lesson_id) is None:
        return None
    try:
        courses.assign(lesson_id, course_id)
    except courses.CourseError as exc:
        raise LessonError(str(exc)) from exc
    return get(lesson_id)


def _finish_built_in(lesson_id: str, key: str, depth: str, *, reason: str | None,
                     status: str) -> None:
    plan = built_in_plan(key, depth)
    report = validate.validate(plan)
    if not report.ok:  # a built-in example is a bug if it doesn't validate
        raise RuntimeError(f"built-in lesson {key} is invalid: {report.findings[:3]}")
    _update(lesson_id, title=plan["title"], status=status, reason=reason,
            lesson_json=json.dumps(service.assemble(plan)))


def _material(course_id: str | None, topic: str) -> list[dict]:
    """The course's pages most about the topic, for the lesson to quote. A
    lesson without them is still a lesson, so a failure here only logs."""
    if course_id is None:
        return []
    try:
        return material.pick(course_id, topic, within=course_map.places(course_id, topic))
    except Exception:
        log.exception("couldn't pick course material for %r", topic)
        return []


def _generate(lesson_id: str, topic: str, depth: str, call, brief: str | None = None,
              course_id: str | None = None) -> None:
    sources = _material(course_id, topic)
    # The pages it was given go with the lesson, so the canvas can say which
    # document and page each citation came from.
    saved: dict = {"title": topic[:120], "level": depth, "engine": None, "concepts": [], "beats": [],
                   "material": sources}
    _write(lesson_id, topic, depth, saved,
           lambda **kw: service.build_plan(topic, level=depth, sources=sources or None, brief=brief,
                                           call=call, **kw), call)


def _wants_questions(row, lesson: dict | None) -> bool:
    """Whether a lesson is written, asks nothing, and could: Primnox has no
    engine for it and the model was never asked for questions. Lessons from
    before it was asked are these too."""
    from ..settings import tunables
    return (bool(lesson) and not lesson.get("engine") and "asked" not in lesson and row["status"] == "ready"
            and len(lesson["beats"]) >= 3 and int(tunables.get("drawing.questions")) > 0)


def _add_questions(lesson_id: str, call=None) -> None:
    """Have the model write the questions a finished lesson stops at. The
    lesson is already there to use, and stays as it is if this fails."""
    from ..settings import tunables
    row = _row(lesson_id)
    lesson = json.loads(row["lesson_json"]) if row is not None and row["lesson_json"] else None
    if row is None or not _wants_questions(row, lesson):
        return
    try:
        asks = checks.write(row["title"], lesson, limit=int(tunables.get("drawing.questions")), call=call,
                            timeout_s=float(tunables.get("drawing.call_timeout_s")))
        if asks is not None:
            _update(lesson_id, lesson_json=json.dumps({**checks.put(lesson, asks), "asked": True}))
    except Exception:
        log.exception("couldn't add questions to lesson %s", lesson_id)


def _write(lesson_id: str, topic: str, depth: str, saved: dict, run, call=None) -> None:
    """Run the model over a lesson, saving each beat as it arrives. What is
    still to come is saved with them (`rest`, the beats as Primnox computed
    them; `left`, the ones whose words are still Primnox's), so a lesson cut
    short by anything can be gone on with."""
    def cancelled() -> bool:
        return _row(lesson_id) is None  # deleted while it was being written

    def emit(kind: str, payload: dict) -> None:
        if kind == "lesson.plan_ready":
            saved.update(title=payload["title"], level=payload["level"], engine=payload["engine"],
                         concepts=payload["concepts"], rest=list(payload["computed"]), left={})
            _update(lesson_id, title=payload["title"][:120], lesson_json=json.dumps(saved))
        elif kind == "lesson.beat":
            beat = {k: payload[k] for k in ("index", "beat", "frames", "duration_s", "step_offsets")}
            arrived = all(b["index"] != beat["index"] for b in saved["beats"])
            saved["beats"] = [b for b in saved["beats"] if b["index"] != beat["index"]] + [beat]
            if arrived:
                saved["rest"] = saved["rest"][1:]
            saved["left"].pop(str(beat["index"]), None)
            if payload["left"]:
                saved["left"][str(beat["index"])] = payload["left"]
            _update(lesson_id, lesson_json=json.dumps(saved))

    try:
        out = run(lesson_id=lesson_id, emit=emit, cancelled=cancelled)
        if cancelled():
            return
        if out["plan"] is not None:
            # Rebuilt from the final plan: a beat repaired after it was first
            # saved, or a step offset that changed, is now what is stored.
            total = len(out["plan"]["beats"])
            left = saved["left"]
            reason = out["reason"]
            if out["unanswered"]:
                why = out["stopped_by"] or "The model didn't answer."
                reason = f"{len(left)} of {total} steps use simpler wording from Primnox. {why}"
            elif left:
                reason = (f"{len(left)} of {total} steps use simpler wording from Primnox, because "
                          f"the model's own didn't pass its accuracy checks.")
            sources = saved["material"]
            whole = {**checks.put(service.assemble(out["plan"], sources or None), checks.kept(saved)),
                     "material": sources, "left": left, "rest": []}
            if "asked" in saved:
                whole["asked"] = True
            _update(lesson_id, title=out["plan"]["title"][:120],
                    status=_OUTCOME_STATUS[out["outcome"]], reason=reason,
                    lesson_json=json.dumps(whole))
            if not out["unanswered"]:
                _add_questions(lesson_id, call)
            return
        key = match_built_in(topic)
        # No model to call is a setting to change, said on its own; a local
        # model failing is when "check that Ollama is running" helps.
        setup = out["reason"] in oneshot.SETUP_ERRORS or spend.LIMIT_WORDS in (out["reason"] or "")
        check = " Check that Ollama is running, then try again." if oneshot.active_is_local() else " Try again."
        if key is not None:
            _finish_built_in(lesson_id, key, depth, status="fallback",
                             reason=(f"{out['reason']} Until then, this is the built-in lesson."
                                     if setup else
                                     f"The model couldn't write this lesson "
                                     f"({str(out['reason']).rstrip('.')}), so this is the built-in one."))
        else:
            _update(lesson_id, status="failed",
                    reason=(out["reason"] if setup else
                            f"The model couldn't write this lesson ({str(out['reason']).rstrip('.')}).{check}"))
    except Exception:
        log.exception("lesson %s failed", lesson_id)
        # What was saved is still a lesson; only one with nothing in it has failed.
        _update(lesson_id, status="partial" if saved["beats"] else "failed",
                reason="Something went wrong writing this lesson." + ("" if saved["beats"] else " Try again."))
    finally:
        _asked_at[lesson_id] = service.now_ms()
        with _running_lock:
            _running.pop(lesson_id, None)


# ── finishing one that was cut short ─────────────────────────────────────────
# When the model was last asked about each lesson in this run of the app: one
# it stopped answering is gone on with when it is next opened, but a stopped
# Ollama isn't asked again every time it is.
_asked_at: dict[str, int] = {}
RETRY_MS = 10 * 60 * 1000


def _unwritten(row, lesson: dict | None) -> tuple[dict, dict[int, str]] | None:
    """The whole plan (each beat as written, else as Primnox computed it) and
    the steps the model hasn't written, with why. None when there are none."""
    if not lesson or row["status"] in ("generating", "fallback"):
        return None
    beats = sorted(lesson.get("beats") or [], key=lambda b: b["index"])
    rest, left = lesson.get("rest"), lesson.get("left")
    if rest is None and left is None:
        rest, left = _worked_out(row, lesson, beats) if row["reason"] else ([], {})
    whole = [checks.without(b["beat"]) for b in beats] + list(rest or [])
    todo = {int(k): why for k, why in (left or {}).items()}
    todo |= {i: generate.SILENT for i in range(len(beats), len(whole))}
    if not todo:
        return None
    return {"schema_version": SCHEMA_VERSION, "title": lesson.get("title") or row["title"],
            "level": lesson.get("level") or row["depth"], "concepts": lesson.get("concepts") or [],
            "engine": lesson.get("engine"), "beats": whole}, todo


def _worked_out(row, lesson: dict, beats: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """The same for a lesson made before what was missing was saved with it:
    its engine is run again, and a step that says what the engine says was
    never written. One with no engine was built from goals nobody kept."""
    engine = lesson.get("engine")
    if not engine:
        return [], {}
    try:
        computed = _skeleton(engine, lesson, row)["beats"]
    except Exception:
        log.warning("lesson %s can't be worked out again", row["id"], exc_info=True)
        return [], {}
    have = [b["beat"] for b in beats]
    if [b["steps"] for b in computed[:len(have)]] != [b.get("steps") for b in have]:
        return [], {}
    silent = row["status"] == "partial" or spend.LIMIT_WORDS in row["reason"]
    return computed[len(have):], {str(i): generate.SILENT if silent else generate.REFUSED
                                  for i, b in enumerate(have) if b.get("say") == computed[i]["say"]}


def _to_finish(row, lesson: dict | None) -> dict | None:
    """What the screen says about finishing a lesson: how many steps the model
    still has to write, how many of those aren't there at all, and whether to
    go on without being asked."""
    reason = row["reason"] or ""
    missing = len((lesson or {}).get("rest") or [])
    if row["status"] == "generating":
        return {"steps": missing + len(lesson.get("left") or {}), "missing": missing, "auto": False} if lesson else None
    if row["status"] == "failed":
        # Where nothing was sent at all, there is no answer to have been no use.
        steps, waiting = 0, reason in {CLOSED, *oneshot.SETUP_ERRORS} or spend.LIMIT_WORDS in reason
    elif found := _unwritten(row, lesson):
        plan, todo = found
        steps, waiting = len(todo), generate.SILENT in todo.values()
        missing = len(plan["beats"]) - len(lesson.get("beats") or [])
    else:
        return None
    if waiting:
        waiting = service.now_ms() - _asked_at.get(row["id"], 0) >= RETRY_MS and not (
            spend.LIMIT_WORDS in reason and spend.summary()["reached"]
            and not oneshot.active_is_local())
    return {"steps": steps, "missing": missing, "auto": waiting}


def _questions(row, lesson: dict | None) -> str | None:
    """`writing` while the model writes the questions of a lesson that can
    already be read, `wanted` where the screen should ask for them."""
    if not _wants_questions(row, lesson):
        return None
    if row["id"] in _running:
        return "writing"
    return "wanted" if service.now_ms() - _asked_at.get(row["id"], 0) >= RETRY_MS else None


def resume(lesson_id: str, *, auto: bool = False, background: bool = True, call=None) -> dict | None:
    """Have the model write what a lesson is still missing. `auto` is the
    screen going on by itself: only where the model was never heard from, and
    not again and again. A lesson with nothing in it is written from the start."""
    _settle_orphans()
    with _running_lock:
        taken = lesson_id in _running
        if not taken:
            _running[lesson_id] = service.now_ms()
    if taken:                          # and not from inside the lock: reading takes it
        return get(lesson_id)
    handed_over = False
    try:
        # Read once it is ours, so it can't have been finished in between.
        row = _row(lesson_id)
        lesson = json.loads(row["lesson_json"]) if row is not None and row["lesson_json"] else None
        todo = _to_finish(row, lesson) if row is not None else None
        if todo is not None and (todo["auto"] or not auto):
            work = _what_is_left(row, lesson, auto, call)
            _update(lesson_id, status="generating", reason=None)
        elif row is not None and todo is None and _questions(row, lesson):
            work = partial(_only_questions, lesson_id, call)
        else:
            work = None
        if work is not None and background:
            threading.Thread(target=work, name=f"primnox2-lesson-{lesson_id}", daemon=True).start()
            handed_over = True
        elif work is not None:
            work()
    finally:
        if not handed_over:
            with _running_lock:
                _running.pop(lesson_id, None)
    return get(lesson_id)


def _only_questions(lesson_id: str, call) -> None:
    try:
        _add_questions(lesson_id, call)
    finally:
        _asked_at[lesson_id] = service.now_ms()
        with _running_lock:
            _running.pop(lesson_id, None)


def _what_is_left(row, lesson: dict | None, auto: bool, call) -> Callable[[], None]:
    lesson_id, topic, depth = row["id"], row["topic"], row["depth"]
    course_id = courses.course_ids().get(lesson_id)
    brief = _brief(lesson_id, course_id)
    found = _unwritten(row, lesson)
    if found is None:
        return partial(_generate, lesson_id, topic, depth, call, brief, course_id)
    plan, todo = found
    only = {i for i, why in todo.items() if not auto or why == generate.SILENT}
    here = len(lesson["beats"])
    saved = {**lesson, "material": lesson.get("material") or [], "rest": plan["beats"][here:],
             "left": {str(i): why for i, why in todo.items() if i < here}}
    return partial(_write, lesson_id, topic, depth, saved,
                   partial(service.continue_plan, topic, plan, only, level=plan["level"], brief=brief,
                           sources=saved["material"] or None, call=call),
                   call)


def _brief(lesson_id: str, course_id: str | None) -> str | None:
    """What to write the rest with in mind: the course, and what the learner
    has said about themselves since ("Keeping in mind")."""
    from . import state
    return "\n".join(x for x in (courses.brief(course_id), *state.in_their_words(lesson_id)) if x) or None


# ── using a lesson ───────────────────────────────────────────────────────────
def set_step(lesson_id: str, step: int) -> dict | None:
    row = _row(lesson_id)
    if row is None:
        return None
    beats = len(json.loads(row["lesson_json"])["beats"]) if row["lesson_json"] else 0
    _update(lesson_id, current_step=max(0, min(int(step), max(beats - 1, 0))))
    return get(lesson_id)


def set_style(lesson_id: str, style: str) -> dict | None:
    if style not in STYLES:
        raise LessonError(f"Style must be one of: {', '.join(STYLES)}.")
    if _row(lesson_id) is None:
        return None
    _update(lesson_id, style=style)
    return get(lesson_id)


EVIDENCE_QUESTION_CHARS = 160


def evidence_text(topic: str, question: str, correct: bool, answer_text: str) -> str:
    """What a checked prediction says about the learner, as one memory line.

    It records understanding, not a statement the user made, so it reads as an
    observation about them. Kept short: the memory list shows it whole.
    """
    question = " ".join(question.split())
    if len(question) > EVIDENCE_QUESTION_CHARS:
        question = question[:EVIDENCE_QUESTION_CHARS - 1].rstrip() + "…"
    topic = " ".join(topic.split())[:80] or "a lesson"
    if correct:
        return f"Predicted correctly in a lesson on {topic}: {question} ({answer_text})"
    return f"Predicted wrongly in a lesson on {topic}: {question} The answer was: {answer_text}"


def _file_evidence(text: str) -> str | None:
    """Store the evidence in the learner's memory. Returns the memory's id, or
    None when it could not be stored: the attempt is kept either way, because
    a prediction the learner made is a fact even when memory refuses the line."""
    from ..memory import service as memory
    try:
        result = memory.remember(text, provenance=memory.LEARNED_IN_STUDY)
    except Exception as exc:  # the attempt must not depend on memory accepting the line
        log.warning("study evidence not filed: %s", exc)
        return None
    if result.get("stored"):
        return result.get("id")
    return result.get("duplicate_of")


def record_attempt(lesson_id: str, step: int, choice: int) -> dict | None:
    """Check a prediction against the stored plan, keep the attempt, and file
    what it shows about the learner in their memory."""
    row = _row(lesson_id)
    if row is None:
        return None
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else {"beats": []}
    beat = next((b for b in lesson["beats"] if b["index"] == step), None)
    predict = (beat or {}).get("beat", {}).get("predict")
    if not predict:
        raise LessonError("That step has no prediction to answer.")
    if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < len(predict["choices"]):
        raise LessonError("Pick one of the choices shown.")
    correct = choice == predict["answer"]
    answer_text = predict["choices"][predict["answer"]]["text"]
    memory_id = _file_evidence(evidence_text(row["topic"], predict["question"], correct, answer_text))
    ts = service.now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO study_attempts (id, lesson_id, step, question, choice, correct,"
            " memory_entry_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (new_id("sa"), lesson_id, step, predict["question"], choice, int(correct),
             memory_id, ts, ts))
    return {"correct": correct, "answer": predict["answer"], "answer_text": answer_text,
            "explanation": (f"Right: {answer_text}." if correct else f"The answer is {answer_text}."),
            "memory_entry_id": memory_id}


def ask(lesson_id: str, question: str, selected: list[str], step: int, *, call=None) -> dict | None:
    """Answer a question about the board at `step`, from the engine's facts,
    and keep it as a branch attached to the objects it is about."""
    question = " ".join((question or "").split())
    if not question:
        raise LessonError("Type a question about the drawing.")
    if len(question) > QUESTION_MAX_CHARS:
        raise LessonError(f"Keep the question under {QUESTION_MAX_CHARS} characters.")
    row = _row(lesson_id)
    if row is None:
        return None
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else None
    if not lesson or not any(b["index"] == step for b in lesson["beats"]):
        raise LessonError("That step isn't in this lesson yet.")
    board = asking.board_at(lesson, step)
    unknown = [s for s in selected if s not in board.facts]
    if unknown:
        raise LessonError("Select objects that are on the drawing at this step.")
    from ..settings import tunables
    from . import state                # it reads lessons, so it can't be imported above
    detail = get(lesson_id)
    if detail is None:
        return None
    kept, open_prediction = state.kept(detail, step)
    result = asking.answer(board, question, selected, kept=kept, open_prediction=open_prediction,
                           max_words=int(tunables.get("drawing.ask_max_words")),
                           repair_rounds=int(tunables.get("drift.retries")),
                           timeout_s=float(tunables.get("drawing.call_timeout_s")), call=call,
                           judge_timeout_s=float(tunables.get("drift.judge_timeout_s")))
    branch_id = new_id("sb")
    ts = service.now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO study_branches (id, lesson_id, step, question, selected_json, answer,"
            " refers_json, on_topic, checked, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (branch_id, lesson_id, step, question, json.dumps(selected), result.answer,
             json.dumps(result.refers_to), int(result.on_topic), int(result.checked), ts, ts))
    # What each check found on each attempt: the diagnostics view reads it.
    for attempt, results in result.trail:
        drift.record("lesson", lesson_id, branch_id, attempt, results, now_ms=ts)
    drift.prune(int(tunables.get("drift.log_days")), now_ms=ts)
    _update(lesson_id)  # the lesson was used: it moves to the top of the list
    row = db.connect().execute("SELECT * FROM study_branches WHERE id = ?", (branch_id,)).fetchone()
    return _branch(row)


def words_to_listen_for(lesson_id: str) -> str | None:
    """What a question about this lesson is likely to be made of, for
    `voice/hearing.py`: names like Dijkstra are misheard without it. Only the end
    of a long text is used, so what is on screen comes last."""
    row = _row(lesson_id)
    if row is None:
        return None
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else {}
    beats = lesson.get("beats") or []
    here = min(row["current_step"], len(beats) - 1)
    said = [" ".join(b["beat"].get("say", "").split()) for b in beats]
    order = [i for i in range(len(said)) if i != here] + ([here] if said else [])
    parts = [*(said[i] for i in order), ", ".join(lesson.get("concepts") or []), lesson.get("title") or row["title"]]
    return " ".join(p if p[-1] in ".!?…。" else p + "." for p in parts if p)


def delete_branch(lesson_id: str, branch_id: str) -> bool:
    ts = service.now_ms()
    with db.tx() as c:
        cur = c.execute("UPDATE study_branches SET deleted_at = ?, updated_at = ?"
                        " WHERE id = ? AND lesson_id = ? AND deleted_at IS NULL",
                        (ts, ts, branch_id, lesson_id))
    return cur.rowcount > 0


# ── trying your own value ────────────────────────────────────────────────────
# The op a learner's value runs as, per engine; engines not listed don't take
# a value (a sort has nothing to add, a traversal no key to insert).
TRY_OPS = {"avl": ("insert", "key"), "search": ("binary_search", "target")}
TRY_LABELS = {"avl": "Insert", "search": "Find", "stack": "Push", "queue": "Enqueue", "both": "Add"}


def _try_value_kind(lesson: dict | None) -> str | None:
    """What the Insert box is called for this lesson, or None when it has none."""
    engine = (lesson or {}).get("engine") or {}
    name = engine.get("name")
    if name == "linear":
        return TRY_LABELS[(engine.get("params") or {}).get("kind", "stack")]
    return TRY_LABELS.get(name) if name in TRY_OPS else None


# A learner's own value goes in a node or a cell; a 31-digit key went in and
# could not be read there.
TRY_VALUE_MAX = 99_999


def try_value(lesson_id: str, value) -> dict | None:
    """Run the learner's own value through the lesson's engine and append the
    steps it produces as new beats, captioned by the skeleton. The beats
    before stay exactly as they were, narration included."""
    row = _row(lesson_id)
    if row is None:
        return None
    if row["status"] == "generating":
        raise LessonError("Wait until the lesson has finished being written.")
    lesson = json.loads(row["lesson_json"]) if row["lesson_json"] else None
    if (lesson or {}).get("rest"):
        raise LessonError("This lesson isn’t finished. Have the rest written first, then try your own value.")
    kind = _try_value_kind(lesson)
    if kind is None:
        raise LessonError("This lesson doesn't take a value of your own.")
    engine = dict(lesson["engine"])
    name = engine["name"]
    if name == "linear":
        op, arg = {"Push": ("push", "value"), "Enqueue": ("enqueue", "value"),
                   "Add": ("add", "value")}[kind]
        value = str(value).strip()[:12]
        if not value:
            raise LessonError("Type a value to add.")
    else:
        op, arg = TRY_OPS[name]
        if isinstance(value, str):
            try:
                value = int(value.strip())
            except ValueError as exc:
                raise LessonError("Type a whole number.") from exc
        if isinstance(value, bool) or not isinstance(value, int):
            raise LessonError("Type a whole number.")
        if abs(value) > TRY_VALUE_MAX:
            raise LessonError(f"Use a number between -{TRY_VALUE_MAX:,} and {TRY_VALUE_MAX:,}, "
                              f"so it fits in the drawing.")
    from ..settings import tunables
    old_ops = list(engine.get("ops") or [])
    if len(old_ops) >= int(tunables.get("drawing.max_objects")):
        raise LessonError("This lesson is as big as it gets; start a new one to keep going.")
    params = engine.get("params") or {}
    old_steps = engines.run(name, [(o["op"], o.get("args") or {}) for o in old_ops], **params)
    if isinstance(old_steps, engines.EngineError):
        raise LessonError("This lesson's drawing can't be extended.")
    engine["ops"] = old_ops + [{"op": op, "args": {arg: value}}]
    steps = engines.run(name, [(o["op"], o.get("args") or {}) for o in engine["ops"]], **params)
    if isinstance(steps, engines.EngineError):
        raise LessonError(steps.message)
    # A whole skeleton for the longer run, then only the beats that start at
    # the first new step: partitioning is local, so the earlier ones match.
    full = _skeleton(engine, lesson, row, max_beats=len(steps) + 1)
    new_beats = [b for b in full["beats"] if b["steps"] and b["steps"][0] >= len(old_steps)]
    old_beats = [b["beat"] for b in sorted(lesson["beats"], key=lambda b: b["index"])]
    plan = {"schema_version": full["schema_version"], "title": lesson.get("title", row["title"]),
            "level": lesson.get("level", row["depth"]), "concepts": lesson.get("concepts") or [],
            "engine": engine, "beats": old_beats + new_beats}
    # Only the new beats are judged: the ones before were checked when they were
    # written, and judging them again without their pages refused every value in
    # a lesson that quotes its course's material.
    report = validate.validate(plan, max_words=int(tunables.get("drawing.max_words_per_beat")))
    wrong = [f for f in report.findings
             if f.severity == "error" and (f.beat is None or f.beat > len(old_beats))]
    if wrong:
        log.warning("try_value %s produced an invalid plan: %s", lesson_id, wrong[:3])
        raise LessonError("That value couldn't be added to this lesson.")
    pages = lesson.get("material") or []
    _update(lesson_id, current_step=len(old_beats),
            lesson_json=json.dumps({**service.assemble(plan, pages or None), "material": pages,
                                    **{k: lesson[k] for k in ("left", "rest") if k in lesson}}))
    return get(lesson_id)


# ── canvas objects ───────────────────────────────────────────────────────────
NOTE_MAX_CHARS = 500
NOTE_MAX_LINKS = 40


def _note_data(data) -> dict:
    """What is kept of a note: its words, and the drawn objects it is joined to."""
    data = data if isinstance(data, dict) else {}
    kept: dict = {"text": str(data.get("text", ""))[:NOTE_MAX_CHARS]}
    links = data.get("links")
    if isinstance(links, list):
        links = [x for x in dict.fromkeys(i for i in links if isinstance(i, str)) if 0 < len(x) <= 200]
        if links:
            kept["links"] = links[:NOTE_MAX_LINKS]
    return kept


def save_objects(lesson_id: str, objects: list[dict]) -> dict | None:
    """Create or update the learner's notes. Unknown ids are created; known
    ones are moved or re-worded. Engine objects are never stored here.

    A deleted note stays deleted: a save still on its way when the learner
    deleted it used to bring it back."""
    if _row(lesson_id) is None:
        return None
    if any(o.get("kind") != "note" for o in objects):
        raise LessonError("Only notes can be saved on the canvas.")
    ts = service.now_ms()
    with db.tx() as c:
        for o in objects:
            oid = str(o.get("id") or new_id("co"))
            exists = c.execute("SELECT lesson_id FROM study_canvas_objects WHERE id = ?", (oid,)).fetchone()
            if exists and exists["lesson_id"] != lesson_id:
                raise LessonError("That note is on another lesson, so it wasn’t saved here. Add it again.")
            vals = (float(o.get("x", 0)), float(o.get("y", 0)), float(o.get("w", 150)),
                    float(o.get("h", 110)), json.dumps(_note_data(o.get("data"))))
            if exists:
                c.execute("UPDATE study_canvas_objects SET x = ?, y = ?, w = ?, h = ?, data_json = ?,"
                          " updated_at = ? WHERE id = ? AND lesson_id = ? AND deleted_at IS NULL",
                          (*vals, ts, oid, lesson_id))
            else:
                c.execute("INSERT INTO study_canvas_objects (id, lesson_id, kind, x, y, w, h, data_json,"
                          " created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                          (oid, lesson_id, "note", *vals, "user", ts, ts))
    return get(lesson_id)


def delete_object(lesson_id: str, object_id: str) -> bool:
    ts = service.now_ms()
    with db.tx() as c:
        cur = c.execute("UPDATE study_canvas_objects SET deleted_at = ?, updated_at = ?"
                        " WHERE id = ? AND lesson_id = ? AND deleted_at IS NULL",
                        (ts, ts, object_id, lesson_id))
    return cur.rowcount > 0


def delete(lesson_id: str) -> bool:
    if _row(lesson_id) is None:
        return False
    ts = service.now_ms()
    with db.tx() as c:
        c.execute("UPDATE study_lessons SET deleted_at = ?, updated_at = ? WHERE id = ?",
                  (ts, ts, lesson_id))
        c.execute("DELETE FROM study_lessons_ahead WHERE lesson_id = ?", (lesson_id,))
    return True


def built_in_topics() -> list[dict]:
    return [{"key": k, "title": v["title"]} for k, v in BUILT_IN.items()]
