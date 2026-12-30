"""Artifacts — a page, a document, a diagram or a file a chat made for the user.

An artifact is substantial, self-contained output the user will keep and reuse,
opened in a panel beside the conversation. It is not a workspace: a workspace is
project files that outlive their chat and live in Notes, while an artifact
belongs to the one conversation that made it and goes when that chat does.

Two rules, both borrowed from workspaces/service.py:

  Every change is a new immutable version holding the WHOLE content. Nothing is
  edited in place, so "undo that" is a copy forward — restoring version 2 of 5
  writes a version 6 equal to version 2, and nothing is destroyed by looking.

  A change either lands whole or not at all. A patch is applied in memory, in
  order, and only the finished text is written; one edit that does not match
  leaves the artifact exactly as it was.

Edits are find-and-replace patches applied with tools/patching.py, the same code
`update_workspace` uses, so a small change stays small.
"""
from __future__ import annotations

import json
import re
import time

from .. import paths
from ..ids import new_id
from ..kernel.events import bus
from ..storage import db
from ..tools import patching

now_ms = lambda: int(time.time() * 1000)

ART = "art"
KINDS = ("html", "markdown", "svg", "mermaid", "code", "sheet", "board", "slides", "design")

# Files the person edits as they look, kept as JSON (frontend/src/lib/canvas, lib/sheetDoc.ts).
# The table only knows the first five kinds, and widening that means a new schema version, which
# an older Primnox refuses to open. They are stored as code in a language of their own instead:
# everything above this file sees the real kind, and an older build shows their text.
JSON_KINDS = ("sheet", "board", "slides", "design")
_OWN = "pnx-"

# Versions made by hand. Someone typing is making one change, not a version per pause.
BY_HAND = ("edited by you", "started by you")
SITTING_MS = 10 * 60 * 1000

# 2 MB of UTF-8. A single page that size is already far past what a model writes
# in one go; the cap exists so a runaway generation or a pasted blob cannot fill
# the database a version at a time.
MAX_BYTES = 2 * 1024 * 1024
TITLE_MAX = 120
LANGUAGE_MAX = 40


class ArtifactError(ValueError):
    """Refused, with a sentence the model (or the person) can act on."""


class Moved(ValueError):
    """It was changed by something else while the person was typing."""


def _kind_of(r) -> tuple[str, str | None]:
    language = r["language"]
    if r["kind"] == "code" and (language or "").startswith(_OWN):
        return language[len(_OWN):], None
    return r["kind"], language


def _stored(kind: str, language: str | None) -> tuple[str, str | None]:
    return ("code", _OWN + kind) if kind in JSON_KINDS else (kind, language)


def _clean_title(title) -> str:
    text = " ".join(str(title or "").split())
    if not text:
        raise ArtifactError("title is empty: give the artifact a short name.")
    return text[:TITLE_MAX]


def _clean_kind(kind) -> str:
    value = str(kind or "").strip().lower()
    if value not in KINDS:
        raise ArtifactError(f"unknown kind {kind!r}: use one of {', '.join(KINDS)}.")
    return value


def _clean_language(language) -> str | None:
    text = str(language or "").strip().lower()
    return text[:LANGUAGE_MAX] or None


def check_content(kind: str, content, *, blank: bool = False) -> str:
    """The content, if it is acceptable for `kind`; else ArtifactError. `blank`: an empty page is fine."""
    if not isinstance(content, str):
        raise ArtifactError("content must be text.")
    if not content.strip() and not (blank and kind == "markdown"):
        raise ArtifactError("content is empty: an artifact needs something in it.")
    size = len(content.encode("utf-8", errors="replace"))
    if size > MAX_BYTES:
        raise ArtifactError(
            f"content is {size / 1024 / 1024:.1f} MB, over the {MAX_BYTES // (1024 * 1024)} MB "
            "limit for one artifact. Make it smaller or split it into several artifacts.")
    if kind == "svg" and "<svg" not in content.lower():
        raise ArtifactError("an svg artifact must contain an <svg> element.")
    if kind in JSON_KINDS:
        try:
            ok = isinstance(json.loads(content), dict)
        except RecursionError:
            raise ArtifactError(f"a {kind} is JSON, and this one is nested too deep to read. Nothing was changed.")
        except ValueError as exc:
            raise ArtifactError(f"a {kind} is JSON, and this doesn't parse: {exc}. Nothing was changed.")
        if not ok:
            raise ArtifactError(f"a {kind} is one JSON object. Nothing was changed.")
    return content


