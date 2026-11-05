"""CoreProvider — Primnox Core behind the model gateway's provider interface.

Selected with PRIMNOX_PROVIDER=core (Settings › Advanced › "Use Primnox Core").
It needs no key and no network, is on-device by construction, and answers in
about a millisecond, so the gateway treats it exactly like a local model.

Tools go through the same `<tool name="…">{json}</tool>` grammar every other
model uses: the scheduler runs the call, appends the result, and calls this
provider again — which then finishes the reply from that result. No branch
anywhere else in the runtime knows this is not a neural model.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

from .engine import ENGINE_NAME, PrimnoxCore, ToolResult
from .memory import MemoryStore

# The host tools the engine knows how to use, and how each is recognised as
# offered: by name in the system prompt's tool catalogue.
KNOWN_TOOLS = ("calendar_add", "calendar_events", "web_search", "remember")
_INCOGNITO = "This is an incognito conversation"
_TOOL_CALL = re.compile(r'<tool\s+name="([^"]+)"')
_HARNESS = re.compile(r"^(?:Tool \S+ (?:completed|failed|returned)|\[(?:check|tool error|tool note|tool limit)\])")
_SUMMARY = re.compile(r"^Summary: (.*)$", re.M)
_CHUNK = re.compile(r"\S+\s*|\s+")
# Replies quote the user's words back, and the runtime executes any tool call
# it finds in a reply — in four shapes (runtime.parse_call): <tool name=…>,
# <tool_name>{…}</tool_name>, <｜DSML｜invoke …>, and tool_name({…}). Echoed
# text must never become one. A tag opener loses its "<"; a call loses the
# adjacency of "(" and "{" to a word joiner, which renders as nothing.
_TAG_OPEN = re.compile(r"<(?=/?[A-Za-z_｜|])")
_CALL_OPEN = re.compile(r"\(\s*\{")


def defang(text: str) -> str:
    """Text that shows the same but can never be parsed as a tool call."""
    return _CALL_OPEN.sub("(\u2060{", _TAG_OPEN.sub("\u2039", text))
MEMORY_FILE = "primnox_core_memory.json"

_engines: dict[str, PrimnoxCore] = {}
_engines_lock = threading.Lock()


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(part.get("text", "") for part in content if isinstance(part, dict))
    return str(content or "")


def default_memory_path() -> Path | None:
    try:
        from .. import paths
        return paths.root() / MEMORY_FILE
    except Exception:                                      # noqa: BLE001 — not configured: memory only
        return None


def engine_for(path: Path | None, clock: Callable[[], datetime] = datetime.now) -> PrimnoxCore:
    key = str(path or ":memory:")
    with _engines_lock:
        core = _engines.get(key)
        if core is None:
            core = PrimnoxCore(MemoryStore(path), clock=clock)
            _engines[key] = core
        return core


def split_messages(messages: list[dict]) -> tuple[str, list[tuple[str, str]], str, list[ToolResult]]:
    """(system text, prior history, the real user message, tool results this turn).

    Within a tool turn the scheduler appends assistant/user pairs after the
    user's message: the assistant's tool call, then the harness's report of
    it. Walking back over those pairs finds the message the user actually
    typed.
    """
    system = "\n".join(_text(m.get("content")) for m in messages if m.get("role") == "system")
    convo = [m for m in messages if m.get("role") in ("user", "assistant")]
    results: list[ToolResult] = []
    i = len(convo) - 1
    while i >= 1 and convo[i]["role"] == "user" and convo[i - 1]["role"] == "assistant":
        report, call = _text(convo[i]["content"]), _text(convo[i - 1]["content"])
        named = _TOOL_CALL.search(call)
        if not (named or _HARNESS.match(report)):
            break
        name = named.group(1) if named else (re.match(r"^Tool (\S+)", report) or [None, "tool"])[1]
        ok = report.startswith("Tool ") and (" completed successfully" in report or " returned the content" in report)
        summary = _SUMMARY.search(report)
        output = ""
        for marker in ("\nOutput:\n", "\nContent:\n"):
            if marker in report:
                output = report.split(marker, 1)[1]
                break
        results.insert(0, ToolResult(name=name, ok=ok, output=output,
                                     summary=summary.group(1).strip() if summary else ""))
        i -= 2
    user = _text(convo[i]["content"]) if i >= 0 and convo[i]["role"] == "user" else ""
    history = [(m["role"], _TOOL_CALL.split(_text(m["content"]))[0].strip()) for m in convo[:max(i, 0)]]
    return system, history, user, results


class CoreProvider:
    """A provider with no model behind it — the engine is the model."""

    name = ENGINE_NAME
    base_url = "local://primnox-core"
    kind = "local"
    is_local = True
    requires_key = False
    is_ollama = False

    def __init__(self, memory_path: Path | None | str = "default",
                 clock: Callable[[], datetime] = datetime.now) -> None:
        self.model = ENGINE_NAME
        path = default_memory_path() if memory_path == "default" else (Path(memory_path) if memory_path else None)
        self.core = engine_for(path, clock)

    def respond(self, messages: list[dict]):
        system, history, user, results = split_messages(messages)
        tools = [t for t in KNOWN_TOOLS if re.search(rf"\b{t}\b", system)]
        incognito = _INCOGNITO in system
        with _engines_lock:
            reply = self.core.respond(user, history, tool_results=results, tools=tools, learn=not incognito)
        return reply

    def stream(self, messages: list[dict], model: str | None = None, usage: dict | None = None,
               thinking: bool = False, on_thinking: Callable[[str], None] | None = None) -> Iterator[str]:
        reply = self.respond(messages)
        if on_thinking is not None and thinking:
            on_thinking("\n".join(reply.trace))
        if reply.action is not None:
            text = f'<tool name="{reply.action.name}">\n{json.dumps(reply.action.args, ensure_ascii=False)}\n</tool>'
            chunks = [text]
        else:
            text = defang(reply.text)
            chunks = _CHUNK.findall(text)
        if usage is not None:
            usage["input_tokens"] = sum(len(_text(m.get("content"))) for m in messages) // 4
            usage["output_tokens"] = max(1, len(text) // 4)
            usage["model"] = ENGINE_NAME
        yield from chunks
