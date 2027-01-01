"""A chat's tile on the desk, designed by the model.

The desk (frontend/src/app/desk) shows the newest chats as coloured tiles. Left
to itself a tile says the first message, cut short, over a pattern picked from
the chat's id: "sup can you help me with something can you…" on random hills.
Here the model, which has read the chat, designs it instead: a headline of a
few words, the colour that suits it, a drawing, and, when the chat comes down to
one figure ("₹8,000", "Fri 10:00"), that figure big.

It is asked right after the chat is named (titles.schedule), and by itself: a
name is wanted in a second, and with a tile to design in the same answer it
wasn't. A chat from before this existed gets one on the desk (`design`, route
POST /conversations/{id}/tile), once.

A tile is data only, like a card in a reply (context/cards.py): a few short
strings and names from fixed lists. Nothing the model writes is drawn as SVG or
HTML, so a tile can't carry a link, a script or someone else's picture.

What it never does: design an incognito chat (nothing about one is kept), or
raise. A tile that can't be read leaves the desk's own look.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Callable

from ..storage import db
from . import ephemeral

log = logging.getLogger(__name__)

QUESTION_EXCERPT = REPLY_EXCERPT = 1500      # enough to know what a chat is about

# The frontend's names for these: COLOURS (desk/colours.ts), SCENE_NAMES
# (desk/Scene.tsx), MOTIF_NAMES (desk/Motif.tsx), PATTERNS (desk/DeskArt.tsx). Kept equal by
# frontend/tests/desk-tiles.test.tsx, which reads this file.
COLOURS = ("teal", "lavender", "bone", "amber", "clay")
SCENES = ("files", "made", "notes", "projects", "calendar", "memory", "lessons", "graph")
# Pictures of what a chat is about: a tile looks like its topic, not like every other tile.
MOTIFS = ("travel", "sleep", "money", "code", "study", "food", "music", "health", "fitness",
          "shopping", "weather", "writing", "slides", "chat", "idea", "home", "games", "work", "people")
PATTERNS = ("hills", "orbits", "steps", "petals", "tide", "bars")
DRAWINGS = MOTIFS + SCENES + PATTERNS + ("none",)

HEADLINE_MAX = 48
BIG_MAX = 12
LINE_MAX = 60

PROMPT = (
    "Also design the chat's tile for the home screen: a coloured card someone "
    "glances at to find this chat again. \"tile\": {\"headline\": 2 to 5 words "
    "that say what it is, warmer and shorter than a title, never the user's own "
    "opening words, no slurs or swearing even if they used them; \"colour\": one "
    f"of {', '.join(COLOURS)}, to suit its mood; \"drawing\": the ink drawing on it, "
    "a picture of its topic, the one that fits best of "
    f"{', '.join(MOTIFS)}; or, when none of those fits, one of {', '.join(SCENES)} (pictures "
    "of those things in the app), or an abstract one of hills (a way travelled), orbits "
    "(things around one centre), steps (progress), petals (something personal), tide "
    "(something calm), bars (numbers). Two chats on different topics should not look alike; "
    "\"big\": only when the chat comes down to "
    "one figure, date or score, that, in a few characters (\"₹8,000\", \"Fri 10:00\"), "
    "else leave it out; \"line\": a few more words under the headline, or leave it out}."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "colour": {"type": "string", "enum": list(COLOURS)},
        "drawing": {"type": "string", "enum": list(DRAWINGS)},
        "big": {"type": "string"},
        "line": {"type": "string"},
    },
    "required": ["headline", "colour", "drawing"],
}

# A model reaches for the word it knows; the tile has five colours.
_HUES = {"green": "teal", "purple": "lavender", "blue": "lavender", "periwinkle": "lavender",
         "white": "bone", "grey": "bone", "gray": "bone", "beige": "bone",
         "yellow": "amber", "orange": "amber", "red": "clay", "pink": "clay", "coral": "clay"}


def _say(value: object, most: int) -> str:
    """One short line, cut at a word and shown as cut."""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return ""
    text = " ".join(str(value).split()).strip(" \"'“”‘’`*#")
    if len(text) <= most:
        return text
    cut = text[: most - 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > most // 2 else cut).rstrip(" ,.;:—-") + "…"


def clean(raw: object) -> dict | None:
    """The model's tile made safe to keep and draw, or None if there is none."""
    if not isinstance(raw, dict):
        return None
    headline = _say(raw.get("headline") or raw.get("title"), HEADLINE_MAX)
    if len(headline) < 2:
        return None
    colour = _say(raw.get("colour") or raw.get("color"), 20).lower()
    colour = colour if colour in COLOURS else _HUES.get(colour)
    drawing = _say(raw.get("drawing"), 20).lower()
    tile: dict = {"headline": headline}
    if colour:
        tile["colour"] = colour
    if drawing in DRAWINGS:
        tile["drawing"] = drawing
    # A "big" that is the headline again, or a sentence, isn't a figure to read from afar: dropped,
    # not cut down to one ("this is a…").
    whole = _say(raw.get("big"), 200)
    if whole and len(whole) <= BIG_MAX and len(whole.split()) <= 3 and whole.lower() != headline.lower():
        tile["big"] = whole
    line = _say(raw.get("line"), LINE_MAX)
    if line and line.lower() != headline.lower():
        tile["line"] = line
    return tile


