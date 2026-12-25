"""HTTP for integrations, the calendar, and notes written outside a chat.

Kept out of app.py as a router: these are three new surfaces with no state
shared with the conversation runtime, and app.py is already the file every
other change has to merge through.

The handlers that call a remote service are plain `def`, not `async def`, so
FastAPI runs them on its thread pool — a slow GitHub must not stall the
websocket that is streaming someone's reply.
"""
from __future__ import annotations

import html
import webbrowser

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from ..agenda import doing, links, service as agenda
from ..request_body import json_object
from ..workspaces import service as workspaces
from . import catalog, google
from .net import IntegrationError
from .store import NoKeyring

router = APIRouter()


def _fail(exc: Exception, status: int = 400):
    raise HTTPException(status_code=status, detail=str(exc))


# ── integrations ─────────────────────────────────────────────────────────────
@router.get("/integrations")
def list_integrations() -> dict:
    return {"integrations": catalog.list_all()}


@router.post("/integrations/{integration_id}/connect")
async def connect_integration(integration_id: str, request: Request) -> dict:
    body = await json_object(request)
    return await _run(lambda: catalog.connect(integration_id, body.get("fields") or {}))


@router.post("/integrations/{integration_id}/test")
async def test_integration(integration_id: str) -> dict:
    return await _run(lambda: catalog.test(integration_id))


@router.delete("/integrations/{integration_id}")
async def disconnect_integration(integration_id: str) -> dict:
    return await _run(lambda: catalog.disconnect(integration_id))


async def _run(fn):
    from starlette.concurrency import run_in_threadpool

    try:
        return await run_in_threadpool(fn)
    except KeyError as exc:
        _fail(IntegrationError(f"There is no integration called {exc}."), 404)
    except (IntegrationError, NoKeyring) as exc:
        _fail(exc)


@router.post("/integrations/google/authorize")
async def google_authorize(request: Request) -> dict:
    body = await json_object(request)
    # Google accepts any port on the loopback address for a Desktop client, so
    # the redirect is built from whatever port this backend is actually on.
    port = request.url.port or 4109
    redirect_uri = f"http://127.0.0.1:{port}/integrations/google/callback"
    try:
        url = google.begin(str(body.get("client_id") or ""), str(body.get("client_secret") or ""), redirect_uri)
    except IntegrationError as exc:
        _fail(exc)
    # The desktop shell has no way to open a browser from the page, and this
    # process runs on the same machine as the person signing in.
    opened = False
    if body.get("open_browser", True):
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
    return {"auth_url": url, "opened": opened, "redirect_uri": redirect_uri}


_PAGE = """<!doctype html><meta charset="utf-8"><title>Primnox</title>
<style>body{{font:15px/1.5 "Segoe UI",system-ui,sans-serif;display:grid;place-items:center;height:100vh;margin:0;
background:#f5f5f5;color:#242424}}main{{max-width:440px;padding:32px;background:#fff;border-radius:12px;
box-shadow:0 2px 8px rgba(0,0,0,.12)}}h1{{font-size:20px;margin:0 0 8px}}p{{margin:0;color:#616161}}</style>
<main><h1>{title}</h1><p>{body}</p></main>"""


@router.get("/integrations/google/callback", response_class=HTMLResponse)
def google_callback(state: str = "", code: str = "", error: str = "") -> HTMLResponse:
    if error:
        message = "Sign-in was cancelled." if error == "access_denied" else f"Google reported: {error}"
        return HTMLResponse(_PAGE.format(title="Google wasn't connected", body=html.escape(message)), status_code=400)
    try:
        account = google.complete(state, code)
    except (IntegrationError, NoKeyring) as exc:
        return HTMLResponse(_PAGE.format(title="Google wasn't connected", body=html.escape(str(exc))), status_code=400)
    return HTMLResponse(_PAGE.format(
        title="Google is connected",
        body=f"Primnox can now read Gmail, Drive and Calendar for {html.escape(account)}. You can close this tab.",
    ))


# ── calendar ─────────────────────────────────────────────────────────────────
def _gone(exc: agenda.EventError) -> None:
    """The model is told which id wasn't there; a person read "There is no Primnox calendar event 'cal_01…'."."""
    if "no Primnox calendar event" in str(exc):
        raise HTTPException(status_code=404, detail="That event no longer exists. It may have been deleted.") from None


@router.get("/calendar/events")
def calendar_events(start: str, end: str, q: str | None = None) -> dict:
    try:
        begin, finish = agenda.parse(start, field="start"), agenda.parse(end, field="end")
    except agenda.EventError as exc:
        _fail(exc)
    return agenda.combined(begin, finish, q)


