"""HTTP for the Atlas (a course's concept map) and You (mastery and habits).

A router of its own beside study/routes.py, so the screens other sessions add
to Study don't meet this one in the same file. Plain `def` handlers: building
a course's map reads its lessons and pages, and runs on the thread pool.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from . import concepts, courses, progress

router = APIRouter()


def _course(course_id: str) -> None:
    if courses.get(course_id) is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")


@router.get("/courses/{course_id}/atlas")
def atlas(course_id: str) -> dict:
    """The course's concept map. Opening it starts reading any document the
    model hasn't read for concepts yet; the map grows as it does."""
    _course(course_id)
    concepts.find_concepts(course_id)
    return concepts.course_map(course_id)


@router.post("/courses/{course_id}/atlas/find")
def find_more(course_id: str) -> dict:
    """Read the next stretch of each document a read stopped in."""
    _course(course_id)
    concepts.find_concepts(course_id, more=True)
    return concepts.course_map(course_id)


@router.get("/study/you")
def you() -> dict:
    return progress.you()
