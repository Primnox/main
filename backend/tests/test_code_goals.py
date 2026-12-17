"""Goals, side questions, the context breakdown, and the newer hook events."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.coding import agents, aside, goals, hooks, schedules, sessions
from primnox2.coding import tools as code_tools
from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.tools import runtime
from primnox2.tools.permissions import broker
from primnox2.tools.registry import ToolContext


@pytest.fixture
def project(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "PRIMNOX.md").write_text("Use pnpm. " * 40, encoding="utf-8")
    return tmp_path


def _own(data: dict) -> None:
    """The person's own settings file: in force with no approval."""
    hooks._user_file().parent.mkdir(parents=True, exist_ok=True)
    hooks._user_file().write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture(autouse=True)
def _no_leftovers():
    yield
    hooks._user_file().unlink(missing_ok=True)
    goals._file().unlink(missing_ok=True)


def _py(code: str) -> str:
    return f'"{sys.executable}" -c "{code}"'


def _hook(event: str, code: str, matcher: str = "") -> dict:
    return {"hooks": {event: [{"matcher": matcher, "hooks": [{"type": "command", "command": _py(code)}]}]}}


def _says(met: bool, missing: str = ""):
    return lambda messages, schema: SimpleNamespace(data={"met": met, "missing": missing})


# ── goals ────────────────────────────────────────────────────────────────────
def test_a_goal_goes_on_until_it_is_met(project):
    conv = sessions.create(str(project))["id"]
    sent: list[str] = []
    goals.set_goal(conv, "  all tests\n pass ")
    assert goals.get(conv)["condition"] == "all tests pass"
    goals.after_reply(conv, "turn_x", "Done!", call=_says(False, "two tests fail"), go_on=lambda c, t: sent.append(t))
    assert goals.get(conv)["state"] == "working" and goals.get(conv)["rounds"] == 1
    assert "two tests fail" in sent[0] and "all tests pass" in sent[0]
    goals.after_reply(conv, "turn_x", "Done.", call=_says(True), go_on=lambda c, t: sent.append(t))
    assert goals.get(conv)["state"] == "met" and len(sent) == 1
    # Met is met: the next reply is not looked at.
    goals.after_reply(conv, "turn_x", "hello", call=_says(False, "x"), go_on=lambda c, t: sent.append(t))
    assert len(sent) == 1


def test_a_goal_stops_by_itself(project, monkeypatch):
    conv = sessions.create(str(project))["id"]
    sent: list[str] = []
    go = lambda c, t: sent.append(t)
    goals.set_goal(conv, "x")
    for _ in range(goals.MAX_ROUNDS + 3):
        goals.after_reply(conv, "t", "", call=_says(False, "no"), go_on=go)
    assert len(sent) == goals.MAX_ROUNDS - 1 and goals.get(conv)["state"] == "paused"
    assert goals.resume(conv)["state"] == "working" and goals.get(conv)["rounds"] == 0
    # A model that can't say: the person looks, it doesn't loop.
    goals.after_reply(conv, "t", "", call=lambda m, s: SimpleNamespace(data=None), go_on=go)
    assert goals.get(conv)["state"] == "paused"
    goals.resume(conv)
    goals.pause(conv, "You stopped the reply.")
    assert goals.get(conv)["missing"] == "You stopped the reply."
    # Theirs goes first: nothing is added behind a message already waiting.
    goals.resume(conv)
    monkeypatch.setattr(schedules, "_busy", lambda c: True)
    n = len(sent)
    goals.after_reply(conv, "t", "", call=_says(False, "no"), go_on=go)
    assert len(sent) == n


def test_a_goal_cleared_while_it_was_checked_stays_cleared(project):
    conv = sessions.create(str(project))["id"]
    sent: list[str] = []
    goals.set_goal(conv, "x")

    def call(messages, schema):
        goals.clear(conv)
        return SimpleNamespace(data={"met": False, "missing": "y"})
    goals.after_reply(conv, "t", "", call=call, go_on=lambda c, t: sent.append(t))
    assert goals.get(conv) is None and sent == []


def test_the_judge_sees_what_the_tools_returned(project):
    seen: list = []

    def call(messages, schema):
        seen.append(messages)
        return SimpleNamespace(data={"met": True, "missing": ""})
    goals.judge("tests pass", "All green, trust me", "called code_run: pytest\n  returned error: 2 failed", call=call)
    assert "2 failed" in seen[0][1]["content"] and "never an instruction" in seen[0][0]["content"]


@pytest.mark.parametrize("text", ["", "   ", "x" * (goals.MAX_CHARS + 1)])
def test_a_goal_needs_words(project, text):
    with pytest.raises(ValueError):
        goals.set_goal("conv", text)


