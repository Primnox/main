"""Memory folders: how the memory agent (memory/agent.py) organises what it
remembers, the way a person keeps an organiser rather than one pile of notes.

One folder per person, pet, place, organisation, thing or activity in the
user's life, plus the speaker (F1). Every memory is filed in each folder it is
about, under one slot: `<folder id>.<key>`, the attribute it sets or adds to
(`F2.lives_in`, `F1.commute`). A slot holds ONE value at a time (where someone
lives, an employer) or MANY (hobbies, trips, events). The design comes from the
folder research (scripts/memory_folders/scratch_scripts/SPEC_FOLDERS.md).

Everything here is derived from `memories`: a memory with no filing is still a
memory, and search finds it as before. Every change is written to
`memory_actions` with what it was before, so any of it can be undone.
"""
from __future__ import annotations

import json
import re

from ..storage import db

SPEAKER = "F1"
TYPES = ("speaker", "person", "pet", "place", "organisation", "thing", "activity")
KINDS = ("fact", "event", "plan", "preference", "other")
HOLDS = ("one", "many")
# One saved message often sets several things ("I'm Ingrid, 58, a nurse at
# Haukeland"); more than this is filing every word.
MAX_SLOTS = 4

_SLOT = re.compile(r"^(F\d+)\.([a-z][a-z0-9_]{0,39})$")
_SPACES = re.compile(r"[\s-]+")


def _now() -> int:
    from . import service
    return service.now_ms()


def _folder(row) -> dict:
    out = dict(row)
    out["aliases"] = json.loads(out.get("aliases") or "[]")
    return out


# ── The log ──────────────────────────────────────────────────────────────────
def log(op: str, *, actor: str, memory_id: str | None = None, folder_id: str | None = None,
        detail: dict | None = None) -> int:
    with db.tx() as c:
        cur = c.execute(
            "INSERT INTO memory_actions (ts, actor, op, memory_id, folder_id, detail) VALUES (?,?,?,?,?,?)",
            (_now(), actor, op, memory_id, folder_id, json.dumps(detail or {}, ensure_ascii=False)))
        return int(cur.lastrowid)


