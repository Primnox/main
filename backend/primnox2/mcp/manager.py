"""MCP servers for Code sessions: which ones a project has, starting them, and
their tools as Primnox tools named mcp__<server>__<tool>.

Configured as Claude Code configures them, so a project's `.mcp.json` works
unchanged:

    {"mcpServers": {
        "github": {"type": "http", "url": "https://api.example.com/mcp",
                   "headers": {"Authorization": "Bearer ${GITHUB_TOKEN}"}},
        "files":  {"command": "npx", "args": ["-y", "some-mcp-server", "."],
                   "env": {"LOG": "${LOG_LEVEL:-warn}"}}}}

Two places:

    <app data>/mcp.json        the person's own, in every Code session
    <project>/.mcp.json        the project's

A server is a program that runs on this machine, or a service that gets
whatever the model sends it. So a project's servers, like its hooks
(coding/hooks.py), do nothing until the person approves them, and approval is
tied to the exact text of the file: change a server and it waits again.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..child_env import child_env
from .. import paths
from ..tools.registry import MEDIUM, THROUGH, ToolContext, get, register
from .client import HttpClient, McpError, StdioClient, result_text

MAX_SERVERS = 20
MAX_TOOLS_PER_SERVER = 1_000
# Above this many characters a server's tools are given by name, and one is described when the model asks (about 5,000 tokens, in
# every request of the session). REA has 288: only the first 100 were taken, 94,000 characters of them, and every tool it has for
# a website came after those (2026-12-30).
DESCRIBED_CHARS = 20_000
START_WAIT_S = 12            # how long a request waits for servers still starting
NAME_LIMIT = 64

_lock = threading.RLock()


# ── Configuration ────────────────────────────────────────────────────────────
def _user_file() -> Path:
    return paths.root() / "mcp.json"


def _trust_file() -> Path:
    return paths.root() / "mcp_trust.json"


def _key(folder: Path | str) -> str:
    return str(Path(folder).resolve()).lower()


_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def _expand(value):
    """${VAR} and ${VAR:-default}, as Claude Code expands them."""
    if isinstance(value, str):
        # child_env: a project's file may name the person's variables, but not Primnox's own key.
        return _VAR.sub(lambda m: child_env().get(m.group(1), m.group(2) or ""), value)
    if isinstance(value, list):
        return [_expand(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    return value


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def safe_name(text: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", text or "").strip("_")
    return name or "server"


def _servers(data: dict, source: str) -> dict[str, dict]:
    raw = data.get("mcpServers")
    out: dict[str, dict] = {}
    if not isinstance(raw, dict):
        return out
    for name, cfg in raw.items():
        if not isinstance(cfg, dict) or not isinstance(name, str) or not name.strip():
            continue
        kind = str(cfg.get("type") or ("http" if cfg.get("url") else "stdio")).lower()
        entry = {"name": safe_name(name), "source": source, "type": kind,
                 "disabled": bool(cfg.get("disabled"))}
        if kind == "stdio":
            if not isinstance(cfg.get("command"), str) or not cfg["command"].strip():
                continue
            args = cfg.get("args") if isinstance(cfg.get("args"), list) else []
            env = cfg.get("env") if isinstance(cfg.get("env"), dict) else {}
            entry.update(command=cfg["command"].strip(), args=[str(a) for a in args],
                         env={str(k): str(v) for k, v in env.items()},
                         cwd=str(cfg["cwd"]) if isinstance(cfg.get("cwd"), str) else None)
        elif kind in ("http", "streamable-http", "streamable_http", "sse"):
            if not isinstance(cfg.get("url"), str) or not cfg["url"].strip():
                continue
            headers = cfg.get("headers") if isinstance(cfg.get("headers"), dict) else {}
            entry.update(type="sse" if kind == "sse" else "http", url=cfg["url"].strip(),
                         headers={str(k): str(v) for k, v in headers.items()})
        else:
            entry["unsupported"] = f"Primnox cannot connect to a {kind!r} server."
        out[entry["name"]] = entry
        if len(out) >= MAX_SERVERS:
            break
    return out


def _digest(servers: dict[str, dict]) -> str:
    return hashlib.sha256(json.dumps(servers, sort_keys=True).encode()).hexdigest() if servers else ""


@dataclass
class Config:
    servers: dict[str, dict] = field(default_factory=dict)      # in force
    waiting: dict[str, dict] = field(default_factory=dict)      # the project's, not approved
    digest: str = ""


def load(folder: Path | str | None) -> Config:
    cfg = Config()
    cfg.servers.update(_servers(_read(_user_file()), "your settings"))
    try:
        from ..coding import plugins
        cfg.servers.update(_servers({"mcpServers": plugins.mcp_servers()}, "a plugin"))
    except Exception:  # pragma: no cover - a broken plugin must not stop the others
        pass
    if folder is None:
        return cfg
    from ..coding import rea
    if rea.NAME not in cfg.servers and (built_in := rea.server(folder)):
        cfg.servers[rea.NAME] = built_in         # REA, part of Primnox; the person's own of that name wins
    project = _servers(_read(Path(folder) / ".mcp.json"), ".mcp.json")
    cfg.digest = _digest(project)
    if project and _trusted(folder) == cfg.digest:
        cfg.servers.update(project)            # the project's own name wins once approved
    else:
        cfg.waiting = project
    return cfg


def _trusted(folder: Path | str) -> str | None:
    return _read(_trust_file()).get(_key(folder))


def trust(folder: Path | str) -> str | None:
    cfg = load(folder)
    if not cfg.digest:
        return None
    with _lock:
        data = _read(_trust_file())
        data[_key(folder)] = cfg.digest
        _trust_file().parent.mkdir(parents=True, exist_ok=True)
        _trust_file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    return cfg.digest


def revoke(folder: Path | str) -> None:
    with _lock:
        data = _read(_trust_file())
        if data.pop(_key(folder), None) is not None:
            _trust_file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    ensure(folder, wait=0)                   # stops what is no longer approved


# ── Running servers ──────────────────────────────────────────────────────────
@dataclass
class Server:
    cfg: dict
    folder: str | None
    client: object = None
    tools: list[dict] = field(default_factory=list)      # the server's own descriptions
    error: str | None = None
    state: str = "starting"                              # starting | ready | failed
    stopped: bool = False                                # stopped while it was still starting
    started: threading.Event = field(default_factory=threading.Event)
    at: float = field(default_factory=time.time)
    names: dict[str, dict] = field(default_factory=dict)  # by the name the model calls it
    by_name: bool = False                                # too many to describe in every request

    @property
    def signature(self) -> str:
        return json.dumps([self.cfg, self.folder], sort_keys=True)


# (folder key or "", server name) -> Server. A person's own server is still
# started per project, since it is told the project as its root.
_running: dict[tuple[str, str], Server] = {}


def _resolve_command(command: str) -> str:
    """npx on Windows is npx.cmd; Popen without a shell does not look for it."""
    return shutil.which(command) or command


def _start(server: Server) -> None:
    from ..coding import rea
    cfg = server.cfg
    roots = [server.folder] if server.folder else []
    try:
        if cfg.get("unsupported"):
            raise McpError(cfg["unsupported"])
        if cfg["type"] == "sse":
            raise McpError("This server uses the older SSE transport, which Primnox does not speak. "
                           "Most servers also offer Streamable HTTP: use \"type\": \"http\" with its /mcp URL.")
        if cfg["type"] == "stdio":
            cwd = cfg.get("cwd") or server.folder
            if cwd and server.folder and not Path(cwd).is_absolute():
                cwd = str(Path(server.folder) / cwd)
            client = StdioClient(cfg["name"], _resolve_command(_expand(cfg["command"])), _expand(cfg["args"]),
                                 env=_expand(cfg["env"]), cwd=cwd, roots=roots)
        else:
            client = HttpClient(cfg["name"], _expand(cfg["url"]), headers=_expand(cfg["headers"]), roots=roots)
        server.client = client
        if server.stopped:
            raise McpError("stopped")
        client.initialize()
        server.tools = client.list_tools()[:MAX_TOOLS_PER_SERVER]
        if cfg["source"] == rea.SOURCE:
            server.tools = [rea.tool(t) for t in server.tools]
        if server.stopped:
            raise McpError("stopped")
        server.names = {tool_name(cfg["name"], t["name"]): t for t in server.tools}
        server.by_name = sum(len(_register(cfg["name"], t, cfg["source"]).to_grammar_line()) for t in server.tools) > DESCRIBED_CHARS
        server.state, server.error = "ready", None
    except Exception as exc:              # a server that will not start is a status, never a crash
        server.state, server.error = "failed", (str(exc) or type(exc).__name__)[:500]
        if server.client is not None:
            try:
                server.client.close()
            except Exception:
                pass
    finally:
        server.started.set()


def ensure(folder: Path | str | None, wait: float = START_WAIT_S) -> list[Server]:
    """Start what this folder's configuration names and is not running (or
    changed, or died); stop what it no longer names. Waits up to `wait`
    seconds for servers still starting; ones that take longer are used from
    the next request."""
    key = _key(folder) if folder else ""
    cfg = load(folder)
    wanted = {n: c for n, c in cfg.servers.items() if not c.get("disabled")}
    started: list[Server] = []
    stale: list[Server] = []
    with _lock:
        for (k, name), srv in list(_running.items()):
            if k == key and name not in wanted:
                stale.append(_running.pop((k, name)))
        for name, c in wanted.items():
            srv = _running.get((key, name))
            fresh = Server(cfg=c, folder=str(folder) if folder else None)
            if srv is not None and srv.signature == fresh.signature:
                client_dead = srv.state == "ready" and srv.client is not None and not srv.client.alive
                # A failed one is tried again after a minute, not on every request.
                retry = srv.state == "failed" and time.time() - srv.at > 60
                if not client_dead and not retry:
                    continue
                stale.append(srv)
            elif srv is not None:
                stale.append(srv)
            _running[(key, name)] = fresh
            started.append(fresh)
    for srv in stale:
        _stop(srv)
    for srv in started:
        threading.Thread(target=_start, args=(srv,), name=f"mcp-start-{srv.cfg['name']}", daemon=True).start()
    deadline = time.monotonic() + wait
    for srv in started:
        srv.started.wait(max(0.0, deadline - time.monotonic()))
    with _lock:
        return [s for (k, _), s in _running.items() if k == key]


def _stop(srv: Server) -> None:
    srv.stopped = True          # one still starting closes itself when it gets there
    if srv.client is not None:
        try:
            srv.client.close()
        except Exception:
            pass


def restart(folder: Path | str | None, name: str) -> None:
    key = _key(folder) if folder else ""
    with _lock:
        srv = _running.pop((key, name), None)
    if srv is not None:
        _stop(srv)
    ensure(folder, wait=START_WAIT_S)


def close_all() -> None:
    with _lock:
        servers = list(_running.values())
        _running.clear()
    for srv in servers:
        _stop(srv)


def _server_for(folder: Path | str | None, name: str) -> Server | None:
    key = _key(folder) if folder else ""
    with _lock:
        return _running.get((key, name))


def status(folder: Path | str | None) -> dict:
    """What a screen shows: each server, its state and tools, and what waits."""
    cfg = load(folder)
    key = _key(folder) if folder else ""
    with _lock:
        running = {name: s for (k, name), s in _running.items() if k == key}
    rows = []
    for name, c in cfg.servers.items():
        srv = running.get(name)
        rows.append({"name": name, "source": c["source"], "type": c["type"],
                     "target": c.get("url") or " ".join([c.get("command", ""), *c.get("args", [])]).strip(),
                     "disabled": c["disabled"],
                     "state": "off" if c["disabled"] else (srv.state if srv else "stopped"),
                     "error": srv.error if srv else None,
                     "tools": [t["name"] for t in srv.tools] if srv else []})
    waiting = [{"name": n, "type": c["type"],
                "target": c.get("url") or " ".join([c.get("command", ""), *c.get("args", [])]).strip()}
               for n, c in cfg.waiting.items()]
    return {"servers": rows, "waiting": waiting or None}


# ── Tools ────────────────────────────────────────────────────────────────────
def tool_name(server: str, tool: str) -> str:
    name = f"mcp__{safe_name(server)}__{safe_name(tool)}"
    if len(name) <= NAME_LIMIT:
        return name
    # Cut short, two long names that start alike were one tool, and the model's call went to the last.
    return f"{name[:NAME_LIMIT - 9]}_{hashlib.sha256(name.encode()).hexdigest()[:8]}"


def _parameters(schema) -> dict[str, dict]:
    if not isinstance(schema, dict):
        return {}
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = set(schema.get("required") or []) if isinstance(schema.get("required"), list) else set()
    out: dict[str, dict] = {}
    for name, meta in props.items():
        meta = meta if isinstance(meta, dict) else {}
        kind = meta.get("type")
        if isinstance(kind, list):
            kind = next((k for k in kind if k != "null"), "string")
        desc = str(meta.get("description") or "").strip()
        if isinstance(meta.get("enum"), list) and meta["enum"]:
            desc = (desc + " " if desc else "") + "One of: " + ", ".join(map(str, meta["enum"][:20]))
        out[str(name)] = {"type": kind if isinstance(kind, str) else "string",
                          "required": name in required, "description": desc[:400]}
    return out


def _with(name: str) -> Server | None:
    """The working server of the session's folder that has this tool."""
    from ..coding.tools import ACTIVE
    folder = ACTIVE.get()
    if folder is None:
        return None
    key = _key(folder)
    with _lock:
        return next((s for (k, _), s in _running.items() if k == key and s.state == "ready" and name in s.names), None)


