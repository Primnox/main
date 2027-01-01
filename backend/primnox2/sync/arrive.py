"""What a browser wrote, or another PC, into this database.

The newest version of a thing stands: one that was changed here later than there is left as it is, and sent. A deleted chat is
deleted here too. Facts pass the gates of this PC's own memory (memory/service.py): what it never keeps it doesn't keep because
a browser did, and one that both had learned under two ids becomes one, the same one on whichever PC decides it.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field

from ..storage import db
from . import seal, shape, state

log = logging.getLogger("primnox2.sync")

_ENDED = ("completed", "failed", "cancelled")
_TITLE = 200


class NotYet(Exception):
    """What it belongs to isn't here: the id of that."""


@dataclass
class Arrived:
    """What there is to tell the open window."""
    chats: "set[str]" = field(default_factory=set)      # something in them changed
    gone: "set[str]" = field(default_factory=set)
    list_changed: bool = False
    memory: bool = False
    unread: int = 0                                     # records that this key doesn't open
    opened: int = 0
    agreed: "list[tuple[dict, bool]]" = field(default_factory=list)     # taken; the flag: here it came out as something else
    kept: "set[str]" = field(default_factory=set)                       # chats deleted there that stay here all the same
    known: int = 0                                      # records there was nothing to do about: this key's, then
    missed: "list[int]" = field(default_factory=list)   # where in the account's count those are that this PC couldn't write down just now
    broken: "set[str]" = field(default_factory=set)     # and which they are
    again: bool = False                                 # a chat came whose replies had come before it

    def __bool__(self) -> bool:
        return bool(self.chats or self.gone or self.list_changed or self.memory)


def take(user_id: str, key: bytes, rows: "list[dict]") -> Arrived:
    out = Arrived()
    changed_here = state.waiting()
    new: "dict[str, list[tuple[dict, dict | None]]]" = {"folder": [], "conv": [], "turn": [], "art": [], "mem": [], "marks": [], "gone": []}
    latest = {r["id"]: r for r in rows}                 # the same thing twice in one go: the last one
    for r in latest.values():
        rid, ts, deleted = r["id"], int(r.get("ts") or 0), r.get("deleted") is True
        kind = _kind(rid)
        if kind is None:
            continue
        had = state.known(user_id, rid)
        if had and had["how"] != "waits" and had["ts"] == ts and (had["how"] == "gone") == deleted:
            out.known += 1
            continue                                    # what this PC sent itself
        if deleted:
            new["gone"].append((r, None))
            continue
        # A change made here, and not sent yet, that is newer than this one. Those with no time of their own (a first look at
        # everything) are older than anything.
        if changed_here.get(rid, 0) > ts and _still_differs(user_id, key, rid, had):
            continue
        try:
            said = seal.open_record(key, str(r.get("kind")), rid, r.get("body"))
            out.opened += 1
        except seal.SealError:
            out.unread += 1
            continue
        if isinstance(said, dict):
            new[kind].append((r, said))

    for how, one in (("folder", _folder), ("conv", _conversation), ("turn", _turn), ("art", _artifact)):
        for r, said in sorted(new[how], key=lambda x: (x[1].get("seq") if isinstance(x[1].get("seq"), int) else 0, x[0]["ts"])):
            _each(one, user_id, key, r, said, out)
    if new["mem"]:
        _memories(user_id, key, new["mem"], out)
    for r, said in new["marks"]:
        _marks(user_id, said)
        state.keep(user_id, [(r["id"], None, int(r["ts"]), "", "sent", 1)])
    for r, _ in sorted(new["gone"], key=lambda x: _kind(x[0]["id"]) != "conv"):
        _each(_gone, user_id, key, r, None, out)
    _agree(user_id, key, out.agreed)
    out.chats -= out.gone
    out.again = out.list_changed and state.waited_for(user_id)
    return out


def _kind(record_id: str) -> "str | None":
    if record_id.startswith("conv_"):
        return "conv"
    if record_id.startswith("turn_"):
        return "turn"
    if record_id == "set_memread":
        return "marks"
    for what in ("folder", "mem", "art"):
        if record_id.startswith(f"set_{what}_"):
            return what
    return None                                         # the web's own settings and list of files


_last = threading.local()


