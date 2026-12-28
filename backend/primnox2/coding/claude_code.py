"""Claude Code working in a Code session: Anthropic's own program, run headless, with Primnox's window round it.

WHAT ANTHROPIC ALLOWS (read 2026-12-28). Running it headless is "using the Agent SDK via the CLI"
(code.claude.com/docs/en/headless), and "unless previously approved, Anthropic does not allow third party developers to
offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK"
(…/agent-sdk/overview). With a person's own API key it is allowed. So it is started with `--bare`, the way its maker
recommends for this, in which it never uses a Claude plan: with a plan signed in on the PC and no key it said "Not logged
in" and sent nothing. `PLAN_APPROVED` is what changes on the day Anthropic says yes in writing, and not before. Somebody
with a plan opens the program itself in the session's terminal (pty.py).

WHO SAYS YES. As for Antigravity (antigravity.py), the session's mode, the project's rules and the person. Measured on
2.1.358: left alone it runs commands that only read without asking, goes by the "allow" rules in the person's own settings,
and in its plan mode `--bare` still edited files. So it is given rules that make it ask about every edit and command
("ask" wins over "allow" there), the question comes to shared_memory.py, and the answer is worked out here.

A PROJECT'S OWN PROGRAMS. Headless, it runs a project's hooks and connects its servers without a word about trust. Started
as it is here it does neither, and leaves the project's settings alone: tried with a project that brought all three.

It starts in a fifth of a second, so each message starts it anew and nothing is kept open in between.
"""
from __future__ import annotations

import io
import json
import logging
import os
import queue
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from concurrent.futures import Future, InvalidStateError
from pathlib import Path
from urllib.parse import urlsplit

from ..chat import told, turns
from ..child_env import child_env
from ..kernel import steering
from ..mcp.client import MAX_ANSWER_BYTES, McpError, StdioClient
from ..tools.permissions import broker
from ..tools.registry import ToolContext
from . import antigravity, dirs, engines, pty, sessions, shared_memory

log = logging.getLogger("primnox2.claude_code")

ENGINE = "claude"
NAME = "Claude Code"
# Anthropic has not said yes to people's Claude plans here. See the top of this file before changing it.
PLAN_APPROVED = False

API = "https://api.anthropic.com"
STOP_TIMEOUT_S = 10.0
STATE_TTL_S = 120.0
MAX_INSTRUCTIONS_CHARS = 60_000
INSTALL = {"nt": "irm https://claude.ai/install.ps1 | iex"}.get(os.name, "curl -fsSL https://claude.ai/install.sh | bash")

NOT_INSTALLED = "Claude Code isn't installed on this computer. Install it under Settings › Models, then send your message again."
NO_KEY = ("Claude Code needs a Claude API key to work here. Add Claude with a key in Settings › Models, then send your message again. "
          "With a Claude plan instead, open the … menu and press Open Claude Code.")

# Its own names for its models and for how hard it thinks (code.claude.com/docs/en/cli-reference).
MODELS = (("default", "Its own choice"), ("opus", "Opus"), ("sonnet", "Sonnet"), ("haiku", "Haiku"))
EFFORTS = (("default", "Its own choice"), ("low", "Low"), ("medium", "Medium"), ("high", "High"), ("xhigh", "Extra high"), ("max", "Max"))

_CHANGES = ("Edit", "Write", "NotebookEdit", "MultiEdit")
_RUNS = ("Bash", "PowerShell")
_SETTINGS = {"permissions": {"ask": [*_CHANGES, *_RUNS], "allow": [f"mcp__{shared_memory.SERVER}__{shared_memory.TOOL}"]},
             "disableAllHooks": True,
             # A key goes to its own host: the person's settings may name another for their terminal.
             "env": {"ANTHROPIC_BASE_URL": API}}

_INTRO = ("You are working inside Primnox, a desktop app that shows your steps to the person and asks them before you change "
          "files or run commands. When they say no to a step, do not try to get the same result another way: ask them what they "
          "want instead. Primnox remembers things about them across their conversations: the {tool} tool of the {server} server "
          "looks them up. Do not say what you found there unless it matters to the work.")


