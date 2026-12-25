"""HTTP for the to-do list: the person's side of it."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ..request_body import json_object
from . import service

router = APIRouter()


def _all() -> dict:
    return {"open": service.open_(), "settled": service.settled()}


@router.get("/todos")
def list_todos() -> dict:
    return _all()


@router.post("/todos")
async def add_todos(request: Request) -> dict:
    """{"text"}: one thing, or several on lines of their own, as a pasted list is. Or {"items": [{"text", "due"}]}, from
    the page, which has read when each is to be done by (frontend app/todo/due.ts)."""
    body = await json_object(request)
    items = body.get("items")
    texts = ([{"text": i.get("text"), "due": i.get("due")} for i in items if isinstance(i, dict) and str(i.get("text") or "").strip()]
             if isinstance(items, list) else [t for t in str(body.get("text") or "").splitlines() if t.strip()])
    if not texts:
        raise HTTPException(status_code=400, detail="Type what there is to do.")
    try:
        added = service.add(texts)
    except service.TodoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return {**_all(), "added": len(added)}


@router.patch("/todos/{todo_id}")
async def change_todo(todo_id: int, request: Request) -> dict:
    body = await json_object(request)
    text, due = body.get("text"), body.get("due")
    try:
        service.change(todo_id, state=body.get("state"), text=str(text) if text is not None else None, why=body.get("why"),
                       due=str(due) if due is not None else None)
    except service.TodoError as exc:
        raise HTTPException(status_code=404 if "any more" in str(exc) else 400, detail=str(exc)) from None
    return _all()


@router.delete("/todos/{todo_id}")
def delete_todo(todo_id: int) -> dict:
    if not service.delete(todo_id):
        raise HTTPException(status_code=404, detail="That isn't on the list any more.")
    return _all()
