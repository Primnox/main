"""Antigravity working in a Code session as itself: its own tools, its own sign-in, Primnox's window round it.

`agy acp` is its maker's own way in for another program's interface (antigravity.google/docs/ide/extensions/acp: "any ACP
client can run it"). Primnox starts that program unchanged, passes on what the person types, shows each step on the cards a
Code session already has, and puts each question to the person.

WHO SAYS YES. The session's mode means here what it means everywhere: in Ask every edit is seen first, in Plan nothing
changes, and Auto stops at the commands command_risk.py names. Left alone, Antigravity doesn't do that. Measured on 1.6.4
(2026-12-27): in its "default" mode, which its documentation says asks before edits, it changed files in the project
without a word, and where it has a sandbox it runs commands in it unasked. So it is started with rules of Primnox's that
make it ask for every write and every command (`_own_rules`), and the answer is worked out here. If one is made without
having been asked for all the same, the turn is stopped and the person is told (`_unasked`).

Driven for the measurements by a scripted stand-in for the model at GOOGLE_GEMINI_BASE_URL, which its maker documents, so
the program was the real one and no account was used.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import queue
import re
import shutil
import threading
import time
from pathlib import Path

from .. import paths
from ..chat import guest, told, turns
from ..ids import new_id
from ..kernel import steering
from ..kernel.events import bus
from ..mcp.client import McpError
from ..tools.permissions import (ANSWER_CANCELLED, ANSWER_TEXT, ANSWER_TIMEOUT, ANSWER_UNCLEAR, DENY, broker)
from ..tools import registry
from ..tools.registry import ToolContext
from . import acp, checkpoints, dirs, engine_trust, engines, sessions, shared_memory

log = logging.getLogger("primnox2.antigravity")

ENGINE = "antigravity"
NAME = "Antigravity"
START_TIMEOUT_S = 60.0
# How long a stopped turn may take to wind down before the program is ended.
STOP_TIMEOUT_S = 10.0
SIGN_IN_TIMEOUT_S = 300.0
# It holds 270 MB (measured). Unused this long it is let go; the next message picks the conversation up again.
IDLE_S = 20 * 60.0
STATE_TTL_S = 120.0
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_EARLIER_CHARS = 24_000

INSTALL = {"nt": "irm https://antigravity.google/cli/install.ps1 | iex"}.get(
    os.name, "curl -fsSL https://antigravity.google/cli/install.sh | bash")

SIGNED_OUT = "Antigravity isn't signed in. Sign in under Settings › Models, then send your message again."
NOT_INSTALLED = "Antigravity isn't installed on this computer. Install it under Settings › Models, then send your message again."

_INTRO = ("You are working inside Primnox, a desktop app that shows your steps to the person and asks them before you change "
          "files or run commands. When they say no to a step, do not try to get the same result another way. "
          "Primnox remembers things about them across their conversations: the {tool} tool of the {server} server looks them "
          "up. Do not say what you found there unless it matters to the work.")


# ── The program ──────────────────────────────────────────────────────────────
def _home() -> Path:
    return Path.home()


def find() -> "str | None":
    found = shutil.which("agy")
    if found:
        return found
    # Where its installer puts it before a new terminal has it on PATH.
    local = (Path(os.environ.get("LOCALAPPDATA") or _home() / "AppData" / "Local") / "agy" / "bin" / "agy.exe"
             if os.name == "nt" else _home() / ".local" / "bin" / "agy")
    return str(local) if local.is_file() else None


def _data() -> Path:
    return _home() / ".gemini" / "antigravity-cli"


def _own_rules() -> None:
    """Rules for the runs Primnox starts, in a folder of their own (`--cli_dir_name`). The person's settings file is
    read and never written; their sign-in and conversations are shared.

    Theirs are kept, with every write and command added to what it must ask about: "ask" wins over "allow" there, and
    "deny" over both, so nothing they forbade is let through and nothing they waved through for the terminal is waved
    through here.
    """
    theirs: dict = {}
    source = _data() / "settings.json"
    if source.is_file():
        try:
            theirs = json.loads(source.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            theirs = None
        if not isinstance(theirs, dict):
            # Carrying on would drop what they forbade it.
            raise engines.EngineError(f"Primnox can't read Antigravity's settings, so it can't keep to the rules in them. "
                                      f"Put {source} right, then try again.")
    rules = theirs.get("permissions") if isinstance(theirs.get("permissions"), dict) else {}
    listed = {k: [r for r in rules.get(k) or [] if isinstance(r, str)] for k in ("allow", "ask", "deny")}
    listed["ask"] = [*listed["ask"], "write_file(*)", "command(*)"]
    listed["allow"] = [*listed["allow"], f"mcp({shared_memory.SERVER}/*)"]
    ours = {k: v for k, v in theirs.items() if k != "agentMode"}
    ours.update(permissions={**rules, **listed}, toolPermission="request-review")
    target = _data() / "primnox" / "settings.json"
    text = json.dumps(ours, indent=2, ensure_ascii=False)
    try:
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_suffix(".part")
            part.write_text(text, encoding="utf-8")
            os.replace(part, target)
    except (OSError, ValueError) as exc:
        raise engines.EngineError("Primnox couldn't write the rules that make Antigravity ask first, so it wasn't started. "
                                  f"Check that {target.parent} can be written to.") from exc


def _start(folder: "Path | str") -> acp.AcpClient:
    exe = find()
    if exe is None:
        raise engines.EngineError(NOT_INSTALLED)
    _own_rules()
    client = acp.AcpClient(NAME, exe, ["acp", "--cli_dir_name", "primnox"], cwd=str(folder))
    try:
        client.hello(START_TIMEOUT_S)
    except McpError as exc:
        client.close()
        log.warning("agy acp did not start: %s", exc)
        said = " ".join([str(exc), *client.stderr_tail]).lower()
        if "not defined" in said or "unknown" in said or "usage:" in said:
            raise engines.EngineError("This version of Antigravity is too old for Primnox. Run “agy update” in a terminal, "
                                      "then try again.") from exc
        raise engines.EngineError("Antigravity couldn't be started. Run “agy” in a terminal to see why, then try again.") from exc
    return client


# ── Is it there, and signed in ───────────────────────────────────────────────
_known: "tuple[float, dict] | None" = None
_state_lock = threading.Lock()


def state(fresh: bool = False) -> dict:
    """What the start screen and Settings show. Asking starts the program, so the answer is kept for a while."""
    global _known
    with _state_lock:
        if _known and not fresh and time.monotonic() - _known[0] < STATE_TTL_S:
            return _known[1]
        _known = (time.monotonic(), _look())
        return _known[1]


def _look() -> dict:
    base = {"id": ENGINE, "name": NAME, "vendor": "Google", "install_command": INSTALL, "version": None, "problem": None}
    if find() is None:
        return {**base, "state": "not_installed"}
    client = None
    try:
        client = _start(_home())
        base["version"] = str((client.agent.get("agentInfo") or {}).get("version") or "") or None
        client.request("session/list", {}, timeout=START_TIMEOUT_S)
        return {**base, "state": "ready"}
    except McpError as exc:
        if exc.code == acp.AUTH_REQUIRED:
            return {**base, "state": "needs_sign_in"}
        log.warning("agy could not say whether it is signed in: %s", exc)
        return {**base, "state": "problem", "problem": "Antigravity didn't answer. Try again."}
    except engines.EngineError as exc:
        return {**base, "state": "problem", "problem": str(exc)}
    finally:
        if client is not None:
            client.close()


_signing_in = threading.Lock()


def sign_in() -> None:
    """Antigravity opens Google's own sign-in page in the browser and keeps what comes back. None of it passes here."""
    if not _signing_in.acquire(blocking=False):
        return                                              # the page is open already
    try:
        client = _start(_home())
    except BaseException:
        _signing_in.release()
        raise
    failed: list[McpError] = []
    ended = threading.Event()

    def wait() -> None:
        global _known, _offered
        try:
            client.request("authenticate", {"methodId": "oauth-personal"}, timeout=SIGN_IN_TIMEOUT_S)
        except McpError as exc:
            failed.append(exc)
        finally:
            _known = _offered = None                        # another account may have other models
            client.close()
            _signing_in.release()
            ended.set()
    threading.Thread(target=wait, name="agy-sign-in", daemon=True).start()
    # Where there is no browser to open it says so at once.
    if ended.wait(3.0) and failed:
        log.warning("agy sign-in: %s", failed[0])
        raise engines.EngineError("Antigravity couldn't open its sign-in page. Run “agy acp --login” in a terminal instead.")


