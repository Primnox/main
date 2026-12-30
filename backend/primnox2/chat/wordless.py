"""A message that is only files: a photo dropped in and sent, with nothing typed.

It is kept with no words, because there were none: the screen shows the file by itself, and memory and the search of
earlier chats find nothing in it that the person didn't say. A model has to be told, though. Providers refuse a message
with nothing in it, and in the history the reply would read as if it had come unasked. The same line goes with the
message and stands in the history afterwards, so a local model needn't read the chat again from there.
"""
from __future__ import annotations

import re

from ..storage import db
from . import ephemeral

NAMED = 5                       # files called by name; the rest are counted
LONGEST_NAME = 120


def names(turn_id: "str | None") -> "list[str]":
    """The files the person sent with that message, also those attached on the web, of which this PC has only the name."""
    if not turn_id or ephemeral.has_turn(turn_id):          # an incognito chat takes no files
        return []
    here = [r["original_name"] for r in db.connect().execute(
        "SELECT a.original_name FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        " WHERE ta.turn_id = ? AND a.source = 'upload' ORDER BY a.created_at", (turn_id,))]
    if here:
        return here
    from ..sync import shape
    return [str(f.get("name") or "") for f in shape.files_of(turn_id) if f.get("sent") is not False]


def for_model(text: "str | None", files: "list[str]") -> str:
    """What the model is given as the message: the person's words, or that there were none."""
    if (text or "").strip():
        return text
    said = [" ".join(f.replace('"', "'").split())[:LONGEST_NAME] for f in files if f and f.strip()]
    if not said:
        return "(I sent a file here with no words. It is no longer available.)"
    more = f" and {len(said) - NAMED} more" if len(said) > NAMED else ""
    return f"(I sent {'this file' if len(said) == 1 else 'these files'} with no words: " + ", ".join(f'"{n}"' for n in said[:NAMED]) + f"{more}.)"


def read_back(text: "str | None", turn_id: "str | None") -> str:
    """The same for one of the person's messages out of the database, where what they answered on a card meanwhile may
    stand below it on lines of its own (told.TEXT). Their own words never begin with a new line: they are stripped."""
    text = text or ""
    return text if text.strip() and not text.startswith("\n") else for_model("", names(turn_id)) + text.rstrip()


_NO_WORDS = re.compile(r'\(I sent (?:(?:this file|these files) with no words: ".*"(?: and \d+ more)?|a file here with no words\. It is no longer available)\.\)')


def own_words(text: "str | None") -> str:
    """What the person asked for in that message, without the line that stands in for no words. What a file is called is no
    request: "scan page 3.pdf" sent by itself had the instructions for making documents read with it, and page 3 shown first."""
    text = text or ""
    found = _NO_WORDS.match(text)
    return text[found.end():].strip() if found else text


def titled(files: "list[str]") -> str:
    """The words to call a chat after that began with nothing but a file: its name, without the ending."""
    first = next((f.strip() for f in files if f and f.strip()), "")
    stem, dot, _ending = first.rpartition(".")
    return stem if dot and stem.strip() else first
