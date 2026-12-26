"""OpenAI-compatible bridge to the local Claude Code CLI.

Lets Primnox use the Claude account logged into `claude` on this machine as a
model provider. Each chat turn runs one headless `claude -p` call, so replies
are slower than a resident model.

Tool calling is emulated: the CLI has no way to take caller-defined tools, so
the request's `tools` are described in the system prompt, Claude answers with
<tool_call> blocks, and those are returned as standard OpenAI `tool_calls`.
Claude Code's own built-in tools stay disabled; Primnox runs the tools.

Primnox starts it (settings/cli_connections.py `ensure_bridge`), as this script or, in the
installed app, as the app itself with --bridge (pyinstaller_entry.py), and it goes when that
Primnox does. By hand: backend/venv/Scripts/python.exe backend/claude_code_bridge.py

WHO MAY ASK. It answers with the person's own subscription, so not everybody. A web page is
always refused, and so is a name that only resolves to this PC; and one that Primnox started
answers only who has the key it was given. Started by hand it has none and asks for none.
"""

import asyncio
import contextlib
import hmac
import json
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path

import sys

import uvicorn
sys.path.insert(0, str(Path(__file__).resolve().parent))

from primnox2 import logs  # noqa: E402
from primnox2.settings import cli_connections as clis  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse  # noqa: E402
from starlette.datastructures import Headers  # noqa: E402

PORT = int(os.getenv("CLAUDE_BRIDGE_PORT", "4119"))
# Just under the gateway's 600 s for this provider (providers.json reply_timeout_s),
# so a reply that is too slow ends here with a clear error, not as a gateway timeout.
TIMEOUT_S = float(os.getenv("CLAUDE_BRIDGE_TIMEOUT", "570"))
MODELS = ["opus", "sonnet", "haiku"]

log = logging.getLogger("claude_bridge")
logging.basicConfig(level=logging.INFO, format="[bridge] %(message)s")

# The CLI picks up a parent Claude Code session's routing (ANTHROPIC_BASE_URL,
# CLAUDE_CODE_*), which points it at that session instead of the user's own
# login. Strip it so the bridge always uses ~/.claude credentials.
_STRIP_PREFIXES = ("CLAUDE", "ANTHROPIC")

TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
# Claude's own function-call markup. Asked for an image (2026-11-22) it
# answered with <invoke name="run_python"><parameter name="code">…, which the
# bridge did not parse, so a 4,000-character drawing script reached the user
# as the reply and nothing ran. Hermes's text-call parser makes the same
# point: parse every form the model actually emits, not only the taught one.
INVOKE_RE = re.compile(r'<(?:\w+:)?invoke\s+name="([^"]+)"\s*>(.*?)</(?:\w+:)?invoke>', re.DOTALL)
PARAM_RE = re.compile(r'<(?:\w+:)?parameter\s+name="([^"]+)"\s*>(.*?)</(?:\w+:)?parameter>', re.DOTALL)
_FENCED_RE = re.compile(r"^```[\w+-]*\n(.*?)\n?```$", re.DOTALL)
_ORPHAN_TAG_RE = re.compile(
    r"</?tool_call>[ \t]*|</?(?:\w+:)?function_calls>[ \t]*|</?(?:\w+:)?invoke(?:\s+name=\"[^\"]*\")?\s*>[ \t]*"
    r"|</?(?:\w+:)?parameter(?:\s+name=\"[^\"]*\")?\s*>")


def _param_value(raw: str):
    """A <parameter> body: code loses a wrapping fence, JSON-looking values
    (objects, arrays, numbers, booleans) become JSON, the rest stays text."""
    text = raw.strip("\n")
    fenced = _FENCED_RE.match(text.strip())
    if fenced:
        return fenced.group(1)
    bare = text.strip()
    if bare[:1] in "[{" or bare in ("true", "false", "null") or re.fullmatch(r"-?\d+(?:\.\d+)?", bare):
        try:
            return json.loads(bare)
        except json.JSONDecodeError:
            pass
    return text

TOOL_INSTRUCTIONS = """\
# Tools
You can call the tools below. They are run by the application, not by you.
To call one or more tools, reply with ONLY tool_call blocks, one per call, and
no other text:

<tool_call>{{"name": "tool_name", "arguments": {{"arg": "value"}}}}</tool_call>

`arguments` must be a JSON object that matches the tool's parameters. After you
call a tool, its result comes back in the next message; then either call more
tools or reply to the user in plain text. If no tool is needed, reply in plain
text with no tool_call blocks. Never invent tool results.

Available tools:
{tools}"""


