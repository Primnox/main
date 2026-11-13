"""HTTP for links between items, and the day at a glance that ties them together."""
from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request

from . import service

router = APIRouter()


def _fail(exc: Exception):
    raise HTTPException(status_code=404 if str(exc).startswith("There is no ") else 400, detail=str(exc))


@router.get("/links")
def linked(id: str) -> dict:
    try:
        return {"items": service.linked(id)}
    except service.LinkError as exc:
        _fail(exc)


@router.get("/links/search")
def search(q: str = "", limit: int = 12) -> dict:
    return {"items": service.search(q, max(1, min(limit, 50)))}


@router.post("/links")
async def link(request: Request) -> dict:
    body = await request.json()
    try:
        return service.link(body.get("a"), body.get("b"))
    except service.LinkError as exc:
        _fail(exc)


@router.delete("/links")
def unlink(a: str, b: str) -> dict:
    return {"removed": service.unlink(a, b)}


@router.get("/today")
def today() -> dict:
    """Today across the calendar, tasks and reminders, for the home screen."""
    from ..agenda import reminders, service as agenda, tasks
    now = agenda.local_now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    events = agenda.combined(start, start + timedelta(days=1))
    due = tasks.query("today", now=now)
    for t in due:
        t["overdue"] = tasks.overdue(t, now)
    upcoming = [r for r in reminders.query("pending") if r["fire_at"] < int((start + timedelta(days=1)).timestamp() * 1000)]
    return {"date": start.date().isoformat(), "events": events["events"], "google": events["google"],
            "tasks": due, "reminders": upcoming[:5], "alerts": reminders.query("alerts")[:5]}
