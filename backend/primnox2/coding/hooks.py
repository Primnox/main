"""Permission rules and hooks for Code sessions.

Two things a project (or the person, for every project) can say in a settings
file, in Claude Code's own shape so a project that already has one just works:

    {"permissions": {"allow": ["Bash(npm test:*)", "Read"],
                     "deny":  ["Bash(rm:*)", "Edit(.env)", "Write(.env)"]},
     "hooks": {"PreToolUse":  [{"matcher": "Bash",
                                "hooks": [{"type": "command", "command": "./check.sh"}]}],
               "PostToolUse": [...], "Stop": [...], "SessionStart": [...]}}

Files, later ones adding to earlier ones:

    <app data>/code_settings.json     the person's own, for every project
    <project>/.claude/settings.json            \\ a project's, shared
    <project>/.claude/settings.local.json       > (Claude Code's names)
    <project>/.primnox/settings.json            > or Primnox's own
    <project>/.primnox/settings.local.json     /

A DENY rule always applies: it only ever takes something away. An ALLOW rule
or a hook is different: it runs commands, or waves them through, and a folder
you just cloned could carry one. So whatever a PROJECT file adds there waits
until the person approves it (`trust`), and approval is tied to the exact text:
change one hook and it waits again. The person's own file needs no approval.

A hook is a command. It gets the event as JSON on stdin and answers with its
exit code: 0 carries on (any JSON it prints may add context or decide), 2
blocks and its stderr goes to the model, anything else is shown and ignored.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .. import paths
from .sessions import _CHAINING

EVENTS = ("PreToolUse", "PostToolUse", "Stop", "SessionStart")
DEFAULT_TIMEOUT_S = 30
MAX_TIMEOUT_S = 300
MAX_OUTPUT = 4000

# Claude Code's tool names, as people write them in a settings file. A rule or
# matcher may use either these or Primnox's own names.
ALIASES = {
    "bash": "code_run", "powershell": "code_run",
    "read": "code_read", "edit": "code_edit", "multiedit": "code_edit", "write": "code_write",
    "glob": "code_list", "ls": "code_list", "grep": "code_search",
    "task": "code_agent", "webfetch": "code_browser",
}
_PATH_TOOLS = {"code_read", "code_edit", "code_write"}

_lock = threading.Lock()


def canonical(name: str) -> str:
    text = (name or "").strip()
    return ALIASES.get(text.lower(), text.lower())


# ── Reading the settings files ───────────────────────────────────────────────
def _user_file() -> Path:
    return paths.root() / "code_settings.json"


def _project_files(folder: Path) -> list[Path]:
    return [folder / ".claude" / "settings.json", folder / ".claude" / "settings.local.json",
            folder / ".primnox" / "settings.json", folder / ".primnox" / "settings.local.json"]


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _strings(value) -> list[str]:
    return [v.strip() for v in value if isinstance(v, str) and v.strip()] if isinstance(value, list) else []


def _hook_entries(raw, source: str) -> list[dict]:
    """Flatten {"PreToolUse": [{"matcher", "hooks": [{"command"}]}]} into one
    row per command, dropping anything malformed."""
    out: list[dict] = []
    if not isinstance(raw, dict):
        return out
    for event in EVENTS:
        groups = raw.get(event)
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            matcher = group.get("matcher") if isinstance(group.get("matcher"), str) else ""
            for hook in group.get("hooks") or []:
                if not isinstance(hook, dict) or hook.get("type", "command") != "command":
                    continue
                command = hook.get("command")
                if not isinstance(command, str) or not command.strip():
                    continue
                try:
                    timeout = min(MAX_TIMEOUT_S, max(1, int(hook.get("timeout") or DEFAULT_TIMEOUT_S)))
                except (TypeError, ValueError):
                    timeout = DEFAULT_TIMEOUT_S
                out.append({"event": event, "matcher": matcher.strip(), "command": command.strip(),
                            "timeout": timeout, "source": source})
    return out


@dataclass
class Config:
    deny: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)         # in force: the person's, plus approved project ones
    hooks: list[dict] = field(default_factory=list)        # in force
    waiting_allow: list[str] = field(default_factory=list)  # from the project, not approved
    waiting_hooks: list[dict] = field(default_factory=list)
    digest: str = ""

    @property
    def waiting(self) -> bool:
        return bool(self.waiting_allow or self.waiting_hooks)


def _key(folder: Path | str) -> str:
    return str(Path(folder).resolve()).lower()


def _trust_file() -> Path:
    return paths.root() / "code_hooks_trust.json"


def _trusted_digest(folder: Path) -> str | None:
    try:
        return json.loads(_trust_file().read_text(encoding="utf-8")).get(_key(folder))
    except (OSError, ValueError):
        return None


def load(folder: Path | str | None) -> Config:
    cfg = Config()
    if folder is None:
        return cfg
    folder = Path(folder)
    user = _read(_user_file())
    perms = user.get("permissions") if isinstance(user.get("permissions"), dict) else {}
    cfg.deny += _strings(perms.get("deny"))
    cfg.allow += _strings(perms.get("allow"))
    cfg.hooks += _hook_entries(user.get("hooks"), "your settings")

    p_allow: list[str] = []
    p_hooks: list[dict] = []
    for file in _project_files(folder):
        data = _read(file)
        if not data:
            continue
        perms = data.get("permissions") if isinstance(data.get("permissions"), dict) else {}
        cfg.deny += _strings(perms.get("deny"))            # taking away needs no approval
        p_allow += _strings(perms.get("allow"))
        p_hooks += _hook_entries(data.get("hooks"), f".{file.parent.name}/{file.name}")
    cfg.deny = list(dict.fromkeys(cfg.deny))
    if p_allow or p_hooks:
        cfg.digest = hashlib.sha256(json.dumps(
            [sorted(set(p_allow)), [(h["event"], h["matcher"], h["command"], h["timeout"]) for h in p_hooks]],
            sort_keys=True).encode()).hexdigest()
        if _trusted_digest(folder) == cfg.digest:
            cfg.allow += p_allow
            cfg.hooks += p_hooks
        else:
            cfg.waiting_allow, cfg.waiting_hooks = list(dict.fromkeys(p_allow)), p_hooks
    cfg.allow = list(dict.fromkeys(cfg.allow))
    return cfg


def trust(folder: Path | str) -> str | None:
    """Approve what the project's files currently say. Returns what was approved."""
    folder = Path(folder)
    cfg = load(folder)
    if not cfg.digest:
        return None
    with _lock:
        try:
            data = json.loads(_trust_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data[_key(folder)] = cfg.digest
        _trust_file().parent.mkdir(parents=True, exist_ok=True)
        _trust_file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    return cfg.digest


def revoke(folder: Path | str) -> None:
    with _lock:
        try:
            data = json.loads(_trust_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if data.pop(_key(folder), None) is not None:
            _trust_file().write_text(json.dumps(data, indent=1), encoding="utf-8")


def summary(folder: Path | str | None) -> dict:
    """What a screen shows: the rules and hooks in force, and what waits."""
    cfg = load(folder)
    return {"deny": cfg.deny, "allow": cfg.allow, "hooks": cfg.hooks,
            "waiting": {"allow": cfg.waiting_allow, "hooks": cfg.waiting_hooks} if cfg.waiting else None}


# ── Rules ────────────────────────────────────────────────────────────────────
def _glob_re(pattern: str) -> re.Pattern:
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif c == "*":
            out.append("[^/]*")
            i += 1
        elif c == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(c))
            i += 1
    return re.compile("^" + "".join(out) + "$", re.IGNORECASE)


def _relative(path: str, folder: Path) -> str:
    text = (path or "").replace("\\", "/").strip()
    try:
        p = Path(path)
        if p.is_absolute():
            text = p.resolve().relative_to(folder.resolve()).as_posix()
    except (ValueError, OSError):
        pass
    while text.startswith("./"):
        text = text[2:]
    return text.lstrip("/") if not Path(path or "").is_absolute() else text


def _path_matches(spec: str, path: str, folder: Path) -> bool:
    rel = _relative(path, folder)
    spec = spec.replace("\\", "/").strip()
    anchored = spec.startswith("/")
    spec = spec.lstrip("/")
    while spec.startswith("./"):
        spec = spec[2:]
    if spec in ("", "*", "**"):
        return True
    if "/" in spec or anchored:
        return bool(_glob_re(spec).match(rel))
    # Like a .gitignore line, a bare name matches at any depth.
    return any(_glob_re(spec).match(part) for part in rel.split("/"))


def _command_matches(spec: str, command: str, *, strict: bool) -> bool:
    text = " ".join((command or "").split())
    spec = " ".join(spec.split())
    if not text:
        return False
    # An allow never stretches over a chained command; a deny looks at each part.
    if _CHAINING.search(text):
        if strict:
            return False
        return any(_command_matches(spec, part, strict=False)
                   for part in _CHAINING.split(text) if part.strip())
    if spec.endswith(":*"):
        base = spec[:-2].rstrip()
        return text == base or text.startswith(base + " ")
    if "*" in spec or "?" in spec:
        return fnmatch.fnmatchcase(text.lower(), spec.lower())
    return text == spec


_RULE = re.compile(r"^\s*([A-Za-z_][\w-]*)\s*(?:\((.*)\))?\s*$", re.DOTALL)


def rule_matches(rule: str, name: str, arguments: dict, folder: Path, *, strict: bool) -> bool:
    m = _RULE.match(rule or "")
    if m is None:
        return False
    tool = canonical(m.group(1))
    if tool != canonical(name):
        return False
    spec = m.group(2)
    if spec is None or spec.strip() in ("", "*"):
        return True
    if tool == "code_run":
        return _command_matches(spec, str(arguments.get("command") or ""), strict=strict)
    if tool in _PATH_TOOLS:
        return _path_matches(spec, str(arguments.get("path") or ""), folder)
    if tool == "code_search":
        return fnmatch.fnmatchcase(str(arguments.get("pattern") or ""), spec)
    return False


def denied_by(cfg: Config, name: str, arguments: dict, folder: Path) -> str | None:
    return next((r for r in cfg.deny if rule_matches(r, name, arguments, folder, strict=False)), None)


def allowed_by(cfg: Config, name: str, arguments: dict, folder: Path) -> str | None:
    return next((r for r in cfg.allow if rule_matches(r, name, arguments, folder, strict=True)), None)


# ── Running hooks ────────────────────────────────────────────────────────────
@dataclass
class Outcome:
    blocked: bool = False
    reason: str = ""
    decision: str | None = None      # a PreToolUse hook's own: "allow" | "deny" | "ask"
    context: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)   # what went wrong, for the person