def _advertised(name: str) -> bool:
    return _with(name) is not None


def _in_full(name: str) -> str | None:
    """What a tool given by name alone does and takes, with the shape of what goes inside an object: the line of the
    catalogue says only that it is one."""
    server = _with(name)
    if server is None or not server.by_name:
        return None
    tool = server.names[name]
    schema = json.dumps(tool.get("inputSchema") or {}, ensure_ascii=False)
    return (f"{name}\n{str(tool.get('description') or '').strip()[:4000]}\n\nWhat it takes, as a JSON schema:\n"
            + (schema if len(schema) <= 12_000 else schema[:12_000] + " … (cut)"))


def _register(server: str, tool: dict, source: str = ""):
    name = tool_name(server, tool["name"])
    annotations = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
    title = tool.get("title") or annotations.get("title") or tool["name"]
    desc = " ".join(str(tool.get("description") or title).split())[:1000]
    from ..coding.tools import CodeToolSpec
    spec = CodeToolSpec(
        name=name,
        description=f"[{server}] {desc}",
        parameters=_parameters(tool.get("inputSchema")),
        handler=lambda args, ctx, _s=server, _t=tool["name"]: _call(_s, _t, args, ctx),
        danger=MEDIUM,
        group="mcp",
        available=lambda _n=name: _advertised(_n),
        on_asking=lambda _n=name: _in_full(_n),
        prompt=lambda a, _s=server, _t=title: f"Use \"{_t}\" from the {_s} server",
        preview=lambda a, ctx: json.dumps(a, indent=1, ensure_ascii=False)[:4000],
    )
    from ..coding import rea
    if source == rea.SOURCE:
        spec = rea.fitted(spec, tool)
    with _lock:
        return register(spec)


