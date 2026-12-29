"""Helpers: read-only sub-agents for Code (Claude Code's Explore/Task agents).

code_agent hands one to three self-contained questions ("where is a request
authenticated, and how does it get there?") to helpers that search and read
the project in their own context, at the same time, and report back. The
session's model gets the reports, not the twenty files read to write them, so
its own context stays on the task.

Helpers can only look: code_list, code_search, code_read. They cannot change
files, run commands or ask the user. Each step they take shows as a line in
the code_agent step, so the person sees what they are doing.

Named agents (Claude Code's subagents) are a project's own helpers, one
Markdown file each, with a description, the tools it may use, and its
instructions as the body:

    .primnox/agents/reviewer.md   or   .claude/agents/reviewer.md
    ---
    name: reviewer
    description: Reviews a change for bugs and missing tests
    tools: Read, Grep, Glob, Bash
    ---
    You review code. Report each problem with file:line ...

and the person's own, for every project, in <app data>/agents/. A named agent
with no tools line only looks. Tools beyond looking (edits, commands, the
browser, MCP tools) go through the same rules, hooks and approval as the
session's own calls, and plan mode still refuses edits.
"""
from __future__ import annotations

import contextvars
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from ..kernel.events import bus
from ..models import gateway
from ..tools.registry import ToolContext, get

TOOLS = ("code_map", "code_list", "code_search", "code_read")
# What a named agent may be given beyond looking. Each goes through
# tools/runtime.execute: rules, hooks, plan mode and the approval card.
ACTING = ("code_edit", "code_write", "code_run", "code_browser", "code_page")
MAX_TASKS = 3
MAX_STEPS = 10
MAX_STEPS_ACTING = 20
MAX_AGENTS = 50
AGENT_DIRS = (".primnox/agents", ".claude/agents")
MAX_RESULT_CHARS = 8000      # one tool result, as the helper reads it
MAX_REPORT_CHARS = 5000      # one helper's report, as the session's model reads it


@dataclass
class Agent:
    name: str
    description: str
    tools: tuple[str, ...] = TOOLS
    prompt: str = ""
    source: str = ""
    unknown_tools: list[str] = field(default_factory=list)
    # A saved model profile to try first (Settings › Models). A name that is
    # not one, such as Claude Code's "sonnet" or "inherit", means the session's.
    model: str | None = None

    @property
    def acts(self) -> bool:
        return any(t not in TOOLS for t in self.tools)


def _front_matter(text: str) -> tuple[dict, str]:
    """A small YAML subset: `key: value`, `key: [a, b]` and `key:` followed by
    `- item` lines. Enough for an agent file; anything else is ignored."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    head, body = text[3:end], text[end + 4:].lstrip("\n")
    meta: dict = {}
    key = None
    block: set[str] = set()
    for raw in head.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s*(.+)$", line)
        if item:
            # Only under a key that opened a block list (`tools:` then `- Read`).
            if key and isinstance(meta.get(key), list) and key in block:
                meta[key].append(item.group(1).strip().strip("\"'"))
            continue
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if not m:
            key = None
            continue
        key, value = m.group(1).lower(), m.group(2).strip()
        if not value:
            block.add(key)
        if value.startswith("[") and value.endswith("]"):
            meta[key] = [v.strip().strip("\"'") for v in value[1:-1].split(",") if v.strip()]
        elif value:
            meta[key] = value.strip("\"'")
        else:
            meta[key] = []
    return meta, body


def _agent_tools(raw) -> tuple[tuple[str, ...], list[str]]:
    from . import hooks
    if raw in (None, "", []):
        return TOOLS, []
    names = raw if isinstance(raw, list) else re.split(r"[,\s]+", str(raw))
    out: list[str] = []
    unknown: list[str] = []
    for n in names:
        n = n.strip()
        if not n:
            continue
        tool = hooks.canonical(n)
        if tool in TOOLS or tool in ACTING or tool.startswith("mcp__"):
            if tool not in out:
                out.append(tool)
        else:
            unknown.append(n)
    return tuple(out) or TOOLS, unknown


def helper_model() -> str | None:
    """The model profile plain helpers use, from the person's code_settings.json
    ("helperModel"), or None for the session's own."""
    try:
        from .hooks import _read, _user_file
        value = _read(_user_file()).get("helperModel")
    except Exception:                                               # noqa: BLE001
        return None
    return value.strip() if isinstance(value, str) and value.strip() else None