def _give_way() -> None:
    """Between two records: whoever waits for the database gets it now. The lock goes to whoever asks first, and this loop asks
    again at once: while a whole account came in for the first time (3,100 records), a message sent meanwhile waited 4 seconds."""
    if time.monotonic() - getattr(_last, "at", 0.0) > 0.02:
        time.sleep(0.002)
        _last.at = time.monotonic()


def _each(one, user_id: str, key: bytes, r: dict, said, out: Arrived) -> None:
    """One that can't be taken doesn't hold up the others. But it was counted as taken too, and never asked for again: with the database
    busy for five seconds a chat was gone from this PC for good, and a reply that came before its chat left an empty one (2026-12-31)."""
    _give_way()
    try:
        one(user_id, key, r, said, out)
    except NotYet as no:
        if str(no) in out.broken:                       # its chat came as well, and couldn't be written down
            _missed(r, out)
        else:
            state.keep(user_id, [(r["id"], str(no), int(r["ts"]), "", "waits", 1)])
    except Exception as exc:                            # noqa: BLE001
        log.warning("a record from the web wasn't taken (%s)", _kind(r["id"]), exc_info=True)
        if _passes(exc):
            _missed(r, out)


def _missed(r: dict, out: Arrived) -> None:
    out.missed.append(int(r["seq"]))
    out.broken.add(r["id"])


def _passes(exc: Exception) -> bool:
    """Is it this PC, and not the record? A busy database, a full disk. By its name, as SQLCipher has an OperationalError of its own."""
    return isinstance(exc, OSError) or type(exc).__name__ == "OperationalError"


def _still_differs(user_id: str, key: bytes, record_id: str, had: "dict | None") -> bool:
    try:
        now = shape.body(user_id, record_id)
    except (shape.Stays, shape.TooLarge):
        return False
    return now is None or not had or shape.says(key, now) != had["says"]


def _agree(user_id: str, key: bytes, taken: "list[tuple[dict, bool]]") -> None:
    """Both sides have these now. What each says is taken from this database: a field that this PC doesn't keep is no change to
    send back. At the end and not one by one, because what goes is judged by a chat's replies, and they come after their chat.
    With the flag, the account has to hear what became of it here."""
    state.keep(user_id, [(r["id"], r.get("conversation_id"), int(r["ts"]), "", "sent", 1) for r, _ in taken])
    rows = []
    with shape.one_look():
        for r, differs in taken:
            try:
                now = None if differs else shape.body(user_id, r["id"])
            except (shape.Stays, shape.TooLarge):
                now = None
            if now:
                rows.append((r["id"], r.get("conversation_id"), int(r["ts"]), shape.says(key, now), "sent", 1))
    state.keep(user_id, rows)
    state.look_again([r["id"] for r, differs in taken if differs])


# ── reading what a browser may have written ──────────────────────────────────
def _int(v) -> "int | None":
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) < 1e15 else None


def _text(v, most: "int | None" = None) -> str:
    text = v if isinstance(v, str) else ""
    text = text.encode("utf-8", "replace").decode("utf-8")      # a lone half of an emoji can't be stored
    return text[:most] if most else text


def _exists(c, table: str, row_id) -> bool:
    return isinstance(row_id, str) and c.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is not None


# ── projects ─────────────────────────────────────────────────────────────────
def _folder(user_id: str, key: bytes, r: dict, said: dict, out: Arrived) -> None:
    from ..chat import turns
    fid, name = r["id"][len("set_"):], _text(said.get("name"), 120).strip()
    if not name:
        return
    told = _text(said.get("instructions"), turns.FOLDER_INSTRUCTIONS_MAX).strip()
    with db.tx() as c:
        c.execute("INSERT INTO folders (id, name, created_at) VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET name = excluded.name",
                  (fid, name, _int(said.get("created_at")) or int(r["ts"])))
        had = c.execute("SELECT text FROM folder_instructions WHERE folder_id = ?", (fid,)).fetchone()
        if (had["text"] if had else "") != told:
            c.execute("DELETE FROM folder_instructions WHERE folder_id = ?", (fid,))
            if told:
                c.execute("INSERT INTO folder_instructions (folder_id, text, updated_at) VALUES (?,?,?)", (fid, told, int(r["ts"])))
        if said.get("memory_off") is True:              # off comes along; on is only ever switched here
            c.execute("INSERT OR IGNORE INTO folder_memory_off (folder_id) VALUES (?)", (fid,))
    out.list_changed = True
    out.agreed.append((r, False))


