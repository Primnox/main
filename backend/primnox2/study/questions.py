"""The question bank that Practice, Review and Exam draw on, per lesson.

Three kinds of item, each held to Study's rule that the model never supplies
a fact code can't check:
- choice: the lesson's own predictions. The engine computed the right answer
  and the wrong ones, so marking one is a comparison, and the caption of the
  step that follows says why.
- short: questions the local model writes, each with a model answer and a
  rubric of 2-5 points worth a mark each. Every point carries `evidence`,
  words copied from one of the lesson's captions or one of the course pages
  it was given, and the copy is checked letter for letter; a number anywhere
  in the item must be one those words contain. An item that fails goes back
  once with its problems; one that fails again is dropped, never kept
  unchecked.
- card: flashcards. The terms a lesson defines, with the caption that
  explains them, and key facts the model picks, checked like a rubric point.

The model writes a lesson's items once, on a background thread, one lesson at
a time: Ollama is shared with lesson writing and marking.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Callable

from ..ids import new_id
from ..models import oneshot
from ..storage import db
from . import ask as asking, courses, material, service
from .validate import _TYPOGRAPHY, _norm

log = logging.getLogger(__name__)

CHOICE, SHORT, CARD = "choice", "short", "card"
SHORT_PER_LESSON = 3
CARDS_PER_LESSON = 4
BANK_TOKENS = 2000
MIN_POINTS, MAX_POINTS = 2, 5
QUESTION_WORDS = 60
ANSWER_WORDS = 90
POINT_WORDS = 25
FRONT_WORDS = 25
BACK_WORDS = 45
MIN_EVIDENCE_WORDS = 3
# Two questions sharing this much of their wording ask the same thing.
SAME_QUESTION = 0.7
EXCERPT_CHARS = 160
PLAYABLE = ("ready", "partial", "fallback")

_POINT = {"type": "object", "properties": {"text": {"type": "string"}, "evidence": {"type": "string"}},
          "required": ["text", "evidence"]}
BANK_SCHEMA = {"type": "object", "properties": {
    "questions": {"type": "array", "items": {"type": "object", "properties": {
        "question": {"type": "string"}, "answer": {"type": "string"},
        "points": {"type": "array", "items": _POINT}}, "required": ["question", "answer", "points"]}},
    "cards": {"type": "array", "items": {"type": "object", "properties": {
        "front": {"type": "string"}, "back": {"type": "string"}, "evidence": {"type": "string"}},
        "required": ["front", "back", "evidence"]}},
}, "required": ["questions", "cards"]}

_WORD = re.compile(r"[a-z0-9]+")
_EDGE = " .,;:!?\"'“”‘’()"


# ── the lesson as text ───────────────────────────────────────────────────────
def _lesson_row(lesson_id: str):
    return db.connect().execute(
        "SELECT * FROM study_lessons WHERE id = ? AND deleted_at IS NULL", (lesson_id,)).fetchone()


def _beats(lesson: dict) -> list[dict]:
    return sorted(lesson.get("beats") or [], key=lambda b: b["index"])


def _words(text: str) -> list[str]:
    return _WORD.findall(_norm(text))


@dataclass
class Corpus:
    """What a lesson's items may rest on: its captions, numbered as the
    learner saw them, and the course pages it was given."""
    title: str
    steps: list[tuple[int, str]]
    pages: list[dict] = field(default_factory=list)

    def find(self, quote: str) -> dict | None:
        """Where `quote` is, copied exactly: a course page first, since that
        is the citation worth showing, else a lesson step."""
        q = _norm(quote.strip(_EDGE))
        if len(q.split()) < MIN_EVIDENCE_WORDS:
            return None
        for p in self.pages:
            if q in _norm(p["text"]):
                return {"type": "page", "asset_id": p["asset_id"], "page": p["page"],
                        "name": p.get("name", ""), "unit": p.get("unit", "page"),
                        "quote": quote.strip(_EDGE), **_excerpt(p["text"], quote)}
        for index, say in self.steps:
            if q in _norm(say):
                return {"type": "lesson", "step": index, "title": self.title,
                        "quote": quote.strip(_EDGE), **_excerpt(say, quote)}
        return None

    def numbers(self) -> set[str]:
        text = " ".join([self.title, *(s for _, s in self.steps), *(p["text"] for p in self.pages)])
        return {asking._norm(n) for n in asking._NUMBER.findall(text)} | {str(n) for n in range(11)}


def _excerpt(text: str, quote: str) -> dict:
    """The quote inside a little of the text around it, split so the screen
    can mark it. Whitespace and typography may differ from the copy."""
    words = _words(quote.strip(_EDGE))
    folded = text.translate(_TYPOGRAPHY)
    pattern = r"[\W_]+".join(re.escape(w) for w in words)
    m = re.search(pattern, folded, re.IGNORECASE) if words else None
    if not m:
        return {"before": "", "marked": quote.strip(_EDGE), "after": ""}
    start, end = m.span()
    lo = max(0, start - EXCERPT_CHARS)
    hi = min(len(text), end + EXCERPT_CHARS)
    # Start and end on a word, with an ellipsis where text was cut.
    if lo:
        lo = text.find(" ", lo) + 1 or lo
    if hi < len(text):
        cut = text.rfind(" ", end, hi)
        hi = cut if cut > end else hi
    return {"before": ("…" if lo else "") + text[lo:start], "marked": text[start:end],
            "after": text[end:hi] + ("…" if hi < len(text) else "")}


def corpus_for(row, lesson: dict) -> Corpus:
    steps = [(b["index"], b["beat"].get("say") or "") for b in _beats(lesson)]
    return Corpus(title=lesson.get("title") or row["title"], steps=steps, pages=_pages(row, lesson))


def _pages(row, lesson: dict) -> list[dict]:
    """The course pages the lesson quoted, or, for a lesson started outside
    its course's material (a quick one), the pages most about its topic."""
    if lesson.get("material"):
        return [p for p in lesson["material"] if p.get("text")]
    course_id = courses.course_ids().get(row["id"])
    if course_id is None:
        return []
    try:
        return material.pick(course_id, row["topic"])
    except Exception:
        log.exception("couldn't pick course pages for lesson %s", row["id"])
        return []