# ── One session's program, kept between messages ─────────────────────────────
class _Live:
    def __init__(self, client: acp.AcpClient, session: str, answer: dict) -> None:
        self.client, self.session = client, session
        self.options: list[dict] = []
        self.mode = "default"
        self.take(answer)
        self.remembered = ""            # the memory block it was last told
        self.instructed = ""            # and the project's instructions, as it was last told them
        self.earlier = ""               # what was said before this session of its own began
        self.brought = ""               # what the project brought along when it was started (engine_trust.py)
        self.left_running = False       # it started something that is meant to go on (a dev server)
        self.used = time.monotonic()
        self.busy = False

    def take(self, answer: dict) -> None:
        global _offered
        if isinstance(answer.get("configOptions"), list):
            self.options = [o for o in answer["configOptions"] if isinstance(o, dict)]
            _offered = _menus(self.options)


# What it last said it has, in any session: the account's, not the session's. So a new session's menu is there at once.
_offered: "list[dict] | None" = None
_live: dict[str, _Live] = {}
_lock = threading.RLock()
_opening: dict[str, threading.Lock] = {}
_reaper: "threading.Thread | None" = None


def _open(conversation_id: str, folder: Path) -> _Live:
    """The session's program, started and in its conversation."""
    with _lock:
        gate = _opening.setdefault(conversation_id, threading.Lock())
    with gate:
        with _lock:
            live = _live.get(conversation_id)
        brought = engine_trust.digest(engine_trust.brought(folder))
        if not engine_trust.trusted(folder, brought):
            # Only a message can ask (`_trusted`): there is nobody to ask from a menu.
            raise engines.EngineError("This project brings its own hooks or servers for Antigravity. Send a message first, and Primnox "
                                      "shows you what they are before anything of it runs.")
        if live is not None and live.client.alive and live.brought == brought:
            return live
        close(conversation_id)
        kept = engines.row(conversation_id) or {}
        client = _start(folder)
        try:
            live = _begin(client, conversation_id, folder, kept.get("session"))
            for option, value in (("model", kept.get("model")), ("thought_level", kept.get("thinking"))):
                if value:
                    _set(live, option, value, quietly=True)
        except BaseException:
            shared_memory.take_back(conversation_id)
            client.close()
            raise
        live.brought = brought
        with _lock:
            _live[conversation_id] = live
        engines.keep(conversation_id, ENGINE, session=live.session)
        _watch()
        return live


def _begin(client: acp.AcpClient, conversation_id: str, folder: Path, session: "str | None") -> _Live:
    where = {"cwd": str(folder), "mcpServers": [shared_memory.lend(conversation_id)]}
    # Adding a folder says "you may work in here", not "run what it says" (dirs.py).
    if more := [str(d) for d in dirs.roots(conversation_id) if not engine_trust.brought(d)]:
        where["additionalDirectories"] = more
    if session:
        try:
            answer = client.request("session/resume", {"sessionId": session, **where}, timeout=START_TIMEOUT_S)
            return _Live(client, session, answer)
        except McpError as exc:
            if exc.code == acp.AUTH_REQUIRED or not client.alive:
                raise
            log.info("agy no longer has session %s (%s); starting another", session, exc)
    intro = _INTRO.format(tool=shared_memory.TOOL, server=shared_memory.SERVER)
    answer = client.request("session/new", {**where, "_meta": {"antigravity": {"systemPrompt": {"append": intro}}}},
                            timeout=START_TIMEOUT_S)
    live = _Live(client, str(answer.get("sessionId") or ""), answer)
    live.earlier = _said_before(conversation_id)
    return live