# ── chats ────────────────────────────────────────────────────────────────────
def _conversation(user_id: str, key: bytes, r: dict, said: dict, out: Arrived) -> None:
    from ..chat import turns
    cid, ts = r["id"], int(r["ts"])
    if f"set_{said.get('folder_id')}" in out.broken:
        raise OSError("its project couldn't be written down")           # with it, the next time: else it would stay outside of it
    title = _text(said.get("title"), _TITLE).strip() or turns.DEFAULT_TITLE
    pinned, archived = _int(said.get("pinned_at")), _int(said.get("archived_at"))
    from ..chat import titles
    with db.tx() as c:
        before = c.execute("SELECT title FROM conversations WHERE id = ?", (cid,)).fetchone()
        had = before["title"] if before else None
        folder = said.get("folder_id") if _exists(c, "folders", said.get("folder_id")) else None
        if _exists(c, "conversations", cid):
            # As the row's own setters do, `updated_at` stays: a new name is no new message.
            c.execute("UPDATE conversations SET title = ?, folder_id = ?, pinned_at = ?, archived_at = ? WHERE id = ?", (title, folder, pinned, archived, cid))
        else:
            made = _int(said.get("created_at")) or ts
            c.execute("INSERT INTO conversations (id, title, folder_id, incognito, created_at, updated_at, archived_at, pinned_at) VALUES (?,?,?,0,?,?,?,?)",
                      (cid, title, folder, made, max(made, ts), archived, pinned))
        if said.get("named") in titles.GIVERS:
            titles.write(c, cid, said["named"], _int(said.get("looked_at")) or 0)
        elif c.execute("SELECT 1 FROM conversation_names WHERE conversation_id = ?", (cid,)).fetchone() and title != had:
            c.execute("DELETE FROM conversation_names WHERE conversation_id = ?", (cid,))     # renamed by an app that doesn't say by whom
        if said.get("memory_off") is True and not turns.memory_is_off(cid):
            # What is off stays off: a browser can switch it off, not on. Not where it is off by its project already: moved out
            # of that, it would be off for a reason of its own that nobody gave.
            c.execute("INSERT OR IGNORE INTO conversation_memory_off (conversation_id) VALUES (?)", (cid,))
    out.list_changed = True
    out.agreed.append((r, turns.memory_is_off(cid) and said.get("memory_off") is not True))


# ── replies ──────────────────────────────────────────────────────────────────
def _turn(user_id: str, key: bytes, r: dict, said: dict, out: Arrived) -> None:
    tid, cid, ts = r["id"], r.get("conversation_id"), int(r["ts"])
    status = said.get("status")
    if status not in _ENDED:
        return                                          # still being written there: it comes again when it has ended
    asked = said.get("user_message") if isinstance(said.get("user_message"), dict) else {}
    reply = said.get("assistant_message") if isinstance(said.get("assistant_message"), dict) else None
    error = said.get("error") if isinstance(said.get("error"), dict) else None
    made = _int(asked.get("created_at")) or ts
    ended = max(made, _int((reply or {}).get("created_at")) or 0) or ts
    with db.tx() as c:
        if not _exists(c, "conversations", cid):
            raise NotYet(cid)
        if _exists(c, "turns", tid):
            # A finished turn is a record of what happened (CRS §5.2.3). What can still change is what a person puts beside it.
            _beside(c, tid, said, reply)
        else:
            seq = _int(said.get("seq")) or 0
            if seq < 1 or c.execute("SELECT 1 FROM turns WHERE conversation_id = ? AND seq_in_conversation = ?", (cid, seq)).fetchone():
                # Both went on with the chat before they heard of each other: this one comes after.
                seq = c.execute("SELECT COALESCE(MAX(seq_in_conversation), 0) + 1 FROM turns WHERE conversation_id = ?", (cid,)).fetchone()[0]
            again = said.get("retry_of") if _exists(c, "turns", said.get("retry_of")) else None
            c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, error_code, error_message, error_retryable, retry_of_turn_id,"
                      " created_at, completed_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (tid, cid, seq, status, _text(error.get("code"), 80) or "internal" if error else None, _text(error.get("message"), 2000) if error else None,
                       int(error.get("retryable") is True) if error else None, again, made, ended))
            _message(c, tid, "user", asked, made, None)
            if reply:
                # Written by a model somewhere else than on this PC, whichever it was.
                _message(c, tid, "assistant", reply, ended, json.dumps({"model": _text(said.get("model"), 200) or None, "local": False}))
            for n, s in enumerate(x for x in said.get("said") or [] if isinstance(x, dict) and _text(x.get("text"))):
                c.execute("INSERT INTO turn_said (turn_id, n, question, text, created_at) VALUES (?,?,?,?,?)",
                          (tid, n + 1, _text(s.get("question"), 600) if isinstance(s.get("question"), str) else None, _text(s.get("text"), 2000), _int(s.get("created_at")) or made))
            files = [{"id": _text(f.get("id"), 100), "name": _text(f.get("name"), 300), "kind": _text(f.get("kind"), 30), "sent": f.get("sent") is not False} for f in said.get("assets") or [] if isinstance(f, dict)]
            if files:
                c.execute("INSERT OR REPLACE INTO sync_files (turn_id, files) VALUES (?,?)", (tid, json.dumps(files)))
            _beside(c, tid, said, reply)
            c.execute("UPDATE conversations SET updated_at = MAX(updated_at, ?) WHERE id = ?", (ended, cid))
            _is_read(c, cid, seq)
    out.chats.add(cid)
    out.list_changed = True
    out.agreed.append((r, False))