def _user_agents_dir() -> Path | None:
    try:
        from .. import paths
        return paths.root() / "agents"
    except RuntimeError:
        return None


def load_agents(folder: Path | str | None) -> dict[str, Agent]:
    """The named agents a session can use: the person's own, then the
    project's (which win on a shared name)."""
    dirs: list[tuple[Path, str, str]] = []
    mine = _user_agents_dir()
    if mine is not None:
        dirs.append((mine, "your agents", ""))
    try:
        from . import plugins
        dirs += plugins.agent_dirs()            # "<plugin>:<agent>"
    except Exception:  # pragma: no cover
        pass
    if folder is not None:
        dirs += [(Path(folder) / d, d, "") for d in AGENT_DIRS]
    found: dict[str, Agent] = {}
    for base, label, prefix in dirs:
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.md"))[:MAX_AGENTS]:
            try:
                text = path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            meta, body = _front_matter(text)
            name = re.sub(r"[^a-z0-9_-]+", "-", str(meta.get("name") or path.stem).strip().lower()).strip("-")
            if not name:
                continue
            name = prefix + name
            tools, unknown = _agent_tools(meta.get("tools"))
            desc = " ".join(str(meta.get("description") or "").split())[:300]
            model = str(meta.get("model") or "").strip() or None
            found[name] = Agent(name=name, description=desc or f"The {name} agent", tools=tools,
                                prompt=body.strip()[:20_000], source=f"{label}/{path.name}",
                                unknown_tools=unknown,
                                model=None if model in (None, "inherit", "default") else model)
    return found


def _tool_doc(tools: tuple[str, ...] = TOOLS) -> str:
    lines = []
    for name in tools:
        spec = get(name)
        if spec is None:
            continue
        params = ", ".join(f'"{k}"' + ("" if v.get("required") else " (optional)")
                           for k, v in (spec.parameters or {}).items())
        lines.append(f"- {name}: {spec.description} Arguments: {params or 'none'}.")
    return "\n".join(lines)


def _system(folder: str, task_no: int, total: int, agent: "Agent | None" = None, extra: str = "") -> str:
    others = f" You are helper {task_no} of {total}; the others have their own questions." if total > 1 else ""
    folder += extra                             # folders added to the session, named under its own
    if agent is not None:
        steps = MAX_STEPS_ACTING if agent.acts else MAX_STEPS
        can = ("You can look, and also use the other tools listed below; the user may be asked to "
               "approve some calls, and a refused call is final." if agent.acts else "You can only look.")
        return (
            f"You are \"{agent.name}\", a helper working on a code project for another assistant, who is "
            f"busy with the user's task.{others} The project folder is:\n  {folder}\n\n"
            f"{can} Call one tool per reply, written exactly like this:\n"
            '<tool name="code_search">{"pattern": "def login"}</tool>\n\n'
            f"Your tools:\n{_tool_doc(agent.tools)}\n\n"
            f"- At most {steps} tool calls. When you are done, reply with no tool call: that reply is "
            "your report, answer first, then evidence as file:line references, and what you changed if "
            "you changed anything. Under 400 words.\n\n"
            f"Your instructions:\n{agent.prompt or agent.description}"
        )
    return (
        "You are a helper looking through a code project for another assistant, who is busy "
        f"with the user's task.{others} The project folder is:\n  {folder}\n\n"
        "You can only look. Call one tool per reply, written exactly like this:\n"
        '<tool name="code_search">{"pattern": "def login"}</tool>\n\n'
        f"Your tools:\n{_tool_doc()}\n\n"
        "Rules:\n"
        f"- Be quick: at most {MAX_STEPS} tool calls. Search first, then read only what matters.\n"
        "- When you know enough, reply with no tool call. That reply is your report: the answer "
        "first, then the evidence as file:line references with a few words each. Under 300 "
        "words. No preamble, no offers, no advice nobody asked for.\n"
        "- If the project does not have what was asked for, say so plainly; do not guess."
    )


