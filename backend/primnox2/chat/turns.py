"""Conversations and turns — CRS/1.0 §2.1, §2.2, §5.

The Turn is the abstraction V1 lacked. Because it exists, a unit of work can be
named, cancelled, resumed, and attributed after the fact; because it did not,
V1 could have none of those things.
"""
from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from ..context.cards import in_words
from ..ids import CONV, MSG, TURN, new_id
from ..kernel.events import bus
from ..knowledge import live
from ..storage import db
from . import ephemeral, told, wordless, words

TERMINAL = ("completed", "failed", "cancelled")

# CRS §5.2 — the only legal transitions. Encoded rather than commented so an
# illegal one raises here instead of producing a turn the UI cannot render.
#
# `thinking` is the model call in flight with no token yet; `streaming` is
# tokens arriving. Keeping them apart is what lets the UI distinguish "slow
# provider" from "slow reply", which a single spinner never could.
_LEGAL: dict[str, set[str]] = {
    "queued":           {"building_context", "failed", "cancelled"},
    "building_context": {"thinking", "tool_running", "failed", "cancelled"},
    "thinking":         {"streaming", "tool_running", "awaiting_input", "completed", "failed", "cancelled"},
    "streaming":        {"thinking", "tool_running", "awaiting_input", "completed", "failed", "cancelled"},
    "tool_running":     {"thinking", "streaming", "awaiting_input", "completed", "failed", "cancelled"},
    "awaiting_input":   {"thinking", "streaming", "tool_running", "failed", "cancelled"},
    "completed":        set(),
    "failed":           set(),
    "cancelled":        set(),
}

now_ms = lambda: int(time.time() * 1000)


# ── What a turn showed while it ran ──────────────────────────────────────────
# Tool steps, reasoning and permission grants reach the client as events and
# nowhere else, so reopening a chat used to lose all of them: a turn that saved
# four memories came back as its last sentence, with no sign anything was
# written. They are collected here as they are emitted and stored with the
# assistant message (`messages.blocks`) when the turn ends — the history read
# stays a state read, and nothing is replayed.
_RECORDED = {"tool.call", "tool.result", "thinking", "permission.request",
             "permission.resolved", "turn.notice", "privacy.hidden"}
_ARG_CHARS = 2000        # a run_python body is already stored with its execution
_DETAIL_CHARS = 4000
_MAX_OPEN = 500          # turns whose worker died never collect theirs
_steps: dict[str, dict] = {}
_steps_lock = threading.Lock()


def _clip(value: Any, limit: int) -> Any:
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + "…"
    if isinstance(value, dict):
        return {k: _clip(v, limit) for k, v in value.items()}
    if isinstance(value, list):
        return [_clip(v, limit) for v in value]
    return value


def _record(event: dict) -> None:
    kind, turn_id = event.get("kind"), event.get("turn_id")
    if kind not in _RECORDED or not turn_id:
        return
    p = event.get("payload") or {}
    with _steps_lock:
        rec = _steps.get(turn_id)
        if rec is None:
            if len(_steps) >= _MAX_OPEN:
                _steps.pop(next(iter(_steps)))
            rec = _steps[turn_id] = {"tools": [], "thinking": [], "permissions": {}, "notices": [], "hidden": []}
        if kind == "tool.call":
            rec["tools"].append({"type": "tool_call", "name": p.get("name"), "status": "running",
                                 "arguments": _clip(p.get("arguments"), _ARG_CHARS)})
        elif kind == "tool.result" and rec["tools"]:
            rec["tools"][-1].update(status=p.get("status") or "done", summary=p.get("summary", ""))
            if p.get("code") == "ask_first":                # memory/whose_words.py: a step that left it to them, not a failed one
                rec["tools"][-1]["code"] = p["code"]
            # The pages a web tool found or opened, so a reopened chat keeps
            # its sources and their previews (tracker 1.15). Bounded.
            links = [l for l in (p.get("links") or []) if isinstance(l, dict) and l.get("url")][:10]
            if links:
                rec["tools"][-1]["links"] = [
                    {"title": _clip(str(l.get("title") or ""), 200), "url": str(l["url"])[:2000],
                     **({"snippet": _clip(str(l["snippet"]), 300)} if l.get("snippet") else {})}
                    for l in links]
            # What was put on the to-do list or taken off it, said under the reply.
            listed = [t for t in (p.get("todos") or []) if isinstance(t, dict) and t.get("text")][:50]
            if listed:
                rec["tools"][-1]["todos"] = listed
        elif kind == "thinking":
            rec["thinking"].append(p.get("text") or "")
        elif kind == "permission.request":
            rec["permissions"].setdefault(p.get("job_id"), {
                "type": "permission", "id": p.get("job_id"), "action": p.get("action"),
                "detail": _clip(p.get("detail") or "", _DETAIL_CHARS),
                "code": _clip(p.get("code") or "", _DETAIL_CHARS),
                "options": p.get("options") or [], "auto": bool(p.get("auto")), "resolved": None})
        elif kind == "permission.resolved" and p.get("job_id") in rec["permissions"]:
            rec["permissions"][p["job_id"]]["resolved"] = p.get("choice")
        elif kind == "turn.notice":
            rec["notices"].append({"type": "notice", "code": p.get("code"), "message": p.get("message")})
        elif kind == "privacy.hidden":
            # Positions in the message, never the words: this copies nothing private.
            rec["hidden"] = [{"type": "hidden", "spans": p.get("spans") or []}]


bus.subscribe(_record)


def _take_blocks(turn_id: str) -> list[dict]:
    with _steps_lock:
        rec = _steps.pop(turn_id, None)
    if not rec:
        return []
    blocks: list[dict] = []
    thinking = "".join(rec["thinking"]).strip()
    if thinking:
        blocks.append({"type": "thinking", "text": thinking})
    blocks.extend(rec["permissions"].values())
    blocks.extend(rec["tools"])
    blocks.extend(rec["notices"])
    blocks.extend(rec["hidden"])
    return blocks


def add_notice(turn_id: str, code: str, message: str) -> None:
    """Something the user should know about how a turn ended, said apart from
    the reply. It used to be appended to the reply as bracketed text — which
    read as the assistant talking, was copied with it, and could not carry a
    Retry."""
    conversation_id = conversation_of(turn_id)
    if conversation_id:
        bus.emit("turn.notice", {"code": code, "message": message},
                 conversation_id=conversation_id, turn_id=turn_id)


# ── Conversations ────────────────────────────────────────────────────────────
USER_TITLE_MAX = 200


def _clean_title(title) -> str:
    """A title as text on one line, at most USER_TITLE_MAX characters; "" if blank.
    A number or a list was stored as is on create (the sidebar got 123) and
    was an HTTP 500 on rename."""
    if title is None:
        return ""
    if not isinstance(title, str):
        raise ValueError("A chat title must be text.")
    return " ".join(title.split())[:USER_TITLE_MAX]


