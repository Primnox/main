"""Batch: one large change split into parts that don't touch each other, each done in a
worktree session of its own at the same time (Claude Code's /batch).

The session's model reads the project and proposes the parts by calling code_batch. The
person sees them all on one card and nothing starts before they agree. Each part is then an
ordinary Code session they can open, correct or continue; a finished one is committed on its
branch and merged into the folder's branch when the person says so, never by itself.

The app's request pool decides how many work at once; the others wait their turn.
Kept as a small JSON record in the app's data, like a race (race.py).
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .. import paths
from ..ids import new_id
from . import project, race, sessions

MIN_PARTS, MAX_PARTS = 2, 20
MAX_TASK = 6000
DONE = ("completed", "cancelled", "failed")
_lock = threading.RLock()


class BatchError(ValueError):
    pass


def _file() -> Path:
    return paths.root() / "code_batches.json"


def _load() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def parts_of(raw) -> list[dict]:
    """The parts as given by the model, checked."""
    parts = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title, task = (" ".join(str(item.get("title") or "").split()), str(item.get("task") or "").strip())
        if not task:
            continue
        parts.append({"title": (title or task.splitlines()[0])[:80], "task": task[:MAX_TASK]})
    if not MIN_PARTS <= len(parts) <= MAX_PARTS:
        raise BatchError(f"Give {MIN_PARTS} to {MAX_PARTS} parts, each {{\"title\", \"task\"}}. For one part, just do it here.")
    return parts


def check_repo(folder: Path) -> int:
    """How many files have changes a part wouldn't see. Raises when parts can't have worktrees."""
    try:
        project._run_git(folder, "rev-parse", "HEAD")
        return len(project._run_git(folder, "status", "--porcelain").splitlines())
    except project.GitError:
        raise BatchError("A batch needs a git repository with at least one commit, so each part gets a folder of its own.")


def _request(part: dict, others: list[str], goal: str) -> str:
    return (f"{part['task']}\n\nThis is one part of a larger change: {goal}\nOther sessions are doing the other parts "
            "at the same time, each in its own copy of the project:\n" + "\n".join(f"- {t}" for t in others)
            + "\n\nDo only this part, and leave what belongs to another part alone. Check it as this project is checked. "
              "Do not commit, push or merge: that happens when the person accepts it. Say at the end what you changed, "
              "and anything another part needs to know.")


def start(conversation_id: str, goal: str, parts: list[dict]) -> dict:
    from ..chat import turns
    from ..kernel import scheduler
    from ..storage import db
    folder = sessions.folder_for(conversation_id)
    if folder is None:
        raise BatchError("That Code session no longer exists.")
    parts = parts_of(parts)
    check_repo(folder)
    goal = " ".join((goal or "").split())[:500] or "a change across the project"
    batch_id = new_id("batch")
    made: list[dict] = []
    try:
        for i, part in enumerate(parts, start=1):
            wt = project.add_worktree(folder, f"batch-{batch_id[-6:]}-{i}")
            made.append({"title": part["title"], "folder": str(wt), "state": "open", "conversation_id": None, "branch": None})
            row = sessions.create(str(wt), "edits")
            with db.tx() as c:
                c.execute("UPDATE conversations SET title = ? WHERE id = ?", (part["title"], row["id"]))
            made[-1].update(conversation_id=row["id"], branch=project.worktree_info(wt)["branch"])
        # Every part has its folder before any starts: one that can't be made
        # stops the batch while there is still nothing to undo but folders.
        for part, unit in zip(parts, made):
            text = _request(part, [p["title"] for p in parts if p is not part], goal)
            turn = turns.create_turn(unit["conversation_id"], text)
            scheduler.enqueue(turn["turn_id"], "chat.reply",
                              {"conversation_id": unit["conversation_id"], "text": text, "model_profile": None})
    except Exception as exc:
        for unit in made:
            _drop(unit)
        raise BatchError(f"The batch couldn't start: {exc}") from exc
    batch = {"id": batch_id, "conversation_id": conversation_id, "folder": str(folder), "goal": goal,
             "created_at": time.time(), "units": made}
    with _lock:
        data = _load()
        data[batch_id] = batch
        _save(data)
    return status(batch_id)


def _drop(unit: dict) -> None:
    from ..chat import turns
    try:
        project.remove_worktree(Path(unit["folder"]), delete_branch=True, force=True)
    except project.GitError:
        pass
    try:
        if unit.get("conversation_id"):
            turns.archive_conversation(unit["conversation_id"])
    except Exception:                                                     # noqa: BLE001
        pass


def _get(data: dict, batch_id: str) -> dict:
    batch = data.get(batch_id)
    if batch is None:
        raise BatchError("That batch no longer exists.")
    return batch


def status(batch_id: str) -> dict:
    batch = _get(_load(), batch_id)
    units = []
    for u in batch["units"]:
        if u["state"] != "open":
            units.append({**u, "status": u["state"], "exists": False, "files": u.get("files", 0), "insertions": u.get("insertions", 0), "deletions": u.get("deletions", 0)})
        else:
            units.append(race._attempt(u))
    return {**batch, "units": units}


def list_for(conversation_id: str) -> list[dict]:
    """This session's batches, newest first."""
    rows = [b for b in _load().values() if b.get("conversation_id") == conversation_id]
    return [status(b["id"]) for b in sorted(rows, key=lambda b: -b["created_at"])]