def _is_read(c, cid: str, seq: int) -> None:
    """Memory has read this one where it was written, or left it alone there for a reason (memory/lately.py). Read here as well,
    the same fact would be kept twice in other words. Unless something of this PC's own before it is still to be read."""
    row = c.execute("SELECT through_seq FROM memory_lately_read WHERE conversation_id = ?", (cid,)).fetchone()
    through = row["through_seq"] if row else 0
    if seq > through and not c.execute("SELECT 1 FROM turns WHERE conversation_id = ? AND seq_in_conversation > ? AND seq_in_conversation < ?", (cid, through, seq)).fetchone():
        c.execute("INSERT INTO memory_lately_read VALUES (?, ?) ON CONFLICT(conversation_id) DO UPDATE SET through_seq = excluded.through_seq", (cid, seq))


def _message(c, turn_id: str, role: str, m: dict, at: int, usage: "str | None") -> None:
    from ..ids import MSG, new_id
    blocks = [b for b in m.get("blocks") or [] if isinstance(b, dict)] if isinstance(m.get("blocks"), list) else []
    c.execute("INSERT INTO messages (id, turn_id, role, text, partial, blocks, usage, created_at) VALUES (?,?,?,?,?,?,?,?)",
              (new_id(MSG), turn_id, role, _text(m.get("text")), int(m.get("partial") is True), json.dumps(blocks) if blocks else None, usage, _int(m.get("created_at")) or at))


def _beside(c, turn_id: str, said: dict, reply: "dict | None") -> None:
    """The thumb, and the notes in the margin."""
    rated = said.get("feedback")
    if isinstance(rated, dict) and rated.get("rating") in (1, -1) and reply:
        reason = _text(rated.get("reason"), 500) or None
        had = c.execute("SELECT rating, reason FROM turn_feedback WHERE turn_id = ?", (turn_id,)).fetchone()
        if had is None or (had["rating"], had["reason"]) != (rated["rating"], reason):
            c.execute("INSERT INTO turn_feedback (turn_id, rating, reason, created_at) VALUES (?,?,?,?) ON CONFLICT(turn_id) DO UPDATE SET"
                      " rating = excluded.rating, reason = excluded.reason, created_at = excluded.created_at", (turn_id, rated["rating"], reason, state.now_ms()))
    elif "feedback" in said:
        c.execute("DELETE FROM turn_feedback WHERE turn_id = ?", (turn_id,))
    if not isinstance(said.get("margin"), list):
        return
    from ..chat import margin
    notes = {}
    for n in said["margin"][:margin.PER_REPLY]:
        try:
            notes[_text(n["id"], 100)] = (*margin._place(n), margin._text(n), _int(n.get("created_at")) or 0, _int(n.get("updated_at")) or 0)
        except (margin.MarginError, KeyError, TypeError, AttributeError):
            continue
    for r in c.execute("SELECT id FROM margin_notes WHERE turn_id = ?", (turn_id,)).fetchall():
        if r["id"] not in notes:
            c.execute("DELETE FROM margin_notes WHERE id = ?", (r["id"],))
    for nid, n in notes.items():
        if nid and not c.execute("SELECT 1 FROM margin_notes WHERE id = ? AND (turn_id <> ? OR (place, size, length, text) = (?,?,?,?))", (nid, turn_id, *n[:4])).fetchone():
            c.execute("INSERT INTO margin_notes (id, turn_id, place, size, length, text, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)"
                      " ON CONFLICT(id) DO UPDATE SET place = excluded.place, size = excluded.size, length = excluded.length, text = excluded.text,"
                      " updated_at = excluded.updated_at", (nid, turn_id, *n))