def create_conversation(title: str = "New Chat", incognito: bool = False,
                        memory_off: bool = False) -> dict:
    """CRS §11.2.1 — an incognito conversation writes no row, here or anywhere.

    Everything downstream decides by asking whether the *id* is incognito
    rather than by being handed a flag. A flag has to be threaded through every
    caller and only has to be forgotten once: the HTTP layer forgot it, and the
    first turn of every incognito conversation died on a foreign key.
    """
    title = _clean_title(title) or "New Chat"
    cid, ts = new_id(CONV), now_ms()
    if incognito:
        return {**ephemeral.register_conversation(cid, title), "incognito": True}
    with db.tx() as c:
        c.execute(
            "INSERT INTO conversations (id,title,incognito,created_at,updated_at) VALUES (?,?,?,?,?)",
            (cid, title, 0, ts, ts),
        )
        if memory_off:
            c.execute("INSERT OR IGNORE INTO conversation_memory_off (conversation_id) VALUES (?)", (cid,))
    return {"id": cid, "title": title, "incognito": False, "memory_off": bool(memory_off),
            "created_at": ts, "updated_at": ts}


def message_before(turn_id: str, role: str = "user") -> str:
    """What the person wrote just before this message, in the same chat, or nothing."""
    row = db.connect().execute(
        "SELECT m.text FROM turns t JOIN turns b ON b.conversation_id = t.conversation_id AND b.seq_in_conversation < t.seq_in_conversation"
        " JOIN messages m ON m.turn_id = b.id AND m.role = ? WHERE t.id = ? ORDER BY b.seq_in_conversation DESC LIMIT 1", (role, turn_id)).fetchone()
    return (row["text"] or "") if row else ""


def reply_before(turn_id: str) -> str:
    """What Primnox had answered just before this message, or nothing."""
    return message_before(turn_id, "assistant")


def memory_is_off(conversation_id: str | None) -> bool:
    """True when this chat must neither read nor write memory: incognito, or
    started with memory turned off."""
    if not conversation_id:
        return False
    if ephemeral.is_incognito(conversation_id):
        return True
    row = db.connect().execute(
        "SELECT 1 FROM conversation_memory_off WHERE conversation_id = ?"
        " UNION ALL"
        " SELECT 1 FROM conversations c JOIN folder_memory_off f ON f.folder_id = c.folder_id"
        "  WHERE c.id = ?", (conversation_id, conversation_id)).fetchone()
    return row is not None


def set_memory_off(conversation_id: str, off: bool) -> dict:
    """Choose, before the first message, whether this chat uses memory.

    Fixed once the chat has a message: what a chat did with memory must not
    change underneath it, and a switch that could be flipped mid-chat would
    leave earlier replies shaped by memory the chat now claims not to use.
    """
    if ephemeral.is_incognito(conversation_id):
        raise ValueError("Incognito chats never use memory.")
    with db.tx() as c:
        if c.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone() is None:
            raise KeyError(conversation_id)
        if c.execute("SELECT 1 FROM turns WHERE conversation_id = ? LIMIT 1", (conversation_id,)).fetchone():
            raise ValueError("Memory can only be turned on or off before the first message.")
        if off:
            c.execute("INSERT OR IGNORE INTO conversation_memory_off (conversation_id) VALUES (?)", (conversation_id,))
        else:
            c.execute("DELETE FROM conversation_memory_off WHERE conversation_id = ?", (conversation_id,))
    return {"id": conversation_id, "memory_off": bool(off)}


def is_incognito(conversation_id: str | None) -> bool:
    return ephemeral.is_incognito(conversation_id)


def current_turn_number(conversation_id: str) -> int:
    """The highest real turn sequence reached so far, for either kind of
    conversation. The one canonical "what turn is it" answer — deliberately
    NOT `len(live.for_conversation(id).turn_index)` (`_observe_live` below
    uses that, but it counts distinct turn-index BUCKETS the live graph has
    seen, which advances roughly twice per real exchange since a user
    message and its reply are each observed separately). Anything doing
    turn-count arithmetic across a whole conversation — TTLs, in particular
    (cognition/session.py) — needs the real count or its math silently runs
    at the wrong scale.
    """
    if ephemeral.is_incognito(conversation_id):
        return max((t["seq"] for t in ephemeral.history(conversation_id)), default=0)
    row = db.connect().execute(
        "SELECT COALESCE(MAX(seq_in_conversation), 0) AS n FROM turns"
        " WHERE conversation_id = ?", (conversation_id,)).fetchone()
    return row["n"] if row else 0


_SNIPPET = 140