def _matcher_ok(matcher: str, name: str) -> bool:
    if matcher in ("", "*"):
        return True
    names = {name, canonical(name)} | {a for a, c in ALIASES.items() if c == canonical(name)}
    try:
        rx = re.compile(f"^(?:{matcher})$", re.IGNORECASE)
    except re.error:
        return False
    return any(rx.match(n) for n in names)


def _run_one(hook: dict, folder: Path, payload: dict) -> tuple[int | None, str, str]:
    env = {**os.environ, "PRIMNOX_PROJECT_DIR": str(folder), "CLAUDE_PROJECT_DIR": str(folder)}
    try:
        proc = subprocess.run(hook["command"], shell=True, cwd=str(folder), env=env,
                              input=json.dumps(payload), capture_output=True, text=True,
                              timeout=hook["timeout"], encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return None, "", f"timed out after {hook['timeout']}s"
    except OSError as exc:
        return None, "", f"could not run: {exc}"
    return proc.returncode, (proc.stdout or "")[:MAX_OUTPUT], (proc.stderr or "")[:MAX_OUTPUT]


def run(event: str, folder: Path | str | None, payload: dict, *, name: str = "",
        session_id: str | None = None, cfg: Config | None = None) -> Outcome:
    """Run every hook for `event` (matching `name` for tool events) and
    combine what they said. Never raises: a broken hook is a note, not a crash."""
    out = Outcome()
    if folder is None:
        return out
    folder = Path(folder)
    cfg = cfg or load(folder)
    body = {"hook_event_name": event, "cwd": str(folder), "session_id": session_id, **payload}
    for hook in cfg.hooks:
        if hook["event"] != event or (event in ("PreToolUse", "PostToolUse") and not _matcher_ok(hook["matcher"], name)):
            continue
        code, stdout, stderr = _run_one(hook, folder, body)
        label = hook["command"][:80]
        if code is None:
            out.notes.append(f"Hook `{label}` {stderr}")
            continue
        if code == 2:
            out.blocked = True
            out.reason = (stderr.strip() or stdout.strip() or f"Blocked by hook `{label}`.")
            return out
        if code != 0:
            out.notes.append(f"Hook `{label}` failed (exit {code}): {(stderr.strip() or stdout.strip())[:300]}")
            continue
        text = stdout.strip()
        if not text:
            continue
        try:
            data = json.loads(text)
        except ValueError:
            out.context.append(text)        # plain output is context, as for SessionStart
            continue
        if not isinstance(data, dict):
            continue
        special = data.get("hookSpecificOutput") if isinstance(data.get("hookSpecificOutput"), dict) else {}
        decision = special.get("permissionDecision") or data.get("decision")
        reason = str(special.get("permissionDecisionReason") or data.get("reason") or "").strip()
        if decision in ("block", "deny"):
            out.blocked, out.reason = True, reason or f"Blocked by hook `{label}`."
            return out
        if decision in ("allow", "approve"):
            out.decision = out.decision or "allow"
        elif decision == "ask":
            out.decision = "ask"
        extra = special.get("additionalContext") or data.get("additionalContext")
        if isinstance(extra, str) and extra.strip():
            out.context.append(extra.strip())
    return out


# ── What the tool runner and scheduler call ──────────────────────────────────
@dataclass
class Gate:
    """What stands between a tool call and its permission question."""
    refusal: str | None = None     # said to the model; the call does not run
    approved: str | None = None    # a rule or hook that waves it through, and why


def before_tool(name: str, arguments: dict, folder: Path | None, session_id: str | None) -> Gate:
    if folder is None:
        return Gate()
    cfg = load(folder)
    rule = denied_by(cfg, name, arguments, folder)
    if rule:
        return Gate(refusal=f"Your project's rules deny this: `{rule}`. Do not try it again or find another way "
                            "round it; continue without it, or ask the user to change the rule.")
    hooked = run("PreToolUse", folder, {"tool_name": name, "tool_input": arguments}, name=name,
                 session_id=session_id, cfg=cfg)
    if hooked.blocked:
        return Gate(refusal=f"A hook blocked this call: {hooked.reason} Fix what it says, or continue without it.")
    allow = allowed_by(cfg, name, arguments, folder)
    if hooked.decision == "ask":
        return Gate()
    if hooked.decision == "allow":
        return Gate(approved="a hook")
    if allow:
        return Gate(approved=f"the rule `{allow}`")
    return Gate()


def after_tool(name: str, arguments: dict, result: dict, folder: Path | None, session_id: str | None) -> list[str]:
    """Words to add to what the model reads after a tool ran (hook context, a
    blocking hook's reason, notes about hooks that broke)."""
    if folder is None:
        return []
    out = run("PostToolUse", folder,
              {"tool_name": name, "tool_input": arguments,
               "tool_response": {"status": result.get("status"), "summary": result.get("summary"),
                                 "output": (result.get("output") or "")[:2000]}},
              name=name, session_id=session_id)
    lines = list(out.context)
    if out.blocked:
        lines.append(f"A hook objects to this result: {out.reason}")
    lines += out.notes
    return lines


def stop_gate(folder: Path | None, session_id: str | None) -> str | None:
    """Stop hooks: text to send the model back with, or None to let it finish."""
    if folder is None:
        return None
    out = run("Stop", folder, {}, session_id=session_id)
    return out.reason if out.blocked else None


_started: dict[str, str] = {}


def session_start(folder: Path | None, session_id: str | None) -> str:
    """Text SessionStart hooks add to a session's prompt.

    The hooks run once per session while the app is open; the prompt is built
    again for every request, so what they said is kept and repeated."""
    if folder is None or not session_id:
        return ""
    with _lock:
        if session_id in _started:
            return _started[session_id]
    out = run("SessionStart", folder, {}, session_id=session_id)
    text = "\n".join(out.context)
    with _lock:
        _started[session_id] = text
    return text
