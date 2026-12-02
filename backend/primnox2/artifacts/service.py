"""Listing, filing and linking artifacts.

An artifact id is the id of the thing itself: `ws_…` for a workspace, `ls_…`
for a Study lesson. Folders nest, an artifact is in at most one folder, and an
artifact can be linked to any number of memories (and a memory to any number of
artifacts). Deleting a folder never deletes what is in it: its artifacts become
unfiled and its subfolders move up a level.
"""
from __future__ import annotations

import logging

from ..ids import new_id
from ..storage import db

log = logging.getLogger(__name__)

FOLDER = "af"
NAME_MAX = 80
# A folder tree this deep is already hard to navigate in a sidebar.
MAX_DEPTH = 4
LESSON = "lesson"
UNFILED = "none"          # the `folder` filter that means "in no folder"


class ArtifactError(Exception):
    """A message written for a person."""


class NotFound(ArtifactError):
    pass


def _now() -> int:
    import time
    return int(time.time() * 1000)


# ── what exists ─────────────────────────────────────────────────────────────
def kind_of(artifact_id: str) -> str | None:
    """`lesson`, a workspace kind, or None when there is no such artifact."""
    if not isinstance(artifact_id, str):
        return None
    if artifact_id.startswith("ls_"):
        row = db.connect().execute(
            "SELECT 1 FROM study_lessons WHERE id=? AND deleted_at IS NULL", (artifact_id,)).fetchone()
        return LESSON if row else None
    if artifact_id.startswith("ws_"):
        row = db.connect().execute("SELECT kind FROM workspaces WHERE id=?", (artifact_id,)).fetchone()
        return row["kind"] if row else None
    return None


def _require(artifact_id: str) -> str:
    kind = kind_of(artifact_id)
    if kind is None:
        raise NotFound("That artifact doesn't exist any more.")
    return kind


def _memory(memory_id: str) -> dict:
    row = db.connect().execute(
        "SELECT id, text, category, created_at FROM memories WHERE id=? AND deleted_at IS NULL",
        (memory_id,)).fetchone()
    if row is None:
        raise NotFound("That memory doesn't exist any more.")
    return dict(row)


# ── folders ─────────────────────────────────────────────────────────────────
def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise ArtifactError("Give the folder a name.")
    if len(name) > NAME_MAX:
        raise ArtifactError(f"Keep the folder's name under {NAME_MAX} characters.")
    return name


def _folder(folder_id: str) -> dict:
    row = db.connect().execute("SELECT * FROM artifact_folders WHERE id=?", (folder_id,)).fetchone()
    if row is None:
        raise NotFound("That folder doesn't exist any more.")
    return dict(row)


def _depth(folder_id: str | None) -> int:
    """Levels from the root down to and including `folder_id` (0 for the root)."""
    depth, seen = 0, set()
    while folder_id and folder_id not in seen:
        seen.add(folder_id)
        row = db.connect().execute(
            "SELECT parent_id FROM artifact_folders WHERE id=?", (folder_id,)).fetchone()
        if row is None:
            break
        depth += 1
        folder_id = row["parent_id"]
    return depth


def _descendants(folder_id: str) -> set[str]:
    out, queue = set(), [folder_id]
    while queue:
        rows = db.connect().execute(
            "SELECT id FROM artifact_folders WHERE parent_id=?", (queue.pop(),)).fetchall()
        for r in rows:
            if r["id"] not in out:
                out.add(r["id"])
                queue.append(r["id"])
    return out


def _height(folder_id: str) -> int:
    """Levels in the subtree under `folder_id`, counting itself."""
    kids = db.connect().execute(
        "SELECT id FROM artifact_folders WHERE parent_id=?", (folder_id,)).fetchall()
    return 1 + max((_height(k["id"]) for k in kids), default=0)


def _sibling_taken(name: str, parent_id: str | None, except_id: str | None = None) -> bool:
    rows = db.connect().execute(
        "SELECT id, name FROM artifact_folders WHERE parent_id IS ?", (parent_id,)).fetchall()
    return any(r["id"] != except_id and r["name"].casefold() == name.casefold() for r in rows)