def read(stored: object) -> dict | None:
    """A kept tile, as stored, read back (and checked again: a stored one is never trusted more)."""
    if not isinstance(stored, str) or not stored:
        return None
    try:
        return clean(json.loads(stored))
    except (TypeError, ValueError):
        return None


def get(conversation_id: str) -> dict | None:
    row = db.connect().execute(
        "SELECT tile FROM conversation_tiles WHERE conversation_id = ?", (conversation_id,)).fetchone()
    return read(row["tile"]) if row else None


def wanted() -> bool:
    """Tiles are designed when a chat is named, so they follow that setting."""
    from ..settings import tunables
    try:
        return int(tunables.get("chat.smart_titles")) == 1
    except Exception:
        return False


def missing(conversation_id: str) -> bool:
    return get(conversation_id) is None


def put(conversation_id: str, tile: dict) -> bool:
    """Keep a tile. False when the chat is gone, or is one nothing is kept for."""
    if ephemeral.is_incognito(conversation_id):
        return False
    with db.tx() as c:
        if c.execute("SELECT 1 FROM conversations WHERE id = ? AND incognito = 0",
                     (conversation_id,)).fetchone() is None:
            return False
        c.execute("INSERT INTO conversation_tiles (conversation_id, tile, made_at) VALUES (?, ?, ?)"
                  " ON CONFLICT(conversation_id) DO UPDATE SET tile = excluded.tile, made_at = excluded.made_at",
                  (conversation_id, json.dumps(tile, ensure_ascii=False), int(time.time() * 1000)))
    return True


def forget(conversation_id: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM conversation_tiles WHERE conversation_id = ?", (conversation_id,))


def announce(conversation_id: str) -> None:
    """The open app re-reads its chats on this (app/data/useChat.ts), and the desk redraws."""
    from ..kernel.events import bus
    bus.emit("conversation.titled", {"tile": True}, conversation_id=conversation_id)


def _opening(conversation_id: str) -> tuple[str, str] | None:
    """The first thing asked and the first answer, which say what a chat is about."""
    rows = db.connect().execute(
        "SELECT m.role, m.text FROM messages m JOIN turns t ON t.id = m.turn_id"
        " WHERE t.conversation_id = ? AND m.role IN ('user', 'assistant')"
        " ORDER BY t.seq_in_conversation ASC, m.created_at ASC LIMIT 6", (conversation_id,)).fetchall()
    from .titles import nothing_yet
    at = next((i for i, r in enumerate(rows) if r["role"] == "user" and r["text"] and not nothing_yet([r["text"]])), None)
    if at is None:
        return None                                         # a "hi" says nothing, and its tile would be kept
    question = rows[at]["text"]
    reply = next((r["text"] for r in rows[at:] if r["role"] == "assistant" and r["text"]), "")
    return (question, reply) if question else None


SYSTEM = ("You design home-screen tiles for conversations. Reply with a JSON object "
          "{\"tile\": {...}}, in the language the user wrote in. " + PROMPT)


def design(conversation_id: str, *, call: Callable | None = None) -> dict | None:
    """A tile for a chat that has none yet, from how it began. Returns the tile
    (the one already there when it has one), or None. Never raises."""
    try:
        if ephemeral.is_incognito(conversation_id):
            return None
        have = get(conversation_id)
        if have is not None:
            return have
        opening = _opening(conversation_id)
        if opening is None:
            return None
        question, reply = opening
        if call is None:
            # The chat's own model, as for its title (titles.py).
            from ..models import oneshot
            if oneshot.stays_here(conversation_id):
                return None                         # held with a model on this PC: not shown to one in the cloud
            call = oneshot.for_conversation(conversation_id)
        asked = f"User: {question[:QUESTION_EXCERPT]}\n\nAssistant: {reply[:REPLY_EXCERPT]}"
        result = call([{"role": "system", "content": SYSTEM}, {"role": "user", "content": asked}],
                      {"type": "object", "properties": {"tile": SCHEMA}, "required": ["tile"]},
                      max_tokens=160, timeout_s=60.0, background=True)
        data = getattr(result, "data", None)
        tile = clean(data.get("tile") if isinstance(data, dict) else None)
        if tile is None:
            # Said, so a desk that stays undesigned can be explained from the log.
            log.warning("no tile for %s: %s", conversation_id,
                        getattr(result, "error", None) or "the model's answer had no tile in it")
            return None
        if not put(conversation_id, tile):
            return None
        announce(conversation_id)
        return tile
    except Exception:
        log.warning("designing a tile for %s did not finish", conversation_id, exc_info=True)
        return None
