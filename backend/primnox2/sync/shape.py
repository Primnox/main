"""One chat, reply, project, fact or artifact of this database as Primnox Web writes it (frontend/src/web/store.ts), and what stays here.

What stays on this PC, whoever switched this on:

- incognito chats, which are in no table at all;
- a chat that a model on this PC has answered in, from then on and for good, and what was learned in it. Somebody who takes a
  local model for a talk means it to stay ("What is off stays off, what is local stays local");
- a chat nothing has answered in yet: nobody knows with which model it goes on;
- Code sessions. The web has none, and they are full of a project's files;
- the bytes of files. The web shows their names.
"""
from __future__ import annotations

import contextlib
import json
import threading

from ..storage import db
from . import state

# frontend/src/web/artifacts.ts: what the web can keep of one artifact.
MOST_CONTENT, MOST_ARTIFACT, MOST_DATA = 200_000, 360_000, 100_000


class Stays(Exception):
    """This one doesn't leave the PC."""


def kind_of(record_id: str) -> str:
    return record_id.split("_", 1)[0]


# ── what stays ───────────────────────────────────────────────────────────────
_look = threading.local()


@contextlib.contextmanager
def one_look():
    """While many are looked at in a row, a chat is judged once and not again for each of its replies."""
    _look.seen = {}
    try:
        yield
    finally:
        _look.seen = None


def _once(what: tuple, make):
    seen = getattr(_look, "seen", None)
    if seen is None:
        return make()
    if what not in seen:
        seen[what] = make()
    return seen[what]


def _replies(conversation_id: str) -> "list[bool | None]":
    """Of each finished reply: did a model on this PC write it? None when nobody wrote that down (stopped, or broken off)."""
    return _once(("replies", conversation_id), lambda: _read_replies(conversation_id))


def _read_replies(conversation_id: str) -> "list[bool | None]":
    out: "list[bool | None]" = []
    for r in db.connect().execute("SELECT m.usage FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role = 'assistant'",
                                  (conversation_id,)):
        out.append(_local(r["usage"]))
    return out


def _local(usage: "str | None") -> "bool | None":
    try:
        said = json.loads(usage or "null")
    except ValueError:
        return None
    if not isinstance(said, dict) or not said:
        return None
    if isinstance(said.get("local"), bool):
        return said["local"]
    # Replies from before it was written down (chat/usage.py judges them in the same way).
    from ..chat.usage import _models_on_this_machine
    return said.get("model") in _once(("models",), _models_on_this_machine) if said.get("model") else None


def on_this_pc_now(conversation_id: str) -> bool:
    """Would the next reply come from a model on this PC?"""
    return _once(("now", conversation_id), lambda: _head_is_local(conversation_id))


def _head_is_local(conversation_id: str) -> bool:
    from ..chat import turns
    from ..models import gateway, routing
    try:
        profile = turns.model_profile_of(conversation_id)
        head = routing.head_candidate_for(profile) if profile else None
        provider = head.provider if head is not None else gateway.active_provider()[0]
        return bool(getattr(provider, "is_local", False))
    except Exception:                               # noqa: BLE001 - no model at all: nothing says that it may go
        return True


def held_here(conversation_id: str) -> bool:
    """A model on this PC has answered in it."""
    return True in _replies(conversation_id)


def goes(user_id: str, conversation_id: str) -> bool:
    return _once(("goes", user_id, conversation_id), lambda: _goes(user_id, conversation_id))


