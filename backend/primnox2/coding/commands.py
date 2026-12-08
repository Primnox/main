"""A project's own slash commands, the way Claude Code finds them.

  .primnox/commands/<name>.md, .claude/commands/<name>.md
      /<name>; a subfolder namespaces it: frontend/component.md is
      /frontend:component.
  .claude/skills/<name>/SKILL.md, .primnox/skills/<name>/SKILL.md
      /<name>, unless its front matter says user-invocable: false.

Front matter gives the description and argument-hint; the body is the
prompt, with $ARGUMENTS (and $ARGUMENTS[N] / $N) filled in by the app when the
command is used. Shell expansions (!`cmd`) are NOT run: the body is sent as
written, so a command file can never run something without the usual
approval.
"""
from __future__ import annotations

import re
from pathlib import Path

COMMAND_DIRS = (".primnox/commands", ".claude/commands")
SKILL_DIRS = (".primnox/skills", ".claude/skills")
MAX_COMMANDS = 200
MAX_BODY = 20_000
_NAME = re.compile(r"^[a-z0-9][a-z0-9_.:-]*$", re.I)


def _front_matter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta: dict = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
        if m:
            meta[m.group(1).lower()] = m.group(2).strip().strip("\"'")
    return meta, text[end + 4:].lstrip("\n")


def _entry(name: str, path: Path, root: Path, source: str) -> dict | None:
    if not _NAME.match(name):
        return None
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    meta, body = _front_matter(raw)
    if meta.get("user-invocable", "").lower() == "false":
        return None
    body = body.strip()
    if not body:
        return None
    first = next((ln.strip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
    return {
        "name": name,
        "description": (meta.get("description") or first)[:200],
        "argument_hint": meta.get("argument-hint") or None,
        "body": body[:MAX_BODY],
        "source": path.relative_to(root).as_posix(),
        "kind": source,
    }


def project_commands(folder: Path) -> list[dict]:
    """Every command the project defines, first definition of a name wins."""
    root = folder.resolve()
    out: dict[str, dict] = {}
    for d in COMMAND_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.md")):
            rel = path.relative_to(base).with_suffix("")
            name = ":".join(rel.parts)
            if name not in out and (e := _entry(name, path, root, "command")):
                out[name] = e
    for d in SKILL_DIRS:
        base = root / d
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*/SKILL.md")):
            name = path.parent.name
            if name not in out and (e := _entry(name, path, root, "skill")):
                out[name] = e
    # Plugins that are on (plugins.py): namespaced as /<plugin>:<name>.
    try:
        from . import plugins
        for e in plugins.commands():
            out.setdefault(e["name"], e)
    except Exception:  # pragma: no cover - a broken plugin must not hide the project's own
        pass
    return list(out.values())[:MAX_COMMANDS]