def _row(r) -> dict:
    kind, language = _kind_of(r)
    return {"id": r["id"], "conversation_id": r["conversation_id"], "title": r["title"],
            "kind": kind, "language": language,
            "current_version": r["current_version"],
            "created_at": r["created_at"], "updated_at": r["updated_at"]}


def _exists(c, artifact_id: str):
    row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    if row is None:
        raise KeyError(f"no artifact {artifact_id}")
    return row


def _announce(c, kind: str, row: dict, version: int, turn_id: str | None, **extra) -> dict:
    return bus.emit(
        kind,
        {"artifact_id": row["id"], "title": row["title"], "kind": row["kind"],
         "language": row["language"], "version": version, **extra},
        conversation_id=row["conversation_id"], turn_id=turn_id, conn=c)


def create(conversation_id: str, title, kind, content, *, language=None,
           turn_id: str | None = None, summary: str | None = None, blank: bool = False) -> dict:
    title, kind = _clean_title(title), _clean_kind(kind)
    content = check_content(kind, content, blank=blank)
    kind, language = _stored(kind, _clean_language(language) if kind == "code" else None)
    aid, ts = new_id(ART), now_ms()
    pending = []
    with db.tx() as c:
        if c.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone() is None:
            raise KeyError(f"no conversation {conversation_id}")
        c.execute(
            "INSERT INTO artifacts (id,conversation_id,title,kind,language,current_version,"
            "created_at,updated_at) VALUES (?,?,?,?,?,1,?,?)",
            (aid, conversation_id, title, kind, language, ts, ts))
        c.execute(
            "INSERT INTO artifact_versions (artifact_id,version,content,summary,created_by_turn_id,"
            "created_at) VALUES (?,1,?,?,?,?)",
            (aid, content, summary or "created", turn_id, ts))
        row = _row(_exists(c, aid))
        pending.append(_announce(c, "artifact.created", row, 1, turn_id))
    bus.deferred_fanout(pending)
    return {**row, "version": 1, "bytes": len(content.encode("utf-8", errors="replace"))}


def _versions(c, artifact_id: str) -> list[dict]:
    rows = c.execute(
        "SELECT version, summary, created_by_turn_id, created_at, LENGTH(CAST(content AS BLOB)) AS bytes"
        "  FROM artifact_versions WHERE artifact_id=? ORDER BY version", (artifact_id,))
    return [{"version": r["version"], "summary": r["summary"],
             "turn_id": r["created_by_turn_id"], "created_at": r["created_at"],
             "bytes": r["bytes"]} for r in rows]


def get(artifact_id: str, version: int | None = None) -> dict | None:
    """The artifact at `version` (default: the current one), with its history.

    None when there is no such artifact; KeyError when there is but not that
    version, which a caller reports differently."""
    c = db.connect()
    r = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
    if r is None:
        return None
    want = r["current_version"] if version is None else int(version)
    v = c.execute("SELECT * FROM artifact_versions WHERE artifact_id=? AND version=?",
                  (artifact_id, want)).fetchone()
    if v is None:
        raise KeyError(f"artifact {artifact_id} has no version {want}")
    pin = c.execute("SELECT pinned_at FROM artifact_pins WHERE artifact_id=?", (artifact_id,)).fetchone()
    return {**_row(r), "pinned_at": pin["pinned_at"] if pin else None,
            "version": want, "content": v["content"], "summary": v["summary"],
            "turn_id": v["created_by_turn_id"], "version_created_at": v["created_at"],
            "versions": _versions(c, artifact_id)}


