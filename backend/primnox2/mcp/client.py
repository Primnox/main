"""A small Model Context Protocol client: JSON-RPC 2.0 over a child process's
stdio, or over Streamable HTTP (one POST per message, answered with JSON or an
SSE stream).

Written here rather than taken from the `mcp` SDK because what Primnox needs
is three calls (initialize, tools/list, tools/call), synchronously, from the
worker thread that runs a tool, and the SDK is asyncio throughout and a
sizeable dependency for the packaged app.
"""
from __future__ import annotations

import codecs
import collections
import io
import json
import logging
import os
import subprocess
import threading
import time
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.mcp")

PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "primnox", "version": "2"}
START_TIMEOUT_S = 30
CALL_TIMEOUT_S = 120
# The most taken in for one answer. The model reads 20,000 characters of it; a server that never stopped
# sending took all the memory it was let have (2026-12-22).
MAX_ANSWER_BYTES = 16 * 1024 * 1024


class McpError(RuntimeError):
    code: "int | None" = None           # the JSON-RPC code, when the other side sent an error


class _SessionGone(McpError):
    """The server no longer knows our session: it was restarted, or let it lapse."""


class _Base:
    def __init__(self, name: str) -> None:
        self.name = name
        self.server_info: dict = {}
        self.instructions: str = ""
        self._next = 0
        self._id_lock = threading.Lock()

    def _id(self) -> int:
        with self._id_lock:
            self._next += 1
            return self._next

    # Overridden: send one request, return its result or raise McpError.
    def request(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT_S) -> dict:
        raise NotImplementedError

    def notify(self, method: str, params: dict | None = None) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass

    @property
    def alive(self) -> bool:
        return True

    # The protocol.
    def initialize(self, timeout: float | None = None) -> None:
        # Read at call time: a default bound at import ignores a changed setting.
        timeout = START_TIMEOUT_S if timeout is None else timeout
        result = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"roots": {"listChanged": False}},
            "clientInfo": CLIENT_INFO,
        }, timeout=timeout)
        self.server_info = result.get("serverInfo") or {}
        self.instructions = str(result.get("instructions") or "")
        self.notify("notifications/initialized")

    def list_tools(self, timeout: float | None = None) -> list[dict]:
        timeout = START_TIMEOUT_S if timeout is None else timeout
        tools: list[dict] = []
        cursor = None
        for _ in range(50):                       # a server that pages forever is cut off
            result = self.request("tools/list", {"cursor": cursor} if cursor else {}, timeout=timeout)
            tools += [t for t in result.get("tools") or [] if isinstance(t, dict) and t.get("name")]
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name: str, arguments: dict, timeout: float | None = None) -> dict:
        return self.request("tools/call", {"name": name, "arguments": arguments or {}},
                            timeout=CALL_TIMEOUT_S if timeout is None else timeout)


def _answer_server_request(msg: dict, roots: list[str]) -> dict:
    """What the client says to a request the server makes of it."""
    method = msg.get("method")
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg["id"], "result": {}}
    if method == "roots/list":
        return {"jsonrpc": "2.0", "id": msg["id"],
                "result": {"roots": [{"uri": Path(r).as_uri(), "name": Path(r).name} for r in roots]}}
    return {"jsonrpc": "2.0", "id": msg["id"],
            "error": {"code": -32601, "message": f"Primnox does not support {method}"}}


def _rpc_error(msg: dict) -> McpError:
    err = msg.get("error")
    said = McpError(str((err.get("message") if isinstance(err, dict) else None) or err or "error"))
    said.code = err.get("code") if isinstance(err, dict) and isinstance(err.get("code"), int) else None
    return said


def _result(name: str, msg: dict) -> dict:
    """What the server answered, or what it said went wrong. It is somebody else's program: an answer
    of the wrong shape is its mistake to be told of, not a crash of ours."""
    if "error" in msg:
        raise _rpc_error(msg)
    result = msg.get("result")
    if result is not None and not isinstance(result, dict):
        raise McpError(f"{name} sent an answer that is not in the protocol's form")
    return result or {}


