"""Practice sets, timed exams and review cards, over the question bank.

Practice picks a handful of a course's questions, the weakest lessons
first, and marks each answer as it comes (study/marking.py). Marked answers
carry the model's name for a misunderstanding; when the same one shows up
again it is named as a pattern, and the rest of the set turns to it.

An exam is the same questions under a clock, with nothing revealed until it
is submitted: its questions go out without answers, rubrics or sources, and
answers are marked after submitting, on a thread.

Review is spaced repetition over cards (study/fsrs.py). A card is a bank
question: a prediction missed in a lesson, a question that lost marks in
practice or an exam, or a lesson's flashcard once the lesson is started.
"""
from __future__ import annotations

import json
import logging
import math
import random
import re
import threading
from typing import Callable

from ..ids import new_id
from ..storage import db
from . import courses, fsrs, marking, material, questions, service

log = logging.getLogger(__name__)

PRACTICE_SIZE = 5
EXAM_LENGTHS = {15: 6, 30: 12, 60: 20}      # minutes -> questions
EXAM_MIN_QUESTIONS = 3
GRACE_MS = 60_000                            # a save that left as the clock ran out still counts
NEW_CARDS_PER_DAY = 10
LEARN_AHEAD_MS = 20 * fsrs.MINUTE_MS         # a learning card this close is shown rather than waited for
REVIEW_SECONDS = 30                          # until there are reviews to time
EARLIER_MISTAKES = 6
PATTERN_DAYS = 30
SAME_MISTAKE = 0.5

_marking: set[str] = set()
_marking_lock = threading.Lock()


class PracticeError(ValueError):
    """A request the screen can show as-is."""


def _now() -> int:
    return service.now_ms()


def _loads(text, default):
    return json.loads(text) if text else default


# ── scope ────────────────────────────────────────────────────────────────────
def course_lessons(course_id: str) -> list[str]:
    linked = courses.course_ids()
    rows = db.connect().execute(
        "SELECT id FROM study_lessons WHERE deleted_at IS NULL AND status IN ('ready','partial','fallback')"
        " ORDER BY created_at").fetchall()
    return [r["id"] for r in rows if linked.get(r["id"]) == course_id]


def _scope(course_id: str | None, lesson_ids: list[str] | None) -> list[str]:
    if lesson_ids:
        return list(dict.fromkeys(lesson_ids))
    if course_id is None:
        raise PracticeError("Pick a course or a lesson to practise.")
    if courses.get(course_id) is None:
        raise PracticeError("That course doesn't exist any more.")
    return course_lessons(course_id)


def bank(course_id: str | None = None, lesson_ids: list[str] | None = None, *,
         call: Callable | None = None, background: bool = True) -> list[dict]:
    """The lessons in scope and their questions, starting the model on any it
    hasn't written for."""
    return questions.ensure(_scope(course_id, lesson_ids), call=call, background=background)


def _candidates(lesson_ids: list[str], kinds=(questions.CHOICE, questions.SHORT)) -> list:
    if not lesson_ids:
        return []
    marks = ",".join("?" * len(lesson_ids))
    kmarks = ",".join("?" * len(kinds))
    return db.connect().execute(
        f"SELECT * FROM study_questions WHERE deleted_at IS NULL AND lesson_id IN ({marks})"
        f" AND kind IN ({kmarks}) ORDER BY created_at", (*lesson_ids, *kinds)).fetchall()


def _weakness(lesson_ids: list[str]) -> dict[str, float]:
    """How shaky each lesson looks: predictions still missed, and the marks
    lost in recent answers."""
    out = {lid: 0.0 for lid in lesson_ids}
    for a in db.connect().execute(
            "SELECT lesson_id, step, MIN(correct) AS worst, MAX(correct) AS best FROM study_attempts"
            " WHERE deleted_at IS NULL GROUP BY lesson_id, step"):
        if a["lesson_id"] in out and a["worst"] == 0:
            out[a["lesson_id"]] += 0.3 if a["best"] else 1.0   # missed, and still missed or right since
    for a in db.connect().execute(
            "SELECT q.lesson_id, a.score, a.out_of FROM study_answers a JOIN study_questions q ON q.id = a.question_id"
            " WHERE a.deleted_at IS NULL AND a.verdict IN ('right','partly','wrong') ORDER BY a.created_at DESC"
            " LIMIT 200"):
        if a["lesson_id"] in out and a["out_of"]:
            out[a["lesson_id"]] += 1 - a["score"] / a["out_of"]
    return out


def _last_verdicts() -> dict[str, str]:
    out: dict[str, str] = {}
    for a in db.connect().execute(
            "SELECT question_id, verdict FROM study_answers WHERE deleted_at IS NULL"
            " AND verdict IN ('right','partly','wrong') ORDER BY created_at"):
        out[a["question_id"]] = a["verdict"]
    return out


