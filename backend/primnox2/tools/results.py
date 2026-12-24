"""What a tool brought back, kept for the turn that asked for it and nowhere else.

In a long turn a result goes to the model as a short observation with a handle (`res_…`), and `read_result` redeems the
handle. So the whole text has to be somewhere, until the turn ends: tool results aren't sent again in the next one.

It is in memory. Until 2026-12-24 it was in a database of its own, `primnox_v2.db` in the app data folder. Every mail, page
and memory a tool had read was in there: as plain text also when `primnox.db` is encrypted, from incognito chats too, never
deleted with its chat, with a memory that was forgotten or with the data folder. `erase_old_file` takes that file away.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import re
import sqlite3
from pathlib import Path

log = logging.getLogger("primnox2.tools.results")


def estimate_tokens(text: str) -> int:
    from ..context import service            # it imports the scheduler, which imports this
    return service.estimate_tokens(text)

_HEAD_LINES = 12
_TAIL_LINES = 6

# Results that look like failures are summarised from the end rather than the
# start: a traceback's useful line is the last one, and a head-only summary of
# a stack trace is the least informative possible excerpt.
_FAILURE_MARKERS = re.compile(
    r"traceback \(most recent call last\)|^\s*(error|fatal|exception)\b|\berror:", re.I | re.M
)


def _to_text(result: object) -> tuple[str, str]:
    """Return `(text, shape)` for any tool return value.

    Shape is one of "json", "lines", "text" and decides how the observation
    is built. Structured results get a structural summary; flat text gets an
    excerpt.
    """
    if isinstance(result, (dict, list)):
        try:
            return json.dumps(result, ensure_ascii=False, default=str), "json"
        except (TypeError, ValueError):
            return str(result), "text"

    text = result if isinstance(result, str) else str(result)
    stripped = text.strip()
    if stripped[:1] in "{[" and stripped[-1:] in "}]":
        try:
            json.loads(stripped)
            return text, "json"
        except ValueError:
            pass
    return text, ("lines" if text.count("\n") >= 2 else "text")


def _describe_json(text: str, budget_tokens: int) -> str:
    """Summarise a structured result by its shape, not its bytes.

    "47 items, keys: path, line, match" tells the model what it is holding
    and whether it needs more, in a fraction of the tokens the array costs.
    """
    try:
        data = json.loads(text)
    except ValueError:  # pragma: no cover - _to_text already validated
        return _excerpt(text, budget_tokens)

    if isinstance(data, list):
        head = data[:3]
        keys: list[str] = []
        for item in data[:20]:
            if isinstance(item, dict):
                for key in item:
                    if key not in keys:
                        keys.append(key)
        parts = [f"list of {len(data)} item{'s' if len(data) != 1 else ''}"]
        if keys:
            parts.append(f"keys: {', '.join(keys[:8])}")
        sample = json.dumps(head, ensure_ascii=False, default=str)
        return f"{'; '.join(parts)}\nfirst {len(head)}: {_excerpt(sample, max(20, budget_tokens - 30))}"

    if isinstance(data, dict):
        keys = list(data)
        sample = {k: data[k] for k in keys[:6]}
        rendered = json.dumps(sample, ensure_ascii=False, default=str)
        return (
            f"object with {len(keys)} key{'s' if len(keys) != 1 else ''}: {', '.join(keys[:10])}\n"
            f"{_excerpt(rendered, max(20, budget_tokens - 30))}"
        )

    return _excerpt(text, budget_tokens)


def _excerpt(text: str, budget_tokens: int) -> str:
    """Trim text to a token budget, marking where the cut happened."""
    if estimate_tokens(text) <= budget_tokens:
        return text
    # A first guess at ~4 characters a token, then shrunk until the shared
    # estimate agrees: it counts non-English text and unbroken runs (base64,
    # hex, minified code) at far fewer characters a token, so a fixed ratio
    # overran the budget for exactly the output that is hardest to read.
    budget_chars = max(40, budget_tokens * 4 - 20)
    cut = f"{text[:budget_chars].rstrip()}…[truncated]"
    for _ in range(6):
        cost = estimate_tokens(cut)
        if cost <= budget_tokens or budget_chars <= 40:
            break
        budget_chars = max(40, int(budget_chars * budget_tokens / cost * 0.95))
        cut = f"{text[:budget_chars].rstrip()}…[truncated]"
    return cut


def _describe_lines(text: str, budget_tokens: int) -> str:
    """Summarise a multi-line result as head (or tail, on failures) + count."""
    lines = text.splitlines()
    failure = bool(_FAILURE_MARKERS.search(text))

    if failure:
        shown = lines[-_TAIL_LINES:]
        prefix = f"{len(lines)} lines, ends with:"
    else:
        shown = lines[:_HEAD_LINES]
        prefix = f"{len(lines)} lines, starts with:"

    body = "\n".join(shown)
    hidden = len(lines) - len(shown)
    suffix = f"\n…{hidden} more line{'s' if hidden != 1 else ''} in the full result" if hidden > 0 else ""
    return _excerpt(f"{prefix}\n{body}", budget_tokens) + suffix


def summarize(result: object, *, budget_tokens: int) -> str:
    """What the model sees of a result: a head, or a tail for a failure, or the shape of a list."""
    text, shape = _to_text(result)
    if not text.strip():
        return "(empty result)"
    if shape == "json":
        return _describe_json(text, budget_tokens)
    if shape == "lines":
        return _describe_lines(text, budget_tokens)
    return _excerpt(text, budget_tokens)


# ── kept for a turn ──────────────────────────────────────────────────────────
_kept: "dict[str, dict[str, str]]" = {}      # turn → handle → the whole text


def keep(turn: str | None, tool: str, output: str, *, budget_tokens: int) -> "tuple[str, str]":
    """(the handle, what the model sees). The same result a second time in a turn costs a mention, not a second summary."""
    handle = "res_" + hashlib.sha256(f"{tool}\x00{output}".encode("utf-8", "replace")).hexdigest()[:16]
    mine = _kept.setdefault(turn or "", {})
    if handle in mine:
        return handle, f"[identical to {handle}, already retrieved — reuse that result]"
    mine[handle] = output
    return handle, summarize(output, budget_tokens=budget_tokens)


def whole(turn: str | None, handle: str) -> str | None:
    return _kept.get(turn or "", {}).get(handle)


def forget(turn: str | None) -> None:
    """The turn is over, and nothing can ask for its results again."""
    _kept.pop(turn or "", None)


def _find(lines: list[str], query: str) -> list[int]:
    """Line indices matching `query` as a regex, falling back to literal text.

    Tried in that order rather than the reverse because a caller that means
    a pattern (`def \\w+_router`) gets what it asked for, while a caller that
    meant literal text still finds it on the second pass.
    """
    def scan(pattern: re.Pattern) -> list[int]:
        return [i for i, line in enumerate(lines) if pattern.search(line)]

    try:
        hits = scan(re.compile(query, re.I))
    except re.error:
        hits = []
    if hits:
        return hits
    literal = re.escape(query)
    if literal == query:
        return hits
    return scan(re.compile(literal, re.I))


def matching(text: str, query: str, *, context_lines: int = 2, max_matches: int = 20,
             budget_tokens: int = 400) -> "tuple[int, str]":
    """(how many lines match, those lines with their neighbours).

    `query` is treated as a regular expression, then retried as literal text
    if that finds nothing. A query written by a model is as likely to be a
    filename or a snippet of prose as a pattern, and `items[0]` is a valid
    regex that matches neither itself nor anything else useful.
    """
    lines = text.splitlines()
    hits = _find(lines, query)
    wanted: set[int] = set()
    for index in hits[:max_matches]:
        wanted.update(range(max(0, index - context_lines), min(len(lines), index + context_lines + 1)))
    chunks: list[str] = []
    previous: int | None = None
    for index in sorted(wanted):
        if previous is not None and index != previous + 1:
            chunks.append("…")
        chunks.append(lines[index])
        previous = index
    return len(hits), _excerpt("\n".join(chunks), budget_tokens)


# ── the old file ─────────────────────────────────────────────────────────────
def erase_old_file() -> None:
    """Versions up to 2.0.0-alpha.4 left every tool result ever read in a file beside the app's data. It goes, whole, if
    nothing else is in it. Version 1 kept facts and tasks there; where it has some, only the results go, and the space
    they took is written over."""
    folder = (Path(os.environ["APPDATA"]) / "primnox_extension" if os.environ.get("APPDATA")
              else Path.home() / ".primnox_extension")
    at = Path(os.environ.get("PRIMNOX_V2_DB") or folder / "primnox_v2.db")
    if not at.is_file():
        return
    try:
        with contextlib.closing(sqlite3.connect(at, timeout=5, isolation_level=None)) as c:
            c.execute("PRAGMA secure_delete = ON")
            c.execute("DROP TABLE IF EXISTS results")
            names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            others = any(t in names and c.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone()
                         for t in ("facts", "tasks", "events", "episodes"))
            c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            c.execute("VACUUM")
            c.execute("PRAGMA journal_mode = DELETE")
        if not others:
            for name in (at, at.with_name(at.name + "-wal"), at.with_name(at.name + "-shm")):
                name.unlink(missing_ok=True)
        log.info("the old file of tool results is erased")
    except (OSError, sqlite3.Error):
        # Another Primnox has it open, or it isn't a database any more. The next start tries again.
        log.warning("the old file of tool results could not be erased yet", exc_info=True)