def list_artifacts(conversation_id: str | None = None, q: str | None = None,
                   limit: int = 500, pinned: bool = False) -> list[dict]:
    """Newest first. No content: a list should not carry megabytes."""
    sql = ("SELECT a.*, c.title AS conversation_title, p.pinned_at AS pinned_at,"
           "  (SELECT LENGTH(CAST(v.content AS BLOB)) FROM artifact_versions v"
           "    WHERE v.artifact_id=a.id AND v.version=a.current_version) AS bytes"
           "  FROM artifacts a JOIN conversations c ON c.id=a.conversation_id"
           "  LEFT JOIN artifact_pins p ON p.artifact_id=a.id")
    where, args = [], []
    if pinned:
        where.append("p.pinned_at IS NOT NULL")
    if conversation_id:
        where.append("a.conversation_id=?")
        args.append(conversation_id)
    if q and q.strip():
        like = "%" + q.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("LOWER(a.title) LIKE ? ESCAPE '\\'")
        args.append(like)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY a.updated_at DESC, a.rowid DESC LIMIT ?"
    args.append(max(1, min(int(limit), 2000)))
    return [{**_row(r), "conversation_title": r["conversation_title"], "bytes": r["bytes"],
             "pinned_at": r["pinned_at"]}
            for r in db.connect().execute(sql, args)]


def worked_on_by_hand(ids: list[str]) -> set[str]:
    """Those whose newest version the person wrote, not a reply."""
    if not ids:
        return set()
    marks = ",".join("?" * len(ids))
    return {r["id"] for r in db.connect().execute(
        "SELECT a.id FROM artifacts a JOIN artifact_versions v ON v.artifact_id=a.id AND v.version=a.current_version"
        f" WHERE a.id IN ({marks}) AND v.summary IN (?,?)", (*ids, *BY_HAND))}


def for_turn(turn_id: str) -> list[dict]:
    """The artifacts a turn made or changed, each at the newest version THAT
    turn wrote — so a reopened transcript shows each card at its own turn's
    version, not today's."""
    rows = db.connect().execute(
        "SELECT a.id, a.title, a.kind, a.language, a.current_version,"
        "       MAX(v.version) AS turn_version"
        "  FROM artifacts a JOIN artifact_versions v ON v.artifact_id=a.id"
        " WHERE v.created_by_turn_id=? GROUP BY a.id ORDER BY MIN(v.created_at), a.rowid",
        (turn_id,))
    return [{**dict(r), "kind": _kind_of(r)[0], "language": _kind_of(r)[1]} for r in rows]


def parse_edits(edits) -> list[dict]:
    """The model may send edits as JSON text, one object, or a list."""
    if edits in (None, "", []):
        return []
    if isinstance(edits, str):
        try:
            edits = json.loads(edits)
        except (ValueError, RecursionError):
            raise ArtifactError("edits must be a JSON array of {old, new} objects.")
    if isinstance(edits, dict):
        edits = [edits]
    if not isinstance(edits, list):
        raise ArtifactError("edits must be a JSON array of {old, new} objects.")
    for i, e in enumerate(edits, 1):
        if not isinstance(e, dict):
            raise ArtifactError(f"edit {i} is not an object with old and new.")
    return edits


def apply_edits(content: str, edits: list[dict]) -> str:
    """Every edit in order, each on the result of the one before. Raises
    ArtifactError naming the first edit that fails; the caller has written
    nothing by then."""
    skip = patching.noops(edits)
    for i, edit in enumerate(edits, 1):
        if i - 1 in skip:
            continue
        try:
            content, _ = patching.apply(content, str(edit.get("old") or ""),
                                        str(edit.get("new") or ""), bool(edit.get("replace_all")))
        except patching.EditError as exc:
            raise ArtifactError(f"edit {i} did not apply: {exc} Nothing was changed.")
    return content


