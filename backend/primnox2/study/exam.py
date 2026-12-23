"""A practice exam on a course: questions on its own pages, answered in one go,
marked at the end.

Where a question comes from, for each topic on the course's map:

- computed, when the topic's lesson has an engine that makes fresh examples
  (an AVL insert, an equation): right by construction, no model needed;
- else from the pages the topic is on, written by the model and kept only if it
  passes the checks a lesson's questions do (study/checks.py): the answer is
  quoted from the page, nothing there makes another choice right, and the model
  picks the same one again without being told which it was;
- else from what the topic's lesson said, checked the same way.

So every mark comes with the page to read again. A question that fails is
dropped and another topic is asked about: an exam that is one question short is
better than one with a wrong answer in it.
"""
from __future__ import annotations

import json
import logging
import random
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from ..ids import new_id
from ..models import oneshot
from ..storage import db
from . import checks, course_map, courses, material, outline, practice, recall, review, service

log = logging.getLogger(__name__)

LENGTHS = (5, 10, 20, 30)
SCOPES = ("covered", "all")
MINUTES_EACH = 1.5
COVERED = ("done", "started", "known")
# One call reads about a page and writes this many; at most one is used, so
# that questions come from as many places as there are.
PER_CALL = 3
TOKENS = 1400
PASSAGE_CHARS = 1500        # go on to the next page until there is this much
PASSAGE_MAX_CHARS = 3200
PAGE_MIN_WORDS = 12
AT_ONCE = 3                 # topics written side by side by a hosted model
ROUNDS = 3                  # times round the topics looking for enough questions, or more where there are few
ROUNDS_MAX = 10
SILENT_MAX = 2              # goes in a row the model gave no answer in
CLOSED = "Primnox closed while this exam was being written."

SCHEMA = {"type": "object", "properties": {"questions": {"type": "array", "items": {
    "type": "object", "properties": {
        "page": {"type": "integer"}, "question": {"type": "string"}, "answer": {"type": "string"},
        "quote": {"type": "string"}, "wrong": {"type": "array", "items": {"type": "string"}}},
    "required": ["page", "question", "answer", "quote", "wrong"]}}}, "required": ["questions"]}

# A question is read on its own: it can't point at a page nobody is looking at.
_POINTS = re.compile(
    r"\b(this|the|that|above|following|given) (passage|text|page|slide|section|figure|chapter|author|excerpt|"
    r"table|diagram|listing)s?\b|\b(figure|section|theorem|lemma|equation|exercise|chapter|table|slide|page) \d|"
    r"\baccording to\b", re.IGNORECASE)
_NOT_PROSE = re.compile(r"^\W*(\d+(\.\d+)*\W*)?(exercises|problems|references|bibliography|further reading|homework|"
                        r"index|contents|table of contents|discussion and exercises)\b", re.IGNORECASE)


class ExamError(ValueError):
    """A request the Study screen can show as-is."""


@dataclass
class Topic:
    key: str
    title: str
    group: str
    ask: str                        # what a lesson on it is asked for
    lesson_id: str | None
    covered: bool
    places: list[dict] = field(default_factory=list)


# ── what there is to ask about ───────────────────────────────────────────────
def syllabus(course_id: str) -> list[Topic]:
    """The course's topics in order: its map, then the lessons that aren't on it."""
    from . import lessons
    seen = course_map.view(course_id)
    if seen is None:
        return []
    on_map = [t for t in seen["topics"] if t["state"] != "skipped"]
    # What only a textbook has is asked about where there is nothing else.
    on_map = [t for t in on_map if not t["extra"] or t["state"] in COVERED] or on_map
    out = [Topic(t["key"], t["title"], t["group"], t["ask"], t["lesson_id"], t["state"] in COVERED, t["places"])
           for t in on_map]
    for row in lessons.list_lessons():
        if row["id"] in seen["other_lessons"] and row["beats"]:
            out.append(Topic(outline.key(row["title"]), row["title"], "Other lessons" if on_map else "Your lessons",
                             row["topic"], row["id"], course_map._state(row) in COVERED))
    return out


