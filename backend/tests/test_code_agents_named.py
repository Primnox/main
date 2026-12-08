"""Named agents (coding/agents.py) and worktree merge-back (coding/project.py)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from primnox2.coding import agents, hooks, project, sessions
from primnox2.coding import tools as code_tools
from primnox2.models import gateway
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext


def _agent_file(folder: Path, name: str, text: str, where: str = ".primnox/agents") -> None:
    d = folder / where
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.md").write_text(text, encoding="utf-8")


# ── definitions ──────────────────────────────────────────────────────────────
def test_agents_are_read_in_claude_codes_format(tmp_path):
    _agent_file(tmp_path, "reviewer", "---\nname: Reviewer\ndescription: Reviews changes\n"
                "tools: Read, Grep, Glob, Bash, Teleport\nmodel: sonnet\n---\nFind bugs.\n", ".claude/agents")
    _agent_file(tmp_path, "looker", "---\ndescription: \"Only looks\"\n---\nLook around.")
    _agent_file(tmp_path, "lister", "---\ntools:\n  - Read\n  - code_edit\n---\n")
    _agent_file(tmp_path, "plain", "No front matter at all.")
    found = agents.load_agents(tmp_path)
    assert sorted(found) == ["lister", "looker", "plain", "reviewer"]
    r = found["reviewer"]
    assert r.tools == ("code_read", "code_search", "code_list", "code_run") and r.acts
    assert r.unknown_tools == ["Teleport"] and r.prompt == "Find bugs."
    assert found["looker"].tools == agents.TOOLS and not found["looker"].acts
    assert found["looker"].description == "Only looks"
    assert found["lister"].tools == ("code_read", "code_edit")
    assert found["plain"].prompt == "No front matter at all."


def test_a_projects_agent_wins_over_the_persons(tmp_path):
    mine = agents._user_agents_dir()
    mine.mkdir(parents=True, exist_ok=True)
    try:
        (mine / "helper.md").write_text("---\ndescription: mine\n---\n", encoding="utf-8")
        (mine / "only-mine.md").write_text("---\ndescription: everywhere\n---\n", encoding="utf-8")
        _agent_file(tmp_path, "helper", "---\ndescription: the project's\n---\n")
        found = agents.load_agents(tmp_path)
        assert found["helper"].description == "the project's" and "only-mine" in found
    finally:
        for f in mine.glob("*.md"):
            f.unlink()


def test_broken_front_matter_is_tolerated():
    meta, body = agents._front_matter("---\nname: x\n: nope\ntools: [Read, \"Edit\"]\n  - stray\n---\nbody")
    assert meta["tools"] == ["Read", "Edit"] and body == "body"
    assert agents._front_matter("---\nunterminated")[1] == "---\nunterminated"


# ── running ──────────────────────────────────────────────────────────────────
@pytest.fixture
def scripted(monkeypatch):
    def install(*replies):
        state = {"n": 0, "sent": []}

        def fake(messages, usage=None, **_):
            state["sent"].append([dict(m) for m in messages])
            reply = replies[min(state["n"], len(replies) - 1)]
            state["n"] += 1
            yield reply
        monkeypatch.setattr(gateway, "stream_completion", fake)
        return state
    return install


def _call(conv: str, name: str, args: dict) -> dict:
    token = code_tools.ACTIVE.set(sessions.folder_for(conv))
    try:
        return runtime.execute(name, args, ToolContext(job_id="j", turn_id=None, conversation_id=conv))
    finally:
        code_tools.ACTIVE.reset(token)


def test_a_named_agent_gets_its_instructions_and_tools(tmp_path, scripted):
    (tmp_path / "a.py").write_text("x = 1\n")
    _agent_file(tmp_path, "fixer", "---\ndescription: fixes\ntools: Read, Write\n---\nAlways be terse.")
    conv = sessions.create(str(tmp_path), "edits")["id"]
    state = scripted('<tool name="code_write">{"path": "a.py", "content": "x = 2\\n"}</tool>', "Changed x to 2.")
    r = _call(conv, "code_agent", {"tasks": [{"agent": "fixer", "task": "set x to 2"}]})
    assert r["status"] == "success" and "Changed x to 2." in r["output"]
    assert (tmp_path / "a.py").read_text() == "x = 2\n"
    system = state["sent"][0][0]["content"]
    assert "Always be terse." in system and "code_write" in system and "code_run" not in system


def test_a_plain_helper_still_only_looks(tmp_path, scripted):
    (tmp_path / "a.py").write_text("x = 1\n")
    conv = sessions.create(str(tmp_path), "edits")["id"]
    scripted('<tool name="code_write">{"path": "a.py", "content": "bad"}</tool>', "Done.")
    _call(conv, "code_agent", {"tasks": ["change a.py"]})
    assert (tmp_path / "a.py").read_text() == "x = 1\n"


def test_an_agent_cannot_use_a_tool_it_was_not_given(tmp_path, scripted):
    (tmp_path / "a.py").write_text("x = 1\n")
    _agent_file(tmp_path, "reader", "---\ntools: Read\n---\n")
    conv = sessions.create(str(tmp_path), "edits")["id"]
    state = scripted('<tool name="code_run">{"command": "echo hi"}</tool>', "ok")
    _call(conv, "code_agent", {"tasks": [{"agent": "reader", "task": "run it"}]})
    assert "not available" in state["sent"][1][-1]["content"]


def test_an_acting_agent_respects_plan_mode_and_deny_rules(tmp_path, scripted):
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / ".env").write_text("S=1\n")
    _agent_file(tmp_path, "writer", "---\ntools: Read, Write\n---\n")
    (tmp_path / ".primnox" / "settings.json").write_text(json.dumps({"permissions": {"deny": ["Read(.env)"]}}))
    conv = sessions.create(str(tmp_path), "plan")["id"]
    state = scripted('<tool name="code_write">{"path": "a.py", "content": "x = 2\\n"}</tool>',
                     '<tool name="code_read">{"path": ".env"}</tool>', "done")
    _call(conv, "code_agent", {"tasks": [{"agent": "writer", "task": "go"}]})
    assert (tmp_path / "a.py").read_text() == "x = 1\n"
    assert "deny" in state["sent"][2][-1]["content"].lower() and "S=1" not in state["sent"][2][-1]["content"]


def test_an_unknown_agent_is_refused_with_the_list(tmp_path):
    _agent_file(tmp_path, "reviewer", "---\n---\n")
    conv = sessions.create(str(tmp_path), "edits")["id"]
    r = _call(conv, "code_agent", {"tasks": [{"agent": "nobody", "task": "x"}]})
    assert r["status"] == "error" and "reviewer" in r["output"]


def test_the_prompt_lists_the_projects_agents(tmp_path):
    _agent_file(tmp_path, "reviewer", "---\ndescription: Reviews changes\ntools: Bash\n---\n")
    block = code_tools.prompt_block(tmp_path)
    assert "reviewer: Reviews changes (can change files or run commands)" in block


# ── worktrees ────────────────────────────────────────────────────────────────
def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "a.txt").write_text("one\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "first")
    return tmp_path


def test_a_worktree_merges_back(repo):
    wt = project.add_worktree(repo, "feature")
    assert project.worktree_info(repo) is None
    info = project.worktree_info(wt)
    assert info["branch"] == "primnox/feature" and info["main_branch"] == "main" and info["ahead"] == 0
    assert project.merge_worktree(wt)["merged"] is False
    (wt / "b.txt").write_text("new\n")
    with pytest.raises(project.GitError, match="aren't committed"):
        project.merge_worktree(wt)
    _git(wt, "add", ".")
    _git(wt, "commit", "-qm", "add b")
    assert project.worktree_info(wt)["ahead"] == 1
    out = project.merge_worktree(wt)
    assert out["merged"] and (repo / "b.txt").read_text() == "new\n" and out["ahead"] == 0


def test_a_conflicting_merge_changes_nothing(repo):
    wt = project.add_worktree(repo, "clash")
    (wt / "a.txt").write_text("theirs\n")
    _git(wt, "commit", "-qam", "theirs")
    (repo / "a.txt").write_text("ours\n")
    _git(repo, "commit", "-qam", "ours")
    with pytest.raises(project.GitError, match="conflicts in a.txt"):
        project.merge_worktree(wt)
    assert (repo / "a.txt").read_text() == "ours\n"
    assert not _git(repo, "status", "--porcelain").strip()


def test_a_dirty_main_folder_blocks_the_merge(repo):
    wt = project.add_worktree(repo, "x")
    (wt / "c.txt").write_text("c\n")
    _git(wt, "add", ".")
    _git(wt, "commit", "-qm", "c")
    (repo / "a.txt").write_text("edited, not committed\n")
    with pytest.raises(project.GitError, match="uncommitted changes"):
        project.merge_worktree(wt)


def test_removing_a_worktree_keeps_unmerged_work_unless_forced(repo):
    wt = project.add_worktree(repo, "rm")
    (wt / "d.txt").write_text("d\n")
    _git(wt, "add", ".")
    _git(wt, "commit", "-qm", "d")
    with pytest.raises(project.GitError, match="aren't merged"):
        project.remove_worktree(wt, delete_branch=True)
    out = project.remove_worktree(wt)          # keep the branch
    assert not wt.exists() and out["branch_deleted"] is False
    assert "primnox/rm" in _git(repo, "branch")


def test_removing_a_dirty_worktree_needs_force(repo):
    wt = project.add_worktree(repo, "dirty")
    (wt / "e.txt").write_text("e\n")
    with pytest.raises(project.GitError, match="uncommitted"):
        project.remove_worktree(wt)
    project.remove_worktree(wt, delete_branch=True, force=True)
    assert not wt.exists() and "primnox/dirty" not in _git(repo, "branch")


def test_the_main_folder_is_not_a_worktree_to_remove(repo):
    with pytest.raises(project.GitError, match="isn't working in a worktree"):
        project.remove_worktree(repo)
