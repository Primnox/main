"""HTTP routes for how Code is set up and looked back on: extra folders, output
styles, fewer questions, import, doctor, insights and batches."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from . import batch, dirs, doctor, hooks, importer, insights, project, sessions, styles

router = APIRouter()


def _folder(conversation_id: str) -> Path:
    folder = sessions.folder_for(conversation_id)
    if folder is None:
        raise HTTPException(status_code=404, detail="That Code session no longer exists.")
    return folder


async def _body(request: Request) -> dict:
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        raise HTTPException(status_code=400, detail="The request body is not valid JSON.")
    return body if isinstance(body, dict) else {}


# ── Extra folders ────────────────────────────────────────────────────────────
def _dirs(conversation_id: str) -> dict:
    return {"folders": [{"folder": d, "exists": Path(d).is_dir()} for d in dirs.listed(conversation_id)]}


@router.get("/code/sessions/{conversation_id}/dirs")
async def session_dirs(conversation_id: str) -> dict:
    """The other folders this session may read and change."""
    _folder(conversation_id)
    return await run_in_threadpool(_dirs, conversation_id)


@router.post("/code/sessions/{conversation_id}/dirs")
async def add_session_dir(conversation_id: str, request: Request) -> dict:
    """{folder}: let this session work there too."""
    _folder(conversation_id)
    body = await _body(request)
    try:
        await run_in_threadpool(dirs.add, conversation_id, str(body.get("folder") or ""))
    except sessions.FolderError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await run_in_threadpool(_dirs, conversation_id)


@router.delete("/code/sessions/{conversation_id}/dirs")
async def remove_session_dir(conversation_id: str, folder: str) -> dict:
    _folder(conversation_id)
    await run_in_threadpool(dirs.remove, conversation_id, folder)
    return await run_in_threadpool(_dirs, conversation_id)


# ── Output styles ────────────────────────────────────────────────────────────
@router.get("/code/sessions/{conversation_id}/style")
async def session_style(conversation_id: str) -> dict:
    """How Primnox answers here, and the styles there are."""
    return await run_in_threadpool(styles.summary, _folder(conversation_id))


@router.put("/code/sessions/{conversation_id}/style")
async def set_session_style(conversation_id: str, request: Request) -> dict:
    folder = _folder(conversation_id)
    body = await _body(request)
    try:
        await run_in_threadpool(styles.choose, folder, str(body.get("style") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await run_in_threadpool(styles.summary, folder)


# ── Fewer questions ──────────────────────────────────────────────────────────
@router.get("/code/sessions/{conversation_id}/allow")
async def session_allow(conversation_id: str) -> dict:
    """Commands approved by hand again and again here, and the ones already always allowed."""
    folder = _folder(conversation_id)
    return {"suggestions": await run_in_threadpool(insights.suggestions, folder), "own": hooks.own_rules(folder)}


@router.put("/code/sessions/{conversation_id}/allow")
async def set_session_allow(conversation_id: str, request: Request) -> dict:
    """{rules}: the whole list the person always allows in this project."""
    folder = _folder(conversation_id)
    body = await _body(request)
    rules = body.get("rules")
    if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
        raise HTTPException(status_code=400, detail="Send the list of rules to keep.")
    await run_in_threadpool(hooks.set_own_rules, folder, rules)
    return await session_allow(conversation_id)


# ── Doctor, insights, import ─────────────────────────────────────────────────
@router.get("/code/sessions/{conversation_id}/doctor")
async def session_doctor(conversation_id: str) -> dict:
    """What is wrong with this session's setup, and what to do about it."""
    return await run_in_threadpool(doctor.report, _folder(conversation_id), conversation_id)


@router.get("/code/insights")
async def code_insights(days: int = 30) -> dict:
    """How Code was used lately, counted on this machine."""
    return await run_in_threadpool(insights.report, days)


@router.get("/code/import")
async def code_import_scan() -> dict:
    """What other coding apps on this PC have that Primnox can use. Only looks."""
    return await run_in_threadpool(importer.scan)


@router.post("/code/import")
async def code_import(request: Request) -> dict:
    """{ids}: copy these."""
    body = await _body(request)
    ids = body.get("ids")
    if not isinstance(ids, list) or not ids:
        raise HTTPException(status_code=400, detail="Choose something to bring over first.")
    return await run_in_threadpool(importer.apply, [str(i) for i in ids])


# ── Batches ──────────────────────────────────────────────────────────────────
async def _batch(fn, *args) -> dict:
    try:
        return await run_in_threadpool(fn, *args)
    except (batch.BatchError, project.GitError, sessions.FolderError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/code/sessions/{conversation_id}/batches")
async def session_batches(conversation_id: str) -> dict:
    """The batches this session started, with how each part is doing."""
    _folder(conversation_id)
    return {"batches": await run_in_threadpool(batch.list_for, conversation_id)}


@router.post("/code/batches/{batch_id}/merge")
async def merge_batch(batch_id: str, request: Request) -> dict:
    """{conversation_id}: keep one finished part. Without it, every finished part."""
    part = (await _body(request)).get("conversation_id")
    return await (_batch(batch.merge, batch_id, str(part)) if part else _batch(batch.merge_all, batch_id))


@router.post("/code/batches/{batch_id}/discard")
async def discard_batch(batch_id: str, request: Request) -> dict:
    """{conversation_id}: throw one part away. Without it, every part that isn't merged."""
    part = (await _body(request)).get("conversation_id")
    return {"batch": await _batch(batch.discard, batch_id, str(part) if part else None)}