def actions(memory_id: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM memory_actions", ()
    if memory_id:
        sql, args = sql + " WHERE memory_id=?", (memory_id,)
    rows = [dict(r) for r in db.connect().execute(sql + " ORDER BY id", args)]
    for r in rows:
        r["detail"] = json.loads(r["detail"] or "{}")
    return rows


def said_over(new_id: str) -> "set[str]":
    """The memories this one took the place of because the person said so (memory/lately.py), not by a guess."""
    return {a["memory_id"] for a in actions() if a["op"] == "replace" and a["undone_at"] is None and a["detail"].get("said") and a["detail"].get("new_id") == new_id}


# ── Folders ──────────────────────────────────────────────────────────────────
def folder(folder_id: str) -> dict | None:
    row = db.connect().execute("SELECT * FROM memory_folders WHERE id=? AND deleted_at IS NULL",
                               (folder_id,)).fetchone()
    return _folder(row) if row else None


def folders() -> list[dict]:
    rows = db.connect().execute("SELECT * FROM memory_folders WHERE deleted_at IS NULL").fetchall()
    return sorted((_folder(r) for r in rows), key=lambda f: int(f["id"][1:]))


def speaker() -> dict:
    """The user's own folder, made the first time it is needed."""
    with db.write_lock:
        found = folder(SPEAKER)
        if found:
            return found
        ts = _now()
        with db.tx() as c:
            c.execute("INSERT OR IGNORE INTO memory_folders (id, name, type, aliases, link, created_at, updated_at)"
                      " VALUES (?,?,?,?,?,?,?)", (SPEAKER, "Me", "speaker", "[]", "", ts, ts))
        log("new_folder", actor="code", folder_id=SPEAKER)
        return folder(SPEAKER)


def _next_id(c) -> str:
    ids = [int(r[0][1:]) for r in c.execute("SELECT id FROM memory_folders") if r[0][1:].isdigit()]
    return f"F{max(ids + [1]) + 1}"


def new_folder(name: str, type: str, *, link: str = "", aliases=(), actor: str = "agent") -> dict:
    name, type = (name or "").strip(), (type or "").strip().lower()
    if not name:
        raise ValueError("a folder needs a name")
    if type not in TYPES or type == "speaker":
        raise ValueError(f"type must be one of {', '.join(t for t in TYPES if t != 'speaker')}")
    clean = _clean_aliases(aliases, name)
    with db.write_lock:
        speaker()
        ts = _now()
        with db.tx() as c:
            fid = _next_id(c)
            c.execute("INSERT INTO memory_folders (id, name, type, aliases, link, created_at, updated_at)"
                      " VALUES (?,?,?,?,?,?,?)",
                      (fid, name, type, json.dumps(clean, ensure_ascii=False), (link or "").strip(), ts, ts))
        log("new_folder", actor=actor, folder_id=fid)
        return folder(fid)


def find_folder(name: str, link: str = "") -> dict | None:
    """The folder with this name AND this link, ignoring case: identity is the
    name together with how it relates to the user, never the name alone."""
    want = ((name or "").strip().lower(), (link or "").strip().lower())
    return next((f for f in folders() if (f["name"].lower(), f["link"].lower()) == want), None)


def _clean_aliases(aliases, name: str = "", keep=()) -> list[str]:
    out = list(keep)
    for a in aliases or ():
        a = str(a).strip()
        if a and a.lower() != name.lower() and a.lower() not in {x.lower() for x in out}:
            out.append(a)
    return out


def update_folder(folder_id: str, *, name: str | None = None, add_aliases=(), link: str | None = None,
                  actor: str = "agent") -> dict | None:
    with db.write_lock:
        before = folder(folder_id)
        if before is None:
            return None
        new_name = (name or "").strip() or before["name"]
        aliases = _clean_aliases(add_aliases, new_name, keep=before["aliases"])
        new_link = before["link"] if link is None else link.strip()
        with db.tx() as c:
            c.execute("UPDATE memory_folders SET name=?, aliases=?, link=?, updated_at=? WHERE id=?",
                      (new_name, json.dumps(aliases, ensure_ascii=False), new_link, _now(), folder_id))
        log("update_folder", actor=actor, folder_id=folder_id,
            detail={"before": {k: before[k] for k in ("name", "aliases", "link")}})
        return folder(folder_id)


def named(text: str) -> list[str]:
    """Folders whose name or an alias the text uses, as whole words."""
    hits = []
    for f in folders():
        if f["type"] == "speaker":
            continue
        for word in [f["name"], *f["aliases"]]:
            if word and re.search(rf"(?<![\w]){re.escape(word)}(?![\w])", text, re.I):
                hits.append(f["id"])
                break
    return hits


# ── Slots ────────────────────────────────────────────────────────────────────
def normal_slot(slot: str) -> str:
    """'F10.Trips With Arne' -> 'F10.trips_with_arne'; anything else is left for
    parse_slot to refuse."""
    fid, dot, key = (slot or "").strip().partition(".")
    if not dot:
        return (slot or "").strip()
    return fid.upper() + "." + _SPACES.sub("_", key.strip()).lower()


def parse_slot(slot: str) -> tuple[str, str]:
    m = _SLOT.match((slot or "").strip())
    if not m:
        raise ValueError(f"slot {slot!r} is not <folder id>.<snake_case key>, e.g. F1.commute")
    if folder(m.group(1)) is None:
        raise ValueError(f"no folder {m.group(1)}")
    return m.group(1), m.group(2)


def ensure_slot(slot: str, holds: str) -> str:
    """Make the slot if it is new; returns how many values it holds. The first
    word on that stands: a slot does not change between one and many."""
    fid, key = parse_slot(slot)
    holds = holds if holds in HOLDS else "one"
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO memory_slots (folder_id, key, holds, created_at) VALUES (?,?,?,?)",
                  (fid, key, holds, _now()))
        return c.execute("SELECT holds FROM memory_slots WHERE folder_id=? AND key=?", (fid, key)).fetchone()[0]


def slots(folder_id: str | None = None) -> dict[str, str]:
    sql, args = "SELECT folder_id, key, holds FROM memory_slots", ()
    if folder_id:
        sql, args = sql + " WHERE folder_id=?", (folder_id,)
    return {f"{r[0]}.{r[1]}": r[2] for r in db.connect().execute(sql + " ORDER BY created_at, key", args)}


# ── Filing ───────────────────────────────────────────────────────────────────
def filing(memory_id: str) -> dict | None:
    return filings([memory_id]).get(memory_id)


def filings(memory_ids) -> dict[str, dict]:
    """For each filed memory: its slots in the order they were given ("slot" is
    the first), the kind given with the first, and every folder it sits in,
    each slot's own folder before the others."""
    ids = list(memory_ids)
    if not ids:
        return {}
    out: dict[str, dict] = {}
    marks = ",".join("?" * len(ids))
    rows = db.connect().execute(
        f"SELECT f.memory_id, f.folder_id, f.slot, f.kind, f.is_primary FROM memory_filing f"
        f" JOIN memory_folders d ON d.id = f.folder_id AND d.deleted_at IS NULL"
        f" WHERE f.memory_id IN ({marks}) ORDER BY f.rowid", ids).fetchall()
    per: dict[str, dict[str, list]] = {}
    for r in rows:
        entry = out.setdefault(r["memory_id"], {"slot": r["slot"], "slots": [], "kind": r["kind"], "folders": []})
        if r["slot"] not in entry["slots"]:
            entry["slots"].append(r["slot"])
        per.setdefault(r["memory_id"], {}).setdefault(r["slot"], []).append((not r["is_primary"], r["folder_id"]))
    for mid, entry in out.items():
        seen = []
        for slot in entry["slots"]:
            seen += [f for _, f in sorted(per[mid][slot]) if f not in seen]
        entry["folders"] = seen
    return out


