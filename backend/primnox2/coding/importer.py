"""Bringing over what the person already set up in another coding app (/import).

Claude Code, Codex, Gemini CLI and Cursor keep their own files in the home
folder. `scan` lists what is there that Primnox can use; `apply` copies the
ones picked. Their files are only read, never changed, and nothing of
Primnox's is written over: a name already taken here is said to be here.

Two kinds run things by themselves once copied, hooks and MCP servers. Those
are marked `runs`, so the screen leaves them for the person to tick. Only the
keys named below are read from each settings file; an app's sign-in is not.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import tomllib
from pathlib import Path

from .. import paths

MAX_FILE = 200_000
MAX_ITEMS = 300
MAX_SKILL_FILES = 200
MAX_SKILL_BYTES = 5_000_000
KINDS = ("memory", "command", "skill", "agent", "style", "rules", "hook", "server")
_lock = threading.Lock()


def _home() -> Path:
    return Path.home()


def _text(path: Path) -> str | None:
    try:
        if not path.is_file() or path.stat().st_size > MAX_FILE:
            return None
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def _json(path: Path) -> dict:
    """A settings file. Claude Code's own can be large, so it has a limit of its own."""
    try:
        if path.stat().st_size > 50_000_000:
            return {}
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _toml(path: Path) -> dict:
    try:
        return tomllib.loads(_text(path) or "")
    except tomllib.TOMLDecodeError:
        return {}


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", text or "").strip("-.")[:60]