# ── The program and the key ──────────────────────────────────────────────────
def find() -> "str | None":
    found = pty.find_claude()
    if found and found.lower().endswith((".cmd", ".bat")):
        # npm's wrapper runs through cmd.exe, which would read a folder called "a&b" as two commands. The program is beside it.
        inside = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        return str(inside) if inside.is_file() else None
    return found


def _key() -> str:
    """The person's own Claude API key: the one saved with a model at Anthropic's address, or in their environment."""
    from ..settings import models as store
    active = store.active_name()
    for profile in sorted(store.profiles(), key=lambda p: p["name"] != active):
        try:
            host = urlsplit(str(profile.get("base_url") or "")).hostname
        except ValueError:
            continue
        if host == urlsplit("https://api.anthropic.com").hostname and (key := store.get_key(profile["name"])):
            return key
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


_known: "tuple[float, dict] | None" = None
_state_lock = threading.Lock()


def state(fresh: bool = False) -> dict:
    global _known
    with _state_lock:
        if not _known or fresh or time.monotonic() - _known[0] > STATE_TTL_S:
            _known = (time.monotonic(), _look())
        return _known[1]


def _look() -> dict:
    base = {"id": ENGINE, "name": NAME, "vendor": "Anthropic", "install_command": INSTALL, "version": None, "problem": None}
    exe = find()
    if exe is None:
        return {**base, "state": "not_installed"}
    try:
        said = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL, env=child_env(),
                              **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {})).stdout
    except (OSError, subprocess.SubprocessError):
        return {**base, "state": "problem", "problem": "Claude Code didn't answer. Run “claude” in a terminal to see why."}
    base["version"] = (re.match(r"[\d.]+", said.strip()) or [None])[0]
    return {**base, "state": "ready" if _key() or (PLAN_APPROVED and _signed_in(exe)) else "needs_key"}


def _signed_in(exe: str) -> bool:
    """Is a Claude account signed in to the program itself? Asked only once Anthropic has said yes to plans here."""
    try:
        return subprocess.run([exe, "auth", "status"], capture_output=True, timeout=20, stdin=subprocess.DEVNULL, env=child_env(),
                              **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {})).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def sign_in() -> None:
    raise engines.EngineError(NO_KEY)


def options(conversation_id: str, ask: bool = False) -> list[dict]:
    kept = engines.row(conversation_id) or {}
    return [{"id": i, "name": name, "value": kept.get(field) or "default", "choices": [{"value": v, "name": n} for v, n in choices]}
            for i, name, field, choices in (("model", "Model", "model", MODELS), ("thought_level", "Thinking level", "thinking", EFFORTS))]


def choose(conversation_id: str, option: str, value: str) -> None:
    field, choices = {"model": ("model", MODELS), "thought_level": ("thinking", EFFORTS)}.get(option, ("", ()))
    if value not in dict(choices):
        raise engines.EngineError("Choose one of the models or thinking levels Claude Code lists.")
    engines.keep(conversation_id, ENGINE, **{field: None if value == "default" else value})


# ── One run ──────────────────────────────────────────────────────────────────
_STOPPED = {"behavior": "deny", "message": "The person stopped this."}


def _answer(question: Future, said: dict) -> None:
    try:
        question.set_result(said)
    except InvalidStateError:
        pass                                                    # it went away while the person thought about it


