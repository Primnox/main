"""Looking back at how Code was used: /insights and /fewer-permission-prompts.

Counted from the app's own record of sessions, on this machine and without a
model, so it costs nothing and nothing leaves.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from ..storage import db
from . import checks, hooks, sessions

MAX_EVENTS = 200_000
TOOL_WORDS = {"code_read": "Read files", "code_search": "Search", "code_list": "List files", "code_map": "Map the project",
              "code_edit": "Edit files", "code_write": "Write files", "code_run": "Run commands", "code_agent": "Helpers",
              "code_check": "Run your check", "code_browser": "Open pages", "code_page": "Use pages", "code_plan": "Keep a task list",
              "code_output": "Watch a background command", "code_stop": "Stop a background command",
              "code_schedule": "Schedule", "code_batch": "Batches"}


def _rows(sql: str, args: tuple) -> list:
    return db.connect().execute(sql, args).fetchall()


def _json(text) -> dict:
    try:
        data = json.loads(text or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _home_of(folder: str) -> str:
    """A worktree's project: a race or a batch is work on that, not twenty projects of its own."""
    parts = Path(folder).parts
    for i in range(len(parts) - 2):
        if (parts[i].lower(), parts[i + 1].lower()) == (".primnox", "worktrees"):
            return str(Path(*parts[:i]))
    return folder


def report(days: int = 30) -> dict:
    """What was worked on, what went wrong, and what would help, over the last `days`."""
    from .history import KEYS
    days = max(1, min(int(days), 365))
    since = int((time.time() - days * 86400) * 1000)
    turns = _rows(
        "SELECT t.id, t.conversation_id, t.status, t.error_message, t.created_at, t.completed_at, s.folder, m.usage"
        "  FROM turns t JOIN code_sessions s ON s.conversation_id = t.conversation_id"
        "  LEFT JOIN messages m ON m.turn_id = t.id AND m.role = 'assistant'"
        " WHERE t.created_at >= ? ORDER BY t.created_at", (since,))
    projects: dict[str, dict] = {}
    by_day: Counter = Counter()
    errors: Counter = Counter()
    models: Counter = Counter()
    tokens = {k: 0 for k in KEYS}
    stopped = 0
    for t in turns:
        folder = _home_of(t["folder"])
        p = projects.setdefault(folder, {"folder": folder, "sessions": set(), "requests": 0})
        p["sessions"].add(t["conversation_id"])
        p["requests"] += 1
        by_day[time.strftime("%Y-%m-%d", time.localtime(t["created_at"] / 1000))] += 1
        if t["status"] == "failed":
            errors[(t["error_message"] or "The reply failed.").strip()[:200]] += 1
        stopped += t["status"] == "cancelled"
        usage = _json(t["usage"])
        for k in KEYS:
            v = usage.get(k)
            tokens[k] += int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
        if isinstance(usage.get("model"), str) and usage["model"]:
            models[usage["model"]] += 1

    tools: Counter = Counter()
    broke: Counter = Counter()
    failed_commands: Counter = Counter()
    files: set = set()
    asked = declined = 0
    command_of: dict = {}
    pending: dict = {}
    for e in _rows("SELECT e.conversation_id, e.turn_id, e.kind, e.payload FROM events e"
                   "  JOIN code_sessions s ON s.conversation_id = e.conversation_id"
                   " WHERE e.ts >= ? AND e.kind IN ('tool.call','tool.result','permission.request','permission.resolved')"
                   " ORDER BY e.sequence LIMIT ?", (since, MAX_EVENTS)):
        p = _json(e["payload"])
        name = str(p.get("name") or "")
        if e["kind"] == "tool.call":
            tools[name] += 1
            if name == "code_run":
                command_of[e["turn_id"]] = " ".join(str((p.get("arguments") or {}).get("command") or "").split())
        elif e["kind"] == "tool.result":
            broke[name] += p.get("status") == "error"
            if p.get("diff") and p.get("path"):
                files.add((e["conversation_id"], p["path"]))
            if name == "code_run" and p.get("exit_code"):
                words = command_of.get(e["turn_id"]) or ""
                failed_commands[sessions.rule_for(words) or words[:60]] += bool(words)
        elif e["kind"] == "permission.request" and not p.get("auto"):
            asked += 1
            pending[p.get("job_id")] = True
        elif e["kind"] == "permission.resolved" and pending.pop(p.get("job_id"), None):
            declined += p.get("choice") == "deny"

    rows = sorted(({**p, "sessions": len(p["sessions"])} for p in projects.values()), key=lambda p: -p["requests"])
    today = time.time()
    return {
        "days": days,
        "requests": len(turns), "sessions": len({t["conversation_id"] for t in turns}), "stopped": stopped,
        "files_changed": len(files), "questions": asked, "declined": declined,
        "tokens": tokens["input_tokens"] + tokens["output_tokens"],
        "projects": rows[:8], "models": [{"name": n, "requests": c} for n, c in models.most_common(6)],
        "by_day": [{"day": d, "requests": by_day[d]} for d in
                   (time.strftime("%Y-%m-%d", time.localtime(today - i * 86400)) for i in range(days - 1, -1, -1))],
        "tools": [{"name": TOOL_WORDS.get(n, n.removeprefix("mcp__").replace("__", ": ")), "calls": c, "failed": broke[n]}
                  for n, c in tools.most_common(10) if n],
        "wrong": ([{"what": w, "times": c} for w, c in errors.most_common(4)]
                  + [{"what": f"{w} ended with an error", "command": True, "times": c}
                     for w, c in failed_commands.most_common(4) if c > 1]),
        "ideas": _ideas(rows, asked, broke, failed_commands, tokens),
    }


