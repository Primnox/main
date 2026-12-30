"""A short name for a conversation, written by the model once it has replied.

A conversation is named at once from its first message (turns.title_from):
instant, free, and never in the way of the reply. That name is the opening
line cut to length, so a pasted log or a long request names its chat
"STOPTEST alpha beta gamma delta…". Once a reply has finished, this asks the
active model for a few words that say what the conversation is about, in the
background, and swaps them in.

What it never does:
- hold up a reply: it starts after `turns.complete`, on its own thread;
- overwrite a name the person chose: the swap only happens while the title is
  still the one derived from the first message (compare-and-set in one
  transaction, so a rename that lands mid-call wins);
- name an incognito chat: nothing about one is kept;
- fail loudly: no title, an empty one or an error leaves the derived name.

It tries on the first few turns, so a model that was down for the first reply
still gets a chance on the next one.
"""
from __future__ import annotations

import logging
import re
import threading
from typing import Callable

from ..storage import db
from . import ephemeral, turns, wordless

log = logging.getLogger(__name__)

TRY_TURNS = 3          # name it from one of the first three replies
TITLE_MAX = 60
REPLY_EXCERPT = 1500   # enough to know the topic; a title needs no more
QUESTION_EXCERPT = 1500

SYSTEM = (
    "You name conversations. Reply with a JSON object {\"title\": \"...\"}: "
    "a title of 2 to 6 words saying what the conversation is about, in the language "
    "the user wrote in. Sentence case, no quotes, no emoji, no full stop at the end. "
    "Name the topic, not the request: \"Login bug in auth.py\", not \"Help me fix my code\"."
)
SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}

_WRAP = re.compile(r'^[\s"\'“”‘’`*#_-]+|[\s"\'“”‘’`*#_.:;,-]+$')


def clean(raw: object) -> str | None:
    """The model's title made fit for the sidebar, or None if there isn't one."""
    if not isinstance(raw, str):
        return None
    text = " ".join(raw.split())
    text = re.sub(r"^(title|name)\s*:\s*", "", text, flags=re.I)
    text = _WRAP.sub("", text)
    if not text or len(text) < 2:
        return None
    if len(text) > TITLE_MAX:
        cut = text[:TITLE_MAX]
        space = cut.rfind(" ")
        text = (cut[:space] if space > TITLE_MAX // 2 else cut).rstrip(" ,.;:—-") + "…"
    return text


def _first_message(conversation_id: str) -> str | None:
    row = db.connect().execute(
        "SELECT m.text, m.turn_id FROM messages m JOIN turns t ON t.id = m.turn_id"
        " WHERE t.conversation_id = ? AND m.role = 'user'"
        " ORDER BY t.seq_in_conversation ASC LIMIT 1", (conversation_id,)).fetchone()
    return (row["text"] or wordless.titled(wordless.names(row["turn_id"]))) if row else None


def still_derived(conversation_id: str) -> str | None:
    """The current title if it is still the one taken from the first message
    (so nobody has renamed it and no model has named it yet), else None."""
    first = _first_message(conversation_id)
    if first is None:
        return None
    row = db.connect().execute("SELECT title FROM conversations WHERE id = ?",
                               (conversation_id,)).fetchone()
    if row is None:
        return None
    current = row["title"] or turns.DEFAULT_TITLE
    derived = turns.title_from(first)
    return current if current in (derived, turns.DEFAULT_TITLE) else None


def _swap(conversation_id: str, expected: str, title: str) -> bool:
    with db.tx() as c:
        cur = c.execute("UPDATE conversations SET title = ? WHERE id = ? AND title = ?",
                        (title, conversation_id, expected))
        return cur.rowcount == 1


def _asks(want_title: bool, want_tile: bool) -> tuple[str, dict]:
    """The system prompt and schema for what is wanted: a name, a tile (tiles.py), or both in one call."""
    from . import tiles
    props: dict = {}
    if want_title:
        props["title"] = {"type": "string"}
    if want_tile:
        props["tile"] = tiles.SCHEMA
    if want_title and want_tile:
        system = SYSTEM.replace('{\"title\": \"...\"}', '{\"title\": \"...\", \"tile\": {...}}') + " " + tiles.PROMPT
    elif want_title:
        system = SYSTEM
    else:
        system = tiles.SYSTEM
    return system, {"type": "object", "properties": props, "required": list(props)}


def name_conversation(conversation_id: str, question: str, reply: str, *,
                      call: Callable | None = None, title: bool = True) -> str | None:
    """Ask for a title, and the chat's desk tile while it has none (tiles.py),
    in one call. Store the title if the derived one is still there, and the tile.
    Returns the new title, or None. Never raises."""
    try:
        from . import tiles
        expected = still_derived(conversation_id) if title else None
        want_tile = tiles.wanted() and tiles.missing(conversation_id)
        if expected is None and not want_tile:
            return None
        if call is None:
            # The chat's own model: the active one, when it was elsewhere,
            # was sent the first question and reply of a local chat.
            from ..models import oneshot
            call = oneshot.for_conversation(conversation_id)
        system, schema = _asks(expected is not None, want_tile)
        asked = f"User: {question[:QUESTION_EXCERPT]}\n\nAssistant: {reply[:REPLY_EXCERPT]}"
        result = call([{"role": "system", "content": system}, {"role": "user", "content": asked}],
                      schema, max_tokens=200 if want_tile else 60, timeout_s=60.0, background=True)
        data = getattr(result, "data", None)
        data = data if isinstance(data, dict) else {}
        if want_tile:
            tile = tiles.clean(data.get("tile"))
            if tile is not None and tiles.put(conversation_id, tile) and expected is None:
                tiles.announce(conversation_id)
        if expected is None:
            return None
        named = clean(data.get("title"))
        if not named or named == expected or not _swap(conversation_id, expected, named):
            # No name, or renamed while we asked (theirs stands): the tile may still be new.
            if want_tile:
                tiles.announce(conversation_id)
            return None
        from ..kernel.events import bus
        bus.emit("conversation.titled", {"title": named}, conversation_id=conversation_id)
        return named
    except Exception:
        log.warning("naming conversation %s did not finish", conversation_id, exc_info=True)
        return None


def schedule(conversation_id: str, question: str, reply: str, *, incognito: bool,
             call: Callable | None = None) -> bool:
    """Start naming on a background thread when it is due. Returns whether it started."""
    if incognito or ephemeral.is_incognito(conversation_id) or not (reply or "").strip():
        return False
    from . import tiles
    from ..settings import tunables
    want_title = int(tunables.get("chat.smart_titles")) == 1
    want_tile = tiles.wanted()
    if not (want_title or want_tile):
        return False
    if turns.current_turn_number(conversation_id) > TRY_TURNS:
        return False
    if not ((want_title and still_derived(conversation_id) is not None)
            or (want_tile and tiles.missing(conversation_id))):
        return False
    threading.Thread(target=name_conversation, name="primnox2-title", daemon=True,
                     args=(conversation_id, question, reply),
                     kwargs={"call": call, "title": want_title}).start()
    return True