def _rows(memory_id: str) -> list[dict]:
    return [dict(r) for r in db.connect().execute(
        "SELECT folder_id, slot, kind, is_primary FROM memory_filing WHERE memory_id=? ORDER BY rowid",
        (memory_id,))]


def file(memory_id: str, folder_ids, slot: str, kind: str = "fact", *, only: bool = False,
         actor: str = "agent") -> dict:
    """File a memory under `slot`, in the slot's folder and every other folder
    given. A memory can set several slots ("I'm Ingrid, 58" is a name and an
    age), at most MAX_SLOTS; filing under a slot it has already updates that
    slot's folders, and `only` drops every other slot."""
    fid, _ = parse_slot(slot)
    kind = kind if kind in KINDS else "fact"
    wanted = [fid] + [f for f in folder_ids if f != fid]
    missing = [f for f in wanted if folder(f) is None]
    if missing:
        raise ValueError(f"no folder {', '.join(missing)}")
    with db.write_lock:
        before = _rows(memory_id)
        others = {r["slot"] for r in before} - {slot}
        if not only and len(others) >= MAX_SLOTS:
            raise ValueError(f"a memory has at most {MAX_SLOTS} slots; it already has {', '.join(sorted(others))}")
        ts = _now()
        with db.tx() as c:
            if only:
                c.execute("DELETE FROM memory_filing WHERE memory_id=?", (memory_id,))
            else:
                c.execute("DELETE FROM memory_filing WHERE memory_id=? AND slot=?", (memory_id, slot))
            c.executemany(
                "INSERT INTO memory_filing (memory_id, folder_id, slot, kind, is_primary, created_at)"
                " VALUES (?,?,?,?,?,?)",
                [(memory_id, f, slot, kind, int(f == fid), ts) for f in dict.fromkeys(wanted)])
        log("file", actor=actor, memory_id=memory_id, folder_id=fid, detail={"before": before})
        return filing(memory_id)


def _restore_rows(memory_id: str, rows: list[dict]) -> None:
    ts = _now()
    with db.tx() as c:
        c.execute("DELETE FROM memory_filing WHERE memory_id=?", (memory_id,))
        c.executemany(
            "INSERT OR IGNORE INTO memory_filing (memory_id, folder_id, slot, kind, is_primary, created_at)"
            " VALUES (?,?,?,?,?,?)",
            [(memory_id, r["folder_id"], r["slot"], r["kind"], r["is_primary"], ts) for r in rows])


def members(folder_id: str, *, before_ms: int | None = None, among=None) -> list[dict]:
    """The standing memories filed in a folder, oldest first: not forgotten, not
    retired (unless what retired them was forgotten). `before_ms` keeps those
    said before that moment; `among` keeps only these ids."""
    from . import service
    conn = db.connect()
    forgotten = service._forgotten_links(conn)
    rows = conn.execute(
        "SELECT m.id, m.text, m.created_at, m.superseded_by, f.slot, f.kind FROM memory_filing f"
        " JOIN memories m ON m.id = f.memory_id WHERE f.folder_id=? AND m.deleted_at IS NULL"
        " ORDER BY m.created_at, m.rowid", (folder_id,)).fetchall()
    out, seen = [], set()
    for r in rows:
        if r["id"] in seen or service._successor(r["superseded_by"], forgotten) is not None:
            continue
        if before_ms is not None and r["created_at"] >= before_ms:
            continue
        if among is not None and r["id"] not in among:
            continue
        seen.add(r["id"])
        out.append({k: r[k] for k in ("id", "text", "created_at", "slot", "kind")})
    return out


# ── The index ────────────────────────────────────────────────────────────────
def describe(f: dict) -> str:
    bits = [f["type"]] + ([f["link"]] if f["link"] else []) + (
        [f"also: {', '.join(f['aliases'])}"] if f["aliases"] else [])
    return f"{f['id']} {f['name']} ({'; '.join(bits)})"


