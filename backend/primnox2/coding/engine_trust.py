"""What a project brings along that Antigravity would run by itself, and whether the person has said yes to it.

A repository can carry hooks, MCP servers, plugins and agents for Antigravity in `.agents/`. Its own terminal asks whether
the folder is trusted before it loads them. Started for another program's window it doesn't: measured on 1.6.4
(2026-12-27), a project's SessionStart hook and its MCP server ran as soon as the session began, before a word was typed.
So a downloaded project could run what it liked on this PC by being opened. Primnox asks first, as it does for a
project's own hooks (hooks.py `trust`), and a yes is for the files as they are: changed, they are asked about again.

Its rules and skills are only text for the model, and what a skill has it run is asked about like any command.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from .. import paths
from .hooks import _key

# The folder names it knows (antigravity.google/docs/customization-discovery).
_FOLDERS = (".agents", ".agent", "_agents", "_agent")
_ONLY_TEXT = ("rules", "skills")
_ONLY_TEXT_FILES = ("AGENTS.md", "GEMINI.md", "rules.json", "skills.json")
# Lists of plugins and agents kept somewhere else in the project.
_ELSEWHERE = ("plugins.json", "agents.json")
MAX_FILES = 2000
MAX_SHOWN_CHARS = 6000

_lock = threading.Lock()


def _file() -> Path:
    return paths.root() / "engine_trust.json"


def _levels(folder: Path) -> list[Path]:
    """The folder and each one above it to the top of its repository, which is how far it looks."""
    folder = folder.resolve()
    up = [folder, *folder.parents]
    top = next((i for i, d in enumerate(up) if (d / ".git").exists() or (d / ".jj").exists()), 0)
    return up[:top + 1]


def brought(folder: "Path | str") -> list[Path]:
    """The files in it that Antigravity would run, or that say what to run."""
    found: list[Path] = []
    for level in _levels(Path(folder)):
        for name in _FOLDERS:
            base = level / name
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*")):
                inside = path.relative_to(base).parts
                if inside[0] in _ONLY_TEXT or str(Path(*inside)) in _ONLY_TEXT_FILES or not path.is_file():
                    continue
                found.append(path)
                if len(inside) == 1 and inside[0] in _ELSEWHERE:
                    found += _named_in(path, level)
                if len(found) >= MAX_FILES:
                    return found[:MAX_FILES]
    return found


def _named_in(manifest: Path, level: Path) -> list[Path]:
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8")).get("entries") or []
    except (OSError, ValueError, AttributeError):
        return []
    out: list[Path] = []
    for entry in entries:
        named = entry.get("path") if isinstance(entry, dict) else None
        for base in (level, manifest.parent) if isinstance(named, str) else ():
            place = base / named
            out += [place] if place.is_file() else sorted(p for p in place.rglob("*") if p.is_file())[:MAX_FILES] if place.is_dir() else []
    return out


def digest(files: list[Path]) -> str:
    """Of what they say, "" for none. A file that can't be read counts by its name, so it is asked about at least once."""
    if not files:
        return ""
    whole = hashlib.sha256()
    for path in files:
        whole.update(str(path).encode("utf-8", "replace") + b"\0")
        try:
            whole.update(hashlib.sha256(path.read_bytes()).digest())
        except OSError:
            whole.update(b"?")
    return whole.hexdigest()


def _read() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def trusted(folder: "Path | str", what: str) -> bool:
    return not what or _read().get(_key(folder)) == what


def trust(folder: "Path | str", what: str) -> None:
    with _lock:
        data = _read()
        data[_key(folder)] = what
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps(data, indent=1), encoding="utf-8")


def shown(folder: "Path | str", files: list[Path]) -> str:
    """The files as the person is asked about them: the ones that say what runs in full, the rest by name."""
    root = Path(folder).resolve()
    lines: list[str] = []
    for path in files:
        name = path.relative_to(root).as_posix() if root in path.parents else str(path)
        text = ""
        if path.suffix in (".json", ".md") and sum(map(len, lines)) < MAX_SHOWN_CHARS:
            try:
                text = path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                pass
        lines.append(f"# {name}" + (f"\n{text}" if text else ""))
    whole = "\n\n".join(lines)
    return whole if len(whole) <= MAX_SHOWN_CHARS else whole[:MAX_SHOWN_CHARS] + "\n… and more. Look at the files themselves."