def list_folders() -> list[dict]:
    """Every folder with how many artifacts sit directly in it. A folder whose
    artifacts were deleted counts only the ones that still exist."""
    conn = db.connect()
    folders = [dict(r) for r in conn.execute(
        "SELECT id, name, parent_id, created_at, updated_at FROM artifact_folders ORDER BY name COLLATE NOCASE")]
    filed: dict[str, int] = {}
    for r in conn.execute("SELECT artifact_id, folder_id FROM artifact_filing"):
        if kind_of(r["artifact_id"]) is not None:
            filed[r["folder_id"]] = filed.get(r["folder_id"], 0) + 1
    for f in folders:
        f["count"] = filed.get(f["id"], 0)
    return folders


def create_folder(name: str, parent_id: str | None = None) -> dict:
    name = _clean_name(name)
    if parent_id is not None:
        _folder(parent_id)
        if _depth(parent_id) >= MAX_DEPTH:
            raise ArtifactError(f"Folders can go {MAX_DEPTH} levels deep.")
    if _sibling_taken(name, parent_id):
        raise ArtifactError("There is already a folder with that name here.")
    fid, ts = new_id(FOLDER), _now()
    with db.tx() as c:
        c.execute("INSERT INTO artifact_folders (id, name, parent_id, created_at, updated_at)"
                  " VALUES (?,?,?,?,?)", (fid, name, parent_id, ts, ts))
    return {"id": fid, "name": name, "parent_id": parent_id, "created_at": ts, "updated_at": ts, "count": 0}


_UNSET = object()


def update_folder(folder_id: str, *, name=_UNSET, parent_id=_UNSET) -> dict:
    """Rename a folder and/or move it under another (None moves it to the top)."""
    current = _folder(folder_id)
    new_name = current["name"] if name is _UNSET else _clean_name(name)
    new_parent = current["parent_id"] if parent_id is _UNSET else parent_id
    if new_parent is not None:
        _folder(new_parent)
        if new_parent == folder_id or new_parent in _descendants(folder_id):
            raise ArtifactError("A folder can't go inside itself.")
        if _depth(new_parent) + _height(folder_id) > MAX_DEPTH:
            raise ArtifactError(f"Folders can go {MAX_DEPTH} levels deep.")
    if _sibling_taken(new_name, new_parent, except_id=folder_id):
        raise ArtifactError("There is already a folder with that name here.")
    with db.tx() as c:
        c.execute("UPDATE artifact_folders SET name=?, parent_id=?, updated_at=? WHERE id=?",
                  (new_name, new_parent, _now(), folder_id))
    return _folder(folder_id)


def delete_folder(folder_id: str) -> dict:
    """Remove the folder, not what is in it: its artifacts become unfiled and its
    subfolders move up to the folder's own parent."""
    folder = _folder(folder_id)
    parent = folder["parent_id"]
    with db.tx() as c:
        for kid in c.execute("SELECT id, name FROM artifact_folders WHERE parent_id=?", (folder_id,)).fetchall():
            # Moving up can land beside a folder of the same name; keep both.
            name = kid["name"]
            taken = {r["name"].casefold() for r in c.execute(
                "SELECT name FROM artifact_folders WHERE parent_id IS ?", (parent,))}
            while name.casefold() in taken:
                name = f"{name} (moved)"
            c.execute("UPDATE artifact_folders SET parent_id=?, name=?, updated_at=? WHERE id=?",
                      (parent, name, _now(), kid["id"]))
        unfiled = c.execute("DELETE FROM artifact_filing WHERE folder_id=?", (folder_id,)).rowcount
        c.execute("DELETE FROM artifact_folders WHERE id=?", (folder_id,))
    return {"deleted": folder_id, "unfiled": unfiled}


# ── artifacts ───────────────────────────────────────────────────────────────
def _linked_counts() -> dict[str, int]:
    rows = db.connect().execute(
        "SELECT l.artifact_id, COUNT(*) AS n FROM artifact_memory_links l"
        "  JOIN memories m ON m.id = l.memory_id AND m.deleted_at IS NULL"
        " GROUP BY l.artifact_id").fetchall()
    return {r["artifact_id"]: r["n"] for r in rows}


def _all() -> list[dict]:
    conn = db.connect()
    out = [{"id": r["id"], "kind": r["kind"], "title": r["title"], "created_at": r["created_at"],
            "updated_at": r["updated_at"], "status": None}
           for r in conn.execute("SELECT id, kind, title, created_at, updated_at FROM workspaces")]
    out += [{"id": r["id"], "kind": LESSON, "title": r["title"], "created_at": r["created_at"],
             "updated_at": r["updated_at"], "status": r["status"]}
            for r in conn.execute("SELECT id, title, status, created_at, updated_at FROM study_lessons"
                                  " WHERE deleted_at IS NULL")]
    filing = {r["artifact_id"]: r["folder_id"] for r in conn.execute(
        "SELECT artifact_id, folder_id FROM artifact_filing")}
    links = _linked_counts()
    for a in out:
        a["folder_id"] = filing.get(a["id"])
        a["memory_count"] = links.get(a["id"], 0)
    return out