def _cli() -> str:
    found = shutil.which("claude")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    if local.exists():
        return str(local)
    raise RuntimeError("Claude Code CLI not found; install it and run `claude auth login`")


def _env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(_STRIP_PREFIXES)}


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def _tools_block(tools: list[dict]) -> str:
    specs = []
    for t in tools:
        fn = t.get("function", t)
        specs.append(json.dumps({
            "name": fn.get("name"),
            "description": fn.get("description", ""),
            "parameters": fn.get("parameters", {}),
        }, ensure_ascii=False))
    return TOOL_INSTRUCTIONS.format(tools="\n".join(specs))


def _render(m: dict) -> str:
    role = m.get("role")
    if role == "tool":
        name = m.get("name") or m.get("tool_call_id") or "tool"
        return f"Tool result ({name}):\n{_text(m.get('content'))}"
    if role == "assistant":
        parts = [_text(m.get("content"))] if _text(m.get("content")) else []
        for call in m.get("tool_calls") or []:
            fn = call.get("function", {})
            args = fn.get("arguments") or "{}"
            try:
                args = json.loads(args) if isinstance(args, str) else args
            except json.JSONDecodeError:
                pass
            parts.append("<tool_call>" + json.dumps({"name": fn.get("name"), "arguments": args},
                                                    ensure_ascii=False) + "</tool_call>")
        return "Assistant: " + "\n".join(parts)
    return f"User: {_text(m.get('content'))}"


def _split(messages: list[dict], tools: list[dict]) -> tuple[str, str]:
    system = "\n\n".join(_text(m.get("content")) for m in messages if m.get("role") == "system")
    if tools:
        system = (system + "\n\n" if system else "") + _tools_block(tools)
    turns = [m for m in messages if m.get("role") != "system"]
    if len(turns) == 1 and turns[0].get("role") == "user":
        return system, _text(turns[0].get("content"))
    body = "\n\n".join(_render(m) for m in turns)
    prompt = ("Continue this conversation. Reply only as the assistant's next message.\n\n"
              + body + "\n\nAssistant:")
    return system, prompt