# ── the items code makes ─────────────────────────────────────────────────────
def _upsert(c, lesson_id: str, key: str, kind: str, *, prompt: str, answer: str, context: str = "",
            explain: str = "", choices: list | None = None, correct: int | None = None,
            points: list | None = None, step: int | None = None, source: dict | None = None) -> None:
    ts = service.now_ms()
    vals = (kind, prompt, context, answer, explain, json.dumps(choices or []), correct,
            json.dumps(points or []), step, json.dumps(source) if source else None)
    found = c.execute("SELECT id FROM study_questions WHERE lesson_id = ? AND key = ?",
                      (lesson_id, key)).fetchone()
    if found:
        c.execute("UPDATE study_questions SET kind = ?, prompt = ?, context = ?, answer = ?, explain = ?,"
                  " choices_json = ?, correct = ?, points_json = ?, step = ?, source_json = ?,"
                  " updated_at = ?, deleted_at = NULL WHERE id = ?", (*vals, ts, found["id"]))
    else:
        c.execute("INSERT INTO study_questions (id, lesson_id, key, kind, prompt, context, answer, explain,"
                  " choices_json, correct, points_json, step, source_json, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (new_id("sq"), lesson_id, key, *vals, ts, ts))


def sync(lesson_id: str) -> bool:
    """Bring a lesson's predictions and defined terms into the bank. Cheap
    and idempotent; False when the lesson isn't playable yet."""
    row = _lesson_row(lesson_id)
    if row is None or row["status"] not in PLAYABLE or not row["lesson_json"]:
        return False
    lesson = json.loads(row["lesson_json"])
    beats = _beats(lesson)
    keys: set[str] = set()
    with db.tx() as c:
        for i, b in enumerate(beats):
            beat = b["beat"]
            predict = beat.get("predict")
            if predict and predict.get("choices"):
                key = f"predict:{b['index']}"
                keys.add(key)
                reveal = beats[i + 1]["beat"].get("say", "") if i + 1 < len(beats) else ""
                _upsert(c, lesson_id, key, CHOICE, prompt=predict["question"], context=beat.get("say") or "",
                        answer=predict["choices"][predict["answer"]]["text"], explain=reveal,
                        choices=[ch["text"] for ch in predict["choices"]], correct=predict["answer"],
                        step=b["index"])
            for term in beat.get("defines") or []:
                key = f"term:{term.lower()}"
                if key in keys:
                    continue
                keys.add(key)
                _upsert(c, lesson_id, key, CARD, prompt=f"What does “{term}” mean?", answer=beat.get("say") or "",
                        step=b["index"], source={"type": "lesson", "step": b["index"], "title": lesson.get("title"),
                                                 "quote": beat.get("say") or "", "before": "",
                                                 "marked": beat.get("say") or "", "after": ""})
        # A prediction or term the lesson no longer has (it was rewritten) leaves the bank.
        ts = service.now_ms()
        for r in c.execute("SELECT id, key FROM study_questions WHERE lesson_id = ? AND deleted_at IS NULL"
                           " AND (key LIKE 'predict:%' OR key LIKE 'term:%')", (lesson_id,)).fetchall():
            if r["key"] not in keys:
                c.execute("UPDATE study_questions SET deleted_at = ?, updated_at = ? WHERE id = ?",
                          (ts, ts, r["id"]))
    return True


# ── the items the model writes ───────────────────────────────────────────────
def messages(row, lesson: dict, corpus: Corpus, *, shorts: int = SHORT_PER_LESSON,
             cards: int = CARDS_PER_LESSON) -> list[dict]:
    level = ("The student is new to this: plain words." if lesson.get("level", row["depth"]) == "beginner"
             else "The student knows the basics: be precise.")
    system = (
        "You write practice questions for one lesson a student has just studied. Use only what the "
        "lesson's steps and the course pages below say; never add a fact they don't contain. " + level + "\n\n"
        "Ask about the idea and why it works, in words that make sense to someone who didn't see this "
        "lesson's example: its own values may illustrate a question, but never be what it asks for "
        "(not 'what does position 4 hold?').\n\n"
        f"Write {shorts} short-answer questions that ask the student to explain why or how, not to "
        "recall a single word, and that make sense without the drawing in front of them. For each: "
        "'question'; 'answer', a model answer in 2 to 4 sentences; and 'points', the marking points: "
        f"{MIN_POINTS} to {MAX_POINTS} ideas a full answer must state, each worth one mark, each in "
        f"under {POINT_WORDS} words. Every point has 'evidence': at least {MIN_EVIDENCE_WORDS} words "
        "copied letter for letter from one step or one page that support it.\n\n"
        f"Then write {cards} flashcards for the key terms, rules and reasons: 'front' asks for one, "
        "'back' answers it in one sentence, 'evidence' copies the words it comes from.\n\n"
        "Reply with JSON only: questions, cards.")
    lines = [f"Lesson: {corpus.title}", "The lesson's steps:\n" + "\n".join(
        f"Step {i + 1}: {say}" for i, (_, say) in enumerate(corpus.steps))]
    terms = sorted({t for b in _beats(lesson) for t in b["beat"].get("defines") or []})
    if terms:
        lines.append("Terms the lesson defines: " + ", ".join(terms))
    asked = [b["beat"]["predict"]["question"] for b in _beats(lesson) if b["beat"].get("predict")]
    if asked:
        lines.append("The lesson already asks these; don't repeat them:\n- " + "\n- ".join(asked))
    for p in corpus.pages:
        lines.append(f"Course page: {p.get('name', '')}, {p.get('unit', 'page')} {p['page']}\n{p['text']}")
    return [{"role": "system", "content": system}, {"role": "user", "content": "\n\n".join(lines)}]


def _invented(texts: list[str], allowed: set[str]) -> list[str]:
    found = {asking._norm(n) for t in texts for n in asking._NUMBER.findall(t)}
    return sorted(found - allowed)


def _too_long(text: str, limit: int) -> bool:
    return len(text.split()) > limit


def check_short(item: dict, corpus: Corpus) -> tuple[dict | None, list[str]]:
    """A checked short-answer item, or what is wrong with it."""
    problems: list[str] = []
    q = " ".join(str(item.get("question") or "").split())
    a = " ".join(str(item.get("answer") or "").split())
    if not q:
        problems.append("the question is empty")
    elif _too_long(q, QUESTION_WORDS):
        problems.append(f"the question is over {QUESTION_WORDS} words")
    if len(a.split()) < 5:
        problems.append("the model answer needs a sentence or two")
    elif _too_long(a, ANSWER_WORDS):
        problems.append(f"the model answer is over {ANSWER_WORDS} words")
    raw_points = [p for p in item.get("points") or [] if isinstance(p, dict)]
    if not MIN_POINTS <= len(raw_points) <= MAX_POINTS:
        problems.append(f"it has {len(raw_points)} marking points; give {MIN_POINTS} to {MAX_POINTS}")
    points = []
    for n, p in enumerate(raw_points, 1):
        text = " ".join(str(p.get("text") or "").split())
        evidence = " ".join(str(p.get("evidence") or "").split())
        where = corpus.find(evidence)
        if not text:
            problems.append(f"point {n} is empty")
        elif _too_long(text, POINT_WORDS):
            problems.append(f"point {n} is over {POINT_WORDS} words")
        if where is None:
            problems.append(f"point {n}'s evidence “{evidence[:80]}” isn't copied exactly from a step or "
                            f"page (at least {MIN_EVIDENCE_WORDS} words, letter for letter)")
        points.append({"text": text, "evidence": evidence, "where": where})
    invented = _invented([q, a, *(p["text"] for p in points)], corpus.numbers())
    if invented:
        problems.append(f"it mentions {', '.join(invented)}, which the lesson and pages don't")
    if problems:
        return None, problems
    source = next((p["where"] for p in points if p["where"]["type"] == "page"), points[0]["where"])
    return {"question": q, "answer": a, "source": source,
            "points": [{"text": p["text"], "evidence": p["evidence"]} for p in points]}, []


def check_card(item: dict, corpus: Corpus) -> tuple[dict | None, list[str]]:
    problems: list[str] = []
    front = " ".join(str(item.get("front") or "").split())
    back = " ".join(str(item.get("back") or "").split())
    evidence = " ".join(str(item.get("evidence") or "").split())
    if not front or _too_long(front, FRONT_WORDS):
        problems.append(f"the front must be 1 to {FRONT_WORDS} words")
    if not back or _too_long(back, BACK_WORDS):
        problems.append(f"the back must be 1 to {BACK_WORDS} words")
    where = corpus.find(evidence)
    if where is None:
        problems.append(f"its evidence “{evidence[:80]}” isn't copied exactly from a step or page")
    invented = _invented([front, back], corpus.numbers())
    if invented:
        problems.append(f"it mentions {', '.join(invented)}, which the lesson and pages don't")
    if problems:
        return None, problems
    return {"front": front, "back": back, "source": where}, []


def _similar(a: str, b: str) -> bool:
    x, y = set(_words(a)), set(_words(b))
    return bool(x and y) and len(x & y) / min(len(x), len(y)) >= SAME_QUESTION


@dataclass
class Written:
    shorts: list[dict]
    cards: list[dict]
    dropped: int
    repairs: int
    error: str | None = None


def generate(row, lesson: dict, corpus: Corpus, *, call: Callable | None = None, repair_rounds: int = 1,
             timeout_s: float = 180.0) -> Written:
    """Ask the model for a lesson's items and keep the ones that pass."""
    call = call or oneshot.complete_json
    msgs = messages(row, lesson, corpus)
    shorts: list[dict] = []
    cards: list[dict] = []
    asked = [b["beat"]["predict"]["question"] for b in _beats(lesson) if b["beat"].get("predict")]
    repairs, bad, error = 0, 0, None
    for attempt in range(repair_rounds + 1):
        res = call(msgs, BANK_SCHEMA, max_tokens=BANK_TOKENS, timeout_s=timeout_s)
        if not res.ok:
            error = res.error
            break
        data = res.data or {}
        problems: list[str] = []
        bad = 0
        for n, item in enumerate(data.get("questions") or [], 1):
            ok, why = check_short(item if isinstance(item, dict) else {}, corpus)
            if ok and any(_similar(ok["question"], q) for q in [*(s["question"] for s in shorts), *asked]):
                continue  # already asked
            if ok:
                shorts.append(ok)
            else:
                bad += 1
                problems.append(f"Question {n}: " + "; ".join(why) + ".")
        for n, item in enumerate(data.get("cards") or [], 1):
            ok, why = check_card(item if isinstance(item, dict) else {}, corpus)
            if ok and any(_similar(ok["front"], c["front"]) for c in cards):
                continue
            if ok:
                cards.append(ok)
            else:
                bad += 1
                problems.append(f"Card {n}: " + "; ".join(why) + ".")
        enough = len(shorts) >= SHORT_PER_LESSON and len(cards) >= CARDS_PER_LESSON
        if not problems or enough or attempt == repair_rounds:
            break
        repairs += 1
        msgs = msgs + [{"role": "assistant", "content": res.raw or json.dumps(data)},
                       {"role": "user", "content": "Some items have problems. Send the whole JSON again "
                                                   "with these fixed:\n- " + "\n- ".join(problems)}]
    return Written(shorts[:SHORT_PER_LESSON], cards[:CARDS_PER_LESSON], bad, repairs, error)


def _key(prefix: str, text: str) -> str:
    return f"{prefix}:{hashlib.sha1(_norm(text).encode()).hexdigest()[:12]}"


def _set_bank(lesson_id: str, status: str, **fields) -> None:
    ts = service.now_ms()
    with db.tx() as c:
        if c.execute("SELECT 1 FROM study_question_banks WHERE lesson_id = ?", (lesson_id,)).fetchone():
            cols = ", ".join(f"{k} = ?" for k in ("status", *fields, "updated_at"))
            c.execute(f"UPDATE study_question_banks SET {cols} WHERE lesson_id = ?",
                      (status, *fields.values(), ts, lesson_id))
        else:
            c.execute("INSERT INTO study_question_banks (lesson_id, status, written, dropped, reason,"
                      " created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                      (lesson_id, status, fields.get("written", 0), fields.get("dropped", 0),
                       fields.get("reason"), ts, ts))


