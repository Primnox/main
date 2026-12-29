"""HTTP for the Code tab: sessions, the folder picker, and the folder's git
state and "open in" actions (project.py)."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from . import aside, background, browser, checks, dirs, engines, goals, hooks, pick, project, routes_setup, sessions, shared_memory, site
from . import tools as _tools  # noqa: F401 - registers the code_* tools

router = APIRouter()
router.include_router(routes_setup.router)
router.include_router(shared_memory.router)


@router.get("/code/sessions")
async def list_code_sessions() -> dict:
    projects = sessions.recent_projects()
    return {"sessions": sessions.list_sessions(), "recent_folders": [p["folder"] for p in projects],
            "projects": projects, "editors": await run_in_threadpool(project.editors)}


@router.get("/code/sessions/archived")
async def list_archived_code_sessions() -> dict:
    return {"sessions": await run_in_threadpool(sessions.list_sessions, 200, True)}


@router.get("/code/sessions/search")
async def search_code_sessions(q: str = "", limit: int = 20, folder: str | None = None) -> dict:
    """Sessions whose requests or replies mention every word of q."""
    from . import history
    return {"results": await run_in_threadpool(history.search, q, limit, folder)}


@router.post("/code/sessions")
async def create_code_session(request: Request) -> dict:
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        raise HTTPException(status_code=400, detail="The request body is not valid JSON.")
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Send {\"folder\": \"C:\\\\path\\\\to\\\\project\"}.")
    folder = str(body.get("folder") or "")
    mode = str(body.get("mode") or sessions.DEFAULT_MODE)
    # The branch chosen on the start screen: a new worktree starts from it;
    # without one, the folder switches to it (git refuses if that would lose
    # uncommitted work, and the refusal is said below).
    branch = str(body.get("branch") or "").strip() or None
    try:
        if branch and not body.get("worktree"):
            real = sessions._real_folder(folder)
            if (await run_in_threadpool(project.folder_branches, str(real))).get("current") != branch:
                try:
                    await run_in_threadpool(project.checkout, real, branch)
                except project.GitError:
                    raise HTTPException(status_code=400, detail=(
                        f"Couldn't switch {real.name} to {branch}. Commit or put away the changes in it first, "
                        "or turn on Worktree to work on that branch in a folder of its own."))
        if body.get("worktree"):
            # A branch of its own in a folder of its own: the session works
            # there and what is checked out in `folder` is left alone.
            real = sessions._real_folder(folder)
            folder = str(await run_in_threadpool(project.add_worktree, real, str(body.get("worktree_name") or ""), branch))
        chosen = {k: str(body[k])[:200] for k in ("model", "thinking") if isinstance(body.get(k), str)}
        return sessions.create(folder, mode, str(body.get("engine") or ""), **chosen)
    except sessions.FolderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except project.GitError as exc:
        if "not a git repository" in str(exc).lower():
            raise HTTPException(status_code=400, detail="This folder isn't a git repository, so it can't have a "
                                "worktree. Turn off “Use a new worktree”, or run git init in it first.")
        # GitError text is either our own sentence or git's last stderr line;
        # the person sees `detail` as-is, so git's own words are not passed on.
        said = str(exc)
        if said.startswith(("fatal:", "error:", "warning:")) or "\n" in said:
            said = "Git refused to make it. Check that the folder is a working git repository, then try again."
        raise HTTPException(status_code=400, detail=f"Couldn't make a worktree. {said}")


def _said(exc: Exception) -> str:
    """An error as a sentence for `detail`, which the person sees as-is. Our own
    ValueError and PluginError are already sentences; an OSError's text is
    "[Errno 13] Permission denied: 'C:\\…'", which is not."""
    if isinstance(exc, PermissionError):
        return ("Primnox isn't allowed to change that file. Check it isn't read-only or open in another "
                "program, then try again.")
    if isinstance(exc, FileNotFoundError):
        return "That file or folder isn't there any more. It may have been moved or deleted."
    if isinstance(exc, OSError):
        return "Windows couldn't read or write that file. Try again."
    return str(exc)


MAX_EVENTS = 20000


@router.get("/code/sessions/{conversation_id}/events")
def session_events(conversation_id: str) -> dict:
    """The session's stored events, for drawing it again on reopen.

    The history route carries each turn's final text and files but not the
    steps between (tool rows are event-derived, audit gap 9), and a code
    session is mostly steps: what was read, every edit's diff, each command's
    output. The events table still has them. Consecutive tokens of one turn
    are merged, which is most of the rows and none of the meaning.
    """
    if sessions.folder_for(conversation_id) is None:
        raise HTTPException(status_code=404, detail="That Code session no longer exists.")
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


@router.get("/code/folder-branches")
def folder_branches(folder: str = "") -> dict:
    """A folder's branches before a session exists (the start screen's Branch menu)."""
    return project.folder_branches(folder)


@router.post("/code/new-project")
async def new_project(request: Request) -> dict:
    """Start from scratch: a new empty folder to work in."""
    body = await _body(request)
    try:
        return {"folder": str(await run_in_threadpool(project.new_project, str(body.get("name") or "")))}
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Couldn't make a new project folder. {_said(exc)}")


@router.post("/code/pick-folder")
async def pick_folder() -> dict:
    """Blocks until the person chooses or cancels; null when they cancel."""
    try:
        return {"folder": await run_in_threadpool(pick.choose_folder)}
    except pick.CouldNotAsk as exc:
        raise HTTPException(status_code=503, detail=f"{exc} Try again, or restart Primnox.")


def _session_folder(conversation_id: str):
    folder = sessions.folder_for(conversation_id)
    if folder is None:
        raise HTTPException(status_code=404, detail="That Code session no longer exists.")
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


@router.post("/code/sessions/{conversation_id}/git/revert-hunk")
async def session_revert_hunk(conversation_id: str, request: Request) -> dict:
    """Reject one hunk of a file's uncommitted change (tracker 9.4). 409 when
    the file changed since the diff was shown: nothing is touched."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    path, hunk, seen = body.get("path"), body.get("hunk"), body.get("seen")
    if not isinstance(path, str) or not path or isinstance(hunk, bool) or not isinstance(hunk, int) \
            or not isinstance(seen, str):
        raise HTTPException(status_code=400, detail="This change can't be marked: the file, the hunk number and whether it was seen are all needed.")
    try:
        return await run_in_threadpool(project.revert_hunk, folder, path, hunk, seen)
    except project.StaleDiff as exc:
        raise HTTPException(status_code=409, detail=str(exc))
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