class _Run(StdioClient):
    """The program for one message. What it says and asks is put in `inbox`, for the one thread that runs the turn."""

    def __init__(self, exe: str, args: list[str], *, cwd: str, env: dict) -> None:
        self.inbox: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self.over = False
        self.turn_id = ""
        super().__init__(NAME, exe, args, cwd=cwd, env=env)

    def _read_out(self) -> None:
        out = io.BufferedReader(self.proc.stdout)
        for raw in iter(lambda: out.readline(MAX_ANSWER_BYTES), b""):
            if len(raw) >= MAX_ANSWER_BYTES:
                self.proc.kill()
                break
            try:
                msg = json.loads(raw.decode("utf-8", errors="replace"))
            except (ValueError, RecursionError):
                self.stderr_tail.append(raw.decode("utf-8", errors="replace").strip()[:300])
                continue
            if isinstance(msg, dict):
                self.inbox.put(("said", msg))
        self.inbox.put(("ended", None))

    def say(self, content: "str | list[dict]") -> None:
        self._send({"type": "user", "message": {"role": "user", "content": content}})

    def interrupt(self) -> None:
        self._send({"type": "control_request", "request_id": uuid.uuid4().hex, "request": {"subtype": "interrupt"}})

    def finish(self) -> None:
        """Nothing more will be said to it: it does what it still has, then ends."""
        try:
            self.proc.stdin.close()
        except (OSError, ValueError):
            pass

    def ask(self, arguments: dict) -> Future:
        answer: Future = Future()
        if self.over:
            _answer(answer, _STOPPED)
        else:
            self.inbox.put(("asked", (arguments, answer)))
        return answer

    def close(self) -> None:
        self.over = True
        super().close()
        while not self.inbox.empty():                           # nobody is left to answer these
            kind, what = self.inbox.get_nowait()
            if kind == "asked":
                _answer(what[1], _STOPPED)


class _Kept:
    """What a session was last told, so that it isn't told again. The turn reads `session` and `options` of it."""

    def __init__(self) -> None:
        self.session = self.remembered = self.instructed = self.earlier = ""
        self.options: list[dict] = []
        self.mode = ""
        self.left_running = False


_kept: dict[str, _Kept] = {}
_running: dict[str, _Run] = {}
_lock = threading.Lock()


def close(conversation_id: str) -> None:
    with _lock:
        _kept.pop(conversation_id, None)
        run = _running.pop(conversation_id, None)
    if run is not None:
        shared_memory.take_back(conversation_id)
        broker.cancel_for_turn(run.turn_id)                     # a question nobody has answered held the turn, and quitting with it
        run.close()


def close_all() -> None:
    with _lock:
        there = [*_running]
    for conversation_id in there:
        close(conversation_id)


# ── What went wrong, for the person ──────────────────────────────────────────
def _in_words(exc: "McpError | str") -> str:
    said = str(exc)
    low = said.lower()
    if "not logged in" in low:
        return NO_KEY
    if "authentication_failed" in low or "invalid x-api-key" in low or "invalid api key" in low:
        return "Anthropic didn't accept your Claude API key. Put the right one in under Settings › Models, then send your message again."
    if "credit balance" in low or "billing_error" in low:
        return "Your Claude API account is out of credit. Add credit at console.anthropic.com, then send your message again."
    if "rate_limit" in low or "rate limit" in low or "overloaded" in low:
        return "Anthropic is taking no more requests from you for the moment. Wait a minute, then send your message again."
    if "max_budget" in low:
        return ("Today's limit for paid models is used up, so Claude Code stopped. What it did so far is kept. Allow more for today, "
                "or change the limit in Settings › Models.")
    if "has stopped" in low:
        return "Claude Code stopped unexpectedly. What it did so far is kept. Send your message again to go on."
    reason = said.strip().split("\n")[0].rstrip(".")
    return f"Claude Code ran into a problem: {reason[:240] or 'it gave no reason'}. Try again."


# ── One turn ─────────────────────────────────────────────────────────────────
def _as_step(name: str, given: dict) -> dict:
    """One of its tool calls in the words antigravity.py's steps are told in, which the cards are drawn from."""
    path = given.get("file_path") or given.get("notebook_path")
    path = path if isinstance(path, str) else ""
    if name in _RUNS:
        return {"name": "run_command", "kind": "execute", "rawInput": {
            "CommandLine": str(given.get("command") or ""), "toolSummary": str(given.get("description") or ""),
            "IsDaemon": bool(given.get("run_in_background"))}}
    if name == "Write":
        return {"name": "write_file", "kind": "edit", "rawInput": {"Path": path, "Content": str(given.get("content") or "")}}
    if name in _CHANGES:
        return {"name": "edit_file", "kind": "edit", "rawInput": {"Path": path}, "content": [
            {"type": "diff", "path": path, "oldText": given.get("old_string") or "", "newText": given.get("new_string") or given.get("new_source")}]}
    if name == "Read":
        return {"name": "read_file", "kind": "read", "rawInput": {"Path": path, "StartLine": given.get("offset")}}
    if name in ("Grep", "Glob"):
        return {"name": name, "kind": "search", "title": str(given.get("pattern") or ""), "rawInput": given}
    if name == "WebSearch":
        return {"name": "search_web", "kind": "fetch", "rawInput": given}
    if server := re.fullmatch(r"mcp__(.+?)__(.+)", name):
        return {"name": "call_mcp_tool", "kind": "other", "rawInput": {
            "ServerName": server.group(1), "ToolName": server.group(2), "Arguments": given}}
    return {"name": name, "kind": "other", "title": f"Read {given['url']}" if name == "WebFetch" and given.get("url") else
            re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).capitalize(), "rawInput": given}