# ── artifacts ────────────────────────────────────────────────────────────────
def _artifact(user_id: str, key: bytes, r: dict, said: dict, out: Arrived) -> None:
    from ..artifacts import service as artifacts
    aid, cid, ts = r["id"][len("set_"):], said.get("conversation_id"), int(r["ts"])
    kind = said.get("kind")
    if kind not in artifacts.KINDS or not isinstance(said.get("versions"), list):
        return
    versions = {}
    for v in said["versions"]:
        n = _int(v.get("version")) if isinstance(v, dict) else None
        if n and n > 0 and isinstance(v.get("content"), str) and len(v["content"]) <= artifacts.MAX_BYTES:
            versions[n] = v
    if not versions:
        return
    stored, language = artifacts._stored(kind, _text(said.get("language"), artifacts.LANGUAGE_MAX) or None if kind == "code" else None)
    title, both = _text(said.get("title"), artifacts.TITLE_MAX).strip() or "Untitled", False
    with db.tx() as c:
        if not _exists(c, "conversations", cid):
            raise NotYet(cid)
        made = _int(said.get("created_at")) or ts
        c.execute("INSERT INTO artifacts (id, conversation_id, title, kind, language, current_version, created_at, updated_at) VALUES (?,?,?,?,?,1,?,?)"
                  " ON CONFLICT(id) DO UPDATE SET title = excluded.title, updated_at = MAX(updated_at, excluded.updated_at)",
                  (aid, cid, title, stored, language, made, _int(said.get("updated_at")) or ts))
        top = c.execute("SELECT COALESCE(MAX(version), 0) FROM artifact_versions WHERE artifact_id = ?", (aid,)).fetchone()[0]
        for n in sorted(versions):
            v, was = versions[n], c.execute("SELECT content FROM artifact_versions WHERE artifact_id = ? AND version = ?", (aid, n)).fetchone()
            if was is not None and was["content"] == v["content"]:
                continue
            at = n
            if was is not None and not (n == max(versions) == top and v.get("summary") in artifacts.BY_HAND):
                # Worked on in both places since they last agreed: theirs goes on top, and neither is lost. But somebody typing
                # there saves the same version over and over.
                if n != max(versions):
                    continue
                at, both = max(top, n) + 1, True
            by = v.get("turn_id") if _exists(c, "turns", v.get("turn_id")) else None
            c.execute("INSERT INTO artifact_versions (artifact_id, version, content, summary, created_by_turn_id, created_at) VALUES (?,?,?,?,?,?)"
                      " ON CONFLICT(artifact_id, version) DO UPDATE SET content = excluded.content, summary = excluded.summary",
                      (aid, at, v["content"], _text(v.get("summary"), 300) or None, by, _int(v.get("created_at")) or ts))
        c.execute("UPDATE artifacts SET current_version = (SELECT MAX(version) FROM artifact_versions WHERE artifact_id = ?) WHERE id = ?", (aid, aid))
        pinned = _int(said.get("pinned_at"))
        if pinned:
            c.execute("INSERT OR IGNORE INTO artifact_pins (artifact_id, pinned_at) VALUES (?,?)", (aid, pinned))
        else:
            c.execute("DELETE FROM artifact_pins WHERE artifact_id = ?", (aid,))
    if isinstance(said.get("data"), dict):
        try:
            artifacts.set_data(aid, said["data"])
        except (artifacts.ArtifactError, OSError):
            pass
    out.chats.add(cid)
    out.agreed.append((r, both))


# ── memory ───────────────────────────────────────────────────────────────────
def _marks(user_id: str, said: dict) -> None:
    from ..memory import kept_out
    state.keep_marks(user_id, {"through": said.get("through") or {}, "never": said.get("never") or []})
    c = db.connect()
    for cid in state.marks(user_id)["never"]:           # "Don't save this", said there
        if _exists(c, "conversations", cid) and not c.execute("SELECT 1 FROM memory_kept_out WHERE kind = 'chat' AND what = ?", (cid,)).fetchone():
            kept_out.chat(cid)