def _chosen(topics: list[Topic], many: int, rng: random.Random) -> list[Topic]:
    """Which topics to ask about, first choices first: one from each stretch of
    the course when there are more topics than questions, then the rest."""
    if len(topics) <= many:
        return list(topics)
    picked = [rng.choice(topics[len(topics) * i // many:len(topics) * (i + 1) // many]) for i in range(many)]
    spare = [t for t in topics if t not in picked]
    rng.shuffle(spare)
    return picked + spare


def _passage(topic: Topic, rng: random.Random) -> tuple[dict | None, dict[int, str]]:
    """About a page of what the course's material says on a topic, starting at
    any of its pages: the place it is in, and page number to text."""
    for place in rng.sample(topic.places, len(topic.places)):
        its = [(n, text) for n, text in material.pages(place["asset_id"])
               if place["first"] <= n <= place["last"] and _is_prose(text)]
        if not its:
            continue
        start = rng.randrange(len(its))
        out: dict[int, str] = {}
        for n, text in its[start:] + its[:start]:
            out[n] = text[:PASSAGE_MAX_CHARS - sum(map(len, out.values()))]
            if sum(map(len, out.values())) >= PASSAGE_CHARS:
                break
        return place, dict(sorted(out.items()))
    return None, {}


def _is_prose(text: str) -> bool:
    words = re.findall(r"[^\W\d_]{2,}", text)
    return (len(words) >= PAGE_MIN_WORDS and not _NOT_PROSE.match(text)
            and sum(map(len, words)) > 0.5 * len("".join(text.split())))


# ── one question ─────────────────────────────────────────────────────────────
@dataclass
class Tried:
    question: dict | None = None
    error: str | None = None        # the model didn't answer, and what it said


def _ask_about(topic: Topic, seed: int, computed: bool, timeout_s: float, call) -> list[Tried]:
    """Questions on a topic that passed, or one that says why there are none."""
    rng = random.Random(seed)
    base = {"topic": topic.key, "title": topic.title, "group": topic.group, "ask": topic.ask,
            "lesson_id": topic.lesson_id, "frame": None, "after": None}
    lesson = review._lesson(topic.lesson_id) if topic.lesson_id else None
    skills = practice.skills_of((lesson or {}).get("engine"))
    if computed and skills:
        q = practice.make(rng.choice(skills), rng.randrange(review.SEEDS))
        if q is not None:
            return [Tried({**base, "kind": "computed", "question": q.text, "choices": q.choices, "answer": q.answer,
                           "why": q.why, "frame": q.frame, "after": q.after,
                           "where": {"lesson_id": topic.lesson_id, "step": 0}})]
    place, pages = _passage(topic, rng)
    if not pages and lesson:
        pages = recall.captions(lesson)
    if not pages:
        return [Tried()]
    out = call([
        {"role": "system", "content": (
            "You write multiple-choice questions for a practice exam from a passage of a course's own material. "
            "Test understanding: what something means, why it holds, when it applies, what follows from it. "
            "Never ask for trivia such as a name, a date or the numbers of an example. The student sees only the "
            "question, so it makes sense by itself: never mention the passage, a figure, a section or \"the "
            "example\", and say what a symbol stands for. Each asks for one thing only and doesn't hint at its "
            f"answer. `answer` is 1 to {recall.ANSWER_MAX_WORDS} words taken from the passage, `quote` is the "
            "sentence that proves it, copied exactly, and `page` the page it is on. `wrong` is three answers "
            "that a student who half understands would pick, about as long as the right one and clearly false. "
            "Write maths as plain text, like n log n or x² + 1, never LaTeX or $ signs. "
            "Write in the language of the passage.")},
        {"role": "user", "content": f"Topic: {topic.ask}\n\n"
                                    + "\n\n".join(f"Page {n}:\n{text}" for n, text in pages.items())
                                    + f"\n\nWrite {PER_CALL} questions, the most important first."}],
        SCHEMA, max_tokens=TOKENS, timeout_s=timeout_s)
    if not out.ok:
        return [Tried(error=out.error or "The model didn't answer.")]
    asks, items = [], []
    for raw in (out.data or {}).get("questions") or []:
        raw = {**raw, "step": raw.get("page")} if isinstance(raw, dict) else None
        item = recall._checked(raw, pages)
        if item is None or _POINTS.search(item.question):
            continue
        near = _around(pages[item.step], recall.plain(raw["quote"]))
        if recall._checked({**raw, "step": item.step}, {item.step: near}) is None:
            continue                # its words are on the page, but not where its proof is
        ask = checks.with_choices(item, raw, near)
        if ask:
            asks.append(ask)
            items.append((item, raw))
    held = checks.holds(topic.ask, "\n\n".join(pages.values()), asks, timeout_s, call)
    if held is None:
        return [Tried(error="The model stopped answering.")]
    found = []
    for ask, (item, raw), ok in zip(asks, items, held):
        if ok:
            where = ({"asset_id": place["asset_id"], "name": place["name"], "unit": place["unit"], "page": item.step}
                     if place else {"lesson_id": topic.lesson_id, "step": item.step})
            found.append(Tried({**base, "kind": "page" if place else "lesson", **ask,
                                "why": recall.plain(raw["quote"]), "where": where}))
    return found or [Tried()]


def _around(page: str, quote: str, reach: int = 200) -> str:
    """The page near its quote. A wrong choice can't be something said there; a
    word from the other end of a long page rules nothing out, and the blind
    check reads all of it."""
    flat = " ".join(page.split())
    at = flat.find(" ".join(quote.split())[:40])
    return flat[max(0, at - reach):at + len(quote) + reach] if at >= 0 else flat


# ── writing one ──────────────────────────────────────────────────────────────
_running: set[str] = set()
_stop: set[str] = set()
_lock = threading.Lock()


def create(course_id: str, *, questions: int = 10, scope: str = "covered", background: bool = True,
           call=None) -> dict:
    if courses.get(course_id) is None:
        raise LookupError(course_id)
    if questions not in LENGTHS:
        raise ExamError(f"An exam has {', '.join(map(str, LENGTHS[:-1]))} or {LENGTHS[-1]} questions.")
    if scope not in SCOPES:
        raise ExamError("An exam is on what you have covered, or on the whole course.")
    topics = [t for t in syllabus(course_id) if scope == "all" or t.covered]
    if not topics:
        raise ExamError("There is nothing to ask about yet. Add the course's material or finish a lesson in it first.")
    exam_id, ts = new_id("ex"), service.now_ms()
    with db.tx() as c:
        c.execute("INSERT INTO study_exams (id, course_id, status, scope, planned, created_at, updated_at)"
                  " VALUES (?,?,'writing',?,?,?,?)", (exam_id, course_id, scope, questions, ts, ts))
    with _lock:
        _running.add(exam_id)
    if background:
        threading.Thread(target=_write, args=(exam_id, topics, questions, call), name=f"primnox2-exam-{exam_id}",
                         daemon=True).start()
    else:
        _write(exam_id, topics, questions, call)
    return get(exam_id)


def _write(exam_id: str, topics: list[Topic], many: int, call) -> None:
    from ..settings import tunables
    found: list[dict] = []
    error = None
    try:
        rng = random.Random(exam_id)
        used = {_words_of(q) for r in _rows(_row(exam_id)["course_id"]) for q in json.loads(r["questions_json"])}
        side_by_side = 1 if call is not None or oneshot.active_is_local() else AT_ONCE
        call = call or oneshot.complete_json_any
        timeout_s = float(tunables.get("drawing.call_timeout_s"))
        order = {t.key: i for i, t in enumerate(topics)}

        def take(question: dict) -> bool:
            new = _words_of(question) not in used
            if new:
                used.add(_words_of(question))
                found.append(question)
                found.sort(key=lambda q: order[q["topic"]])
            return new

        # An engine makes a topic's first question where it can; after that it
        # is asked about from its pages too, where it has any.
        rounds = min(ROUNDS_MAX, max(ROUNDS, 1 + -(-many // len(topics))))
        queue = [(t, turn != 1 or not t.places) for turn in range(rounds) for t in _chosen(topics, many, rng)]
        spare: list[dict] = []      # passed, and not needed while there are topics nothing was asked about
        silent = asked = 0
        with ThreadPoolExecutor(side_by_side) as pool:
            while queue and len(found) < many:
                size = min(side_by_side, many - len(found))
                now, queue = queue[:size], queue[size:]
                got = list(pool.map(lambda x: _ask_about(*x, timeout_s, call),
                                    [(t, rng.randrange(1 << 30), computed) for t, computed in now]))
                for tried in got:
                    good = [t.question for t in tried if t.question]
                    while good and not take(good.pop(0)):
                        pass
                    spare += good
                asked += len(now)
                while spare and asked >= min(many, len(topics)) and len(found) < many:
                    take(spare.pop(0))
                errors = [t.error for tried in got for t in tried if t.error]
                error = errors[-1] if errors else error
                silent = silent + 1 if len(errors) == len(got) else 0
                if not _save(exam_id, found) or silent >= SILENT_MAX:
                    break
    except Exception:
        log.exception("couldn't write exam %s", exam_id)
        error = error or "Something went wrong writing it."
    finally:
        with _lock:
            if exam_id not in _stop:
                _settle(exam_id, found, many, error)
            _running.discard(exam_id)
            _stop.discard(exam_id)


def _words_of(question: dict) -> tuple:
    """What makes two questions the same one. A computed question has the same
    words every time and other numbers."""
    return (recall._key(question["question"]),
            *([json.dumps([question["choices"], question["frame"]])] if question["kind"] == "computed" else []))


def _save(exam_id: str, found: list[dict]) -> bool:
    """Keep the questions so far, unless it is being taken already (or was
    deleted): a new one would move the numbers of those answered."""
    with _lock:
        if exam_id in _stop:
            return False
        _update(exam_id, questions_json=json.dumps(found))
        return True


def _settle(exam_id: str, found: list[dict], many: int, error: str | None) -> None:
    if not found:
        _update(exam_id, status="failed", reason=error or (
            "None of the questions your model wrote passed Primnox's checks. Try again, or choose a larger model."))
        return
    reason = None if len(found) >= many else (
        f"This exam has {len(found)} of the {many} questions. "
        + (error or "The others didn't pass Primnox's checks, so they were left out."))
    _update(exam_id, status="ready", reason=reason, questions_json=json.dumps(found))


# ── rows ─────────────────────────────────────────────────────────────────────
def _rows(course_id: str) -> list:
    return db.connect().execute("SELECT * FROM study_exams WHERE course_id = ? ORDER BY created_at DESC, rowid DESC",
                                (course_id,)).fetchall()


def _row(exam_id: str):
    return db.connect().execute("SELECT * FROM study_exams WHERE id = ?", (exam_id,)).fetchone()


def _update(exam_id: str, **fields) -> None:
    fields["updated_at"] = service.now_ms()
    with db.tx() as c:
        c.execute(f"UPDATE study_exams SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                  (*fields.values(), exam_id))


def _settle_orphans() -> None:
    """An exam the app was closed on keeps the questions it had."""
    for r in db.connect().execute("SELECT id, questions_json, planned FROM study_exams WHERE status = 'writing'").fetchall():
        with _lock:
            live = r["id"] in _running
        if not live and _row(r["id"])["status"] == "writing":
            _settle(r["id"], json.loads(r["questions_json"]), r["planned"], CLOSED)


def _summary(row) -> dict:
    questions, answers = json.loads(row["questions_json"]), json.loads(row["answers_json"])
    done = row["status"] == "finished"
    return {"id": row["id"], "course_id": row["course_id"], "status": row["status"], "scope": row["scope"],
            "planned": row["planned"], "total": len(questions), "answered": len(answers), "seconds": row["seconds"],
            "minutes": round((len(questions) or row["planned"]) * MINUTES_EACH), "reason": row["reason"],
            "right": sum(answers.get(str(n)) == q["answer"] for n, q in enumerate(questions)) if done else None,
            "created_at": row["created_at"], "finished_at": row["finished_at"]}


_ONLY_AFTER = ("answer", "why", "after", "where", "topic", "title", "group", "ask", "lesson_id")


def get(exam_id: str) -> dict | None:
    """An exam as the screen shows it. What gives the answers away, the topic
    a question is on among them, is there once it is finished."""
    _settle_orphans()
    row = _row(exam_id)
    if row is None:
        return None
    done = row["status"] == "finished"
    before = next((r for r in _rows(row["course_id"]) if r["status"] == "finished"
                   and r["finished_at"] < row["finished_at"]), None) if done else None
    return {**_summary(row), "before": _summary(before) if before else None, "answers": {int(k): v for k, v in json.loads(row["answers_json"]).items()},
            "questions": [{k: v for k, v in q.items() if done or k not in _ONLY_AFTER}
                          for q in json.loads(row["questions_json"])]}


def overview(course_id: str) -> dict | None:
    """What an exam could be on now, and the ones there have been."""
    if courses.get(course_id) is None:
        return None
    _settle_orphans()
    topics = syllabus(course_id)
    return {"covered": sum(t.covered for t in topics), "all": len(topics), "lengths": list(LENGTHS),
            "minutes_each": MINUTES_EACH, "exams": [_summary(r) for r in _rows(course_id)]}


def missed(course_id: str) -> tuple[set[str], int]:
    """The topics got wrong in the last practice exam, and when that was."""
    row = next((r for r in _rows(course_id) if r["status"] == "finished"), None)
    if row is None:
        return set(), 0
    answers = json.loads(row["answers_json"])
    return ({q["topic"] for n, q in enumerate(json.loads(row["questions_json"])) if answers.get(str(n)) != q["answer"]},
            row["finished_at"])


# ── taking it ────────────────────────────────────────────────────────────────
def _open(exam_id: str):
    row = _row(exam_id)
    if row is None:
        raise LookupError(exam_id)
    if row["status"] == "finished":
        raise ExamError("This exam is finished, so its answers stay as they are.")
    return row


def _written(exam_id: str):
    row = _open(exam_id)
    if row["status"] != "ready":
        raise ExamError("This exam isn't written yet. Wait for it, or start with the questions there are.")
    return row


def start(exam_id: str) -> dict:
    """Take it with the questions there are, rather than wait for the rest."""
    with _lock:
        row = _open(exam_id)
        if row["status"] == "writing" and json.loads(row["questions_json"]):
            if exam_id in _running:
                _stop.add(exam_id)
            _update(exam_id, status="ready")
    return get(exam_id)


def answer(exam_id: str, question: int, choice: int | None, seconds: int = 0) -> dict:
    """Keep a pick; None takes it back. Nothing says yet whether it is right."""
    row = _written(exam_id)
    questions, answers = json.loads(row["questions_json"]), json.loads(row["answers_json"])
    if not 0 <= question < len(questions):
        raise ExamError("That question isn't in this exam.")
    if choice is not None and not 0 <= choice < len(questions[question]["choices"]):
        raise ExamError("Pick one of the choices shown.")
    answers.pop(str(question), None)
    if choice is not None:
        answers[str(question)] = choice
    _update(exam_id, answers_json=json.dumps(answers), seconds=max(row["seconds"], seconds))
    return {"answered": len(answers), "total": len(questions)}


def finish(exam_id: str, seconds: int = 0) -> dict:
    """Mark it. One not answered counts as wrong, like in the real thing, and
    what was missed on a topic with a finished lesson comes back in Review."""
    row = _written(exam_id)
    questions, answers = json.loads(row["questions_json"]), json.loads(row["answers_json"])
    ts = service.now_ms()
    _update(exam_id, status="finished", finished_at=ts, seconds=max(row["seconds"], seconds))
    review.add_missed([(f"exam:{exam_id}:{n}", q) for n, q in enumerate(questions)
                       if answers.get(str(n)) != q["answer"] and q["kind"] != "computed" and q["lesson_id"]])
    return get(exam_id)


def delete(exam_id: str) -> bool:
    with _lock:
        if exam_id in _running:
            _stop.add(exam_id)
        with db.tx() as c:
            return c.execute("DELETE FROM study_exams WHERE id = ?", (exam_id,)).rowcount > 0