def _about(text: str) -> str:
    from .commands import _front_matter
    meta, body = _front_matter(text)
    first = next((ln.strip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
    return str(meta.get("description") or first)[:160]


# ── What each app has ────────────────────────────────────────────────────────
def _md_files(app: str, kind: str, base: Path, target: Path) -> list[dict]:
    out = []
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*.md"))[:MAX_ITEMS]:
        text = _text(path)
        rel = path.relative_to(base)
        if not text or not text.strip() or any(not _slug(p) for p in rel.with_suffix("").parts):
            continue
        out.append({"app": app, "kind": kind, "name": ":".join(rel.with_suffix("").parts), "about": _about(text),
                    "_text": text, "_to": target / rel})
    return out


def _skills(app: str, base: Path) -> list[dict]:
    out = []
    for path in sorted(base.glob("*/SKILL.md")) if base.is_dir() else []:
        text = _text(path)
        if text and _slug(path.parent.name) == path.parent.name:
            out.append({"app": app, "kind": "skill", "name": path.parent.name, "about": _about(text),
                        "_from": path.parent, "_to": paths.root() / "code-skills" / path.parent.name})
    return out


def _memory(app: str, path: Path) -> list[dict]:
    text = (_text(path) or "").strip()
    if not text:
        return []
    return [{"app": app, "kind": "memory", "name": path.name, "about": _about(text), "_text": text}]


def _servers(app: str, raw, *, env_key: str = "env") -> list[dict]:
    from ..mcp import manager
    out = []
    if not isinstance(raw, dict):
        return out
    for name, cfg in raw.items():
        if not isinstance(cfg, dict):
            continue
        # Codex and Gemini say httpUrl or url, and http_headers.
        made = {k: cfg[k] for k in ("command", "args", "cwd", "url", "headers", "type") if k in cfg}
        if isinstance(cfg.get("httpUrl"), str):
            made.update(url=cfg["httpUrl"], type="http")
        if isinstance(cfg.get("http_headers"), dict):
            made["headers"] = cfg["http_headers"]
        if isinstance(cfg.get(env_key), dict):
            made["env"] = cfg[env_key]
        checked = manager._servers({"mcpServers": {str(name): made}}, app)
        if not checked or "unsupported" in next(iter(checked.values())):
            continue
        keys = len(made.get("env") or {}) + len(made.get("headers") or {})
        what = made.get("url") or " ".join([str(made.get("command")), *map(str, made.get("args") or [])])
        out.append({"app": app, "kind": "server", "name": str(name), "runs": True, "_config": made,
                    "about": what[:160] + (f" (with {keys} of its settings, which may hold a key)" if keys else "")})
    return out


def _claude() -> list[dict]:
    app, base, root = "Claude Code", _home() / ".claude", paths.root()
    out = _memory(app, base / "CLAUDE.md")
    out += _md_files(app, "command", base / "commands", root / "commands")
    out += _skills(app, base / "skills")
    out += _md_files(app, "agent", base / "agents", root / "agents")
    out += _md_files(app, "style", base / "output-styles", root / "output-styles")
    settings = _json(base / "settings.json")
    perms = settings.get("permissions") if isinstance(settings.get("permissions"), dict) else {}
    rules = {k: [r.strip() for r in perms.get(k) or [] if isinstance(r, str) and r.strip()] for k in ("deny", "ask", "allow")
             if isinstance(perms.get(k), list)}
    if any(rules.values()):
        said = ", ".join(f"{len(v)} {k}" for k, v in rules.items() if v)
        out.append({"app": app, "kind": "rules", "name": "Permission rules", "about": said, "_rules": rules})
    from . import hooks
    for h in hooks._hook_entries(settings.get("hooks"), app):
        raw = _raw_hook(settings["hooks"], h)
        out.append({"app": app, "kind": "hook", "name": h["event"] + (f" on {h['matcher']}" if h["matcher"] else ""),
                    "about": h["command"][:160], "runs": True, "_event": h["event"], "_group": raw})
    out += _servers(app, _json(_home() / ".claude.json").get("mcpServers"))
    return out


def _raw_hook(hooks_: dict, entry: dict) -> dict:
    """The hook as the file has it, so every field it carries comes along."""
    for group in hooks_.get(entry["event"]) or []:
        for h in (group.get("hooks") or []) if isinstance(group, dict) else []:
            if isinstance(h, dict) and entry["command"] == str(h.get("command") or h.get("url") or h.get("prompt") or "").strip() \
                    and entry["matcher"] == str(group.get("matcher") or "").strip():
                return {**({"matcher": group["matcher"]} if group.get("matcher") else {}), "hooks": [h]}
    return {"hooks": []}


def _codex() -> list[dict]:
    app, base = "Codex", _home() / ".codex"
    out = _memory(app, base / "AGENTS.md")
    out += _md_files(app, "command", base / "prompts", paths.root() / "commands")
    out += _skills(app, base / "skills")
    return out + _servers(app, _toml(base / "config.toml").get("mcp_servers"))


def _gemini() -> list[dict]:
    app, base = "Gemini CLI", _home() / ".gemini"
    out = _memory(app, base / "GEMINI.md")
    folder = base / "commands"
    for path in sorted(folder.rglob("*.toml"))[:MAX_ITEMS] if folder.is_dir() else []:
        data = _toml(path)
        prompt = data.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            continue
        about = " ".join(str(data.get("description") or "").split())[:200]
        # Its own words for "what was typed" and "put this command's output here".
        # The second is left as written: a command file never runs anything by itself.
        text = f"---\ndescription: {about}\n---\n\n{prompt.strip().replace('{{args}}', '$ARGUMENTS')}\n"
        rel = path.relative_to(folder).with_suffix(".md")
        out.append({"app": app, "kind": "command", "name": ":".join(rel.with_suffix("").parts), "about": about or _about(prompt),
                    "_text": text, "_to": paths.root() / "commands" / rel})
    return out + _servers(app, _json(base / "settings.json").get("mcpServers"))


def _cursor() -> list[dict]:
    app, base = "Cursor", _home() / ".cursor"
    out = _md_files(app, "command", base / "commands", paths.root() / "commands")
    return out + _servers(app, _json(base / "mcp.json").get("mcpServers"))


# ── Is it here already? ──────────────────────────────────────────────────────
def _settings() -> dict:
    from . import hooks
    return hooks._read(hooks._user_file())


def _memory_now() -> str:
    from .tools import user_memory_file
    path = user_memory_file()
    return (_text(path) or "") if path else ""


def _here(item: dict) -> bool:
    kind = item["kind"]
    if kind == "memory":
        return item["_text"] in _memory_now().replace("\r\n", "\n")
    if kind == "rules":
        have = _settings().get("permissions")
        have = have if isinstance(have, dict) else {}
        return all(r in (have.get(k) or []) for k, v in item["_rules"].items() for r in v)
    if kind == "hook":
        mine = _settings().get("hooks")
        return item["_group"] in ((mine or {}).get(item["_event"]) or []) if isinstance(mine, dict) else False
    if kind == "server":
        from ..mcp import manager
        have = manager._read(manager._user_file()).get("mcpServers")
        return isinstance(have, dict) and item["name"] in have
    return item["_to"].exists()


def _found() -> list[dict]:
    out: list[dict] = []
    for read in (_claude, _codex, _gemini, _cursor):
        out += read()
    counts: dict[str, int] = {}
    for item in out[:MAX_ITEMS]:
        item["id"] = f"{item['app']}/{item['kind']}/{item['name']}"
        counts[item["id"]] = n = counts.get(item["id"], 0) + 1
        if n > 1:
            item["id"] += f"#{n}"                    # two hooks on the same event
    return out[:MAX_ITEMS]


def scan() -> dict:
    items = [{k: v for k, v in i.items() if not k.startswith("_")} | {"runs": bool(i.get("runs")), "here": _here(i)}
             for i in _found()]
    return {"apps": list(dict.fromkeys(i["app"] for i in items)), "items": items}


# ── Copying ──────────────────────────────────────────────────────────────────
def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _own_json(path: Path) -> dict:
    """Our own settings file, to add to. One that can't be read is left alone
    rather than replaced by a file with only the new part in it."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} in Primnox's data folder isn't valid JSON. Fix it first, then import again.")
    return data


def _copy_skill(item: dict) -> None:
    """The folder with its files, but no links: one could point anywhere on the PC."""
    files = [p for p in item["_from"].rglob("*") if p.is_file() and not p.is_symlink()]
    root = item["_from"].resolve()
    files = [p for p in files if root in p.resolve().parents]
    if len(files) > MAX_SKILL_FILES or sum(p.stat().st_size for p in files) > MAX_SKILL_BYTES:
        raise ValueError("It has too many files to copy.")
    tmp = item["_to"].with_name(item["_to"].name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        for p in files:
            dest = tmp / p.relative_to(item["_from"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest)
        tmp.rename(item["_to"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _bring(item: dict) -> None:
    kind = item["kind"]
    if kind == "memory":
        from .tools import user_memory_file
        path = user_memory_file()
        now = _memory_now().rstrip()
        _write(path, (now + "\n\n" if now else "") + f"<!-- From {item['app']}'s {item['name']} -->\n{item['_text']}\n")
    elif kind == "skill":
        _copy_skill(item)
    elif kind == "server":
        from ..mcp import manager
        data = _own_json(manager._user_file())
        servers = data.setdefault("mcpServers", {})
        if not isinstance(servers, dict):
            raise ValueError("mcp.json in Primnox's data folder isn't written as servers.")
        servers[item["name"]] = item["_config"]
        _write(manager._user_file(), json.dumps(data, indent=2, ensure_ascii=False))
    elif kind in ("rules", "hook"):
        from . import hooks
        data = _own_json(hooks._user_file())
        if not all(isinstance(data.get(k, {}), dict) for k in ("permissions", "hooks")):
            raise ValueError("code_settings.json in Primnox's data folder isn't written the way Primnox reads it.")
        if kind == "rules":
            perms = data.setdefault("permissions", {})
            for k, rules in item["_rules"].items():
                perms[k] = list(dict.fromkeys([*(perms.get(k) or []), *rules]))
        else:
            data.setdefault("hooks", {}).setdefault(item["_event"], []).append(item["_group"])
        _write(hooks._user_file(), json.dumps(data, indent=2, ensure_ascii=False))
    else:
        _write(item["_to"], item["_text"])


def apply(ids: list[str]) -> dict:
    """Copy these. Each stands alone: one that can't be copied is named, and the rest still come."""
    wanted = set(ids)
    done, skipped = [], []
    with _lock:
        for item in _found():
            if item["id"] not in wanted:
                continue
            wanted.discard(item["id"])
            if _here(item):
                skipped.append({"name": item["name"], "why": "It is already in Primnox."})
                continue
            try:
                _bring(item)
                done.append({"name": item["name"], "kind": item["kind"], "app": item["app"]})
            except (OSError, ValueError) as exc:
                why = str(exc) if isinstance(exc, ValueError) else "Its files couldn't be copied."
                skipped.append({"name": item["name"], "why": why})
    skipped += [{"name": w.rsplit("/", 1)[-1], "why": "It is no longer there."} for w in sorted(wanted)]
    return {"done": done, "skipped": skipped}
