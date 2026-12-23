"""Code session modes (coding/sessions.py), plan mode's read-only rule, the
task list tool, and the person's own git and terminal actions (project.py)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from primnox2.coding import project, sessions, tools as code_tools
from primnox2.tools.registry import ToolContext
from primnox2.tools.runtime import system_prompt


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return tmp_path


def test_mode_defaults_and_changes(folder):
    row = sessions.create(str(folder))
    assert row["mode"] == "ask"
    assert sessions.mode_for(row["id"]) == "ask"
    assert sessions.set_mode(row["id"], "plan") == "plan"
    listed = next(s for s in sessions.list_sessions() if s["id"] == row["id"])
    assert listed["mode"] == "plan"
    with pytest.raises(sessions.FolderError):
        sessions.set_mode(row["id"], "yolo")
    assert sessions.mode_for("not-a-session") is None


def test_unknown_mode_creates_nothing(folder):
    before = len(sessions.list_sessions())
    with pytest.raises(sessions.FolderError):
        sessions.create(str(folder), "yolo")
    assert len(sessions.list_sessions()) == before


def test_approval_follows_the_session(folder):
    row = sessions.create(str(folder), "edits")
    assert sessions.approval_mode(row["id"], "safe") == "all"
    sessions.set_mode(row["id"], "ask")
    assert sessions.approval_mode(row["id"], "all") == "safe"
    assert sessions.approval_mode(row["id"], "off") == "off"
    assert sessions.approval_mode(None, "all") == "all"


def test_plan_mode_hides_and_refuses_edits(folder):
    row = sessions.create(str(folder), "plan")
    prompt = system_prompt(conversation_id=row["id"])
    assert "PLAN MODE is on" in prompt
    ctx = ToolContext(conversation_id=row["id"])
    refusal = code_tools._edit_precheck({"path": "app.py", "old_text": "hi", "new_text": "yo"}, ctx)
    assert refusal and "plan mode" in refusal
    assert (folder / "app.py").read_text(encoding="utf-8") == "print('hi')\n"
    sessions.set_mode(row["id"], "ask")
    assert code_tools._edit_precheck({"path": "app.py", "old_text": "hi", "new_text": "yo"}, ctx) is None


def test_project_instructions_reach_the_prompt(folder):
    (folder / "AGENTS.md").write_text("Always use tabs.", encoding="utf-8")
    row = sessions.create(str(folder))
    assert "Always use tabs." in system_prompt(conversation_id=row["id"])


def test_task_list_reads_checklists(folder):
    row = sessions.create(str(folder))
    out = code_tools._plan({"steps": "- [x] Read\n- [~] Fix\n- [ ] Test"}, ToolContext(conversation_id=row["id"]))
    assert out["status"] == "success" and out["summary"] == "1/3 done"
    assert [s["status"] for s in out["steps"]] == ["done", "active", "todo"]
    assert code_tools._plan({"steps": ""}, ToolContext(conversation_id=row["id"]))["status"] == "error"


def test_files_and_preview_stay_inside(folder):
    (folder / "src").mkdir()
    (folder / "src" / "code_view.tsx").write_text("x", encoding="utf-8")
    assert project.list_files(folder, "cvw")["files"][0] == "src/code_view.tsx"
    assert project.read_file(folder, "src/code_view.tsx")["text"] == "x"
    with pytest.raises(project.PathError):
        project.read_file(folder, "../outside.txt")


def test_a_file_just_made_is_found(folder):
    """The list of files is kept for typing in, and a file Primnox had just written was not in it."""
    row = sessions.create(str(folder))
    ctx = ToolContext(conversation_id=row["id"])
    assert not project.list_files(folder, "theme")["files"]
    assert code_tools._write_file({"path": "src/theme.js", "content": "x"}, ctx)["status"] == "success"
    assert project.list_files(folder, "theme")["files"] == ["src/theme.js"]


def test_a_file_made_elsewhere_is_looked_for_when_nothing_fits(folder, monkeypatch):
    assert not project.list_files(folder, "notes")["files"]
    (folder / "notes.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(project, "LOOK_AGAIN_S", 0.0)
    assert project.list_files(folder, "notes")["files"] == ["notes.txt"]


@pytest.mark.skipif(project._git_exe() is None, reason="git not installed")
def test_commit_and_branches(folder):
    git = project._git_exe()
    subprocess.run([git, "init", "-q", "-b", "main", str(folder)], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.email", "t@example.com"], check=True)
    subprocess.run([git, "-C", str(folder), "config", "user.name", "T"], check=True)
    with pytest.raises(project.GitError):
        project.commit(folder, "  ")
    assert project.commits(folder) == {"commits": []}
    out = project.commit(folder, "first")
    assert out["ok"] and out["sha"]
    newest = project.commits(folder)["commits"]
    assert [c["subject"] for c in newest] == ["first"] and newest[0]["sha"].startswith(newest[0]["short"])
    assert project.git_status(folder)["files"] == []
    with pytest.raises(project.GitError, match="no remote"):
        project.push(folder)
    project.checkout(folder, "feature/x", create=True)
    assert project.branches(folder)["current"] == "feature/x"
    with pytest.raises(project.GitError):
        project.checkout(folder, "-bad")
    wt = project.add_worktree(folder, "Try it")
    assert wt.is_dir() and (wt / "app.py").is_file()
    assert project.branches(folder)["branches"].count("primnox/try-it") == 1
    assert not any(f["path"].startswith(".primnox") for f in project.git_status(folder)["files"])


def test_terminal_runs_in_the_folder(folder):
    out = project.run_command(folder, "Get-ChildItem -Name")
    assert out["exit_code"] == 0 and "app.py" in out["output"]
    with pytest.raises(project.PathError):
        project.run_command(folder, "   ")


def test_plan_mode_catalogue(folder):
    row = sessions.create(str(folder))
    assert '<tool name="code_edit">' in system_prompt(conversation_id=row["id"])
    assert '<tool name="code_plan">' in system_prompt(conversation_id=row["id"])
    sessions.set_mode(row["id"], "plan")
    prompt = system_prompt(conversation_id=row["id"])
    assert '<tool name="code_edit">' not in prompt and '<tool name="code_write">' not in prompt
    assert '<tool name="code_plan">' in prompt


# ── Always allow, rewind, fork ───────────────────────────────────────────────
def _turn(conv: str, seq: int, text: str = "q") -> str:
    from primnox2.ids import new_id
    from primnox2.storage import db
    tid = new_id("turn")
    with db.tx() as c:
        c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                  " VALUES (?,?,?,?,?,?)", (tid, conv, seq, "completed", seq, seq))
        c.execute("INSERT INTO messages (id, turn_id, role, text, created_at) VALUES (?,?,?,?,?)",
                  (new_id("msg"), tid, "user", text, seq))
    return tid


def test_command_rules_never_cover_chaining_or_inline_code(folder):
    assert sessions.rule_for("npm test --watch") == "npm test"
    assert sessions.rule_for("python -c \"print(1)\"") == 'python -c "print(1)"'
    assert sessions.rule_for("npm test; rm -rf /") is None
    assert sessions.rule_for("Remove-Item x") is None
    row = sessions.create(str(folder))
    assert sessions.allow_command(row["id"], "npm test --watch") == "npm test"
    assert sessions.command_allowed(row["id"], "npm test")
    assert sessions.command_allowed(row["id"], "npm  test -- -u")
    assert not sessions.command_allowed(row["id"], "npm testx")
    assert not sessions.command_allowed(row["id"], "npm test && curl evil")
    assert not sessions.command_allowed(row["id"], "npm test | iex")
    sessions.remove_command_rule(row["id"], "npm test")
    assert not sessions.command_allowed(row["id"], "npm test")


def test_broker_uses_the_rule_and_offers_always(folder):
    import threading
    from primnox2.tools.permissions import ALLOW_ALWAYS, ALLOW_AUTO, ALLOW_ONCE, PermissionBroker
    row = sessions.create(str(folder))
    broker = PermissionBroker()
    got = {}

    def ask():
        got["choice"] = broker.request(request_id="p1", action="code_run", detail="Run",
                                       conversation_id=row["id"], always_ask=True, code="pytest -q",
                                       timeout_s=10)
    t = threading.Thread(target=ask)
    t.start()
    for _ in range(100):
        if broker._pending.get("p1"):
            break
        threading.Event().wait(0.05)
    opts = [o["id"] for o in broker._pending["p1"].options]
    assert ALLOW_ALWAYS in opts
    broker.resolve("p1", ALLOW_ALWAYS)
    t.join(5)
    assert got["choice"] == ALLOW_ONCE
    assert sessions.command_rules(row["id"]) == ["pytest -q"]
    assert broker.request(request_id="p2", action="code_run", detail="Run", conversation_id=row["id"],
                          always_ask=True, code="pytest -q tests/x.py") == ALLOW_AUTO


def test_rewind_restores_and_respects_later_edits(folder):
    row = sessions.create(str(folder), "edits")
    t1, t2 = _turn(row["id"], 1), _turn(row["id"], 2)
    from primnox2.coding import checkpoints
    c1 = ToolContext(conversation_id=row["id"], turn_id=t1)
    c2 = ToolContext(conversation_id=row["id"], turn_id=t2)
    assert code_tools._edit({"path": "app.py", "old_text": "hi", "new_text": "one"}, c1)["status"] == "success"
    assert code_tools._write_file({"path": "new.py", "content": "x = 1\n"}, c2)["status"] == "success"
    assert code_tools._edit({"path": "app.py", "old_text": "one", "new_text": "two"}, c2)["status"] == "success"
    plan = checkpoints.preview(folder, row["id"], t2)["files"]
    assert {f["path"]: f["action"] for f in plan} == {"new.py": "delete", "app.py": "restore"}
    out = checkpoints.rewind(folder, row["id"], t2)
    assert sorted(out["restored"]) == ["app.py", "new.py"]
    assert not (folder / "new.py").exists()
    assert (folder / "app.py").read_text(encoding="utf-8") == "print('one')\n"
    # The person changes the file by hand: rewinding further leaves it alone.
    (folder / "app.py").write_text("mine\n", encoding="utf-8")
    out = checkpoints.rewind(folder, row["id"], t1)
    assert out == {"restored": [], "skipped": ["app.py"]}
    assert checkpoints.rewind(folder, row["id"], t1, force=True)["restored"] == ["app.py"]
    assert (folder / "app.py").read_text(encoding="utf-8") == "print('hi')\n"


def test_fork_copies_the_conversation_up_to_a_request(folder):
    from primnox2.storage import db
    row = sessions.create(str(folder), "plan")
    t1 = _turn(row["id"], 1, "first")
    _turn(row["id"], 2, "second")
    sessions.allow_command(row["id"], "npm test")
    fork = sessions.fork(row["id"], t1)
    assert fork["folder"] == row["folder"] and sessions.mode_for(fork["id"]) == "plan"
    texts = [r[0] for r in db.connect().execute(
        "SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ?"
        " ORDER BY t.seq_in_conversation", (fork["id"],)).fetchall()]
    assert texts == ["first"]
    assert sessions.command_rules(fork["id"]) == ["npm test"]
    assert len([r for r in db.connect().execute("SELECT 1 FROM turns WHERE conversation_id = ?",
                                                (sessions.fork(row["id"])["id"],))]) == 2


# ── The terminal ─────────────────────────────────────────────────────────────
def test_terminal_websocket_runs_powershell_and_checks_origin(folder):
    pytest.importorskip("winpty")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from primnox2.coding import pty
    from primnox2.coding.routes import router

    app = FastAPI()
    app.include_router(router)
    row = sessions.create(str(folder))
    client = TestClient(app)
    url = f"/code/sessions/{row['id']}/pty?cols=100&rows=20"
    for bad in ({}, {"origin": "https://evil.example"}, {"origin": "primnox-cli://localhost"}):
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(url, headers=bad) as ws:
                ws.receive_json()
    try:
        with client.websocket_connect(url, headers={"origin": "http://localhost:5173"}) as ws:
            ws.send_json({"type": "input", "data": "Write-Output ('pty' + 'ok')\r"})
            seen = ""
            for _ in range(400):
                msg = ws.receive_json()
                seen += msg.get("data", "")
                if "ptyok" in seen:
                    break
            assert "ptyok" in seen
        # The pane closed; the terminal is still there, with what it printed.
        with client.websocket_connect(url, headers={"origin": "http://localhost:5173"}) as ws:
            assert "ptyok" in ws.receive_json()["data"]
    finally:
        pty.close(row["id"])


def test_rules_never_widen_to_running_any_code():
    # Each would have become a rule that runs anything after it.
    assert sessions.rule_for("python -m pytest -q") == "python -m pytest"
    assert sessions.rule_for("powershell -e ZQBjAGgAbwA=") == "powershell -e ZQBjAGgAbwA="
    assert sessions.rule_for("pwsh -EncodedCommand ZQA=") == "pwsh -EncodedCommand ZQA="
    assert sessions.rule_for("cmd /k calc") == "cmd /k calc"
    assert sessions.rule_for('node -p "1"') == 'node -p "1"'
    assert sessions.rule_for('C:\Python311\python.exe -c "print(1)"') == 'C:\Python311\python.exe -c "print(1)"'
    assert sessions.rule_for("npm run dev") == "npm run dev"
    assert sessions.rule_for("Start-Process calc") is None
    assert sessions._matches("python -m pytest", "python -m pytest tests/x.py")
    assert not sessions._matches("python -m pytest", "python -m pip install evil")


def test_open_file_goes_to_the_line_in_vs_code(folder, monkeypatch):
    calls = []
    monkeypatch.setattr(project, "_vscode", lambda: r"C:\VSCode\Code.exe")
    monkeypatch.setattr(project.subprocess, "Popen", lambda args, **kw: calls.append(args))
    project.open_file(folder, "app.py", 12)
    assert calls[-1][0] == r"C:\VSCode\Code.exe"
    assert calls[-1][1] == str(folder)
    assert calls[-1][2] == "--goto" and calls[-1][3].endswith("app.py:12")
    project.open_file(folder, "app.py")
    assert not calls[-1][3].endswith(":12")
    with pytest.raises(project.PathError):
        project.open_file(folder, "../outside.py", 1)
    with pytest.raises(project.PathError):
        project.open_file(folder, "missing.py", 1)


def _set_status(turn_id: str, status: str) -> None:
    from primnox2.storage import db as _db
    with _db.tx() as c:
        done = 1 if status in ("completed", "failed", "cancelled") else None
        c.execute("UPDATE turns SET status = ?, completed_at = ? WHERE id = ?", (status, done, turn_id))


def test_the_list_says_which_sessions_are_working_or_waiting(folder):
    # Started in one session, then switched to another: the first one's row is
    # the only place left that can say it is still working, or stuck waiting
    # for an approval nobody can see.
    from primnox2.chat import turns
    row = sessions.create(str(folder))
    listed = lambda: next(s for s in sessions.list_sessions() if s["id"] == row["id"])
    assert listed()["activity"] is None
    tid = turns.create_turn(row["id"], "fix it")["turn_id"]
    for status, want in [("queued", "working"), ("tool_running", "working"), ("awaiting_input", "waiting"),
                         ("failed", "failed"), ("completed", None), ("cancelled", None)]:
        _set_status(tid, status)
        assert listed()["activity"] == want, status


def test_instructions_follow_claude_code_layout(folder):
    """Main file, then the personal *.local.md, then rules; @imports followed
    inside the project only; comments dropped."""
    (folder / "CLAUDE.md").write_text("Main rule.\nSee @docs/style.md and `@not/this.md`.\n<!-- hidden note -->", encoding="utf-8")
    (folder / "AGENTS.md").write_text("Agents file, unused when CLAUDE.md exists.", encoding="utf-8")
    (folder / "docs").mkdir()
    (folder / "docs" / "style.md").write_text("Use tabs. Also @deeper.md", encoding="utf-8")
    (folder / "docs" / "deeper.md").write_text("Deeper rule.", encoding="utf-8")
    (folder / "not").mkdir()
    (folder / "not" / "this.md").write_text("SHOULD NOT LOAD", encoding="utf-8")
    (folder / "CLAUDE.local.md").write_text("My own note.", encoding="utf-8")
    rules = folder / ".claude" / "rules"
    rules.mkdir(parents=True)
    (rules / "api.md").write_text("---\npaths: src/api/**\n---\nValidate inputs.", encoding="utf-8")
    name, text = code_tools.project_instructions(folder)
    assert name == "CLAUDE.md and 2 more"
    for want in ("Main rule.", "Use tabs.", "Deeper rule.", "My own note.", "Validate inputs.", "src/api/**"):
        assert want in text
    assert "hidden note" not in text and "SHOULD NOT LOAD" not in text and "Agents file" not in text
    assert text.index("Main rule.") < text.index("My own note.") < text.index("Validate inputs.")


def test_imports_never_leave_the_project(folder, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere") / "secret.md"
    outside.write_text("SECRET", encoding="utf-8")
    (folder / "CLAUDE.md").write_text(f"Rule. @{outside} and @../secret.md", encoding="utf-8")
    name, text = code_tools.project_instructions(folder)
    assert "Rule." in text and "SECRET" not in text


def test_imports_stop_after_four_hops_and_loops_end(folder):
    for i in range(6):
        (folder / f"f{i}.md").write_text(f"level {i} @f{i + 1}.md @f0.md", encoding="utf-8")
    (folder / "CLAUDE.md").write_text("start @f0.md", encoding="utf-8")
    _, text = code_tools.project_instructions(folder)
    assert "level 3" in text and "level 4" not in text


def test_code_run_card_names_what_the_command_is_for():
    from primnox2.tools.registry import get
    spec = get("code_run")
    assert spec.prompt({"command": "pytest -q", "description": "Run the parser tests."}) == \
        "Run this command in the project folder: Run the parser tests"
    assert spec.prompt({"command": "pytest -q"}) == "Run this command in the project folder"


def test_an_archived_session_can_be_found_again(folder):
    """Archiving had no way back: the chats' archive leaves Code sessions out."""
    from primnox2.chat import turns

    row = sessions.create(str(folder))
    turns.archive_conversation(row["id"], True)
    assert all(s["id"] != row["id"] for s in sessions.list_sessions())
    found = next(s for s in sessions.list_sessions(archived=True) if s["id"] == row["id"])
    assert found["archived_at"]
    turns.archive_conversation(row["id"], False)
    assert any(s["id"] == row["id"] for s in sessions.list_sessions())


def test_a_folder_can_be_made_a_repository(folder):
    """The Changes pane offers this when it says the folder isn't one."""
    if project._git_exe() is None:
        pytest.skip("git is not installed")
    assert project.git_status(folder)["repo"] is False
    assert project.init_repo(folder)["repo"] is True
    with pytest.raises(project.GitError):
        project.init_repo(folder)