async def _body(request: Request) -> dict:
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        raise HTTPException(status_code=400, detail="The request body is not valid JSON.")
    return body if isinstance(body, dict) else {}


@router.patch("/code/sessions/{conversation_id}")
async def update_code_session(conversation_id: str, request: Request) -> dict:
    """The session's own settings: its mode (ask / edits / plan) and effort
    (auto / low / medium / high). Only what the body names changes: a body
    with just an effort leaves the mode alone (it used to reset it to ask)."""
    _session_folder(conversation_id)
    body = await _body(request)
    if "mode" not in body and "effort" not in body:
        raise HTTPException(status_code=400, detail="Say what to change: mode or effort.")
    try:
        # Both checked before either is stored, so a bad one changes nothing.
        if "mode" in body and str(body["mode"] or "").strip().lower() not in sessions.MODES:
            sessions.set_mode(conversation_id, str(body["mode"] or "?"))
        if "effort" in body and str(body["effort"] or "").strip().lower() not in sessions.EFFORTS:
            sessions.set_effort(conversation_id, str(body["effort"] or "?"))
        if "mode" in body:
            sessions.set_mode(conversation_id, str(body["mode"]))
        if "effort" in body:
            sessions.set_effort(conversation_id, str(body["effort"]))
    except sessions.FolderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"id": conversation_id, "mode": sessions.mode_for(conversation_id),
            "effort": sessions.effort_for(conversation_id)}


# ── Who does the work (engines.py) ───────────────────────────────────────────
@router.get("/code/engines")
async def list_engines(fresh: bool = False) -> dict:
    """The agents that can work in a Code session besides Primnox itself, and whether each is installed and signed in.
    On a thread: asking starts the program."""
    return {"engines": await run_in_threadpool(engines.choices, fresh)}


def _known_engine(name: str) -> str:
    if name not in engines.NAMES:
        raise HTTPException(status_code=404, detail="Primnox doesn't know that agent. Choose Primnox, Antigravity or Claude Code.")
    return name


@router.get("/code/engines/{engine}/options")
async def engine_offers(engine: str, ask: bool = False) -> dict:
    """The models and thinking levels it offers, before there is a session. `ask` starts it to find out."""
    try:
        return await run_in_threadpool(engines.offers, _known_engine(engine), ask)
    except engines.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/code/engines/{engine}/sign-in")
async def sign_in_engine(engine: str) -> dict:
    """The agent opens its maker's own sign-in page. Nothing of it passes through Primnox."""
    try:
        await run_in_threadpool(engines.sign_in, _known_engine(engine))
    except engines.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return {"opened": True}


@router.post("/code/engines/{engine}/install")
async def install_engine(engine: str) -> dict:
    """A terminal window running its maker's installer."""
    from ..settings import cli_connections
    _known_engine(engine)
    try:
        await run_in_threadpool(cli_connections._open_terminal, engines.install_command(engine))
    except cli_connections.CliError as exc:
        raise HTTPException(status_code=502, detail=exc.message)
    return {"opened": True}


@router.get("/code/sessions/{conversation_id}/engine")
async def session_engine(conversation_id: str, ask: bool = False) -> dict:
    """Who works in this session, with the models and thinking levels it offers. `ask` starts it to find out."""
    _session_folder(conversation_id)
    try:
        return await run_in_threadpool(engines.options, conversation_id, ask)
    except engines.EngineError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.patch("/code/sessions/{conversation_id}/engine")
async def set_session_engine(conversation_id: str, request: Request) -> dict:
    """Choose its model or thinking level: {"option": "model", "value": "…"}."""
    _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(engines.choose, conversation_id, str(body.get("option") or ""), str(body.get("value") or ""))
    except engines.EngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/commands")