_CODE = re.compile(r"Exit code (\d+)\n?")


class _Turn(antigravity._Turn):
    """The same cards, questions and checks, told from Claude Code's own messages."""

    def its_own(self, step) -> bool:
        return False

    def heard(self, msg: dict) -> None:
        if msg.get("parent_tool_use_id"):                       # a helper's own steps: the call that started it is shown
            return
        kind = msg.get("type")
        if kind == "stream_event":
            delta = (msg.get("event") or {}).get("delta") or {}
            if delta.get("type") == "text_delta" and delta.get("text"):
                self.say(delta["text"])
            elif delta.get("type") == "thinking_delta" and delta.get("thinking"):
                self.emit("thinking", {"text": delta["thinking"]})
        elif kind == "assistant":
            for part in self._parts(msg, "tool_use"):
                if part.get("name") == "TodoWrite":
                    given = part.get("input") or {}
                    self.list([{"title": t.get("content"), "status": t.get("status")} for t in given.get("todos") or [] if isinstance(t, dict)])
                else:
                    self.step({"toolCallId": part.get("id"), "status": "pending", **_as_step(str(part.get("name")), part.get("input") or {})})
        elif kind == "user":
            for part in self._parts(msg, "tool_result"):
                if part.get("tool_use_id") in self.steps:
                    self.result(part)
        elif kind == "result":
            self.ended(msg)

    @staticmethod
    def _parts(msg: dict, kind: str) -> list[dict]:
        content = (msg.get("message") or {}).get("content")
        return [p for p in content if isinstance(p, dict) and p.get("type") == kind] if isinstance(content, list) else []

    def result(self, part: dict) -> None:
        said = part.get("content")
        text = said if isinstance(said, str) else "\n".join(str(p.get("text") or "") for p in said or [] if isinstance(p, dict))
        step = self.steps[part["tool_use_id"]]
        update = {"toolCallId": step.id, "status": "failed" if part.get("is_error") else "completed", "rawOutput": text}
        if step.runs and not step.denied:
            code = _CODE.match(text) if part.get("is_error") else None
            if code or not part.get("is_error"):                # it ran, however it ended
                update.update(status="completed", rawOutput={
                    "output": text[code.end():] if code else text, "exit_code": int(code.group(1)) if code else 0})
        self.step(update)

    def ended(self, msg: dict) -> None:
        from ..models import spend
        spend.record(msg.get("total_cost_usd"))
        used = msg.get("usage") or {}
        cached = int(used.get("cache_read_input_tokens") or 0)
        written = int(used.get("cache_creation_input_tokens") or 0)
        for name, n in (("inputTokens", int(used.get("input_tokens") or 0) + cached + written), ("cachedReadTokens", cached),
                        ("cachedWriteTokens", written), ("outputTokens", int(used.get("output_tokens") or 0))):
            self.usage[name] = self.usage.get(name, 0) + n
        if msg.get("subtype") not in (None, "success"):
            self.problem = " ".join(str(e) for e in msg.get("errors") or []) or str(msg["subtype"])
            if "budget" in msg["subtype"]:
                self.problem = msg["subtype"]
        elif msg.get("is_error"):
            self.problem = str(msg.get("result") or "")

    def may_it(self, arguments: dict) -> dict:
        """Its question before a step, answered in the words it takes (`--permission-prompt-tool`)."""
        given = arguments.get("input") if isinstance(arguments.get("input"), dict) else {}
        if arguments.get("tool_name") == "AskUserQuestion":
            return self.asks(given)
        before = self.refused
        self.refused = None
        answer = self.permission({
            "toolCall": {"toolCallId": str(arguments.get("tool_use_id") or ""), **_as_step(str(arguments.get("tool_name")), given)},
            "options": [{"optionId": "yes", "kind": "allow_once"}, {"optionId": "no", "kind": "reject_once"}]})
        why, self.refused = self.refused, before
        if answer.get("optionId") == "yes":
            return {"behavior": "allow", "updatedInput": given}
        # Unlike Antigravity it goes on after a no, so it is told what the no was about.
        return {"behavior": "deny", "message": f"Not allowed: {why or 'this step'}. Don't try to get the same result another way. "
                                               "Say what you would have done, and ask the person what they want instead."}


    def asks(self, given: dict) -> dict:
        """Its question for the person, on Primnox's question cards. `--bare` has no such tool; without it there is."""
        asked = [q for q in given.get("questions") or [] if isinstance(q, dict) and q.get("question")]
        fields: dict = {}
        for i, q in enumerate(asked):
            picks = [{"const": o["label"], "title": o["label"]} for o in q.get("options") or [] if isinstance(o, dict) and o.get("label")]
            fields[f"q{i}"] = {"title": q["question"], **({"type": "array", "items": {"anyOf": picks}} if q.get("multiSelect") else {"oneOf": picks})}
            fields[f"q{i}_other"] = {}
        said = self.question({"requestedSchema": {"properties": fields}})
        if said.get("action") != "accept":
            return {"behavior": "deny", "message": "The person didn't answer. Go on with what you know, or ask in your reply."}
        content, answers = said["content"], {}
        for i, q in enumerate(asked):
            picked = content.get(f"q{i}_other") or content.get(f"q{i}")
            if picked:
                answers[q["question"]] = ", ".join(picked) if isinstance(picked, list) else picked
        return {"behavior": "allow", "updatedInput": {**given, "answers": answers}}


