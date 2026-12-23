"""HTTP for the Study screen (study-lesson-canvas spec, first slice).

A router of its own, the way account/routes.py is: lessons share no state with
the conversation runtime. Handlers are plain `def`, so FastAPI runs them on
its thread pool; creating a Gemma lesson returns at once with status
`generating` and the screen polls `GET /lessons/{id}` as beats are saved.

Errors are `{"detail": message}` with the message written for a person, which
is what the front end's request helper already shows.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StrictInt, StrictStr

from ..voice import hearing
from . import ahead, chat_offers, course_map, courses, exam, lessons, material, review, simulate, state, story

log = logging.getLogger(__name__)

router = APIRouter()


class NewLesson(BaseModel):
    topic: str = Field(max_length=lessons.TOPIC_MAX_CHARS * 2)
    depth: str = "beginner"
    style: str = "whiteboard"
    quick: bool = False
    course_id: str | None = None


class CourseBody(BaseModel):
    name: str = Field(max_length=courses.NAME_MAX * 2)
    code: str = Field(default="", max_length=courses.CODE_MAX * 2)
    subject: str = "other"
    exam_at: int | None = None


class SourceBody(BaseModel):
    asset_id: str = Field(max_length=200)


class TopicsBody(BaseModel):
    keys: list[str] = Field(max_length=1000)
    mark: str | None = None


class ExamBody(BaseModel):
    questions: int = 10
    scope: str = "covered"


class ExamAnswerBody(BaseModel):
    question: int = Field(ge=0)
    choice: int | None = Field(default=None, ge=0)
    seconds: int = Field(default=0, ge=0, le=10**6)


class ExamDoneBody(BaseModel):
    seconds: int = Field(default=0, ge=0, le=10**6)


class LessonCourseBody(BaseModel):
    course_id: str | None = None


class StepBody(BaseModel):
    step: int = Field(ge=0)


class PredictBody(BaseModel):
    step: int = Field(ge=0)
    choice: int = Field(ge=0)


class SettingsBody(BaseModel):
    style: str


class ContinueBody(BaseModel):
    auto: bool = False


class StoryBody(BaseModel):
    about: str = Field(default="", max_length=story.ABOUT_MAX_CHARS * 2)
    again: bool = False


class SimulateBody(BaseModel):
    inputs: dict | None = None


class StateKeyBody(BaseModel):
    key: str = Field(max_length=160)


class StateEditBody(StateKeyBody):
    text: str = Field(max_length=state.MAX_TEXT_CHARS * 2)


class AskBody(BaseModel):
    question: str = Field(max_length=lessons.QUESTION_MAX_CHARS * 2)
    selected: list[str] = Field(default_factory=list, max_length=20)
    step: int = Field(ge=0)


def _found(lesson: dict | None) -> dict:
    if lesson is None:
        raise HTTPException(status_code=404, detail="That lesson doesn't exist any more.")
    return lesson


@router.get("/lessons")
def list_lessons() -> dict:
    return {"lessons": lessons.list_lessons(), "built_in": lessons.built_in_topics(),
            "recent_answers": lessons.recent_answers()}


@router.post("/lessons")
def create_lesson(body: NewLesson) -> dict:
    try:
        return lessons.create(body.topic, depth=body.depth, style=body.style, quick=body.quick,
                              course_id=body.course_id)
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/chat-offers/{conversation_id}/accept")
def accept_chat_offer(conversation_id: str) -> dict:
    """The person opened a lesson a chat offered: offers keep coming."""
    chat_offers.accepted(conversation_id)
    return {"declines": 0}


@router.post("/chat-offers/{conversation_id}/decline")
def decline_chat_offer(conversation_id: str) -> dict:
    """"Not now" on a chat's lesson offer. Three in a row and the chat stops offering."""
    chat_offers.declined(conversation_id)
    return {"declines": chat_offers.declines(conversation_id)}


@router.get("/courses")
def list_courses() -> dict:
    maps = course_map.summaries(lessons.list_lessons(unopened=True))
    return {"courses": [{**c, "map": maps.get(c["id"])} for c in courses.list_courses()],
            "subjects": [{"key": k, "label": v} for k, v in courses.SUBJECTS.items()]}


@router.post("/courses")
def create_course(body: CourseBody) -> dict:
    try:
        return courses.create(body.name, code=body.code, subject=body.subject, exam_at=body.exam_at)
    except courses.CourseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/courses/{course_id}")
