"""Asset lineage — version history and revert for generated files.

A workspace has had both since it shipped: `workspaces.update()` writes a new
immutable version and `revert()` restores an old one by appending, never by
deleting. An asset had neither, so "regenerate that deck" replaced the old one
with nothing pointing back at it. That asymmetry was the real gap behind the
Canvas-versus-AssetViewer split, and it is what this closes.

Nothing here stores bytes. Assets are content-addressed and deduplicated on
sha256, so a regenerated deck is already its own row at its own path — the old
file did not go anywhere, it just stopped being referenced. Recording lineage
is therefore bookkeeping over rows that already exist, which is why this is a
table of ordering rather than a second copy of every artifact.

Retention is the user's call, not this module's. See `retention()`.
"""
from __future__ import annotations

from pathlib import Path

from ..ids import new_id
from ..storage import db
from ..settings import service as settings_service


def _now() -> int:
    import time
    return int(time.time() * 1000)


def retention() -> str:
    """"keep" or "history".

    Defaults to "keep", so a user who has never opened Settings can still undo
    a regeneration. The alternative loses data on a silent default, and the
    asymmetry this module exists to fix was itself a silent data loss.
    """
    value = settings_service.get("assets.version_retention", "keep")
    return value if value in {"keep", "history"} else "keep"


def lineage_of(asset_id: str, conn=None) -> str | None:
    """The lineage this asset belongs to, or None if it has never been versioned.

    An unversioned asset is the common case — most files are uploaded once and
    never regenerated — and it is not an error. Callers treat None as "one
    version, this one".
    """
    c = conn if conn is not None else db.connect()
    row = c.execute(
        "SELECT lineage_id FROM asset_versions WHERE asset_id=?"
        " ORDER BY version DESC, rowid DESC LIMIT 1", (asset_id,),
    ).fetchone()
    return row["lineage_id"] if row else None


def supersede(previous_asset_id: str, new_asset_id: str, *,
              summary: str | None = None, turn_id: str | None = None) -> dict:
    """Record that `new_asset_id` replaces `previous_asset_id`.

    Starts a lineage if the previous asset was not in one, which is what makes
    this callable at the moment of regeneration without anyone having declared
    a lineage up front.
    """
    if previous_asset_id == new_asset_id:
        # Regenerating to byte-identical output deduplicates to the same asset.
        # Appending a version here would claim a change that did not happen.
        return {"lineage_id": lineage_of(previous_asset_id) or "",
                "version": version_of(previous_asset_id) or 1, "unchanged": True}

    ts = _now()
    with db.tx() as c:
        for aid in (previous_asset_id, new_asset_id):
            if c.execute("SELECT 1 FROM assets WHERE id=?", (aid,)).fetchone() is None:
                raise KeyError(f"unknown asset {aid}")

        # A file two chats started from stands in two lines: this chat goes on with its own.
        lines = [r["lineage_id"] for r in c.execute(
            "SELECT lineage_id, MAX(rowid) AS last FROM asset_versions WHERE asset_id=? GROUP BY lineage_id ORDER BY last DESC", (previous_asset_id,))]
        lineage = next((line for line in lines if not _another_chats(c, line, previous_asset_id, turn_id)), None)
        if lineage is None:
            lineage = new_id("lineage")
            c.execute(
                "INSERT INTO asset_versions"
                " (lineage_id,version,asset_id,summary,created_by_turn_id,created_at)"
                " VALUES (?,1,?,?,?,?)",
                (lineage, previous_asset_id, "created", None, ts),
            )
            nxt = 2
        else:
            row = c.execute(
                "SELECT MAX(version) AS v FROM asset_versions WHERE lineage_id=?",
                (lineage,),
            ).fetchone()
            nxt = int(row["v"]) + 1

        c.execute(
            "INSERT INTO asset_versions"
            " (lineage_id,version,asset_id,summary,created_by_turn_id,created_at)"
            " VALUES (?,?,?,?,?,?)",
            (lineage, nxt, new_asset_id, summary or "regenerated", turn_id, ts),
        )

    return {"lineage_id": lineage, "version": nxt, "unchanged": False}