def _parse_calls(text: str) -> tuple[str, list[dict]]:
    calls = []
    for raw in TOOL_CALL_RE.findall(text):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or not obj.get("name"):
            continue
        args = obj.get("arguments", {})
        calls.append({
            "id": f"call_{uuid.uuid4().hex[:24]}",
            "type": "function",
            "function": {"name": obj["name"],
                         "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)},
        })
    invoked = False
    for name, body in INVOKE_RE.findall(text):
        args = {k: _param_value(v) for k, v in PARAM_RE.findall(body)}
        calls.append({
            "id": f"call_{uuid.uuid4().hex[:24]}",
            "type": "function",
            "function": {"name": name.strip(), "arguments": json.dumps(args, ensure_ascii=False)},
        })
        invoked = True
    if not calls and ("<tool_call" in text or "invoke name=" in text):
        # Markup came back and none of it parsed. Primnox then withholds the
        # markup and fails the turn as "an unfinished tool call", so how the reply
        # was built is the only evidence of why. Its words are left out: until
        # 2026-12-26 the whole reply went into a file in the temp folder, for good,
        # an incognito one too.
        log.warning("tool markup in a %d-char reply did not parse: %s … %s", len(text),
                    logs.markup_only(text[:200]), logs.markup_only(text[-120:]))
    rest = TOOL_CALL_RE.sub("", text) if calls else text
    if invoked:
        rest = INVOKE_RE.sub("", rest)
    # Orphan tags go whether or not anything parsed: a reply that is only a
    # stray `</tool_call>` must not reach the user as the answer.
    rest = _ORPHAN_TAG_RE.sub("", rest).strip()
    return rest, calls


def _fail(status: int, detail: str):
    # Primnox falls back to another model on a 5xx without saying why, so the
    # reason has to be visible here.
    log.error("claude call failed (%s): %s", status, detail)
    raise HTTPException(status, detail)


# ── Antigravity, started before it is needed ────────────────────────────────
# Measured 2026-12-18 (agy 1.6.0, "Reply with the single word OK."): a reply
# took 9-13 s, and 6-7 s of it went before agy read a word of the prompt: its
# "init" event came at 6.1-6.8 s whatever the prompt's size. A process started
# ahead and handed the prompt later answered in 2.4-2.9 s (first text, then
# done); one left waiting 90 s, in 4.3 s. A 30K-character prompt cost nothing
# extra, and --effort low, --no-server and the shared server did not help
# (--server is refused in print mode). So one agy process is kept started and
# waiting: a reply takes it and starts the next, which also makes every tool
# step after the first warm, since each step is a reply of its own.
WARM_ON = os.getenv("PRIMNOX_AGY_WARM", "1") != "0"
# Replaced after this long unused, so a sign-in that lapsed while it waited is
# not what a reply meets.
WARM_MAX_AGE_S = float(os.getenv("PRIMNOX_AGY_WARM_MAX_AGE", "900"))
WARM_TEND_S = 60.0
# Unused this long (another model chosen, say), nothing is kept waiting any more.
WARM_IDLE_S = float(os.getenv("PRIMNOX_AGY_WARM_IDLE", "7200"))


class _WarmAgy:
    """At most one agy process, started with a reply's exact command and waiting
    on stdin for the next one."""

    def __init__(self) -> None:
        self.proc = None
        self.work: str | None = None
        self.key: tuple | None = None
        self.born = 0.0
        self.last: list[str] | None = None  # the command to keep warm
        self.used_at = 0.0
        self._spawning: asyncio.Task | None = None

    def _drop(self) -> None:
        proc, work = self.proc, self.work
        self.proc = self.work = self.key = None
        if proc is not None and proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        if work:
            shutil.rmtree(work, ignore_errors=True)

    def take(self, args: list[str]):
        """(process, its folder) when one is waiting for exactly this command,
        alive and not too old; else None, and whatever was waiting is let go."""
        self.last = list(args)
        self.used_at = time.monotonic()
        if self.proc is None:
            return None
        ready = (self.key == tuple(args) and self.proc.returncode is None
                 and time.monotonic() - self.born < WARM_MAX_AGE_S)
        if not ready:
            self._drop()
            return None
        got = (self.proc, self.work)
        self.proc = self.work = self.key = None
        return got

    def refill(self) -> None:
        """Start the next one in the background, unless one is waiting or starting."""
        if not WARM_ON or not self.last:
            return
        if self.proc is not None:
            if self.key == tuple(self.last):
                return
            # Waiting with another command (the model was changed): it would only
            # be let go at the next reply, which would then start cold.
            self._drop()
        if self._spawning is not None and not self._spawning.done():
            return
        self._spawning = asyncio.ensure_future(self._spawn(list(self.last)))

    async def _spawn(self, args: list[str]) -> None:
        work = tempfile.mkdtemp(prefix="agy-bridge-")
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env=_env(), cwd=work, limit=1 << 24,
            )
        except OSError as exc:  # the reply after this one simply starts cold
            log.warning("could not start a waiting agy: %s", exc)
            shutil.rmtree(work, ignore_errors=True)
            return
        self._drop()
        self.proc, self.work, self.key, self.born = proc, work, tuple(args), time.monotonic()

    async def tend(self) -> None:
        """Replace a waiting process that died or grew old."""
        while True:
            _sweep()
            await asyncio.sleep(WARM_TEND_S)
            if self.last and time.monotonic() - self.used_at >= WARM_IDLE_S:
                self.last = None
                self._drop()
                continue
            if self.proc is not None and (self.proc.returncode is not None
                                          or time.monotonic() - self.born >= WARM_MAX_AGE_S):
                self._drop()
            self.refill()

    def prime(self, model: str) -> bool:
        """Start one for the first reply too, which otherwise always met a cold
        start. Primnox asks for this (POST /agy/warm) when Antigravity is the
        model in use: the bridge cannot read the settings, which are encrypted."""
        if not WARM_ON:
            return False
        exe = clis.find(next(c for c in clis.CLIS if c["id"] == "agy"))
        if not exe:
            return False
        self.last = clis.build_argv("agy", exe, model or DEFAULT_MODEL["agy"] or clis.DEFAULT_MODEL)
        self.used_at = time.monotonic()
        self.refill()
        return True

    def close(self) -> None:
        if self._spawning is not None:
            self._spawning.cancel()
        self._drop()

    async def aclose(self) -> None:
        """close(), then wait for the process to be gone, so its pipes are not
        left to be cleaned up after the event loop has stopped."""
        proc = self.proc
        self.close()
        if self._spawning is not None:
            try:
                await self._spawning
            except (asyncio.CancelledError, Exception):
                pass
        if proc is not None:
            await proc.wait()