def _goes(user_id: str, conversation_id: str) -> bool:
    c = db.connect()
    row = c.execute("SELECT incognito FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if row is None or row["incognito"] or c.execute("SELECT 1 FROM code_sessions WHERE conversation_id = ?", (conversation_id,)).fetchone():
        return False
    if state.of_another(user_id, conversation_id):
        return False
    said = _replies(conversation_id)
    if True in said:
        return False
    # One that came from the web may have no reply yet: it was never only here.
    had = state.known(user_id, conversation_id)
    return False in said or bool(had and had["how"] == "sent")


# ── what goes ────────────────────────────────────────────────────────────────
def _conversation(user_id: str, cid: str) -> "dict | None":
    from ..chat import turns
    row = db.connect().execute("SELECT title, created_at, pinned_at, archived_at, folder_id FROM conversations WHERE id = ?", (cid,)).fetchone()
    if row is None:
        return None
    if not goes(user_id, cid):
        raise Stays
    # Who gave the name, so that the other side neither renames what the person named nor leaves alone what a model did. Not said where
    # it isn't known: the chat is the same as before for both.
    named = db.connect().execute("SELECT given_by, looked_at FROM conversation_names WHERE conversation_id = ?", (cid,)).fetchone()
    return {**dict(row), "memory_off": bool(turns.memory_is_off(cid)), **({"named": named["given_by"], "looked_at": named["looked_at"]} if named else {})}


def _message(r) -> dict:
    try:
        blocks = json.loads(r["blocks"]) if r["blocks"] else []
    except ValueError:
        blocks = []
    return {"text": r["text"], "partial": bool(r["partial"]), "blocks": blocks, "created_at": r["created_at"]}


def _turn(user_id: str, tid: str) -> "dict | None":
    from ..artifacts import service as artifacts
    from ..chat import margin, told
    c = db.connect()
    t = c.execute("SELECT * FROM turns WHERE id = ?", (tid,)).fetchone()
    if t is None:
        return None
    cid = t["conversation_id"]
    if t["completed_at"] is None or not goes(user_id, cid):
        raise Stays
    said = {r["role"]: r for r in c.execute("SELECT role, text, partial, blocks, usage, created_at FROM messages WHERE turn_id = ?", (tid,))}
    reply = said.get("assistant")
    had = state.known(user_id, tid)
    if (reply is None or _local(reply["usage"]) is None) and not (had and had["how"] == "sent") and on_this_pc_now(cid):
        raise Stays                                 # asked of a model on this PC, which didn't get to the end
    asked = said.get("user")
    out = {
        "turn_id": tid, "conversation_id": cid, "seq": t["seq_in_conversation"], "status": t["status"], "retry_of": t["retry_of_turn_id"],
        "user_message": _message(asked) if asked else {"text": "", "partial": False, "blocks": [], "created_at": t["created_at"]},
        "assistant_message": _message(reply) if reply else None,
        "error": {"code": t["error_code"], "message": t["error_message"] or "", "retryable": bool(t["error_retryable"])} if t["error_code"] else None,
        "model": _model(reply["usage"]) if reply else None,
        "assets": [{"id": r["id"], "name": r["original_name"], "kind": r["kind"], "sent": r["source"] == "upload"} for r in c.execute(
            "SELECT a.id, a.original_name, a.kind, a.source FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
            " WHERE ta.turn_id = ? ORDER BY a.created_at, a.id", (tid,))] or files_of(tid),
        "artifacts": [{"id": a["id"], "title": a["title"], "kind": a["kind"], "language": a["language"], "version": a["turn_version"]} for a in artifacts.for_turn(tid)],
        "margin": [margin._public(r) for r in c.execute("SELECT * FROM margin_notes WHERE turn_id = ? ORDER BY place, created_at", (tid,))],
        "feedback": None,
        "said": told.of_turn(tid),
        # The web's memory leaves a reply alone that says so: this PC has read it, or will.
        "origin": "web" if had and had["theirs"] else "pc",
    }
    rated = c.execute("SELECT rating, reason FROM turn_feedback WHERE turn_id = ?", (tid,)).fetchone()
    if rated:
        out["feedback"] = dict(rated)
    return out


def _model(usage: "str | None") -> "str | None":
    try:
        return json.loads(usage or "{}").get("model") or None
    except (ValueError, AttributeError):
        return None


def is_elsewhere(file_id: str) -> bool:
    """Only its name is here: the file was attached in a browser, or on another PC."""
    return db.connect().execute("SELECT 1 FROM sync_files WHERE instr(files, ?) LIMIT 1", (json.dumps(file_id),)).fetchone() is not None


def files_of(turn_id: str) -> "list[dict]":
    """The names of files that were attached on the web and are not on this PC."""
    row = db.connect().execute("SELECT files FROM sync_files WHERE turn_id = ?", (turn_id,)).fetchone()
    try:
        return json.loads(row["files"]) if row else []
    except ValueError:
        return []


def _folder(user_id: str, fid: str) -> "dict | None":
    row = db.connect().execute(
        "SELECT f.id, f.name, f.created_at, COALESCE((SELECT i.text FROM folder_instructions i WHERE i.folder_id = f.id), '') AS instructions,"
        " EXISTS(SELECT 1 FROM folder_memory_off m WHERE m.folder_id = f.id) AS memory_off FROM folders f WHERE f.id = ?", (fid,)).fetchone()
    if row is None:
        return None
    if state.of_another(user_id, f"set_{fid}"):
        raise Stays
    return {**dict(row), "memory_off": bool(row["memory_off"])}


def _memory(user_id: str, mid: str) -> "dict | None":
    row = db.connect().execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()
    if row is None:
        return None
    had, cid = state.known(user_id, f"set_{mid}"), row["conversation_id"]
    if state.of_another(user_id, f"set_{mid}") or had and had["how"] == "stays" and cid is None:
        raise Stays
    if not (had and had["how"] == "sent"):
        if cid is not None and _learned_here(cid):
            raise Stays
        if cid is None and row["provenance"] == "inferred_chat" and _anything_local():
            raise Stays                             # noticed in a chat that is gone: nobody can say any more in which
    return {"id": mid, "text": row["text"], "provenance": "inferred_chat" if row["provenance"] == "inferred_chat" else "explicit",
            "conversation_id": cid, "turn_id": row["turn_id"], "created_at": row["created_at"], "updated_at": row["updated_at"],
            "deleted_at": row["deleted_at"], "superseded_by": row["superseded_by"]}


def _learned_here(conversation_id: str) -> bool:
    said = _replies(conversation_id)
    return True in said or (False not in said and on_this_pc_now(conversation_id))


def _anything_local() -> bool:
    return _once(("anything local",), _some_reply_was_local)


def _some_reply_was_local() -> bool:
    return db.connect().execute("SELECT 1 FROM messages WHERE role = 'assistant' AND usage LIKE '%\"local\": true%' LIMIT 1").fetchone() is not None


def _artifact(user_id: str, aid: str) -> "dict | None":
    from ..artifacts import service as artifacts
    c = db.connect()
    row = c.execute("SELECT a.*, p.pinned_at FROM artifacts a LEFT JOIN artifact_pins p ON p.artifact_id = a.id WHERE a.id = ?", (aid,)).fetchone()
    if row is None:
        return None
    if not goes(user_id, row["conversation_id"]):
        raise Stays
    kind, language = artifacts._kind_of(row)
    out = {"id": aid, "conversation_id": row["conversation_id"], "title": row["title"], "kind": kind, "language": language,
           "created_at": row["created_at"], "updated_at": row["updated_at"], "pinned_at": row["pinned_at"], "versions": []}
    data = artifacts.get_data(aid)
    if data and _bytes(data) <= MOST_DATA:
        out["data"] = data
    room = MOST_ARTIFACT - _bytes(out)
    for v in c.execute("SELECT version, content, summary, created_by_turn_id AS turn_id, created_at FROM artifact_versions WHERE artifact_id = ?"
                       " ORDER BY version = ? DESC, version DESC", (aid, row["current_version"])):
        one = dict(v)
        room -= _bytes(one) + 1
        if room < 0 or len(one["content"].encode("utf-8", "replace")) > MOST_CONTENT:
            break                                   # the oldest are left out; without the newest there is nothing to show
        out["versions"].insert(0, one)
    if not out["versions"]:
        raise TooLarge
    out["versions"].sort(key=lambda v: v["version"])
    return out


class TooLarge(Exception):
    """More than the web can keep as one."""


def _bytes(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace"))


_SETS = {"folder": _folder, "mem": _memory, "art": _artifact}


def body(user_id: str, record_id: str) -> "dict | None":
    """What this record says now; None when there is no such thing here; Stays when it is nobody's but this PC's."""
    kind, _, rest = record_id.partition("_")
    if kind == "conv":
        return _conversation(user_id, record_id)
    if kind == "turn":
        return _turn(user_id, record_id)
    make = _SETS.get(rest.split("_", 1)[0]) if kind == "set" else None
    if make is None:
        raise Stays
    return make(user_id, rest)


def chat_of(record_id: str, said: "dict | None") -> "str | None":
    if kind_of(record_id) == "conv":
        return record_id
    return said.get("conversation_id") if said and kind_of(record_id) == "turn" else None


# A time that moves by itself, or because of what this does, is not a change.
_PASSING = ("updated_at", "origin")


def says(key: bytes, said: dict) -> str:
    from . import seal
    return seal.mark(key, {k: v for k, v in said.items() if k not in _PASSING})


def own_time(record_id: str, said: dict) -> int:
    """When it was said, for the first time that it is sent. The web's list goes by these: two hundred old chats sent now would
    all have been from now."""
    kind = kind_of(record_id)
    if kind == "conv":
        row = db.connect().execute("SELECT updated_at FROM conversations WHERE id = ?", (record_id,)).fetchone()
        return int(row["updated_at"]) if row else state.now_ms()
    if kind == "turn":
        return int((said.get("assistant_message") or said["user_message"])["created_at"])
    return int(said.get("updated_at") or said.get("created_at") or state.now_ms())


def lighter(said: dict) -> dict:
    """A reply too long for one record, without the steps it took: the words matter more than what a tool was called with."""
    out = json.loads(json.dumps(said))
    for m in (out["user_message"], out["assistant_message"]):
        if m:
            m["blocks"] = [b for b in m["blocks"] if isinstance(b, dict) and b.get("type") in ("notice", "hidden")]
    return out