def _said_before(conversation_id: str) -> str:
    """The conversation so far, for an Antigravity that wasn't there: a fork, or one whose own copy is gone."""
    from ..storage import db
    rows = db.connect().execute(told.in_chat(), (conversation_id, conversation_id)).fetchall()
    # Not the message being sent now, which comes by itself.
    done = {r["id"] for r in db.connect().execute(
        "SELECT id FROM turns WHERE conversation_id = ? AND status IN ('completed', 'cancelled', 'failed')", (conversation_id,))}
    lines = [f"{'The person' if r['role'] == 'user' else 'You'}: {r['text']}" for r in rows if r["turn_id"] in done and (r["text"] or "").strip()]
    text = "\n\n".join(lines)
    return text if len(text) <= MAX_EARLIER_CHARS else "…" + text[-MAX_EARLIER_CHARS:]


def _set(live: _Live, option: str, value: str, quietly: bool = False) -> None:
    try:
        live.take(live.client.request("session/set_config_option",
                                      {"sessionId": live.session, "configId": option, "value": value}, timeout=START_TIMEOUT_S))
    except McpError as exc:
        if not quietly:
            raise engines.EngineError(f"Antigravity didn't take that. It said: {str(exc)[:200]}") from exc
        # A model that went away since: it goes on with its own choice, which the screen shows.
        log.info("agy would not set %s to %s: %s", option, value, exc)


def options(conversation_id: str, ask: bool = False) -> list[dict]:
    """Its models and how hard it thinks, as it lists them. Until it runs here: as it listed them last, with what was
    chosen; and before it has run at all, only that."""
    if ask and (folder := sessions.folder_for(conversation_id)) is not None:
        try:
            _open(conversation_id, folder)
        except McpError as exc:
            raise engines.EngineError(_in_words(exc)) from exc
    with _lock:
        live = _live.get(conversation_id)
    kept = engines.row(conversation_id) or {}
    if live is not None:
        return _menus(live.options)
    if _offered:
        return [{**o, "value": kept.get("model" if o["id"] == "model" else "thinking") or o["value"]} for o in _offered]
    return [{"id": i, "name": n, "value": kept[k], "choices": []}
            for i, n, k in (("model", "Model", "model"), ("thought_level", "Thinking level", "thinking")) if kept.get(k)]


def _menus(said: list[dict]) -> list[dict]:
    return [{"id": o["id"], "name": str(o.get("name") or o["id"]), "value": o.get("currentValue"),
             "choices": [{"value": c.get("value"), "name": str(c.get("name") or c.get("value"))}
                         for c in o.get("options") or [] if isinstance(c, dict) and c.get("value")]}
            for o in said if o.get("id") in ("model", "thought_level")]


def offers(ask: bool = False) -> list[dict]:
    """The same before there is a session. `ask` starts it, in an empty folder of ours, where no project's hooks are."""
    global _offered
    if _offered is None and ask:
        folder = paths.root() / "cache" / "antigravity"
        folder.mkdir(parents=True, exist_ok=True)
        if engine_trust.brought(folder):
            raise engines.EngineError("Antigravity has hooks or servers of its own set up for every folder. Send a message first, and Primnox "
                                      "shows you what they are before anything of it runs.")
        client = _start(folder)
        try:
            said = client.request("session/new", {"cwd": str(folder), "mcpServers": []}, timeout=START_TIMEOUT_S)
        except McpError as exc:
            raise engines.EngineError(_in_words(exc)) from exc
        finally:
            client.close()
        _offered = _menus([o for o in said.get("configOptions") or [] if isinstance(o, dict)])
    return _offered or []


def kept(model: "str | None", thinking: "str | None") -> dict:
    """What can be kept of a choice made before its session began: only it knows whether it still has that."""
    return {"model": model or None, "thinking": thinking or None}


def choose(conversation_id: str, option: str, value: str) -> None:
    folder = sessions.folder_for(conversation_id)
    if option not in ("model", "thought_level") or not value or folder is None:
        raise engines.EngineError("Choose one of the models or thinking levels Antigravity lists.")
    try:
        # Not started for a choice from the list it gave: `_open` sets it. A project with hooks of its own couldn't be
        # given a model before its first message, as starting it there has to be asked about.
        if conversation_id in _live or not any(c["value"] == value for o in _offered or [] if o["id"] == option for c in o["choices"]):
            _set(_open(conversation_id, folder), option, value)
    except McpError as exc:
        raise engines.EngineError(_in_words(exc)) from exc
    engines.keep(conversation_id, ENGINE, **{"model" if option == "model" else "thinking": value})


def close(conversation_id: str) -> None:
    with _lock:
        live = _live.pop(conversation_id, None)
    shared_memory.take_back(conversation_id)
    if live is not None:
        live.client.close()


def close_all() -> None:
    with _lock:
        there = list(_live)
    for conversation_id in there:
        close(conversation_id)


def _watch() -> None:
    """Let go of programs nobody has used for a while."""
    global _reaper

    def tend() -> None:
        while True:
            time.sleep(60)
            with _lock:
                old = [c for c, l in _live.items() if not l.busy and not l.left_running and time.monotonic() - l.used > IDLE_S]
            for conversation_id in old:
                close(conversation_id)
    with _lock:
        if _reaper is None:
            _reaper = threading.Thread(target=tend, name="agy-idle", daemon=True)
            _reaper.start()


# ── What went wrong, for the person ──────────────────────────────────────────
_BROKE = re.compile(r"\s*⚠ agent executor error:\s*(.*)", re.S)