def _memories(user_id: str, key: bytes, rows: "list[tuple[dict, dict]]", out: Arrived) -> None:
    from ..memory import service
    if service.is_paused():
        # Switched off here: nothing is written into it. When it is on again, all of it is read once more.
        state.passed_over(user_id)
        return
    fresh: "list[str]" = []
    given: "dict[str, dict]" = {}
    for r, said in rows:
        mid = r["id"][len("set_"):]
        _give_way()
        try:
            if service.get(mid) is None:
                if not _new_fact(mid, r, said):
                    state.keep(user_id, [(r["id"], None, int(r["ts"]), "", "refused", 1)])
                    continue
                fresh.append(mid)
            else:
                _changed_fact(mid, said)
        except service.MemoryRejected:
            pass                                        # this PC keeps its own wording of it
        except Exception:                               # noqa: BLE001
            log.warning("a fact from the web wasn't taken", exc_info=True)
            continue
        given[mid] = {"row": r, "said": said}
    _successors(given)
    double = _settle(user_id, fresh)
    for mid, g in given.items():
        out.agreed.append((g["row"], mid in double))
    out.memory = out.memory or bool(given)


def _new_fact(mid: str, r: dict, said: dict) -> bool:
    from ..cognition import topics
    from ..memory import service
    try:
        text = service._vet(_text(said.get("text")))
    except ValueError as exc:                           # MemoryRejected and MemoryTooLong are both that
        log.info("a fact from the web is of a kind that isn't kept here (%s)", type(exc).__name__)
        return False
    topic, kind = topics.classify(text)
    made = _int(said.get("created_at")) or int(r["ts"])
    with db.tx() as c:
        cid = said.get("conversation_id") if _exists(c, "conversations", said.get("conversation_id")) else None
        tid = said.get("turn_id") if _exists(c, "turns", said.get("turn_id")) else None
        c.execute("INSERT INTO memories (id, text, category, provenance, conversation_id, turn_id, topic, kind, created_at, updated_at, deleted_at)"
                  " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (mid, text, service.DEFAULT_CATEGORY, service.INFERRED if said.get("provenance") == "inferred_chat" else service.EXPLICIT, cid, tid,
                   topic or "", kind, made, _int(said.get("updated_at")) or made, _int(said.get("deleted_at"))))
    return True


def _changed_fact(mid: str, said: dict) -> None:
    from ..memory import service
    row = service.get(mid)
    text = _text(said.get("text")).strip()
    if text and text != row["text"]:
        service.update(mid, text)
    if said.get("deleted_at") and not row["deleted_at"]:
        service.forget(mid)
    elif row["deleted_at"] and not said.get("deleted_at"):
        service.restore(mid)


def _successors(given: "dict[str, dict]") -> None:
    """Which of them has been replaced by which. After all are there: a fact may come before the one that replaced it."""
    with db.tx() as c:
        for mid, g in given.items():
            after = g["said"].get("superseded_by")
            if not isinstance(after, str) or after == mid:
                continue
            if _exists(c, "memories", after):
                c.execute("UPDATE memories SET superseded_by = ? WHERE id = ? AND superseded_by IS NOT ?", (after, mid, after))
            else:
                # Replaced by one that stays on another PC. It isn't true any more, and that is all that is known here.
                c.execute("UPDATE memories SET deleted_at = COALESCE(deleted_at, ?) WHERE id = ?", (_int(g["said"].get("updated_at")) or state.now_ms(), mid))


def _stays(user_id: str, mid: str) -> bool:
    try:
        shape.body(user_id, f"set_{mid}")
        return False
    except shape.Stays:
        return True


