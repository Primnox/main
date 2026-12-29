"""Who does the work in a Code session: Primnox itself, or another maker's agent that runs as itself with Primnox round it.

Until 2026-12-26 Antigravity was run with its tools off, as a plain model behind Primnox's requests, and its maker rules
that out (settings/cli_connections.py). What its maker does allow, by name, is "wrapping it with a third-party user
interface (e.g., via agent client protocol)" (antigravity.google/terms). So the unmodified program does the work here with
its own tools and the person's own sign-in; Primnox shows it, asks before it changes anything, and lends it its memory.

Claude Code works the same way with the person's own API key. With a Claude plan Anthropic has to approve it first
(claude_code.py `PLAN_APPROVED`).
"""
from __future__ import annotations

import time

from ..storage import db

PRIMNOX = "primnox"
NAMES = {"antigravity": "Antigravity", "claude": "Claude Code"}


class EngineError(ValueError):
    """Its text is a sentence for the person."""


def _module(engine: str):
    from . import antigravity, claude_code
    return {"antigravity": antigravity, "claude": claude_code}[engine]


def row(conversation_id: "str | None") -> "dict | None":
    if not conversation_id:
        return None
    found = db.connect().execute("SELECT engine, session, model, thinking FROM code_session_engine WHERE conversation_id = ?",
                                 (conversation_id,)).fetchone()
    return dict(found) if found is not None and found["engine"] in NAMES else None


def of(conversation_id: "str | None") -> "str | None":
    """The engine of this session, or None when Primnox does the work."""
    found = row(conversation_id)
    return found["engine"] if found else None


def check(engine: str) -> "str | None":
    """The engine a request names, None for Primnox itself, or EngineError."""
    engine = (engine or PRIMNOX).strip().lower()
    if engine == PRIMNOX:
        return None
    if engine not in NAMES:
        raise EngineError("Primnox doesn't know that agent. Choose Primnox, Antigravity or Claude Code.")
    return engine


def keep(conversation_id: str, engine: str, **changed: "str | None") -> None:
    """Store who works here, and what of `session`, `model` and `thinking` is named."""
    fields = [k for k in ("session", "model", "thinking") if k in changed]
    with db.tx() as c:
        c.execute("INSERT INTO code_session_engine (conversation_id, engine, updated_at) VALUES (?,?,?)"
                  " ON CONFLICT(conversation_id) DO UPDATE SET engine = excluded.engine, updated_at = excluded.updated_at",
                  (conversation_id, engine, int(time.time() * 1000)))
        for field in fields:
            c.execute(f"UPDATE code_session_engine SET {field} = ? WHERE conversation_id = ?", (changed[field], conversation_id))


def run(conversation_id: str, scheduler, job: dict, payload: dict) -> bool:
    """Do this turn with the session's engine. False when Primnox does its own work here."""
    engine = of(conversation_id)
    if engine is None:
        return False
    _module(engine).run_turn(scheduler, job, payload)
    return True


def choices(fresh: bool = False) -> list[dict]:
    """What the start screen and Settings show for each."""
    return [_module(e).state(fresh) for e in NAMES]


def options(conversation_id: str, ask: bool = False) -> dict:
    """What it offers here. `ask` starts it when it isn't running: only it knows its models."""
    engine = of(conversation_id)
    if engine is None:
        return {"engine": PRIMNOX, "options": []}
    return {"engine": engine, "name": NAMES[engine], "options": _module(engine).options(conversation_id, ask)}


def _last(engine: str) -> dict:
    """The model and thinking level of the session it was last used or set in. A new one begins with them (`begin_with`),
    so none there means that the person went back to its own choice."""
    found = db.connect().execute("SELECT model, thinking FROM code_session_engine WHERE engine = ? ORDER BY updated_at DESC, rowid DESC LIMIT 1",
                                 (engine,)).fetchone()
    return dict(found) if found is not None else {}


def offers(engine: str, ask: bool = False) -> dict:
    """What it offers before there is a session, with what was chosen last: its model could only be chosen once a session
    had begun, so the first message always went to its own choice (2026-12-29)."""
    last, listed = _last(engine), _module(engine).offers(ask)
    return {"engine": engine, "name": NAMES[engine], "options": [
        {**o, "value": now if (now := last.get("model" if o["id"] == "model" else "thinking")) in [c["value"] for c in o["choices"]] else o["value"]}
        for o in listed]}


def begin_with(conversation_id: str, engine: str, model: "str | None", thinking: "str | None") -> None:
    """For a new session: what was chosen before it began, or else last time. None of it is certain to be there still: one
    that has gone is let go of when it starts (antigravity.py `_open`), which the menu then shows."""
    last = _last(engine)
    kept = _module(engine).kept(model if model is not None else last.get("model"), thinking if thinking is not None else last.get("thinking"))
    keep(conversation_id, engine, **kept)


def choose(conversation_id: str, option: str, value: str) -> dict:
    engine = of(conversation_id)
    if engine is None:
        raise EngineError("Primnox works in this session itself. Choose its model in the box under your message.")
    _module(engine).choose(conversation_id, option, value)
    return options(conversation_id)


def sign_in(engine: str) -> None:
    _module(engine).sign_in()


def install_command(engine: str) -> str:
    return _module(engine).INSTALL


def close(conversation_id: str) -> None:
    for engine in NAMES:
        _module(engine).close(conversation_id)


def close_all() -> None:
    for engine in NAMES:
        _module(engine).close_all()