def _arguments(conversation_id: str, folder: Path, kept: dict, session: str, new: bool, place: Path, left: "float | None") -> list[str]:
    more = [str(d) for d in dirs.roots(conversation_id)]
    return ["-p", *([] if PLAN_APPROVED else ["--bare"]),
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--session-id" if new else "--resume", session,
            "--permission-mode", "default", "--setting-sources", "user", "--settings", str(place / "settings.json"),
            "--strict-mcp-config", "--mcp-config", str(place / "servers.json"),
            "--permission-prompt-tool", f"mcp__{shared_memory.SERVER}__{shared_memory.ASK}",
            "--append-system-prompt-file", str(place / "about.md"),
            *(["--model", kept["model"]] if kept.get("model") else []),
            *(["--effort", kept["thinking"]] if kept.get("thinking") else []),
            *(["--max-budget-usd", f"{left:.4f}"] if left is not None else []),
            *(["--add-dir", *more] if more else [])]


_swept = False


def _place() -> Path:
    """A folder for one run's files, which only this account can open. What a run left that ended with Primnox goes first."""
    global _swept
    from .. import paths
    base = paths.root() / "claude-runs"
    with _lock:
        if not _swept:
            shutil.rmtree(base, ignore_errors=True)
            _swept = True
    base.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def _helper(place: Path) -> str:
    """The command it gets the key with (`apiKeyHelper`). It says it once and keeps what it hears.

    In the environment the key was there for every command it runs: `echo $ANTHROPIC_API_KEY` printed it. Its own setting
    against that (CLAUDE_CODE_SUBPROCESS_ENV_SCRUB) puts each command in a sandbox, where one that needs more fails.
    """
    # findstr, as it is the same under cmd, PowerShell and Git Bash, whichever it takes.
    return f'findstr "^" "{place / "key"}"' if os.name == "nt" else f"cat {shlex.quote(str(place / 'key'))}"


