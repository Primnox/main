"""Review: a finished lesson's questions, brought back before they are forgotten.

Finishing a lesson is all it takes. Its questions come from three places, best
first:
- practice.py makes new ones on the skill it taught, with new numbers each
  time, for everything Primnox computes;
- the predictions the lesson itself asked, where fresh ones can't be made;
- recall.py has the model write a few about what the lesson said, checked
  against its captions.

schedule.py says when to ask each again. A course's exam pulls its questions
forward, so everything has one last look in the days before it; the date is
applied when the schedule is read, so changing it in the course is enough.

A day starts at 4 in the morning here: someone studying past midnight is still
on the same evening.
"""
from __future__ import annotations

import json
import logging
import random
import threading
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from ..ids import new_id
from ..storage import db
from . import checks, courses, engines, practice, recall, schedule, service

log = logging.getLogger(__name__)

DAY_STARTS_AT = 4
# How often writing a lesson's questions is tried while no model answers,
# before the captions are used instead.
WRITE_TRIES = 3
# "Practise anyway" with little to practise asks a skill up to this many times,
# with new numbers each time, to make a round worth starting.
ROUND_MIN, SAME_SKILL_MAX = 8, 3
TYPED_MAX_CHARS = 500
SEEDS = 2 ** 31


class ReviewError(ValueError):
    """Something the review can't do, said for the person."""


# ── days ─────────────────────────────────────────────────────────────────────
def _day(ms: int) -> date:
    return (datetime.fromtimestamp(ms / 1000) - timedelta(hours=DAY_STARTS_AT)).date()


def _starts(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, DAY_STARTS_AT).timestamp() * 1000)


def _exam_day(exam_at: int | None) -> date | None:
    """The date the learner picked, not shifted by the 4 o'clock start."""
    return datetime.fromtimestamp(exam_at / 1000).date() if exam_at is not None else None


def _tunable(key: str):
    from ..settings import tunables
    return tunables.get(key)


# ── enrolling finished lessons ───────────────────────────────────────────────
_FINISHED = ("SELECT l.id, l.title, l.lesson_json FROM study_lessons l"
             " LEFT JOIN study_review_lessons r ON r.lesson_id = l.id"
             " WHERE l.deleted_at IS NULL AND r.lesson_id IS NULL AND l.lesson_json IS NOT NULL"
             " AND l.status IN ('ready', 'partial', 'fallback')"
             " AND json_array_length(l.lesson_json, '$.beats') > 0"
             # The last step so far isn't the end while there are more to write.
             " AND COALESCE(json_array_length(l.lesson_json, '$.rest'), 0) = 0"
             " AND l.current_step >= json_array_length(l.lesson_json, '$.beats') - 1")


def catch_up(*, background: bool = True, call=None) -> int:
    """Take in every lesson finished since last time, and write the questions
    still missing. Cheap when there is nothing new. Returns how many lessons
    are having theirs written, so the screen knows to look again."""
    for row in db.connect().execute(_FINISHED + " ORDER BY l.updated_at").fetchall():
        _enrol(row["id"], json.loads(row["lesson_json"]))
    waiting = len(_waiting())
    if not waiting:
        return int(_writing.locked())
    if background:
        threading.Thread(target=_write_waiting, args=(call,), name="primnox2-review-questions",
                         daemon=True).start()
        return waiting
    _write_waiting(call)
    return 0


def _enrol(lesson_id: str, lesson: dict) -> None:
    engine = lesson.get("engine") or None
    skills = practice.skills_of(engine)
    asked = _predictions(lesson, skills)
    ts = service.now_ms()
    # An algorithm's questions are computed, so there is nothing to write. A
    # diagram's own questions are about its arrows, not about what it means.
    written = not skills and (not asked or (engine or {}).get("name") in engines.GENERAL)
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO study_review_lessons (lesson_id, skills_json, recall, created_at,"
                  " updated_at) VALUES (?,?,?,?,?)",
                  (lesson_id, json.dumps(skills), "waiting" if written else "none", ts, ts))
        for skill in skills:
            _add_card(c, f"practice:{skill}", "practice", ts, skill=skill)
        for step in asked:
            _add_card(c, f"predict:{lesson_id}:{step}", "predict", ts, lesson_id=lesson_id, step=step)


