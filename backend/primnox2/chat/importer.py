"""Bring your chats: import a ChatGPT or Claude data export.

Both services hand you a zip with a `conversations.json` in it (ChatGPT:
Settings › Data controls › Export; Claude: Settings › Privacy › Export data).
Only that file is read; images, audio and the rest of the zip are left alone.
Everything happens on this machine.

ChatGPT stores a conversation as a tree: every edit or regeneration is a new
branch. The import follows the branch the user last saw (`current_node` up
to the root), which is the conversation as it read on their screen. Claude
stores a flat list of messages.

Each conversation becomes an ordinary Primnox conversation in a project named
"Imported from ChatGPT" / "Imported from Claude", with its title and
timestamps, and every exchange as a finished turn, so it can be read,
searched and continued, and its history is in context like any other.
Importing the same export again skips what is already here
(`imported_conversations`). What the user said about themselves in those
chats is then read into memory in the background, marked IMPORTED
(memory/capture.py), so Primnox knows them from their history at once.
"""
from __future__ import annotations

import json
import logging
import zipfile
from datetime import datetime
from typing import IO, Iterable

from ..ids import CONV, MSG, TURN, new_id
from ..storage import db
from . import turns

log = logging.getLogger("primnox2.chat.importer")

# conversations.json itself, uncompressed. A large ChatGPT history is tens of
# megabytes; this is a guard against a zip bomb, not a quota.
MAX_JSON_BYTES = 1024 * 1024 * 1024
_SOURCES = {"chatgpt": "ChatGPT", "claude": "Claude"}


def import_export(stream: IO[bytes]) -> dict:
    """Import every conversation in an export. Raises ValueError, with a reason
    the person can act on, when this is not an export."""
    conversations = _read_conversations(stream)
    source = _detect(conversations)
    parsed = [c for c in (_parse_chatgpt(x) if source == "chatgpt" else _parse_claude(x)
                          for x in conversations) if c]
    folder_id = _folder(f"Imported from {_SOURCES[source]}")
    imported, already, ids = 0, 0, []
    for conv in parsed:
        if _seen(source, conv["source_id"]):
            already += 1
            continue
        cid = _write(source, conv, folder_id)
        ids.append(cid)
        imported += 1
        # What the user said about themselves there goes to memory, in the
        # background, the way it would have if said here (memory/capture.py).
        from ..memory import capture
        capture.submit_imported(cid, [ex["user"] for ex in conv["exchanges"]])
    log.info("imported %d %s conversation(s), %d already here", imported, source, already)
    return {"source": source, "imported": imported, "already_imported": already,
            "empty": len(conversations) - len(parsed), "folder_id": folder_id,
            "conversation_ids": ids}


# ── Reading ──────────────────────────────────────────────────────────────────
def _read_conversations(stream: IO[bytes]) -> list:
    head = stream.read(4)
    stream.seek(0)
    if head.startswith(b"PK"):
        try:
            z = zipfile.ZipFile(stream)
        except zipfile.BadZipFile:
            raise ValueError("That zip file is damaged. Download the export again.")
        info = next((i for i in z.infolist()
                     if i.filename.rsplit("/", 1)[-1] == "conversations.json"), None)
        if info is None:
            raise ValueError("This zip has no conversations.json in it. Use the data export "
                             "from ChatGPT or Claude, as it was downloaded.")
        if info.file_size > MAX_JSON_BYTES:
            raise ValueError("conversations.json in this zip is larger than 1 GB, which is more "
                             "than an export holds. It was not read.")
        raw = z.read(info)
    else:
        raw = stream.read(MAX_JSON_BYTES + 1)
        if len(raw) > MAX_JSON_BYTES:
            raise ValueError("That file is larger than 1 GB, which is more than an export holds.")
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("That is not a ChatGPT or Claude export: choose the .zip you downloaded, "
                         "or the conversations.json inside it.")
    if not isinstance(data, list) or not data:
        raise ValueError("That file has no conversations in it.")
    return data


def _detect(conversations: list) -> str:
    sample = next((c for c in conversations if isinstance(c, dict)), {})
    if "mapping" in sample:
        return "chatgpt"
    if "chat_messages" in sample:
        return "claude"
    raise ValueError("That file is not a ChatGPT or Claude export: its conversations have "
                     "neither format.")