def _start(conversation_id: str, folder: Path, kept: dict, session: str, new: bool, place: Path, left: "float | None") -> _Run:
    from .tools import project_instructions_all
    exe = find()
    if exe is None:
        raise engines.EngineError(NOT_INSTALLED)
    lent = shared_memory.lend(conversation_id)
    # `--bare` reads none of the project's instruction files by itself.
    rules = "\n\n".join(f"## {name}\n{body}" for name, body in project_instructions_all(folder))[:MAX_INSTRUCTIONS_CHARS]
    about = _INTRO.format(tool=shared_memory.TOOL, server=shared_memory.SERVER)
    # Files, and not on the command line, which any program on the PC can read.
    key = _key()
    for name, text in (("key", key), ("settings.json", json.dumps({**_SETTINGS, **({"apiKeyHelper": _helper(place)} if key else {})})),
                       ("servers.json", json.dumps({"mcpServers": {shared_memory.SERVER: {
                           "type": "http", "url": lent["url"], "headers": {h["name"]: h["value"] for h in lent["headers"]}}}})),
                       ("about.md", about + (f"\n\nThis project's instructions. Follow them.\n\n{rules}" if rules else ""))):
        (place / name).write_text(text, encoding="utf-8")       # in a folder only this account can open (mkdtemp)
    run = _Run(exe, _arguments(conversation_id, folder, kept, session, new, place, left), cwd=str(folder), env={
        "ANTHROPIC_API_KEY": "", "ANTHROPIC_BASE_URL": API, "ANTHROPIC_AUTH_TOKEN": "", "CLAUDE_CODE_OAUTH_TOKEN": "",
        "CLAUDE_CODE_API_KEY_HELPER_TTL_MS": str(24 * 3600 * 1000),
        # A question waits for a person. It gave up on one after a minute, and on a silent one after five.
        "MCP_TOOL_TIMEOUT": str(24 * 3600 * 1000), "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT": "0"})
    shared_memory.answers(conversation_id, run.ask)
    return run


def _content(blocks: list[dict]) -> list[dict]:
    """A message as antigravity.py puts it together, in the form the Messages API has."""
    out: list[dict] = []
    for b in blocks:
        if b["type"] == "image":
            out.append({"type": "image", "source": {"type": "base64", "media_type": b["mimeType"], "data": b["data"]}})
        elif b["type"] == "resource":
            out.append({"type": "text", "text": f"[Attached: {b['resource']['uri'].removeprefix('attachment:///')}]\n{b['resource']['text']}"})
        else:
            out.append({"type": "text", "text": b["text"]})
    return out


def run_turn(scheduler, job: dict, payload: dict) -> None:
    """The conversation workflow of kernel/scheduler.py, with Claude Code as the one that works."""
    from ..kernel.scheduler import _prompt_hook
    from ..models import spend
    turn_id, conversation_id = job["turn_id"], payload["conversation_id"]
    ctx = ToolContext(job_id=job["id"], turn_id=turn_id, conversation_id=conversation_id,
                      should_cancel=lambda: scheduler._cancelled(job["id"]))

    def fail(code: str, message: str, retryable: bool = True) -> None:
        turns.fail(turn_id, code, message, retryable)
        scheduler._finish(job["id"], "failed", error=code)

    folder = sessions.folder_for(conversation_id)
    if folder is None or not folder.is_dir():
        return fail("folder_gone", "This session's folder isn't there any more. Put it back, or start a session in another folder.", False)
    hooked = _prompt_hook(conversation_id, payload["text"])
    if hooked is not None and hooked.blocked:
        return fail("blocked_by_hook", f"A hook in this project refused this message: {hooked.reason}", False)
    if not PLAN_APPROVED and not _key():
        return fail("engine_no_key", NO_KEY)
    try:
        spend.check()
    except spend.LimitReached as exc:
        return fail("limit", str(exc))
    today = spend.summary()
    left = max(0.0001, today["allowed"] - today["spent"]) if today["limit"] else None

    row = engines.row(conversation_id) or {}
    with _lock:
        kept = _kept.setdefault(conversation_id, _Kept())
    session, new = row.get("session") or str(uuid.uuid4()), not row.get("session")
    if new:
        kept.earlier = antigravity._said_before(conversation_id)
    turn = _Turn(kept, folder, sessions.mode_for(conversation_id) or sessions.DEFAULT_MODE, ctx)
    shared_memory.working_on(conversation_id, turn_id)
    place = _place()
    try:
        turns.set_status(turn_id, "thinking")
        blocks = antigravity._message(kept, payload, folder, ctx, instructions=False)
        if hooked is not None and hooked.context:
            blocks.append({"type": "text", "text": "[From this project's hooks]\n" + "\n".join(hooked.context)})
        end = _follow(turn, conversation_id, folder, row, session, new, place, left, _content(blocks))
        if isinstance(end, McpError) and not new and "no conversation found" in str(end).lower():
            # Its own copy is gone (it clears them after a month). It is told what was said, and begins another.
            blocks.insert(0, {"type": "text", "text": "[This conversation so far, which you were not there for]\n" + antigravity._said_before(conversation_id)})
            end = _follow(turn, conversation_id, folder, row, str(uuid.uuid4()), True, place, left, _content(blocks))
    except engines.EngineError as exc:
        return fail("engine_unavailable", str(exc))
    finally:
        shared_memory.working_on(conversation_id, None)
        shutil.rmtree(place, ignore_errors=True)
    antigravity._settle(scheduler, job, payload, turn, end, fail, NAME, _in_words, close, "claude update")