async def session_commands(conversation_id: str) -> dict:
    """The project's own slash commands (.claude/commands, skills; see coding/commands.py)."""
    from . import commands as _commands
    folder = _session_folder(conversation_id)
    return {"commands": await run_in_threadpool(_commands.project_commands, folder)}


@router.get("/code/sessions/{conversation_id}/files")
async def session_files(conversation_id: str, q: str = "", limit: int = 50) -> dict:
    """Files in the folder matching `q`, for quick open and @-mentions."""
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(project.list_files, folder, q, max(1, min(limit, 200)), dirs.roots(conversation_id))


@router.get("/code/sessions/{conversation_id}/file")
async def session_file(conversation_id: str, path: str) -> dict:
    """One file's text, for the preview (read-only)."""
    folder = _session_folder(conversation_id)
    try:
        return await run_in_threadpool(project.read_file, folder, path, dirs.roots(conversation_id))
    except project.PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/code/sessions/{conversation_id}/page")
async def session_page(conversation_id: str, request: Request) -> dict:
    """An address on this PC for a web page in the folder, to look at beside the session."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    try:
        return {"url": await run_in_threadpool(site.address, folder, str(body.get("path") or ""))}
    except site.NotAPage as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Couldn't open the page. {_said(exc)}")


# ── The browser beside the session (browser.py) ──────────────────────────────
@router.get("/code/sessions/{conversation_id}/browser")
def session_browser(conversation_id: str) -> dict:
    """Whether there is one to have on this computer, and what is open in it."""
    _session_folder(conversation_id)
    live = browser.get(conversation_id)
    return live.state(live.frame_n) if live else {"can": browser.can(), "open": False}


class _NoPictures(logging.Filter):
    """The pane asks for the next picture up to sixty times a second: a line each would be all the log is."""

    def filter(self, record: logging.LogRecord) -> bool:
        path = record.args[2] if isinstance(record.args, tuple) and len(record.args) > 2 else ""
        return not re.search(r"^/code/sessions/[^/]+/browser/(live|hands)\b", str(path))


logging.getLogger("uvicorn.access").addFilter(_NoPictures())


@router.get("/code/sessions/{conversation_id}/browser/live")
async def watch_session_browser(conversation_id: str, after: int = -1, have: int = -1, width: int = 0, height: int = 0, ratio: float = 1.0) -> dict:
    """What it shows in a pane of this size: answered as soon as something is different from `after`, with the
    picture when it isn't the one the pane has. The next question is the pane's sign that it is still there."""
    live = browser.get(conversation_id)
    if live is None:
        _session_folder(conversation_id)
        return {"can": browser.can(), "open": False}
    live.viewers += 1
    try:
        if width > 0 and height > 0:
            await run_in_threadpool(live.watch, width, height, ratio)
        ends = time.monotonic() + 8.0
        while live.tick == after and not live.dead and time.monotonic() < ends:
            await asyncio.sleep(0.015)
    except browser.PageError:
        pass                                    # it closed, or the page is busy: what is known is still said
    finally:
        live.viewers -= 1
        live.last_seen = time.monotonic()
    return live.state(have)


@router.post("/code/sessions/{conversation_id}/browser")
async def use_session_browser(conversation_id: str, request: Request) -> dict:
    """The bar above the page: an address, back, forward, reload, an answer to what the page asks, or close."""
    _session_folder(conversation_id)
    body = await _body(request)
    do = str(body.get("do") or "")

    def act() -> dict:
        if do == "close":
            browser.close(conversation_id)
            return {"can": browser.can(), "open": False}
        live = browser.open_for(conversation_id) if do == "open" else browser.get(conversation_id)
        if live is None:
            raise browser.PageError("The browser has closed. Type an address to open it again.")
        live.touched = True
        if do == "open":
            live.go(str(body.get("url") or "")[:4000])
        elif do == "answer":
            live.reply(bool(body.get("yes")), str(body.get("text") or "")[:4000])
        elif do in ("back", "forward", "reload"):
            live.move(do)
        else:
            raise browser.PageError("The browser can’t do that.")
        return live.state(live.frame_n)

    try:
        return await run_in_threadpool(act)
    except (browser.PageError, browser.NoBrowser) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/code/sessions/{conversation_id}/browser/hands")
async def hands_on_session_browser(conversation_id: str, request: Request) -> dict:
    """The person's own clicks and keys on the page, in order."""
    live = browser.get(conversation_id)
    if live is None:
        raise HTTPException(status_code=404, detail="The browser has closed. Type an address to open it again.")
    events = (await _body(request)).get("events")
    try:
        return await run_in_threadpool(live.hands, [e for e in events if isinstance(e, dict)] if isinstance(events, list) else [])
    except browser.PageError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/instructions")
def session_instructions(conversation_id: str) -> dict:
    """Which instructions file the folder gives Primnox, if any."""
    folder = _session_folder(conversation_id)
    found = _tools.project_instructions(folder)
    every = _tools.project_instructions_all(folder)
    return {"file": found[0] if found else None, "candidates": list(_tools.INSTRUCTION_FILES),
            "files": [{"name": name, "chars": len(text)} for name, text in every],
            "limit": _tools.MAX_INSTRUCTIONS_CHARS}


