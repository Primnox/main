"""A step on a Code session's task list leaves it done or dropped, never by being forgotten (coding/todo.py)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from primnox2.coding import sessions, todo
from primnox2.coding import tools as code_tools
from primnox2.models import gateway


def _block(name: str, args: dict) -> str:
    return f'<tool name="{name}">{json.dumps(args)}</tool>'


def plan(steps: str) -> str:
    return _block("code_plan", {"steps": steps})


@pytest.fixture
def model(monkeypatch):
    def install(*replies):
        state = {"n": 0, "sent": []}

        def fake_stream(messages, usage=None, **_kw):
            state["sent"].append([dict(m) for m in messages])
            reply = replies[min(state["n"], len(replies) - 1)]
            state["n"] += 1
            if usage is not None:
                usage["model"] = "scripted"
            yield reply

        monkeypatch.setattr(gateway, "stream_completion", fake_stream)
        return state
    return install


@pytest.fixture
def session(tmp_path: Path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    return sessions.create(str(tmp_path), mode="edits")["id"]


def ask(conv: str, text: str) -> str:
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    tid = run_turn(conv, text)
    assert wait_for_turn(tid) == "completed"
    row = next(t for t in turns.get_history(conv) if t["turn_id"] == tid)
    return (row.get("assistant_message") or {}).get("text") or ""


def test_it_cannot_finish_with_steps_open_and_say_nothing(session, model):
    state = model(plan("- [x] Read it\n- [~] Fix it\n- [ ] Run the tests"), "Done.",
                  plan("- [x] Read it\n- [x] Fix it\n- [-] Run the tests (there are none)"), "Fixed. There are no tests here.")
    assert ask(session, "fix x") == "Fixed. There are no tests here."
    told = state["sent"][2][-1]["content"]
    assert "2 steps are still open" in told and "- [ ] Run the tests" in told and "You decide" in told
    assert todo.still_open(session) == []


def test_it_is_asked_once_and_what_it_leaves_stays_for_the_next_request(session, model):
    state = model(plan("- [x] Fix it\n- [ ] Deploy it"), "Done.", "Fixed. Deploying waits for your key.",
                  "The answer is 4.")
    assert ask(session, "fix x") == "Fixed. Deploying waits for your key."
    assert state["n"] == 3 and todo.still_open(session) == ["Deploy it"]
    # Another request, about something else: it is told, and not held up by it at the end.
    assert ask(session, "what is 2 + 2?") == "The answer is 4."
    assert state["n"] == 4
    system = "\n".join(m["content"] for m in state["sent"][3] if m["role"] == "system")
    assert "Still open on your task list" in system and "- [ ] Deploy it" in system
    assert todo.still_open(session) == ["Deploy it"]


def test_a_shorter_list_loses_nothing(session, model):
    state = model(plan("- [~] Fix the parser\n- [ ] Update the docs"), plan("- [x] Fix the parser"),
                  plan("- [x] Fix the parser\n- [x] Update the docs"), "Both are done.")
    assert ask(session, "fix it") == "Both are done."
    assert "were put back: Update the docs" in state["sent"][2][-1]["content"]
    assert todo.still_open(session) == []
    # The screen is told the list as it stands, not as the model sent it.
    from primnox2.storage import db
    rows = db.connect().execute("SELECT payload FROM events WHERE conversation_id = ? AND kind = 'tool.result' ORDER BY sequence",
                                (session,)).fetchall()
    second = json.loads(rows[1]["payload"])
    assert [(s["text"], s["status"]) for s in second["steps"]] == [("Fix the parser", "done"), ("Update the docs", "todo")]
    assert second["summary"] == "1/2 done"


def test_a_plan_to_approve_is_not_work_left_undone(tmp_path, model):
    conv = sessions.create(str(tmp_path), mode="plan")["id"]
    state = model(plan("- [ ] Fix it\n- [ ] Test it"), "That is my plan.")
    assert ask(conv, "how would you fix it?") == "That is my plan." and state["n"] == 2
    assert todo.still_open(conv) == ["Fix it", "Test it"]
    assert "Still open" not in code_tools.prompt_block(tmp_path, "plan", conv)


def test_it_goes_with_the_session(session):
    todo.take(session, [{"text": "Fix it", "status": "todo"}])
    from primnox2.app import _code_session_ended
    _code_session_ended(session, "archived")
    assert todo.still_open(session) == ["Fix it"]
    _code_session_ended(session, "deleted")
    assert todo.still_open(session) == []


@pytest.mark.parametrize("a, b, one", [
    ("Run the tests", "Run the test suite", True),
    ("Add the switch to Settings", "Add a dark mode switch in Settings", True),
    ("Fix the bug", "Fixing the bug", True),
    ("Write the docs", "Write the tests", False),
    ("Fix the parser", "Fix the printer", False),
    ("Test", "Test the login", False),
    ("डॉक्स लिखो", "डॉक्स लिखो", True),
    # With why it was dropped, or a note, in any of the ways a model writes one.
    ("Translate it", "Translate it (you only sell in Panjim)", True),
    ("Translate it", "Translate it — not needed", True),
    ("Translate it", "Translate it: you only sell in Panjim", True),
    ("Translate it", "Translate it, since you only sell in Panjim", True),
    ("Translate the menu", "Translate the prices (later)", False),
])
def test_the_same_step_in_other_words(a, b, one):
    assert todo.same(a, b) is one and todo.same(b, a) is one


def test_dropped_with_a_reason_is_dropped(session):
    todo.take(session, [{"text": "Translate it", "status": "todo"}, {"text": "Fix it", "status": "todo"}])
    whole, lost = todo.take(session, code_tools.parse_steps("- [-] Translate it (you only sell in Panjim)\n- [ ] Fix it"))
    assert lost == [] and len(whole) == 2 and todo.still_open(session) == ["Fix it"]


def test_dropped_is_read_with_its_reason():
    assert code_tools.parse_steps("- [-] Migrate the data (there is none)\n- [x] Read") == [
        {"text": "Migrate the data (there is none)", "status": "dropped"}, {"text": "Read", "status": "done"}]
    assert code_tools.parse_steps([{"text": "a", "status": "cancelled"}]) == [{"text": "a", "status": "dropped"}]
