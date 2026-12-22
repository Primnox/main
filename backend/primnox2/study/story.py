"""The same lesson as a short story: one scene for each step.

Some things stick better as "the shopkeeper whose shelf tips over" than as "30
is out of balance". The model is asked once, for the whole story, because a
story written step by step forgets who is in it. What it may say is bound the
way a caption is: each scene is about its own step, its numbers are ones the
lesson has shown by then, and it doesn't answer a question the learner is about
to be asked. A scene that fails goes back once with the exact problem, and one
that fails again is told in the lesson's own words, marked as such.

`cast` says who stands for what ("the seesaw is node 30"). The comparison is
where the learning is, so it is shown rather than left to be guessed.

A finished story is kept with its lesson. It is written when it is first asked
for, and again if the lesson's words have changed since.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading

from ..models import oneshot, spend
from ..storage import db
from . import ask as asking, lessons, service
from .validate import _norm

log = logging.getLogger(__name__)

SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"},
    "cast": {"type": "array", "items": {"type": "object", "properties": {
        "in_story": {"type": "string"}, "in_lesson": {"type": "string"}},
        "required": ["in_story", "in_lesson"]}},
    "scenes": {"type": "array", "items": {"type": "object", "properties": {
        "step": {"type": "integer"}, "text": {"type": "string"}}, "required": ["step", "text"]}},
}, "required": ["title", "cast", "scenes"]}

ABOUT_MAX_CHARS = 80
CAST_MAX = 6
CAST_CHARS = 60
TITLE_CHARS = 90
# Room for one scene's words and the JSON around them, and for the title and cast.
SCENE_TOKENS, FRAME_TOKENS = 160, 400
EVENTS_SHOWN = 4
# What a lesson's drawing is made of, which its captions may never name.
_PLAIN_WORDS = ("node root leaf branch key value level height balance rotation tree item list array position middle "
                "range target swap comparison pass pivot stack queue top front back graph edge neighbour visit start "
                "part arrow step message sender receiver axis curve point line number")

_LEVELS = {"beginner": "The reader is new to this: plain words, short sentences.",
           "detailed": "The reader knows the basics: the comparison can be exact about the details."}

# Lessons whose story is being written, and the ones that couldn't be, with why.
_lock = threading.Lock()
_writing: set[str] = set()
_failed: dict[str, str] = {}


class StoryError(ValueError):
    """A request the Study screen can show as-is."""


# ── what each scene may use ──────────────────────────────────────────────────
def _numbers(text: str) -> set[str]:
    return {asking._norm(n) for n in asking._NUMBER.findall(text)}


def _steps(lesson: dict) -> list[dict]:
    """For each step: what it says, what the engine did, the numbers shown by
    then, and the question it ends on with its answer."""
    out: list[dict] = []
    seen: set[str] = {str(n) for n in range(11)}     # "two friends" is ordinary speech
    events_before = 0
    for beat in sorted(lesson["beats"], key=lambda b: b["index"]):
        board = asking.board_at(lesson, beat["index"])
        engine = board.engine is not None and board.state is not None
        events = board.steps_so_far[events_before:] if engine else []
        events_before = len(board.steps_so_far) if engine else 0
        predict = beat["beat"].get("predict")
        seen = seen | _numbers(" ".join([board.caption, *board.steps_so_far, *board.facts.values(),
                                         predict["question"] if predict else "",
                                         *(o.get("text") or "" for o in board.objects)]))
        out.append({"say": board.caption, "events": events[-EVENTS_SHOWN:], "numbers": seen,
                    "question": predict["question"] if predict else None,
                    "answer": predict["choices"][predict["answer"]]["text"] if predict else None})
    return out


def _problem(text: str, step: dict, max_words: int) -> str | None:
    if not text:
        return "it is missing."
    if len(text.split()) > max_words:
        return f"it is {len(text.split())} words; keep it under {max_words}."
    early = sorted(_numbers(text) - step["numbers"])
    if early:
        return (f"it mentions {', '.join(early)}, which the lesson hasn't shown by then. "
                f"Use only that step's own numbers.")
    # A one-word answer is a name the lesson has used already ("Server"); a
    # longer one is the move itself.
    answer = _norm(step["answer"] or "")
    if len(answer.split()) > 1 and answer in _norm(text) and answer not in _norm(step["say"]):
        return "it gives away the answer to the question its step ends on. Stop before that happens."
    return None


# ── writing it ───────────────────────────────────────────────────────────────
def _messages(title: str, level: str, steps: list[dict], max_words: int, about: str, brief: list[str]) -> list[dict]:
    setting = (f"Set it in this world, which the reader chose: “{about}”. " if about
               else "Pick one everyday setting that behaves the way the topic does. ")
    system = (
        "You retell a lesson as one short story, for a reader who remembers stories better than rules. "
        f"Write one scene for each step, in order: {len(steps)} scenes, each at most {max_words} words. "
        f"{setting}Give each important thing in the lesson one counterpart in the story, name it in the first "
        "scene it appears in, and keep it the same to the end.\n\n"
        "Each scene shows what its own step shows, and why it happens, in the story's terms. Never tell what a "
        "later step shows. When a step ends on a question, stop at the moment of deciding and don't answer it. "
        "Use only numbers that the step has, and let them count or name the same thing they do in the lesson. "
        "The comparison must not break the rule being taught: if something can't be true in the lesson, it "
        "doesn't happen in the story. Don't mention steps, lessons or drawings.\n\n"
        f"cast: up to {CAST_MAX} pairs saying what in the story stands for what in the lesson, a few words each. "
        f"{_LEVELS.get(level, _LEVELS['beginner'])} Write in the language the lesson's steps are written in. "
        "Reply with JSON only: title, cast, scenes.")
    if brief:
        system += "\n\nWhat the reader said about themselves:\n" + "\n".join(brief)
    said = []
    for i, s in enumerate(steps, 1):
        line = f"Step {i}: {s['say']}"
        if s["events"] and " ".join(s["events"]) != s["say"]:
            line += "\n  What happened: " + " ".join(s["events"])
        if s["question"]:
            line += f"\n  It ends on this question, which the reader answers: {s['question']}"
        said.append(line)
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Lesson: {title}\n\n" + "\n".join(said)}]


def _scenes(data: dict) -> dict[int, str]:
    out: dict[int, str] = {}
    for raw in data.get("scenes") or []:
        if isinstance(raw, dict) and isinstance(raw.get("step"), int) and isinstance(raw.get("text"), str):
            out[raw["step"] - 1] = " ".join(raw["text"].split())
    return out


def _cast(data: dict, lesson: dict, steps: list[dict]) -> list[dict]:
    """The pairs whose lesson half is really in the lesson."""
    known = _norm(" ".join([_PLAIN_WORDS, lesson.get("title") or "", *map(str, lesson.get("concepts") or []),
                            *(s["say"] for s in steps), *(e for s in steps for e in s["events"]),
                            *(o.get("text") or "" for b in lesson["beats"] for f in b["frames"] for o in f["objects"])]))
    out = []
    for raw in data.get("cast") or []:
        if not isinstance(raw, dict):
            continue
        story, real = (" ".join(str(raw.get(k) or "").split())[:CAST_CHARS] for k in ("in_story", "in_lesson"))
        words = [w for w in re.findall(r"[^\W_]+", _norm(real)) if len(w) > 2 or w.isdigit()]
        if story and real and any(re.search(rf"\b{re.escape(w[:5])}", known) for w in words):
            out.append({"in_story": story, "in_lesson": real})
    return out[:CAST_MAX]


def write(lesson: dict, *, about: str = "", brief: list[str] | None = None, max_words: int, repair_rounds: int,
          timeout_s: float, call=None) -> tuple[dict | None, str | None]:
    """The story, or why there is none."""
    call = call or oneshot.complete_json_any
    steps = _steps(lesson)
    tokens = FRAME_TOKENS + SCENE_TOKENS * len(steps)
    msgs = _messages(lesson.get("title") or "", lesson.get("level") or "beginner", steps, max_words, about, brief or [])
    data: dict = {}
    good: dict[int, str] = {}
    for attempt in range(repair_rounds + 1):
        res = call(msgs, SCHEMA, max_tokens=tokens, timeout_s=timeout_s)
        if not res.ok:
            if not data:
                return None, res.error
            break
        data = data or (res.data or {})
        told = _scenes(res.data or {})
        problems = []
        for i, step in enumerate(steps):
            if i in good:
                continue
            wrong = _problem(told.get(i, ""), step, max_words)
            if wrong is None:
                good[i] = told[i]
            else:
                problems.append(f"Scene {i + 1}: {wrong}")
        if not problems:
            break
        msgs = msgs + [{"role": "assistant", "content": res.raw or json.dumps(res.data)},
                       {"role": "user", "content": "Some scenes have problems. Keep the same story and cast, and send "
                                                   "just these scenes again as JSON:\n- " + "\n- ".join(problems)}]
    # Mostly the lesson's own words isn't a story.
    if len(good) * 2 < len(steps):
        return None, None
    title = " ".join(str(data.get("title") or "").split())[:TITLE_CHARS] or lesson.get("title") or ""
    return {"title": title, "about": about, "cast": _cast(data, lesson, steps),
            "scenes": [{"text": good.get(i, s["say"]), "plain": i not in good} for i, s in enumerate(steps)]}, None


# ── the story of a lesson ────────────────────────────────────────────────────
def _said(lesson: dict) -> str:
    words = [b["beat"].get("say") or "" for b in sorted(lesson["beats"], key=lambda b: b["index"])]
    return hashlib.sha256(json.dumps(words).encode("utf-8")).hexdigest()[:16]


def get(lesson_id: str) -> dict | None:
    """The story as the screen shows it: `none` (ask for it), `waiting` for the
    lesson to be written, `writing`, `failed` with why, or `ready`."""
    detail = lessons.get(lesson_id)
    if detail is None:
        return None
    lesson = detail["lesson"]
    row = db.connect().execute("SELECT story_json, said FROM study_stories WHERE lesson_id = ?", (lesson_id,)).fetchone()
    story = json.loads(row["story_json"]) if row and lesson and row["said"] == _said(lesson) else None
    out = {"status": "ready" if story else "none", "story": story, "reason": None, "limit_reached": False}
    if lesson_id in _writing:
        out["status"] = "writing"
    elif lesson_id in _failed:         # the last one stands if asking for another way to tell it failed
        out.update(status="ready" if story else "failed", reason=_failed[lesson_id],
                   limit_reached=spend.LIMIT_WORDS in _failed[lesson_id])
    elif not story and (detail["status"] == "generating" or not detail["beats"]):
        out["status"] = "waiting"
    return out


def tell(lesson_id: str, about: str = "", *, again: bool = False, background: bool = True, call=None) -> dict | None:
    """Have the model write the story, unless there is one and `again` isn't asked for."""
    about = " ".join((about or "").split())
    if len(about) > ABOUT_MAX_CHARS:
        raise StoryError(f"Keep what the story is about under {ABOUT_MAX_CHARS} characters.")
    now = get(lesson_id)
    if now is None or now["status"] in ("waiting", "writing"):
        return now
    if now["story"] and not again:
        return now
    with _lock:
        if lesson_id in _writing:
            return get(lesson_id)
        _writing.add(lesson_id)
        _failed.pop(lesson_id, None)
    if background:
        threading.Thread(target=_tell, args=(lesson_id, about, call), name=f"primnox2-story-{lesson_id}",
                         daemon=True).start()
    else:
        _tell(lesson_id, about, call)
    return get(lesson_id)