@router.post("/code/sessions/{conversation_id}/remember")
async def session_remember(conversation_id: str, request: Request) -> dict:
    """"# use pnpm, not npm": one line added to the project's instructions file."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    try:
        name = await run_in_threadpool(_tools.remember, folder, str(body.get("text") or ""),
                                       str(body.get("scope") or "project"))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=_said(exc))
    return {"file": name}


def run_typed_command(conversation_id: str, command: str) -> dict:
    """`!npm test`: a command the person typed, run in the project as it is, and
    kept in the conversation as an exchange of its own so the next request can
    use its output. No model is asked, and nothing is approved: the person typed
    it, as in the Terminal pane. Claude Code's `!` does the same."""
    from ..chat import turns
    from ..storage import db
    from ..tools.registry import ToolContext

    command = command.strip()
    if not command:
        raise ValueError("Type a command after the !, like !npm test.")
    busy = db.connect().execute(
        "SELECT 1 FROM turns WHERE conversation_id = ? AND status NOT IN ('completed','failed','cancelled')",
        (conversation_id,)).fetchone()
    if busy:
        raise ValueError("Primnox is still working on a request here. Wait for it, or run the command "
                         "in the Terminal pane.")
    turn = turns.create_turn(conversation_id, f"!{command}")
    ctx = ToolContext(conversation_id=conversation_id, turn_id=turn["turn_id"])
    try:
        result = _tools._run({"command": command}, ctx)
    except _tools.Refused as exc:
        result = {"status": "error", "summary": str(exc), "output": ""}
    output = str(result.get("output") or "").rstrip()
    text = (f"Ran `{command}` ({result.get('summary', '')}):\n\n```\n{output or '(no output)'}\n```")
    turns.complete(turn["turn_id"], text)
    return {"turn_id": turn["turn_id"], "status": result.get("status", "success"),
            "summary": result.get("summary", ""), "exit_code": result.get("exit_code")}


@router.get("/code/sessions/{conversation_id}/status-line")
def session_status_line(conversation_id: str) -> dict:
    """The person's own status line for this session (coding/status_line.py)."""
    from . import status_line
    return status_line.render(conversation_id)


@router.post("/code/sessions/{conversation_id}/shell")
async def session_shell(conversation_id: str, request: Request) -> dict:
    _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(run_typed_command, conversation_id, str(body.get("command") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=_said(exc))


@router.get("/code/sessions/{conversation_id}/memory")
async def session_memory(conversation_id: str, scope: str = "project") -> dict:
    """The instructions file "#" writes to (scope=project), or the person's own
    file for every project (scope=user), whole, for the memory editor."""
    folder = _session_folder(conversation_id)
    try:
        return await run_in_threadpool(_tools.read_memory, folder, scope)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=_said(exc))


@router.put("/code/sessions/{conversation_id}/memory")
async def set_session_memory(conversation_id: str, request: Request) -> dict:
    folder = _session_folder(conversation_id)
    body = await _body(request)
    if not isinstance(body.get("text"), str):
        raise HTTPException(status_code=400, detail="Send the file's text.")
    try:
        return await run_in_threadpool(_tools.write_memory, folder, body["text"],
                                       str(body.get("scope") or "project"))
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=_said(exc))


@router.get("/code/sessions/{conversation_id}/check")
async def session_check(conversation_id: str) -> dict:
    """The command that checks this project after changes, and ones it already has."""
    folder = _session_folder(conversation_id)
    return {"command": checks.get(folder), "suggestions": await run_in_threadpool(checks.suggestions, folder)}


@router.put("/code/sessions/{conversation_id}/check")
async def set_session_check(conversation_id: str, request: Request) -> dict:
    """Set it (for the folder, so every session there uses it); empty turns it off."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    try:
        return {"command": checks.set_command(folder, str(body.get("command") or ""))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/hooks")
async def session_hooks(conversation_id: str) -> dict:
    """The permission rules and hooks in force for this project, and any from
    its own files that wait for the person's approval."""
    return await run_in_threadpool(hooks.summary, _session_folder(conversation_id))


@router.post("/code/sessions/{conversation_id}/hooks/trust")
async def trust_session_hooks(conversation_id: str) -> dict:
    """Approve what the project's settings files currently add."""
    folder = _session_folder(conversation_id)
    await run_in_threadpool(hooks.trust, folder)
    return await run_in_threadpool(hooks.summary, folder)


@router.delete("/code/sessions/{conversation_id}/hooks/trust")
async def revoke_session_hooks(conversation_id: str) -> dict:
    folder = _session_folder(conversation_id)
    await run_in_threadpool(hooks.revoke, folder)
    return await run_in_threadpool(hooks.summary, folder)


@router.get("/code/sessions/{conversation_id}/goal")
async def session_goal(conversation_id: str) -> dict:
    """What the session keeps working towards (goals.py), or null."""
    _session_folder(conversation_id)
    return {"goal": goals.get(conversation_id)}