def _ms(value) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value * 1000) if value < 1e11 else int(value)
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _parse_chatgpt(conv: dict) -> dict | None:
    if not isinstance(conv, dict):
        return None
    mapping = conv.get("mapping") or {}
    node_id = conv.get("current_node")
    if node_id not in mapping:
        # No pointer to the branch on screen: the deepest leaf is the newest.
        leaves = [k for k, v in mapping.items() if not (v or {}).get("children")]
        node_id = leaves[-1] if leaves else None
    chain, seen = [], set()
    while node_id and node_id in mapping and node_id not in seen:
        seen.add(node_id)
        node = mapping[node_id] or {}
        chain.append(node.get("message"))
        node_id = node.get("parent")
    messages = []
    for m in reversed(chain):
        if not m:
            continue
        role = (m.get("author") or {}).get("role")
        if role not in ("user", "assistant"):
            continue
        if (m.get("metadata") or {}).get("is_visually_hidden_from_conversation"):
            continue
        content = m.get("content") or {}
        parts = content.get("parts")
        if isinstance(parts, list):
            text = "\n".join(p for p in parts if isinstance(p, str))
        else:
            text = content.get("text") or ""
        if content.get("content_type") not in (None, "text", "multimodal_text"):
            # Code the model ran, its output, browsing results: tool traffic,
            # not what either side said.
            continue
        messages.append((role, text.strip(), _ms(m.get("create_time"))))
    return _conversation(str(conv.get("id") or conv.get("conversation_id") or ""),
                         conv.get("title"), _ms(conv.get("create_time")),
                         _ms(conv.get("update_time")), messages)


def _parse_claude(conv: dict) -> dict | None:
    if not isinstance(conv, dict):
        return None
    messages = []
    for m in conv.get("chat_messages") or []:
        role = {"human": "user", "assistant": "assistant"}.get(m.get("sender"))
        if not role:
            continue
        blocks = [b.get("text", "") for b in (m.get("content") or [])
                  if isinstance(b, dict) and b.get("type") == "text"]
        text = "\n\n".join(t for t in blocks if t) or m.get("text") or ""
        messages.append((role, text.strip(), _ms(m.get("created_at"))))
    return _conversation(str(conv.get("uuid") or ""), conv.get("name"),
                         _ms(conv.get("created_at")), _ms(conv.get("updated_at")), messages)


def _conversation(source_id: str, title, created, updated, messages: Iterable) -> dict | None:
    """Messages paired into exchanges. Two messages in a row from one side
    are one message; a reply with nothing before it keeps an empty prompt."""
    exchanges: list[dict] = []
    for role, text, ts in messages:
        if not text:
            continue
        if role == "user":
            if exchanges and not exchanges[-1]["assistant"]:
                exchanges[-1]["user"] += "\n\n" + text
            else:
                exchanges.append({"user": text, "assistant": "", "ts": ts})
        else:
            if not exchanges:
                exchanges.append({"user": "", "assistant": text, "ts": ts})
            elif exchanges[-1]["assistant"]:
                exchanges[-1]["assistant"] += "\n\n" + text
            else:
                exchanges[-1]["assistant"] = text
                exchanges[-1]["ts_reply"] = ts
    if not exchanges or not source_id:
        return None
    return {"source_id": source_id, "title": title or "Imported chat",
            "created_at": created, "updated_at": updated, "exchanges": exchanges}


# ── Writing ──────────────────────────────────────────────────────────────────
def _folder(name: str) -> str:
    row = db.connect().execute("SELECT id FROM folders WHERE name = ?", (name,)).fetchone()
    return row["id"] if row else turns.create_folder(name)["id"]


def _seen(source: str, source_id: str) -> bool:
    return db.connect().execute(
        "SELECT 1 FROM imported_conversations WHERE source = ? AND source_id = ?",
        (source, source_id)).fetchone() is not None


def _write(source: str, conv: dict, folder_id: str) -> str:
    """One conversation, its turns and messages, in one transaction. Written
    directly rather than through create_turn/complete: those announce each
    turn as live and queue graph work for it, which is right for a message
    being answered now and wrong for ten thousand finished ones."""
    now = turns.now_ms()
    created = conv["created_at"] or now
    updated = conv["updated_at"] or created
    cid = new_id(CONV)
    with db.tx() as c:
        c.execute("INSERT INTO conversations (id,title,folder_id,incognito,created_at,updated_at)"
                  " VALUES (?,?,?,?,?,?)",
                  (cid, turns._clean_title(conv["title"]) or "Imported chat", folder_id, 0, created, updated))
        for seq, ex in enumerate(conv["exchanges"], start=1):
            asked = ex.get("ts") or created
            answered = ex.get("ts_reply") or asked
            tid = new_id(TURN)
            c.execute("INSERT INTO turns (id,conversation_id,seq_in_conversation,status,created_at,completed_at)"
                      " VALUES (?,?,?,?,?,?)", (tid, cid, seq, "completed", asked, answered))
            c.execute("INSERT INTO messages (id,turn_id,role,text,created_at) VALUES (?,?,?,?,?)",
                      (new_id(MSG), tid, "user", ex["user"], asked))
            if ex["assistant"]:
                c.execute("INSERT INTO messages (id,turn_id,role,text,created_at) VALUES (?,?,?,?,?)",
                          (new_id(MSG), tid, "assistant", ex["assistant"], answered))
        c.execute("INSERT INTO imported_conversations (source,source_id,conversation_id,imported_at)"
                  " VALUES (?,?,?,?)", (source, conv["source_id"], cid, now))
    return cid