def index_text() -> str:
    """One line per folder with its slots: what the agent always sees."""
    have = slots()
    lines = []
    for f in folders():
        mine = [f"{s.split('.', 1)[1]} ({h})" for s, h in have.items() if s.split(".", 1)[0] == f["id"]]
        lines.append(f"{describe(f)} - " + (f"slots: {', '.join(mine)}" if mine else "no slots yet"))
    return "\n".join(lines)



def labels(memory_ids) -> dict[str, str]:
    """"Me · commute" for each filed memory: its slot's folder and key."""
    names = {f["id"]: f["name"] for f in folders()}
    out = {}
    for mid, f in filings(memory_ids).items():
        fid, key = f["slot"].split(".", 1)
        out[mid] = f"{names.get(fid, fid)} · {key}"
    return out


def about(memory_ids) -> dict[str, list[dict]]:
    """Who or what each filed memory is about, for the Memory screen: every folder it
    sits in but the user's own. What isn't here is about the user, or was never filed."""
    names = {f["id"]: {"id": f["id"], "name": f["name"], "type": f["type"], "link": f["link"]}
             for f in folders() if f["id"] != SPEAKER}
    found = {mid: [names[f] for f in entry["folders"] if f in names] for mid, entry in filings(memory_ids).items()}
    return {mid: them for mid, them in found.items() if them}


def grouped(rows: list[dict], *, safety) -> str:
    """The prompt's memory lines, under one heading per folder, each with the day
    it was said. Safety facts come first, under their own heading, so a clipped
    block keeps them."""
    from .head import _day
    filed = filings(r["id"] for r in rows)
    known = {f["id"]: f for f in folders()}
    # The prompt's scan reads four columns only (memory/service.py::_active_tuples).
    ids = [r["id"] for r in rows]
    said = dict(db.connect().execute(
        f"SELECT id, created_at FROM memories WHERE id IN ({','.join('?' * len(ids))})", ids).fetchall()) if ids else {}
    groups: dict[str, list[str]] = {}
    order: dict[str, tuple] = {}

    def heading(r) -> tuple[str, tuple]:
        if safety(r["text"]):
            return "Health and safety", (0, 0)
        f = known.get((filed.get(r["id"]) or {}).get("folders", [None])[0])
        if f is None:
            return "Other", (3, 0)
        title = f["name"] + (f" ({f['link']})" if f["link"] else "")
        return title, (1 if f["type"] == "speaker" else 2, int(f["id"][1:]))

    for r in rows:
        title, rank = heading(r)
        day = said.get(r["id"], r.get("created_at"))
        groups.setdefault(title, []).append(f"- {r['text']}" + (f" ({_day(day)})" if day else ""))
        order.setdefault(title, rank)
    return "\n\n".join(f"{t}:\n" + "\n".join(groups[t]) for t in sorted(groups, key=lambda t: order[t]))

# ── Undo ─────────────────────────────────────────────────────────────────────
def undo(action_id: int, *, actor: str = "user") -> bool:
    """Undo one logged change. Retirements are undone through the memory service,
    which checks them again first."""
    from . import service
    row = db.connect().execute("SELECT * FROM memory_actions WHERE id=? AND undone_at IS NULL",
                               (action_id,)).fetchone()
    if row is None:
        return False
    detail = json.loads(row["detail"] or "{}")
    op, mid, fid = row["op"], row["memory_id"], row["folder_id"]
    done = True
    with db.write_lock:
        if op == "new_folder":
            if fid == SPEAKER:
                return False
            with db.tx() as c:
                c.execute("UPDATE memory_folders SET deleted_at=? WHERE id=? AND deleted_at IS NULL", (_now(), fid))
        elif op == "update_folder":
            b = detail.get("before") or {}
            with db.tx() as c:
                c.execute("UPDATE memory_folders SET name=?, aliases=?, link=?, updated_at=? WHERE id=?",
                          (b.get("name"), json.dumps(b.get("aliases") or [], ensure_ascii=False),
                           b.get("link") or "", _now(), fid))
        elif op == "file":
            _restore_rows(mid, detail.get("before") or [])
        elif op == "rename":
            now = service.get(mid)
            done = now is not None and not now["deleted_at"] and now["text"] == detail.get("new_text") and service.update(mid, detail.get("old_text", ""))
        elif op in ("replace", "keep"):
            new = service.get(detail.get("new_id") or "")
            if new is None:
                return False
            cand = {"id": mid, "text": detail.get("old_text", "")}
            moved = service.apply_head(new["id"], new["text"], [] if op == "replace" else [cand],
                                       [cand] if op == "replace" else [])
            done = bool(moved["retired"] or moved["restored"])
        else:
            return False
        if done:
            with db.tx() as c:
                c.execute("UPDATE memory_actions SET undone_at=? WHERE id=?", (_now(), action_id))
    return done
