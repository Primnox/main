"""OpenAI-compatible bridge to the Codex CLI on this machine.

Lets Primnox use the ChatGPT account signed in to `codex` as a model provider.
Each chat turn runs one headless `codex exec`, so replies are slower than a
resident model.

Tool calling is emulated: the CLI has no way to take caller-defined tools, so
the request's `tools` are described in the prompt, the model answers with
<tool_call> blocks, and those are returned as standard OpenAI `tool_calls`.
Codex runs read-only in an empty folder; Primnox runs the tools.

Claude Code and Antigravity were served here too until 2026-12-26: their makers
don't let another app use a plan this way (primnox2/settings/cli_connections.py).

Run:  backend/venv/Scripts/python.exe backend/cli_bridge.py
Then: the "Codex" profile at http://127.0.0.1:4119/codex/v1
"""

import asyncio
import hmac
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import uvicorn
sys.path.insert(0, str(Path(__file__).resolve().parent))

from primnox2.child_env import child_env  # noqa: E402
from primnox2.settings import cli_connections as clis  # noqa: E402
from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.requests import ClientDisconnect

PORT = int(os.getenv("CLAUDE_BRIDGE_PORT", "4119"))
# Just under the gateway's 600 s for this provider (providers.json reply_timeout_s),
# so a reply that is too slow ends here with a clear error, not as a gateway timeout.
TIMEOUT_S = float(os.getenv("CLAUDE_BRIDGE_TIMEOUT", "570"))

log = logging.getLogger("cli_bridge")
logging.basicConfig(level=logging.INFO, format="[bridge] %(message)s")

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
        # markup and fails the turn as "an unfinished tool call", so the text
        # is the only evidence of why. Kept locally, never sent anywhere.
        fd, path = tempfile.mkstemp(prefix="cli-bridge-unparsed-", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        log.warning("tool markup in a %d-char reply did not parse; saved to %s", len(text), path)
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
    log.error("call failed (%s): %s", status, detail)
    raise HTTPException(status, detail)


async def _run(cli_id: str, model: str, system: str, prompt: str) -> str:
    cli = next((c for c in clis.CLIS if c["id"] == cli_id), None)
    if cli is None:
        _fail(404, f"unknown CLI: {cli_id}")
    exe = clis.find(cli)
    if not exe:
        _fail(502, f"{cli['name']} is not installed. Install it from Settings → Models.")
    # Codex is a coding agent that looks at its working folder. An empty one
    # gives it nothing of the user's to read or change.
    work = tempfile.mkdtemp(prefix=f"{cli_id}-bridge-")
    try:
        try:
            proc = await asyncio.create_subprocess_exec(
                *clis.build_argv(cli_id, exe, model), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env=child_env(), cwd=work,
            )
        except OSError as exc:
            _fail(502, f"could not start {cli['name']}: {exc}")
        try:
            out, err = await asyncio.wait_for(proc.communicate(clis.stdin_for(system, prompt).encode("utf-8")), TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            _fail(504, f"{cli['name']} timed out")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    raw = out.decode("utf-8", "replace").strip()
    try:
        return clis.parse_output(cli_id, raw or err.decode("utf-8", "replace"))
    except clis.CliError as exc:
        _fail(502, exc.message)


app = FastAPI()


async def _hear_out(request: Request, most: int = 1_000_000, within: float = 2) -> None:
    """Take in what was sent before saying no to it.

    Answered while the rest was still on its way, Windows cut the connection, and the other program was told "connection
    aborted" in place of the sentence (2026-12-28). Only so much and so long: whoever this is has no key."""
    async def read() -> None:
        had = 0
        async for part in request.stream():
            had += len(part)
            if had > most:
                return
    try:
        await asyncio.wait_for(read(), within)
    except (asyncio.TimeoutError, ClientDisconnect):
        pass


@app.middleware("http")
async def _only_primnox(request: Request, call_next):
    """Everything that does something needs Primnox's key (cli_connections.bridge_key). Reading what is running doesn't."""
    given = request.headers.get("authorization", "").removeprefix("Bearer ")
    if request.method not in ("GET", "HEAD") and not hmac.compare_digest(given.encode(), clis.bridge_key().encode()):
        await _hear_out(request)
        return JSONResponse({"detail": "Only Primnox itself can ask for that. Open Primnox and do it there."}, 401)
    return await call_next(request)


def _sse(cid: str, now: int, model: str, delta: dict, fin: str | None = None) -> str:
    return "data: " + json.dumps({
        "id": cid, "object": "chat.completion.chunk", "created": now, "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": fin}],
    }) + "\n\n"


async def _chat(cli_id: str, request: Request):
    body = await request.json()
    model = body.get("model") or clis.DEFAULT_MODEL
    tools = (body.get("tools") or []) if body.get("tool_choice") != "none" else []
    system, prompt = _split(body.get("messages") or [], tools)
    text = await _run(cli_id, model, system, prompt)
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


# Which copy of the bridge is running, and the Primnox it goes with: none for one started by hand.
CODE = clis.bridge_code()
OWNER = int(os.environ.pop(clis.OWNER_ENV, "") or 0)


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


def _go_with(owner: int) -> None:
    _wait_for_the_end_of(owner)
    os._exit(0)


@app.post("/quit")
async def quit_bridge():
    """Primnox asks a bridge running older code to make way (cli_connections.ensure_bridge)."""
    asyncio.get_running_loop().call_later(0.2, os._exit, 0)
    return {"ok": True}


@app.get("/health")
async def health():
    return {"ok": True, "clis": [c["id"] for c in clis.CLIS], "code": CODE, **({"for": OWNER} if OWNER else {})}


def _served(cli_id: str) -> None:
    """Refused here too, not only in Primnox: whatever asks this port is told why."""
    if why := clis.plan_refused(f"http://127.0.0.1:{clis.BRIDGE_PORT}/{cli_id}"):
        raise HTTPException(410, why)
    if cli_id not in {c["id"] for c in clis.CLIS}:
        raise HTTPException(404, f"Primnox doesn't know a command-line tool called \"{cli_id}\".")


@app.get("/{cli_id}/v1/models")
async def models_for(cli_id: str):
    _served(cli_id)
    return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": cli_id} for m in clis.list_models(cli_id)]}


@app.post("/{cli_id}/v1/chat/completions")
async def chat_for(cli_id: str, request: Request):
    _served(cli_id)
    return await _chat(cli_id, request)


# Where Claude Code was, before there were three CLIs.
@app.get("/v1/models")
@app.post("/v1/chat/completions")
async def claude_was_here():
    _served("v1")


def main() -> None:
    if OWNER:
        threading.Thread(target=_go_with, args=(OWNER,), daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
