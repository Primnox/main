"""OpenAI-compatible bridge to the local Claude Code CLI.

Lets Primnox use the Claude account logged into `claude` on this machine as a
model provider. Each chat turn runs one headless `claude -p` call, so replies
are slower than a resident model.

Tool calling is emulated: the CLI has no way to take caller-defined tools, so
the request's `tools` are described in the system prompt, Claude answers with
<tool_call> blocks, and those are returned as standard OpenAI `tool_calls`.
Claude Code's own built-in tools stay disabled; Primnox runs the tools.

Run:  backend/venv/Scripts/python.exe backend/claude_code_bridge.py
Then: the "Claude Code (local)" profile at http://127.0.0.1:4119/v1
"""

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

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
        # markup and fails the turn as "an unfinished tool call", so the text
        # is the only evidence of why. Kept locally, never sent anywhere.
        fd, path = tempfile.mkstemp(prefix="claude-bridge-unparsed-", suffix=".txt")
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
    log.error("claude call failed (%s): %s", status, detail)
    raise HTTPException(status, detail)


async def _run(model: str, system: str, prompt: str) -> str:
    # Lean on purpose: no skills, MCP servers, settings or project files, and no
    # session saved under ~/.claude. A plain `claude -p` carried about 28k tokens of
    # its own setup on every call (measured: 12.6k cached on first use, 15k read
    # after) against about 1.1k for this, and that setup is billed to the account
    # the CLI is signed in to. The reply needs none of it: Primnox supplies the
    # system prompt and runs the tools.
    args = [_cli(), "-p", "--model", model, "--output-format", "json", "--tools", "",
            "--disable-slash-commands", "--strict-mcp-config", "--setting-sources", "",
            "--no-session-persistence"]
    # Primnox's system prompts with tools and skills run well past Windows'
    # 32K command-line limit, so the prompt goes through a file, never argv.
    sys_file = None
    if system:
        fd, sys_file = tempfile.mkstemp(prefix="claude-bridge-", suffix=".md")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(system)
        args += ["--system-prompt-file", sys_file]
    try:
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, env=_env(), cwd=str(Path.home()),
            )
        except OSError as exc:
            _fail(502, f"could not start claude: {exc}")
        try:
            out, err = await asyncio.wait_for(proc.communicate(prompt.encode("utf-8")), TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            _fail(504, "claude timed out")
    finally:
        if sys_file:
            Path(sys_file).unlink(missing_ok=True)
    raw = out.decode("utf-8", "replace").strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        _fail(502, (raw or err.decode("utf-8", "replace"))[:500])
    if data.get("is_error"):
        _fail(502, str(data.get("result") or data.get("terminal_reason") or "claude error")[:500])
    return data.get("result", "")


app = FastAPI()


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": m, "object": "model", "owned_by": "claude-code"} for m in MODELS]}


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    model = body.get("model") or "sonnet"
    tools = (body.get("tools") or []) if body.get("tool_choice") != "none" else []
    system, prompt = _split(body.get("messages") or [], tools)
    text = await _run(model, system, prompt)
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

    def chunk(delta, fin=None):
        return "data: " + json.dumps({
            "id": cid, "object": "chat.completion.chunk", "created": now, "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": fin}],
        }) + "\n\n"

    async def gen():
        yield chunk({"role": "assistant", "content": content or ""})
        for i, call in enumerate(calls):
            yield chunk({"tool_calls": [{"index": i, **call}]})
        yield chunk({}, finish)
        yield "data: [DONE]\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT)