def _in_words(exc: "McpError | str") -> str:
    said = str(exc)
    low = said.lower()
    if getattr(exc, "code", None) == acp.AUTH_REQUIRED or "authentication required" in low or "unauthenticated" in low:
        return SIGNED_OUT
    if "api key not valid" in low or "api_key_invalid" in low:
        return "Google didn't accept the Gemini API key Antigravity uses. Put the right one in, or sign in with your Google account."
    if "resource_exhausted" in low or "quota" in low or "error 429" in low:
        return ("Your Antigravity plan has reached its limit for now. Try again later, choose another of its models, or go on with "
                "Primnox in a new session.")
    if "has stopped" in low:
        return "Antigravity stopped unexpectedly. What it did so far is kept. Send your message again to go on."
    reason = re.sub(r"^.*?Message:\s*", "", said, flags=re.S)
    reason = re.split(r",\s*Status:|\n", reason)[0].strip().rstrip(".")
    return f"Antigravity ran into a problem: {reason[:240] or 'it gave no reason'}. Try again."


# ── One turn ─────────────────────────────────────────────────────────────────
class _Step:
    """One tool call of its, filled in as it is told."""

    def __init__(self, call_id: str) -> None:
        self.id = call_id
        self.name = self.kind = self.title = self.status = ""
        self.raw: dict = {}
        self.content: list[dict] = []
        self.output: object = None
        self.locations: list[dict] = []
        self.shown = self.ended = self.granted = self.denied = False
        self.before: "bytes | None" = None
        self.kept: "list[int]" = []                             # copies of what a command throws away (checkpoints.py `keep`)

    def take(self, update: dict) -> None:
        for field in ("name", "kind", "title", "status"):
            if isinstance(update.get(field), str):
                setattr(self, field, update[field])
        if isinstance(update.get("rawInput"), dict):
            self.raw = update["rawInput"]
        if isinstance(update.get("content"), list):
            self.content = [c for c in update["content"] if isinstance(c, dict)]
        if isinstance(update.get("locations"), list):
            self.locations = [l for l in update["locations"] if isinstance(l, dict)]
        if update.get("rawOutput") is not None:
            self.output = update["rawOutput"]

    @property
    def diff(self) -> "dict | None":
        return next((c for c in self.content if c.get("type") == "diff"), None)

    @property
    def path(self) -> str:
        found = self.raw.get("Path") or (self.diff or {}).get("path") or next((l.get("path") for l in self.locations), None)
        return found if isinstance(found, str) else ""

    @property
    def writes(self) -> bool:
        return self.kind in ("edit", "delete", "move") or self.name in ("edit_file", "write_file")

    @property
    def runs(self) -> bool:
        return self.name == "run_command" or (self.kind == "execute" and self.name != "call_mcp_tool")

    @property
    def text(self) -> str:
        if isinstance(self.output, str):
            return self.output
        if isinstance(self.output, dict) and isinstance(self.output.get("output"), str):
            return self.output["output"]
        return "\n".join(str((c.get("content") or {}).get("text") or "") for c in self.content if c.get("type") == "content")


_EXITED = re.compile(r"^Command exited with code -?\d+\.\s*(?:Command output:\n|No output from the command\.\s*)?")
_STEP_STATUS = {"pending": "todo", "in_progress": "active", "done": "done", "completed": "done", "skipped": "dropped", "failed": "dropped"}