def snippet(text: str, needle: str, width: int = _SNIPPET) -> str:
    """The part of `text` around the first match, on one line."""
    flat = " ".join((text or "").split())
    at = flat.lower().find(needle.lower())
    if at < 0:
        return flat[:width]
    start = max(0, at - width // 3)
    end = min(len(flat), start + width)
    return ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")


def search_conversations(q: str, limit: int = 20) -> list[dict]:
    """Conversations that have every word of `q` (words.py) in their title or messages. Those
    with the words together, as typed, first; then newest first.

    Global search only matched titles, and a title is the first sixty
    characters of the first message — so a word later in that message, in any
    reply, or in any later question could not be found at all. Archived
    conversations are included and marked; incognito ones are never stored.
    """
    wanted, whole = words.terms(q), words.phrase(q)
    if not wanted:
        return []
    looked = [*wanted, whole]
    likes = [words.like(t) for t in looked]
    # One look through the messages, however many words: which chat has which of them.
    # Only a phrase that must be there is worth finding over a line's end: on 40,000 messages it
    # took a third of the time, and the line as typed only decides what comes first.
    has = [("MAX", words.says("m.text", t, over_lines=n < len(wanted))) for n, t in enumerate(looked)]
    said = {r[0]: r[1:] for r in map(tuple, db.connect().execute(told.by_chat(has), likes * 2))}
    found = []
    for r in db.connect().execute("SELECT id, title, archived_at, folder_id FROM conversations"
                                  " ORDER BY updated_at DESC, id DESC"):
        inside, title = said.get(r["id"], (0,) * len(likes)), (r["title"] or "").lower()
        if all(inside[n] or t in title for n, t in enumerate(wanted)):
            found.append((not (inside[-1] or whole in title), any(inside), r))
    found.sort(key=lambda f: f[0])                              # stable: newest first within each
    out = []
    for _apart, spoken, r in found:
        if len(out) >= limit:
            break
        said_here = _said_in(r["id"], q, looked) if spoken else ""
        if said_here is None and words.has_all(r["title"] or "", wanted):
            said_here = ""
        if said_here is not None:
            out.append({"id": r["id"], "title": r["title"], "archived": r["archived_at"] is not None,
                        "folder_id": r["folder_id"], "snippet": said_here})
    return out


def _said_in(conversation_id: str, q: str, looked: list[str]) -> str | None:
    """A piece of what was said there, or None when the words are only in how a card is written: every chat
    with a card has "title" and "text" in it, and most have "food"."""
    rows = db.connect().execute(told.in_chat(" OR ".join(words.says("m.text", t) for t in looked)),
                                (conversation_id, *map(words.like, looked)) * 2).fetchall()
    if not rows:
        return ""
    said = [in_words(r["text"] or "") for r in rows]
    if any(a != r["text"] for a, r in zip(said, rows)) and not any(words.has_all(t, [w]) for t in said for w in looked):
        return None
    line, needle = words.best_line(said, q)
    plain = _unmark(line)                                   # "**Dentist: Fri 10:00**", as a card's words are
    return snippet(plain if needle in " ".join(plain.lower().split()) else line, needle)


def model_profile_of(conversation_id: str | None) -> str | None:
    """The model profile the conversation's latest reply was asked of, or None
    for the active model.

    A per-turn choice travels in the job's payload, not on the conversation
    (app.py's send_message), so work done on a chat's behalf later (its title,
    its tile, a commit message from its session) had no way to know it and
    went to the active model: a chat kept on a local model had its words sent
    to whatever cloud model was active."""
    if not conversation_id:
        return None
    import json
    try:
        row = db.connect().execute(
            "SELECT j.payload FROM jobs j JOIN turns t ON t.id = j.turn_id"
            " WHERE t.conversation_id = ? AND j.kind = 'chat.reply'"
            " ORDER BY t.seq_in_conversation DESC, j.created_at DESC LIMIT 1",
            (conversation_id,)).fetchone()
        profile = json.loads(row["payload"] or "{}").get("model_profile") if row else None
    except Exception:
        return None
    return profile.strip() or None if isinstance(profile, str) else None


def model_profile_of_turn(turn_id: str) -> str | None:
    """The model this one reply was asked of, when somebody chose one for it ("Retry with …")."""
    if ephemeral.has_turn(turn_id):
        payload = ephemeral.payload_of(turn_id)
    else:
        try:
            row = db.connect().execute("SELECT payload FROM jobs WHERE turn_id = ? AND kind = 'chat.reply' ORDER BY created_at DESC LIMIT 1", (turn_id,)).fetchone()
            payload = json.loads(row["payload"] or "{}") if row else {}
        except (ValueError, TypeError):
            payload = {}
    profile = payload.get("model_profile") if isinstance(payload, dict) else None
    return profile.strip() or None if isinstance(profile, str) else None


def ran_here(conversation_id: str) -> bool:
    """Was the chat's latest reply written by a model on this PC?"""
    row = db.connect().execute(
        "SELECT m.usage FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role = 'assistant' AND m.usage IS NOT NULL"
        " ORDER BY t.seq_in_conversation DESC LIMIT 1", (conversation_id,)).fetchone()
    try:
        return row is not None and json.loads(row["usage"] or "{}").get("local") is True
    except (ValueError, AttributeError):
        return False


def folder_of(conversation_id: str | None) -> str | None:
    """The project (folder) a chat is filed in, or None for a plain chat."""
    if not conversation_id:
        return None
    row = db.connect().execute(
        "SELECT folder_id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    return row["folder_id"] if row else None


def list_conversations(limit: int = 100, archived: bool = False) -> list[dict]:
    rows = db.connect().execute(
        "SELECT c.*, (SELECT COUNT(*) FROM turns t WHERE t.conversation_id = c.id) AS turn_count,"
        "       (EXISTS(SELECT 1 FROM conversation_memory_off m WHERE m.conversation_id = c.id)"
        "        OR EXISTS(SELECT 1 FROM folder_memory_off f WHERE f.folder_id = c.folder_id)) AS memory_off,"
        "       (SELECT tile FROM conversation_tiles d WHERE d.conversation_id = c.id) AS tile"
        "  FROM conversations c"
        f" WHERE c.archived_at IS {'NOT NULL' if archived else 'NULL'}"
        # `c.id DESC` is the tiebreak, and it is not cosmetic: two conversations
        # created in the same millisecond tie on updated_at, and SQLite is then
        # free to return them in any order — so the sidebar could reorder itself
        # between two identical reads. Ids are uuid7, so descending id is
        # descending creation time and the tie resolves the same way every time.
        " ORDER BY c.updated_at DESC, c.id DESC LIMIT ?",
        (limit,),
    )
    listed = [dict(r) for r in rows]
    # The desk's tile for each, as the model designed it (chat/tiles.py); None for one it hasn't.
    from . import tiles
    for c in listed:
        c["tile"] = tiles.read(c.get("tile"))
    if not archived:
        listed += ephemeral.list_conversations()

    # Pinned first and in the order they were pinned; everything else by
    # recency. Sorting pins by `updated_at` would make them swap places whenever
    # either was used, which is the opposite of what pinning is for.
    #
    # Two passes rather than one clever key, because the two groups tie-break in
    # OPPOSITE directions: pins ascend (oldest pin on top), the rest descend
    # (newest chat on top). Ids are uuid7 strings, so a single sort key would
    # have to negate a string to express both, and a shared key that resolves
    # ties one way silently reverses whichever group wanted the other.
    # Millisecond collisions are routine — two conversations created in one
    # tick tie on both timestamps — so the tie-break is the common path, not a
    # corner case.
    pinned = sorted((c for c in listed if c.get("pinned_at")),
                    key=lambda c: (c["pinned_at"], c["id"]))
    rest = sorted((c for c in listed if not c.get("pinned_at")),
                  key=lambda c: (c["updated_at"], c["id"]), reverse=True)
    return (pinned + rest)[:limit]


DEFAULT_TITLE = "New Chat"
_TITLE_MAX = 60


_MD_LINE = re.compile(r"^\s{0,3}(?:#{1,6}\s+|>\s?|[-*+]\s+|\d+[.)]\s+|```\S*\s*$)")
# Not past another "[", and an address of a sane length: a message of nothing but brackets took 38 s.
_MD_LINK = re.compile(r"!?\[([^\[\]]*)\]\([^)]{0,2000}\)")
_MD_MARK = re.compile(r"\*\*|__|`")


def _unmark(text: str) -> str:
    """The words of a markdown message without its syntax.

    A message written in markdown named its chat "# Heading Some **bold**…".
    Only markup is dropped: line-leading heading, quote, list and fence
    markers, link syntax, and the paired ** __ ` marks. A '#' or '*' inside a
    line ("C#", "x*y") and single underscores (snake_case) are words.
    """
    lines = (_MD_LINE.sub("", line) for line in text.splitlines())
    return _MD_MARK.sub("", _MD_LINK.sub(r"\1", "\n".join(lines)))


def title_from(text: str) -> str:
    """A conversation's name, taken from the words that started it.

    Derived rather than generated. Asking the model for a title costs a whole
    extra round trip before the user has seen a single token of their actual
    answer, and it is the one call most likely to fail on a flaky proxy or a
    loaded local model — for a cosmetic string. The user's own opening line is
    free, instant, deterministic, and describes the conversation better than a
    7B's paraphrase of it.

    Cut at a word boundary: "How do I convert a PPTX into a…" reads as a title,
    "How do I convert a PPTX in" reads as a truncation bug.
    """
    flat = " ".join(_unmark(text or "").split()) or " ".join((text or "").split())
    if not flat:
        return DEFAULT_TITLE
    if len(flat) <= _TITLE_MAX:
        return flat
    cut = flat[:_TITLE_MAX]
    space = cut.rfind(" ")
    if space > _TITLE_MAX // 2:            # only if it leaves something to read
        cut = cut[:space]
    return cut.rstrip(" ,.;:—-") + "…"


def maybe_autotitle(conversation_id: str, text: str) -> str | None:
    """Name a conversation after its first message. Returns the new title.

    Guarded on the title still being the default, which is what makes this safe
    to call on every turn: a conversation the user has renamed is never
    overwritten, and the second message never replaces the name the first one
    earned.
    """
    if ephemeral.is_incognito(conversation_id):
        record = ephemeral.conversation(conversation_id) or {}
        if (record.get("title") or DEFAULT_TITLE) != DEFAULT_TITLE:
            return None
        title = title_from(text)
        ephemeral.rename_conversation(conversation_id, title)
        return title

    with db.tx() as c:
        row = c.execute("SELECT title FROM conversations WHERE id = ?",
                        (conversation_id,)).fetchone()
        if row is None or (row["title"] or DEFAULT_TITLE) != DEFAULT_TITLE:
            return None
        title = title_from(text)
        c.execute("UPDATE conversations SET title = ? WHERE id = ?",
                  (title, conversation_id))
    return title


def rename_conversation(conversation_id: str, title: str) -> dict:
    title = _clean_title(title)
    if not title:
        raise ValueError("Give the chat a title.")
    if ephemeral.is_incognito(conversation_id):
        record = ephemeral.conversation(conversation_id)
        if record is None:
            raise KeyError(conversation_id)
        ephemeral.rename_conversation(conversation_id, title)
        return {"id": conversation_id, "title": title}
    from . import titles
    with db.tx() as c:
        cur = c.execute("UPDATE conversations SET title = ? WHERE id = ?",
                        (title, conversation_id))
        if cur.rowcount == 0:
            raise KeyError(conversation_id)
        titles.write(c, conversation_id, "person")          # theirs, and no model's to change
    return {"id": conversation_id, "title": title}


def set_pinned(conversation_id: str, pinned: bool) -> dict:
    """Pinning is a timestamp so pins keep a stable order."""
    if ephemeral.is_incognito(conversation_id):
        # An incognito conversation cannot outlive the process, so pinning one
        # would promise a permanence it does not have.
        raise ValueError("Incognito chats can't be pinned.")
    stamp = now_ms() if pinned else None
    with db.tx() as c:
        cur = c.execute("UPDATE conversations SET pinned_at = ? WHERE id = ?",
                        (stamp, conversation_id))
        if cur.rowcount == 0:
            raise KeyError(conversation_id)
    return {"id": conversation_id, "pinned_at": stamp}


def archive_conversation(conversation_id: str, archived: bool = True) -> dict:
    """Out of the list, still on disk. Reversible, and named for what it is."""
    if ephemeral.is_incognito(conversation_id):
        raise ValueError("Incognito chats can't be archived. Close the chat instead.")
    stamp = now_ms() if archived else None
    with db.tx() as c:
        cur = c.execute(
            "UPDATE conversations SET archived_at = ?, pinned_at = CASE WHEN ? "
            "THEN NULL ELSE pinned_at END WHERE id = ?",
            (stamp, 1 if archived else 0, conversation_id))
        if cur.rowcount == 0:
            raise KeyError(conversation_id)
    return {"id": conversation_id, "archived_at": stamp}


def delete_conversation(conversation_id: str) -> dict:
    """Permanent. Turns, messages and events go with it, by foreign key.

    Assets do NOT: a document survives the conversation that produced it
    (§2.1), and `turn_assets` cascading away leaves the asset itself intact.
    That is deliberate — deleting a chat should not silently destroy the report
    it generated. What a tool read, kept for the model, is no document and goes.
    """
    # The conversation's own graph goes too. The database rows would cascade
    # from the conversation row anyway; this also clears the in-memory copy, and
    # covers incognito, which has no row to cascade from.
    live.drop(conversation_id)
    # And what the chat established (cognition/session.py). Its row cascades,
    # but the copy held in memory did not: a closed incognito chat's context
    # stayed in the running app, and a dirty one was written back later.
    from ..cognition import session as session_context
    session_context.drop(conversation_id)
    if ephemeral.is_incognito(conversation_id):
        ephemeral.forget_conversation(conversation_id)
        return {"id": conversation_id, "deleted": True}
    from ..assets import service as assets
    scratch = assets.scratch_of(conversation_id)
    with db.wiping(), db.tx() as c:
        cur = c.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        if cur.rowcount == 0:
            raise KeyError(conversation_id)
        c.execute("DELETE FROM conversation_memory_off WHERE conversation_id = ?", (conversation_id,))
        c.execute("DELETE FROM conversation_tiles WHERE conversation_id = ?", (conversation_id,))
        c.execute("DELETE FROM conversation_names WHERE conversation_id = ?", (conversation_id,))
    assets.drop_scratch(scratch)
    return {"id": conversation_id, "deleted": True}


# ── Folders ──────────────────────────────────────────────────────────────────
def list_folders() -> list[dict]:
    rows = db.connect().execute(
        "SELECT f.*, (SELECT COUNT(*) FROM conversations c"
        "               WHERE c.folder_id = f.id AND c.archived_at IS NULL) AS conversation_count,"
        "       COALESCE((SELECT i.text FROM folder_instructions i"
        "                  WHERE i.folder_id = f.id), '') AS instructions,"
        "       EXISTS(SELECT 1 FROM folder_memory_off m WHERE m.folder_id = f.id) AS memory_off"
        "  FROM folders f ORDER BY f.name COLLATE NOCASE")
    return [dict(r) for r in rows]


def create_folder(name: str) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the folder a name.")
    fid, ts = new_id("folder"), now_ms()
    with db.tx() as c:
        c.execute("INSERT INTO folders (id,name,created_at) VALUES (?,?,?)",
                  (fid, name[:120], ts))
    return {"id": fid, "name": name[:120], "created_at": ts, "conversation_count": 0}


def rename_folder(folder_id: str, name: str) -> dict:
    name = (name or "").strip()
    if not name:
        raise ValueError("Give the folder a name.")
    with db.tx() as c:
        cur = c.execute("UPDATE folders SET name = ? WHERE id = ?", (name[:120], folder_id))
        if cur.rowcount == 0:
            raise KeyError(folder_id)
    return {"id": folder_id, "name": name[:120]}


FOLDER_INSTRUCTIONS_MAX = 8000


def set_folder_instructions(folder_id: str, text: str) -> dict:
    """Blank text removes them."""
    text = (text or "").strip()
    if len(text) > FOLDER_INSTRUCTIONS_MAX:
        raise ValueError(f"Project instructions can be at most {FOLDER_INSTRUCTIONS_MAX:,} characters.")
    with db.tx() as c:
        if not c.execute("SELECT 1 FROM folders WHERE id = ?", (folder_id,)).fetchone():
            raise KeyError(folder_id)
        c.execute("DELETE FROM folder_instructions WHERE folder_id = ?", (folder_id,))
        if text:
            c.execute("INSERT INTO folder_instructions (folder_id, text, updated_at) VALUES (?,?,?)",
                      (folder_id, text, now_ms()))
    return {"id": folder_id, "instructions": text}


def set_folder_memory_off(folder_id: str, off: bool) -> dict:
    """Keep this project's chats out of memory, and memory out of them."""
    with db.tx() as c:
        if not c.execute("SELECT 1 FROM folders WHERE id = ?", (folder_id,)).fetchone():
            raise KeyError(folder_id)
        if off:
            c.execute("INSERT OR IGNORE INTO folder_memory_off (folder_id) VALUES (?)", (folder_id,))
            before = []
        else:
            c.execute("DELETE FROM folder_memory_off WHERE folder_id = ?", (folder_id,))
            before = c.execute("SELECT c.id, MAX(t.seq_in_conversation) FROM conversations c JOIN turns t ON t.conversation_id = c.id"
                               " WHERE c.folder_id = ? GROUP BY c.id", (folder_id,)).fetchall()
    from ..memory import lately
    for cid, last in before:            # on from now on: what was said while it was off is not read afterwards
        lately.copied(cid, last)
    return {"id": folder_id, "memory_off": bool(off)}


# A chat held in a project with memory off has it off for good. Moved out, or left over when the project was deleted, it
# had it on, and all that had been said in it could turn up in any other chat (2026-12-24).
_STAYS_OFF = ("INSERT OR IGNORE INTO conversation_memory_off (conversation_id) SELECT c.id FROM conversations c JOIN folder_memory_off f ON f.folder_id = c.folder_id"
              " WHERE EXISTS (SELECT 1 FROM turns t WHERE t.conversation_id = c.id) AND ")


def instructions_for(conversation_id: str) -> str:
    """The instructions of the project this chat is filed in, or ""."""
    row = db.connect().execute(
        "SELECT i.text FROM conversations c JOIN folder_instructions i ON i.folder_id = c.folder_id"
        " WHERE c.id = ?", (conversation_id,),
    ).fetchone()
    return row["text"] if row else ""


def delete_folder(folder_id: str) -> dict:
    """The folder goes; the conversations do not.

    `folder_id` is ON DELETE SET NULL, so they return to the top level. Deleting
    a container must never be a way to lose its contents by accident.
    """
    with db.tx() as c:
        c.execute(_STAYS_OFF + "c.folder_id = ?", (folder_id,))
        cur = c.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
        if cur.rowcount == 0:
            raise KeyError(folder_id)
        c.execute("DELETE FROM folder_memory_off WHERE folder_id = ?", (folder_id,))
    return {"id": folder_id, "deleted": True}


def move_conversation(conversation_id: str, folder_id: str | None) -> dict:
    if ephemeral.is_incognito(conversation_id):
        raise ValueError("Incognito chats can't be moved into a folder.")
    with db.tx() as c:
        if folder_id and not c.execute("SELECT 1 FROM folders WHERE id = ?",
                                       (folder_id,)).fetchone():
            raise KeyError(folder_id)
        c.execute(_STAYS_OFF + "c.id = ? AND c.folder_id IS NOT ?", (conversation_id, folder_id))
        cur = c.execute("UPDATE conversations SET folder_id = ? WHERE id = ?",
                        (folder_id, conversation_id))
        if cur.rowcount == 0:
            raise KeyError(conversation_id)
    return {"id": conversation_id, "folder_id": folder_id}


def get_history(conversation_id: str) -> list[dict]:
    """CRS §3.3.3 — opening a conversation is a STATE READ, not a replay.

    This is the function that makes a single global cursor correct. History
    never comes from the event log, so a client may safely advance its cursor
    past events it was never shown.

    An incognito conversation reads from memory for the same reason: its
    history is state, not replay. It simply has nowhere durable to be.
    """
    if ephemeral.is_incognito(conversation_id):
        return ephemeral.history(conversation_id)

    rows = db.connect().execute(
        "SELECT t.id AS turn_id, t.status, t.error_code, t.error_message, t.error_retryable,"
        "       t.seq_in_conversation, t.retry_of_turn_id, m.role, m.text, m.partial, m.blocks, m.usage, m.created_at"
        "  FROM turns t LEFT JOIN messages m ON m.turn_id = t.id"
        " WHERE t.conversation_id = ?"
        " ORDER BY t.seq_in_conversation, CASE m.role WHEN 'user' THEN 0 ELSE 1 END",
        (conversation_id,),
    )
    turns: dict[str, dict] = {}
    for r in rows:
        t = turns.setdefault(
            r["turn_id"],
            {
                "turn_id": r["turn_id"],
                "status": r["status"],
                "seq": r["seq_in_conversation"],
                "retry_of": r["retry_of_turn_id"],
                "user_message": None,
                "assistant_message": None,
                "error": (
                    {"code": r["error_code"], "message": r["error_message"],
                     "retryable": bool(r["error_retryable"])}
                    if r["error_code"] else None
                ),
            },
        )
        if r["role"] is None:
            continue
        msg = {
            "text": r["text"],
            "partial": bool(r["partial"]),
            "blocks": json.loads(r["blocks"]) if r["blocks"] else [],
            "created_at": r["created_at"],
        }
        if r["role"] == "assistant" and (cost := _cost(r["usage"])) is not None:
            msg["cost_usd"] = cost
        t["user_message" if r["role"] == "user" else "assistant_message"] = msg
    for turn_id, more in told.by_turn(conversation_id).items():
        turns[turn_id]["said"] = more
    return sorted(turns.values(), key=lambda t: t["seq"])


def _cost(usage: "str | None") -> "float | None":
    """What the provider said a reply cost, when it said."""
    try:
        cost = json.loads(usage or "{}").get("cost_usd")
    except (TypeError, ValueError, AttributeError):
        return None
    return float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) else None


# ── Turns ────────────────────────────────────────────────────────────────────
def status_of(turn_id: str) -> str | None:
    """The one place that answers "where is this turn", for either kind.

    Callers used to read `turns.status` directly, which silently returns None
    for a turn that legitimately has no row.
    """
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        return record["status"] if record else None
    row = db.connect().execute("SELECT status FROM turns WHERE id = ?", (turn_id,)).fetchone()
    return row["status"] if row else None


def conversation_of(turn_id: str) -> str | None:
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        return record["conversation_id"] if record else None
    row = db.connect().execute("SELECT conversation_id FROM turns WHERE id = ?",
                               (turn_id,)).fetchone()
    return row["conversation_id"] if row else None


def retry_turn(turn_id: str, text: str | None = None, *, sent: list[dict] | None = None) -> dict:
    """CRS §5.2.3 — a retry creates a NEW turn referencing the failed one.

    It does not reopen the old turn. A terminal turn is a permanent record of
    what happened, and rewriting it would destroy the evidence of the failure
    the user is retrying.

    `text` is the user's edit of the message; without it the same words are
    asked again. `sent` are the files it goes with, for the screen.
    """
    broke_off = not text and status_of(turn_id) in ("failed", "cancelled")
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        turn = create_turn(record["conversation_id"],
                           text or record["user_message"]["text"], retry_of=turn_id)
        if broke_off:
            told.go_along(turn_id, turn["turn_id"])
        return turn

    row = db.connect().execute(
        "SELECT t.conversation_id, m.text FROM turns t"
        "  JOIN messages m ON m.turn_id = t.id AND m.role='user'"
        " WHERE t.id = ?", (turn_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f"unknown turn {turn_id}")
    turn = create_turn(row["conversation_id"], text or row["text"], retry_of=turn_id, sent=sent)
    if broke_off:
        told.go_along(turn_id, turn["turn_id"])
    return turn


# The way to the model was broken, and the message itself was fine. Not a message that a project's hook refused, that was
# too long, or that the provider wouldn't answer: sent along with the next one it would get past the hook, or break that too.
_NOT_ITS_FAULT = frozenset({"provider_unreachable", "provider_rate_limited", "provider_auth", "provider_quota", "model_unavailable", "spend_limit", "internal",
                            "step_limit", "repeating", "unreadable_call", "empty_reply"})


def unanswered(conversation_id: str, turn_id: "str | None") -> "list[str]":
    """What the person wrote just before this and got no reply to, because the model couldn't be reached: oldest first.
    Not what they stopped themselves, and nothing that has been asked again since."""
    from ..context.service import _replaced
    if ephemeral.is_incognito(conversation_id):
        rows = [(t["turn_id"], t["seq"], t["status"], t.get("retry_of"), (t.get("user_message") or {}).get("text") or "", (t.get("error") or {}).get("code")) for t in ephemeral.history(conversation_id)]
    else:
        rows = [tuple(r) for r in db.connect().execute(
            "SELECT t.id, t.seq_in_conversation, t.status, t.retry_of_turn_id, m.text, t.error_code FROM turns t JOIN messages m ON m.turn_id = t.id AND m.role = 'user'"
            " WHERE t.conversation_id = ? ORDER BY t.seq_in_conversation DESC LIMIT 12", (conversation_id,))][::-1]
    gone = _replaced([(tid, again, status) for tid, _seq, status, again, *_ in rows])
    here = next((seq for tid, seq, *_ in rows if tid == turn_id), None)
    out: "list[str]" = []
    for tid, seq, status, _again, text, code in reversed(rows):
        if tid == turn_id or here is not None and seq > here or tid in gone:
            continue
        if status != "failed":
            break
        if code in _NOT_ITS_FAULT:
            out.append(wordless.read_back(text, tid))
    return out[::-1]


def branch_before(turn_id: str, *, including: bool = False) -> str:
    """A new conversation holding everything said before this turn, for when
    the user edits an older message; `including` keeps this turn too, for
    carrying on from it elsewhere. The original is not touched.

    Returns the new conversation's id. Replies a Retry had replaced are left
    behind, as they are for the model.
    """
    from ..context.service import _replaced
    from . import margin

    if ephemeral.has_turn(turn_id):
        raise ValueError("Incognito chats can't be branched.")
    conn = db.connect()
    source = conn.execute(
        "SELECT t.seq_in_conversation AS seq, c.id, c.title, c.folder_id FROM turns t"
        "  JOIN conversations c ON c.id = t.conversation_id WHERE t.id = ?", (turn_id,),
    ).fetchone()
    if source is None:
        raise KeyError(f"unknown turn {turn_id}")
    all_turns = [dict(r) for r in conn.execute(
        "SELECT * FROM turns WHERE conversation_id = ? ORDER BY seq_in_conversation",
        (source["id"],))]
    gone = _replaced([(t["id"], t["retry_of_turn_id"], t["status"]) for t in all_turns])
    keep = [t for t in all_turns
            # The reply continued from is kept even if a newer version replaced it:
            # it is the one the person was looking at.
            if ((including and t["id"] == turn_id)
                or (t["seq_in_conversation"] < source["seq"] and t["id"] not in gone))
            and t["status"] in TERMINAL]

    new_conv = create_conversation(
        _clean_title(f"{source['title']} ({'continued' if including else 'edited'})"),
        # An older message edited in a chat with memory off: the copy had it on, with all that had been said.
        memory_off=conn.execute("SELECT 1 FROM conversation_memory_off WHERE conversation_id = ?", (source["id"],)).fetchone() is not None)["id"]
    if source["folder_id"]:
        move_conversation(new_conv, source["folder_id"])
    with db.tx() as c:
        for seq, old in enumerate(keep, start=1):
            tid = new_id(TURN)
            c.execute(
                "INSERT INTO turns (id,conversation_id,seq_in_conversation,status,error_code,"
                "                   error_message,error_retryable,created_at,completed_at)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (tid, new_conv, seq, old["status"], old["error_code"], old["error_message"],
                 old["error_retryable"], old["created_at"], old["completed_at"]))
            for m in c.execute("SELECT * FROM messages WHERE turn_id = ?", (old["id"],)).fetchall():
                c.execute(
                    "INSERT INTO messages (id,turn_id,role,text,model_text,partial,blocks,usage,created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (new_id(MSG), tid, m["role"], m["text"], m["model_text"], m["partial"],
                     m["blocks"], m["usage"], m["created_at"]))
            c.execute("INSERT INTO turn_assets (turn_id, asset_id)"
                      " SELECT ?, asset_id FROM turn_assets WHERE turn_id = ?", (tid, old["id"]))
            margin.copy(c, old["id"], tid)
            told.copy(c, old["id"], tid)
    from ..memory import kept_out, lately
    lately.copied(new_conv, len(keep))
    kept_out.copied(source["id"], new_conv)
    return new_conv


