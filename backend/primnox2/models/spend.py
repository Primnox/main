"""What cloud models cost today, and the most they may.

Counted where a request is answered, not where a reply is stored, so it has what
chat/usage.py cannot: replies that failed or were stopped, and the calls nobody
sees (saving memories, Study, a side question). On 2026-12-17 the person found
$0.30 gone and nothing in the app could say on what.

Only a price the provider itself reports is counted (OpenRouter does, with every
reply). One that reports none adds nothing, and the screen says so.

The limit is asked before each request, so the last one allowed can pass it by
its own price. Models on this computer are never asked about.
"""
from __future__ import annotations

import logging
import threading
from datetime import date

log = logging.getLogger("primnox2.spend")

# Enough for a day of ordinary use on a small model, and low enough that a
# mistake stops early. One press goes on past it.
DEFAULT_LIMIT = 0.25
MAX_LIMIT = 1000.0
_KEY = "spend.settings"
_lock = threading.Lock()


# How the message below starts: a lesson keeps only the words it failed with.
LIMIT_WORDS = "Today's limit of $"


class LimitReached(RuntimeError):
    """Today's limit is spent. Not the provider's doing, so no other is tried."""


def _store():
    from ..settings import models as profile_store
    return profile_store


def settings() -> dict:
    saved = _store()._read(_KEY, {})
    saved = saved if isinstance(saved, dict) else {}
    limit = saved.get("limit", DEFAULT_LIMIT)
    ok = isinstance(limit, (int, float)) and not isinstance(limit, bool) and 0 <= limit <= MAX_LIMIT
    return {"limit": float(limit) if ok else DEFAULT_LIMIT, "strong": saved.get("strong") is True}


def change(*, limit: "float | None" = None, strong: "bool | None" = None) -> dict:
    """`limit` 0 means no limit."""
    now = settings()
    if limit is not None:
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not 0 <= limit <= MAX_LIMIT:
            raise ValueError(f"Give the limit as dollars a day, from 0 (no limit) to {MAX_LIMIT:,.0f}.")
        now["limit"] = round(float(limit), 4)
    if strong is not None:
        now["strong"] = bool(strong)
    _store()._write(_KEY, now)
    return now


def _today() -> dict:
    row = _store()._read("spend.today", {})
    if not isinstance(row, dict) or row.get("day") != date.today().isoformat():
        row = {"day": date.today().isoformat(), "usd": 0.0, "requests": 0, "unpriced": 0, "extra": 0.0}
    return row


def record(cost: "float | None") -> None:
    """One answered cloud request. Never raises: a reply is worth more than its price."""
    try:
        with _lock:
            row = _today()
            row["requests"] += 1
            if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
                row["usd"] = round(row["usd"] + float(cost), 8)
            else:
                row["unpriced"] += 1
            _store()._write("spend.today", row)
    except Exception:                                         # noqa: BLE001
        log.debug("the cost of a request was not kept", exc_info=True)


def allow_more() -> dict:
    """As much again, for today only."""
    with _lock:
        row = _today()
        # From what is spent, not from the limit: the last request may have gone
        # past it by more than one step.
        row["extra"] = round(max(0.0, row["usd"] - settings()["limit"]) + settings()["limit"], 6)
        _store()._write("spend.today", row)
    return summary()


def summary() -> dict:
    row, chosen = _today(), settings()
    allowed = chosen["limit"] + row["extra"] if chosen["limit"] else 0.0
    return {**chosen, "spent": row["usd"], "requests": row["requests"], "unpriced": row["unpriced"],
            "allowed": round(allowed, 6), "reached": bool(chosen["limit"]) and row["usd"] >= allowed}


def check() -> None:
    """Raises LimitReached when nothing more may be spent today."""
    try:
        now = summary()
    except Exception:                                         # noqa: BLE001 - no database yet
        return
    if now["reached"]:
        raise LimitReached(
            f"{LIMIT_WORDS}{now['allowed']:.2f} for paid models is used up, so nothing was sent. "
            "Allow more for today, change the limit in Settings › Models, or use a model on this computer.")


def is_free(model: "str | None") -> bool:
    """OpenRouter's free models say so in their name, so the limit leaves them alone."""
    name = (model or "").strip().lower()
    return name.endswith(":free") or name == "openrouter/free"


def strong_model() -> bool:
    try:
        return settings()["strong"]
    except Exception:                                         # noqa: BLE001
        return False