def update_course(course_id: str, body: CourseBody) -> dict:
    try:
        found = courses.update(course_id, name=body.name, code=body.code, subject=body.subject,
                               exam_at=body.exam_at)
    except courses.CourseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return found


@router.delete("/courses/{course_id}")
def delete_course(course_id: str) -> dict:
    if not courses.delete(course_id):
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return {"deleted": True}


@router.get("/courses/{course_id}/sources")
def list_course_sources(course_id: str) -> dict:
    if courses.get(course_id) is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return {"sources": material.list_sources(course_id)}


@router.post("/courses/{course_id}/sources")
def add_course_source(course_id: str, body: SourceBody) -> dict:
    """Plain def: reading the document starts on a thread, and this returns
    with it still `reading`."""
    try:
        return {"sources": material.attach(course_id, body.asset_id)}
    except material.MaterialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/courses/{course_id}/sources/{asset_id}")
def remove_course_source(course_id: str, asset_id: str) -> dict:
    """The document leaves the course; it stays in the Library."""
    if not material.detach(course_id, asset_id):
        raise HTTPException(status_code=404, detail="That document isn't in this course.")
    return {"sources": material.list_sources(course_id)}


@router.get("/courses/{course_id}/map")
def get_course_map(course_id: str) -> dict:
    """What the course's material teaches, in order, with how far the student is and what comes next."""
    found = course_map.view(course_id)
    if found is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return found


@router.post("/courses/{course_id}/topics")
def mark_course_topics(course_id: str, body: TopicsBody) -> dict:
    """Mark topics as known, or as not in the course; no mark takes it back. Returns the map."""
    try:
        found = course_map.mark(course_id, body.keys, body.mark)
    except course_map.MapError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return found


def _exam(work):
    """Run a request on a practice exam, with its refusals as sentences."""
    try:
        found = work()
    except exam.ExamError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError:
        found = None
    if found is None:
        raise HTTPException(status_code=404, detail="That practice exam doesn't exist any more.")
    return found


@router.get("/courses/{course_id}/exams")
def list_exams(course_id: str) -> dict:
    """A course's practice exams, newest first, and how much there is to ask about."""
    found = exam.overview(course_id)
    if found is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return found


@router.post("/courses/{course_id}/exams")
def create_exam(course_id: str, body: ExamBody) -> dict:
    """Write a practice exam from the course's own pages. It comes back `writing`; read it again as questions
    arrive."""
    if courses.get(course_id) is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return _exam(lambda: exam.create(course_id, questions=body.questions, scope=body.scope))


@router.get("/exams/{exam_id}")
def get_exam(exam_id: str) -> dict:
    """An exam's questions and what was picked; the right answers and their pages once it is finished."""
    return _exam(lambda: exam.get(exam_id))


@router.post("/exams/{exam_id}/start")
def start_exam(exam_id: str) -> dict:
    """Take an exam with the questions written so far, instead of waiting for the rest."""
    return _exam(lambda: exam.start(exam_id))


@router.post("/exams/{exam_id}/answers")
def answer_exam(exam_id: str, body: ExamAnswerBody) -> dict:
    """Save a pick, or take it back with no choice."""
    return _exam(lambda: exam.answer(exam_id, body.question, body.choice, body.seconds))


@router.post("/exams/{exam_id}/finish")
def finish_exam(exam_id: str, body: ExamDoneBody) -> dict:
    """Mark the exam. What was missed on a finished lesson joins Review."""
    return _exam(lambda: exam.finish(exam_id, body.seconds))


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: str) -> dict:
    """Delete a practice exam, taken or not. One still being written stops."""
    return _exam(lambda: {"deleted": True} if exam.delete(exam_id) else None)


@router.post("/lessons/{lesson_id}/course")
def set_lesson_course(lesson_id: str, body: LessonCourseBody) -> dict:
    try:
        return _found(lessons.set_course(lesson_id, body.course_id))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/lessons/{lesson_id}")
def get_lesson(lesson_id: str) -> dict:
    ahead.opened(lesson_id)
    return _found(lessons.get(lesson_id))


@router.post("/lessons/{lesson_id}/continue")
def continue_lesson(lesson_id: str, body: ContinueBody) -> dict:
    """Have the model write the steps a lesson is missing, or still has in Primnox's own words. `auto`
    is the screen going on by itself, which only happens where the model never answered."""
    return _found(lessons.resume(lesson_id, auto=body.auto))


