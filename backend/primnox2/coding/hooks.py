"""Permission rules and hooks for Code sessions.

Two things a project (or the person, for every project) can say in a settings
file, in Claude Code's own shape so a project that already has one just works:

    {"permissions": {"allow": ["Bash(npm test:*)", "Read"],
                     "ask":   ["Bash(git push:*)"],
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

A DENY rule always applies: it only ever takes something away. So does an ASK
rule: what it names asks every time, whatever the mode, an allow rule or a hook
says. An ALLOW rule
or a hook is different: it runs commands, or waves them through, and a folder
you just cloned could carry one. So whatever a PROJECT file adds there waits
until the person approves it (`trust`), and approval is tied to the exact text:
change one hook and it waits again. The person's own file needs no approval.

A hook is a command, an address or a question (hook_kinds.py runs them):

    {"type": "command", "command": "./check.sh"}     the event is JSON on stdin; exit 0
        carries on (any JSON it prints may add context or decide), 2 blocks and its
        stderr goes to the model, anything else is shown and ignored. "async" runs it
        without waiting; "asyncRewake" also sends the session back to work on exit 2.
    {"type": "http", "url": "https://…"}             the event is POSTed; the JSON it
        answers means what a command's would.
    {"type": "prompt", "prompt": "Block …"}          the session's model says yes or no.

Any of them may carry "if" (a permission rule such as "Bash(git push *)", for tool
events), "timeout", and "onFailure": "block" for a check that must have worked.

Events: SessionStart and SessionEnd (the session is archived or deleted);
UserPromptSubmit (may add context, or refuse the message), Stop and StopFailure;
PreToolUse, PostToolUse and PostToolUseFailure; SubagentStart and SubagentStop;
Notification (Primnox is waiting for an answer); DirectoryAdded. Only the first, UserPromptSubmit,
PreToolUse, PostToolUse, PostToolUseFailure, SubagentStart and Stop are listened to;
the others are told and not asked.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import posixpath
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .. import paths
from . import hook_kinds
from .sessions import _CHAINING

EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure",
          "SubagentStart", "SubagentStop", "Notification", "DirectoryAdded", "Stop", "StopFailure",
          "SessionEnd")
# Whose matcher is a tool (or agent) name.
TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")
MATCHED = ("PreToolUse", "PostToolUse", "PostToolUseFailure", "SubagentStart", "SubagentStop")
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
                made = hook_kinds.clean(event, hook)
                if made is None:
                    continue
                try:
                    timeout = min(MAX_TIMEOUT_S, max(1, int(hook.get("timeout") or DEFAULT_TIMEOUT_S)))
                except (TypeError, ValueError):
                    timeout = DEFAULT_TIMEOUT_S
                out.append({"event": event, "matcher": matcher.strip(), **made, "timeout": timeout, "source": source})
    return out


@dataclass
class Config:
    deny: list[str] = field(default_factory=list)
    ask: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)         # in force: the person's, plus approved project ones
    hooks: list[dict] = field(default_factory=list)        # in force
    waiting_allow: list[str] = field(default_factory=list)  # from the project, not approved
    waiting_hooks: list[dict] = field(default_factory=list)
    digest: str = ""

    @property
    def waiting(self) -> bool:
        return bool(self.waiting_allow or self.waiting_hooks)


def _fingerprint(hook: dict):
    """What approving a project's hook agrees to: every field that changes what
    it does. A plain command keeps the short form, so one approved before hooks
    had other kinds is still approved."""
    plain = (hook["event"], hook["matcher"], hook["command"], hook["timeout"])
    rest = {k: v for k, v in hook.items() if k not in ("event", "matcher", "command", "timeout", "source")}
    return plain if rest == {"type": "command"} else (*plain, rest)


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
    cfg.ask += _strings(perms.get("ask"))
    cfg.allow += _strings(perms.get("allow"))
    cfg.allow += own_rules(folder)
    cfg.hooks += _hook_entries(user.get("hooks"), "your settings")
    try:
        from . import plugins
        cfg.hooks += plugins.hook_entries()         # turned on by the person, in plugins.py
    except Exception:  # pragma: no cover
        pass

    p_allow: list[str] = []
    p_hooks: list[dict] = []
    for file in _project_files(folder):
        data = _read(file)
        if not data:
            continue
        perms = data.get("permissions") if isinstance(data.get("permissions"), dict) else {}
        cfg.deny += _strings(perms.get("deny"))            # taking away needs no approval
        cfg.ask += _strings(perms.get("ask"))              # nor does asking more
        p_allow += _strings(perms.get("allow"))
        p_hooks += _hook_entries(data.get("hooks"), f"{file.parent.name}/{file.name}")
    cfg.deny = list(dict.fromkeys(cfg.deny))
    cfg.ask = list(dict.fromkeys(cfg.ask))
    if p_allow or p_hooks:
        cfg.digest = hashlib.sha256(json.dumps(
            [sorted(set(p_allow)), [_fingerprint(h) for h in p_hooks]],
            sort_keys=True).encode()).hexdigest()
        if _trusted_digest(folder) == cfg.digest:
            cfg.allow += p_allow
            cfg.hooks += p_hooks
        else:
            cfg.waiting_allow, cfg.waiting_hooks = list(dict.fromkeys(p_allow)), p_hooks
    cfg.allow = list(dict.fromkeys(cfg.allow))
    return cfg


def _own_file() -> Path:
    return paths.root() / "code_project_rules.json"


def own_rules(folder: Path | str) -> list[str]:
    """What the person always allows in this one project. Kept in the app's data
    and not in the project: there it would wait for approval like any rule a
    cloned folder brings, and approving it would approve the folder's own too."""
    return _strings(_read(_own_file()).get(_key(folder)))