@router.put("/code/sessions/{conversation_id}/goal")
async def set_session_goal(conversation_id: str, request: Request) -> dict:
    """{condition} sets one; {resume: true} goes on with one that paused. `text` is the
    request to send, so it goes through the composer's own path and shows as the person's."""
    _session_folder(conversation_id)
    body = await _body(request)
    try:
        goal = goals.resume(conversation_id) if body.get("resume") else \
            goals.set_goal(conversation_id, str(body.get("condition") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if goal is None:
        raise HTTPException(status_code=404, detail="This session has no goal. Set one with /goal.")
    return {"goal": goal, "text": goals.request_text(goal["condition"])}


@router.delete("/code/sessions/{conversation_id}/goal")
async def clear_session_goal(conversation_id: str) -> dict:
    _session_folder(conversation_id)
    goals.clear(conversation_id)
    return {"goal": None}


@router.post("/code/sessions/{conversation_id}/aside")
async def session_aside(conversation_id: str, request: Request) -> dict:
    """/btw and /recap: an answer about the session that is not kept in it (aside.py)."""
    _session_folder(conversation_id)
    body = await _body(request)
    question = aside.RECAP if body.get("recap") else str(body.get("question") or "")
    try:
        return {"answer": await run_in_threadpool(aside.ask, conversation_id, question)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:                                        # noqa: BLE001
        from ..kernel.scheduler import _classify
        raise HTTPException(status_code=502, detail=_classify(exc)[1])


@router.get("/code/sessions/{conversation_id}/context")
async def session_context(conversation_id: str) -> dict:
    """What fills the model's window in the next request, part by part."""
    return await run_in_threadpool(aside.breakdown, conversation_id, _session_folder(conversation_id))


@router.get("/code/sessions/{conversation_id}/usage")
async def session_usage(conversation_id: str) -> dict:
    """What the session has cost so far: tokens, model and tool calls, models."""
    from . import history
    _session_folder(conversation_id)
    return await run_in_threadpool(history.usage, conversation_id)


@router.post("/code/race")
async def start_race(request: Request) -> dict:
    """{folder, prompt, models: [2-4 model profiles], mode?}: each model gets
    a worktree session of its own and the same request."""
    from . import race
    body = await _body(request)
    try:
        return await run_in_threadpool(lambda: race.start(
            str(body.get("folder") or ""), str(body.get("prompt") or ""), list(body.get("models") or []),
            str(body.get("mode") or "edits")))
    except (race.RaceError, sessions.FolderError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/race")
async def list_races(folder: str | None = None) -> dict:
    from . import race
    return {"races": await run_in_threadpool(race.list_for, folder)}


@router.get("/code/race/{race_id}")
async def race_status(race_id: str) -> dict:
    """Each attempt: its state and how much it changed."""
    from . import race
    try:
        return await run_in_threadpool(race.status, race_id)
    except race.RaceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/code/race/{race_id}/pick")
async def pick_race(race_id: str, request: Request) -> dict:
    from . import race
    body = await _body(request)
    try:
        return await run_in_threadpool(race.pick, race_id, str(body.get("conversation_id") or ""),
                                       body.get("message") or None)
    except (race.RaceError, project.GitError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/code/race/{race_id}")
async def discard_race(race_id: str) -> dict:
    from . import race
    try:
        return await run_in_threadpool(race.discard, race_id)
    except race.RaceError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/code/plugins")
async def code_plugins() -> dict:
    from . import plugins
    return {"plugins": await run_in_threadpool(plugins.list_all)}


@router.post("/code/plugins")
async def install_code_plugin(request: Request) -> dict:
    """{source: a git URL (…#branch) or a folder, subdir?}. Installed turned off."""
    from . import plugins
    body = await _body(request)
    try:
        return await run_in_threadpool(lambda: plugins.install(str(body.get("source") or ""),
                                                               subdir=body.get("subdir") or None))
    except (plugins.PluginError, OSError) as exc:
        raise HTTPException(status_code=400, detail=_said(exc))


@router.patch("/code/plugins/{name}")
async def update_code_plugin(name: str, request: Request) -> dict:
    from . import plugins
    body = await _body(request)
    try:
        if body.get("update"):
            row = await run_in_threadpool(plugins.info, name)
            return await run_in_threadpool(lambda: plugins.install(row["source"], subdir=row.get("subdir")))
        if "enabled" not in body:
            raise HTTPException(status_code=400, detail="Say enabled: true or false, or update: true.")
        return await run_in_threadpool(plugins.set_enabled, name, bool(body["enabled"]))
    except (plugins.PluginError, OSError) as exc:
        raise HTTPException(status_code=400, detail=_said(exc))


@router.delete("/code/plugins/{name}")
async def remove_code_plugin(name: str) -> dict:
    from . import plugins
    try:
        await run_in_threadpool(plugins.remove, name)
    except plugins.PluginError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"ok": True}


@router.get("/code/sessions/{conversation_id}/schedules")
async def session_schedules(conversation_id: str) -> dict:
    from . import schedules
    _session_folder(conversation_id)
    return {"schedules": await run_in_threadpool(schedules.list_for, conversation_id)}


@router.post("/code/sessions/{conversation_id}/schedules")
async def create_session_schedule(conversation_id: str, request: Request) -> dict:
    """{prompt, every: "10m"} or {prompt, watch: "src/**"}, with optional
    until (words that end it) and times. The app's /loop."""
    from . import schedules
    _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(lambda: schedules.create(
            conversation_id, str(body.get("prompt") or ""), every=body.get("every"), watch=body.get("watch"),
            until=body.get("until"), times=body.get("times"), start_now=bool(body.get("start_now"))))
    except schedules.ScheduleError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/code/schedules/{task_id}")
async def update_schedule(task_id: str, request: Request) -> dict:
    from . import schedules
    body = await _body(request)
    try:
        if body.get("run_now"):
            return await run_in_threadpool(schedules.run_now, task_id)
        return await run_in_threadpool(lambda: schedules.update(
            task_id, enabled=body.get("enabled") if "enabled" in body else None))
    except schedules.ScheduleError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/code/schedules/{task_id}")
async def delete_schedule(task_id: str) -> dict:
    from . import schedules
    if not await run_in_threadpool(schedules.delete, task_id):
        raise HTTPException(status_code=404, detail="There's no such schedule.")
    return {"ok": True}


@router.get("/code/sessions/{conversation_id}/agents")
async def session_agents(conversation_id: str) -> dict:
    """The named agents this project's sessions can hand a task to."""
    from . import agents
    folder = _session_folder(conversation_id)
    found = await run_in_threadpool(agents.load_agents, folder)
    return {"agents": [{"name": a.name, "description": a.description, "tools": list(a.tools),
                        "acts": a.acts, "source": a.source, "unknown_tools": a.unknown_tools}
                       for a in found.values()],
            "folders": list(agents.AGENT_DIRS)}


@router.get("/code/sessions/{conversation_id}/worktree")
async def session_worktree(conversation_id: str) -> dict:
    """For a session in a worktree: its branch, the main folder, how far apart."""
    folder = _session_folder(conversation_id)
    return {"worktree": await run_in_threadpool(project.worktree_info, folder)}


@router.post("/code/sessions/{conversation_id}/worktree/merge")
async def merge_session_worktree(conversation_id: str) -> dict:
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(_git_call, project.merge_worktree, folder)


@router.delete("/code/sessions/{conversation_id}/worktree")
async def remove_session_worktree(conversation_id: str, delete_branch: bool = False, force: bool = False) -> dict:
    """Remove the worktree (and its branch, when asked). The session is
    archived with it: its folder no longer exists."""
    folder = _session_folder(conversation_id)
    out = await run_in_threadpool(_git_call, project.remove_worktree, folder, delete_branch, force)
    try:
        from ..chat import turns
        turns.archive_conversation(conversation_id)
    except Exception:
        pass
    return out


@router.get("/code/sessions/{conversation_id}/mcp")
async def session_mcp(conversation_id: str) -> dict:
    """The session's MCP servers: each one's state and tools, and the
    project's own servers that wait for the person's approval."""
    from ..mcp import manager as mcp_servers
    folder = _session_folder(conversation_id)
    await run_in_threadpool(mcp_servers.ensure, folder, 0)
    return await run_in_threadpool(mcp_servers.status, folder)


@router.post("/code/sessions/{conversation_id}/mcp/trust")
async def trust_session_mcp(conversation_id: str) -> dict:
    """Approve the servers the project's .mcp.json names, as it is now."""
    from ..mcp import manager as mcp_servers
    folder = _session_folder(conversation_id)
    await run_in_threadpool(mcp_servers.trust, folder)
    await run_in_threadpool(mcp_servers.ensure, folder)
    return await run_in_threadpool(mcp_servers.status, folder)


@router.delete("/code/sessions/{conversation_id}/mcp/trust")
async def revoke_session_mcp(conversation_id: str) -> dict:
    from ..mcp import manager as mcp_servers
    folder = _session_folder(conversation_id)
    await run_in_threadpool(mcp_servers.revoke, folder)
    return await run_in_threadpool(mcp_servers.status, folder)


@router.post("/code/sessions/{conversation_id}/mcp/{name}/restart")
async def restart_session_mcp(conversation_id: str, name: str) -> dict:
    from ..mcp import manager as mcp_servers
    folder = _session_folder(conversation_id)
    await run_in_threadpool(mcp_servers.restart, folder, name)
    return await run_in_threadpool(mcp_servers.status, folder)


def _git_call(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except (project.GitError, project.PathError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/git/branches")
async def session_branches(conversation_id: str) -> dict:
    folder = _session_folder(conversation_id)
    return {**await run_in_threadpool(_git_call, project.branches, folder), **project.tools()}


@router.get("/code/sessions/{conversation_id}/git/commits")
async def session_commits(conversation_id: str, limit: int = 30) -> dict:
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(_git_call, project.commits, folder, limit)


@router.post("/code/sessions/{conversation_id}/git/checkout")
async def session_checkout(conversation_id: str, request: Request) -> dict:
    folder = _session_folder(conversation_id)
    body = await _body(request)
    return await run_in_threadpool(_git_call, project.checkout, folder, str(body.get("branch") or ""),
                                   bool(body.get("create")))


@router.post("/code/sessions/{conversation_id}/git/init")
async def session_git_init(conversation_id: str) -> dict:
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(_git_call, project.init_repo, folder)


@router.post("/code/sessions/{conversation_id}/git/commit")
async def session_commit(conversation_id: str, request: Request) -> dict:
    folder = _session_folder(conversation_id)
    body = await _body(request)
    paths = body.get("paths")
    paths = [str(p) for p in paths] if isinstance(paths, list) and paths else None
    return await run_in_threadpool(_git_call, project.commit, folder, str(body.get("message") or ""), paths)


@router.post("/code/sessions/{conversation_id}/git/draft-message")
async def session_draft_message(conversation_id: str, request: Request) -> dict:
    """A commit message for the uncommitted change (coding/commit_message.py).
    A suggestion only: nothing is committed."""
    from . import commit_message
    folder = _session_folder(conversation_id)
    body = await _body(request)
    paths = body.get("paths")
    paths = [str(p) for p in paths] if isinstance(paths, list) and paths else None
    return await run_in_threadpool(_git_call, commit_message.draft, folder, paths,
                                   conversation_id=conversation_id)


@router.post("/code/sessions/{conversation_id}/git/draft-pr")
async def session_draft_pr(conversation_id: str) -> dict:
    """A pull request title and description for the branch
    (coding/pr_message.py). A suggestion only: nothing is opened."""
    from . import pr_message
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(_git_call, pr_message.draft, folder, conversation_id=conversation_id)


@router.post("/code/sessions/{conversation_id}/git/push")
async def session_push(conversation_id: str) -> dict:
    folder = _session_folder(conversation_id)
    return await run_in_threadpool(_git_call, project.push, folder)


@router.post("/code/sessions/{conversation_id}/git/pr")
async def session_pr(conversation_id: str, request: Request) -> dict:
    folder = _session_folder(conversation_id)
    body = await _body(request)
    return await run_in_threadpool(_git_call, project.create_pr, folder, str(body.get("title") or ""),
                                   str(body.get("body") or ""), bool(body.get("draft")))


@router.post("/code/sessions/{conversation_id}/terminal")
async def session_terminal(conversation_id: str, request: Request) -> dict:
    """Run a command the person typed in the session's folder."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(project.run_command, folder, str(body.get("command") or ""))
    except project.PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/code/sessions/{conversation_id}/open-file")
async def session_open_file(conversation_id: str, request: Request) -> dict:
    """Open a file of the folder in VS Code at a line."""
    folder = _session_folder(conversation_id)
    body = await _body(request)
    line = body.get("line")
    try:
        await run_in_threadpool(project.open_file, folder, str(body.get("path") or ""),
                                int(line) if isinstance(line, (int, float, str)) and str(line).isdigit() else None,
                                dirs.roots(conversation_id))
    except project.PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True}


@router.get("/code/sessions/{conversation_id}/rules")
async def session_rules(conversation_id: str) -> dict:
    """Commands this session runs without asking."""
    _session_folder(conversation_id)
    return {"rules": sessions.command_rules(conversation_id)}


@router.delete("/code/sessions/{conversation_id}/rules")
async def delete_session_rule(conversation_id: str, prefix: str) -> dict:
    _session_folder(conversation_id)
    sessions.remove_command_rule(conversation_id, prefix)
    return {"rules": sessions.command_rules(conversation_id)}


@router.get("/code/sessions/{conversation_id}/rewind")
async def rewind_preview(conversation_id: str, turn_id: str) -> dict:
    """What rewinding to `turn_id` would restore, and which files changed since."""
    from . import checkpoints
    folder = _session_folder(conversation_id)
    try:
        return await run_in_threadpool(checkpoints.preview, folder, conversation_id, turn_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/code/sessions/{conversation_id}/rewind")
async def rewind_session(conversation_id: str, request: Request) -> dict:
    """Put the files Primnox changed at and after a request back as they were."""
    from . import checkpoints
    folder = _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(checkpoints.rewind, folder, conversation_id,
                                       str(body.get("turn_id") or ""), bool(body.get("force")))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/checkpoints")
def session_checkpoints(conversation_id: str) -> dict:
    """Which requests changed files that can be rewound."""
    from . import checkpoints
    _session_folder(conversation_id)
    return {"turns": checkpoints.turns_with_changes(conversation_id)}


@router.post("/code/sessions/{conversation_id}/fork")
async def fork_session(conversation_id: str, request: Request) -> dict:
    """A new session carrying this one's conversation, up to a request or all of it."""
    _session_folder(conversation_id)
    body = await _body(request)
    try:
        return await run_in_threadpool(sessions.fork, conversation_id, body.get("turn_id") or None)
    except sessions.FolderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.websocket("/code/sessions/{conversation_id}/pty")
async def session_pty(ws: WebSocket, conversation_id: str) -> None:
    """The session's terminal (coding/pty.py), as a websocket.

    `?tab=` picks one of the session's terminals (1 when left out). `?program=claude` opens a new one with Claude Code in it.

    Client → server: {"type": "input", "data"}, {"type": "resize", "cols", "rows"},
    {"type": "restart"}. Server → client: {"type": "output", "data"} (the first
    carries the scrollback), {"type": "exit"}, {"type": "error", "message"}.

    The origin is checked as /ws checks it (app.py): HTTP middleware does not
    run for a websocket upgrade, and this one is a shell. The terminal client
    (primnox-cli) has its own and does not get this one."""
    import asyncio
    import json as _json

    from .. import local_key
    from ..app import _CLI_ORIGINS, ALLOWED_ORIGINS
    from . import pty

    origin = ws.headers.get("origin")
    folder = sessions.folder_for(conversation_id)
    if (origin not in ALLOWED_ORIGINS or origin in _CLI_ORIGINS or folder is None
            or not local_key.allows_socket(ws.headers)):
        await ws.close(code=1008)
        return
    await ws.accept(subprotocol=local_key.chosen(ws.headers))
    try:
        tab, program = pty.check_tab(ws.query_params.get("tab") or 1), pty.check_program(ws.query_params.get("program"))
    except pty.TabError as exc:
        await ws.send_json({"type": "error", "message": str(exc)})
        await ws.close()
        return

    def _size(name: str, default: int) -> int:
        try:
            return int(ws.query_params.get(name) or default)
        except ValueError:
            return default

    try:
        term = await run_in_threadpool(pty.get, conversation_id, folder, _size("cols", 100), _size("rows", 24), False, tab, program)
    except pty.Unavailable as exc:
        await ws.send_json({"type": "error", "message": str(exc)})
        await ws.close()
        return
    except OSError as exc:
        # str(OSError) reads "[Errno 2] No such file or directory: ..."; say what failed first.
        reason = exc.strerror or str(exc)
        await ws.send_json({"type": "error", "message": f"Couldn't start the terminal: {reason}."})
        await ws.close()
        return

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    current = {"term": term}
    backlog = term.attach(loop, queue)
    if backlog:
        await ws.send_json({"type": "output", "data": backlog})
    if term.exited:
        await ws.send_json({"type": "exit"})

    async def pump() -> None:
        while True:
            kind, data = await queue.get()
            await ws.send_json({"type": kind, **({"data": data} if data else {})})

    sender = asyncio.create_task(pump())
    try:
        while True:
            msg = _json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "input":
                current["term"].write(str(msg.get("data") or ""))
            elif kind == "resize":
                current["term"].resize(int(msg.get("cols") or 0), int(msg.get("rows") or 0))
            elif kind == "restart":
                current["term"].detach(queue)
                current["term"] = await run_in_threadpool(
                    pty.get, conversation_id, folder, int(msg.get("cols") or 100), int(msg.get("rows") or 24), True, tab)
                current["term"].attach(loop, queue)
    except (WebSocketDisconnect, ValueError, RuntimeError):
        pass
    finally:
        sender.cancel()
        current["term"].detach(queue)


@router.get("/code/sessions/{conversation_id}/terminals")
async def session_terminals(conversation_id: str) -> dict:
    """The session's terminal tabs that exist now (running or exited)."""
    from . import pty

    if sessions.folder_for(conversation_id) is None:
        raise HTTPException(status_code=404, detail="That Code session no longer exists.")
    return {"tabs": pty.tabs(conversation_id), "max": pty.MAX_TABS}


@router.delete("/code/sessions/{conversation_id}/terminals/{tab}")
async def close_session_terminal(conversation_id: str, tab: str) -> dict:
    """Stop one terminal tab and whatever runs in it."""
    from . import pty

    try:
        n = pty.check_tab(tab)
    except pty.TabError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"closed": await run_in_threadpool(pty.close, conversation_id, n)}


@router.get("/code/sessions/{conversation_id}/background")
async def session_background(conversation_id: str) -> dict:
    """Commands Code left running in this session (background.py), newest first."""
    _session_folder(conversation_id)
    return {"jobs": background.jobs(conversation_id)}


@router.delete("/code/sessions/{conversation_id}/background/{job_id}")
async def stop_session_background(conversation_id: str, job_id: str, forget: bool = False) -> dict:
    """Stop one; with forget, also take it off the list."""
    _session_folder(conversation_id)
    fn = background.dismiss if forget else background.stop
    if not await run_in_threadpool(fn, conversation_id, job_id):
        raise HTTPException(status_code=404, detail="That background command has already ended or was removed.")
    return {"jobs": background.jobs(conversation_id)}


@router.get("/code/terminal")
async def terminal_support() -> dict:
    """Whether this machine can run the real terminal (pywinpty), and open Claude Code in it."""
    from . import pty
    try:
        import winpty  # type: ignore[import-not-found]  # noqa: F401
        return {"pty": True, "claude": pty.find_claude() is not None}
    except ImportError:
        return {"pty": False, "claude": False}