def _ideas(projects: list[dict], asked: int, broke: Counter, failed: Counter, tokens: dict) -> list[dict]:
    """What would help, each from something seen above and with the command that does it."""
    from . import tools as code_tools
    out = []
    top = next((p for p in projects if Path(p["folder"]).is_dir()), None)
    if top is not None:
        folder, name = Path(top["folder"]), Path(top["folder"]).name
        often = [s for s in suggestions(folder) if s["safe"]]
        if often:
            out.append({"text": f"In {name} you approved {often[0]['label']} {often[0]['times']} times. It only reads, so it could stop asking.",
                        "command": "fewer-permission-prompts"})
        if not code_tools.project_instructions(folder):
            out.append({"text": f"{name} has no instructions file, so each session works out again how it is built and tested.", "command": "init"})
        if not checks.get(folder) and (found := checks.suggestions(folder)):
            out.append({"text": f"Primnox could run {found[0]} after it changes files in {name}, and fix what it reports.", "command": "check"})
    if asked >= 30 and not any(i["command"] == "fewer-permission-prompts" for i in out):
        out.append({"text": f"You were asked {asked} times. Commands you always allow can be set once.", "command": "fewer-permission-prompts"})
    if broke["code_edit"] >= 10:
        out.append({"text": f"{broke['code_edit']} edits missed because the text didn't match. A stronger model, or more effort, usually fixes that.", "command": "model"})
    if failed and failed.most_common(1)[0][1] >= 5:
        out.append({"text": f"{failed.most_common(1)[0][0]} failed {failed.most_common(1)[0][1]} times. A goal keeps Primnox at it until it passes.", "command": "goal"})
    return out[:4]


# ── Fewer questions ──────────────────────────────────────────────────────────
# Only these are offered already ticked: whatever follows them, they look at the
# repository and nothing else. "git branch" deletes with -D, and "type" or
# "Get-Content" reads any file on the PC, so those are for the person to decide.
_ONLY_READS = {"git status", "git log", "git diff", "git show", "git blame", "git rev-parse", "git ls-files", "pwd"}


def _rule(command: str) -> tuple[str, str] | None:
    """(the settings rule, how it reads), or None for a command no rule should cover."""
    prefix = sessions.rule_for(command)
    if prefix is None or _special(prefix):
        return None
    exact = prefix.split(" ")[0].lower().removesuffix(".exe") in sessions._SHELLS
    return (f"Bash({prefix})" if exact else f"Bash({prefix}:*)"), prefix


def _special(text: str) -> bool:
    return any(c in text for c in "*?()")


def suggestions(folder: Path | str) -> list[dict]:
    """Commands approved by hand at least twice in this project, most often first."""
    cfg = hooks.load(folder)
    asked: dict = {}
    times: Counter = Counter()
    labels: dict = {}
    for e in _rows("SELECT e.kind, e.payload FROM events e JOIN code_sessions s ON s.conversation_id = e.conversation_id"
                   " WHERE LOWER(s.folder) = LOWER(?) AND e.kind IN ('permission.request','permission.resolved')"
                   " ORDER BY e.sequence DESC LIMIT ?", (str(folder), MAX_EVENTS))[::-1]:
        p = _json(e["payload"])
        if e["kind"] == "permission.request":
            if p.get("action") == "code_run" and not p.get("auto") and p.get("code"):
                asked[p.get("job_id")] = str(p["code"])
            continue
        command = asked.pop(p.get("job_id"), None)
        if command is None or p.get("choice") == "deny":
            continue
        made = _rule(command)
        if made is None or hooks.allowed_by(cfg, "code_run", {"command": command}, Path(folder)) \
                or hooks.denied_by(cfg, "code_run", {"command": command}, Path(folder)):
            continue
        times[made[0]] += 1
        labels[made[0]] = made[1]
    return [{"rule": r, "label": labels[r], "times": c, "safe": labels[r].lower() in _ONLY_READS}
            for r, c in times.most_common(20) if c >= 2]