def write(lesson_id: str, *, call: Callable | None = None) -> dict:
    """The model's pass over one lesson: its items are stored and the bank row
    says how it went."""
    sync(lesson_id)
    row = _lesson_row(lesson_id)
    if row is None or row["status"] not in PLAYABLE or not row["lesson_json"]:
        _set_bank(lesson_id, "failed", reason="The lesson isn't finished yet.")
        return status([lesson_id])[0]
    lesson = json.loads(row["lesson_json"])
    corpus = corpus_for(row, lesson)
    from ..settings import tunables
    try:
        out = generate(row, lesson, corpus, call=call, repair_rounds=int(tunables.get("drawing.repair_rounds")),
                       timeout_s=float(tunables.get("drawing.call_timeout_s")))
    except Exception as exc:
        log.exception("writing questions for %s failed", lesson_id)
        _set_bank(lesson_id, "failed", reason=f"Something went wrong writing questions ({exc}).")
        return status([lesson_id])[0]
    with db.tx() as c:
        for s in out.shorts:
            _upsert(c, lesson_id, _key("short", s["question"]), SHORT, prompt=s["question"], answer=s["answer"],
                    points=s["points"], source=s["source"], step=s["source"].get("step"))
        for card in out.cards:
            _upsert(c, lesson_id, _key("card", card["front"]), CARD, prompt=card["front"], answer=card["back"],
                    source=card["source"], step=card["source"].get("step"))
    written = len(out.shorts) + len(out.cards)
    if out.error and not written:
        _set_bank(lesson_id, "failed", written=0, dropped=out.dropped,
                  reason=f"Your local model couldn't write questions ({out.error}).")
    else:
        reason = (f"{out.dropped} of the model's items didn't pass the checks and were left out."
                  if out.dropped else None)
        _set_bank(lesson_id, "ready", written=written, dropped=out.dropped, reason=reason)
    return status([lesson_id])[0]


