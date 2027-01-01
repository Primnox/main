"""What a chat or Code session asks a model on its own behalf (its title, tile,
goal check, prompt hooks, commit and pull-request messages) goes to the model
that chat's replies use, not to whichever model is active."""
import json
from pathlib import Path

import pytest

from primnox2.chat import turns
from primnox2.models import oneshot
from primnox2.storage import db


def _chat_on(profile):
    conv = turns.create_conversation(title="Trip")
    cid = conv["id"] if isinstance(conv, dict) else conv
    turn = turns.create_turn(cid, "plan a trip")
    # The job row a reply leaves behind, as app.py's send_message queues it.
    with db.tx() as c:
        c.execute("INSERT INTO jobs (id, turn_id, kind, status, payload, created_at)"
                  " VALUES (?, ?, 'chat.reply', 'completed', ?, 0)",
                  (f"job_{turn['turn_id']}", turn["turn_id"],
                   json.dumps({"conversation_id": cid, "text": "plan a trip", "model_profile": profile})))
    return cid


def test_the_latest_replys_model_is_the_chats(monkeypatch):
    cid = _chat_on("Ollama (local)")
    assert turns.model_profile_of(cid) == "Ollama (local)"
    assert turns.model_profile_of("no-such-chat") is None
    assert turns.model_profile_of(None) is None


def test_a_chat_on_the_active_model_stays_on_it():
    assert turns.model_profile_of(_chat_on(None)) is None


@pytest.fixture
def asked(monkeypatch):
    asked = []

    def for_profile(profile, messages, schema, **kw):
        asked.append(profile)
        return oneshot.JsonResult(None, "no model in tests", "", 1, 0, None)

    monkeypatch.setattr(oneshot, "complete_json_for", for_profile)
    monkeypatch.setattr(oneshot, "complete_json_any", lambda *a, **k: pytest.fail("the active model was asked"))
    return asked


def test_title_and_tile(asked, monkeypatch):
    from primnox2.chat import tiles, titles
    cid = _chat_on("Ollama (local)")
    monkeypatch.setattr(oneshot, "on_this_pc", lambda cid: True)
    monkeypatch.setattr(oneshot, "stays_here", lambda cid: False)
    titles.name(cid, 1)
    tiles.design(cid)
    assert asked == ["Ollama (local)"] * 2


def test_goal_check(asked):
    from primnox2.coding import goals
    goals.judge("tests pass", "done", "", conversation_id=_chat_on("Ollama (local)"))
    assert asked == ["Ollama (local)"]


def test_prompt_hook(asked):
    from primnox2.coding import hook_kinds
    hook_kinds._prompt({"type": "prompt", "prompt": "Is this safe?"}, "PreToolUse",
                       {"session_id": _chat_on("Ollama (local)"), "tool_name": "Bash"})
    assert asked == ["Ollama (local)"]


@pytest.mark.skipif(__import__("primnox2.coding.project", fromlist=["x"])._git_exe() is None, reason="git not installed")
def test_commit_and_pr_messages(asked, tmp_path):
    import subprocess

    from primnox2.coding import commit_message, pr_message, project
    git = project._git_exe()
    subprocess.run([git, "init", "-q", "-b", "main", str(tmp_path)], check=True)
    subprocess.run([git, "-C", str(tmp_path), "config", "user.email", "t@example.com"], check=True)
    subprocess.run([git, "-C", str(tmp_path), "config", "user.name", "T"], check=True)
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    project.commit(tmp_path, "first")
    subprocess.run([git, "-C", str(tmp_path), "checkout", "-q", "-b", "feature"], check=True)
    (tmp_path / "a.txt").write_text("b", encoding="utf-8")
    cid = _chat_on("Ollama (local)")
    commit_message.draft(tmp_path, None, conversation_id=cid)
    project.commit(tmp_path, "second")
    pr_message.draft(tmp_path, conversation_id=cid)
    assert asked == ["Ollama (local)", "Ollama (local)"]