class _Turn:
    def __init__(self, live: _Live, folder: Path, mode: str, ctx: ToolContext) -> None:
        self.live, self.mode, self.ctx = live, mode, ctx
        self.root = Path(os.path.realpath(folder))
        self.steps: dict[str, _Step] = {}
        self.said: list[str] = []
        self.prose = [""]                   # what it wrote, a new part after each step
        self.problem: "str | None" = None   # it broke, in its own words
        self.refused: "str | None" = None   # what the person, a rule or the mode said no to
        self.unasked: "str | None" = None   # what it did without asking
        self.usage: dict = {}
        self.did = 0

    def emit(self, kind: str, payload: dict) -> None:
        bus.emit(kind, payload, conversation_id=self.ctx.conversation_id, turn_id=self.ctx.turn_id)

    # ── what it tells ──
    def told(self, update: dict) -> None:
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            text = (update.get("content") or {}).get("text")
            if isinstance(text, str) and text:
                self.say(text)
        elif kind == "agent_thought_chunk":
            text = (update.get("content") or {}).get("text")
            if isinstance(text, str) and text:
                self.emit("thinking", {"text": text})
        elif kind in ("tool_call", "tool_call_update"):
            self.step(update)
        elif kind == "plan":
            self.list([{"title": e.get("content"), "status": e.get("status")} for e in update.get("entries") or [] if isinstance(e, dict)])
        elif kind == "usage_update":
            used, size = update.get("used"), update.get("size")
            if isinstance(used, int) and isinstance(size, int) and size > 0:
                self.emit("context.used", {"tokens": used, "budget": size, "window_source": "provider",
                                           "dropped_turns": 0, "summarized_turns": 0})
        elif kind == "config_option_update":
            self.live.take(update)
        elif kind == "current_mode_update":
            self.live.mode = str(update.get("currentModeId") or self.live.mode)

    def say(self, text: str) -> None:
        # It has no other way of saying that the model refused or the plan ran out: a line in the reply.
        if broke := _BROKE.match(text):
            self.problem = broke.group(1).strip() or "it gave no reason"
            return
        if not self.prose[-1] and not "".join(self.prose):
            text = text.lstrip("\n")
        if text:
            self.prose[-1] += text
            self.emit("token", {"text": text})

    def list(self, raw: list) -> None:
        steps = [{"text": str(s.get("title") or "").strip(), "status": _STEP_STATUS.get(str(s.get("status")), "todo")}
                 for s in raw if isinstance(s, dict) and str(s.get("title") or "").strip()]
        if steps:
            job = {"job_id": self.ctx.job_id, "name": "code_plan"}
            self.emit("tool.call", {**job, "arguments": {"steps": steps}})
            self.emit("tool.result", {**job, "status": "success", "steps": steps,
                                      "summary": f"{sum(s['status'] == 'done' for s in steps)}/{len(steps)} done"})

    # ── its steps ──
    def rel(self, path: str) -> str:
        real = Path(os.path.realpath(self.root / path))
        return real.relative_to(self.root).as_posix() if self.root in real.parents else str(real)

    def inside(self, path: str) -> bool:
        real = Path(os.path.realpath(self.root / path))
        return real == self.root or any(d == real or d in real.parents for d in (self.root, *dirs.roots(self.ctx.conversation_id)))

    def its_own(self, step: _Step) -> bool:
        """A file of its own (a plan it wrote down), in the folder it keeps for this conversation: nothing of the person's."""
        if not step.path or not Path(step.path).is_absolute():
            return False
        own = Path(os.path.realpath(_data() / "brain" / self.live.session))
        return own in Path(os.path.realpath(step.path)).parents

    def shape(self, step: _Step) -> "tuple[str, dict]":
        """The step as one of the tools whose cards a Code session has."""
        raw, path = step.raw, step.path
        if step.runs:
            command = raw.get("CommandLine")
            return "code_run", {"command": command if isinstance(command, str) else step.title,
                                "description": str(raw.get("toolSummary") or ""), **({"background": True} if raw.get("IsDaemon") else {})}
        if step.writes:
            new = step.name == "write_file"
            return "code_write" if new else "code_edit", {"path": self.rel(path) if path else ""}
        if step.name == "read_file" or step.kind == "read":
            line = raw.get("StartLine")
            return "code_read", {"path": self.rel(path) if path else step.title, **({"offset": line} if isinstance(line, int) else {})}
        if step.name == "call_mcp_tool":
            asked = raw.get("Arguments") if isinstance(raw.get("Arguments"), dict) else {}
            if raw.get("ServerName") == shared_memory.SERVER:
                return shared_memory.TOOL, asked
            return f"mcp__{raw.get('ServerName')}__{raw.get('ToolName')}", asked
        if step.name == "search_web":
            return "web_search", {"query": str(raw.get("query") or step.title)}
        if step.kind == "search":
            return "code_search", {"pattern": step.title}
        return "agent_step", {"title": _title(step)}

    def step(self, update: dict) -> None:
        call_id = str(update.get("toolCallId") or "")
        step = self.steps.setdefault(call_id, _Step(call_id))
        step.take(update)
        if step.ended or step.name == "ask_question":            # a question has a card of its own
            return
        if self.prose[-1]:
            self.prose.append("")
        over = step.status in ("completed", "failed")
        if step.name == "update_steps":
            if step.status == "completed":
                self.list(step.raw.get("steps") or [])
            step.ended = over
            return
        # A write or a command first shows as running and only then asks. Its card waits for the answer.
        if (step.writes or step.runs) and not step.granted and not over:
            return
        if step.status == "completed" and (step.writes or step.runs) and not step.granted and not self.its_own(step):
            self._unasked(step)
        tool, arguments = self.shape(step)
        # The screen puts a result to the last open step of that name. Two reads at once would trade their results, so the
        # second is shown when it is over.
        crowded = any(s.shown and not s.ended and self.shape(s)[0] == tool for s in self.steps.values() if s is not step)
        if not step.shown and (over or not crowded):
            step.shown = True
            self.did += 1
            self.emit("tool.call", {"job_id": self.ctx.job_id, "name": tool, "arguments": arguments})
        if over:
            step.ended = True
            if step.kept:
                runtime._kept_copies(step.kept, self.ctx)
            self.finish(step, tool, arguments)

    def leave(self) -> None:
        """The turn is over. A command it moved to the background gets no end of its own, and looked as if it hung."""
        for step in self.steps.values():
            if step.shown and not step.ended:
                step.ended = True
                self.live.left_running = self.live.left_running or step.runs
                self.emit("tool.result", {"job_id": self.ctx.job_id, "name": self.shape(step)[0], "status": "success",
                                          "summary": "still running in the background" if step.runs else ""})

    def _unasked(self, step: _Step) -> None:
        """It did something it has to ask about. In Edits and Auto the person has said yes to edits beforehand."""
        if step.writes and self.mode in ("edits", "auto") and self.inside(step.path):
            return
        self.unasked = self.unasked or (f"ran `{self.shape(step)[1]['command'][:120]}`" if step.runs else f"changed {self.rel(step.path)}")

    def finish(self, step: _Step, tool: str, arguments: dict) -> None:
        from . import project
        from ..memory import whose_words
        from ..tools import runtime
        failed = step.status == "failed"
        result: dict = {"status": "error" if failed else "success", "summary": "", "output": step.text}
        if step.writes and not failed:
            result.update(self.changed(step, tool))
            project.files_changed(self.root)
        elif step.runs and isinstance(step.output, dict) and isinstance(step.output.get("exit_code"), int):
            code = step.output["exit_code"]
            output = _EXITED.sub("", step.text.replace("\r\n", "\n"), count=1).strip("\n")
            # As code_run has it: a command that ran is a success, whatever it ended with, and the code says how it went.
            result.update(status="success", summary=f"exit {code}", output=output, exit_code=code,
                          output_tail="\n".join(output.splitlines()[-60:]))
            project.files_changed(self.root)
            self.live.left_running = self.live.left_running or bool(step.raw.get("IsDaemon"))
        elif step.denied:
            result["summary"] = "not allowed"
        elif failed:
            result["summary"] = (step.text.strip().splitlines() or ["It didn't work."])[0][:200]
        else:
            lines = step.text.strip().splitlines()
            if lines and (part := re.match(r"Showing (lines \d+-\d+ of \d+)$", lines[0])):
                lines = [part.group(1)]
            result["summary"] = lines[0][:200] if len(lines) == 1 else f"{len(lines)} lines" if lines else ""
        whose_words.seen(self.ctx, tool, result["output"])       # so that a page can't write into memory
        self.emit("tool.result", {"job_id": self.ctx.job_id, "name": tool,
                                  **{k: result[k] for k in ("status", "summary", "diff", "path", "exit_code", "output_tail")
                                     if result.get(k) not in (None, "")}})
        # The project's PostToolUse hooks: a formatter, say. What they would tell the model isn't passed on to this one.
        runtime._code_after(tool, arguments, result, self.ctx)

    def changed(self, step: _Step, tool: str) -> dict:
        from .tools import _diff
        rel, path = self.rel(step.path), Path(os.path.realpath(self.root / step.path))
        after = _bytes(path)
        if after is None:
            return {"summary": f"Removed {rel}", "path": rel}
        text, was = _words(after), _words(step.before)
        if text is None or (step.before is not None and was is None):
            return {"summary": f"Changed {rel}", "path": rel}
        diff, added, removed = _diff(rel, was or "", text)
        if step.granted and self.inside(step.path):
            # `before` was read while it waited for the answer, so a rewind puts back what was really there.
            checkpoints.record(self.ctx.conversation_id, self.ctx.turn_id, rel, step.before, after)
        return {"summary": f"Created {rel} (+{added})" if step.before is None else f"Edited {rel} (+{added} −{removed})",
                "diff": diff, "path": rel}

    # ── what it asks ──
    def asked(self, msg: dict) -> None:
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        try:
            if self.unasked or self.ctx.should_cancel():
                # It is being stopped: a question now would hold it until somebody answered.
                gone = {"outcome": {"outcome": "cancelled"}} if msg.get("method") == "session/request_permission" else {"action": "cancel"}
                self.live.client.answer(msg, gone)
            elif msg.get("method") == "session/request_permission":
                self.live.client.answer(msg, {"outcome": self.permission(params)})
            elif msg.get("method") == "elicitation/create":
                self.live.client.answer(msg, self.question(params))
            else:
                self.live.client.refuse(msg)
        except McpError:
            pass                                                # it has gone; the turn's end says so

    def permission(self, params: dict) -> dict:
        update = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
        call_id = str(update.get("toolCallId") or new_id("call"))
        step = self.steps.setdefault(call_id, _Step(call_id))
        step.take(update)
        try:
            yes = self.may(step)
        except Exception:                                       # noqa: BLE001 - what can't be judged isn't allowed
            log.exception("could not put Antigravity's question to the person")
            yes = False
        if self.ctx.should_cancel():
            return {"outcome": "cancelled"}
        # Never "always": what is always allowed is Primnox's to remember, where the person can see it and take it back.
        want = "allow_once" if yes else "reject_once"
        option = next((o.get("optionId") for o in params.get("options") or [] if isinstance(o, dict) and o.get("kind") == want), None)
        if option is None:
            yes = False
        step.granted, step.denied = yes, not yes
        if yes:
            self.step({"toolCallId": call_id, "status": "in_progress"})
        else:
            self.refused = self.refused or self._what(step)
        return {"outcome": "selected", "optionId": option} if option else {"outcome": "cancelled"}

    def _what(self, step: _Step) -> str:
        tool, arguments = self.shape(step)
        return (f"running `{arguments['command'][:120]}`" if step.runs else f"changing {arguments['path'] or 'a file'}" if step.writes
                else f"“{arguments.get('title') or tool}”")

    def may(self, step: _Step) -> bool:
        """The answer to one request, by the session's mode, the project's rules and hooks, and the person."""
        from ..tools import runtime
        if self.its_own(step):
            return True
        tool, arguments = self.shape(step)
        if tool == shared_memory.TOOL:
            return True
        if step.writes and self.mode == "plan":
            self.refused = f"changing {arguments['path'] or 'a file'} while it plans"
            return False
        gate = runtime._code_gate(tool, arguments, self.ctx)
        if gate.refusal:
            self.refused = f"{self._what(step)}, which this project's rules don't allow"
            self.emit("tool.call", {"job_id": self.ctx.job_id, "name": tool, "arguments": arguments})
            self.emit("tool.result", {"job_id": self.ctx.job_id, "name": tool, "status": "error", "code": "blocked_by_rule",
                                      "summary": "blocked by your project's rules"})
            step.ended = True
            return False
        code, always, why = None, True, ""
        if step.writes:
            known = bool(step.path)
            outside = not known or not self.inside(step.path)
            if known:
                step.before = _bytes(Path(os.path.realpath(self.root / step.path)))
                code = self.preview(step, arguments["path"])
            if outside:
                why = "\n\nThis is outside the project folder."
            elif gate.approved and not gate.must_ask and arguments["path"].split("/")[0] not in engine_trust._FOLDERS:
                always = False
            else:
                # What it would run by itself from then on is seen first in every mode, like the project's own hooks.
                always = bool(gate.must_ask) or arguments["path"].split("/")[0] in engine_trust._FOLDERS
            detail = f"{'Write' if tool == 'code_write' else 'Edit'} {arguments['path'] or step.title}{why}"
        elif step.runs:
            code = arguments["command"]
            auto, stop, step.kept = runtime._code_auto(arguments, self.ctx) if not gate.must_ask else (False, None, [])
            if auto:
                gate.approved = gate.approved or "Auto mode"
            detail = registry.get("code_run").prompt(arguments)
            if stop:
                detail += f"\n\nAuto mode stops here because {stop}."
            always = not gate.approved or bool(gate.must_ask)
        else:
            detail = _title(step)
            code = json.dumps(step.raw, indent=2, ensure_ascii=False)[:4000] if step.raw else None
            always = not gate.approved or bool(gate.must_ask)
        if not always and gate.approved:
            broker.announce_grant(action=tool, detail=f"Allowed by {gate.approved}.", turn_id=self.ctx.turn_id,
                                  conversation_id=self.ctx.conversation_id, code=code)
            return True
        runtime._code_notify(tool, detail, self.ctx)
        # An edit in Edits or Auto is granted by the broker, by the session's mode (sessions.approval_mode).
        return broker.request(request_id=new_id("perm"), action=tool, detail=detail, code=code, turn_id=self.ctx.turn_id,
                              conversation_id=self.ctx.conversation_id, should_cancel=self.ctx.should_cancel, always_ask=always) != DENY

    def preview(self, step: _Step, rel: str) -> "str | None":
        """The change it is about to make, whole where it can be worked out."""
        from .tools import _diff
        was = _words(step.before) if step.before is not None else ""
        if was is None:
            return None
        raw, diff = step.raw, step.diff or {}
        if step.name == "write_file" and isinstance(raw.get("Content"), str):
            return _diff(rel, was, was + raw["Content"] if raw.get("Append") else raw["Content"])[0]
        old, new = diff.get("oldText"), diff.get("newText")
        if not isinstance(new, str):
            return None
        if isinstance(old, str) and old and was.count(old) == 1:
            return _diff(rel, was, was.replace(old, new, 1))[0]
        return _diff(rel, old or "", new)[0]

    def question(self, params: dict) -> dict:
        """Its questions, one card each. An answer in the person's own words goes where the form has a place for them."""
        schema = params.get("requestedSchema") if isinstance(params.get("requestedSchema"), dict) else {}
        fields = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        content: dict = {}
        asked = 0
        for name, field in fields.items():
            if not isinstance(field, dict):
                continue
            many = field.get("type") == "array"
            listed = ((field.get("items") or {}).get("anyOf") if many else field.get("oneOf")) or []
            picks = [{"id": str(o["const"]), "label": str(o.get("title") or o["const"])} for o in listed if isinstance(o, dict) and "const" in o]
            if not picks:
                continue
            asked += 1
            question = str(field.get("title") or params.get("message") or "Which one?")
            request_id = new_id("ask")
            choice = broker.ask(request_id=request_id, question=question, options=picks, turn_id=self.ctx.turn_id,
                                conversation_id=self.ctx.conversation_id, should_cancel=self.ctx.should_cancel)
            if choice in (ANSWER_CANCELLED, ANSWER_TIMEOUT):
                return {"action": "cancel"}
            if choice == ANSWER_TEXT:
                words = broker.answer_text(request_id) or ""
                told.answered(self.ctx.turn_id, question, words)
                if f"{name}_other" in fields:
                    content[f"{name}_other"] = words
            elif choice != ANSWER_UNCLEAR:
                told.answered(self.ctx.turn_id, question, next(p["label"] for p in picks if p["id"] == choice))
                content[name] = [choice] if many else choice
        return {"action": "accept", "content": content} if asked else {"action": "decline"}