def set_own_rules(folder: Path | str, rules: list[str]) -> list[str]:
    kept = list(dict.fromkeys(r.strip() for r in rules if isinstance(r, str) and _RULE.match(r)))
    with _lock:
        data = _read(_own_file())
        data.pop(_key(folder), None)
        if kept:
            data[_key(folder)] = kept
        _own_file().parent.mkdir(parents=True, exist_ok=True)
        _own_file().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return kept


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


def _shown(hook: dict) -> dict:
    """A hook as the screen gets it: a header may hold a key, which it has no use for."""
    return {k: v for k, v in hook.items() if k != "headers"}


def summary(folder: Path | str | None) -> dict:
    """What a screen shows: the rules and hooks in force, and what waits."""
    cfg = load(folder)
    return {"deny": cfg.deny, "ask": cfg.ask, "allow": cfg.allow,
            "own": own_rules(folder) if folder is not None else [],
            "hooks": [_shown(h) for h in cfg.hooks],
            "waiting": ({"allow": cfg.waiting_allow, "hooks": [_shown(h) for h in cfg.waiting_hooks]}
                        if cfg.waiting else None)}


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
    """The path as the project sees it: relative, forward slashes, and with
    `..` and `.` folded away, so "src/../secrets/k" is "secrets/k"."""
    raw = (path or "").strip()
    text = raw.replace("\\", "/")
    absolute = Path(raw).is_absolute() or bool(re.match(r"^[A-Za-z]:/", text))
    # Windows calls "/p/secrets/k" relative (it names no drive), yet it opens
    # a real place: when that place is in the project, the rules must see it.
    if absolute or text.startswith("/"):
        try:
            text = Path(raw).resolve().relative_to(folder.resolve()).as_posix()
        except (ValueError, OSError):
            if absolute:
                return posixpath.normpath(text)      # outside the project: kept absolute
    text = posixpath.normpath(text.lstrip("/")) if text else ""
    return "" if text == "." else text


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


# Words that run the command after them: "sudo rm x" is rm, for a deny rule.
_WRAPPERS = {"sudo", "doas", "env", "nohup", "time", "command", "exec", "nice", "ionice", "xargs",
             "call", "builtin", "stdbuf", "timeout", "watch", "&", "."}
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_QUOTED = re.compile(r"\"([^\"]*)\"|'([^']*)'")


def _program(word: str) -> str:
    """"/bin/rm", "C:\\Tools\\rm.exe" and "\"rm\"" are all rm."""
    word = word.strip("\"'")
    return re.split(r"[\\/]", word)[-1].lower().removesuffix(".exe").removesuffix(".cmd").removesuffix(".bat")


def _simple_match(spec: str, text: str, *, fold: bool) -> bool:
    a, b = (spec.lower(), text.lower()) if fold else (spec, text)
    if a.endswith(":*"):
        base = a[:-2].rstrip()
        return b == base or b.startswith(base + " ")
    if "*" in a or "?" in a:
        return fnmatch.fnmatchcase(b, a)
    return b == a