class StdioClient(_Base):
    """A server started as a child process, one JSON message per line."""

    def __init__(self, name: str, command: str, args: list[str], *, env: dict | None = None,
                 cwd: str | None = None, roots: list[str] | None = None) -> None:
        super().__init__(name)
        self.roots = roots or []
        self._pending: dict[int, dict] = {}
        self._waiting: set[int] = set()
        self._cond = threading.Condition()
        self.stderr_tail: collections.deque[str] = collections.deque(maxlen=40)
        kw = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
              if os.name == "nt" else {"start_new_session": True})
        try:
            self.proc = subprocess.Popen(
                [command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                cwd=cwd, env=child_env(**(env or {})), bufsize=0, **kw)
        except OSError as exc:
            raise McpError(f"could not start {command}: {exc}") from exc
        self._write_lock = threading.Lock()
        self._answers = threading.Thread(target=self._read_out, name=f"mcp-{name}-out", daemon=True)
        self._answers.start()
        self._errors = threading.Thread(target=self._read_err, name=f"mcp-{name}-err", daemon=True)
        self._errors.start()

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def _send(self, msg: dict) -> None:
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode("utf-8")
        with self._write_lock:
            try:
                self.proc.stdin.write(data)
                self.proc.stdin.flush()
            except (OSError, ValueError) as exc:
                raise McpError(f"{self.name} has stopped ({self._why()})") from exc

    def _why(self) -> str:
        # Its last words may still be on their way: the end of its output is seen first when the
        # machine is busy, and "has stopped (exit 3)" said nothing of the config it couldn't find.
        try:
            self.proc.wait(timeout=0.5)
            self._errors.join(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass                    # it still runs, and only doesn't answer
        last = [l for l in self.stderr_tail if l.strip()]
        code = self.proc.poll()
        return (f"exit {code}" if code is not None else "not answering") + (f": {last[-1][:300]}" if last else "")

    def _read_out(self) -> None:
        # The pipe itself has no buffer, and reading a line of it was a call to the system for each byte.
        out = io.BufferedReader(self.proc.stdout)
        for raw in iter(lambda: out.readline(MAX_ANSWER_BYTES), b""):
            if len(raw) >= MAX_ANSWER_BYTES:
                self.stderr_tail.append(f"it sent more than {MAX_ANSWER_BYTES // (1024 * 1024)} MB in one message")
                self.proc.kill()
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except (ValueError, RecursionError):      # or this thread ends, and every later answer is lost
                self.stderr_tail.append(line)         # a server that logs to stdout
                continue
            if not isinstance(msg, dict):
                continue
            if "method" in msg:
                self._asked(msg) if "id" in msg else self._told(msg)
                continue
            if "id" in msg and ("result" in msg or "error" in msg):
                with self._cond:
                    # One that comes after we stopped waiting, or that nobody asked for, isn't kept.
                    if isinstance(msg["id"], int) and msg["id"] in self._waiting:
                        self._pending[msg["id"]] = msg
                        self._cond.notify_all()
        with self._cond:
            self._cond.notify_all()

    # Called on the reading thread, so neither may wait for anything. coding/acp.py has its own.
    def _asked(self, msg: dict) -> None:
        """The server asks us something."""
        try:
            self._send(_answer_server_request(msg, self.roots))
        except McpError:
            pass

    def _told(self, msg: dict) -> None:
        """The server tells us something: nothing here needs it."""

    def _read_err(self) -> None:
        for raw in iter(self.proc.stderr.readline, b""):
            self.stderr_tail.append(raw.decode("utf-8", errors="replace").rstrip())

    def request(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT_S) -> dict:
        rid = self._id()
        with self._cond:
            self._waiting.add(rid)
        try:
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            deadline = time.monotonic() + timeout
            gone = None
            with self._cond:
                while rid not in self._pending:
                    left = deadline - time.monotonic()
                    if not self.alive:
                        # It may have answered and gone, with the answer not read yet. A moment only: a program
                        # it left behind can hold its output open for good.
                        gone = gone or time.monotonic()
                        if self._answers.is_alive() and time.monotonic() - gone < 1.0:
                            self._cond.wait(0.05)
                            continue
                        raise McpError(f"{self.name} has stopped ({self._why()})")
                    if left <= 0:
                        self._cancel(rid)
                        raise McpError(f"{self.name} did not answer {method} within {int(timeout)}s")
                    self._cond.wait(min(left, 0.5))
                msg = self._pending.pop(rid)
        finally:
            with self._cond:
                self._waiting.discard(rid)
                self._pending.pop(rid, None)
        return _result(self.name, msg)

    def _cancel(self, rid: int) -> None:
        try:
            self.notify("notifications/cancelled", {"requestId": rid, "reason": "timed out"})
        except McpError:
            pass

    def notify(self, method: str, params: dict | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def close(self) -> None:
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.proc.pid)],
                                   capture_output=True, timeout=10,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                else:
                    import signal
                    os.killpg(self.proc.pid, signal.SIGKILL)
            except (OSError, subprocess.SubprocessError):
                pass
            self.proc.kill()


class HttpClient(_Base):
    """A server at a URL (Streamable HTTP)."""

    def __init__(self, name: str, url: str, *, headers: dict | None = None,
                 roots: list[str] | None = None) -> None:
        super().__init__(name)
        import httpx
        self.url = url
        self.roots = roots or []
        self.session_id: str | None = None
        self._http = httpx.Client(headers=headers or {}, timeout=httpx.Timeout(CALL_TIMEOUT_S, connect=15),
                                  follow_redirects=True, event_hooks={"request": [self._keep_keys_home]})
        self._home = self._http.build_request("GET", url).url if url else None
        self._configured = {h.lower() for h in (headers or {})} | {"authorization", "cookie", "mcp-session-id"}

    def _keep_keys_home(self, request) -> None:
        """Run for each request, those a redirect makes included. httpx drops only Authorization when
        a redirect leaves the host, and the headers set for a server are how it is given any other
        kind of key (X-API-Key): one was sent on to wherever the server pointed. The same rule as
        the models' (models/gateway.py `_KeySafeRedirect`), for every header of the person's, since
        nothing says which of them is the secret."""
        home, there = self._home, request.url
        if home is None or (home.host == there.host and not (home.scheme == "https" and there.scheme != "https")):
            return
        for name in self._configured & {h.lower() for h in request.headers}:
            del request.headers[name]
        log.warning("MCP server %s redirected to another host; the keys set for it were not sent there", self.name)

    def _headers(self) -> dict:
        h = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
             "MCP-Protocol-Version": PROTOCOL_VERSION}
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return h

    def _post(self, msg: dict, timeout: float) -> list[dict]:
        import httpx
        deadline = time.monotonic() + timeout
        had_session = bool(self.session_id)
        try:
            with self._http.stream("POST", self.url, json=msg, headers=self._headers(),
                                   timeout=httpx.Timeout(timeout, connect=15)) as resp:
                sid = resp.headers.get("mcp-session-id")
                if sid:
                    self.session_id = sid
                if resp.status_code == 202:
                    return []
                if resp.status_code >= 400:
                    if resp.status_code == 404 and had_session:
                        raise _SessionGone(f"{self.name} no longer knows this session")
                    body = b"".join(self._pieces(resp, deadline)).decode("utf-8", errors="replace")[:300]
                    hint = " (it may need a key in its headers)" if resp.status_code in (401, 403) else ""
                    raise McpError(f"{self.name} answered HTTP {resp.status_code}{hint}: {body}")
                kind = resp.headers.get("content-type", "")
                if "text/event-stream" in kind:
                    return list(self._events(resp, msg.get("id"), deadline))
                text = b"".join(self._pieces(resp, deadline)).decode("utf-8", errors="replace")
        except httpx.HTTPError as exc:
            raise McpError(f"could not reach {self.name}: {exc}") from exc
        if not text.strip():
            return []
        try:
            data = json.loads(text)
        except (ValueError, RecursionError) as exc:
            raise McpError(f"{self.name} sent something that is not JSON") from exc
        return [m for m in (data if isinstance(data, list) else [data]) if isinstance(m, dict)]

    def _pieces(self, resp, deadline: float):
        """The answer as it arrives, until the time or the room for it is gone. httpx's own timeout is for
        each piece, so a server that kept saying it was still there was waited for without end."""
        size = 0
        for piece in resp.iter_bytes():
            size += len(piece)
            if size > MAX_ANSWER_BYTES:
                raise McpError(f"{self.name} sent more than {MAX_ANSWER_BYTES // (1024 * 1024)} MB in one answer")
            if time.monotonic() > deadline:
                raise McpError(f"{self.name} did not finish its answer in time")
            yield piece

    def _lines(self, resp, deadline: float):
        decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        start: list[str] = []
        for piece in self._pieces(resp, deadline):
            first, *more = decode(piece).split("\n")
            start.append(first)
            if more:
                yield "".join(start).rstrip("\r")
                yield from (line.rstrip("\r") for line in more[:-1])
                start = [more[-1]]

    def _events(self, resp, want_id, deadline: float):
        data: list[str] = []
        for line in self._lines(resp, deadline):
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
            elif line == "" and data:
                try:
                    msg = json.loads("\n".join(data))
                except (ValueError, RecursionError):
                    msg = None
                data = []
                if isinstance(msg, dict):
                    if "method" in msg and "id" in msg:
                        try:
                            self._post(_answer_server_request(msg, self.roots), 15)
                        except McpError:
                            pass
                        continue
                    yield msg
                    if want_id is not None and msg.get("id") == want_id:
                        return

    def request(self, method: str, params: dict | None = None, timeout: float = CALL_TIMEOUT_S) -> dict:
        rid = self._id()
        asked = {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
        try:
            answers = self._post(asked, timeout)
        except _SessionGone:
            # The protocol's own way back (a 404 for a session means start another). Without it a server
            # that was restarted stayed broken here until Primnox was too.
            self.session_id = None
            self.initialize()
            answers = self._post(asked, timeout)
        for msg in answers:
            if msg.get("id") == rid:
                return _result(self.name, msg)
        raise McpError(f"{self.name} sent no answer to {method}")

    def notify(self, method: str, params: dict | None = None) -> None:
        self._post({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}, 15)

    def close(self) -> None:
        if self.session_id:
            try:
                self._http.delete(self.url, headers=self._headers(), timeout=5)
            except Exception:
                pass
        self._http.close()


# 40,000: a server that keeps its answers to what an agent can read sends 32 KB and says how to get the next page. Cut at
# 20,000, that page was broken off in the middle and the words about the next one were gone (REA, 2026-12-30).
def result_text(result: dict, limit: int = 40_000) -> tuple[str, bool]:
    """(what the model reads, whether the server said it failed)."""
    parts: list[str] = []
    content = result.get("content") or []
    for item in [{"type": "text", "text": content}] if isinstance(content, str) else content if isinstance(content, list) else []:
        if not isinstance(item, dict):
            continue
        kind = item.get("type")
        if kind == "text":
            parts.append(str(item.get("text") or ""))
        elif kind == "image":
            parts.append(f"[an image, {item.get('mimeType') or 'unknown type'}]")
        elif kind == "audio":
            parts.append(f"[audio, {item.get('mimeType') or 'unknown type'}]")
        elif kind == "resource_link":
            parts.append(f"[link: {item.get('name') or ''} {item.get('uri') or ''}]".strip())
        elif kind == "resource":
            res = item.get("resource") or {}
            parts.append(str(res.get("text") or f"[resource {res.get('uri') or ''}]"))
    if not parts and result.get("structuredContent") is not None:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False)[:limit])
    text = "\n".join(p for p in parts if p).strip()
    if len(text) > limit:
        text = text[:limit] + f"\n… (cut: {len(text) - limit} more characters)"
    return text, bool(result.get("isError"))
