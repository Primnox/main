"""What is wrong with a Code session's setup, and what to do about it (/doctor).

Each line is something looked at just now, never a guess: `ok`, `warn` (works,
but something is missing or waiting) or `bad` (it doesn't work). `command` is
the slash command that puts it right, when there is one.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from . import agents, checks, dirs, hook_kinds, hooks, project, styles



def _count(n: int, one: str, many: str | None = None) -> str:
    """'1 rule', '2 rules'. The doctor said '1 rules, 1 hooks in force.'"""
    return f"{n} {one if n == 1 else (many or one + 's')}"

def _row(state: str, title: str, detail: str = "", command: str | None = None) -> dict:
    return {"state": state, "title": title, "detail": detail, "command": command}


def _model() -> list[dict]:
    from ..models import gateway
    from ..settings import cli_connections
    provider, model = gateway.active_provider()
    if getattr(provider, "name", "") == "echo":
        return [_row("bad", "No model is chosen", "Choose one in Settings › Models. Until then replies only repeat what you type.", "model")]
    if why := cli_connections.plan_refused(getattr(provider, "base_url", "")):
        return [_row("bad", "This model can't be used any more", why, "model")]
    return [_row("ok", "Model", str(model or "chosen by the provider"))]


def _git(folder: Path) -> list[dict]:
    have = project.tools()
    if not have["git"]:
        return [_row("bad", "Git isn't installed", "Changes, rewinding commits, worktrees, races and batches need it. Get it from git-scm.com, then restart Primnox.")]
    out = []
    try:
        project._run_git(folder, "rev-parse", "--show-toplevel")
        try:
            project._run_git(folder, "rev-parse", "HEAD")
            out.append(_row("ok", "Git", "This folder is a repository."))
        except project.GitError:
            out.append(_row("warn", "Git", "This repository has no commit yet. Worktrees, races and batches need one."))
    except project.GitError:
        return [_row("warn", "Git", "This folder isn't a repository, so there is no list of changes and no branch to work on. Run “git init” to start one.")]
    if not have["gh"]:
        out.append(_row("warn", "GitHub CLI isn't installed", "Only opening a pull request needs it. Get it from cli.github.com."))
    return out


def _instructions(folder: Path) -> list[dict]:
    from .tools import MAX_INSTRUCTIONS_CHARS, project_instructions_all
    found = project_instructions_all(folder)
    if not found:
        return [_row("warn", "No instructions file", "Each session works out again how this project is built and tested.", "init")]
    size = sum(len(t) for _, t in found)
    names = ", ".join(n for n, _ in found[:4])
    if size > MAX_INSTRUCTIONS_CHARS:
        return [_row("warn", "Instructions are too long", f"{names}: {size:,} characters, and the model is given the first {MAX_INSTRUCTIONS_CHARS:,}. Move parts into rules for a folder.", "memory")]
    return [_row("ok", "Instructions", names)]


def _unreadable(files: list[Path], folder: Path) -> list[dict]:
    out = []
    for path in files:
        if not path.is_file():
            continue
        name = path.relative_to(folder).as_posix() if folder in path.parents else f"{path.name} (yours, for every project)"
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            line = f" The mistake is near line {exc.lineno}." if isinstance(exc, json.JSONDecodeError) else ""
            out.append(_row("bad", f"{name} can't be read", f"It isn't valid JSON, so nothing in it applies.{line}"))
            continue
        except OSError:
            out.append(_row("bad", f"{name} can't be opened", "Check that you may read it."))
            continue
        if not isinstance(data, dict):
            out.append(_row("bad", f"{name} can't be read", "It should be one JSON object."))
    return out


def _rules(folder: Path) -> list[dict]:
    from ..mcp import manager
    files = [hooks._user_file(), *hooks._project_files(folder)]
    out = _unreadable([*files, manager._user_file(), folder / ".mcp.json"], folder)
    for path in files:
        data = hooks._read(path)
        for event, groups in (data.get("hooks") or {}).items() if isinstance(data.get("hooks"), dict) else ():
            if event not in hooks.EVENTS:
                out.append(_row("warn", f"Primnox has no {event} hooks", f"The ones in {path.name} never run."))
                continue
            for group in groups if isinstance(groups, list) else ():
                for hook in (group.get("hooks") or []) if isinstance(group, dict) else ():
                    if why := hook_kinds.problem(event, hook):
                        out.append(_row("bad", f"A {event} hook never runs", f"In {path.name}: {why}"))
        perms = data.get("permissions") if isinstance(data.get("permissions"), dict) else {}
        for kind in ("deny", "ask", "allow"):
            for rule in hooks._strings(perms.get(kind)):
                if hooks._RULE.match(rule) is None:
                    out.append(_row("warn", f"A rule in {path.name} does nothing", f"“{rule}” isn't written as a rule. Try “Bash({rule}:*)”."))
    cfg = hooks.load(folder)
    if cfg.waiting:
        n = len(cfg.waiting_allow) + len(cfg.waiting_hooks)
        out.append(_row("warn", "Waiting for you", f"This project adds {_count(n, 'rule or hook', 'rules or hooks')} that don't apply until you approve them.", "permissions"))
    if not out:
        out.append(_row("ok", "Rules and hooks", f"{_count(len(cfg.deny) + len(cfg.ask) + len(cfg.allow), 'rule')}, {_count(len(cfg.hooks), 'hook')} in force."))
    return out


def _servers(folder: Path) -> list[dict]:
    from ..mcp import manager
    now = manager.status(folder)
    out = [_row("bad", f"{s['name']} (MCP) isn't working", str(s["error"] or "It stopped.")[:300], "mcp")
           for s in now["servers"] if s["state"] == "failed"]
    for s in now["servers"]:
        # One not started yet still tells something: whether its program is here at all.
        if s["state"] == "stopped" and s["type"] == "stdio":
            program = str(manager.load(folder).servers[s["name"]].get("command") or "")
            if program and not shutil.which(program) and not Path(program).is_file():
                out.append(_row("bad", f"{s['name']} (MCP) can't start", f"“{program}” isn't installed, or isn't on your PATH.", "mcp"))
    if now["waiting"]:
        out.append(_row("warn", "Servers waiting for you", ", ".join(w["name"] for w in now["waiting"]) + " start only after you approve them.", "mcp"))
    if not out and now["servers"]:
        out.append(_row("ok", "MCP servers", ", ".join(s["name"] for s in now["servers"])))
    return out


def _rest(folder: Path, conversation_id: str | None) -> list[dict]:
    out = []
    for a in agents.load_agents(folder).values():
        if a.unknown_tools:
            out.append(_row("warn", f"The {a.name} agent asks for tools Primnox doesn't have", ", ".join(a.unknown_tools), "agents"))
    name = styles.chosen(folder)
    if name.lower() != "default" and styles.current(folder) is None:
        out.append(_row("warn", "The output style is missing", f"“{name}” is chosen, but there's no such style. Primnox answers as usual.", "output-style"))
    gone = [d for d in dirs.listed(conversation_id) if not Path(d).is_dir()]
    if gone:
        out.append(_row("warn", "An added folder is gone", ", ".join(gone), "add-dir"))
    command = checks.get(folder)
    if command:
        out.append(_row("ok", "Check after changes", command))
    elif found := checks.suggestions(folder):
        out.append(_row("warn", "No check after changes", f"Primnox could run {found[0]} after it edits, and fix what it reports.", "check"))
    return out


def report(folder: Path, conversation_id: str | None = None) -> dict:
    if not folder.is_dir():
        rows = [_row("bad", "The folder is gone", f"{folder} no longer exists. Put it back, or start a session in another folder.")]
    else:
        rows = []
        for look in (_model, lambda: _git(folder), lambda: _instructions(folder), lambda: _rules(folder),
                     lambda: _servers(folder), lambda: _rest(folder, conversation_id)):
            try:
                rows += look()
            except Exception as exc:                                  # noqa: BLE001
                # A check that breaks is itself something wrong, and must not hide the others.
                rows.append(_row("bad", "Something couldn't be checked", f"{type(exc).__name__} while looking at this project's setup."))
        if not os.access(folder, os.W_OK):
            rows.insert(0, _row("bad", "The folder can't be changed", "You don't have permission to write here."))
    rows.sort(key=lambda r: ("bad", "warn", "ok").index(r["state"]))
    return {"rows": rows, "bad": sum(r["state"] == "bad" for r in rows), "warn": sum(r["state"] == "warn" for r in rows),
            "about": {"python": sys.version.split()[0], "folder": str(folder)}}