def _predictions(lesson: dict, skills: list[str]) -> list[int]:
    """Steps whose own question is worth asking again: all of them, unless
    fresh ones on the same skill take their place."""
    name = (lesson.get("engine") or {}).get("name")
    if skills and name != "maths":
        return []
    covered = set().union(*(practice.MATHS_COVERS[s] for s in skills)) if skills else set()
    beats = sorted(lesson["beats"], key=lambda b: b["index"])
    out = []
    for beat, nxt in zip(beats, beats[1:]):
        ask = beat["beat"].get("predict")
        kind = ((ask or {}).get("choices") or [{}])[0].get("expect") or {}
        # One the model wrote is about what the lesson says, and so are the
        # questions written for Review: asking both is asking twice.
        if ask and not checks.is_ours(ask) and beat.get("frames") and nxt.get("frames") and kind.get("kind") not in covered:
            out.append(beat["index"])
    return out


def _add_card(c, key: str, kind: str, ts: int, *, skill: str | None = None, lesson_id: str | None = None,
              step: int | None = None, question: str | None = None) -> None:
    c.execute("INSERT OR IGNORE INTO study_cards (id, card_key, kind, skill, lesson_id, step, question_json,"
              " due_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
              (new_id("rc"), key, kind, skill, lesson_id, step, question, ts, ts, ts))


def add_missed(missed: list[tuple[str, dict]]) -> None:
    """Take in questions got wrong in a practice exam, to ask from memory. Only
    on a lesson that is finished: what was never learned needs learning first."""
    ts = service.now_ms()
    with db.tx() as c:
        for key, q in missed:
            if c.execute("SELECT 1 FROM study_review_lessons WHERE lesson_id = ?", (q["lesson_id"],)).fetchone():
                _add_card(c, key, "recall", ts, lesson_id=q["lesson_id"], question=json.dumps(
                    {"question": q["question"], "answer": q["choices"][q["answer"]], "why": q["why"]}))


_writing = threading.Lock()
# Lessons the model didn't answer about in this run of the app, and when: a
# stopped Ollama isn't asked again every time Study is opened.
_asked_at: dict[str, int] = {}
RETRY_MS = 10 * 60 * 1000


def _waiting() -> list:
    """Lessons whose questions should be written now, newest first.

    Each costs a model call, so an old pile of finished lessons isn't written
    all at once: only while there are fewer than two days of new questions."""
    now = service.now_ms()
    rows = [r for r in db.connect().execute(
        "SELECT r.lesson_id, r.tries, l.title, l.lesson_json FROM study_review_lessons r"
        " JOIN study_lessons l ON l.id = r.lesson_id"
        " WHERE r.recall = 'waiting' AND l.deleted_at IS NULL ORDER BY l.updated_at DESC").fetchall()
        if now - _asked_at.get(r["lesson_id"], 0) >= RETRY_MS]
    if not rows:
        return []
    unasked = sum(1 for c in _cards() if c.is_new)
    return rows if unasked < 2 * int(_tunable("review.new_per_day")) else []


def _write_waiting(call=None) -> None:
    if not _writing.acquire(blocking=False):
        return                          # another thread is on it, and looks again before it stops
    try:
        while rows := _waiting():
            _write_for(rows[0], call)
    except Exception:
        log.exception("couldn't write review questions")
    finally:
        _writing.release()


def _write_for(row, call) -> None:
    lesson_id, lesson = row["lesson_id"], json.loads(row["lesson_json"])
    limit = int(_tunable("review.questions"))
    _asked_at[lesson_id] = service.now_ms()
    items, answered = recall.write(row["title"], lesson, limit=limit,
                                   timeout_s=float(_tunable("drawing.call_timeout_s")), call=call)
    tries = row["tries"] + 1
    if not answered and tries < WRITE_TRIES:
        with db.tx() as c:
            c.execute("UPDATE study_review_lessons SET tries = ?, updated_at = ? WHERE lesson_id = ?",
                      (tries, service.now_ms(), lesson_id))
        return
    how = "written" if items else "basic"
    items = items or recall.basic(lesson, limit=limit)
    ts = service.now_ms()
    with db.tx() as c:
        for n, item in enumerate(items):
            _add_card(c, f"recall:{lesson_id}:{n}", "recall", ts, lesson_id=lesson_id, step=item.step,
                      question=recall.to_json(item))
        c.execute("UPDATE study_review_lessons SET recall = ?, tries = ?, updated_at = ? WHERE lesson_id = ?",
                  (how, tries, ts, lesson_id))


