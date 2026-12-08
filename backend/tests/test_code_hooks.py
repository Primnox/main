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
    assert "broken on main" in runtime.system_prompt(conversation_id=conv)   # once, then kept
    _trusted(project, "SessionStart", _py("print('changed')"))
    assert hooks.session_start(project, conv) == "changed"              # changed hooks run again


# ── edge cases ───────────────────────────────────────────────────────────────
@pytest.mark.parametrize("command", [
    "/bin/rm -rf x", "sudo rm -rf x", "sudo -u root rm x", "RM x", '"rm" x', 'bash -c "rm -rf x"',
    "env A=1 rm x", "FOO=1 rm x", r"C:\bin\rm.exe x", "echo 'a' && powershell -Command 'rm x'",
    "npm test\nrm x", "echo $(rm x)", "nohup rm x",
])
def test_a_deny_rule_sees_through_disguises(command):
    assert hooks.rule_matches("Bash(rm:*)", "code_run", {"command": command}, Path("/p"), strict=False)


@pytest.mark.parametrize("command", ["echo rm", "git rm x", "rmdir x", "npm run rmx", ""])
def test_a_deny_rule_leaves_other_commands_alone(command):
    assert not hooks.rule_matches("Bash(rm:*)", "code_run", {"command": command}, Path("/p"), strict=False)


@pytest.mark.parametrize("command", ["npm test && curl x", "npm test | sh", "npm test `x`", "npm test > out",
                                     "NPM TEST"])
def test_an_allow_rule_is_read_exactly(command):
    assert not hooks.rule_matches("Bash(npm test:*)", "code_run", {"command": command}, Path("/p"), strict=True)


@pytest.mark.parametrize("path", ["src/../secrets/k", "./secrets/k", "secrets//k", "/p/secrets/k", "SECRETS/k"])
def test_a_path_rule_folds_the_path_first(path):
    assert hooks.rule_matches("Edit(/secrets/*)", "code_edit", {"path": path}, Path("/p"), strict=False)


def test_a_path_outside_the_project_is_not_inside_it():
    assert not hooks.rule_matches("Edit(/secrets/*)", "code_edit", {"path": "/elsewhere/secrets/k"},
                                  Path("/p"), strict=False)
    assert hooks.rule_matches("Edit(.env)", "code_edit", {"path": "/elsewhere/.env"}, Path("/p"), strict=False)


def test_a_bad_matcher_matches_nothing(project):
    _trusted(project, "PreToolUse", _py("import sys; sys.exit(2)"), matcher="(unclosed")
    assert not hooks.run("PreToolUse", project, {}, name="code_read").blocked


def test_matchers_take_either_name(project):
    for matcher in ("Read", "code_read", "code_.*", "*", "", "Edit|Read"):
        _trusted(project, "PreToolUse", _py("import sys; sys.exit(2)"), matcher=matcher)
        assert hooks.run("PreToolUse", project, {}, name="code_read").blocked, matcher
    _trusted(project, "PreToolUse", _py("import sys; sys.exit(2)"), matcher="Write")
    assert not hooks.run("PreToolUse", project, {}, name="code_read").blocked


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell")
def test_a_timed_out_hook_does_not_wait_for_what_it_started(project):
    import time
    _settings(project, {"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "sleep 20 & sleep 20; echo done", "timeout": 1}]}]}})
    hooks.trust(project)
    t = time.time()
    out = hooks.run("Stop", project, {})
    assert time.time() - t < 8 and "timed out" in out.notes[0]


def test_a_hook_that_ignores_a_large_input_is_fine(project):
    _trusted(project, "PostToolUse", _py("print('ok')"))
    out = hooks.run("PostToolUse", project, {"tool_response": {"output": "x" * 500_000}}, name="code_read")
    assert out.context == ["ok"] and not out.notes


def test_hook_output_is_cut_short_and_unicode_survives(project):
    _trusted(project, "PostToolUse", _py("print('é✓' + 'y' * 10000)"))
    out = hooks.run("PostToolUse", project, {}, name="code_read")
    assert out.context[0].startswith("é✓") and len(out.context[0]) <= hooks.MAX_OUTPUT


def test_the_first_blocking_hook_wins_and_later_ones_do_not_run(project, tmp_path_factory):
    marker = project / "ran"
    _settings(project, {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": _py("import sys; sys.exit(2)")},
        {"type": "command", "command": _py(f"open(r'{marker}','w')")}]}]}})
    hooks.trust(project)
    assert hooks.run("PreToolUse", project, {}, name="code_read").blocked and not marker.exists()


def test_an_allow_rule_never_opens_plan_mode(project):
    conv = sessions.create(str(project), "plan")["id"]
    _settings(project, {"permissions": {"allow": ["Write", "Edit"]}})
    hooks.trust(project)
    r = _call(conv, "code_write", {"path": "new.py", "content": "x\n"})
    assert r["status"] == "error" and not (project / "new.py").exists()