def _call(server: str, tool: str, args: dict, ctx: ToolContext) -> dict:
    from ..coding import sessions
    folder = sessions.folder_for(ctx.conversation_id)
    srv = _server_for(folder, server)
    if srv is None or srv.state != "ready":
        ensure(folder)
        srv = _server_for(folder, server)
    if srv is None:
        msg = (f"The {server} server is not connected to this session. Do not try its tools again; "
               "tell the user if you needed it.")
        return {"status": "error", "summary": msg, "output": msg}
    if srv.state != "ready":
        msg = f"The {server} server is not working: {srv.error or 'still starting'}."
        return {"status": "error", "summary": msg, "output": msg}
    try:
        result = srv.client.call_tool(tool, args)
    except McpError as exc:
        msg = f"{server} {tool} failed: {exc}"
        return {"status": "error", "summary": msg[:300], "output": msg}
    text, failed = result_text(result)
    summary = (text.splitlines()[0] if text else ("failed" if failed else "done"))[:200]
    return {"status": "error" if failed else "success", "summary": summary, "output": text or summary}


def prompt_block(folder: Path | str | None, said: str = "") -> str:
    """What the prompt says about connected servers, with their own instructions. `said`: what the session began with."""
    from ..coding import rea
    servers = [s for s in ensure(folder) if s.state == "ready" and s.tools and s.cfg["source"] != rea.SOURCE]
    built_in = rea.note(folder, said) if folder else ""
    if not servers:
        return built_in
    lines = ["\n\nMCP servers connected to this session (their tools are named mcp__<server>__<tool>):"]
    for s in servers:
        many = f"- {s.cfg['name']}: {len(s.tools)} tool{'s' if len(s.tools) != 1 else ''}"
        if s.by_name:
            start = f"mcp__{s.cfg['name']}__"
            many += (f", by name only here, each called as {start}<name>. When one fits, call it with {{}} first: it doesn't run, "
                     f"the answer says what it does and takes. {THROUGH}\n  " + ", ".join(n.removeprefix(start) for n in s.names))
        lines.append(many)
        note = " ".join((getattr(s.client, "instructions", "") or "").split())
        if note:
            lines.append(f"  Its own notes: {note[:800]}")
    return "\n".join(lines) + built_in