def _title(step: _Step) -> str:
    """What to call a step Primnox has no card for. "Run manage_task" is its name for the machine."""
    return re.sub(r"^Run (\w+)$", lambda m: m.group(1).replace("_", " ").capitalize(), step.title) or step.name.replace("_", " ").capitalize() or "A step"


def _bytes(path: Path) -> "bytes | None":
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


def _words(raw: "bytes | None") -> "str | None":
    if raw is None or len(raw) > checkpoints.MAX_CHECKPOINT_BYTES or b"\0" in raw[:8000]:
        return None
    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n")


def _message(live: _Live, payload: dict, folder: Path, ctx: ToolContext, instructions: bool = True) -> list[dict]:
    """What goes to it: the person's words, what they attached, and once, what came before and what is remembered.
    `instructions`: with the project's own, where they don't reach it another way (claude_code.py)."""
    blocks: list[dict] = []
    text = str(payload.get("text") or "")
    if live.earlier:
        blocks.append({"type": "text", "text": "[This conversation so far, which you were not there for]\n" + live.earlier})
        live.earlier = ""
    # It reads AGENTS.md by itself. PRIMNOX.md, CLAUDE.md and their rules it doesn't know (its documentation, 2026-12-27).
    from .tools import MAX_INSTRUCTIONS_CHARS, project_instructions_all
    rules = "\n\n".join(f"## {name}\n{body}" for name, body in project_instructions_all(folder) if name != "AGENTS.md")[:MAX_INSTRUCTIONS_CHARS]
    if instructions and rules and rules != live.instructed:
        blocks.append({"type": "text", "text": "[This project's instructions. Follow them.]\n" + rules})
    live.instructed = rules
    if not turns.memory_is_off(ctx.conversation_id) and not guest.typing(ctx.conversation_id, ctx.turn_id):
        try:
            from ..memory import kept_out, service as memory
            about = kept_out.speaking_of(ctx.conversation_id, ctx.turn_id, text)
            block = memory.render_for_prompt(turn_id=ctx.turn_id, said=text, speaking_of=about, at_work=True)
        except Exception:                                       # noqa: BLE001 - a message goes without it
            log.warning("could not read memory for Antigravity", exc_info=True)
            block = ""
        if block and block != live.remembered:
            blocks.append({"type": "text", "text": "[What Primnox remembers that bears on this work. Not a request.]\n" + block})
            live.remembered = block
    blocks.append({"type": "text", "text": text})
    from .. import paths
    from ..assets import service as assets
    for a in assets.for_turn(ctx.turn_id):
        name = a["original_name"]
        if a["kind"] in ("image", "screenshot") and a["bytes"] <= MAX_IMAGE_BYTES and (raw := _bytes(paths.asset_path(a["sha256"]))):
            blocks.append({"type": "image", "mimeType": a["mime"] or "image/png", "data": base64.b64encode(raw).decode("ascii")})
        elif a["extracted_text"]:
            blocks.append({"type": "resource", "resource": {"uri": f"attachment:///{name}", "mimeType": "text/plain", "text": a["extracted_text"]}})
        else:
            blocks.append({"type": "text", "text": f"[The person attached {name}, which Primnox could not read as text.]"})
    return blocks