@router.get("/lessons/{lesson_id}/story")
def get_story(lesson_id: str) -> dict:
    """The lesson told as a story, a scene for each step, or how far along it is."""
    return _found(story.get(lesson_id))


@router.post("/lessons/{lesson_id}/story")
def tell_story(lesson_id: str, body: StoryBody) -> dict:
    """Have the model write the lesson as a story, set in the world `about` names if it names one. Returns at
    once with status `writing`, or with the story there is unless `again` asks for another."""
    try:
        return _found(story.tell(lesson_id, body.about, again=body.again))
    except story.StoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/simulate")
def simulate_lesson(lesson_id: str, body: SimulateBody) -> dict:
    """Run the lesson's engine on the learner's own settings, or on the lesson's with none: frames to play, what
    was counted and the goals reached. Nothing is saved."""
    lesson = (_found(lessons.get(lesson_id)) or {}).get("lesson") or {}
    try:
        return simulate.run(lesson.get("engine"), body.inputs)
    except simulate.SimulateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/drift/summary")
def drift_summary(days: int = 30) -> dict:
    """How the anti-drift checks have come out over the last `days`: for each
    check, how many passed, failed, and were not judged (the local model did not answer)."""
    from ..cognition import drift
    from . import service
    return drift.summary(max(1, min(365, days)), now_ms=service.now_ms())


@router.get("/lessons/{lesson_id}/state")
def get_state(lesson_id: str) -> dict:
    return _found(state.items(lesson_id))


@router.post("/lessons/{lesson_id}/state/remove")
def remove_state(lesson_id: str, body: StateKeyBody) -> dict:
    try:
        return _found(state.remove(lesson_id, body.key))
    except state.StateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/state/edit")
def edit_state(lesson_id: str, body: StateEditBody) -> dict:
    try:
        return _found(state.edit(lesson_id, body.key, body.text))
    except state.StateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/state/restore")
def restore_state(lesson_id: str, body: StateKeyBody) -> dict:
    try:
        return _found(state.restore(lesson_id, body.key))
    except state.StateError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/step")
def set_step(lesson_id: str, body: StepBody) -> dict:
    found = _found(lessons.set_step(lesson_id, body.step))
    ahead.after(lesson_id)
    if found["beats"] and found["current_step"] >= found["beats"] - 1:
        # Finished: its questions are ready, or being written, by the time the
        # learner is back on the Study home. The step is saved either way.
        try:
            review.catch_up()
        except Exception:
            log.exception("couldn't add lesson %s to review", lesson_id)
    return found


@router.post("/lessons/{lesson_id}/settings")
def set_settings(lesson_id: str, body: SettingsBody) -> dict:
    try:
        return _found(lessons.set_style(lesson_id, body.style))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/predict")
def predict(lesson_id: str, body: PredictBody) -> dict:
    try:
        return _found(lessons.record_attempt(lesson_id, body.step, body.choice))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/ask")
def ask(lesson_id: str, body: AskBody) -> dict:
    """Plain def on purpose: the model call takes seconds and runs on the
    thread pool, so the socket streaming a chat reply never waits on it."""
    try:
        return _found(lessons.ask(lesson_id, body.question, body.selected, body.step))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/hear")
async def hear(lesson_id: str, request: Request, languages: str = "") -> dict:
    """What was asked out loud: 16 kHz sound in, words out. It is worked out on
    this computer and kept nowhere, which is why it is read from the request
    itself: a form upload is written to a temporary file past a megabyte."""
    sound = bytearray()
    async for part in request.stream():
        sound += part
        if len(sound) > hearing.MAX_BYTES:
            raise HTTPException(status_code=413, detail=hearing.TOO_LONG)
    known = tuple(code.split("-")[0].strip().lower() for code in languages.split(",")[:10] if code.strip())

    def work() -> dict:
        words = lessons.words_to_listen_for(lesson_id)
        if words is None:
            raise HTTPException(status_code=404, detail="That lesson doesn't exist any more.")
        try:
            said = hearing.hear(bytes(sound), hint=words, languages=known)
        except hearing.NotReady as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except hearing.HearingError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"text": said.text, "sure": said.sure, "language": said.language}

    return await run_in_threadpool(work)


class TryBody(BaseModel):
    # Strict: JSON true was coerced to 1 and went into the tree.
    value: StrictInt | StrictStr


class ObjectsBody(BaseModel):
    objects: list[dict] = Field(max_length=50)