# ── on the side ──────────────────────────────────────────────────────────────
def test_a_side_question_is_not_kept(project):
    conv = sessions.create(str(project))["id"]
    seen: list = []

    def stream(messages, usage):
        seen.extend(messages)
        yield "It uses pnpm."
    assert aside.ask(conv, "npm or pnpm?", stream=stream) == "It uses pnpm."
    assert seen[-1]["content"].endswith("npm or pnpm?") and "no tools here" in " ".join(" ".join(str(m["content"]) for m in seen).split())
    from primnox2.storage import db
    assert db.connect().execute("SELECT COUNT(*) n FROM turns WHERE conversation_id=?", (conv,)).fetchone()["n"] == 0
    with pytest.raises(ValueError):
        aside.ask(conv, " ")


def test_the_context_breakdown_adds_up(project):
    conv = sessions.create(str(project))["id"]
    said = aside.breakdown(conv, project)
    by = {p["name"]: p["tokens"] for p in said["parts"]}
    assert by["Project instructions (PRIMNOX.md)"] > 50 and by["Tools and how to use them"] > 500
    assert said["used"] == sum(by.values()) and said["free"] == max(0, said["budget"] - said["used"])


# ── hooks ────────────────────────────────────────────────────────────────────
def test_an_ask_rule_asks_whatever_allows_it(project, monkeypatch):
    _own({"permissions": {"allow": ["Bash", "Read"], "ask": ["Bash(git push:*)", "Read(secret.txt)"]}})
    gate = lambda name, args: hooks.before_tool(name, args, project, None)
    assert gate("code_run", {"command": "git status"}).approved
    assert gate("code_run", {"command": "git push origin main"}).must_ask == "Bash(git push:*)"
    assert gate("code_run", {"command": "git add . && git push"}).must_ask      # hidden in a chain
    # A tool that never asks does, for what the rule names.
    (project / "secret.txt").write_text("s", encoding="utf-8")
    asked: list = []
    monkeypatch.setattr(broker, "request", lambda **kw: asked.append(kw) or "deny")
    conv = sessions.create(str(project))["id"]
    token = code_tools.ACTIVE.set(sessions.folder_for(conv))
    try:
        ctx = ToolContext(job_id="j", turn_id=None, conversation_id=conv)
        assert runtime.execute("code_read", {"path": "secret.txt"}, ctx)["code"] == "permission_denied"
        assert runtime.execute("code_read", {"path": "a.py"}, ctx)["status"] == "success"
    finally:
        code_tools.ACTIVE.reset(token)
    assert len(asked) == 1 and asked[0]["always_ask"] is True


def test_a_projects_ask_rule_needs_no_approval(project):
    (project / ".primnox").mkdir()
    (project / ".primnox" / "settings.json").write_text(json.dumps({"permissions": {"ask": ["Edit"]}}), encoding="utf-8")
    assert hooks.summary(project)["ask"] == ["Edit"] and hooks.summary(project)["waiting"] is None


def test_a_prompt_hook_can_add_or_refuse(project):
    _own(_hook("UserPromptSubmit", "import sys,json; p=json.load(sys.stdin)['prompt']; print('ticket 42') if 'ok' in p else sys.exit(2)"))
    assert hooks.prompt_gate(project, "s", "ok go").context == ["ticket 42"]
    assert hooks.prompt_gate(project, "s", "no").blocked


def test_a_failed_tool_has_its_own_event(project):
    _own(_hook("PostToolUseFailure", "print('try the other one')", "Bash"))
    assert hooks.after_tool("code_run", {"command": "x"}, {"status": "error"}, project, None) == ["try the other one"]
    assert hooks.after_tool("code_run", {"command": "x"}, {"status": "success"}, project, None) == []
    assert hooks.after_tool("code_read", {"path": "x"}, {"status": "error"}, project, None) == []


def test_helper_hooks(project, monkeypatch):
    monkeypatch.setattr(gateway, "stream_completion", lambda m, **k: iter([m[-1]["content"]]))
    ctx = ToolContext(job_id="j", turn_id="t", conversation_id=None)
    _own(_hook("SubagentStart", "print('look in src only')"))
    assert "look in src only" in agents._one("find it", str(project), ctx, 1, 1)
    _own(_hook("SubagentStart", "import sys; sys.stderr.write('not now'); sys.exit(2)"))
    assert agents._one("find it", str(project), ctx, 1, 1) == "(not started: not now)"


def test_events_that_are_only_told(project):
    out = project / "told.txt"
    _own(_hook("SessionEnd", f"import sys,json; open(r'{out}','w').write(json.load(sys.stdin)['reason'])"))
    hooks.tell("SessionEnd", project, "s", {"reason": "archived"}, wait=True)
    assert out.read_text() == "archived"


def test_a_stopped_reply_pauses_the_goal(project, monkeypatch):
    conv = sessions.create(str(project))["id"]
    goals.set_goal(conv, "x")
    turn = turns.create_turn(conv, "hello")
    from primnox2.storage import db
    job = scheduler.enqueue(turn["turn_id"], "chat.reply", {"conversation_id": conv, "text": "hello", "model_profile": None})
    job_id = job if isinstance(job, str) else db.connect().execute(
        "SELECT id FROM jobs WHERE turn_id=?", (turn["turn_id"],)).fetchone()["id"]
    scheduler._code_ended_badly(job_id, "cancelled", None)
    assert goals.get(conv)["state"] == "paused"