def _another_chats(c, lineage: str, asset_id: str, turn_id: str | None) -> bool:
    """Whether another chat has made something of this file since. Then this is a line of its own: the CV for one firm isn't an
    older version of the CV for the other, and in one line the Library showed the later one only."""
    return turn_id is not None and c.execute(
        "SELECT 1 FROM asset_versions v JOIN turns t ON t.id = v.created_by_turn_id WHERE v.lineage_id = ?"
        "   AND v.version > (SELECT MAX(version) FROM asset_versions WHERE lineage_id = v.lineage_id AND asset_id = ?)"
        "   AND t.conversation_id <> (SELECT conversation_id FROM turns WHERE id = ?)", (lineage, asset_id, turn_id)).fetchone() is not None


def version_of(asset_id: str) -> int | None:
    row = db.connect().execute(
        "SELECT version FROM asset_versions WHERE asset_id=?"
        " ORDER BY version DESC, rowid DESC LIMIT 1", (asset_id,),
    ).fetchone()
    return int(row["version"]) if row else None


def versions(asset_id: str) -> list[dict]:
    """Every version in this asset's lineage, oldest first.

    An asset that has never been superseded returns [] rather than a synthetic
    single entry: the UI decides whether "one version" is worth drawing, and
    inventing a history here would make every uploaded file look versioned.
    """
    lineage = lineage_of(asset_id)
    if lineage is None:
        return []
    rows = db.connect().execute(
        "SELECT v.version, v.asset_id, v.summary, v.created_by_turn_id, v.created_at,"
        "       a.original_name, a.bytes, a.sha256, a.status"
        "  FROM asset_versions v JOIN assets a ON a.id = v.asset_id"
        " WHERE v.lineage_id=? ORDER BY v.version ASC", (lineage,),
    ).fetchall()
    return [dict(r) for r in rows]


def head(asset_id: str) -> str:
    """The current asset in this lineage — the newest version.

    Returns the input unchanged when there is no lineage, so callers can use
    this without first asking whether the asset was ever versioned.
    """
    lineage = lineage_of(asset_id)
    if lineage is None:
        return asset_id
    row = db.connect().execute(
        "SELECT asset_id FROM asset_versions WHERE lineage_id=?"
        " ORDER BY version DESC LIMIT 1", (lineage,),
    ).fetchone()
    return row["asset_id"] if row else asset_id


def revert(asset_id: str, to_version: int, *, turn_id: str | None = None) -> dict:
    """Restore an earlier version by appending it as a new one.

    The same rule workspaces.revert() follows: reverting does not delete the
    versions after the one being restored, so undoing an undo is just another
    revert. Deleting them would destroy the record of what was reverted away
    from, which is the evidence the user is acting on.
    """
    lineage = lineage_of(asset_id)
    if lineage is None:
        raise KeyError(f"asset {asset_id} has no version history")

    conn = db.connect()
    target = conn.execute(
        "SELECT asset_id FROM asset_versions WHERE lineage_id=? AND version=?",
        (lineage, to_version),
    ).fetchone()
    if target is None:
        raise KeyError(f"lineage {lineage} has no version {to_version}")

    restored = target["asset_id"]
    status = conn.execute(
        "SELECT status FROM assets WHERE id=?", (restored,)
    ).fetchone()
    if status is None:
        # ON DELETE CASCADE should make this unreachable, but a pruned file
        # under retention="history" is a real state and must not 500.
        raise KeyError(f"version {to_version} is no longer available")

    ts = _now()
    with db.tx() as c:
        row = c.execute(
            "SELECT MAX(version) AS v FROM asset_versions WHERE lineage_id=?",
            (lineage,),
        ).fetchone()
        nxt = int(row["v"]) + 1
        c.execute(
            "INSERT INTO asset_versions"
            " (lineage_id,version,asset_id,summary,created_by_turn_id,created_at)"
            " VALUES (?,?,?,?,?,?)",
            (lineage, nxt, restored, f"{REVERTED}{to_version}", turn_id, ts),
        )

    return {"lineage_id": lineage, "version": nxt, "asset_id": restored,
            "reverted_to": to_version}


# What a version made by hand in the viewer is called, in its history and below.
EDITED = "Changed by you"
REVERTED = "reverted to v"

# What the viewer can change (frontend/src/web/office). Anything else is refused.
EDITABLE = {".docx", ".docm", ".dotx", ".xlsx", ".xlsm", ".xltx", ".pptx", ".pptm", ".potx",
            ".ppsx", ".csv", ".tsv"}


class Moved(Exception):
    """The file changed while it was open for editing."""


