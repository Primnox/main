"""HTTP for the Code tab: sessions, the folder picker, and the folder's git
state and "open in" actions (project.py)."""
from __future__ import annotations

import json
import subprocess
import sys

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from . import project, sessions
from . import tools as _tools  # noqa: F401 - registers the code_* tools

router = APIRouter()

# A native "choose folder" dialog, in its own process so a Tk window never
# shares a thread with the server. Topmost, because it opens from a request
# and would otherwise appear behind the app that asked for it.
_PICKER = (
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)\n"
    "path = filedialog.askdirectory(title='Choose a project folder for Primnox', mustexist=True)\n"
    "print(path or '')\n"
)
PICK_TIMEOUT_S = 600


@router.get("/code/sessions")
async def list_code_sessions() -> dict:
    return {"sessions": sessions.list_sessions(), "recent_folders": sessions.recent_folders(),
            "editors": await run_in_threadpool(project.editors)}


@router.post("/code/sessions")
async def create_code_session(request: Request) -> dict:
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        raise HTTPException(status_code=400, detail="The request body is not valid JSON.")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Send {\"folder\": \"C:\\\\path\\\\to\\\\project\"}.")
    try:
        return sessions.create(str(body.get("folder") or ""))
    except sessions.FolderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


MAX_EVENTS = 20000


@router.get("/code/sessions/{conversation_id}/events")
async def session_events(conversation_id: str) -> dict:
    """The session's stored events, for drawing it again on reopen.

    The history route carries each turn's final text and files but not the
    steps between (tool rows are event-derived, audit gap 9), and a code
    session is mostly steps: what was read, every edit's diff, each command's
    output. The events table still has them. Consecutive tokens of one turn
    are merged, which is most of the rows and none of the meaning.
    """
    if sessions.folder_for(conversation_id) is None:
        raise HTTPException(status_code=404, detail="no such code session")
    from ..kernel.events import bus
    from ..storage import db

    rows = db.connect().execute(
        "SELECT sequence, turn_id, kind, payload, ts FROM events WHERE conversation_id = ?"
        " ORDER BY sequence DESC LIMIT ?", (conversation_id, MAX_EVENTS)).fetchall()
    out: list[dict] = []
    for r in reversed(rows):
        try:
            payload = json.loads(r["payload"])
        except (TypeError, ValueError):
            payload = {}
        last = out[-1] if out else None
        if (r["kind"] in ("token", "thinking") and last and last["kind"] == r["kind"]
                and last["turn_id"] == r["turn_id"]):
            last["payload"]["text"] = last["payload"].get("text", "") + (payload.get("text") or "")
            last["sequence"] = r["sequence"]
            continue
        out.append({"sequence": r["sequence"], "turn_id": r["turn_id"], "kind": r["kind"],
                    "payload": payload, "ts": r["ts"], "conversation_id": conversation_id,
                    "scope": "conversation", "event_id": f"seq{r['sequence']}"})
    return {"events": out, "head": bus.head(), "truncated": len(rows) >= MAX_EVENTS}


def _pick() -> str | None:
    try:
        done = subprocess.run([sys.executable, "-I", "-c", _PICKER], capture_output=True,
                              text=True, timeout=PICK_TIMEOUT_S,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    path = (done.stdout or "").strip()
    return path.replace("/", "\\") if path else None


@router.post("/code/pick-folder")
async def pick_folder() -> dict:
    """Blocks until the person chooses or cancels; null when they cancel."""
    return {"folder": await run_in_threadpool(_pick)}


def _session_folder(conversation_id: str):
    folder = sessions.folder_for(conversation_id)
    if folder is None:
        raise HTTPException(status_code=404, detail="no such code session")
    return folder


@router.get("/code/sessions/{conversation_id}/git")
async def session_git(conversation_id: str) -> dict:
    """Branch and uncommitted files of the session's folder (read-only)."""
    return await run_in_threadpool(project.git_status, _session_folder(conversation_id))


@router.get("/code/sessions/{conversation_id}/git/diff")
async def session_git_diff(conversation_id: str, path: str) -> dict:
    """One file's uncommitted change, as a unified diff."""
    folder = _session_folder(conversation_id)
    try:
        return await run_in_threadpool(project.git_diff, folder, path)
    except project.PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/code/sessions/{conversation_id}/open")
async def open_session_folder(conversation_id: str, request: Request) -> dict:
    """Open the session's folder in File Explorer or VS Code on this PC."""
    folder = _session_folder(conversation_id)
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        raise HTTPException(status_code=400, detail="The request body is not valid JSON.")
    target = str((body or {}).get("target") or "explorer") if isinstance(body, dict) else "explorer"
    try:
        await run_in_threadpool(project.open_folder, folder, target)
    except project.PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}