def _deny_forms(text: str) -> list[str]:
    """Every way one command could be read by a deny rule: as written, with
    its program reduced to a bare name, and with wrappers and VAR=value
    prefixes dropped."""
    words = text.split(" ")
    forms = [text]
    i = 0
    while i < len(words):
        w = words[i]
        if _ASSIGN.match(w):
            i += 1
            continue
        prog = _program(w)
        forms.append(" ".join([prog, *words[i + 1:]]))
        if prog in _WRAPPERS:
            i += 1
            # sudo -u root rm: skip the wrapper's own flags (and one value after a short flag)
            while i < len(words) and words[i].startswith("-"):
                i += 2 if (len(words[i]) == 2 and prog in ("sudo", "doas", "nice", "timeout")) else 1
            continue
        break
    return forms


def _command_matches(spec: str, command: str, *, strict: bool, depth: int = 0) -> bool:
    raw = command or ""
    text = " ".join(raw.split())
    spec = " ".join(spec.split())
    if not text:
        return False
    # Chaining is looked for in the command AS WRITTEN: folding whitespace
    # first turned "npm test<newline>rm x" into one innocent-looking line.
    chained = bool(_CHAINING.search(raw))
    if strict:
        # An allow never stretches over a chained command, and is read exactly as written.
        return not chained and _simple_match(spec, text, fold=False)
    # A deny is read every way the command could run: each part of a chain,
    # each quoted string (bash -c "rm -rf x"), any program path, case or wrapper.
    if depth > 3:
        return False
    parts = ([" ".join(p.split()) for p in _CHAINING.split(raw) if p.strip()] if chained else [text])
    for part in parts:
        if any(_simple_match(spec, form, fold=True) for form in _deny_forms(part)):
            return True
    for m in _QUOTED.finditer(text):
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        if inner and inner.strip() != text and _command_matches(spec, inner, strict=False, depth=depth + 1):
            return True
    if len(parts) > 1:
        return any(_command_matches(spec, p, strict=False, depth=depth + 1) for p in parts if _QUOTED.search(p))
    return False


_RULE = re.compile(r"^\s*([A-Za-z_][\w-]*)\s*(?:\((.*)\))?\s*$", re.DOTALL)


def _site_of(arguments: dict, session: "str | None") -> str:
    """The site a browser call is about: the address it names, or the page that is open."""
    from urllib.parse import urlsplit

    from . import browser, tools
    live = None if arguments.get("url") else browser.get(session)
    try:
        return (urlsplit(live.url if live else tools._address(str(arguments.get("url") or ""))).hostname or "").lower()
    except ValueError:
        return ""


def rule_matches(rule: str, name: str, arguments: dict, folder: Path, *, strict: bool, session: "str | None" = None) -> bool:
    m = _RULE.match(rule or "")
    if m is None:
        return False
    tool, called = canonical(m.group(1)), canonical(name)
    # A project that keeps Primnox off the browser, or off a site, means using the page as well as opening it.
    if tool == "code_browser" and called == "code_page" and not strict:
        called = tool
    # "mcp__github" covers every tool of that MCP server, as in Claude Code.
    if tool != called and not (tool.startswith("mcp__") and tool.count("__") == 1 and called.startswith(tool + "__")):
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
    if tool == "code_browser" and spec.strip().lower().startswith("domain:"):
        site, asked = spec.strip()[7:].strip().lower(), _site_of(arguments, session)
        return bool(site) and (asked == site.removeprefix("*.") and not site.startswith("*.") or asked.endswith("." + site.removeprefix("*.")))
    return False


def denied_by(cfg: Config, name: str, arguments: dict, folder: Path, session: "str | None" = None) -> str | None:
    return next((r for r in cfg.deny if rule_matches(r, name, arguments, folder, strict=False, session=session)), None)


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


# What background hooks said, by session, until the model next reads something:
# (text, whether it was found serious enough to go back to work for).
_late: dict[str, list[tuple[str, bool]]] = {}
_wakes: dict[str, int] = {}
MAX_WAKES = 5                 # in a row, before the person has said anything
WAKE_HEAD = "A check that ran in the background found something:"


def take_late(session_id: str | None, *, serious_only: bool = False) -> list[str]:
    with _lock:
        rows = _late.pop(session_id or "", [])
        if serious_only and (rest := [r for r in rows if not r[1]]):
            _late[session_id or ""] = rest
    return [text for text, serious in rows if serious or not serious_only]