@router.post("/lessons/{lesson_id}/insert")
def try_value(lesson_id: str, body: TryBody) -> dict:
    try:
        return _found(lessons.try_value(lesson_id, body.value))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/lessons/{lesson_id}/objects")
def save_objects(lesson_id: str, body: ObjectsBody) -> dict:
    try:
        return _found(lessons.save_objects(lesson_id, body.objects))
    except lessons.LessonError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/lessons/{lesson_id}/objects/{object_id}")
def delete_object(lesson_id: str, object_id: str) -> dict:
    if not lessons.delete_object(lesson_id, object_id):
        raise HTTPException(status_code=404, detail="That note doesn't exist any more.")
    return {"deleted": True}


@router.delete("/lessons/{lesson_id}/branches/{branch_id}")
def delete_branch(lesson_id: str, branch_id: str) -> dict:
    if not lessons.delete_branch(lesson_id, branch_id):
        raise HTTPException(status_code=404, detail="That answer doesn't exist any more.")
    return {"deleted": True}


@router.delete("/lessons/{lesson_id}")
def delete_lesson(lesson_id: str) -> dict:
    if not lessons.delete(lesson_id):
        raise HTTPException(status_code=404, detail="That lesson doesn't exist any more.")
    return {"deleted": True}


# ── review (study/review.py) ─────────────────────────────────────────────────
class ReviewAnswerBody(BaseModel):
    seed: StrictInt = Field(ge=0, le=review.SEEDS)
    choice: StrictInt | None = None      # None: "I don't know"


class TypedBody(BaseModel):
    typed: str = Field(default="", max_length=review.TYPED_MAX_CHARS * 2)


class GradeBody(BaseModel):
    knew: bool


def _reviewed(work, *args) -> dict:
    try:
        return work(*args)
    except review.ReviewError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="That question is gone. Its lesson may have been "
                                                    "deleted. Skip it to carry on.") from exc


@router.get("/review")
def review_overview() -> dict:
    """What is due today, for the home and each course. Lessons finished since last time are taken in first, and
    `writing` says how many are still having questions written."""
    writing = review.catch_up()
    return {**review.overview(), "writing": writing}


@router.get("/review/session")
def review_session(course_id: str | None = None, lesson_id: str | None = None, ahead: bool = False) -> dict:
    """The next round of questions. `writing` as in /review: a lesson just finished may
    still be having its questions written."""
    writing = review.catch_up()
    return {**_reviewed(lambda: review.session(course_id, lesson_id=lesson_id, ahead=ahead)), "writing": writing}


@router.post("/review/cards/{card_id}/answer")
def review_answer(card_id: str, body: ReviewAnswerBody) -> dict:
    """Mark a choice, and say when the question comes back. No choice means "I don't know"."""
    return _reviewed(review.answer, card_id, body.seed, body.choice)


@router.post("/review/cards/{card_id}/reveal")
def review_reveal(card_id: str, body: TypedBody) -> dict:
    """The answer to a question asked from memory. Nothing is saved yet."""
    return _reviewed(review.reveal, card_id, body.typed)


@router.post("/review/cards/{card_id}/judge")
def review_judge(card_id: str, body: TypedBody) -> dict:
    """What the model makes of a typed answer; the learner still decides.
    Plain def: a model call, on the thread pool. The screen shows the answer
    from /reveal meanwhile and never waits on this."""
    return _reviewed(review.judge, card_id, body.typed)


@router.post("/review/cards/{card_id}/grade")
def review_grade(card_id: str, body: GradeBody) -> dict:
    """Whether the learner says they knew it."""
    return _reviewed(review.grade, card_id, body.knew)


@router.post("/review/answers/{review_id}/guessed")
def review_guessed(review_id: str) -> dict:
    """Take back a right answer that was a guess."""
    return _reviewed(review.guessed, review_id)


@router.delete("/review/cards/{card_id}")
def review_remove(card_id: str) -> dict:
    """Never ask a question again."""
    if not review.remove(card_id):
        raise HTTPException(status_code=404, detail="That question is already gone.")
    return {"deleted": True}


@router.post("/review/cards/{card_id}/restore")
def review_restore(card_id: str) -> dict:
    """Bring back a question that was put away."""
    if not review.restore(card_id):
        raise HTTPException(status_code=404, detail="That question is still there, or its lesson was deleted.")
    return {"deleted": False}