def save_edited(asset_id: str, data: bytes) -> dict:
    """Keep a file the person changed by hand as the newest version of it.

    Refused when `asset_id` is no longer the newest: Primnox may have changed the file
    while it was open, and saving over that would lose it without a word.
    """
    from . import service as assets

    asset = assets.get(asset_id)
    if asset is None:
        raise KeyError(asset_id)
    if head(asset_id) != asset_id:
        raise Moved(asset_id)
    made = assets.ingest_bytes(data, asset["original_name"], source=asset["source"])
    done = supersede(asset_id, made["id"], summary=EDITED)
    return {"asset_id": made["id"], "version": done["version"], "name": asset["original_name"]}


def chat_files(conversation_id: str | None, before_turn: str | None = None) -> dict[str, dict]:
    """The files in a chat by name, each in its newest version. `edited` is the person's own change, and `given` says that
    the file is theirs: they brought it, whoever changed it since. `before_turn`: as they were when that turn began.

    Newest since it came into this chat. The same bytes are one asset, so a file attached a second time, here or in
    another chat, has what was made of it the first time as its newer versions. A person who attaches the original again
    means the original: until 2026-12-30 code opened the changed one, while the prompt showed the words of the original.

    Only what this chat or the person made of it. A CV written for one firm in one chat and for another in the next was the
    other firm's in both. And nothing of an answer that was asked for again: "in Spanish, not French" opened the French one.
    """
    if not conversation_id:
        return {}
    from ..context.service import _replaced
    turns = db.connect().execute("SELECT id, retry_of_turn_id, status FROM turns WHERE conversation_id = ?", (conversation_id,)).fetchall()
    gone = _replaced([tuple(t) for t in turns])
    ours = {t["id"] for t in turns} - gone
    rows = db.connect().execute(
        "SELECT a.id, a.original_name, a.source, a.created_at AS made, t.created_at AS came, t.id AS turn,"
        # The same change made again gives the same bytes, and so the file that is here already.
        "       EXISTS (SELECT 1 FROM asset_versions v WHERE v.asset_id = a.id AND v.created_by_turn_id = t.id) AS ours"
        "  FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id JOIN turns t ON t.id = ta.turn_id"
        " WHERE t.conversation_id = ? ORDER BY t.created_at, a.created_at", (conversation_id,)).fetchall()
    from . import service as assets

    out: dict[str, dict] = {}
    came_with: dict[str, str] = {}
    for r in rows:
        if (r["turn"] in gone or r["turn"] == before_turn) and not brought(r):
            continue
        history = versions(r["id"])
        now, last = r["id"], None
        for was, v in zip([None, *history], history):
            by = v["created_by_turn_id"]
            # The person's own change in the viewer has no turn: it belongs where they changed what this chat has.
            if v["created_at"] >= r["came"] and (by in ours and by != before_turn or by is None and was and was["asset_id"] == now):
                now, last = v["asset_id"], v
        asset = assets.get(now)
        if asset is None:
            continue
        said = (last["summary"] or "") if last else ""
        first = assets.get(history[0]["asset_id"]) if history else None
        given = brought(r) or (first is not None and first["source"] != "tool_output")
        name, n = r["original_name"], 2
        # Two different files of one name in one message: only the later one could be opened. In a later message it is a newer copy.
        while brought(r) and came_with.get(name) == r["turn"] and out[name]["came_as"] != r["id"]:
            name, n = f"{Path(r['original_name']).stem} ({n}){Path(r['original_name']).suffix}", n + 1
        came_with[name] = r["turn"] if brought(r) else ""
        out[name] = {**asset, "edited": said == EDITED or said.startswith(REVERTED), "given": given, "came_as": r["id"]}
    return out


def brought(row) -> bool:
    """There before the turn it came with: attached by the person, also when Primnox had made it in another chat."""
    return row["source"] != "tool_output" or (row["made"] < row["came"] and not row["ours"])


def superseded_assets(lineage_id: str) -> list[str]:
    """Assets in a lineage that are no longer the head.

    This is what retention="history" would prune. It is reported rather than
    acted on: deleting the bytes is only safe once nothing else references that
    sha256, and dedup means another asset row legitimately can. The pruning
    itself is left unbuilt rather than built wrong.
    """
    rows = db.connect().execute(
        "SELECT DISTINCT asset_id FROM asset_versions WHERE lineage_id=?", (lineage_id,),
    ).fetchall()
    current = db.connect().execute(
        "SELECT asset_id FROM asset_versions WHERE lineage_id=?"
        " ORDER BY version DESC LIMIT 1", (lineage_id,),
    ).fetchone()
    head_id = current["asset_id"] if current else None
    return [r["asset_id"] for r in rows if r["asset_id"] != head_id]