@router.post("/calendar/events")
async def create_event(request: Request) -> dict:
    body = await json_object(request)
    try:
        return agenda.create(body.get("title") or "", body.get("start"), body.get("end"),
                             all_day=bool(body.get("all_day")), location=body.get("location"), notes=body.get("notes"),
                             **{k: body.get(k) for k in ("remind_minutes", "repeat", "repeat_until", "ask")})
    except agenda.EventError as exc:
        _fail(exc)


@router.patch("/calendar/events/{event_id}")
async def update_event(event_id: str, request: Request) -> dict:
    body = await json_object(request)
    if event_id.startswith("google:"):
        _fail(IntegrationError("Google Calendar events are read-only in Primnox."), 403)
    if event_id.startswith("link:"):
        _fail(IntegrationError("Primnox only reads that calendar. Change the event where you keep it."), 403)
    try:
        return agenda.update(event_id, all=bool(body.get("all")), **{k: body.get(k) for k in (
            "title", "start", "end", "all_day", "location", "notes", "remind_minutes", "repeat", "repeat_until", "ask")})
    except agenda.EventError as exc:
        _gone(exc)
        _fail(exc)


@router.delete("/calendar/events/{event_id}")
def delete_event(event_id: str, all: bool = False) -> dict:
    """`all`: every one of an event that repeats, where the id names one day of it."""
    try:
        return agenda.delete(event_id, all=all)
    except agenda.EventError as exc:
        _gone(exc)
        _fail(exc, 404)


@router.post("/calendar/links")
async def add_calendar(request: Request) -> dict:
    """Another calendar, by its link ({"url"}) or from a file ({"text"})."""
    body = await json_object(request)
    try:
        return await run_in_threadpool(links.add, str(body.get("url") or ""), text=str(body.get("text") or ""),
                                       name=str(body.get("name") or ""))
    except (links.LinkError, NoKeyring) as exc:
        _fail(exc)


@router.delete("/calendar/links/{link_id}")
def remove_calendar(link_id: str) -> dict:
    if not links.remove(link_id):
        raise HTTPException(status_code=404, detail="That calendar was already removed.")
    return {"removed": True}


@router.get("/calendar/reminders")
def reminders() -> dict:
    """The reminders to show now, when the next one is (agenda/rules.py), and what Primnox did by itself and hasn't
    said yet (agenda/doing.py)."""
    return agenda.reminders()


@router.post("/calendar/reminders/{event_id}")
async def settle_reminder(event_id: str, request: Request) -> dict:
    """The person has seen one: {"for": its start}, and "snooze": minutes to be told again."""
    body = await json_object(request)
    try:
        start, snooze = int(body.get("for") or 0), int(body.get("snooze") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="That reminder could not be read. Try again.") from None
    return {"settled": agenda.settle(event_id, start, snooze or None)}


@router.post("/calendar/ready/{event_id}")
async def settle_ready(event_id: str, request: Request) -> dict:
    """The person knows how a scheduled task went: {"turn": which run, "state": what they were told}."""
    body = await json_object(request)
    return {"settled": doing.told(event_id, str(body.get("turn") or ""), str(body.get("state") or ""))}


# ── notes ────────────────────────────────────────────────────────────────────
# A note is a workspace of kind "markdown" holding one file. Created here it has
# no origin turn — which is exactly what distinguishes it from one a chat wrote.
NOTE_PATH = "note.md"


@router.post("/workspaces")
async def create_note(request: Request) -> dict:
    body = await json_object(request)
    title = str(body.get("title") or "").strip() or "Untitled note"
    content = str(body.get("content") or "")
    result = workspaces.create("markdown", title, {NOTE_PATH: content}, summary="created in Notes")
    return workspaces.get(result["workspace_id"]) or result


@router.post("/workspaces/{workspace_id}/files")
async def save_workspace_files(workspace_id: str, request: Request) -> dict:
    body = await json_object(request)
    files = body.get("files")
    if not isinstance(files, dict) or not files or not all(isinstance(v, str) for v in files.values()):
        _fail(ValueError("There was nothing to save in that note."))
    try:
        result = workspaces.update(workspace_id, files, summary=str(body.get("summary") or "edited in Notes"))
    except KeyError as exc:
        _fail(exc, 404)
    if body.get("title") is not None and str(body["title"]).strip():
        workspaces.rename(workspace_id, str(body["title"]).strip())
    return {**result, "workspace": workspaces.get(workspace_id)}