_WARM = _WarmAgy()


async def _start_agy(args: list[str]):
    """(process, its folder): the waiting one when it fits, else a new one."""
    taken = _WARM.take(args)
    if taken is None:
        work = tempfile.mkdtemp(prefix="agy-bridge-")
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env=_env(), cwd=work, limit=1 << 24,
            )
        except OSError as exc:
            shutil.rmtree(work, ignore_errors=True)
            log.warning("could not start agy: %s", exc)
            _fail(502, "Antigravity could not be started. Reinstall it from Settings → Models, then try again.")
        taken = (proc, work)
    _WARM.refill()
    return taken


async def _run(model: str, system: str, prompt: str, cli_id: str = "claude") -> str:
    cli = next((c for c in clis.CLIS if c["id"] == cli_id), None)
    if cli is None:
        _fail(404, f"unknown CLI: {cli_id}")
    exe = clis.find(cli)
    if not exe:
        _fail(502, f"{cli['name']} is not installed. Install it from Settings → Models.")
    sys_file = None
    work = None
    if cli_id == "claude" and system:
        # Primnox's system prompts with tools and skills run well past Windows'
        # 32K command-line limit, so the prompt goes through a file, never argv.
        fd, sys_file = tempfile.mkstemp(prefix="claude-bridge-", suffix=".md")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(system)
    if cli_id == "codex":
        # Codex and Antigravity are coding agents that look at their working
        # folder. An empty one gives them nothing of the user's to read or change
        # (Antigravity's comes with its process, _start_agy).
        work = tempfile.mkdtemp(prefix=f"{cli_id}-bridge-")
    args = clis.build_argv(cli_id, exe, model, system_file=sys_file)
    stdin = clis.stdin_for(cli_id, system, prompt)
    try:
        if cli_id == "agy":
            proc, work = await _start_agy(args)
        else:
            try:
                proc = await asyncio.create_subprocess_exec(
                    *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE, env=_env(), cwd=work or str(Path.home()),
                )
            except OSError as exc:
                _fail(502, f"could not start {cli['name']}: {exc}")
        try:
            out, err = await asyncio.wait_for(proc.communicate(stdin.encode("utf-8")), TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            _fail(504, f"{cli['name']} timed out")
    finally:
        if sys_file:
            Path(sys_file).unlink(missing_ok=True)
        if work:
            shutil.rmtree(work, ignore_errors=True)
    raw = out.decode("utf-8", "replace").strip()
    try:
        return clis.parse_output(cli_id, raw or err.decode("utf-8", "replace"))
    except clis.CliError as exc:
        _fail(502, exc.message)


@contextlib.asynccontextmanager
async def _lifespan(_app):
    tending = asyncio.ensure_future(_WARM.tend())
    if (owner := os.environ.pop(clis.OWNER_ENV, "")).isdigit():
        threading.Thread(target=_go_with, args=(int(owner), asyncio.get_running_loop()), daemon=True).start()
    try:
        yield
    finally:
        tending.cancel()
        await _WARM.aclose()


def _wait_for_the_end_of(pid: int) -> None:
    """Returns once the process that started this one is gone, however it went."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, False, pid)             # SYNCHRONIZE: to wait on it, nothing else
        if handle:
            kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0xFFFFFFFF)
        return
    while os.getppid() == pid:
        time.sleep(0.5)


def _go_with(owner: int, loop: asyncio.AbstractEventLoop) -> None:
    _wait_for_the_end_of(owner)
    try:
        asyncio.run_coroutine_threadsafe(_WARM.aclose(), loop).result(timeout=3)
    except Exception:                                   # noqa: BLE001: it is going either way
        pass
    os._exit(0)


def _sweep() -> None:
    """What a bridge that was cut off left in the temp folder: a request's instructions, with what is remembered in
    them, and until 2026-12-26 replies. Only what is older than anything in use can be."""
    nobodys = time.time() - max(TIMEOUT_S, WARM_MAX_AGE_S) - 2 * WARM_TEND_S
    for left in Path(tempfile.gettempdir()).glob("*-bridge-*"):
        with contextlib.suppress(OSError):
            if left.name.startswith(("claude-bridge-", "codex-bridge-", "agy-bridge-")) and left.stat().st_mtime < nobodys:
                if left.is_dir():
                    shutil.rmtree(left, ignore_errors=True)
                else:
                    left.unlink()


# Fixed lists and "I am here": nothing that costs, or says, anything.
_OPEN = re.compile(r"^/(?:health|(?:[a-z]+/)?v1/models)$")
_HERE = {"127.0.0.1", "localhost", "[::1]"}


def refused(method: str, path: str, headers) -> tuple[int, str] | None:
    """Why this request isn't answered, or None when it is."""
    # A browser says which page is asking with everything that could do something here, and no page is Primnox's:
    # its window asks the engine, and the engine asks this. "null" is a page as well.
    if "origin" in headers or re.sub(r":\d+$", "", headers.get("host", "")).lower() not in _HERE:
        return 403, "Web pages can't use this."
    if not clis.GIVEN_KEY or (method == "GET" and _OPEN.match(path)):
        return None
    if hmac.compare_digest(headers.get(clis.KEY_HEADER, "").encode(), clis.GIVEN_KEY.encode()):
        return None
    return 401, "Only the Primnox that started this connection can use it. Close any other Primnox and try again."


class _Guard:
    """Outside everything else, and not a FastAPI middleware: a reply is streamed through here untouched."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (no := refused(scope["method"], scope["path"], Headers(scope=scope))):
            return await JSONResponse({"detail": no[1]}, status_code=no[0])(scope, receive, send)
        return await self.app(scope, receive, send)


app = FastAPI(lifespan=_lifespan)
app.add_middleware(_Guard)


DEFAULT_MODELS = {"claude": ["opus", "sonnet", "haiku"], "codex": ["default"], "agy": ["default"]}
DEFAULT_MODEL = {"claude": "sonnet", "codex": "", "agy": ""}


async def _models(cli_id: str):
    return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": cli_id}
                                       for m in DEFAULT_MODELS.get(cli_id, [])]}


async def _stream_agy(model: str, system: str, prompt: str):
    """Antigravity's reply as it is written: yields ("delta", text) for each
    piece, then ("final", whole reply). Errors raise before or after the first
    piece, as _run does."""
    cli = next(c for c in clis.CLIS if c["id"] == "agy")
    exe = clis.find(cli)
    if not exe:
        _fail(502, f"{cli['name']} is not installed. Install it from Settings → Models.")
    args = clis.build_argv("agy", exe, model)
    proc, work = await _start_agy(args)
    try:
        proc.stdin.write(clis.stdin_for("agy", system, prompt).encode("utf-8"))
        await proc.stdin.drain()
        proc.stdin.close()
        stderr_task = asyncio.ensure_future(proc.stderr.read())
        lines: list[str] = []
        loop = asyncio.get_running_loop()
        deadline = loop.time() + TIMEOUT_S
        try:
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise asyncio.TimeoutError
                raw = await asyncio.wait_for(proc.stdout.readline(), remaining)
                if not raw:
                    break
                line = raw.decode("utf-8", "replace")
                lines.append(line)
                delta = clis.agy_text_delta(line)
                if delta:
                    yield "delta", delta
        except asyncio.TimeoutError:
            proc.kill()
            _fail(504, f"{cli['name']} timed out")
        await proc.wait()
        err = (await stderr_task).decode("utf-8", "replace")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    try:
        final = clis.parse_output("agy", "".join(lines).strip() or err)
    except clis.CliError as exc:
        _fail(502, exc.message)
    yield "final", final


def _sse(cid: str, now: int, model: str, delta: dict, fin: str | None = None) -> str:
    return "data: " + json.dumps({
        "id": cid, "object": "chat.completion.chunk", "created": now, "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": fin}],
    }) + "\n\n"


async def _chat_streaming_agy(body: dict, model: str, system: str, prompt: str, has_tools: bool):
    """Text reaches Primnox as Antigravity writes it. Tool markup is held back
    to the end, where it is parsed as it always was."""
    source = _stream_agy(model, system, prompt)
    # Awaited before the response starts, so a refusal (signed out, not eligible)
    # is an HTTP error and not a stream that ends with nothing in it.
    first = await source.__anext__()
    cid, now = f"chatcmpl-{uuid.uuid4().hex}", int(time.time())
    hold = clis.MarkupHold() if has_tools else None

    async def gen():
        yield _sse(cid, now, model, {"role": "assistant", "content": ""})
        sent = ""
        pending = [first]
        final = ""
        try:
            while True:
                item = pending.pop() if pending else await source.__anext__()
                kind, text = item
                if kind == "final":
                    final = text
                    break
                out = hold.feed(text) if hold else text
                if out:
                    sent += out
                    yield _sse(cid, now, model, {"content": out})
        except StopAsyncIteration:
            pass
        except HTTPException as exc:
            log.error("agy stream failed after it began: %s", exc.detail)
            yield _sse(cid, now, model, {"content": f"\n\n[{exc.detail}]"}, "stop")
            yield "data: [DONE]\n\n"
            return
        calls: list[dict] = []
        if has_tools and final:
            content, calls = _parse_calls(final)
            # What was already shown plus what is left: the prose after a tool call is rare, and sent text is never retracted.
            if content.startswith(sent):
                tail = content[len(sent):]
            else:
                tail = ""
            if tail.strip():
                yield _sse(cid, now, model, {"content": tail})
        elif final and not sent:
            yield _sse(cid, now, model, {"content": final})
        elif final and final.startswith(sent) and final[len(sent):].strip():
            yield _sse(cid, now, model, {"content": final[len(sent):]})
        for i, call in enumerate(calls):
            yield _sse(cid, now, model, {"tool_calls": [{"index": i, **call}]})
        yield _sse(cid, now, model, {}, "tool_calls" if calls else "stop")
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


async def _chat(cli_id: str, request: Request):
    body = await request.json()
    model = body.get("model") or DEFAULT_MODEL.get(cli_id, "")
    tools = (body.get("tools") or []) if body.get("tool_choice") != "none" else []
    system, prompt = _split(body.get("messages") or [], tools)
    if cli_id == "agy" and body.get("stream"):
        return await _chat_streaming_agy(body, model, system, prompt, bool(tools))
    text = await _run(model, system, prompt, cli_id)
    content, calls = _parse_calls(text) if tools else (text, [])
    finish = "tool_calls" if calls else "stop"
    cid, now = f"chatcmpl-{uuid.uuid4().hex}", int(time.time())

    if not body.get("stream"):
        message = {"role": "assistant", "content": content or None}
        if calls:
            message["tool_calls"] = calls
        return JSONResponse({
            "id": cid, "object": "chat.completion", "created": now, "model": model,
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        })

    async def gen():
        yield _sse(cid, now, model, {"role": "assistant", "content": content or ""})
        for i, call in enumerate(calls):
            yield _sse(cid, now, model, {"tool_calls": [{"index": i, **call}]})
        yield _sse(cid, now, model, {}, finish)
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


# Which copy of this file is running. One started by hand outlives a Primnox, so a changed
# bridge (the agy warm start of 2026-12-18) never ran until the PC restarted: Primnox found
# the old one answering and kept it.
CODE = clis.bridge_code()


@app.post("/quit")
async def quit_bridge():
    """Primnox asks a bridge running older code to make way (cli_connections.ensure_bridge)."""
    await _WARM.aclose()
    asyncio.get_running_loop().call_later(0.2, os._exit, 0)
    return {"ok": True}


@app.post("/agy/warm")
async def agy_warm(request: Request):
    """Have an Antigravity process started and waiting for the next reply."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    model = str(body.get("model") or "") if isinstance(body, dict) else ""
    return {"warming": _WARM.prime(model)}


@app.get("/health")
async def health(request: Request):
    """`yours`: whether whoever asks has this bridge's key; absent when it has none."""
    given = request.headers.get(clis.KEY_HEADER, "").encode()
    yours = {"yours": hmac.compare_digest(given, clis.GIVEN_KEY.encode())} if clis.GIVEN_KEY else {}
    return {"ok": True, "clis": [c["id"] for c in clis.CLIS], "code": CODE, **yours}


# The old paths keep meaning Claude Code, so a profile saved before there were
# three CLIs still works.
@app.get("/v1/models")
async def models_claude_legacy():
    return await _models("claude")


@app.post("/v1/chat/completions")
async def chat_claude_legacy(request: Request):
    return await _chat("claude", request)


@app.get("/{cli_id}/v1/models")
async def models_for(cli_id: str):
    return await _models(cli_id)


@app.post("/{cli_id}/v1/chat/completions")
async def chat_for(cli_id: str, request: Request):
    return await _chat(cli_id, request)


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