# ── writing in the background ────────────────────────────────────────────────
_queue: list[str] = []
_queue_lock = threading.Lock()
_worker: threading.Thread | None = None


def _drain(call: Callable | None) -> None:
    global _worker
    while True:
        with _queue_lock:
            if not _queue:
                _worker = None
                return
            lesson_id = _queue[0]
        try:
            write(lesson_id, call=call)
        except Exception:
            log.exception("question bank for %s failed", lesson_id)
        finally:
            with _queue_lock:
                if lesson_id in _queue:
                    _queue.remove(lesson_id)


def ensure(lesson_ids: list[str], *, call: Callable | None = None, background: bool = True) -> list[dict]:
    """Every playable lesson gets its predictions in the bank now, and the
    model's items written once (queued, one lesson at a time)."""
    global _worker
    todo = []
    for lid in lesson_ids:
        if not sync(lid):
            continue
        bank = db.connect().execute("SELECT status FROM study_question_banks WHERE lesson_id = ?",
                                    (lid,)).fetchone()
        if bank is None or (bank["status"] == "writing" and lid not in _queue):
            todo.append(lid)
    if todo and not background:
        for lid in todo:
            write(lid, call=call)
    elif todo:
        with _queue_lock:
            for lid in todo:
                if lid not in _queue:
                    _queue.append(lid)
                    _set_bank(lid, "writing")
            if _worker is None:
                _worker = threading.Thread(target=_drain, args=(call,), name="primnox2-question-bank",
                                           daemon=True)
                _worker.start()
    return status(lesson_ids)