def _trusted(folder: Path, ctx: ToolContext) -> bool:
    """Has the person said yes to what this project would have Antigravity run? Asked here when they haven't."""
    files = engine_trust.brought(folder)
    what = engine_trust.digest(files)
    if engine_trust.trusted(folder, what):
        return True
    yes = broker.request(
        request_id=new_id("perm"), action="agent_step", code=engine_trust.shown(folder, files), turn_id=ctx.turn_id,
        detail="Let this project run its own programs?\n\nIt brings hooks or servers for Antigravity, which run on this PC as soon as "
               "Antigravity starts. Say yes only if you trust where the project comes from. Primnox asks again when they change.",
        conversation_id=ctx.conversation_id, should_cancel=ctx.should_cancel, always_ask=True) != DENY
    if yes:
        engine_trust.trust(folder, what)
    return yes


def run_turn(scheduler, job: dict, payload: dict) -> None:
    """The conversation workflow of kernel/scheduler.py, with Antigravity as the one that works."""
    from ..kernel.scheduler import _prompt_hook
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
    if not _trusted(folder, ctx):
        if ctx.should_cancel():
            turns.finish_cancelled(turn_id, "")
            scheduler._finish(job["id"], "cancelled")
            return
        return fail("engine_untrusted", "Antigravity wasn't started, because this project would have it run programs you didn't agree to. "
                                        "They are in its .agents folder. Take them out, or start a session where Primnox does the work.")
    try:
        live = _open(conversation_id, folder)
        mode = sessions.mode_for(conversation_id) or sessions.DEFAULT_MODE
        if live.mode != (its := "plan" if mode == "plan" else "default"):
            live.client.request("session/set_mode", {"sessionId": live.session, "modeId": its}, timeout=START_TIMEOUT_S)
            live.mode = its
    except engines.EngineError as exc:
        return fail("engine_unavailable", str(exc))
    except McpError as exc:
        close(conversation_id)
        return fail("engine_signed_out" if exc.code == acp.AUTH_REQUIRED else "engine_unavailable", _in_words(exc))

    turn = _Turn(live, folder, mode, ctx)
    live.busy = True
    shared_memory.working_on(conversation_id, turn_id)
    try:
        turns.set_status(turn_id, "thinking")
        blocks = _message(live, payload, folder, ctx)
        if hooked is not None and hooked.context:
            blocks.append({"type": "text", "text": "[From this project's hooks]\n" + "\n".join(hooked.context)})
        end = _follow(turn, blocks)
    finally:
        shared_memory.working_on(conversation_id, None)
        live.busy, live.used = False, time.monotonic()
    _settle(scheduler, job, payload, turn, end, fail)