def update(artifact_id: str, *, content=None, edits=None, turn_id: str | None = None,
           summary: str | None = None, conversation_id: str | None = None) -> dict:
    """A new version from a patch, a whole rewrite, or a rewrite then a patch.

    `conversation_id`, when given, must be the artifact's own: a model in one
    chat has no business editing another chat's work."""
    edits = parse_edits(edits)
    if content is None and not edits:
        raise ArtifactError("nothing to change: send edits (find and replace) or content "
                            "(the whole new text).")
    pending = []
    with db.tx() as c:
        art = _exists(c, artifact_id)
        if conversation_id and art["conversation_id"] != conversation_id:
            raise KeyError(f"no artifact {artifact_id}")
        cur = c.execute("SELECT content FROM artifact_versions WHERE artifact_id=? AND version=?",
                        (artifact_id, art["current_version"])).fetchone()["content"]
        kind, _ = _kind_of(art)
        new = cur if content is None else check_content(kind, content)
        new = apply_edits(new, edits) if edits else new
        new = check_content(kind, new)
        if new == cur:
            return {**_row(art), "version": art["current_version"], "unchanged": True}
        version, ts = art["current_version"] + 1, now_ms()
        c.execute(
            "INSERT INTO artifact_versions (artifact_id,version,content,summary,created_by_turn_id,"
            "created_at) VALUES (?,?,?,?,?,?)",
            (artifact_id, version, new, summary or ("edited" if edits else "rewritten"), turn_id, ts))
        c.execute("UPDATE artifacts SET current_version=?, updated_at=? WHERE id=?",
                  (version, ts, artifact_id))
        row = _row(_exists(c, artifact_id))
        pending.append(_announce(c, "artifact.updated", row, version, turn_id, change="edited"))
    bus.deferred_fanout(pending)
    return {**row, "version": version, "unchanged": False,
            "bytes": len(new.encode("utf-8", errors="replace")), "edits": len(edits)}


def save_live(artifact_id: str, content, base: int) -> dict:
    """What the person has typed so far. The same sitting is one version, kept up to date;
    a new one starts ten minutes on, or after anyone else's change.

    `base` is the version they are typing in. When it is no longer the newest, Moved: the
    page asks which to keep, rather than one quietly writing over the other."""
    pending = []
    with db.tx() as c:
        art = _exists(c, artifact_id)
        if int(base) != art["current_version"]:
            raise Moved(artifact_id)
        new = check_content(_kind_of(art)[0], content, blank=True)
        cur = c.execute("SELECT content, summary, created_at FROM artifact_versions WHERE artifact_id=? AND version=?",
                        (artifact_id, art["current_version"])).fetchone()
        version, ts = art["current_version"], now_ms()
        if new == cur["content"]:
            return {"version": version, "unchanged": True}
        if cur["summary"] in BY_HAND and ts - cur["created_at"] < SITTING_MS:
            c.execute("UPDATE artifact_versions SET content=? WHERE artifact_id=? AND version=?",
                      (new, artifact_id, version))
            c.execute("UPDATE artifacts SET updated_at=? WHERE id=?", (ts, artifact_id))
            return {"version": version, "unchanged": False}
        version += 1
        c.execute("INSERT INTO artifact_versions (artifact_id,version,content,summary,created_by_turn_id,"
                  "created_at) VALUES (?,?,?,?,NULL,?)", (artifact_id, version, new, BY_HAND[0], ts))
        c.execute("UPDATE artifacts SET current_version=?, updated_at=? WHERE id=?", (version, ts, artifact_id))
        pending.append(_announce(c, "artifact.updated", _row(_exists(c, artifact_id)), version, None, change="edited"))
    bus.deferred_fanout(pending)
    return {"version": version, "unchanged": False}


def restore(artifact_id: str, version: int, *, turn_id: str | None = None) -> dict:
    """Copy `version` forward as a new current version."""
    pending = []
    with db.tx() as c:
        art = _exists(c, artifact_id)
        old = c.execute("SELECT content FROM artifact_versions WHERE artifact_id=? AND version=?",
                        (artifact_id, int(version))).fetchone()
        if old is None:
            raise KeyError(f"artifact {artifact_id} has no version {version}")
        new_version, ts = art["current_version"] + 1, now_ms()
        c.execute(
            "INSERT INTO artifact_versions (artifact_id,version,content,summary,created_by_turn_id,"
            "created_at) VALUES (?,?,?,?,?,?)",
            (artifact_id, new_version, old["content"], f"restored version {int(version)}", turn_id, ts))
        c.execute("UPDATE artifacts SET current_version=?, updated_at=? WHERE id=?",
                  (new_version, ts, artifact_id))
        row = _row(_exists(c, artifact_id))
        pending.append(_announce(c, "artifact.updated", row, new_version, turn_id,
                                 change="restored", restored_from=int(version)))
    bus.deferred_fanout(pending)
    return {**row, "version": new_version, "restored_from": int(version)}


