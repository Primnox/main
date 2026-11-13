"""HTTP for tasks and reminders — the same stores the model's tools write.

Tasks are served under /todos: /tasks already belongs to the assistant's own
work state (v2.task_state, the task chip), which is a different thing.

A PATCH changes only the keys present in the body. `"due": null` clears a
due date, which is why presence is tested with `in` rather than by value.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from . import reminders, service, tasks

router = APIRouter()


def _fail(exc: Exception):
    missing = str(exc).startswith("There is no ")
    raise HTTPException(status_code=404 if missing else 400, detail=str(exc))


# ── tasks ────────────────────────────────────────────────────────────────────
@router.get("/todos")
def list_tasks(view: str = "open", list: str | None = None, q: str | None = None, days: int = 7) -> dict:
    try:
        found = tasks.query(view, list_name=list, text=q, days=days)
    except tasks.TaskError as exc:
        _fail(exc)
    now = service.local_now()
    found = tasks.with_subtask_counts(found)
    for t in found:
        t["overdue"] = tasks.overdue(t, now)
    return {"tasks": found, "lists": tasks.lists()}


@router.get("/todos/{task_id}/subtasks")
def list_subtasks(task_id: str) -> dict:
    if tasks.get(task_id) is None:
        _fail(tasks.TaskError(f"There is no task {task_id!r}."))
    return {"tasks": tasks.subtasks(task_id)}


@router.get("/todos/due")
def tasks_due(start: str, end: str) -> dict:
    """Unfinished tasks due in a range, for the calendar."""
    try:
        begin, finish = service.parse(start, field="start"), service.parse(end, field="end")
    except service.EventError as exc:
        _fail(exc)
    return {"tasks": tasks.due_between(begin, finish)}


@router.post("/todos")
async def create_task(request: Request) -> dict:
    body = await request.json()
    try:
        return tasks.create(body.get("title") or "", due=body.get("due"), notes=body.get("notes"),
                            priority=body.get("priority"), list_name=body.get("list"),
                            parent_id=body.get("parent_id") or None)
    except tasks.TaskError as exc:
        _fail(exc)


@router.patch("/todos/{task_id}")
async def update_task(task_id: str, request: Request) -> dict:
    body = await request.json()
    try:
        task = tasks.update(
            task_id, title=body.get("title"),
            due=body.get("due"), clear_due="due" in body and body["due"] in (None, ""),
            notes=body.get("notes"), priority=body.get("priority"),
            # null moves it back to the Inbox; an absent key leaves it alone.
            list_name=(body["list"] or "") if "list" in body else None,
        )
        if "doing" in body:
            task = tasks.set_doing(task_id, bool(body["doing"]))
        if "done" in body:
            task = tasks.set_done(task_id, bool(body["done"]))
        return task
    except tasks.TaskError as exc:
        _fail(exc)


@router.delete("/todos/{task_id}")
async def delete_task(task_id: str) -> dict:
    try:
        return tasks.delete(task_id)
    except tasks.TaskError as exc:
        _fail(exc)


@router.post("/todos/{task_id}/restore")
async def restore_task(task_id: str) -> dict:
    try:
        return tasks.restore(task_id)
    except tasks.TaskError as exc:
        _fail(exc)


# ── reminders ────────────────────────────────────────────────────────────────
@router.get("/reminders")
def list_reminders(view: str = "pending") -> dict:
    try:
        return {"reminders": reminders.query(view)}
    except reminders.ReminderError as exc:
        _fail(exc)


@router.post("/reminders")
async def create_reminder(request: Request) -> dict:
    body = await request.json()
    try:
        return reminders.create(body.get("text"), at=body.get("at"), in_minutes=body.get("in_minutes"),
                                repeat=body.get("repeat"), task_id=body.get("task_id") or None)
    except reminders.ReminderError as exc:
        _fail(exc)


@router.patch("/reminders/{reminder_id}")
async def update_reminder(reminder_id: str, request: Request) -> dict:
    body = await request.json()
    try:
        return reminders.update(reminder_id, text=body.get("text"), at=body.get("at"),
                                in_minutes=body.get("in_minutes"),
                                repeat=(body["repeat"] or "none") if "repeat" in body else None)
    except reminders.ReminderError as exc:
        _fail(exc)


@router.delete("/reminders/{reminder_id}")
async def cancel_reminder(reminder_id: str) -> dict:
    try:
        return reminders.cancel(reminder_id)
    except reminders.ReminderError as exc:
        _fail(exc)


@router.post("/reminders/{reminder_id}/dismiss")
async def dismiss_reminder(reminder_id: str) -> dict:
    try:
        return reminders.dismiss(reminder_id)
    except reminders.ReminderError as exc:
        _fail(exc)


@router.post("/reminders/{reminder_id}/snooze")
async def snooze_reminder(reminder_id: str, request: Request) -> dict:
    body = await request.json()
    try:
        return reminders.snooze(reminder_id, body.get("minutes") or 10)
    except reminders.ReminderError as exc:
        _fail(exc)