def create_turn(conversation_id: str, text: str, *,
                retry_of: str | None = None, sent: list[dict] | None = None) -> dict:
    """Create a turn and return before any model work starts.

    The HTTP response carries a turn_id (§4.1) — which is the whole point.
    V1 returned {"status": "ok"} and nothing could ever refer to that work
    again, so cancellation and attribution were not merely unimplemented but
    unimplementable.
    """
    tid, mid, ts = new_id(TURN), new_id(MSG), now_ms()

    # Name the conversation after the words that started it. Nothing called
    # rename_conversation except the manual-rename endpoint, so every
    # conversation stayed "New Chat" for life and the sidebar became a column of
    # identical rows — the list could be scrolled but not read.
    #
    # Before the transaction below rather than inside it: this opens its own,
    # and nesting db.tx() would deadlock. It is a no-op after the first message
    # (the title is no longer the default), so calling it on every turn is
    # cheap and needs no "is this the first turn" bookkeeping.
    maybe_autotitle(conversation_id, text or wordless.titled([f["name"] for f in sent or []]))

    # Writing in a conversation brings it back from the archive. Archived in
    # another window while this one still had it open, the message went in
    # and was answered — and the conversation stayed hidden, with new content
    # nobody would find.
    if not ephemeral.is_incognito(conversation_id):
        with db.tx() as c:
            c.execute("UPDATE conversations SET archived_at = NULL"
                      " WHERE id = ? AND archived_at IS NOT NULL", (conversation_id,))

    if ephemeral.is_incognito(conversation_id):
        seq = ephemeral.next_seq(conversation_id)
        ephemeral.put_turn({
            "turn_id": tid, "conversation_id": conversation_id, "seq": seq,
            "status": "queued", "error": None, "assistant_message": None,
            # Carried so a failed incognito turn can still say which attempt it
            # was. The durable path reads this from turns.retry_of_turn_id;
            # there is no such table here, so the record has to hold it.
            "retry_of": retry_of,
            "user_message": {"text": text, "partial": False, "blocks": [],
                             "created_at": ts},
        })
        bus.emit(
            "turn.created",
            {"turn": {"id": tid, "status": "queued", "seq": seq},
             "user_message": {"text": text, "created_at": ts},
             # Which failed turn this retries, so the screen can stop offering
             # Retry on it — otherwise a retried failure looks untouched.
             "retry_of": retry_of},
            conversation_id=conversation_id, turn_id=tid, incognito=True,
        )
        return {"turn_id": tid, "sequence": None, "status": "queued",
                "conversation_id": conversation_id, "text": text}

    pending: list[dict] = []
    with db.tx() as c:
        row = c.execute(
            "SELECT COALESCE(MAX(seq_in_conversation), 0) + 1 AS n FROM turns WHERE conversation_id = ?",
            (conversation_id,),
        ).fetchone()
        seq_in_conv = row["n"]
        c.execute(
            "INSERT INTO turns (id,conversation_id,seq_in_conversation,status,created_at,retry_of_turn_id)"
            " VALUES (?,?,?,?,?,?)",
            (tid, conversation_id, seq_in_conv, "queued", ts, retry_of),
        )
        c.execute(
            "INSERT INTO messages (id,turn_id,role,text,created_at) VALUES (?,?,?,?,?)",
            (mid, tid, "user", text, ts),
        )
        c.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (ts, conversation_id))
        pending.append(
            bus.emit(
                "turn.created",
                {
                    "turn": {"id": tid, "status": "queued", "seq": seq_in_conv},
                    "user_message": {"text": text, "created_at": ts},
                    "retry_of": retry_of,
                    # The files it was sent with: without them an attached file was not
                    # in the message until the chat was opened again.
                    "assets": sent or [],
                },
                conversation_id=conversation_id, turn_id=tid, conn=c,
            )
        )
    bus.deferred_fanout(pending)
    return {"turn_id": tid, "sequence": pending[0]["sequence"], "status": "queued",
            "conversation_id": conversation_id, "text": text}


