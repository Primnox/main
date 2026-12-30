"""Output styles: how Primnox answers for a whole session (Claude Code's /output-style).

Shorter, explaining as it goes, leaving pieces for the person to write, or
anything a Markdown file says. A style is only instructions: it changes no
permission and no tool.

Where styles come from, the first of a name winning:

    <project>/.primnox/output-styles/*.md, <project>/.claude/output-styles/*.md
    <app data>/output-styles/*.md          the person's own, for every project
    a plugin that is on                    named <plugin>:<style>
    the four built in below

Which one is used: what the person picked for this project, else the
"outputStyle" of the project's settings files, else of their own.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .. import paths

DIRS = (".primnox/output-styles", ".claude/output-styles")
MAX_STYLES = 50
MAX_CHARS = 8000
_lock = threading.Lock()

_INSIGHT = (
    "Around the code you write, explain the choices that are not obvious in a short block, at most one per change:\n"
    "> **Insight**\n> - two or three points about this codebase or this code, never general programming advice\n"
    "Put it in the reply, never in the files.")

BUILTIN: dict[str, tuple[str, str]] = {
    "proactive": ("Starts right away and makes sensible assumptions instead of asking",
        "Start on the task at once. Make reasonable assumptions about routine decisions and say which you made, rather "
        "than stopping to ask; the user will correct you. Do not write a plan first unless asked for one. Still ask "
        "before anything that deletes data or changes a system other people use."),
    "concise": ("Leads with the result and leaves out everything that isn't needed",
        "The first sentence says what happened or what the answer is. No lead-in, no step-by-step account, no closing "
        "recap; a simple question gets one to three sentences. Do the work itself as thoroughly as ever. Write in full "
        "when the user asks for an explanation, and for errors, failing tests, security warnings and anything to "
        "confirm before it is destroyed."),
    "explanatory": ("Adds short notes on why the code is the way it is", _INSIGHT),
    "learning": ("Explains, and leaves small parts of the code for you to write",
        _INSIGHT + "\n\nAlso let the user write some of the code. Do the routine parts yourself. At a piece of 2 to 10 "
        "lines with a real decision in it (error handling, a data structure, a rule of the business), put a "
        "TODO(human) comment there instead, then say under the heading \"Your turn\" what is already in place, exactly "
        "what to write and in which file, and what to weigh. Then stop and wait. When the user says it is done, read "
        "it, give one insight about it, and carry on. One such piece at a time, and none in a task too small for it."),
}


def _file() -> Path:
    return paths.root() / "code_styles.json"


def _key(folder: Path | str) -> str:
    return str(Path(folder).resolve()).lower()


def _read_dir(base: Path, source: str, prefix: str = "") -> list[dict]:
    from .agents import _front_matter
    out = []
    if not base.is_dir():
        return out
    for path in sorted(base.glob("*.md"))[:MAX_STYLES]:
        try:
            meta, body = _front_matter(path.read_text(encoding="utf-8-sig", errors="replace"))
        except OSError:
            continue
        body = body.strip()
        if not body:
            continue
        name = meta.get("name") if isinstance(meta.get("name"), str) else ""
        about = meta.get("description") if isinstance(meta.get("description"), str) else ""
        out.append({"name": prefix + " ".join((name or path.stem).split())[:60], "description": " ".join(about.split())[:200],
                    "text": body[:MAX_CHARS], "source": source,
                    "coding": str(meta.get("keep-coding-instructions") or "").lower() == "true"})
    return out


def available(folder: Path | str) -> list[dict]:
    found: list[dict] = []
    for d in DIRS:
        found += _read_dir(Path(folder) / d, d)
    found += _read_dir(paths.root() / "output-styles", "yours")
    try:
        from . import plugins
        for name, root in plugins.enabled_roots():
            found += _read_dir(root / "output-styles", f"plugin {name}", f"{name}:")
    except Exception:  # pragma: no cover - a broken plugin must not hide the rest
        pass
    found += [{"name": n, "description": d, "text": t, "source": "built in", "coding": True}
              for n, (d, t) in BUILTIN.items()]
    out: dict[str, dict] = {}
    for s in found:
        out.setdefault(s["name"].lower(), s)
    return list(out.values())[:MAX_STYLES]


def _picked() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def chosen(folder: Path | str) -> str:
    """The name asked for, "default" when none is."""
    from . import hooks
    name = _picked().get(_key(folder))
    if not isinstance(name, str):
        files = [*reversed(hooks._project_files(Path(folder))), hooks._user_file()]
        name = next((v for f in files if isinstance(v := hooks._read(f).get("outputStyle"), str) and v.strip()), "default")
    return name.strip() or "default"


def current(folder: Path | str) -> dict | None:
    """The style in use; None for the default, or when the one asked for is gone."""
    name = chosen(folder).lower()
    return None if name == "default" else next((s for s in available(folder) if s["name"].lower() == name), None)


def choose(folder: Path | str, name: str) -> str:
    wanted = " ".join((name or "").split()).lower()
    if wanted != "default":
        match = next((s["name"] for s in available(folder) if s["name"].lower() == wanted), None)
        if match is None:
            names = ", ".join(["default", *(s["name"] for s in available(folder))])
            raise ValueError(f"There's no style called “{name}”. Choose one of: {names}.")
        wanted = match
    with _lock:
        data = _picked()
        data[_key(folder)] = wanted
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return wanted


def summary(folder: Path | str) -> dict:
    now = current(folder)
    return {"current": now["name"] if now else "default",
            "styles": [{"name": "default", "description": "The usual way Primnox answers", "source": "built in"},
                       *({k: s[k] for k in ("name", "description", "source")} for s in available(folder))]}


def prompt_lines(style: dict | None) -> str:
    if style is None:
        return ""
    return (f"\n\nThe user chose the output style \"{style['name']}\" for this session. It decides how you answer, "
            "before anything said above about replies; what you may do does not change.\n"
            f"<output-style>\n{style['text']}\n</output-style>")
