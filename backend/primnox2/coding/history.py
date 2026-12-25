"""Looking back over Code sessions: search every session's requests and
replies ("which session fixed the login bug?"), and what one session cost in
tokens and model calls."""
from __future__ import annotations

import json

from ..context.cards import in_words
from ..storage import db

MAX_RESULTS = 50


def search(query: str, limit: int = 20, folder: str | None = None) -> list[dict]:
    """Sessions whose title, requests or replies contain every word of `query`,
    newest first, with the first matching line."""
    words = [w for w in (query or "").lower().split() if w][:8]
    if not words:
        return []
    limit = max(1, min(int(limit), MAX_RESULTS))
    params: list = []
    where = []
    for w in words:
        like = "%" + w.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(LOWER(c.title) LIKE ? ESCAPE '\\' OR LOWER(m.text) LIKE ? ESCAPE '\\')")
        params += [like, like]
    if folder:
        where.append("s.folder = ?")
        params.append(folder)
    rows = db.connect().execute(
        "SELECT c.id, c.title, s.folder, c.updated_at, c.archived_at, m.text, m.role, t.id AS turn_id"
        "  FROM code_sessions s JOIN conversations c ON c.id = s.conversation_id"
        "  JOIN turns t ON t.conversation_id = c.id JOIN messages m ON m.turn_id = t.id"
        f" WHERE {' AND '.join(where)}"
        " ORDER BY c.updated_at DESC, t.seq_in_conversation DESC LIMIT 2000", params).fetchall()
    out: dict[str, dict] = {}
    for r in rows:
        if r["id"] in out:
            continue
        # A card is searched by its words: every one has "title" and "text" in how it is written.
        text = in_words(r["text"] or "")
        if text != r["text"] and not all(w in text.lower() or w in (r["title"] or "").lower() for w in words):
            continue
        out[r["id"]] = {"id": r["id"], "title": r["title"], "folder": r["folder"], "updated_at": r["updated_at"],
                        "archived": r["archived_at"] is not None, "turn_id": r["turn_id"],
                        "role": r["role"], "snippet": _snippet(text, words)}
        if len(out) >= limit:
            break
    return list(out.values())


def _snippet(text: str, words: list[str], width: int = 160) -> str:
    low = text.lower()
    at = min((low.find(w) for w in words if low.find(w) >= 0), default=0)
    start = max(0, at - width // 3)
    piece = " ".join(text[start:start + width].split())
    return ("…" if start else "") + piece + ("…" if start + width < len(text) else "")


KEYS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
        "model_calls", "tool_calls")


def usage(conversation_id: str) -> dict:
    """Tokens, model calls and tool calls across a session, with the models used."""
    rows = db.connect().execute(
        "SELECT m.usage FROM messages m JOIN turns t ON t.id = m.turn_id"
        " WHERE t.conversation_id = ? AND m.role = 'assistant'", (conversation_id,)).fetchall()
    total = {k: 0 for k in KEYS}
    models: dict[str, int] = {}
    turns = 0
    for r in rows:
        try:
            u = json.loads(r["usage"] or "{}")
        except ValueError:
            continue
        if not isinstance(u, dict):
            continue
        turns += 1
        for k in KEYS:
            v = u.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                total[k] += int(v)
        model = u.get("model")
        if isinstance(model, str) and model:
            models[model] = models.get(model, 0) + 1
    return {"requests": turns, **total, "models": models}