def duplicate(artifact_id: str) -> dict:
    """A copy of the current version as a new artifact in the same chat: a backup
    to keep while the original goes on being edited."""
    art = get(artifact_id)
    if art is None:
        raise KeyError(f"no artifact {artifact_id}")
    return create(art["conversation_id"], f"Copy of {art['title']}", art["kind"], art["content"],
                  language=art.get("language"), summary="duplicated", blank=True)

def rename(artifact_id: str, title) -> dict:
    title = _clean_title(title)
    pending = []
    with db.tx() as c:
        art = _exists(c, artifact_id)
        c.execute("UPDATE artifacts SET title=?, updated_at=? WHERE id=?",
                  (title, now_ms(), artifact_id))
        row = _row(_exists(c, artifact_id))
        pending.append(_announce(c, "artifact.updated", row, art["current_version"], None,
                                 change="renamed"))
    bus.deferred_fanout(pending)
    return row


def set_pinned(artifact_id: str, pinned: bool) -> dict:
    """Keep it in the sidebar, or stop. Not a change to the artifact: it makes no
    version, and leaves the date it was last changed alone."""
    with db.tx() as c:
        row = _row(_exists(c, artifact_id))
        if pinned:
            c.execute("INSERT OR IGNORE INTO artifact_pins (artifact_id,pinned_at) VALUES (?,?)",
                      (artifact_id, now_ms()))
        else:
            c.execute("DELETE FROM artifact_pins WHERE artifact_id=?", (artifact_id,))
        pin = c.execute("SELECT pinned_at FROM artifact_pins WHERE artifact_id=?",
                        (artifact_id,)).fetchone()
    return {**row, "pinned_at": pin["pinned_at"] if pin else None}


# ── Saved data ───────────────────────────────────────────────────────────────
# What a page keeps in localStorage. The page runs in an opaque origin with no
# storage of its own, so the frame hands every change to the app and the app
# keeps it here, one JSON file per artifact, put back the next time it opens.
# Shared by every version, so a fix to the page keeps the user's data.
DATA_MAX_BYTES = 5 * 1024 * 1024
_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _data_file(artifact_id: str):
    if not _ID.match(artifact_id or ""):
        raise KeyError("That artifact no longer exists. It may have been deleted.")
    return paths.root() / "artifact_data" / f"{artifact_id}.json"


def get_data(artifact_id: str) -> dict:
    with db.tx() as c:
        _exists(c, artifact_id)
    path = _data_file(artifact_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def set_data(artifact_id: str, data) -> dict:
    if not isinstance(data, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                             for k, v in data.items()):
        raise ArtifactError("Saved data must be text keys with text values.")
    raw = json.dumps(data, ensure_ascii=False)
    if len(raw.encode("utf-8")) > DATA_MAX_BYTES:
        raise ArtifactError(f"This page tried to save more than {DATA_MAX_BYTES // (1024 * 1024)} MB, "
                            "so the newest change wasn't kept.")
    with db.tx() as c:
        _exists(c, artifact_id)
    path = _data_file(artifact_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(raw, encoding="utf-8")
    tmp.replace(path)
    from ..sync import state as sync_state
    sync_state.touched(f"set_{artifact_id}")        # a file, which the database's own log of changes doesn't see
    return {"id": artifact_id, "bytes": len(raw), "keys": len(data)}


def delete(artifact_id: str) -> dict:
    pending = []
    with db.tx() as c:
        row = _row(_exists(c, artifact_id))
        c.execute("DELETE FROM artifacts WHERE id=?", (artifact_id,))
        pending.append(_announce(c, "artifact.deleted", row, row["current_version"], None))
    bus.deferred_fanout(pending)
    try:
        _data_file(artifact_id).unlink(missing_ok=True)
    except (OSError, KeyError):
        pass
    return {"id": artifact_id, "deleted": True}