def list_artifacts(*, folder: str | None = None, kind: str | None = None, q: str | None = None,
                   limit: int = 500) -> list[dict]:
    """Newest first. `folder` is a folder id, `UNFILED` for artifacts in none, or
    None for everything; `kind` is `lesson` or a workspace kind."""
    if folder not in (None, UNFILED):
        _folder(folder)
    items = _all()
    if folder == UNFILED:
        items = [a for a in items if a["folder_id"] is None]
    elif folder is not None:
        items = [a for a in items if a["folder_id"] == folder]
    if kind:
        items = [a for a in items if a["kind"] == kind]
    needle = " ".join((q or "").split()).casefold()
    if needle:
        items = [a for a in items if needle in (a["title"] or "").casefold()]
    items.sort(key=lambda a: (a["updated_at"], a["id"]), reverse=True)
    return items[:max(1, min(int(limit), 1000))]


def get_artifact(artifact_id: str) -> dict:
    _require(artifact_id)
    for a in _all():
        if a["id"] == artifact_id:
            a["memories"] = memories_of(artifact_id)
            return a
    raise NotFound("That artifact doesn't exist any more.")


def file_artifact(artifact_id: str, folder_id: str | None) -> dict:
    """Put the artifact in a folder, or take it out of its folder (None)."""
    _require(artifact_id)
    with db.tx() as c:
        if folder_id is None:
            c.execute("DELETE FROM artifact_filing WHERE artifact_id=?", (artifact_id,))
        else:
            _folder(folder_id)
            c.execute("INSERT INTO artifact_filing (artifact_id, folder_id, updated_at) VALUES (?,?,?)"
                      " ON CONFLICT(artifact_id) DO UPDATE SET folder_id=excluded.folder_id,"
                      "                                       updated_at=excluded.updated_at",
                      (artifact_id, folder_id, _now()))
    return {"artifact_id": artifact_id, "folder_id": folder_id}


# ── links to memories ───────────────────────────────────────────────────────
def memories_of(artifact_id: str) -> list[dict]:
    """The live memories linked to an artifact, newest link first."""
    rows = db.connect().execute(
        "SELECT m.id, m.text, m.category, m.created_at, l.source"
        "  FROM artifact_memory_links l JOIN memories m ON m.id = l.memory_id AND m.deleted_at IS NULL"
        " WHERE l.artifact_id=? ORDER BY l.created_at DESC, m.id", (artifact_id,)).fetchall()
    return [dict(r) for r in rows]


def artifacts_of(memory_id: str) -> list[dict]:
    """The artifacts that exist and are linked to a memory."""
    _memory(memory_id)
    rows = db.connect().execute(
        "SELECT artifact_id, source FROM artifact_memory_links WHERE memory_id=?"
        " ORDER BY created_at DESC", (memory_id,)).fetchall()
    by_id = {a["id"]: a for a in _all()}
    return [{**by_id[r["artifact_id"]], "source": r["source"]} for r in rows if r["artifact_id"] in by_id]


def link_memory(artifact_id: str, memory_id: str, *, source: str = "user") -> dict:
    _require(artifact_id)
    _memory(memory_id)
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO artifact_memory_links (artifact_id, memory_id, source, created_at)"
                  " VALUES (?,?,?,?)", (artifact_id, memory_id, source, _now()))
    return {"artifact_id": artifact_id, "memory_id": memory_id}


def unlink_memory(artifact_id: str, memory_id: str) -> dict:
    with db.tx() as c:
        removed = c.execute("DELETE FROM artifact_memory_links WHERE artifact_id=? AND memory_id=?",
                            (artifact_id, memory_id)).rowcount
    return {"removed": removed}


def link_lesson_evidence(lesson_id: str, memory_id: str | None) -> None:
    """A prediction filed a memory about the learner: link it to its lesson. The
    attempt must not depend on this, so a failure is logged and dropped."""
    if not memory_id:
        return
    try:
        link_memory(lesson_id, memory_id, source="lesson")
    except Exception as exc:  # noqa: BLE001
        log.warning("lesson evidence not linked: %s", exc)
