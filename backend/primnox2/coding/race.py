"""Race: one request, two to four models, each in a worktree session of its
own, so their attempts never touch each other or the folder. The person
compares what each changed and keeps one: it is committed on its branch and
merged into the folder's branch, and the other attempts are removed.

Kept as a small JSON record in the app's data; each attempt is an ordinary
Code session the person can open, continue or fix before choosing.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .. import paths
from ..ids import new_id
from . import project, sessions

MIN_MODELS, MAX_MODELS = 2, 4
_lock = threading.RLock()


class RaceError(ValueError):
    pass


def _file() -> Path:
    return paths.root() / "code_races.json"


def _load() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(json.dumps(data, indent=1), encoding="utf-8")


def start(folder: str, prompt: str, models: list[str], mode: str = "edits") -> dict:
    from ..chat import turns
    from ..kernel import scheduler
    from ..storage import db
    prompt = (prompt or "").strip()
    if not prompt:
        raise RaceError("Say what each model should do.")
    models = [str(m).strip() for m in models or [] if str(m).strip()]
    if not MIN_MODELS <= len(models) <= MAX_MODELS:
        raise RaceError(f"Race {MIN_MODELS} to {MAX_MODELS} models.")
    if mode not in ("edits", "ask"):
        raise RaceError("A race runs in edits or ask mode.")
    real = sessions._real_folder(folder)
    try:
        project.git_status(real)
        project._run_git(real, "rev-parse", "HEAD")
    except project.GitError:
        raise RaceError("A race needs a git repository with at least one commit, so each model gets a worktree.")
    race_id = new_id("race")
    entries = []
    made: list[Path] = []
    try:
        for i, model in enumerate(models, start=1):
            wt = project.add_worktree(real, f"race-{race_id[-6:]}-{i}")
            made.append(wt)
            row = sessions.create(str(wt), mode)
            with db.tx() as c:
                c.execute("UPDATE conversations SET title = ? WHERE id = ?",
                          (f"Race {i}: {model}", row["id"]))
            turn = turns.create_turn(row["id"], prompt)
            scheduler.enqueue(turn["turn_id"], "chat.reply",
                              {"conversation_id": row["id"], "text": prompt, "model_profile": model})
            entries.append({"conversation_id": row["id"], "model": model, "folder": str(wt),
                            "branch": project.worktree_info(wt)["branch"], "turn_id": turn["turn_id"]})
    except Exception as exc:
        for wt in made:
            try:
                project.remove_worktree(wt, delete_branch=True, force=True)
            except project.GitError:
                pass
        # The exception itself ("[WinError 5] Access is denied: 'C:\\…'") is not a
        # sentence for the person; a git refusal already is one, so it is kept.
        why = str(exc).replace("fatal: ", "").strip() if isinstance(exc, project.GitError) else ""
        raise RaceError("The race couldn't start: " + (why.rstrip(".") + "." if why else
                        "making a worktree for each model failed. Nothing was left behind; try again.")) from exc
    race = {"id": race_id, "folder": str(real), "prompt": prompt, "mode": mode, "created_at": time.time(),
            "entries": entries, "winner": None}
    with _lock:
        data = _load()
        data[race_id] = race
        _save(data)
    return status(race_id)


def _attempt(entry: dict) -> dict:
    from ..storage import db
    row = db.connect().execute(
        "SELECT status FROM turns WHERE conversation_id = ? ORDER BY seq_in_conversation DESC LIMIT 1",
        (entry["conversation_id"],)).fetchone()
    wt = Path(entry["folder"])
    out = {**entry, "status": row["status"] if row else "gone", "exists": wt.is_dir(),
           "files": 0, "insertions": 0, "deletions": 0}
    if not wt.is_dir():
        return out
    try:
        project._run_git(wt, "add", "-A", "--intent-to-add")
        stat = project._run_git(wt, "diff", "HEAD", "--numstat")
    except project.GitError:
        return out
    for line in stat.splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            out["files"] += 1
            out["insertions"] += int(parts[0]) if parts[0].isdigit() else 0
            out["deletions"] += int(parts[1]) if parts[1].isdigit() else 0
    return out


def status(race_id: str) -> dict:
    race = _load().get(race_id)
    if race is None:
        raise RaceError("There's no such race.")
    return {**race, "entries": [_attempt(e) for e in race["entries"]]}


def list_for(folder: str | None = None) -> list[dict]:
    races = _load().values()
    return [{k: r[k] for k in ("id", "folder", "prompt", "created_at", "winner")} | {"models": [e["model"] for e in r["entries"]]}
            for r in sorted(races, key=lambda r: -r["created_at"])
            if folder is None or Path(r["folder"]) == Path(folder)]


def pick(race_id: str, conversation_id: str, message: str | None = None) -> dict:
    """Keep one attempt: commit its changes on its branch, merge that into the
    folder's branch, and remove every attempt's worktree and branch."""
    with _lock:
        data = _load()
        race = data.get(race_id)
        if race is None:
            raise RaceError("There's no such race.")
        if race.get("winner"):
            raise RaceError("This race already has a winner.")
        entry = next((e for e in race["entries"] if e["conversation_id"] == conversation_id), None)
        if entry is None:
            raise RaceError("That session isn't part of this race.")
        state = _attempt(entry)
        if not state["exists"]:
            raise RaceError("That attempt's worktree is gone, so there is nothing of it to keep.")
        if state["status"] not in ("completed", "cancelled", "failed"):
            raise RaceError("That attempt is still working. Stop it or wait for it first.")
        wt = Path(entry["folder"])
        if project._run_git(wt, "status", "--porcelain").strip():
            project.commit(wt, message or f"{race['prompt'][:72]} ({entry['model']})")
        merged = project.merge_worktree(wt)
        removed = []
        for e in race["entries"]:
            try:
                project.remove_worktree(Path(e["folder"]), delete_branch=True, force=True)
                removed.append(e["model"])
            except project.GitError:
                pass
        race["winner"] = {"conversation_id": conversation_id, "model": entry["model"], "at": time.time()}
        _save(data)
    try:
        from ..chat import turns
        for e in race["entries"]:
            turns.archive_conversation(e["conversation_id"])
    except Exception:                                                     # noqa: BLE001
        pass
    return {"ok": True, "winner": race["winner"], "merged": merged.get("merged"), "removed": removed}


def discard(race_id: str) -> dict:
    """Throw every attempt away."""
    with _lock:
        data = _load()
        race = data.pop(race_id, None)
        if race is None:
            raise RaceError("There's no such race.")
        _save(data)
    for e in race["entries"]:
        try:
            project.remove_worktree(Path(e["folder"]), delete_branch=True, force=True)
        except project.GitError:
            pass
        try:
            from ..chat import turns
            turns.archive_conversation(e["conversation_id"])
        except Exception:                                                 # noqa: BLE001
            pass
    return {"ok": True}