def set_status(turn_id: str, status: str, *, detail: str | None = None) -> None:
    """CRS §5.2.1 — a status change and its event are one transaction."""
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        current = record["status"]
        if status == current:
            return
        # The same state machine, deliberately. An incognito turn that could
        # move in ways an ordinary one cannot would be a second lifecycle to
        # reason about, and the UI renders both with the same code.
        if status not in _LEGAL.get(current, set()):
            raise ValueError(f"illegal turn transition {current} -> {status} (CRS §5.2)")
        ephemeral.update_turn(turn_id, status=status)
        bus.emit("turn.status", {"status": status, **({"detail": detail} if detail else {})},
                 conversation_id=record["conversation_id"], turn_id=turn_id, incognito=True)
        return

    pending: list[dict] = []
    with db.tx() as c:
        row = c.execute("SELECT status, conversation_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
        if row is None:
            return
        current = row["status"]
        if status == current:
            return
        if status not in _LEGAL.get(current, set()):
            raise ValueError(f"illegal turn transition {current} -> {status} (CRS §5.2)")

        completed_at = now_ms() if status in TERMINAL else None
        c.execute("UPDATE turns SET status = ?, completed_at = ? WHERE id = ?", (status, completed_at, turn_id))
        pending.append(
            bus.emit(
                "turn.status",
                {"status": status, **({"detail": detail} if detail else {})},
                conversation_id=row["conversation_id"], turn_id=turn_id, conn=c,
            )
        )
    bus.deferred_fanout(pending)


def _observe_live(conversation_id: str | None, text: str, role: str) -> None:
    """Feed the Live Conversation Graph.

    Incognito turns are observed too, and that is not an oversight: the live
    graph is in-memory only and dies with the conversation, so it never breaks
    incognito's actual guarantee (§11.2.1 — nothing reaches the disk). Skipping
    them would instead make the assistant forget what it just agreed to inside
    the very conversation it agreed in.

    Never allowed to break a turn. This is an ambient nicety; a regex that
    misbehaves on strange input must not cost the user their reply.
    """
    if not conversation_id or not text:
        return
    try:
        # Incognito graphs stay in memory and are never written: their messages
        # never reach the disk, so nothing derived from them may either.
        g = live.for_conversation(
            conversation_id, persistent=not ephemeral.is_incognito(conversation_id))
        g.observe_message(text, role=role, turn=len(g.turn_index))
        g.save()
    except Exception:  # pragma: no cover - defensive
        pass


def _observe_session_facts(conversation_id: str | None, text: str) -> None:
    """Feed the session's Working Facts from what the USER plainly stated.

    Only the user's own message, never the assistant's: an assistant reply
    can restate a value wrong or hedge ("I think a might be 2?"), and mining
    its prose as fact would let a mistake the model made get promoted into
    the one channel it actually trusts on the next turn — worse than the gap
    this closes. See cognition/session.py's `extract_stated_facts` docstring
    for why this exists at all: a bare `x = value` in plain conversation was
    measured, repeatedly, not to survive as history the model leans on.

    Never allowed to break a turn, same contract as `_observe_live` right
    above it.
    """
    if not conversation_id or not text:
        return
    try:
        from ..cognition import session as session_context

        turn = current_turn_number(conversation_id)
        ctx = session_context.for_conversation(
            conversation_id, persistent=not ephemeral.is_incognito(conversation_id))
        if session_context.note_stated_facts(ctx, text, turn=turn):
            ctx.save()
    except Exception:  # pragma: no cover - defensive
        pass


def _user_text_of(turn_id: str) -> str:
    """The text the user sent for this turn, read back after the fact."""
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id) or {}
        return str((record.get("user_message") or {}).get("text") or "")
    row = db.connect().execute(
        f"SELECT {told.TEXT} AS text FROM messages m WHERE turn_id = ? AND role = 'user'"
        " ORDER BY created_at LIMIT 1", (turn_id,)).fetchone()
    return row["text"] if row else ""


