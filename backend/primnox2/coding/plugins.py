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
servers changed.
"""
from __future__ import annotations

import hashlib
import json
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
    _state_file().write_text(json.dumps(data, indent=1), encoding="utf-8")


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


def _git(*args: str, cwd: Path | None = None, timeout: int = 120) -> str:
    exe = shutil.which("git")
    if exe is None:
        raise PluginError("Git isn't installed, so a plugin can't be fetched from a URL.")
    done = subprocess.run([exe, *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                          timeout=timeout, env={"GIT_TERMINAL_PROMPT": "0", **child_env()})
    if done.returncode != 0:
        raise PluginError((done.stderr or done.stdout or "git failed").strip().splitlines()[-1][:300])
    return done.stdout


def _fetch(source: str, into: Path) -> None:
    src = source.strip()
    local = Path(src).expanduser()
    if local.is_dir():
        shutil.copytree(local, into, ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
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
            if target.exists():
                shutil.rmtree(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(root, target)
            runs = _runs_things(target)
            keep_on = bool(old.get("enabled")) and old.get("runs") == runs
            state[name] = {"source": source, "subdir": subdir, "enabled": keep_on, "runs": runs,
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
    return {"name": name, **{k: v for k, v in state[name].items() if k != "runs"},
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