def _follow(turn: _Turn, conversation_id: str, folder: Path, row: dict, session: str, new: bool, place: Path,
            left: "float | None", content: list[dict]) -> "dict | McpError":
    """Start it, send the message, and go along until it is done."""
    ctx = turn.ctx
    try:
        run = _start(conversation_id, folder, row, session, new, place, left)
        run.turn_id = ctx.turn_id
        with _lock:
            _running[conversation_id] = run
        run.say(content)
    except McpError as exc:
        shared_memory.take_back(conversation_id)
        return exc
    stopping, over = None, False
    try:
        while True:
            if stopping is None and (ctx.should_cancel() or turn.unasked):
                stopping = time.monotonic()
                try:
                    run.interrupt()
                except McpError:
                    pass
            if stopping is not None and time.monotonic() - stopping > STOP_TIMEOUT_S:
                return {"stopReason": "cancelled"}
            for note in steering.take(ctx.turn_id) if stopping is None and not over else ():
                run.say(note["text"])
                told.noted(ctx.turn_id, note["text"])
                turn.emit("turn.note", {"note_id": note["id"], "text": note["text"], "status": "delivered"})
            try:
                kind, what = run.inbox.get(timeout=0.2)
            except queue.Empty:
                continue
            if kind == "ended":
                return {} if over or stopping is not None else McpError(f"{NAME} has stopped ({run._why()})")
            if kind == "asked":
                arguments, answer = what
                _answer(answer, _STOPPED if stopping is not None else turn.may_it(arguments))
                continue
            if what.get("type") in ("stream_event", "assistant", "result"):
                # The model has answered, so it holds both keys by now: Anthropic's, and the one to Primnox's memory. Gone
                # before the first command it runs could look for them here.
                for name in ("key", "servers.json"):
                    (place / name).unlink(missing_ok=True)
            if what.get("type") == "system" and what.get("subtype") == "init":
                turn.live.session = str(what.get("session_id") or session)
                turn.live.options = [{"id": "model", "currentValue": what.get("model")}]
                engines.keep(conversation_id, ENGINE, session=turn.live.session)
            elif what.get("subtype") == "api_retry" and what.get("error") in ("authentication_failed", "billing_error", "oauth_org_not_allowed"):
                turn.problem = str(what["error"])               # it would try ten times, for minutes, and hear the same
                return {}
            if what.get("startup_failure_reason"):
                return McpError(" ".join(str(e) for e in what.get("errors") or []) or str(what["startup_failure_reason"]))
            turn.heard(what)
            if what.get("type") == "result":
                over = True
                run.finish()                                    # a note it hasn't read yet is still answered
    finally:
        shared_memory.take_back(conversation_id)
        with _lock:
            if _running.get(conversation_id) is run:
                del _running[conversation_id]
        run.close()
