"""HTTP for Practice, Review and Exam (study/practice.py, study/questions.py).

A router of its own beside study/routes.py, mounted the same way. Handlers
that call the local model (marking an answer) are plain `def`, so FastAPI
runs them on its thread pool. Exam answers are marked on a thread after
submitting; the screen polls the exam until it is done.

Review takes the learner's day as `day_start` and `day_end` (UTC ms of local
midnight before and after now), since "due today" is a local-time idea and
the backend keeps only UTC.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from . import practice, questions, service

router = APIRouter()

DAY_MS = 86_400_000


class PracticeBody(BaseModel):
    course_id: str | None = None
    lesson_ids: list[str] = Field(default_factory=list, max_length=50)
    size: int = Field(default=practice.PRACTICE_SIZE, ge=1, le=10)


class AnswerBody(BaseModel):
    question_id: str = Field(max_length=200)
    answer: str = Field(default="", max_length=8000)
    choice: int | None = Field(default=None, ge=0)


class CorrectBody(BaseModel):
    awarded: list[bool] | None = Field(default=None, max_length=10)
    verdict: str | None = None


class RateBody(BaseModel):
    rating: int = Field(ge=1, le=4)
    typed: str = Field(default="", max_length=4000)
    duration_ms: int = Field(default=0, ge=0)


class ExamBody(BaseModel):
    course_id: str = Field(max_length=200)
    minutes: int


class ExamAnswerBody(BaseModel):
    question_id: str = Field(max_length=200)
    answer: str | None = Field(default=None, max_length=8000)
    choice: int | None = Field(default=None, ge=0)
    flagged: bool | None = None


def _found(value: dict | None, what: str = "practice set") -> dict:
    if value is None:
        raise HTTPException(status_code=404, detail=f"That {what} doesn't exist any more.")
    return value


def _day(day_start: int | None, day_end: int | None) -> tuple[int, int, int]:
    now = service.now_ms()
    start = day_start if day_start is not None else now - now % DAY_MS
    end = day_end if day_end is not None else start + DAY_MS
    return now, start, end


@router.get("/practice/bank")
def get_bank(course_id: str | None = None, lesson_id: list[str] = Query(default_factory=list)) -> dict:
    """The lessons in scope and how many questions each has, starting the
    model on any it hasn't written for."""
    try:
        return {"lessons": practice.bank(course_id, lesson_id or None)}
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/practice/bank/{lesson_id}/rewrite")
def rewrite_bank(lesson_id: str) -> dict:
    return {"lessons": questions.rewrite(lesson_id)}


@router.post("/practice/sessions")
def start_practice(body: PracticeBody) -> dict:
    """A practice set, or `session: null` with the bank's state when no
    questions are ready yet."""
    try:
        session = practice.start_practice(body.course_id, body.lesson_ids or None, size=body.size)
        bank = practice.bank(body.course_id, body.lesson_ids or None)
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"session": session, "bank": bank}


@router.get("/practice/sessions/{session_id}")
def get_practice(session_id: str) -> dict:
    return _found(practice.session_view(session_id))


@router.post("/practice/sessions/{session_id}/answer")
def answer_practice(session_id: str, body: AnswerBody) -> dict:
    """Plain def: marking a written answer is a model call."""
    try:
        return _found(practice.answer_practice(session_id, body.question_id, answer=body.answer, choice=body.choice))
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/practice/answers/{answer_id}/mark")
def correct_mark(answer_id: str, body: CorrectBody) -> dict:
    try:
        return _found(practice.correct_mark(answer_id, awarded=body.awarded, verdict=body.verdict), "answer")
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/reviews")
def get_reviews(day_start: int | None = None, day_end: int | None = None) -> dict:
    return practice.review_state(*_day(day_start, day_end))


@router.get("/reviews/summary")
def get_review_summary(day_start: int | None = None, day_end: int | None = None) -> dict:
    return practice.summary(*_day(day_start, day_end))


@router.post("/reviews/{question_id}")
def rate_card(question_id: str, body: RateBody) -> dict:
    try:
        return practice.rate(question_id, body.rating, typed=body.typed, duration_ms=body.duration_ms)
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/exams")
def list_exams(course_id: str) -> dict:
    return {"exams": practice.list_exams(course_id), "lengths": list(practice.EXAM_LENGTHS)}


@router.post("/exams")
def start_exam(body: ExamBody) -> dict:
    try:
        return practice.start_exam(body.course_id, body.minutes)
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/exams/{exam_id}")
def get_exam(exam_id: str) -> dict:
    return _found(practice.exam_view(exam_id), "exam")


@router.post("/exams/{exam_id}/answer")
def save_exam_answer(exam_id: str, body: ExamAnswerBody) -> dict:
    try:
        return _found(practice.save_exam_answer(exam_id, body.question_id, answer=body.answer, choice=body.choice,
                                                flagged=body.flagged), "exam")
    except practice.PracticeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/exams/{exam_id}/submit")
def submit_exam(exam_id: str) -> dict:
    return _found(practice.submit_exam(exam_id), "exam")