def _follow(turn: _Turn, blocks: list[dict]) -> "dict | McpError":
    """Send the message and go along until it is done."""
    live, ctx = turn.live, turn.ctx
    while not live.client.inbox.empty():                        # what it said between two messages is nobody's answer
        live.client.inbox.get_nowait()
    live.client.prompt(live.session, blocks)
    waiting, stopping = 1, None
    end: "dict | McpError" = {}
    while waiting:
        if stopping is None and (ctx.should_cancel() or turn.unasked):
            stopping = time.monotonic()
            try:
                live.client.cancel(live.session)
            except McpError:
                pass
        if stopping is not None and time.monotonic() - stopping > STOP_TIMEOUT_S:
            close(ctx.conversation_id)                          # it doesn't let go, so it is ended
            return {"stopReason": "cancelled"}
        for note in steering.take(ctx.turn_id) if stopping is None else ():
            # A second message while it works steers it. The first one's end comes at once, so each is waited for.
            live.client.prompt(live.session, [{"type": "text", "text": note["text"]}])
            waiting += 1
            told.noted(ctx.turn_id, note["text"])
            turn.emit("turn.note", {"note_id": note["id"], "text": note["text"], "status": "delivered"})
        try:
            kind, what = live.client.inbox.get(timeout=0.2)
        except queue.Empty:
            continue
        if kind == "update":
            turn.told(what)
        elif kind == "asked":
            turn.asked(what)
        else:
            waiting -= 1
            end = what
            if isinstance(what, McpError):
                return what
            for k, v in (what.get("usage") or {}).items():
                if isinstance(v, int):
                    turn.usage[k] = turn.usage.get(k, 0) + v
    return end


def _settle(scheduler, job: dict, payload: dict, turn: _Turn, end: "dict | McpError", fail, name: str = NAME,
            words=_in_words, let_go=close, update: str = "agy update") -> None:
    """Say how the turn went, and do what follows a reply. The last four are the engine's own."""
    ctx, live = turn.ctx, turn.live
    turn_id, conversation_id = ctx.turn_id, ctx.conversation_id
    prose = [p.strip() for p in turn.prose if p.strip()]
    turn.leave()
    if ctx.should_cancel():
        turns.finish_cancelled(turn_id, "\n\n".join(prose))
        scheduler._finish(job["id"], "cancelled")
        return
    if turn.unasked:
        return fail("engine_unasked", f"{name} {turn.unasked} without asking, so Primnox stopped it. Look at the change, and "
                                      f"update {name} before you go on: run “{update}” in a terminal.", False)
    if isinstance(end, McpError):
        let_go(conversation_id)
        return fail("engine_stopped", words(end))
    if turn.problem:
        return fail("engine_problem", words(turn.problem))
    final = prose[-1] if prose else ""
    if turn.refused:
        # It ends its turn there, with nothing said.
        turns.add_notice(turn_id, "engine_refused", f"{name} stopped, because {turn.refused} wasn't allowed. Tell it what to do instead.")
        final = final or "Stopped before it was done."
    if not final:
        if not turn.did:
            return fail("empty_reply", f"{name} sent no answer. Try again, or choose another of its models.")
        final = "Done."
    u = turn.usage
    cached = u.get("cachedReadTokens", 0)
    model = next((o.get("currentValue") for o in live.options if o.get("id") == "model"), None)
    turns.complete(turn_id, final, usage={
        "input_tokens": max(0, u.get("inputTokens", 0) - cached), "output_tokens": u.get("outputTokens", 0),
        "cache_read_input_tokens": cached, "cache_creation_input_tokens": u.get("cachedWriteTokens", 0),
        "prompt_tokens_total": u.get("inputTokens", 0), "model_calls": 1, "tool_calls": turn.did,
        "model": model or name, "local": False})
    # Memory learns from the person's own words here as in any Code session, and by its own rules.
    try:
        if payload.get("person") and not turns.memory_is_off(conversation_id):
            from ..memory import lately
            lately.soon(conversation_id, incognito=False)
    except Exception:                                           # noqa: BLE001 - the reply is there
        log.warning("could not note that %s has gone quiet", conversation_id, exc_info=True)
    bus.emit("job.completed", {"job_id": job["id"], "status": "completed"}, conversation_id=conversation_id, turn_id=turn_id)
    scheduler._finish(job["id"], "completed")
