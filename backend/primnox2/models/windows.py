"""How much a model holds, by its name, for a provider that doesn't say.

The family table in gateway.py was the only guess, and models outgrew it: it was
under 60% of the real size for 358 of the 488 models OpenRouter lists
(2026-12-23). Any "deepseek" got 64,000 tokens, 48,000 after the room kept for
the reply, and the ones people use hold 1,048,576, so their chats were summarised
twenty times too early.

windows.json is a copy of that public list, not a request for it: the size is
known for the first message, and a provider hears nothing about another.
scripts/model_windows.py writes it again.

A provider that takes less than the model can hold refuses, and says how much it
takes; context_probe learns from that and the reply is tried again.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("windows.json")

# A dated or tagged build of the same model: "-20251001", "-2024-11-20", "-latest".
_BUILD = re.compile(r"(?:-(?:latest|preview|\d{8}|20\d\d-\d\d-\d\d))+$")

_VERSION = re.compile(r"\d{1,2}(?:-|$)")


def plain(model: str) -> str:
    """One spelling for the names a model goes by: "anthropic/claude-haiku-4.5:batch"
    on OpenRouter is "claude-haiku-4-5-20251001" at Anthropic."""
    name = (model or "").lower().rsplit("/", 1)[-1].split(":")[0]
    name = re.sub(r"\[.*?\]$", "", name)
    return re.sub(r"[._\s]+", "-", name).strip("-")


@lru_cache(maxsize=1)
def _table() -> dict[str, int]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # the family table still answers


@lru_cache(maxsize=512)
def by_name(model: str) -> int | None:
    """Tokens, or None for a model with no known relative."""
    table = _table()
    name = plain(model)
    for n in (name, _BUILD.sub("", name)):
        if n in table:
            return table[n]
    # One that came out after the file was written: the smallest of the listed
    # models its name begins like, for as long as that beginning still has the
    # version in it. "deepseek-v4-1-flash-0110" goes by the other V4.1 Flashes;
    # "deepseek" alone says nothing about which.
    words = name.split("-")
    for n in range(len(words), 0, -1):
        start = "-".join(words[:n])
        if not re.search(r"\d", start):
            return None
        # "gpt-4-1" is GPT-4.1, another model than "gpt-4-turbo" and eight times its
        # size; to a "gpt-4-9" it is the nearest there is.
        version_next = n < len(words) and bool(_VERSION.match(words[n]))
        kin = [size for known, size in table.items()
               if known == start or (known.startswith(start + "-")
                                     and bool(_VERSION.match(known[len(start) + 1:])) == version_next)]
        if kin:
            return min(kin)
    return None
