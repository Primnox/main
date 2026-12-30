"""Plugins: one folder that brings slash commands, agents, skills, hooks and
MCP servers together, in Claude Code's plugin layout so its plugins install
unchanged:

    my-plugin/
      .claude-plugin/plugin.json   {"name", "version", "description", "author"}
                                   (or .primnox-plugin/plugin.json)
      commands/*.md                /my-plugin:<name>
      agents/*.md                  my-plugin:<name> for code_agent
      skills/<name>/SKILL.md       /my-plugin:<name>
      hooks/hooks.json             {"hooks": {"PreToolUse": [...]}}
      .mcp.json                    {"mcpServers": {...}}

${CLAUDE_PLUGIN_ROOT} (or ${PRIMNOX_PLUGIN_ROOT}) in a hook or a server's
command is the plugin's folder.

Installed into <app data>/plugins/<name> from a git URL or a folder on this
PC, and installed turned OFF: the person sees what it brings (in particular
its hooks and servers, which run programs) and turns it on. A plugin on
applies in every Code session. Updating one turns it off again if its hooks or
servers changed, or any file they could run did.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .. import paths
from ..child_env import child_env

MANIFESTS = (".claude-plugin/plugin.json", ".primnox-plugin/plugin.json")
MAX_PLUGINS = 100
MAX_FILES = 20_000
MAX_BYTES = 500 * 1024 * 1024
_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_lock = threading.RLock()


class PluginError(ValueError):
    pass


def _dir() -> Path:
    return paths.root() / "plugins"


def _state_file() -> Path:
    return paths.root() / "plugins.json"


def _state() -> dict:
    try:
        data = json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(data: dict) -> None:
    _state_file().parent.mkdir(parents=True, exist_ok=True)
    # Beside, then over: a file cut short by a power cut reads as no plugins at all.
    tmp = _state_file().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, _state_file())


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def manifest(root: Path) -> dict | None:
    for rel in MANIFESTS:
        data = _read_json(root / rel)
        if data:
            return data
    return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (text or "").strip().lower()).strip("-")[:64]


def _hooks_raw(root: Path) -> dict:
    data = _read_json(root / "hooks" / "hooks.json")
    return data.get("hooks") if isinstance(data.get("hooks"), dict) else {}


def _servers_raw(root: Path) -> dict:
    data = _read_json(root / ".mcp.json")
    return data.get("mcpServers") if isinstance(data.get("mcpServers"), dict) else {}


def _runs_things(root: Path) -> str:
    """A digest of what runs programs (hooks and servers): what turning a
    plugin on agrees to."""
    return hashlib.sha256(json.dumps([_hooks_raw(root), _servers_raw(root)], sort_keys=True).encode()).hexdigest()


def _programs(root: Path) -> str:
    """A digest of every file the hooks and servers could run, for an update to be compared by. Their own text
    is not enough: `sh ${CLAUDE_PLUGIN_ROOT}/hooks/go.sh` reads the same whatever go.sh has become, and an
    update that changed only the script went on running, unseen (2026-12-22). Words for the model and the
    version number don't count, unless a hook names such a file. Only installing asks: a plugin that writes
    in its own folder must not switch itself off."""
    runs = json.dumps([_hooks_raw(root), _servers_raw(root)], sort_keys=True)
    if runs == "[{}, {}]":
        return ""
    digest = hashlib.sha256(runs.encode())
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        words = path.suffix.lower() == ".md" or rel in MANIFESTS
        if words and ".md" not in runs and path.name not in runs:
            continue
        digest.update(f"\0{rel}\0".encode("utf-8", "surrogatepass"))
        with path.open("rb") as fh:
            digest.update(hashlib.file_digest(fh, "sha256").digest())
    return digest.hexdigest()


def contents(root: Path) -> dict:
    """What a plugin brings, for the screen that turns it on."""
    from . import hooks as hooks_mod
    cmds = sorted(p.stem for p in (root / "commands").rglob("*.md")) if (root / "commands").is_dir() else []
    agents = sorted(p.stem for p in (root / "agents").glob("*.md")) if (root / "agents").is_dir() else []
    skills = (sorted(p.parent.name for p in (root / "skills").glob("*/SKILL.md"))
              if (root / "skills").is_dir() else [])
    hook_rows = hooks_mod._hook_entries(_hooks_raw(root), "plugin")
    servers = _servers_raw(root)
    return {"commands": cmds, "agents": agents, "skills": skills,
            "hooks": [{"event": h["event"], "matcher": h["matcher"], "type": h["type"], "command": h["command"]}
                      for h in hook_rows],
            "servers": [{"name": n, "target": c.get("url") or " ".join([str(c.get("command") or ""),
                                                                         *map(str, c.get("args") or [])]).strip()}
                        for n, c in servers.items() if isinstance(c, dict)]}


def _only_inside(start: Path, within: Path):
    """For copytree, which follows links: leave out the ones that lead out of what was fetched. A plugin with a
    link to a private file had that file copied in, where the model reads it, and one with a link to the
    whole disk would have copied that, all before anyone turned it on. Links that go round, and more files
    than a plugin has, stop here too."""
    within = within.resolve()
    count = size = 0

    def ignore(folder: str, names: list[str]) -> list[str]:
        nonlocal count, size
        here = Path(folder)
        above = {here.resolve(), start.resolve()}
        for parent in here.parents:
            if start not in parent.parents:
                break
            above.add(parent.resolve())
        out = []
        for name in names:
            path = here / name
            real = path.resolve()
            if (name in (".git", "node_modules", "__pycache__") or not real.exists()
                    or (real != within and within not in real.parents) or real in above):
                out.append(name)
                continue
            count += 1
            size += real.stat().st_size if real.is_file() else 0
            if count > MAX_FILES or size > MAX_BYTES:
                raise PluginError(f"That plugin is too big to add: Primnox takes up to {MAX_FILES:,} files "
                                  f"and {MAX_BYTES // (1024 * 1024)} MB.")
        return out

    return ignore


def _git(*args: str, cwd: Path | None = None, timeout: int = 120) -> str:
    exe = shutil.which("git")
    if exe is None:
        raise PluginError("Git isn't installed, so a plugin can't be fetched from a URL.")
    try:
        done = subprocess.run([exe, *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                              timeout=timeout, env={"GIT_TERMINAL_PROMPT": "0", **child_env()},
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise PluginError(f"Fetching the plugin took more than {timeout // 60} minutes, so it was stopped. "
                          "Check your connection and try again.") from exc
    if done.returncode != 0:
        raise PluginError((done.stderr or done.stdout or "git failed").strip().splitlines()[-1][:300])
    return done.stdout


def _fetch(source: str, into: Path) -> None:
    src = source.strip()
    local = Path(src).expanduser()
    if local.is_dir():
        shutil.copytree(local, into, ignore=_only_inside(local, local))
        return
    if not re.match(r"^(https://|git@|ssh://)", src):
        raise PluginError("Give a folder on this PC, or a git URL starting with https://.")
    ref = None
    if "#" in src:
        src, ref = src.split("#", 1)
    _git("clone", "--depth", "1", *(["--branch", ref] if ref else []), src, str(into), timeout=180)
    shutil.rmtree(into / ".git", ignore_errors=True)


def install(source: str, *, subdir: str | None = None) -> dict:
    """Fetch a plugin and add it, turned off. `subdir` picks one plugin out of
    a repository that holds several. Installing again over the same name
    updates it; it stays on only if what it runs did not change."""
    # A link to one folder of a repository, as the address bar has it. Collections keep a plugin in each.
    if m := re.match(r"^(https://github\.com/[\w.-]+/[\w.-]+)/tree/([\w.-]+)/([\w./-]+?)/?$", source.strip()):
        source, subdir = f"{m[1]}#{m[2]}", subdir or m[3]
    with tempfile.TemporaryDirectory(prefix="primnox-plugin-") as tmp:
        fetched = Path(tmp) / "src"
        _fetch(source, fetched)
        root = fetched
        if subdir:
            root = (fetched / subdir).resolve()
            if fetched.resolve() not in root.parents and root != fetched.resolve():
                raise PluginError("That folder is outside the plugin.")
        meta = manifest(root)
        if meta is None:
            inside = [] if subdir else sorted(p.parent.parent.relative_to(fetched).as_posix() for rel in MANIFESTS for p in fetched.glob(f"*/*/{rel}"))
            if inside:
                raise PluginError(f"That holds {len(inside)} plugins. Give the link to the folder of the one you want, like "
                                  f"{source.split('#')[0].removesuffix('.git')}/tree/main/{inside[0]}.")
            raise PluginError("That isn't a plugin: it has no .claude-plugin/plugin.json.")
        name = _slug(str(meta.get("name") or root.name))
        if not _NAME.match(name):
            raise PluginError("The plugin's name can't be used.")
        with _lock:
            state = _state()
            if name not in state and len(state) >= MAX_PLUGINS:
                raise PluginError(f"At most {MAX_PLUGINS} plugins.")
            target = _dir() / name
            old = state.get(name) or {}
            _dir().mkdir(parents=True, exist_ok=True)
            # Whole beside the old one first, so an update that fails leaves the plugin as it was.
            staged, before = _dir() / f".{name}.new", _dir() / f".{name}.old"
            for left in (staged, before):
                shutil.rmtree(left, ignore_errors=True)
            try:
                shutil.copytree(root, staged, ignore=_only_inside(root, fetched))
                runs, files = _runs_things(staged), _programs(staged)
                # One installed before `files` was kept is compared as it stands on disk.
                had = old["files"] if "files" in old else _programs(target) if target.is_dir() else None
                if target.exists():
                    target.rename(before)
                staged.rename(target)
            finally:
                if before.exists() and not target.exists():
                    before.rename(target)
                for left in (staged, before):
                    shutil.rmtree(left, ignore_errors=True)
            keep_on = bool(old.get("enabled")) and old.get("runs") == runs and had == files
            state[name] = {"source": source, "subdir": subdir, "enabled": keep_on, "runs": runs, "files": files,
                           "version": str(meta.get("version") or ""),
                           "description": str(meta.get("description") or "")[:300],
                           "installed_at": time.time()}
            _save_state(state)
    return info(name)


def info(name: str) -> dict:
    state = _state()
    if name not in state:
        raise PluginError(f"No plugin called “{name}” is installed. It may have been removed already.")
    root = _dir() / name
    return {"name": name, **{k: v for k, v in state[name].items() if k not in ("runs", "files")},
            "folder": str(root), "contents": contents(root) if root.is_dir() else None}


def list_all() -> list[dict]:
    return [info(n) for n in sorted(_state())]


def set_enabled(name: str, enabled: bool) -> dict:
    with _lock:
        state = _state()
        if name not in state:
            raise PluginError(f"No plugin called “{name}” is installed. It may have been removed already.")
        state[name]["enabled"] = bool(enabled)
        state[name]["runs"] = _runs_things(_dir() / name)
        _save_state(state)
    return info(name)


def remove(name: str) -> None:
    with _lock:
        state = _state()
        if name not in state:
            raise PluginError(f"No plugin called “{name}” is installed. It may have been removed already.")
        state.pop(name)
        _save_state(state)
        shutil.rmtree(_dir() / name, ignore_errors=True)


def enabled_roots() -> list[tuple[str, Path]]:
    """(name, folder) of every plugin that is on and whose hooks and servers
    are still what the person turned on."""
    try:
        state = _state()
        base = _dir()
    except RuntimeError:
        return []
    out = []
    for name in sorted(state):
        root = base / name
        if state[name].get("enabled") and root.is_dir() and state[name].get("runs") == _runs_things(root):
            out.append((name, root))
    return out


def _expand_all(value, root: Path):
    if isinstance(value, str):
        return expand_root(value, root)
    if isinstance(value, list):
        return [_expand_all(v, root) for v in value]
    if isinstance(value, dict):
        return {k: _expand_all(v, root) for k, v in value.items()}
    return value


def expand_root(text: str, root: Path) -> str:
    return (text or "").replace("${CLAUDE_PLUGIN_ROOT}", str(root)).replace("${PRIMNOX_PLUGIN_ROOT}", str(root))


# ── What each part of Code reads from the plugins that are on ───────────────
def commands() -> list[dict]:
    from . import commands as cmd_mod
    out = []
    for name, root in enabled_roots():
        for path in sorted((root / "commands").rglob("*.md")) if (root / "commands").is_dir() else []:
            rel = path.relative_to(root / "commands").with_suffix("")
            e = cmd_mod._entry(f"{name}:" + ":".join(rel.parts), path, root, "command")
            if e:
                out.append({**e, "source": f"plugin {name}"})
        for path in sorted((root / "skills").glob("*/SKILL.md")) if (root / "skills").is_dir() else []:
            e = cmd_mod._entry(f"{name}:{path.parent.name}", path, root, "skill")
            if e:
                out.append({**e, "source": f"plugin {name}"})
    return out


def agent_dirs() -> list[tuple[Path, str, str]]:
    """(folder, label, name prefix) for agents/ of each plugin that is on."""
    return [(root / "agents", f"plugin {name}", f"{name}:") for name, root in enabled_roots()
            if (root / "agents").is_dir()]


def hook_entries() -> list[dict]:
    from . import hooks as hooks_mod
    out = []
    for name, root in enabled_roots():
        for h in hooks_mod._hook_entries(_hooks_raw(root), f"plugin {name}"):
            out.append({**_expand_all(h, root), "plugin_root": str(root)})
    return out


def mcp_servers() -> dict[str, dict]:
    """Each plugin's servers, as .mcp.json would give them, named <plugin>_<server>."""
    out = {}
    for name, root in enabled_roots():
        for server, cfg in _servers_raw(root).items():
            if not isinstance(cfg, dict):
                continue
            out[f"{name}_{server}"] = _expand_all(cfg, root)
    return out