def _observe_settled_turn(turn_id: str, assistant_text: str) -> None:
    """Feed the Live Conversation Graph once the turn is known to have landed.

    WHY THIS IS NOT DONE IN `create_turn`. It was, and the graph and the
    history then disagreed about what had actually happened. `context.build`
    selects history with `status IN ('completed','cancelled')`, so a failed
    turn is correctly forgotten there — but the graph had already eaten its
    text at creation time, turned it into a DECISION node, and `render()`
    puts those in the system block as "Decisions so far". A system message
    outranks history: it does not describe the past, it instructs.

    Measured: five turns failed against a rate-limited provider, each one
    asking for a document with a heading, a numbered list and a table. The
    next message was the single word "namaste" — and the model, told in its
    system block that the user had already decided to build that document,
    replied by asking which format to render it in and then produced a PDF.
    Nothing in the visible conversation explained why.

    So the graph now learns on the same terms history does: after the turn
    settles, user message first so the ordering it records is the ordering
    that happened.
    """
    conversation_id = conversation_of(turn_id)
    if not conversation_id:
        return
    user_text = _user_text_of(turn_id)
    _observe_live(conversation_id, user_text, "user")
    _observe_live(conversation_id, assistant_text, "assistant")
    _observe_session_facts(conversation_id, user_text)