# ── the cards, with what they belong to ──────────────────────────────────────
@dataclass
class Card:
    row: dict
    lesson_id: str                     # the newest lesson that taught it
    lesson_title: str
    lessons: list[str]
    courses: set[str] = field(default_factory=set)
    exam: date | None = None           # the next one it is for
    due: date | None = None

    @property
    def id(self) -> str:
        return self.row["id"]

    @property
    def is_new(self) -> bool:
        return self.row["stability"] is None

    @property
    def group(self) -> str:
        return self.row["skill"] or self.lesson_id

    @property
    def about(self) -> str:
        return practice.NAMES.get(self.row["skill"] or "", self.lesson_title)

    @property
    def memory(self) -> schedule.Memory | None:
        return None if self.is_new else schedule.Memory(self.row["stability"], self.row["difficulty"])

    def chance(self, day: date) -> float:
        """Of remembering it on `day`; nothing is known of one never asked."""
        if self.is_new:
            return 0.0
        return schedule.recall_chance(self.memory, (day - _day(self.row["answered_at"])).days)


def _due(row, exam: date | None, today: date) -> date:
    answered = _day(row["answered_at"]) if row["answered_at"] is not None else None
    return schedule.due_day(_day(row["due_at"]), answered=answered, today=today, exam=exam,
                            slot=zlib.crc32(row["id"].encode("ascii")))


def _cards(card_id: str | None = None) -> list[Card]:
    """Every card that still has a lesson, or just the one."""
    conn = db.connect()
    lessons = {r["lesson_id"]: r for r in conn.execute(
        "SELECT r.lesson_id, r.skills_json, l.title FROM study_review_lessons r"
        " JOIN study_lessons l ON l.id = r.lesson_id WHERE l.deleted_at IS NULL"
        " ORDER BY r.created_at DESC, r.rowid DESC")}
    taught: dict[str, list[str]] = {}
    for lesson_id, r in lessons.items():
        for skill in json.loads(r["skills_json"]):
            taught.setdefault(skill, []).append(lesson_id)
    of_course = courses.course_ids()
    exams = {c["id"]: _exam_day(c["exam_at"]) for c in courses.list_courses()}
    today = _day(service.now_ms())
    where, args = (" AND id = ?", (card_id,)) if card_id is not None else ("", ())
    out = []
    for row in conn.execute(f"SELECT * FROM study_cards WHERE deleted_at IS NULL{where} ORDER BY created_at, rowid",
                            args):
        row = dict(row)
        its = taught.get(row["skill"], []) if row["kind"] == "practice" else \
            [row["lesson_id"]] if row["lesson_id"] in lessons else []
        if not its:
            continue
        card = Card(row, its[0], lessons[its[0]]["title"], its, {of_course[i] for i in its if i in of_course})
        card.exam = min((e for e in (exams.get(c) for c in card.courses) if e and e > today), default=None)
        card.due = _due(row, card.exam, today)
        out.append(card)
    return out


def _card(card_id: str) -> Card:
    found = _cards(card_id)
    if not found:
        raise LookupError(card_id)
    return found[0]


