"""What the model has been used for: tokens, replies and cost, by model and by chat.

Read from what each finished reply already stores in `messages.usage` (the
scheduler's per-turn totals) — nothing is counted twice and nothing new is
tracked. So it has the same blind spots: a reply that failed or was stopped
stored no usage, an incognito chat is never written down, and deleting a chat
deletes its replies' usage with it.

Cost is only ever what is known, never an estimate:
- a model on this machine costs nothing;
- a cloud model costs what its provider reported with the reply
  (OpenRouter-style `usage.cost`), and is otherwise unknown — shown as unknown,
  not as $0.
"""
from __future__ import annotations

import json
import time

from ..storage import db

# "Since Primnox started" — this process.
STARTED_AT = int(time.time() * 1000)
# Chats listed under "what's using it".
TOP_CONVERSATIONS = 5

FIELDS = (("input", "input_tokens"), ("output", "output_tokens"),
          ("cache_read", "cache_read_input_tokens"), ("cache_write", "cache_creation_input_tokens"))


def _empty(model: str | None = None) -> dict:
    row = {name: 0 for name, _ in FIELDS}
    row.update({"replies": 0, "model_calls": 0, "tool_calls": 0,
                "cost_usd": 0.0, "cost_known": True})
    if model is not None:
        row.update({"model": model, "local": None, "liked": 0, "disliked": 0})
    return row


def _tokens(row: dict) -> int:
    return sum(row[name] for name, _ in FIELDS)


def _models_on_this_machine() -> set[str]:
    """Model names that run on this machine: a saved on-device profile's, and
    every model Ollama has installed (a profile's model changes over time;
    what was pulled stays). Replies from before each reply recorded where it
    ran are judged by these."""
    from ..models import gateway
    from ..settings import models as model_profiles
    names: set[str] = set()
    try:
        names |= {p.get("model") or "" for p in model_profiles.profiles()
                  if gateway.on_device_for(p.get("kind", ""), (p.get("base_url") or "").rstrip("/"))}
        names |= {m["name"] for m in model_profiles.ollama_status().get("models", [])}
    except Exception:                                   # noqa: BLE001 — only a fallback
        pass
    return names


def _add(into: dict, usage: dict) -> None:
    for name, field in FIELDS:
        into[name] += int(usage.get(field) or 0)
    into["replies"] += 1
    into["model_calls"] += int(usage.get("model_calls") or 1)
    into["tool_calls"] += int(usage.get("tool_calls") or 0)
    local = usage.get("local")
    if local is True:
        return                                  # free
    if usage.get("cost_usd") is not None:
        into["cost_usd"] += float(usage["cost_usd"])
    else:
        # A cloud reply with no reported cost, or an older reply that never
        # recorded where it ran: the total is a floor, not the cost.
        into["cost_known"] = False


def summary(since: int | None = None, conversation_id: str | None = None) -> dict:
    since = int(since or 0)
    sql = ("SELECT m.usage, t.conversation_id, c.title, f.rating FROM messages m"
           "  JOIN turns t ON t.id = m.turn_id"
           "  JOIN conversations c ON c.id = t.conversation_id"
           "  LEFT JOIN turn_feedback f ON f.turn_id = t.id"
           " WHERE m.role = 'assistant' AND m.created_at >= ?")
    params: list = [since]
    if conversation_id:
        sql += " AND t.conversation_id = ?"
        params.append(conversation_id)
    rows = db.connect().execute(sql, params).fetchall()

    on_this_machine: set[str] | None = None        # asked only if an older reply needs it
    total = _empty()
    models: dict[str, dict] = {}
    chats: dict[str, dict] = {}
    for row in rows:
        try:
            usage = json.loads(row["usage"] or "{}")
        except (TypeError, ValueError):
            continue
        if not isinstance(usage, dict) or not usage:
            continue
        if usage.get("local") is None:
            if on_this_machine is None:
                on_this_machine = _models_on_this_machine()
            if usage.get("model") in on_this_machine:
                usage["local"] = True
        name = usage.get("model") or "unknown model"
        per_model = models.setdefault(name, _empty(name))
        _add(per_model, usage)
        # Thumbs on this model's replies (chat/feedback.py, tracker 1.10).
        if row["rating"] == 1:
            per_model["liked"] += 1
        elif row["rating"] == -1:
            per_model["disliked"] += 1
        if usage.get("local") is not None:
            # Once seen on this machine, a model name stays local; a cloud
            # reply under the same name (a failover) makes it not.
            per_model["local"] = bool(usage["local"]) and per_model["local"] is not False
        _add(total, usage)
        chat = chats.setdefault(row["conversation_id"], {"id": row["conversation_id"],
                                                         "title": row["title"], "tokens": 0})
        chat["tokens"] += sum(int(usage.get(field) or 0) for _, field in FIELDS)

    all_tokens = _tokens(total)
    by_model = sorted(models.values(), key=_tokens, reverse=True)
    for m in by_model:
        m["share"] = _tokens(m) / all_tokens if all_tokens else 0.0
        if not m["cost_known"] and m["cost_usd"] == 0:
            m["cost_usd"] = None
    top = sorted(chats.values(), key=lambda c: c["tokens"], reverse=True)[:TOP_CONVERSATIONS]
    for chat in top:
        chat["share"] = chat["tokens"] / all_tokens if all_tokens else 0.0
    prompt = total["input"] + total["cache_read"] + total["cache_write"]
    return {
        "since": since,
        "session_started_at": STARTED_AT,
        "totals": total,
        "cache_hit": total["cache_read"] / prompt if prompt and total["cache_read"] else None,
        "models": by_model,
        "conversations": top,
    }
