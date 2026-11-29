"""MCP servers: tools from any Model Context Protocol server, as Primnox tools.

The connector catalogue that ChatGPT and Claude grew comes from MCP. A server
is either a local program Primnox starts and talks to over stdio (most of
them: `npx -y @modelcontextprotocol/server-filesystem C:\\Notes`, `uvx
mcp-server-git`), or a URL speaking streamable HTTP. The user adds servers in
Settings › Integrations; nothing here adds one on its own, and no tool lets
the model add one.

Each tool a server offers is registered as `mcp_<server>_<tool>`, and every
call ASKS FIRST (danger MEDIUM, no reusable grant). A server is code Primnox
did not write running with the user's rights, so unlike the sandbox there is
no measured boundary behind the prompt: the prompt is the boundary, as it is
for Computer Use. What a tool returns goes back to the model as a tool result,
which the Privacy Mirror scrubs like any other.

A stdio server gets only HOME, PATH, SHELL and TERM from Primnox's environment
(the SDK's default), plus whatever the user typed for it, so a provider key in
Primnox's own environment is never handed to a server. Remote servers that
need sign-in (OAuth) are not supported yet.

The SDK is async; tool handlers run on worker threads. One background event
loop owns every session: each server is one long-lived task that opens the
transport, initialises, registers its tools and waits, so the transport's
context managers enter and exit in the same task, as anyio requires. Calls
reach it with run_coroutine_threadsafe.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shlex
import sys
import threading
import time
from contextlib import AsyncExitStack

from ..ids import new_id
from ..settings import models as settings_store
from ..tools.registry import MEDIUM, ToolContext, ToolSpec, register, unregister
from .text import cap

log = logging.getLogger("primnox2.integrations.mcp")

ID = "mcp"
_SETTING = "integrations.mcp.servers"
CONNECT_TIMEOUT_S = 30.0
CALL_TIMEOUT_S = 120.0


def _attr(obj, *names, default=None):
    """SDK 2.x renamed fields to snake_case (input_schema); 1.x has inputSchema."""
    for n in names:
        v = getattr(obj, n, None)
        if v is not None:
            return v
    return default


def _slug(text: str, limit: int) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return (s or "x")[:limit]


# ── Configuration ────────────────────────────────────────────────────────────
def configured() -> list[dict]:
    servers = settings_store._read(_SETTING, [])
    return [s for s in servers if isinstance(s, dict)] if isinstance(servers, list) else []


def _save(servers: list[dict]) -> None:
    settings_store._write(_SETTING, servers)


def split_args(line: str, windows: bool | None = None) -> list[str]:
    """One line of arguments as typed, split as that platform's shell would.
    POSIX rules eat backslashes, and on Windows a path is made of them:
    `C:\\Notes` must stay `C:\\Notes`."""
    windows = sys.platform == "win32" if windows is None else windows
    try:
        parts = shlex.split(line, posix=not windows)
    except ValueError as exc:
        raise ValueError(f"The arguments could not be read: {exc}.")
    if windows:
        parts = [p[1:-1] if len(p) >= 2 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    return parts


def _clean_config(body: dict) -> dict:
    name = str(body.get("name") or "").strip()[:60]
    if not name:
        raise ValueError("A server needs a name.")
    url = str(body.get("url") or "").strip()
    command = str(body.get("command") or "").strip()
    if bool(url) == bool(command):
        raise ValueError("Give either a command to start the server, or the URL of a remote server.")
    args = body.get("args") or []
    if isinstance(args, str):
        args = split_args(args)
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError("args must be a list of strings.")
    env = body.get("env") or {}
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        raise ValueError("env must be an object of NAME: value strings.")
    if url and not re.match(r"^https?://", url):
        raise ValueError("A remote server's URL starts with http:// or https://.")
    slugs = {_slug(s["name"], 20) for s in configured()}
    if _slug(name, 20) in slugs:
        raise ValueError(f"There is already a server called {name!r}.")
    return {"id": new_id("mcp"), "name": name, "command": command, "args": args, "env": env,
            "url": url, "enabled": True}


def add_server(body: dict, wait_s: float = CONNECT_TIMEOUT_S) -> dict:
    config = _clean_config(body)
    _save(configured() + [config])
    hub.connect(config)
    hub.wait_settled(config["id"], wait_s)
    return describe(config["id"])


def remove_server(server_id: str) -> None:
    servers = configured()
    if not any(s["id"] == server_id for s in servers):
        raise KeyError(server_id)
    hub.disconnect(server_id)
    _save([s for s in servers if s["id"] != server_id])


def reconnect(server_id: str, wait_s: float = CONNECT_TIMEOUT_S) -> dict:
    config = next((s for s in configured() if s["id"] == server_id), None)
    if config is None:
        raise KeyError(server_id)
    hub.disconnect(server_id)
    hub.connect(config)
    hub.wait_settled(server_id, wait_s)
    return describe(server_id)


def describe(server_id: str | None = None) -> dict | list[dict]:
    """What Settings shows. env VALUES are never returned, only their names."""
    out = []
    for s in configured():
        state = hub.state(s["id"])
        out.append({
            "id": s["id"], "name": s["name"], "command": s["command"], "args": s["args"],
            "env_names": sorted(s.get("env", {})), "url": s["url"], "enabled": s.get("enabled", True),
            "status": state["status"], "error": state["error"], "tools": state["tools"],
        })
    if server_id is not None:
        return next(o for o in out if o["id"] == server_id)
    return out


def start() -> None:
    """Connect every enabled server. Called once at boot, off the event loop."""
    for s in configured():
        if s.get("enabled", True):
            hub.connect(s)


# ── The session hub ──────────────────────────────────────────────────────────
class _Hub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._sessions: dict[str, object] = {}
        self._stops: dict[str, asyncio.Event] = {}
        self._states: dict[str, dict] = {}
        self._registered: dict[str, list[str]] = {}

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                loop = asyncio.new_event_loop()
                t = threading.Thread(target=loop.run_forever, name="primnox2-mcp", daemon=True)
                t.start()
                self._loop, self._thread = loop, t
            return self._loop

    def state(self, server_id: str) -> dict:
        return dict(self._states.get(server_id) or {"status": "off", "error": None, "tools": []})

    def _set(self, server_id: str, **fields) -> None:
        cur = self._states.setdefault(server_id, {"status": "off", "error": None, "tools": []})
        cur.update(fields)

    def connect(self, config: dict) -> None:
        loop = self._ensure_loop()
        self._set(config["id"], status="connecting", error=None, tools=[])
        asyncio.run_coroutine_threadsafe(self._run(config), loop)

    def wait_settled(self, server_id: str, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and self.state(server_id)["status"] == "connecting":
            time.sleep(0.05)

    def disconnect(self, server_id: str) -> None:
        stop = self._stops.get(server_id)
        if stop is not None and self._loop is not None:
            self._loop.call_soon_threadsafe(stop.set)
        deadline = time.monotonic() + 5
        while server_id in self._sessions and time.monotonic() < deadline:
            time.sleep(0.05)
        self._unregister(server_id)
        self._states.pop(server_id, None)

    def _unregister(self, server_id: str) -> None:
        for name in self._registered.pop(server_id, []):
            unregister(name)

    async def _run(self, config: dict) -> None:
        from mcp import ClientSession, StdioServerParameters

        sid = config["id"]
        stop = asyncio.Event()
        self._stops[sid] = stop
        try:
            async with AsyncExitStack() as stack:
                if config.get("url"):
                    from mcp.client import streamable_http
                    opener = (getattr(streamable_http, "streamable_http_client", None)
                              or getattr(streamable_http, "streamablehttp_client"))
                    streams = await stack.enter_async_context(opener(config["url"]))
                else:
                    from mcp.client.stdio import get_default_environment, stdio_client
                    params = StdioServerParameters(
                        command=config["command"], args=list(config.get("args") or []),
                        env={**get_default_environment(), **(config.get("env") or {})})
                    streams = await stack.enter_async_context(stdio_client(params))
                read, write = streams[0], streams[1]
                session = await stack.enter_async_context(ClientSession(read, write))
                await asyncio.wait_for(session.initialize(), CONNECT_TIMEOUT_S)
                listed = await asyncio.wait_for(session.list_tools(), CONNECT_TIMEOUT_S)
                self._sessions[sid] = session
                names = self._register_tools(config, list(_attr(listed, "tools", default=[])))
                self._set(sid, status="connected", error=None, tools=names)
                log.info("MCP %s connected with %d tool(s)", config["name"], len(names))
                await stop.wait()
        except BaseException as exc:  # noqa: BLE001 - reported, never swallowed
            if isinstance(exc, asyncio.CancelledError):
                raise
            reason = _reason(exc, config)
            log.warning("MCP %s failed: %s", config["name"], reason)
            self._set(sid, status="error", error=reason, tools=[])
        finally:
            self._sessions.pop(sid, None)
            self._stops.pop(sid, None)
            self._unregister(sid)
            if self._states.get(sid, {}).get("status") == "connected":
                self._set(sid, status="off", tools=[])

    def _register_tools(self, config: dict, tools: list) -> list[str]:
        prefix = f"mcp_{_slug(config['name'], 20)}_"
        names = []
        for tool in tools:
            remote = _attr(tool, "name", default="")
            name = (prefix + _slug(remote, 64 - len(prefix)))[:64]
            schema = _attr(tool, "input_schema", "inputSchema", default={}) or {}
            required = set(schema.get("required") or [])
            params = {}
            for pname, meta in (schema.get("properties") or {}).items():
                meta = meta if isinstance(meta, dict) else {}
                ptype = meta.get("type")
                params[pname] = {
                    "type": ptype if isinstance(ptype, str) else "string",
                    "required": pname in required,
                    "description": str(meta.get("description") or meta.get("title") or "")[:300],
                }
            description = (_attr(tool, "description", default="") or remote).strip().splitlines()
            register(ToolSpec(
                name=name, group=ID, danger=MEDIUM, cancellable=True,
                description=f"[{config['name']}] " + " ".join(description)[:400],
                parameters=params,
                handler=self._handler(config["id"], config["name"], remote),
                risk_note=f"Runs on the MCP server “{config['name']}”, which Primnox did not write.",
            ))
            names.append(name)
        self._registered[config["id"]] = names
        return names

    def _handler(self, server_id: str, server_name: str, remote: str):
        def run(args: dict, ctx: ToolContext) -> dict:
            session = self._sessions.get(server_id)
            if session is None or self._loop is None:
                return {"status": "error", "summary": f"{server_name} is not connected",
                        "output": f"The MCP server {server_name!r} is not connected. "
                                  "It can be reconnected in Settings › Integrations."}
            future = asyncio.run_coroutine_threadsafe(session.call_tool(remote, args or {}), self._loop)
            deadline = time.monotonic() + CALL_TIMEOUT_S
            while True:
                try:
                    result = future.result(timeout=0.25)
                    break
                except TimeoutError:
                    if ctx.should_cancel() or time.monotonic() > deadline:
                        future.cancel()
                        why = "cancelled" if ctx.should_cancel() else f"no answer in {int(CALL_TIMEOUT_S)} s"
                        return {"status": "error", "summary": f"{server_name}: {why}",
                                "output": f"{server_name}'s {remote} gave {why}."}
                except Exception as exc:  # noqa: BLE001
                    return {"status": "error", "summary": f"{server_name}: {type(exc).__name__}",
                            "output": f"{server_name}'s {remote} failed: {exc}"}
            return _render(server_name, remote, result)
        return run


def _render(server_name: str, remote: str, result) -> dict:
    parts = []
    for c in _attr(result, "content", default=[]) or []:
        kind = _attr(c, "type", default="")
        if kind == "text":
            parts.append(_attr(c, "text", default=""))
        elif kind in ("image", "audio"):
            parts.append(f"[{kind} returned ({_attr(c, 'mime_type', 'mimeType', default='unknown type')}); "
                         "not shown]")
        elif kind == "resource":
            res = _attr(c, "resource")
            parts.append(_attr(res, "text", default="") or f"[resource {_attr(res, 'uri', default='')}]")
        elif kind == "resource_link":
            parts.append(f"[link: {_attr(c, 'uri', default='')}]")
    structured = _attr(result, "structured_content", "structuredContent")
    if not any(p.strip() for p in parts) and structured is not None:
        parts.append(json.dumps(structured, ensure_ascii=False, default=str))
    failed = bool(_attr(result, "is_error", "isError", default=False))
    text = "\n".join(p for p in parts if p) or ("(no output)" if not failed else "(failed with no message)")
    return {"status": "error" if failed else "success",
            "summary": f"{server_name}: {remote}{' failed' if failed else ''}",
            "output": cap(text)}


def _reason(exc: BaseException, config: dict) -> str:
    """One sentence for Settings, from whatever the transport raised. anyio
    wraps the real cause in an ExceptionGroup; the first leaf is the one."""
    while isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        exc = exc.exceptions[0]
    if isinstance(exc, FileNotFoundError):
        return f"Could not start {config.get('command')!r}: no such program. Is it installed and on PATH?"
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return f"The server did not answer within {int(CONNECT_TIMEOUT_S)} s."
    text = str(exc) or type(exc).__name__
    if "Connection closed" in text:
        return "The server exited before it finished starting. Run the command in a terminal to see why."
    return text[:300]


hub = _Hub()