# ── what to ask today ────────────────────────────────────────────────────────
def _today(cards: list[Card], now: int) -> list[Card]:
    """What is due, most at risk first, then today's share of the new ones."""
    today = _day(now)
    due = sorted((c for c in cards if not c.is_new and c.due <= today), key=lambda c: c.chance(today))
    new = sorted((c for c in cards if c.is_new), key=lambda c: (c.exam or date.max, -c.row["created_at"]))
    begun = db.connect().execute(
        "SELECT COUNT(DISTINCT card_id) FROM study_reviews WHERE created_at >= ?"
        " AND json_extract(before_json, '$.stability') IS NULL", (_starts(today),)).fetchone()[0]
    share = max(0, int(_tunable("review.new_per_day")) - begun)
    # An exam is close: enough each day to have asked them all before the last
    # looks begin.
    for exam in {c.exam for c in new if c.exam}:
        for_it = sum(1 for c in new if c.exam == exam)
        days = max((exam - today).days - schedule.EXAM_SPREAD, 1)
        share = max(share, -(-for_it // days) - begun)
    return due + new[:share]


def _mixed(cards: list[Card]) -> list[Card]:
    """The same cards with neighbours from different lessons where there are
    any. Mixed practice feels harder and is remembered longer: the learner has
    to see which idea a question wants, not only use the one from before."""
    groups: dict[str, list[Card]] = {}
    for c in cards:
        groups.setdefault(c.group, []).append(c)
    out: list[Card] = []
    while groups:
        for key in list(groups):
            out.append(groups[key].pop(0))
            if not groups[key]:
                del groups[key]
    return out


def session(course_id: str | None = None, *, lesson_id: str | None = None, ahead: bool = False) -> dict:
    """The next round of questions, on everything, one course or one lesson:
    what is due, or with `ahead`, whatever is weakest whether it is due or not."""
    if course_id is not None and courses.get(course_id) is None:
        raise ReviewError("That course doesn't exist any more.")
    now, size = service.now_ms(), int(_tunable("review.session"))
    cards = _cards()
    pool = cards if ahead else _today(cards, now)
    if course_id is not None:
        pool = [c for c in pool if course_id in c.courses]
    if lesson_id is not None:
        pool = [c for c in pool if lesson_id in c.lessons]
    if ahead:
        pool = sorted(pool, key=lambda c: c.chance(_day(now)))
    picked = pool[:size]
    if ahead and picked:
        fresh = [c for c in picked if c.row["kind"] == "practice"]
        for _ in range(SAME_SKILL_MAX - 1):
            picked += fresh[:max(0, min(ROUND_MIN, size) - len(picked))]
    lessons: dict[str, dict | None] = {}
    asked = [q for q in (_ask(c, lessons) for c in _mixed(picked)) if q is not None]
    return {"questions": asked, "left": max(0, len(pool) - size)}


# ── one question ─────────────────────────────────────────────────────────────
def _lesson(lesson_id: str, seen: dict | None = None) -> dict | None:
    if seen is not None and lesson_id in seen:
        return seen[lesson_id]
    row = db.connect().execute("SELECT lesson_json FROM study_lessons WHERE id = ? AND deleted_at IS NULL",
                               (lesson_id,)).fetchone()
    lesson = json.loads(row["lesson_json"]) if row and row["lesson_json"] else None
    if seen is not None:
        seen[lesson_id] = lesson
    return lesson


def _beat(lesson: dict | None, step: int | None) -> dict | None:
    return next((b for b in (lesson or {}).get("beats") or [] if b["index"] == step), None)


def _last_frame(beat: dict | None) -> dict | None:
    frames = (beat or {}).get("frames") or []
    return frames[-1] if frames else None


def _question(card: Card, seed: int, seen: dict | None = None) -> practice.Question | None:
    """A question with choices: a fresh one, or one the lesson asked with its
    choices in a new order."""
    if card.row["kind"] == "practice":
        return practice.make(card.row["skill"], seed)
    lesson, step = _lesson(card.lesson_id, seen), card.row["step"]
    beat, nxt = _beat(lesson, step), _beat(lesson, step + 1)
    ask = (beat or {}).get("beat", {}).get("predict")
    if not ask or nxt is None:
        return None
    order = list(range(len(ask["choices"])))
    random.Random(seed).shuffle(order)
    return practice.Question(ask["question"], [ask["choices"][i]["text"] for i in order],
                             order.index(ask["answer"]), str(nxt["beat"].get("say") or ""),
                             _last_frame(beat), _last_frame(nxt))


def _ask(card: Card, seen: dict | None = None, seed: int | None = None) -> dict | None:
    """A card as the screen asks it. The answer isn't in it."""
    seed = random.randrange(SEEDS) if seed is None else seed
    base = {"card_id": card.id, "kind": card.row["kind"], "seed": seed, "new": card.is_new,
            "about": card.about,
            "lesson_id": card.lesson_id, "lesson_title": card.lesson_title, "step": card.row["step"]}
    if card.row["kind"] == "recall":
        item = json.loads(card.row["question_json"])
        return {**base, "question": item["question"], "choices": None, "frame": None}
    q = _question(card, seed, seen)
    if q is None:
        return None
    return {**base, "question": q.text, "choices": q.choices, "frame": q.frame}


# ── answering ────────────────────────────────────────────────────────────────
_STATE = ("stability", "difficulty", "answered_at", "last_rating", "due_at", "reps", "lapses")


def _graded(before: dict, rating: int, now: int) -> dict:
    """The card's schedule after an answer. A right answer to something already
    answered right today is practice: it doesn't push the next day further off."""
    today = _day(now)
    days = (today - _day(before["answered_at"])).days if before["answered_at"] is not None else 0
    if (before["stability"] is not None and days <= 0 and rating >= schedule.GOOD
            and (before["last_rating"] or 0) >= schedule.GOOD):
        return {**before, "reps": before["reps"] + 1}
    memory = None if before["stability"] is None else schedule.Memory(before["stability"], before["difficulty"])
    after = schedule.answer(memory, rating, max(days, 0))
    wait = schedule.days_until(after, float(_tunable("review.retention")))
    if rating == schedule.AGAIN:
        wait = 1                       # missed today is asked tomorrow, whatever it was worth before
    return {"stability": after.stability, "difficulty": after.difficulty, "answered_at": now,
            "last_rating": rating, "due_at": _starts(today + timedelta(days=wait)),
            "reps": before["reps"] + 1,
            "lapses": before["lapses"] + (rating == schedule.AGAIN and before["stability"] is not None)}


def _save(c, card_id: str, state: dict, now: int) -> None:
    c.execute(f"UPDATE study_cards SET {', '.join(f'{k} = ?' for k in _STATE)}, updated_at = ? WHERE id = ?",
              (*(state[k] for k in _STATE), now, card_id))


def _next(card_id: str, now: int) -> dict:
    """When it comes back, in days from today, with the exam taken into account."""
    card = _card(card_id)
    return {"days": max((card.due - _day(now)).days, 0), "due_at": _starts(card.due),
            "for_exam": card.exam is not None and card.due < _day(card.row["due_at"])}


def _log(card: Card, rating: int, *, seed: int | None, choice: int | None) -> dict:
    now = service.now_ms()
    before = {k: card.row[k] for k in _STATE}
    review_id = new_id("rv")
    with db.tx() as c:
        c.execute("INSERT INTO study_reviews (id, card_id, seed, choice, rating, before_json, created_at)"
                  " VALUES (?,?,?,?,?,?,?)",
                  (review_id, card.id, seed, choice, rating, json.dumps(before), now))
        _save(c, card.id, _graded(before, rating, now), now)
    right = rating >= schedule.GOOD
    return {"review_id": review_id, "correct": right, "next": _next(card.id, now),
            "again": None if right else _ask(card)}


def answer(card_id: str, seed: int, choice: int | None) -> dict:
    """Check a choice; None is "I don't know". The question is made again from
    its seed, so the screen never holds the answer before asking."""
    card = _card(card_id)
    if card.row["kind"] == "recall":
        raise ReviewError("This question has no choices. Say whether you knew it.")
    q = _question(card, seed)
    if q is None:
        raise ReviewError("That question can't be asked any more. Skip it to carry on.")
    if choice is not None and not 0 <= choice < len(q.choices):
        raise ReviewError("Pick one of the choices shown.")
    out = _log(card, schedule.GOOD if choice == q.answer else schedule.AGAIN, seed=seed, choice=choice)
    return {**out, "answer": q.answer, "answer_text": q.choices[q.answer], "why": q.why, "after": q.after}


def _recall(card_id: str) -> tuple[Card, dict, dict | None]:
    card = _card(card_id)
    if card.row["kind"] != "recall":
        raise ReviewError("Pick one of the choices shown.")
    return card, json.loads(card.row["question_json"]), _beat(_lesson(card.lesson_id), card.row["step"])


def _proof(item: dict, beat: dict | None) -> str:
    """What says the answer: the page a practice exam quoted, or the lesson's step."""
    return item.get("why") or str(((beat or {}).get("beat") or {}).get("say") or "")


def reveal(card_id: str, typed: str = "") -> dict:
    """The answer to a question without choices, and the step that says it."""
    _, item, beat = _recall(card_id)
    return {"answer_text": item["answer"], "why": _proof(item, beat),
            "after": _last_frame(beat), "matches": recall.matches(item["answer"], typed)}


def judge(card_id: str, typed: str, *, call=None) -> dict:
    """The model's reading of a typed answer: a suggestion, or no verdict."""
    _, item, beat = _recall(card_id)
    typed = " ".join((typed or "").split())
    if not typed:
        raise ReviewError("Type an answer first.")
    if len(typed) > TYPED_MAX_CHARS:
        raise ReviewError(f"Keep the answer under {TYPED_MAX_CHARS} characters.")
    if recall.matches(item["answer"], typed):
        return {"verdict": "right", "missing": ""}
    return recall.judge(item["question"], item["answer"], _proof(item, beat), typed,
                        timeout_s=float(_tunable("drift.judge_timeout_s")), call=call) \
        or {"verdict": None, "missing": ""}


def grade(card_id: str, knew: bool) -> dict:
    """What the learner says about a question without choices."""
    card, _, _ = _recall(card_id)
    return _log(card, schedule.GOOD if knew else schedule.AGAIN, seed=None, choice=None)


def guessed(review_id: str) -> dict:
    """A right answer that was a guess is a miss: the schedule goes back to
    before it and is worked out again."""
    row = db.connect().execute("SELECT * FROM study_reviews WHERE id = ?", (review_id,)).fetchone()
    if row is None:
        raise LookupError(review_id)
    card = _card(row["card_id"])
    last = db.connect().execute("SELECT id FROM study_reviews WHERE card_id = ? ORDER BY created_at DESC,"
                                " rowid DESC LIMIT 1", (card.id,)).fetchone()
    if last["id"] != review_id:
        raise ReviewError("You have answered this one again since, so that answer stays as it is.")
    if row["rating"] >= schedule.GOOD:
        now = row["created_at"]
        with db.tx() as c:
            c.execute("UPDATE study_reviews SET guessed = 1, rating = ? WHERE id = ?", (schedule.AGAIN, review_id))
            _save(c, card.id, _graded(json.loads(row["before_json"]), schedule.AGAIN, now), now)
    return {"review_id": review_id, "correct": False, "next": _next(card.id, service.now_ms()),
            "again": _ask(card)}


def remove(card_id: str) -> bool:
    """Never ask this again. Its key stays, so its lesson can't bring it back."""
    return _set_deleted(card_id, service.now_ms(), "IS NULL")


def restore(card_id: str) -> bool:
    return _set_deleted(card_id, None, "IS NOT NULL")


def _set_deleted(card_id: str, value: int | None, was: str) -> bool:
    with db.tx() as c:
        return c.execute(f"UPDATE study_cards SET deleted_at = ?, updated_at = ? WHERE id = ? AND deleted_at {was}",
                         (value, service.now_ms(), card_id)).rowcount > 0


# ── the Study home ───────────────────────────────────────────────────────────
def overview() -> dict:
    """What is due, when the next ones come, and how ready each course is."""
    now = service.now_ms()
    today = _day(now)
    cards = _cards()
    due = _today(cards, now)
    due_ids = {c.id for c in due}
    later = sorted(c.due for c in cards if not c.is_new and c.id not in due_ids)
    if any(c.is_new and c.id not in due_ids for c in cards):
        later.insert(0, today + timedelta(days=1))
    # A miss asked again in the same round isn't a second question: what counts
    # is the first answer, as in a lesson.
    first: dict[str, int] = {}
    for r in db.connect().execute("SELECT card_id, rating FROM study_reviews WHERE created_at >= ?"
                                  " ORDER BY created_at, rowid", (_starts(today),)):
        first.setdefault(r["card_id"], r["rating"])
    return {"due": len(due), "new": sum(1 for c in due if c.is_new), "total": len(cards),
            "about": list(dict.fromkeys(c.about for c in _mixed(due))),
            "session": int(_tunable("review.session")),
            "next_day": min(later).isoformat() if later else None,
            "next_days": (min(later) - today).days if later else None,
            "answered_today": len(first),
            "right_today": sum(1 for r in first.values() if r >= schedule.GOOD),
            "courses": [_course_view(c, [k for k in cards if c["id"] in k.courses], due_ids, today)
                        for c in courses.list_courses()],
            "lessons": [{"lesson_id": lid, "cards": len(its), "due": sum(1 for c in its if c.id in due_ids),
                         "strength": round(sum(c.chance(today) for c in its) / len(its), 3)}
                        for lid, its in _by_lesson(cards).items()]}


def _by_lesson(cards: list[Card]) -> dict[str, list[Card]]:
    out: dict[str, list[Card]] = {}
    for c in cards:
        out.setdefault(c.lesson_id, []).append(c)
    return out


def _course_view(course: dict, cards: list[Card], due_ids: set[str], today: date) -> dict:
    """`ready` is the share of its questions the learner would get right on the
    exam day with no more review (today, when there is no exam to come)."""
    exam = _exam_day(course["exam_at"])
    on = exam if exam is not None and exam >= today else None
    return {"course_id": course["id"], "cards": len(cards), "due": sum(1 for c in cards if c.id in due_ids),
            "asked": sum(1 for c in cards if not c.is_new),
            "exam_days": (on - today).days if on else None,
            "ready": round(sum(c.chance(on or today) for c in cards) / len(cards), 3) if cards else None}