def merge(batch_id: str, conversation_id: str) -> dict:
    """Keep one finished part: commit it on its branch and merge that into the folder's branch."""
    from ..chat import turns
    with _lock:
        data = _load()
        batch = _get(data, batch_id)
        unit = next((u for u in batch["units"] if u["conversation_id"] == conversation_id), None)
        if unit is None or unit["state"] != "open":
            raise BatchError("That part was already merged or thrown away.")
        now = race._attempt(unit)
        if not now["exists"]:
            raise BatchError("That part's folder is gone, so there is nothing of it to keep.")
        if now["status"] not in DONE:
            raise BatchError("That part is still working. Stop it or wait for it first.")
        wt = Path(unit["folder"])
        if project._run_git(wt, "status", "--porcelain").strip():
            project.commit(wt, unit["title"])
        project.merge_worktree(wt)
        unit.update(state="merged", **{k: now[k] for k in ("files", "insertions", "deletions")})
        _save(data)
        try:
            project.remove_worktree(wt, delete_branch=True, force=True)
        except project.GitError:
            pass                                        # merged all the same; git worktree prune tidies it
    try:
        turns.archive_conversation(conversation_id)
    except Exception:                                                     # noqa: BLE001
        pass
    return status(batch_id)


def merge_all(batch_id: str) -> dict:
    """Every finished part, one after another. One that can't be merged is left as it is and named."""
    problems = []
    for u in status(batch_id)["units"]:
        # A failed or stopped part is the person's to look at, not to sweep in with the rest.
        if u["state"] != "open" or u["status"] != "completed":
            continue
        try:
            merge(batch_id, u["conversation_id"])
        except (BatchError, project.GitError) as exc:
            problems.append({"title": u["title"], "why": str(exc)})
    return {**status(batch_id), "problems": problems}


def discard(batch_id: str, conversation_id: str | None = None) -> dict | None:
    """Throw one part away, or every part that isn't merged and the batch with them."""
    with _lock:
        data = _load()
        batch = _get(data, batch_id)
        for u in batch["units"]:
            if u["state"] == "open" and conversation_id in (None, u["conversation_id"]):
                _stop(u["conversation_id"])
                _drop(u)
                u["state"] = "removed"
        if conversation_id is None:
            data.pop(batch_id)
        _save(data)
    return status(batch_id) if conversation_id else None


def _stop(conversation_id: str) -> None:
    """Its reply is still writing into the folder that is about to go."""
    from ..chat import turns
    from ..tools.permissions import broker
    from . import schedules
    last = schedules._last_turn(conversation_id)
    if not last or last["status"] in turns.TERMINAL:
        return
    broker.cancel_for_turn(last["id"])
    turns.cancel(last["id"])
    until = time.monotonic() + 5
    while schedules._busy(conversation_id) and time.monotonic() < until:
        time.sleep(0.1)
