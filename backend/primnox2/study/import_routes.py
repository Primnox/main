"""HTTP for the Add material screen (study/reading.py).

Its own router, beside study/routes.py, so the screen adds a file rather than
lines in a module other screens are changing too. Adding and removing a
course's files stay where they are (POST and DELETE /courses/{id}/sources);
this is the screen's view of how the reading is going, polled while it runs.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from . import reading

router = APIRouter()


@router.get("/courses/{course_id}/import")
def import_overview(course_id: str) -> dict:
    found = reading.overview(course_id)
    if found is None:
        raise HTTPException(status_code=404, detail="That course doesn't exist any more.")
    return found
