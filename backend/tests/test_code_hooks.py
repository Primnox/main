"""Permission rules and hooks for Code sessions (coding/hooks.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from primnox2.coding import hooks, sessions
from primnox2.coding import tools as code_tools
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture
def project(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(code_tools, "_shell", lambda: [sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=1\n", encoding="utf-8")
    return tmp_path


def _settings(folder: Path, data: dict, name: str = ".primnox/settings.json") -> None:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _py(code: str) -> str:
    return f'"{sys.executable}" -c "{code}"'


def _call(conv: str, name: str, args: dict) -> dict:
    token = code_tools.ACTIVE.set(sessions.folder_for(conv))
    try:
        return runtime.execute(name, args, ToolContext(job_id="j", turn_id=None, conversation_id=conv))
    finally:
        code_tools.ACTIVE.reset(token)


# ── rules ────────────────────────────────────────────────────────────────────
def test_command_rules():
    f = Path("/p")
    deny = lambda rule, cmd: hooks.rule_matches(rule, "code_run", {"command": cmd}, f, strict=False)
    allow = lambda rule, cmd: hooks.rule_matches(rule, "Bash", {"command": cmd}, f, strict=True)
    assert allow("Bash(npm test:*)", "npm test") and allow("Bash(npm test:*)", "npm test --watch")
    assert not allow("Bash(npm test:*)", "npm testing")
    assert allow("Bash(git status)", "git  status") and not allow("Bash(git status)", "git status -s")
    assert allow("Bash", "anything at all")
    # an allow never covers a chained command; a deny sees every part of one
    assert not allow("Bash(npm test:*)", "npm test; rm -rf ~")
    assert deny("Bash(rm:*)", "npm test; rm -rf ~")
    assert deny("Bash(rm:*)", "echo hi && rm x")
    assert not deny("Bash(rm:*)", "echo remove")
    assert allow("Bash(git log*)", "git log --oneline")


def test_path_rules(tmp_path):
    m = lambda rule, path, tool="code_edit": hooks.rule_matches(rule, tool, {"path": path}, tmp_path, strict=True)
    assert m("Edit(.env)", ".env") and m("Edit(.env)", "sub/dir/.env")
    assert m("Edit(.env)", str(tmp_path / ".env"))
    assert not m("Edit(.env)", ".envrc")
    assert m("Write(src/**)", "src/a/b.py", "code_write") and not m("Write(src/**)", "lib/a.py", "code_write")
    assert m("Edit(**/*.md)", "docs/x.md") and m("Edit(**/*.md)", "x.md")
    assert m("Edit(/docs/*.md)", "docs/x.md") and not m("Edit(/docs/*.md)", "a/docs/x.md")
    assert m("Read", "anything", "code_read")
    assert not m("Edit(.env)", "a.py", "code_write")      # another tool
    assert not m("Edit(", ".env")                         # malformed: matches nothing


def test_deny_rule_blocks_a_call(project):
    conv = sessions.create(str(project), "edits")["id"]
    _settings(project, {"permissions": {"deny": ["Edit(.env)", "Write(.env)"]}})
    r = _call(conv, "code_write", {"path": ".env", "content": "X=2\n"})
    assert r["status"] == "error" and "deny" in r["summary"].lower()
    assert (project / ".env").read_text() == "SECRET=1\n"
    ok = _call(conv, "code_write", {"path": "b.py", "content": "y = 2\n"})
    assert ok["status"] != "error"


# ── trust ────────────────────────────────────────────────────────────────────
def test_a_projects_allow_rules_and_hooks_wait_for_approval(project):
    hook = {"type": "command", "command": "echo hi"}
    _settings(project, {"permissions": {"allow": ["Bash"], "deny": ["Bash(rm:*)"]},
                        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [hook]}]}})
    cfg = hooks.load(project)
    assert cfg.deny == ["Bash(rm:*)"]                       # taking away needs no approval
    assert cfg.allow == [] and cfg.hooks == [] and cfg.waiting
    assert cfg.waiting_allow == ["Bash"] and len(cfg.waiting_hooks) == 1
    assert hooks.summary(project)["waiting"]["allow"] == ["Bash"]

    hooks.trust(project)
    cfg = hooks.load(project)
    assert cfg.allow == ["Bash"] and len(cfg.hooks) == 1 and not cfg.waiting

    # change one hook and it waits again
    _settings(project, {"permissions": {"allow": ["Bash"]},
                        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{**hook, "command": "echo other"}]}]}})
    cfg = hooks.load(project)
    assert cfg.waiting and cfg.allow == [] and cfg.hooks == []

    hooks.trust(project)
    hooks.revoke(project)
    assert hooks.load(project).waiting


def test_the_persons_own_file_needs_no_approval(project, tmp_path_factory):
    hooks._user_file().write_text(json.dumps({"permissions": {"allow": ["Read"]}}), encoding="utf-8")
    try:
        cfg = hooks.load(project)
        assert cfg.allow == ["Read"] and not cfg.waiting
    finally:
        hooks._user_file().unlink()


def test_claude_codes_own_settings_files_are_read(project):
    _settings(project, {"permissions": {"deny": ["Bash(curl:*)"]}}, ".claude/settings.json")
    _settings(project, {"permissions": {"deny": ["Read(.env)"]}}, ".claude/settings.local.json")
    assert hooks.load(project).deny == ["Bash(curl:*)", "Read(.env)"]


def test_unusable_files_are_ignored(project):
    (project / ".primnox").mkdir()
    (project / ".primnox" / "settings.json").write_text("{not json", encoding="utf-8")
    _settings(project, {"permissions": "nope", "hooks": {"PreToolUse": "nope"}}, ".claude/settings.json")
    cfg = hooks.load(project)
    assert not cfg.deny and not cfg.allow and not cfg.hooks and not cfg.waiting


# ── allow rules answer the question ──────────────────────────────────────────
def test_an_approved_allow_rule_runs_a_command_without_asking(project):
    conv = sessions.create(str(project), "ask")["id"]
    _settings(project, {"permissions": {"allow": ["Bash(echo:*)"]}})
    hooks.trust(project)
    # a command the rule covers never reaches the broker
    from primnox2.tools import permissions
    asked: list = []
    orig = permissions.broker.request
    permissions.broker.request = lambda **kw: asked.append(kw) or permissions.DENY
    try:
        r = _call(conv, "code_run", {"command": "echo from the rule"})
    finally:
        permissions.broker.request = orig
    assert not asked


def test_an_unapproved_allow_rule_still_asks(project):
    conv = sessions.create(str(project), "ask")["id"]
    _settings(project, {"permissions": {"allow": ["Bash"]}})
    from primnox2.tools import permissions
    asked: list = []
    orig = permissions.broker.request
    permissions.broker.request = lambda **kw: asked.append(kw) or permissions.DENY
    try:
        r = _call(conv, "code_run", {"command": "echo hi"})
    finally:
        permissions.broker.request = orig
    assert asked and r["status"] == "error"


# ── hooks ────────────────────────────────────────────────────────────────────
def _trusted(project: Path, event: str, command: str, matcher: str = "") -> None:
    _settings(project, {"hooks": {event: [{"matcher": matcher, "hooks": [{"type": "command", "command": command}]}]}})
    hooks.trust(project)


def test_exit_two_blocks_and_the_model_reads_why(project):
    conv = sessions.create(str(project), "edits")["id"]
    _trusted(project, "PreToolUse", _py("import sys; sys.stderr.write('no edits to a.py today'); sys.exit(2)"),
             matcher="Edit|Write")
    r = _call(conv, "code_write", {"path": "a.py", "content": "x = 2\n"})
    assert r["status"] == "error" and "no edits to a.py today" in r["summary"]
    assert (project / "a.py").read_text() == "x = 1\n"
    # the matcher left Read alone
    assert _call(conv, "code_read", {"path": "a.py"})["status"] != "error"


def test_a_hook_gets_the_call_on_stdin(project):
    conv = sessions.create(str(project), "edits")["id"]
    log = project / "seen.json"
    _trusted(project, "PreToolUse",
             _py(f"import sys; open(r'{log}','w').write(sys.stdin.read())"), matcher="code_read")
    _call(conv, "code_read", {"path": "a.py"})
    seen = json.loads(log.read_text())
    assert seen["hook_event_name"] == "PreToolUse" and seen["tool_name"] == "code_read"
    assert seen["tool_input"] == {"path": "a.py"} and seen["cwd"] == str(project)


def test_a_json_answer_can_deny(project):
    conv = sessions.create(str(project), "edits")["id"]
    answer = json.dumps({"decision": "block", "reason": "freeze"}).replace('"', '\\"')
    _trusted(project, "PreToolUse", _py(f"print('{answer}')"), matcher="Write")
    r = _call(conv, "code_write", {"path": "c.py", "content": "z = 1\n"})
    assert r["status"] == "error" and "freeze" in r["summary"]


def test_post_hooks_add_context_and_other_failures_are_notes(project):
    conv = sessions.create(str(project), "edits")["id"]
    _trusted(project, "PostToolUse", _py("print('remember to run the formatter')"), matcher="code_read")
    r = _call(conv, "code_read", {"path": "a.py"})
    assert "remember to run the formatter" in r["output"]
    _trusted(project, "PostToolUse", _py("import sys; sys.exit(7)"), matcher="code_read")
    r = _call(conv, "code_read", {"path": "a.py"})
    assert r["status"] != "error" and "failed (exit 7)" in r["output"]


def test_a_hook_that_hangs_is_cut_off(project):
    _settings(project, {"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": _py("import time; time.sleep(30)"), "timeout": 1}]}]}})
    hooks.trust(project)
    out = hooks.run("Stop", project, {})
    assert not out.blocked and "timed out" in out.notes[0]


def test_stop_and_start_hooks(project):
    conv = sessions.create(str(project), "edits")["id"]
    _trusted(project, "Stop", _py("import sys; sys.stderr.write('run the tests first'); sys.exit(2)"))
    assert hooks.stop_gate(project, conv) == "run the tests first"
    _trusted(project, "SessionStart", _py("print('The build is broken on main.')"))
    assert "broken on main" in hooks.session_start(project, conv)
    _trusted(project, "SessionStart", _py("print('changed')"))
    assert "broken on main" in hooks.session_start(project, conv)       # once per session
    assert "broken on main" in runtime.system_prompt(conversation_id=conv)