def _wake(session_id: str) -> None:
    """Nothing is running that would read it: ask the session to look."""
    from . import goals, schedules
    if schedules._busy(session_id) or schedules._gone(session_id):
        return                                          # read by the running reply (after_tool, stop_gate)
    with _lock:
        if _wakes.get(session_id, 0) >= MAX_WAKES:
            return
        _wakes[session_id] = _wakes.get(session_id, 0) + 1
    found = take_late(session_id, serious_only=True)
    if found:
        goals._continue(session_id, f"{WAKE_HEAD}\n\n" + "\n\n".join(found))


def _background(hook: dict, folder: Path, body: dict, session_id: str | None) -> None:
    """Run a hook nobody waits for, and keep what it says for the model's next look."""
    code, stdout, stderr = hook_kinds.run_one(hook, folder, body)
    if not session_id:
        return
    serious = bool(hook.get("rewake")) and code == 2
    text = (stderr.strip() or stdout.strip()) if serious else ""
    if not serious and code == 0 and stdout.strip():
        try:
            data = json.loads(stdout)
        except ValueError:
            return                                      # a log, not an answer
        special = data.get("hookSpecificOutput") if isinstance(data, dict) else None
        text = str((special.get("additionalContext") if isinstance(special, dict) else None)
                   or (data.get("additionalContext") if isinstance(data, dict) else None) or "").strip()
    if not text:
        return
    with _lock:
        _late.setdefault(session_id, []).append((text[:MAX_OUTPUT], serious))
    if serious:
        from ..storage import db
        try:
            _wake(session_id)
        finally:
            db.close_connection()


def _wanted(hook: dict, event: str, name: str, payload: dict, folder: Path) -> bool:
    if hook["event"] != event or (event in MATCHED and not _matcher_ok(hook["matcher"], name)):
        return False
    rule = hook.get("if")
    if not rule:
        return True
    if event not in TOOL_EVENTS:
        return False                                    # nothing for the rule to look at
    # A rule that can't be read lets the hook run: it may be there to stop something.
    return _RULE.match(rule) is None or rule_matches(rule, name, payload.get("tool_input") or {}, folder, strict=False)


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
    wanted = [h for h in cfg.hooks if _wanted(h, event, name, payload, folder)]
    for hook in wanted:
        if hook.get("async"):
            threading.Thread(target=_background, args=(hook, folder, body, session_id), name="code-hook-async",
                             daemon=True).start()
    for hook in wanted:
        if hook.get("async"):
            continue
        code, stdout, stderr = hook_kinds.run_one(hook, folder, body)
        label = hook["command"][:80]
        if code not in (0, 2) and hook.get("must_work"):
            out.blocked = True
            out.reason = (f"The hook `{label}` has to work for this to go ahead, and it "
                          + (stderr if code is None else f"failed (exit {code}): {(stderr.strip() or stdout.strip())[:300]}"))
            return out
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
        except (ValueError, RecursionError):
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
    must_ask: str | None = None    # a protected file: asked every time, whatever the mode or rules say


# Files whose change runs code or widens what Primnox may do, or that hold
# secrets. A write to one always asks: Edits mode, an allow rule or an
# approving hook does not cover it. A deny rule still refuses outright.
PROTECTED = (
    ".git/**",                                  # .git/hooks/* runs on the next commit
    ".primnox/settings.json", ".primnox/settings.local.json",
    ".claude/settings.json", ".claude/settings.local.json",
    ".mcp.json", ".primnox/agents/**", ".claude/agents/**",
    ".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", ".npmrc", ".pypirc",
    ".github/workflows/**", ".vscode/tasks.json", ".vscode/settings.json",
)
_WRITE_TOOLS = {"code_edit", "code_write"}


def protected(path: str, folder: Path) -> str | None:
    """The protected pattern `path` falls under, or None."""
    if ".git" in [part.lower() for part in _relative(path, folder).split("/")]:
        return ".git/**"                        # a nested repository's (a submodule's) too
    return next((p for p in PROTECTED if _path_matches(p if "/" in p else p, path, folder)
                 or (p.endswith("/**") and _relative(path, folder).lower().startswith(p[:-3].lower() + "/"))),
                None)