def rewrite(lesson_id: str, *, call: Callable | None = None, background: bool = True) -> list[dict]:
    """Ask again, for a lesson whose questions failed (say Ollama was off)."""
    with db.tx() as c:
        c.execute("DELETE FROM study_question_banks WHERE lesson_id = ? AND status != 'writing'", (lesson_id,))
    return ensure([lesson_id], call=call, background=background)


def status(lesson_ids: list[str]) -> list[dict]:
    if not lesson_ids:
        return []
    marks = ",".join("?" * len(lesson_ids))
    banks = {r["lesson_id"]: r for r in db.connect().execute(
        f"SELECT * FROM study_question_banks WHERE lesson_id IN ({marks})", lesson_ids)}
    counts: dict[str, dict[str, int]] = {}
    for r in db.connect().execute(
            f"SELECT lesson_id, kind, COUNT(*) AS n FROM study_questions WHERE deleted_at IS NULL"
            f" AND lesson_id IN ({marks}) GROUP BY lesson_id, kind", lesson_ids):
        counts.setdefault(r["lesson_id"], {})[r["kind"]] = r["n"]
    titles = {r["id"]: r for r in db.connect().execute(
        f"SELECT id, title, status FROM study_lessons WHERE deleted_at IS NULL AND id IN ({marks})", lesson_ids)}
    out = []
    for lid in lesson_ids:
        if lid not in titles:
            continue
        bank = banks.get(lid)
        n = counts.get(lid, {})
        state = bank["status"] if bank else ("none" if titles[lid]["status"] in PLAYABLE else "unfinished")
        out.append({"lesson_id": lid, "title": titles[lid]["title"], "status": state,
                    "reason": bank["reason"] if bank else None, "choice": n.get(CHOICE, 0),
                    "short": n.get(SHORT, 0), "card": n.get(CARD, 0)})
    return out


