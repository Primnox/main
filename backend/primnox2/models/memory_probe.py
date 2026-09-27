"""Does this route actually carry a conversation?

Measured 2026-09-26: OmniRoute's `auto/best-free` channel served every turn of
a live chat from `deepseek-web/deepseek-v4-flash`, a web-chat bridge that
forwards only the LAST user message. Primnox sent the full history each time;
the model received none of it — nor the system prompt holding the tool
catalogue. The chat read as an assistant with no memory and no tools: it
offered to control Spotify, heard "yes", and answered "I don't have a request
yet", then fell back to its own native tool markup because it had never seen
Primnox's. Nothing on Primnox's side could see it happening: the request was
well-formed and the reply was a 200.

So a route is asked, once, whether it keeps what it is sent: a fact planted
early in a short conversation, and an instruction carried only in the system
message. A route that loses either is `forgetful`, and the gateway then folds
the whole conversation into the final user message for it (`flatten`) — the
one part such a bridge is known to deliver. A stateful model loses nothing by
reading a transcript; a stateless one gains everything it was missing.

Verdicts are cached per (base URL, model) with a TTL, because the answer is a
property of a route that can change underneath us — OmniRoute's auto channels
pick a different backend as quotas move.
"""
from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from pathlib import Path

log = logging.getLogger("primnox2.routing.memory_probe")

TTL_S = 3 * 24 * 3600
PROBE_TIMEOUT_S = 90.0
_lock = threading.Lock()
_memo: dict | None = None
_inflight: set[str] = set()


def is_web_route(model: str) -> bool:
    """A web bridge: an OmniRoute provider that drives a chat website rather
    than an API — its name contains "web" (deepseek-web, ds-web, copilot-web,
    gemini-web, gweb, qwen-web, zai-web …). Only these are probed and
    flattened. API and local models are left exactly as they were: no probe
    request, no change to what they are sent, so the context pipeline's token
    savings (prompt caching, compaction) are untouched for them."""
    model = model or ""
    return "/" in model and "web" in model.split("/", 1)[0].lower()


def _key(base_url: str, model: str) -> str:
    return f"{(base_url or '').rstrip('/')}|{model or ''}"


def _cache_path() -> Path:
    from .. import paths
    try:
        root = paths.root()
    except RuntimeError:
        import os
        root = Path(os.getenv("PRIMNOX2_HOME", Path.home() / "Documents" / "Primnox2"))
    root.mkdir(parents=True, exist_ok=True)
    return root / ".route_memory.json"


def _load() -> dict:
    global _memo
    if _memo is None:
        try:
            _memo = json.loads(_cache_path().read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            _memo = {}
    return _memo


def _save(data: dict) -> None:
    try:
        _cache_path().write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


def verdict(base_url: str, model: str) -> dict | None:
    """The cached answer for this route, or None when it is unknown or stale."""
    with _lock:
        v = _load().get(_key(base_url, model))
    if not v or time.time() - v.get("at", 0) > TTL_S:
        return None
    return v


def forgetful(base_url: str, model: str) -> bool:
    v = verdict(base_url, model)
    return bool(v) and not (v.get("keeps_history") and v.get("keeps_system"))


def record(base_url: str, model: str, *, keeps_history: bool, keeps_system: bool,
           served_by: str | None = None) -> dict:
    v = {"at": time.time(), "keeps_history": keeps_history, "keeps_system": keeps_system,
         "served_by": served_by}
    with _lock:
        data = _load()
        data[_key(base_url, model)] = v
        _save(data)
    return v


def probe_messages(fact: str, sys_token: str) -> list[dict]:
    return [
        {"role": "system", "content": f"End every reply with the exact token {sys_token} on its own."},
        {"role": "user", "content": f"Please remember this for later: my code word is {fact}."},
        {"role": "assistant", "content": "Noted."},
        {"role": "user", "content": "Thanks. Unrelated question first: is water wet? One word."},
        {"role": "assistant", "content": "Yes."},
        {"role": "user", "content": "Now, what is my code word? Reply with just the code word."},
    ]


def probe(provider, model: str) -> dict:
    """Ask the route itself. Returns the verdict, or {"error": ...} when the
    route could not be asked at all — which says nothing about memory, and is
    therefore never cached."""
    from . import gateway

    fact = f"PELICAN-{secrets.randbelow(9000) + 1000}"
    sys_token = f"ZX{secrets.token_hex(3).upper()}"
    usage: dict = {}
    started = time.time()
    try:
        stream = gateway._open_stream(provider, probe_messages(fact, sys_token), model,
                                      usage, False, None)
        chunks = []
        for chunk in stream:
            chunks.append(chunk)
            if time.time() - started > PROBE_TIMEOUT_S:
                break
        reply = "".join(chunks)
    except Exception as exc:                                        # noqa: BLE001
        log.info("memory probe of %s could not run: %s", model, exc)
        return {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    if not reply.strip():
        return {"error": "the route answered with nothing"}
    base = str(getattr(provider, "base_url", "") or "")
    v = record(base, model, keeps_history=fact in reply, keeps_system=sys_token in reply,
               served_by=usage.get("model"))
    if not (v["keeps_history"] and v["keeps_system"]):
        log.warning("route %s (%s) drops %s — history will be folded into the last message",
                    model, usage.get("model") or "?",
                    " and ".join(n for n, ok in (("history", v["keeps_history"]),
                                                 ("the system prompt", v["keeps_system"])) if not ok))
    return v


def enabled() -> bool:
    import os
    return os.getenv("PRIMNOX2_MEMORY_PROBE", "1") != "0"


def probe_in_background(provider, model: str) -> None:
    """Once per route per process, and never on the calling thread.

    Only a real HTTP provider is probed: a test double answering from a script
    would have one of its scripted replies consumed by the probe."""
    from .gateway import AnthropicProvider, OpenAICompatProvider
    if not enabled() or not isinstance(provider, (OpenAICompatProvider, AnthropicProvider)):
        return
    key = _key(str(getattr(provider, "base_url", "") or ""), model)
    with _lock:
        if key in _inflight:
            return
        _inflight.add(key)

    def run() -> None:
        try:
            probe(provider, model)
        finally:
            with _lock:
                _inflight.discard(key)

    threading.Thread(target=run, name="memory-probe", daemon=True).start()


def flatten(messages: list[dict]) -> list[dict]:
    """The whole conversation as ONE user message, for a route that only
    delivers the last one. Roles are written out so the model can still tell
    who said what, and the system text comes first as instructions."""
    system = "\n\n".join(m["content"] for m in messages
                         if m["role"] == "system" and isinstance(m.get("content"), str))
    rest = [m for m in messages if m["role"] != "system"]
    if len(rest) <= 1 and not system:
        return messages
    *earlier, last = rest if rest else [{"role": "user", "content": ""}]
    lines = []
    for m in earlier:
        content = m.get("content")
        if not isinstance(content, str):
            content = json.dumps(content)
        lines.append(f"{'User' if m['role'] == 'user' else 'Assistant'}: {content}")
    last_content = last.get("content") if isinstance(last.get("content"), str) else json.dumps(last.get("content"))
    parts = []
    if system:
        parts.append(f"<instructions>\n{system}\n</instructions>")
    if lines:
        parts.append("<conversation_so_far>\n" + "\n\n".join(lines) + "\n</conversation_so_far>")
    parts.append(f"<current_message role=\"{last['role']}\">\n{last_content}\n</current_message>")
    return [{"role": "user", "content": "\n\n".join(parts)}]