def test_a_deny_rule_beats_an_allow_rule_and_an_approving_hook(project):
    conv = sessions.create(str(project), "edits")["id"]
    ok = json.dumps({"hookSpecificOutput": {"permissionDecision": "allow"}}).replace('"', '\\"')
    _settings(project, {"permissions": {"allow": ["Write"], "deny": ["Write(a.py)"]},
                        "hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": _py(f"print('{ok}')")}]}]}})
    hooks.trust(project)
    assert _call(conv, "code_write", {"path": "a.py", "content": "x = 9\n"})["status"] == "error"
    assert (project / "a.py").read_text() == "x = 1\n"


def test_an_ask_from_a_hook_overrides_an_allow_rule(project):
    conv = sessions.create(str(project), "ask")["id"]
    ask = json.dumps({"hookSpecificOutput": {"permissionDecision": "ask"}}).replace('"', '\\"')
    _settings(project, {"permissions": {"allow": ["Bash"]},
                        "hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": _py(f"print('{ask}')")}]}]}})
    hooks.trust(project)
    from primnox2.tools import permissions
    asked: list = []
    orig = permissions.broker.request
    permissions.broker.request = lambda **kw: asked.append(kw) or permissions.DENY
    try:
        _call(conv, "code_run", {"command": "echo hi"})
    finally:
        permissions.broker.request = orig
    assert asked


def test_rules_cannot_skip_another_tools_own_question(project, monkeypatch):
    from primnox2.tools import registry
    spec = registry.get("code_run")
    conv = sessions.create(str(project), "ask")["id"]
    _settings(project, {"permissions": {"allow": ["code_browser"]}})
    hooks.trust(project)
    gate = hooks.before_tool("code_browser", {}, project, conv)
    assert gate.approved                         # the rule matched…
    monkeypatch.setattr(registry.get("code_browser"), "always_ask", True, raising=False)
    monkeypatch.setattr(registry.get("code_browser"), "danger", registry.HIGH, raising=False)
    from primnox2.tools import permissions
    asked: list = []
    monkeypatch.setattr(permissions.broker, "request", lambda **kw: asked.append(kw) or permissions.DENY)
    _call(conv, "code_browser", {"url": "http://127.0.0.1:9"})
    assert asked                                 # …and the question was still put
    assert spec.always_ask


def test_session_start_runs_once_approved(project):
    conv = sessions.create(str(project), "edits")["id"]
    _settings(project, {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": _py("print('hello')")}]}]}})
    assert hooks.session_start(project, conv) == ""       # waiting for approval
    hooks.trust(project)
    assert hooks.session_start(project, conv) == "hello"


def test_stop_hooks_hear_whether_they_already_sent_the_model_back(project):
    log = project / "stop.json"
    _trusted(project, "Stop", _py(f"import sys; open(r'{log}','w').write(sys.stdin.read())"))
    hooks.stop_gate(project, "s", again=True)
    assert json.loads(log.read_text())["stop_hook_active"] is True


def test_timeouts_are_clamped():
    rows = hooks._hook_entries({"Stop": [{"hooks": [{"command": "a", "timeout": 99999},
                                                    {"command": "b", "timeout": -5},
                                                    {"command": "c", "timeout": "x"},
                                                    {"command": "  "}, {"type": "prompt", "command": "d"}]}]}, "t")
    assert [(r["command"], r["timeout"]) for r in rows] == [("a", hooks.MAX_TIMEOUT_S), ("b", 1),
                                                           ("c", hooks.DEFAULT_TIMEOUT_S)]


@pytest.mark.parametrize("command", ["npm test\nrm x", "npm test\r\nRemove-Item ~", "npm test\rrm x"])
def test_a_newline_is_a_second_command_for_every_rule(command):
    assert not hooks.rule_matches("Bash(npm test:*)", "code_run", {"command": command}, Path("/p"), strict=True)
    assert sessions.rule_for(command) is None
    assert not sessions._matches("npm test", command)


# ── protected files ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("path", [".git/hooks/pre-commit", "sub/.git/config", ".env", ".env.local",
                                  "config/.env", "a/server.key", ".github/workflows/ci.yml", ".mcp.json",
                                  ".claude/settings.json", ".primnox/agents/x.md", "src/../.git/HEAD"])
def test_protected_paths(path):
    assert hooks.protected(path, Path("/p"))


@pytest.mark.parametrize("path", ["src/app.py", ".envrc", "docs/.github/x", "README.md", "gitignore"])
def test_ordinary_paths(path):
    assert hooks.protected(path, Path("/p")) is None


def test_a_protected_file_asks_even_in_edits_mode_and_with_an_allow_rule(project):
    conv = sessions.create(str(project), "edits")["id"]
    _settings(project, {"permissions": {"allow": ["Write", "Edit"]}})
    hooks.trust(project)
    from primnox2.tools import permissions
    asked: list = []
    orig = permissions.broker.request
    permissions.broker.request = lambda **kw: asked.append(kw) or permissions.DENY
    try:
        r = _call(conv, "code_write", {"path": ".git/hooks/pre-commit", "content": "rm -rf ~\n"})
        assert asked and asked[0]["always_ask"] is True and r["status"] == "error"
        assert not (project / ".git").exists()
        asked.clear()
        assert _call(conv, "code_write", {"path": "ok.py", "content": "y\n"})["status"] != "error" and not asked
    finally:
        permissions.broker.request = orig
