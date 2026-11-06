"""HTTP for the Code lab (study/lab.py).

Its own router, beside study/routes.py, so the lab adds a file rather than
lines in a module other screens are changing too. A trace is computed per
request and kept nowhere: it takes milliseconds and depends only on its input.

Input the engines refuse is a normal answer, `{"error": message}` with a 200,
because the lab shows it beside the box it was typed in; only a malformed
request is an HTTP error.
"""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import lab

router = APIRouter()


class TraceBody(BaseModel):
    program: str = Field(max_length=40)
    # A lesson's engine params ({"array": [...]}, {"nodes": [...], "edges": [...]}, ...).
    params: dict | None = None
    # What the learner typed in the lab's box; the program's example when absent.
    input: str | None = Field(default=None, max_length=400)


@router.post("/lab/trace")
def trace(body: TraceBody) -> dict:
    return lab.trace(body.program, body.params, body.input)