def _tell(lesson_id: str, about: str, call) -> None:
    from ..settings import tunables
    from . import state
    try:
        lesson = (lessons.get(lesson_id) or {}).get("lesson")
        if not lesson:
            return                     # deleted since
        story, why = write(lesson, about=about, brief=state.in_their_words(lesson_id), call=call,
                           max_words=int(tunables.get("drawing.story_max_words")),
                           repair_rounds=int(tunables.get("drawing.repair_rounds")),
                           timeout_s=float(tunables.get("drawing.call_timeout_s")))
        if story is None:
            sent = why is None or not (why in oneshot.SETUP_ERRORS or spend.LIMIT_WORDS in why)
            _failed[lesson_id] = why if not sent else (
                "Your model couldn’t tell this one as a story that keeps to the lesson’s facts. Try again, or "
                "say what it should be about." if why is None
                else f"The story couldn’t be written ({why.rstrip('.')}). Try again.")
            return
        ts = service.now_ms()
        with db.tx() as c:
            c.execute("INSERT INTO study_stories (lesson_id, story_json, said, created_at, updated_at)"
                      " VALUES (?,?,?,?,?) ON CONFLICT(lesson_id) DO UPDATE SET story_json = excluded.story_json,"
                      " said = excluded.said, updated_at = excluded.updated_at",
                      (lesson_id, json.dumps(story), _said(lesson), ts, ts))
    except Exception:
        log.exception("couldn't write the story of lesson %s", lesson_id)
        _failed[lesson_id] = "Something went wrong writing this story. Try again."
    finally:
        with _lock:
            _writing.discard(lesson_id)
