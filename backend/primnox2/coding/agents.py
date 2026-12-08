"""Helpers: read-only sub-agents for Code (Claude Code's Explore/Task agents).

code_agent hands one to three self-contained questions ("where is a request
authenticated, and how does it get there?") to helpers that search and read
the project in their own context, at the same time, and report back. The
session's model gets the reports, not the twenty files read to write them, so
its own context stays on the task.

Helpers can only look: code_list, code_search, code_read. They cannot change
files, run commands or ask the user. Each step they take shows as a line in
the code_agent step, so the person sees what they are doing.
"""
from __future__ import annotations

import contextvars
from concurrent.futures import ThreadPoolExecutor

from ..kernel.events import bus
from ..models import gateway
from ..tools.registry import ToolContext, get

TOOLS = ("code_list", "code_search", "code_read")
MAX_TASKS = 3
MAX_STEPS = 10
MAX_RESULT_CHARS = 8000      # one tool result, as the helper reads it
MAX_REPORT_CHARS = 5000      # one helper's report, as the session's model reads it


def _tool_doc() -> str:
    lines = []
    for name in TOOLS:
        spec = get(name)
        if spec is None:
            continue
        params = ", ".join(f'"{k}"' + ("" if v.get("required") else " (optional)")
                           for k, v in (spec.parameters or {}).items())
        lines.append(f"- {name}: {spec.description} Arguments: {params or 'none'}.")
    return "\n".join(lines)


def _system(folder: str, task_no: int, total: int) -> str:
    others = f" You are helper {task_no} of {total}; the others have their own questions." if total > 1 else ""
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


def _run_tool(name: str, args: dict, ctx: ToolContext) -> str:
    spec = get(name)
    if name not in TOOLS or spec is None:
        return f"[tool {name}] not available: a helper can only use {', '.join(TOOLS)}."
    errors = spec.validate(args)
    if errors:
        return f"[tool {name}] invalid arguments: " + "; ".join(errors)
    try:
        res = spec.handler(args, ctx)
    except Exception as exc:                                        # noqa: BLE001
        return f"[tool {name}] failed: {exc}"
    out = str(res.get("output") or "")
    if len(out) > MAX_RESULT_CHARS:
        out = out[:MAX_RESULT_CHARS] + "\n… cut; read a narrower range if you need more"
    return f"[tool {name}] {res.get('status', 'success')}: {res.get('summary', '')}\n{out}"


def _one(task: str, folder: str, ctx: ToolContext, no: int, total: int) -> str:
    from ..tools import runtime

    tag = f"[{no}] " if total > 1 else ""
    messages = [{"role": "system", "content": _system(folder, no, total)},
                {"role": "user", "content": task}]
    for step in range(MAX_STEPS + 1):
        if ctx.should_cancel():
            return "(stopped)"
        if step == MAX_STEPS:
            messages.append({"role": "user", "content": "[helper] No more tool calls. Report what you found now."})
        reply = "".join(gateway.stream_completion(messages, usage={})).strip()
        calls = [] if step == MAX_STEPS else runtime.parse_calls(reply)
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
        messages.append({"role": "user", "content": _run_tool(call["name"], args, ctx)})
    return "(no report)"


def run(tasks: list[str], folder: str, ctx: ToolContext) -> list[tuple[str, str]]:
    """Each task with its helper's report, in the order given. They run at once."""
    tasks = [t.strip() for t in tasks if str(t).strip()][:MAX_TASKS]
    if len(tasks) == 1:
        return [(tasks[0], _one(tasks[0], folder, ctx, 1, 1))]
    # Each thread gets this call's context (the turn's effort level, its
    # model pin) as it stood when the helpers were started.
    with ThreadPoolExecutor(max_workers=len(tasks), thread_name_prefix="code-helper") as pool:
        futures = [pool.submit(contextvars.copy_context().run, _one, t, folder, ctx, i + 1, len(tasks))
                   for i, t in enumerate(tasks)]
        reports = []
        for f in futures:
            try:
                reports.append(f.result())
            except Exception as exc:                                # noqa: BLE001
                reports.append(f"(the helper failed: {exc})")
    return list(zip(tasks, reports))


def as_text(found: list[tuple[str, str]]) -> str:
    if len(found) == 1:
        return found[0][1]
    return "\n\n".join(f"## Helper {i + 1}: {task}\n{report}" for i, (task, report) in enumerate(found))