# ── reading ──────────────────────────────────────────────────────────────────
def get(question_id: str):
    return db.connect().execute("SELECT * FROM study_questions WHERE id = ?", (question_id,)).fetchone()


def marks_for(row) -> int:
    if row["kind"] == SHORT:
        return max(1, len(json.loads(row["points_json"])))
    return 1


def figure(lesson: dict | None, step: int | None) -> dict | None:
    """The drawing as it stood at a prediction, for asking it away from the
    canvas: the last frame of that step."""
    if lesson is None or step is None:
        return None
    beat = next((b for b in lesson.get("beats") or [] if b["index"] == step), None)
    frames = (beat or {}).get("frames") or []
    return frames[-1] if frames else None


def view(row, *, reveal: bool, lessons: dict[str, tuple] | None = None) -> dict:
    """A question as a screen shows it. `reveal` False is the exam's view: no
    answer, rubric or source, nothing that gives it away."""
    found = (lessons or {}).get(row["lesson_id"]) or lesson_cache([row["lesson_id"]]).get(row["lesson_id"])
    title, lesson = found if found else ("", None)
    engine = ((lesson or {}).get("engine") or {}).get("name")
    out = {"id": row["id"], "lesson_id": row["lesson_id"], "lesson_title": title, "kind": row["kind"],
           "prompt": row["prompt"], "context": row["context"], "choices": json.loads(row["choices_json"]),
           "marks": marks_for(row), "step": row["step"], "engine": engine,
           "figure": figure(lesson, row["step"]) if row["kind"] == CHOICE else None}
    if reveal:
        out.update(answer=row["answer"], explain=row["explain"], correct=row["correct"],
                   points=[p["text"] for p in json.loads(row["points_json"])],
                   source=json.loads(row["source_json"]) if row["source_json"] else None)
    return out


def lesson_cache(lesson_ids) -> dict[str, tuple]:
    ids = list(set(lesson_ids))
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {r["id"]: (r["title"], json.loads(r["lesson_json"]) if r["lesson_json"] else None)
            for r in db.connect().execute(
                f"SELECT id, title, lesson_json FROM study_lessons WHERE id IN ({marks})", ids)}