def complete(turn_id: str, text: str, blocks: list | None = None, usage: dict | None = None) -> None:
    _observe_settled_turn(turn_id, text)
    blocks = _take_blocks(turn_id) + list(blocks or [])
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        if record["status"] in TERMINAL:
            return
        ephemeral.update_turn(
            turn_id, status="completed",
            assistant_message={"text": text, "partial": False,
                               "blocks": blocks or [], "created_at": now_ms()})
        bus.emit("turn.completed",
                 {"assistant_message": {"text": text, "blocks": blocks or []},
                  "usage": usage or {}},
                 conversation_id=record["conversation_id"], turn_id=turn_id,
                 incognito=True)
        return

    pending: list[dict] = []
    ts = now_ms()
    with db.tx() as c:
        row = c.execute("SELECT status, conversation_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
        if row is None or row["status"] in TERMINAL:
            return
        c.execute("UPDATE turns SET status='completed', completed_at=? WHERE id=?", (ts, turn_id))
        c.execute(
            "INSERT INTO messages (id,turn_id,role,text,partial,blocks,usage,created_at)"
            " VALUES (?,?,'assistant',?,0,?,?,?)",
            (new_id(MSG), turn_id, text, json.dumps(blocks or []), json.dumps(usage or {}), ts),
        )
        pending.append(
            bus.emit(
                "turn.completed",
                {"assistant_message": {"text": text, "blocks": blocks or []}, "usage": usage or {}},
                conversation_id=row["conversation_id"], turn_id=turn_id, conn=c,
            )
        )
    bus.deferred_fanout(pending)


def attempt_number(turn_id: str, conn=None) -> int:
    """How many times the user has asked for this work, counting this turn.

    1 is the original ask, 2 the first retry, and so on. A retry creates a new
    turn pointing at the one it replaces (§5.2.3), so the count is the depth of
    that chain and needs no column of its own.

    This is deliberately NOT the scheduler's `max_attempts` or the provider
    attempt budget in models/failures.py. Those bound automatic work inside a
    single turn. This counts deliberate human presses of Retry, which nothing
    caps — so it is reported without a denominator. The UI used to render
    "Attempt 1/3" against a limit that does not exist for this kind of retry.

    The walk is bounded because a chain is only as long as the user is patient,
    but the guard is there anyway: retry_of_turn_id is a nullable self-reference
    and a cycle would otherwise hang the request that reads it.
    """
    c = conn if conn is not None else db.connect()
    seen: set[str] = set()
    depth = 1
    current = turn_id
    while len(seen) < 64:
        seen.add(current)
        row = c.execute(
            "SELECT retry_of_turn_id FROM turns WHERE id = ?", (current,),
        ).fetchone()
        if row is None or not row["retry_of_turn_id"]:
            return depth
        current = row["retry_of_turn_id"]
        if current in seen:
            return depth
        depth += 1
    return depth


def fail(turn_id: str, code: str, message: str, retryable: bool, partial_text: str = "") -> None:
    """CRS §10.1 — a failure is `turn.failed`, never an assistant message.

    V1 broadcast provider errors as chat bubbles from "Primnox", which is how
    `error thinking: Expecting value: line 1 column 1 (char 0)` ended up
    rendered five times as though the assistant had said it.
    """
    blocks = _take_blocks(turn_id)
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        if record["status"] in TERMINAL:
            return
        # An incognito turn is not in `turns`, so the chain walk would find
        # nothing. ephemeral records carry retry_of directly.
        attempt = ephemeral.attempt_number(turn_id)
        error = {"code": code, "message": message,
                 "retryable": retryable, "attempt": attempt}
        fields: dict = {"status": "failed", "error": error}
        if partial_text or blocks:
            fields["assistant_message"] = {"text": partial_text, "partial": True,
                                           "blocks": blocks, "created_at": now_ms()}
        ephemeral.update_turn(turn_id, **fields)
        bus.emit("turn.failed", dict(error),
                 conversation_id=record["conversation_id"], turn_id=turn_id,
                 incognito=True)
        return

    pending: list[dict] = []
    ts = now_ms()
    with db.tx() as c:
        row = c.execute("SELECT status, conversation_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
        if row is None or row["status"] in TERMINAL:
            return
        c.execute(
            "UPDATE turns SET status='failed', error_code=?, error_message=?, error_retryable=?, completed_at=? WHERE id=?",
            (code, message, int(retryable), ts, turn_id),
        )
        if partial_text or blocks:
            c.execute(
                "INSERT INTO messages (id,turn_id,role,text,partial,blocks,created_at) VALUES (?,?,?,?,1,?,?)",
                (new_id(MSG), turn_id, "assistant", partial_text, json.dumps(blocks), ts),
            )
        pending.append(
            bus.emit(
                "turn.failed",
                {"code": code, "message": message, "retryable": retryable,
                 "attempt": attempt_number(turn_id, c)},
                conversation_id=row["conversation_id"], turn_id=turn_id, conn=c,
            )
        )
    bus.deferred_fanout(pending)


def cancel(turn_id: str) -> dict:
    """CRS §9.1 — idempotent, and immediate for a queued turn."""
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        if record["status"] in TERMINAL:
            return {"ok": True, "already": record["status"]}
        ephemeral.cancel_jobs_for_turn(turn_id)
        if record["status"] == "queued":
            ephemeral.update_turn(turn_id, status="cancelled")
            bus.emit("turn.cancelled", {"partial_text": ""},
                     conversation_id=record["conversation_id"], turn_id=turn_id,
                     incognito=True)
        return {"ok": True}

    pending: list[dict] = []
    with db.tx() as c:
        row = c.execute("SELECT status, conversation_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
        if row is None:
            return {"ok": False, "reason": "unknown turn"}
        if row["status"] in TERMINAL:
            return {"ok": True, "already": row["status"]}       # §9.1.2

        c.execute(
            "UPDATE jobs SET cancel_requested = 1 WHERE turn_id = ? AND status IN ('queued','running')",
            (turn_id,),
        )
        if row["status"] == "queued":
            # §9.1.3 — never start the work at all.
            c.execute("UPDATE turns SET status='cancelled', completed_at=? WHERE id=?", (now_ms(), turn_id))
            c.execute(
                "UPDATE jobs SET status='cancelled', finished_at=? WHERE turn_id=? AND status='queued'",
                (now_ms(), turn_id),
            )
            pending.append(
                bus.emit("turn.cancelled", {"partial_text": ""},
                         conversation_id=row["conversation_id"], turn_id=turn_id, conn=c)
            )
    bus.deferred_fanout(pending)
    return {"ok": True}


def finish_cancelled(turn_id: str, partial_text: str) -> None:
    """CRS §9.3 — a cancelled turn KEEPS what it produced.

    Discarding it is prohibited: losing the half-written answer is the one
    thing a stop button must never do.

    Observed for the graph as well, on the same terms: `context.build` counts
    a cancelled turn as history, so the graph agreeing with it is the whole
    point of `_observe_settled_turn`. A turn the user stopped still happened.
    """
    _observe_settled_turn(turn_id, partial_text)
    blocks = _take_blocks(turn_id)
    if ephemeral.has_turn(turn_id):
        record = ephemeral.turn(turn_id)
        if record["status"] in TERMINAL:
            return
        fields: dict = {"status": "cancelled"}
        if partial_text:
            fields["assistant_message"] = {"text": partial_text, "partial": True,
                                           "blocks": blocks, "created_at": now_ms()}
        ephemeral.update_turn(turn_id, **fields)
        bus.emit("turn.cancelled", {"partial_text": partial_text},
                 conversation_id=record["conversation_id"], turn_id=turn_id,
                 incognito=True)
        return

    pending: list[dict] = []
    ts = now_ms()
    with db.tx() as c:
        row = c.execute("SELECT status, conversation_id FROM turns WHERE id = ?", (turn_id,)).fetchone()
        if row is None or row["status"] in TERMINAL:
            return
        c.execute("UPDATE turns SET status='cancelled', completed_at=? WHERE id=?", (ts, turn_id))
        if partial_text:
            # Only with text: a cancelled turn that has an assistant message is
            # replayed as history, and one stopped before its first token must
            # not put its question back in front of the model.
            c.execute(
                "INSERT INTO messages (id,turn_id,role,text,partial,blocks,created_at) VALUES (?,?,?,?,1,?,?)",
                (new_id(MSG), turn_id, "assistant", partial_text, json.dumps(blocks), ts),
            )
        pending.append(
            bus.emit("turn.cancelled", {"partial_text": partial_text},
                     conversation_id=row["conversation_id"], turn_id=turn_id, conn=c)
        )
    bus.deferred_fanout(pending)


def cancel_requested(turn_id: str) -> bool:
    if ephemeral.has_turn(turn_id):
        return ephemeral.turn_cancel_requested(turn_id)
    row = db.connect().execute(
        "SELECT 1 FROM jobs WHERE turn_id = ? AND cancel_requested = 1 LIMIT 1", (turn_id,)
    ).fetchone()
    return row is not None


# `context_messages()` lived here and is gone. Context assembly belongs to the
# Context Service (`context/service.py`), which is the only place that knows
# about token budgets, asset references, and — the reason this copy had to go —
# that a turn cancelled before its first token must not leave its question in
# the history. Two implementations of "build the prompt" is one too many.