def before_tool(name: str, arguments: dict, folder: Path | None, session_id: str | None) -> Gate:
    if folder is None:
        return Gate()
    cfg = load(folder)
    # A file in a folder added to the session is judged as that folder's own too,
    # or ".env" and ".git/" there would be nothing special.
    from . import dirs
    also = dirs.root_of(str(arguments.get("path") or ""), session_id) if canonical(name) in _PATH_TOOLS else None
    places = [folder] + ([also] if also is not None else [])
    rule = next((r for p in places if (r := denied_by(cfg, name, arguments, p, session_id))), None)
    if rule:
        return Gate(refusal=f"Your project's rules deny this: `{rule}`. Do not try it again or find another way "
                            "round it; continue without it, or ask the user to change the rule.")
    hooked = run("PreToolUse", folder, {"tool_name": name, "tool_input": arguments}, name=name,
                 session_id=session_id, cfg=cfg)
    if hooked.blocked:
        return Gate(refusal=f"A hook blocked this call: {hooked.reason} Fix what it says, or continue without it.")
    if canonical(name) in _WRITE_TOOLS:
        guarded = next((g for p in places if (g := protected(str(arguments.get("path") or ""), p))), None)
        if guarded:
            return Gate(must_ask=guarded)
    allow = allowed_by(cfg, name, arguments, folder)
    asked = next((r for r in cfg.ask for p in places if rule_matches(r, name, arguments, p, strict=False, session=session_id)), None)
    if asked:
        return Gate(must_ask=asked)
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
    failed = result.get("status") == "error"
    out = run("PostToolUseFailure" if failed else "PostToolUse", folder,
              {"tool_name": name, "tool_input": arguments,
               "tool_response": {"status": result.get("status"), "summary": result.get("summary"),
                                 "output": (result.get("output") or "")[:2000]}},
              name=name, session_id=session_id)
    lines = list(out.context) + [f"{WAKE_HEAD} {t}" for t in take_late(session_id)]
    if out.blocked:
        lines.append(f"A hook objects to this result: {out.reason}")
    lines += out.notes
    return lines


def stop_gate(folder: Path | None, session_id: str | None, *, again: bool = False, turn_id: str | None = None,
              reply: str = "") -> str | None:
    """Stop hooks: text to send the model back with, or None to let it finish.
    `again` (stop_hook_active) tells a hook it already sent the model back once."""
    if folder is None:
        return None
    found = take_late(session_id, serious_only=True)
    if found:
        return "\n\n".join([WAKE_HEAD, *found])
    cfg = load(folder)
    payload: dict = {"stop_hook_active": again, "last_assistant_message": (reply or "")[-4000:]}
    if turn_id and any(h["event"] == "Stop" and h.get("type") == "prompt" for h in cfg.hooks):
        # A command can look at the project itself; a model has only what it is told.
        from . import goals
        payload["tools_used"] = goals._evidence(turn_id)
    out = run("Stop", folder, payload, session_id=session_id, cfg=cfg)
    return out.reason if out.blocked else None


def prompt_gate(folder: Path | None, session_id: str | None, text: str) -> Outcome:
    """UserPromptSubmit: refuse a message before the model sees it, or add to what it reads."""
    if not text.startswith(WAKE_HEAD):
        with _lock:
            _wakes.pop(session_id or "", None)
    out = run("UserPromptSubmit", folder, {"prompt": text}, session_id=session_id)
    if not out.blocked:
        out.context += [f"{WAKE_HEAD} {t}" for t in take_late(session_id)]
    return out


def tell(event: str, folder: Path | str | None, session_id: str | None, payload: dict | None = None,
         *, name: str = "", wait: bool = False) -> None:
    """Run hooks that are told and not asked. Off the caller's thread: nothing waits for them,
    except where the folder is about to go (`wait`)."""
    if folder is None:
        return
    cfg = load(folder)
    if not any(h["event"] == event for h in cfg.hooks):
        return
    if wait:
        run(event, folder, payload or {}, name=name, session_id=session_id, cfg=cfg)
        return
    threading.Thread(target=run, args=(event, folder, payload or {}), name="code-hook", daemon=True,
                     kwargs={"name": name, "session_id": session_id, "cfg": cfg}).start()


_started: dict[str, str] = {}


def session_start(folder: Path | None, session_id: str | None) -> str:
    """Text SessionStart hooks add to a session's prompt.

    The hooks run once per session while the app is open; the prompt is built
    again for every request, so what they said is kept and repeated."""
    if folder is None or not session_id:
        return ""
    cfg = load(folder)
    mine = [(h["command"], h["timeout"]) for h in cfg.hooks if h["event"] == "SessionStart"]
    if not mine:
        return ""
    # Keyed by the hooks too: hooks approved (or changed) after the session
    # began run then, rather than the empty answer from before being kept.
    key = session_id + "\0" + json.dumps(mine)
    with _lock:
        if key in _started:
            return _started[key]
    out = run("SessionStart", folder, {}, session_id=session_id, cfg=cfg)
    text = "\n".join(out.context)
    with _lock:
        _started[key] = text
    return text