def _pick(rows: list, n: int, weakness: dict[str, float], rng: random.Random) -> list:
    last = _last_verdicts()
    history = {"wrong": 2.0, "partly": 1.5, "right": -1.0}

    def score(r) -> float:
        return (weakness.get(r["lesson_id"], 0.0) + history.get(last.get(r["id"]), 1.0)
                + (0.5 if r["kind"] == questions.SHORT else 0.0) + rng.random() * 0.8)

    ranked = sorted(rows, key=score, reverse=True)
    chosen = ranked[:n]
    # Written answers carry the marks; keep at least one in a set when there is one.
    if chosen and not any(r["kind"] == questions.SHORT for r in chosen):
        short = next((r for r in ranked if r["kind"] == questions.SHORT), None)
        if short is not None:
            chosen[-1] = short
    return chosen


# ── practice ─────────────────────────────────────────────────────────────────
def start_practice(course_id: str | None = None, lesson_ids: list[str] | None = None, *,
                   size: int = PRACTICE_SIZE, call: Callable | None = None, background: bool = True) -> dict | None:
    """A new practice set, or None when there are no questions yet (the
    model may still be writing them)."""
    scope = _scope(course_id, lesson_ids)
    questions.ensure(scope, call=call, background=background)
    rows = _candidates(scope)
    if not rows:
        return None
    weakness = _weakness(scope)
    rng = random.Random()
    chosen = _pick(rows, max(1, min(size, 10)), weakness, rng)
    titles = questions.lesson_cache(scope)
    weakest = max(scope, key=lambda lid: weakness.get(lid, 0.0))
    course = courses.get(course_id) if course_id else None
    if weakness.get(weakest, 0.0) >= 1.0 and weakest in titles:
        title = f"Targeted practice · {titles[weakest][0]}"
    elif course is not None:
        title = f"Practice · {course['code'] or course['name']}"
    else:
        title = f"Practice · {titles[scope[0]][0] if scope and scope[0] in titles else 'your lessons'}"
    sid, ts = new_id("ss"), _now()
    with db.tx() as c:
        c.execute("INSERT INTO study_sessions (id, kind, course_id, title, question_ids_json, started_at,"
                  " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                  (sid, "practice", course_id, title, json.dumps([r["id"] for r in chosen]), ts, ts, ts))
    return session_view(sid)


def _session(session_id: str):
    return db.connect().execute(
        "SELECT * FROM study_sessions WHERE id = ? AND deleted_at IS NULL", (session_id,)).fetchone()


def _answers(session_id: str) -> dict[str, object]:
    return {a["question_id"]: a for a in db.connect().execute(
        "SELECT * FROM study_answers WHERE session_id = ? AND deleted_at IS NULL", (session_id,))}


def answer_view(a) -> dict:
    return {"id": a["id"], "question_id": a["question_id"], "answer": a["answer"], "choice": a["choice"],
            "score": a["score"], "out_of": a["out_of"], "verdict": a["verdict"],
            "marks": _loads(a["marks_json"], []), "wrong": _loads(a["wrong_json"], []),
            "mistake": a["mistake"], "checked": bool(a["checked"]), "marked_by": a["marked_by"],
            "reason": a["reason"], "created_at": a["created_at"]}


def _question_rows(ids: list[str]) -> dict[str, object]:
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {r["id"]: r for r in db.connect().execute(
        f"SELECT * FROM study_questions WHERE id IN ({marks})", ids)}


def session_view(session_id: str) -> dict | None:
    s = _session(session_id)
    if s is None:
        return None
    if s["kind"] == "exam":
        return exam_view(session_id)
    ids = _loads(s["question_ids_json"], [])
    rows = _question_rows(ids)
    answers = _answers(session_id)
    cache = questions.lesson_cache(r["lesson_id"] for r in rows.values())
    qs = [questions.view(rows[q], reveal=q in answers, lessons=cache) for q in ids if q in rows]
    current = next((i for i, q in enumerate(qs) if q["id"] not in answers), len(qs))
    latest = max(answers.values(), key=lambda a: a["created_at"], default=None)
    pattern = pattern_for(latest, s["course_id"]) if latest is not None else None
    if pattern is None:
        pattern = recurring(s["course_id"])
    return {"id": s["id"], "kind": "practice", "title": s["title"], "course_id": s["course_id"],
            "questions": qs, "answers": {k: answer_view(v) for k, v in answers.items()},
            "current": current, "pattern": pattern, "started_at": s["started_at"]}


def _earlier_mistakes(course_id: str | None) -> list[str]:
    seen: list[str] = []
    for m in _mistake_history(course_id):
        if m["mistake"] not in seen:
            seen.append(m["mistake"])
        if len(seen) >= EARLIER_MISTAKES:
            break
    return seen


def _enroll(question_id: str, reason: str, note: str | None = None, due_at: int | None = None) -> None:
    """Make a question a review card, unless it already is one."""
    ts = _now()
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO study_cards (question_id, reason, state, due_at, note, created_at,"
                  " updated_at) VALUES (?,?,?,?,?,?,?)",
                  (question_id, reason, fsrs.NEW, due_at if due_at is not None else ts, note, ts, ts))
        # A card already learned that was just answered badly is due again now.
        if reason in ("practice", "exam"):
            c.execute("UPDATE study_cards SET due_at = MIN(due_at, ?), updated_at = ?, deleted_at = NULL"
                      " WHERE question_id = ?", (ts, ts, question_id))


def _mark(q, answer: str, choice: int | None, course_id: str | None, call: Callable | None) -> marking.Mark:
    if q["kind"] == questions.CHOICE:
        choices = _loads(q["choices_json"], [])
        if choice is None or isinstance(choice, bool) or not 0 <= choice < len(choices):
            raise PracticeError("Pick one of the choices.")
        return marking.mark_choice(q["correct"], choices, choice)
    points = [p["text"] for p in _loads(q["points_json"], [])]
    from ..settings import tunables
    return marking.mark_short(q["prompt"], q["answer"], points, answer, earlier=_earlier_mistakes(course_id),
                              call=call, repair_rounds=int(tunables.get("drawing.repair_rounds")),
                              timeout_s=float(tunables.get("drawing.call_timeout_s")))


def _store(session_id: str, q, answer: str, choice: int | None, m: marking.Mark | None) -> None:
    ts = _now()
    out_of = m.out_of if m else questions.marks_for(q)
    vals = (answer, choice, m.score if m else 0, out_of, m.verdict if m else "pending",
            json.dumps(m.marks if m else []), json.dumps(m.wrong if m else []), m.mistake if m else None,
            int(m.checked) if m else 1, m.marked_by if m else "none", m.reason if m else None)
    with db.tx() as c:
        found = c.execute("SELECT id FROM study_answers WHERE session_id = ? AND question_id = ?",
                          (session_id, q["id"])).fetchone()
        if found:
            c.execute("UPDATE study_answers SET answer = ?, choice = ?, score = ?, out_of = ?, verdict = ?,"
                      " marks_json = ?, wrong_json = ?, mistake = ?, checked = ?, marked_by = ?, reason = ?,"
                      " updated_at = ?, deleted_at = NULL WHERE id = ?", (*vals, ts, found["id"]))
        else:
            c.execute("INSERT INTO study_answers (id, session_id, question_id, answer, choice, score, out_of,"
                      " verdict, marks_json, wrong_json, mistake, checked, marked_by, reason, created_at,"
                      " updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (new_id("sw"), session_id, q["id"], *vals, ts, ts))


def answer_practice(session_id: str, question_id: str, *, answer: str = "", choice: int | None = None,
                    call: Callable | None = None) -> dict | None:
    s = _session(session_id)
    if s is None or s["kind"] != "practice":
        return None
    ids = _loads(s["question_ids_json"], [])
    if question_id not in ids:
        raise PracticeError("That question isn't in this practice set.")
    if question_id in _answers(session_id):
        return session_view(session_id)   # answered already; the mark stands
    q = questions.get(question_id)
    if q is None or q["deleted_at"] is not None:
        raise PracticeError("That question isn't in the bank any more.")
    answer = " ".join((answer or "").split())[:4000]
    m = _mark(q, answer, choice, s["course_id"], call)
    _store(session_id, q, answer, choice, m)
    if m.verdict in ("wrong", "partly"):
        _enroll(question_id, "practice")
    _turn_to_pattern(s, question_id)
    return session_view(session_id)


def _turn_to_pattern(s, question_id: str) -> None:
    """After a mistake that repeats, the questions left in the set from the
    lessons it showed up in come next."""
    answers = _answers(s["id"])
    a = answers.get(question_id)
    pattern = pattern_for(a, s["course_id"]) if a is not None else None
    if not pattern:
        return
    lessons = set(pattern["lesson_ids"])
    ids = _loads(s["question_ids_json"], [])
    rows = _question_rows(ids)
    done = [q for q in ids if q in answers]
    left = [q for q in ids if q not in answers]
    left.sort(key=lambda q: 0 if q in rows and rows[q]["lesson_id"] in lessons else 1)
    with db.tx() as c:
        c.execute("UPDATE study_sessions SET question_ids_json = ?, updated_at = ? WHERE id = ?",
                  (json.dumps(done + left), _now(), s["id"]))


def correct_mark(answer_id: str, *, awarded: list[bool] | None = None, verdict: str | None = None) -> dict | None:
    """The learner's own mark: disputing points the model gave or didn't, or
    marking an answer the model couldn't."""
    a = db.connect().execute("SELECT * FROM study_answers WHERE id = ? AND deleted_at IS NULL",
                             (answer_id,)).fetchone()
    if a is None:
        return None
    marks = _loads(a["marks_json"], [])
    if awarded is not None:
        if len(awarded) != len(marks):
            raise PracticeError("Say for every point whether it was earned.")
        for m, got in zip(marks, awarded):
            m["awarded"] = bool(got)
        score = float(sum(1 for m in marks if m["awarded"]))
    elif verdict in ("right", "partly", "wrong"):
        score = {"right": float(a["out_of"]), "partly": a["out_of"] / 2, "wrong": 0.0}[verdict]
    else:
        raise PracticeError("Give a mark for each point, or say right, partly or wrong.")
    new_verdict = verdict if awarded is None else marking.verdict_for(score, a["out_of"])
    with db.tx() as c:
        c.execute("UPDATE study_answers SET score = ?, verdict = ?, marks_json = ?, marked_by = 'you',"
                  " updated_at = ? WHERE id = ?", (score, new_verdict, json.dumps(marks), _now(), answer_id))
    if new_verdict in ("wrong", "partly"):
        _enroll(a["question_id"], "practice")
    return answer_view(db.connect().execute("SELECT * FROM study_answers WHERE id = ?", (answer_id,)).fetchone())


# ── patterns ─────────────────────────────────────────────────────────────────
_HABIT_WORDS = frozenset("trea conf thin assu mixe mixi beli forg miss mist stud answ with that than they "
                         "into same thei".split())
_WORD = re.compile(r"[a-z0-9]+")


def _gist(label: str) -> set[str]:
    """A mistake's label as word stems that say what it is about, so
    "treats balancing as sorting" and "confuses balance with sorted order"
    are the same mistake."""
    out = set()
    for w in _WORD.findall(label.lower()):
        if len(w) < 3 or w in material._STOPWORDS:
            continue
        stem = w[:4]
        if stem not in _HABIT_WORDS:
            out.add(stem)
    return out


def same_mistake(a: str, b: str) -> bool:
    x, y = _gist(a), _gist(b)
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= SAME_MISTAKE


def _mistake_history(course_id: str | None) -> list[dict]:
    since = _now() - PATTERN_DAYS * fsrs.DAY_MS
    rows = db.connect().execute(
        "SELECT a.id, a.mistake, a.created_at, a.question_id, s.kind, s.course_id, s.question_ids_json,"
        " q.lesson_id FROM study_answers a JOIN study_sessions s ON s.id = a.session_id"
        " JOIN study_questions q ON q.id = a.question_id"
        " WHERE a.deleted_at IS NULL AND a.mistake IS NOT NULL AND a.mistake != '' AND a.created_at >= ?"
        " ORDER BY a.created_at DESC", (since,)).fetchall()
    out = []
    for r in rows:
        if course_id is not None and r["course_id"] != course_id:
            continue
        ids = _loads(r["question_ids_json"], [])
        n = ids.index(r["question_id"]) + 1 if r["question_id"] in ids else None
        out.append({"id": r["id"], "mistake": r["mistake"], "at": r["created_at"], "lesson_id": r["lesson_id"],
                    "where": f"{'Exam' if r['kind'] == 'exam' else 'Practice'}{f' Q{n}' if n else ''}"})
    return out


def _pattern(group: list[dict], label: str) -> dict:
    group = sorted(group, key=lambda m: m["at"])
    return {"label": label, "count": len(group), "lesson_ids": sorted({m["lesson_id"] for m in group}),
            "occurrences": [{"at": m["at"], "where": m["where"], "answer_id": m["id"]} for m in group[-3:]]}


def pattern_for(a, course_id: str | None) -> dict | None:
    """The mistake in this answer, when it has been made before."""
    if a is None or not a["mistake"]:
        return None
    group = [m for m in _mistake_history(course_id) if m["id"] == a["id"] or same_mistake(m["mistake"], a["mistake"])]
    return _pattern(group, a["mistake"]) if len(group) >= 2 else None


def recurring(course_id: str | None) -> dict | None:
    """The mistake made most often lately, if any has been made twice."""
    history = _mistake_history(course_id)
    best: list[dict] = []
    for m in history:
        group = [x for x in history if x["id"] == m["id"] or same_mistake(x["mistake"], m["mistake"])]
        if len(group) > len(best):
            best = group
    return _pattern(best, best[0]["mistake"]) if len(best) >= 2 else None


# ── exams ────────────────────────────────────────────────────────────────────
def start_exam(course_id: str, minutes: int, *, call: Callable | None = None, background: bool = True) -> dict:
    if minutes not in EXAM_LENGTHS:
        raise PracticeError(f"An exam is {', '.join(map(str, EXAM_LENGTHS))} minutes long.")
    scope = _scope(course_id, None)
    questions.ensure(scope, call=call, background=background)
    rows = _candidates(scope)
    if len(rows) < EXAM_MIN_QUESTIONS:
        raise PracticeError("There aren't enough questions for an exam yet. Finish a lesson or two in "
                            "this course, or wait while your local model writes its questions.")
    want = min(EXAM_LENGTHS[minutes], len(rows))
    rng = random.Random()
    # Round the lessons, a question from each in turn, so every lesson is examined.
    by_lesson: dict[str, list] = {}
    for r in rows:
        by_lesson.setdefault(r["lesson_id"], []).append(r)
    for group in by_lesson.values():
        rng.shuffle(group)
        group.sort(key=lambda r: 0 if r["kind"] == questions.SHORT else 1)
    chosen: list = []
    order = list(by_lesson)
    while len(chosen) < want:
        for lid in order:
            if by_lesson[lid] and len(chosen) < want:
                chosen.append(by_lesson[lid].pop(0))
    # Quick choices first, then written answers, as a paper sets them out.
    chosen.sort(key=lambda r: 0 if r["kind"] == questions.CHOICE else 1)
    course = courses.get(course_id)
    sid, ts = new_id("ss"), _now()
    with db.tx() as c:
        c.execute("INSERT INTO study_sessions (id, kind, course_id, title, question_ids_json, minutes, started_at,"
                  " ends_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (sid, "exam", course_id, f"Mock exam · {course['code'] or course['name']}",
                   json.dumps([r["id"] for r in chosen]), minutes, ts, ts + minutes * fsrs.MINUTE_MS, ts, ts))
    return exam_view(sid)


def exam_view(session_id: str, *, call: Callable | None = None) -> dict | None:
    s = _session(session_id)
    if s is None or s["kind"] != "exam":
        return None
    if s["state"] == "open" and _now() > s["ends_at"] + GRACE_MS:
        submit_exam(session_id, call=call)   # time ran out with the screen closed
        s = _session(session_id)
    elif s["state"] == "marking":
        _resume_marking(session_id, call)
    ids = _loads(s["question_ids_json"], [])
    rows = _question_rows(ids)
    answers = _answers(session_id)
    done = s["state"] == "done"
    cache = questions.lesson_cache(r["lesson_id"] for r in rows.values())
    qs = [questions.view(rows[q], reveal=done, lessons=cache) for q in ids if q in rows]
    out = {"id": s["id"], "kind": "exam", "title": s["title"], "course_id": s["course_id"], "state": s["state"],
           "minutes": s["minutes"], "started_at": s["started_at"], "ends_at": s["ends_at"],
           "submitted_at": s["submitted_at"], "now": _now(), "flags": _loads(s["flags_json"], []),
           "questions": qs, "total_marks": sum(q["marks"] for q in qs)}
    if s["state"] == "open":
        out["answers"] = {k: {"answer": a["answer"], "choice": a["choice"]} for k, a in answers.items()}
    else:
        out["answers"] = {k: answer_view(a) for k, a in answers.items()}
        out["results"] = _results(qs, answers) if done else None
        out["pending"] = sum(1 for a in answers.values() if a["verdict"] == "pending")
    return out


def _results(qs: list[dict], answers: dict) -> dict:
    score = sum(answers[q["id"]]["score"] for q in qs if q["id"] in answers)
    per: dict[str, dict] = {}
    for q in qs:
        a = answers.get(q["id"])
        row = per.setdefault(q["lesson_id"], {"lesson_id": q["lesson_id"], "title": q["lesson_title"],
                                              "score": 0.0, "out_of": 0, "questions": 0, "missed": 0})
        row["out_of"] += q["marks"]
        row["questions"] += 1
        if a is not None:
            row["score"] += a["score"]
        if a is None or a["verdict"] in ("wrong", "partly"):
            row["missed"] += 1
    lessons = sorted(per.values(), key=lambda r: (r["score"] / r["out_of"] if r["out_of"] else 1, r["title"]))
    weak = [r for r in lessons if r["out_of"] and r["score"] / r["out_of"] < 0.7]
    return {"score": score, "out_of": sum(q["marks"] for q in qs), "lessons": lessons, "weak": weak,
            "unmarked": sum(1 for a in answers.values() if a["verdict"] == "unmarked")}


def save_exam_answer(session_id: str, question_id: str, *, answer: str | None = None, choice: int | None = None,
                     flagged: bool | None = None) -> dict | None:
    s = _session(session_id)
    if s is None or s["kind"] != "exam":
        return None
    if s["state"] != "open" or _now() > s["ends_at"] + GRACE_MS:
        raise PracticeError("This exam has been handed in; answers can't change now.")
    ids = _loads(s["question_ids_json"], [])
    if question_id not in ids:
        raise PracticeError("That question isn't in this exam.")
    q = questions.get(question_id)
    if answer is not None or choice is not None:
        if choice is not None and q["kind"] == questions.CHOICE \
                and not 0 <= choice < len(_loads(q["choices_json"], [])):
            raise PracticeError("Pick one of the choices.")
        old = _answers(session_id).get(question_id)
        _store(session_id, q, " ".join((answer if answer is not None else (old["answer"] if old else "")).split())[:4000],
               choice if choice is not None else (old["choice"] if old else None), None)
    if flagged is not None:
        flags = [f for f in _loads(s["flags_json"], []) if f != question_id] + ([question_id] if flagged else [])
        with db.tx() as c:
            c.execute("UPDATE study_sessions SET flags_json = ?, updated_at = ? WHERE id = ?",
                      (json.dumps(flags), _now(), session_id))
    return exam_view(session_id)


def submit_exam(session_id: str, *, call: Callable | None = None, background: bool = True) -> dict | None:
    """Hand in: choices and blanks are marked now, written answers on a
    thread; the exam is done when the last is marked."""
    s = _session(session_id)
    if s is None or s["kind"] != "exam":
        return None
    if s["state"] != "open":
        return exam_view(session_id)
    ts = _now()
    with db.tx() as c:
        c.execute("UPDATE study_sessions SET state = 'marking', submitted_at = ?, updated_at = ? WHERE id = ?",
                  (ts, ts, session_id))
    ids = _loads(s["question_ids_json"], [])
    rows = _question_rows(ids)
    answers = _answers(session_id)
    for qid in ids:
        q, a = rows.get(qid), answers.get(qid)
        if q is None:
            continue
        if a is None or (q["kind"] == questions.SHORT and len(a["answer"].strip()) < marking.MIN_QUOTE_CHARS) \
                or (q["kind"] == questions.CHOICE and a["choice"] is None):
            points = [p["text"] for p in _loads(q["points_json"], [])] or [q["answer"]]
            _store(session_id, q, a["answer"] if a else "", None, marking.unanswered(points))
        elif q["kind"] == questions.CHOICE:
            _store(session_id, q, "", a["choice"], marking.mark_choice(q["correct"], _loads(q["choices_json"], []),
                                                                        a["choice"]))
    if background:
        _start_marking(session_id, call)
    else:
        _mark_exam(session_id, call)
    return exam_view(session_id)


def _start_marking(session_id: str, call: Callable | None) -> None:
    with _marking_lock:
        if session_id in _marking:
            return
        _marking.add(session_id)
    threading.Thread(target=_mark_exam, args=(session_id, call), name=f"primnox2-exam-{session_id}",
                     daemon=True).start()


def _resume_marking(session_id: str, call: Callable | None) -> None:
    """An exam left marking by a closed app picks up where it was."""
    with _marking_lock:
        running = session_id in _marking
    if not running:
        _start_marking(session_id, call)


def _mark_exam(session_id: str, call: Callable | None) -> None:
    try:
        s = _session(session_id)
        rows = _question_rows(_loads(s["question_ids_json"], []))
        for qid, a in _answers(session_id).items():
            if a["verdict"] != "pending" or qid not in rows:
                continue
            try:
                m = _mark(rows[qid], a["answer"], a["choice"], s["course_id"], call)
            except Exception as exc:
                log.exception("marking %s failed", a["id"])
                points = [p["text"] for p in _loads(rows[qid]["points_json"], [])]
                m = marking.Mark(score=0, out_of=len(points) or 1, verdict="unmarked", checked=False,
                                 marked_by="none", reason=f"Something went wrong marking this ({exc}).")
            _store(session_id, rows[qid], a["answer"], a["choice"], m)
        for qid, a in _answers(session_id).items():
            if a["verdict"] in ("wrong", "partly") and qid in rows:
                _enroll(qid, "exam")
        ts = _now()
        with db.tx() as c:
            c.execute("UPDATE study_sessions SET state = 'done', updated_at = ? WHERE id = ?", (ts, session_id))
    finally:
        with _marking_lock:
            _marking.discard(session_id)


def list_exams(course_id: str) -> list[dict]:
    rows = db.connect().execute(
        "SELECT * FROM study_sessions WHERE kind = 'exam' AND course_id = ? AND deleted_at IS NULL"
        " ORDER BY started_at DESC LIMIT 10", (course_id,)).fetchall()
    out = []
    for s in rows:
        answers = _answers(s["id"])
        out.append({"id": s["id"], "title": s["title"], "state": s["state"], "minutes": s["minutes"],
                    "started_at": s["started_at"], "ends_at": s["ends_at"],
                    "questions": len(_loads(s["question_ids_json"], [])),
                    "score": sum(a["score"] for a in answers.values()) if s["state"] == "done" else None,
                    "out_of": sum(a["out_of"] for a in answers.values()) if s["state"] == "done" else None})
    return out


# ── review ───────────────────────────────────────────────────────────────────
def _card(row) -> fsrs.Card:
    return fsrs.Card(state=row["state"], stability=row["stability"], difficulty=row["difficulty"],
                     reps=row["reps"], lapses=row["lapses"], due_at=row["due_at"],
                     last_review_at=row["last_review_at"])


def sync_cards() -> None:
    """Missed predictions become cards, as do the flashcards of lessons the
    learner has started."""
    missed = db.connect().execute(
        "SELECT a.lesson_id, a.step, a.choice, MIN(a.created_at) AS at FROM study_attempts a"
        " JOIN study_lessons l ON l.id = a.lesson_id WHERE a.correct = 0 AND a.deleted_at IS NULL"
        " AND l.deleted_at IS NULL GROUP BY a.lesson_id, a.step").fetchall()
    have = {r["question_id"] for r in db.connect().execute("SELECT question_id FROM study_cards")}
    synced: set[str] = set()
    for m in missed:
        q = db.connect().execute("SELECT * FROM study_questions WHERE lesson_id = ? AND key = ? AND deleted_at IS NULL",
                                 (m["lesson_id"], f"predict:{m['step']}")).fetchone()
        if q is None and m["lesson_id"] not in synced:
            synced.add(m["lesson_id"])
            questions.sync(m["lesson_id"])
            q = db.connect().execute("SELECT * FROM study_questions WHERE lesson_id = ? AND key = ?"
                                     " AND deleted_at IS NULL", (m["lesson_id"], f"predict:{m['step']}")).fetchone()
        if q is None or q["id"] in have:
            continue
        choices = _loads(q["choices_json"], [])
        picked = choices[m["choice"]] if 0 <= m["choice"] < len(choices) else None
        _enroll(q["id"], "prediction", note=picked, due_at=m["at"])
    started = db.connect().execute(
        "SELECT q.id, q.created_at FROM study_questions q JOIN study_lessons l ON l.id = q.lesson_id"
        " WHERE q.kind = 'card' AND q.deleted_at IS NULL AND l.deleted_at IS NULL AND"
        " (l.current_step > 0 OR EXISTS (SELECT 1 FROM study_attempts a WHERE a.lesson_id = l.id))").fetchall()
    for q in started:
        if q["id"] not in have:
            _enroll(q["id"], "lesson", due_at=q["created_at"])


def _due_rows():
    return db.connect().execute(
        "SELECT c.*, q.lesson_id FROM study_cards c JOIN study_questions q ON q.id = c.question_id"
        " JOIN study_lessons l ON l.id = q.lesson_id WHERE c.deleted_at IS NULL AND q.deleted_at IS NULL"
        " AND l.deleted_at IS NULL").fetchall()


def queue(now: int, day_start: int, day_end: int) -> list:
    """Today's cards in the order to show them: ones being learned that are
    due, then reviews by lowest predicted recall, then mistakes, then new
    flashcards (a few a day), then the rest of today's learning steps."""
    rows = _due_rows()
    new_today = db.connect().execute(
        "SELECT COUNT(DISTINCT r.question_id) FROM study_reviews r JOIN study_cards c ON c.question_id = r.question_id"
        " WHERE c.reason = 'lesson' AND r.created_at >= ? AND r.question_id NOT IN"
        " (SELECT question_id FROM study_reviews WHERE created_at < ?)", (day_start, day_start)).fetchone()[0]
    learning, reviews, mistakes, fresh, later = [], [], [], [], []
    for r in rows:
        if r["state"] == fsrs.NEW:
            (fresh if r["reason"] == "lesson" else mistakes).append(r)
        elif r["due_at"] <= now + (LEARN_AHEAD_MS if r["state"] != fsrs.REVIEW else 0):
            (reviews if r["state"] == fsrs.REVIEW else learning).append(r)
        elif r["due_at"] <= day_end:
            later.append(r)
    learning.sort(key=lambda r: r["due_at"])
    reviews.sort(key=lambda r: fsrs.recall_now(_card(r), now) or 0)
    mistakes.sort(key=lambda r: r["created_at"])
    fresh.sort(key=lambda r: r["created_at"])
    later.sort(key=lambda r: r["due_at"])
    return learning + reviews + mistakes + fresh[:max(0, NEW_CARDS_PER_DAY - new_today)] + later


def _why(row, q, title: str, recall: float | None) -> str:
    if row["state"] == fsrs.NEW:
        if row["reason"] == "prediction":
            picked = f" you picked “{row['note']}”" if row["note"] else " you missed this"
            return (f"In {title},{picked}. A prediction you miss comes back as a card, so the right "
                    f"answer is what sticks.")
        if row["reason"] in ("practice", "exam"):
            return (f"This lost marks in {'an exam' if row['reason'] == 'exam' else 'practice'}. Questions you "
                    f"miss come back the same day, then further apart as you remember them.")
        return f"New: a key point from {title}. A new card comes back in minutes, then days apart as it sticks."
    if row["state"] in (fsrs.LEARNING, fsrs.RELEARNING):
        return "You're still learning this one. It comes back within minutes until you rate it Good."
    pct = round((recall or 0) * 100)
    if pct >= 90:
        return f"It's due today; your chance of recalling it is about {pct}%."
    return (f"Your chance of recalling it had dropped to about {pct}%. Reviewing near the point you'd "
            f"forget makes the memory last longer.")


def card_view(row, now: int, cache: dict) -> dict:
    q = questions.get(row["question_id"])
    title = (cache.get(q["lesson_id"]) or ("", None))[0]
    card = _card(row)
    recall = fsrs.recall_now(card, now)
    options = fsrs.preview(card, now)
    view = questions.view(q, reveal=True, lessons=cache)
    return {**view, "question_id": q["id"], "reason": row["reason"], "note": row["note"], "state": row["state"],
            "reps": row["reps"], "lapses": row["lapses"], "due_at": row["due_at"], "recall": recall,
            "stability": card.stability, "difficulty": card.difficulty,
            "elapsed_days": (now - card.last_review_at) / fsrs.DAY_MS if card.last_review_at else None,
            "options": {str(g): {"label": fsrs.wait_label(c.due_at - now), "due_at": c.due_at,
                                 "stability": c.stability} for g, c in options.items()},
            "why": _why(row, q, title, recall)}


def review_state(now: int, day_start: int, day_end: int) -> dict:
    sync_cards()
    rows = queue(now, day_start, day_end)
    cache = questions.lesson_cache(r["lesson_id"] for r in rows)
    done = db.connect().execute("SELECT COUNT(*) FROM study_reviews WHERE created_at >= ?", (day_start,)).fetchone()[0]
    durations = [r["duration_ms"] for r in db.connect().execute(
        "SELECT duration_ms FROM study_reviews WHERE duration_ms > 0 ORDER BY created_at DESC LIMIT 50")]
    per = sorted(durations)[len(durations) // 2] / 1000 if durations else REVIEW_SECONDS
    per = min(max(per, 8), 120)
    ready = [r for r in rows if r["state"] == fsrs.NEW or r["due_at"] <= now + LEARN_AHEAD_MS]
    shown = {r["question_id"] for r in ready}
    following = db.connect().execute(
        "SELECT MIN(c.due_at) FROM study_cards c JOIN study_questions q ON q.id = c.question_id"
        " WHERE c.deleted_at IS NULL AND q.deleted_at IS NULL AND c.due_at > ?", (day_end,)).fetchone()[0]
    return {"cards": [card_view(r, now, cache) for r in ready[:20]], "left": len(rows), "done": done,
            "minutes": math.ceil(len(rows) * per / 60), "later_today": len(rows) - len(ready),
            "next_at": min((r["due_at"] for r in rows if r["question_id"] not in shown), default=following),
            "now": now}


def summary(now: int, day_start: int, day_end: int) -> dict:
    out = review_state(now, day_start, day_end)
    first = out["cards"][0] if out["cards"] else None
    return {"due": out["left"], "minutes": out["minutes"], "done": out["done"], "next_at": out["next_at"],
            "topic": first["lesson_title"] if first else None}


def rate(question_id: str, rating: int, *, typed: str = "", duration_ms: int = 0, now: int | None = None) -> dict:
    if rating not in fsrs.RATINGS:
        raise PracticeError("Rate the card Again, Hard, Good or Easy.")
    now = now if now is not None else _now()
    row = db.connect().execute("SELECT * FROM study_cards WHERE question_id = ? AND deleted_at IS NULL",
                               (question_id,)).fetchone()
    if row is None:
        raise PracticeError("That card isn't in your reviews.")
    before = _card(row)
    after = fsrs.review(before, rating, now)
    with db.tx() as c:
        c.execute("UPDATE study_cards SET state = ?, stability = ?, difficulty = ?, reps = ?, lapses = ?,"
                  " due_at = ?, last_review_at = ?, updated_at = ? WHERE question_id = ?",
                  (after.state, after.stability, after.difficulty, after.reps, after.lapses, after.due_at,
                   after.last_review_at, now, question_id))
        c.execute("INSERT INTO study_reviews (id, question_id, rating, typed, recall, stability, difficulty,"
                  " due_at, duration_ms, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  (new_id("sr"), question_id, rating, (typed or "")[:2000], fsrs.recall_now(before, now),
                   after.stability, after.difficulty, after.due_at, max(0, int(duration_ms)), now))
    return {"question_id": question_id, "state": after.state, "due_at": after.due_at,
            "stability": after.stability, "difficulty": after.difficulty,
            "label": fsrs.wait_label(after.due_at - now)}