def _say(ctx: ToolContext, line: str) -> None:
    if not ctx.conversation_id:
        return
    try:
        bus.emit("code.output", {"job_id": ctx.job_id, "line": line},
                 conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
    except Exception:                                               # noqa: BLE001
        pass


def _step_line(name: str, args: dict) -> str:
    if name == "code_read":
        return f"Read {args.get('path', '')}"
    if name == "code_search":
        where = f" in {args['path']}" if args.get("path") not in (None, "", ".") else ""
        return f"Search “{args.get('pattern', '')}”{where}"
    if name == "code_list":
        return f"Find {args.get('pattern')}" if args.get("pattern") else f"List {args.get('path') or '.'}"
    return name


def _run_tool(name: str, args: dict, ctx: ToolContext, allowed: tuple[str, ...] = TOOLS) -> str:
    spec = get(name)
    if name not in allowed or spec is None:
        return f"[tool {name}] not available: a helper can only use {', '.join(allowed)}."
    errors = spec.validate(args)
    if errors:
        return f"[tool {name}] invalid arguments: " + "; ".join(errors)
    if name not in TOOLS:
        # Acting: the whole pipeline, as if the session itself had called it.
        from ..tools import runtime
        res = runtime.execute(name, args, ctx)
        out = str(res.get("output") or "")
        if len(out) > MAX_RESULT_CHARS:
            out = out[:MAX_RESULT_CHARS] + "\n… cut"
        return f"[tool {name}] {res.get('status', 'success')}: {res.get('summary', '')}\n{out}"
    # Looking: the project's deny rules and PreToolUse hooks still apply.
    from . import hooks, sessions
    try:
        gate = hooks.before_tool(name, args, sessions.folder_for(ctx.conversation_id), ctx.conversation_id)
    except Exception:                                               # noqa: BLE001
        gate = hooks.Gate()
    if gate.refusal:
        return f"[tool {name}] error: {gate.refusal}"
    if gate.must_ask:
        # An ask rule covers looking too: through the whole pipeline, which puts the question.
        from ..tools import runtime
        res = runtime.execute(name, args, ctx)
        return f"[tool {name}] {res.get('status', 'success')}: {res.get('summary', '')}\n{str(res.get('output') or '')[:MAX_RESULT_CHARS]}"
    try:
        res = spec.handler(args, ctx)
    except Exception as exc:                                        # noqa: BLE001
        return f"[tool {name}] failed: {exc}"
    out = str(res.get("output") or "")
    if len(out) > MAX_RESULT_CHARS:
        out = out[:MAX_RESULT_CHARS] + "\n… cut; read a narrower range if you need more"
    return f"[tool {name}] {res.get('status', 'success')}: {res.get('summary', '')}\n{out}"


# What one helper spent. Until 2026-12-21 every helper call passed `usage={}` and
# threw the count away: a Code turn that sent three helpers off reading showed
# only its own tokens, and nothing said what each helper cost.
_USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def _add_usage(spent: dict, step: dict) -> None:
    for key in _USAGE_FIELDS:
        spent[key] = spent.get(key, 0) + int(step.get(key) or 0)
    if step.get("cost_usd") is not None:
        spent["cost_usd"] = spent.get("cost_usd", 0.0) + float(step["cost_usd"])
    spent["model_calls"] = spent.get("model_calls", 0) + 1
    spent["model"] = step.get("model") or spent.get("model")


def total_usage(spent: "list[dict]") -> dict:
    out: dict = {}
    for one in spent:
        for key in (*_USAGE_FIELDS, "model_calls"):
            out[key] = out.get(key, 0) + int(one.get(key) or 0)
        if one.get("cost_usd") is not None:
            out["cost_usd"] = out.get("cost_usd", 0.0) + float(one["cost_usd"])
    return out


def _one(task: str, folder: str, ctx: ToolContext, no: int, total: int, agent: "Agent | None" = None,
         spent: "dict | None" = None) -> str:
    """One helper, with the project's SubagentStart and SubagentStop hooks either side of it."""
    from . import hooks
    kind = agent.name if agent else "helper"
    about = {"agent_type": kind, "agent_id": f"{ctx.turn_id or 'turn'}-{no}"}
    try:
        begun = hooks.run("SubagentStart", folder, {**about, "prompt": task}, name=kind,
                          session_id=ctx.conversation_id)
    except Exception:                                               # noqa: BLE001
        begun = hooks.Outcome()
    if begun.blocked:
        return f"(not started: {begun.reason})"
    if begun.context:
        task += "\n\nFrom this project's hooks:\n" + "\n".join(begun.context)
    report = _work(task, folder, ctx, no, total, agent, spent)
    hooks.tell("SubagentStop", folder, ctx.conversation_id, {**about, "last_message": report[:2000]}, name=kind)
    return report


def _work(task: str, folder: str, ctx: ToolContext, no: int, total: int, agent: "Agent | None" = None,
          spent: "dict | None" = None) -> str:
    from ..tools import runtime

    tag = f"[{no}{' ' + agent.name if agent else ''}] " if total > 1 else (f"[{agent.name}] " if agent else "")
    allowed = agent.tools if agent else TOOLS
    limit = MAX_STEPS_ACTING if agent and agent.acts else MAX_STEPS
    from . import dirs
    added = dirs.roots(ctx.conversation_id)
    extra = ("\nand, named by their full path, these folders:\n" + "\n".join(f"  {d}" for d in added)) if added else ""
    messages = [{"role": "system", "content": _system(folder, no, total, agent, extra)},
                {"role": "user", "content": task}]
    # Which model looks: the agent's own, else the one the person chose for
    # helpers (a small local model to read, say, while a stronger one edits).
    profile = (agent.model if agent and agent.model else None) or helper_model()
    model_kw = {"override_profile": profile} if profile else {}
    for step in range(limit + 1):
        if ctx.should_cancel():
            return "(stopped)"
        if step == limit:
            messages.append({"role": "user", "content": "[helper] No more tool calls. Report what you found now."})
        step_usage: dict = {}
        reply = "".join(gateway.stream_completion(messages, usage=step_usage, **model_kw)).strip()
        if spent is not None:
            _add_usage(spent, step_usage)
        calls = [] if step == limit else runtime.parse_calls(reply)
        if not calls:
            _say(ctx, f"{tag}Reported back")
            return reply[:MAX_REPORT_CHARS] or "(no report)"
        call = calls[0]
        messages.append({"role": "assistant", "content": reply})
        if call.get("malformed"):
            messages.append({"role": "user", "content": f"[tool error] That call could not be read "
                             f"({call['malformed']}). Write it as <tool name=\"…\">{{json}}</tool>."})
            continue
        args = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
        _say(ctx, f"{tag}{_step_line(call['name'], args)}")
        messages.append({"role": "user", "content": _run_tool(call["name"], args, ctx, allowed)})
    return "(no report)"


def run(tasks: list[str], folder: str, ctx: ToolContext,
        agents: "list[Agent | None] | None" = None) -> list[tuple[str, str]]:
    """Each task with its helper's report, in the order given. They run at once.
    `agents`, when given, names the agent for each task (None: a plain helper)."""
    return [(task, report) for task, report, _ in run_counted(tasks, folder, ctx, agents)]


def run_counted(tasks: list[str], folder: str, ctx: ToolContext,
                agents: "list[Agent | None] | None" = None) -> list[tuple[str, str, dict]]:
    """`run`, with what each helper spent: tokens, cache, cost and model calls."""
    pairs = [(t.strip(), (agents[i] if agents and i < len(agents) else None))
             for i, t in enumerate(tasks) if str(t).strip()][:MAX_TASKS]
    tasks = [t for t, _ in pairs]
    chosen = [a for _, a in pairs]
    spent: list[dict] = [{} for _ in tasks]
    if len(tasks) == 1:
        return [(tasks[0], _one(tasks[0], folder, ctx, 1, 1, chosen[0], spent[0]), spent[0])]
    # Each thread gets this call's context (the turn's effort level, its
    # model pin) as it stood when the helpers were started.
    with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="code-helper") as pool:
        futures = [pool.submit(contextvars.copy_context().run, _one, t, folder, ctx, i + 1, len(tasks), chosen[i],
                               spent[i])
                   for i, t in enumerate(tasks)]
        reports = []
        for f in futures:
            try:
                reports.append(f.result())
            except Exception as exc:                                # noqa: BLE001
                reports.append(f"(the helper failed: {exc})")
    return list(zip(tasks, reports, spent))


def as_text(found: list[tuple[str, str]]) -> str:
    if len(found) == 1:
        return found[0][1]
    return "\n\n".join(f"## Helper {i + 1}: {task}\n{report}" for i, (task, report) in enumerate(found))