def _settle(user_id: str, fresh: "list[str]") -> "set[str]":
    """The new ones among what is known here. Those that turned out differently than the account has them come back."""
    from ..cognition import conflict
    from ..memory import kept_out, renamed, service
    double: "set[str]" = set()
    threshold = service._threshold()
    for mid in fresh:
        _give_way()
        with db.write_lock:
            me = service.get(mid)
            if me is None or me["deleted_at"] or me["superseded_by"]:
                continue
            same = next((m for m in service._active_rows() if m["id"] != mid
                         and (service._similarity(me["text"], m["text"]) >= threshold and conflict.restates(me["text"], m["text"])
                              or service._goes_on(m["text"], me["text"]) or service._goes_on(me["text"], m["text"]))), None)
            meaning = None if same else service._meaning_of(me["text"], mid)
            with db.tx() as c:
                ts = state.now_ms()
                if same is not None:
                    # The first of the two stands, by a rule that needs nobody else: two PCs that each kept their own would each
                    # have retired the other's, and nothing would have been left. But the longer of "allergic to nuts" and
                    # "allergic to nuts, so it must be said" is the one that says more.
                    mine = c.execute("SELECT id, text, created_at FROM memories WHERE id = ?", (mid,)).fetchone()
                    other = c.execute("SELECT id, text, created_at FROM memories WHERE id = ?", (same["id"],)).fetchone()
                    # And one that was learned from a model on this PC isn't on the account: what the account has must not end by it.
                    stands, goes = sorted((mine, other), key=lambda m: (_stays(user_id, m["id"]), -len(m["text"]) if service._goes_on(mine["text"], other["text"])
                                                                        or service._goes_on(other["text"], mine["text"]) else 0, m["created_at"], m["id"]))
                    c.execute("UPDATE memories SET superseded_by = ?, updated_at = ? WHERE id = ?", (stands["id"], ts, goes["id"]))
                    if goes["id"] == mid:
                        double.add(mid)
                        continue
                else:
                    service._rejudge(c, dict(c.execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()), ts, meaning=meaning)
                    if c.execute("SELECT superseded_by FROM memories WHERE id = ?", (mid,)).fetchone()[0]:
                        double.add(mid)
                        continue
        kept_out.wished(me["text"])
        renamed.carry_over(mid, me["text"])
    return double


# ── deleted ──────────────────────────────────────────────────────────────────
def _gone(user_id: str, key: bytes, r: dict, _said, out: Arrived) -> None:
    from ..artifacts import service as artifacts
    from ..chat import turns
    from ..memory import erasing, service
    rid, ts, kind = r["id"], int(r["ts"]), _kind(r["id"])
    here = rid[len("set_"):]
    c = db.connect()
    if kind == "conv" and _exists(c, "conversations", rid):
        if c.execute("SELECT 1 FROM code_sessions WHERE conversation_id = ?", (rid,)).fetchone() or shape.held_here(rid):
            # It went on with a model on this PC, and that part was never there to be deleted.
            out.kept.add(rid)
            state.drop_turns(user_id, [rid])
            state.keep(user_id, [(rid, rid, ts, "", "stays", 0)])
            return
        if c.execute("SELECT 1 FROM turns t LEFT JOIN sync_records s ON s.id = t.id AND s.user_id = ? WHERE t.conversation_id = ?"
                     " AND (t.created_at > ? OR t.completed_at IS NULL OR s.id IS NULL)", (user_id, rid, ts)).fetchone():
            # Words that whoever deleted it had not seen: written since, or while this PC was offline. It is sent again, whole.
            out.kept.add(rid)
            state.drop_chat(user_id, rid)
            state.keep(user_id, [(rid, rid, ts, "", "sent", 0)])
            return
        turns.delete_conversation(rid)
        out.gone.add(rid)
        out.list_changed = True
    elif kind == "turn" and _exists(c, "turns", rid):
        with db.wiping(), db.tx() as t:
            t.execute("DELETE FROM turns WHERE id = ?", (rid,))
        if r.get("conversation_id"):
            out.chats.add(r["conversation_id"])
    elif kind == "folder" and _exists(c, "folders", here):
        turns.delete_folder(here)
        out.list_changed = True
    elif kind == "art" and _exists(c, "artifacts", here):
        if c.execute("SELECT conversation_id FROM artifacts WHERE id = ?", (here,)).fetchone()[0] in out.kept:
            state.keep(user_id, [(rid, None, ts, "", "sent", 0)])       # went there with its chat, which goes back
            state.look_again([rid])
            return
        artifacts.delete(here)
    elif kind == "mem" and (row := service.get(here)):
        if not row["deleted_at"]:
            service.forget(here)
        erasing.erase([here])
        out.memory = True
    if kind == "conv":
        state.drop_turns(user_id, [rid])
    state.keep(user_id, [(rid, r.get("conversation_id"), ts, "", "gone", 0)])
