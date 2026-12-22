"""A script made in a chat gets run, and run again once it is changed (2026-12-22).

Measured on eleven real "make a 6 slide deck" turns (two cloud models): every deck that was edited
was refused its second run as "the same call", and calls that were whole were thrown away for a stray
closing tag. The replies below are the shapes those models sent."""
from __future__ import annotations

import re

import pytest

from primnox2.cognition import validator
from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.settings import service as settings, tunables
from primnox2.tools import builtins, runtime as rt
from primnox2.tools.registry import ToolContext, get
from primnox2.workspaces import service as workspaces

BAR = "｜DSML｜"
MAKE = ('<tool name="create_workspace">{"kind": "node", "title": "Pitch", '
        '"files": {"deck.js": "build(\'one\')"}}</tool>')


def _wid(messages) -> str:
    return re.findall(r"ws_[0-9a-f]{32}", " ".join(str(m["content"]) for m in messages))[-1]


@pytest.fixture
def runs(monkeypatch):
    """What was run, instead of a sandbox: the text of the script each time."""
    ran: list[str] = []

    def fake(runtime, code, ctx, tier=None, **_):
        ran.append(code)
        return {"status": "success", "summary": "ran successfully", "output": "deck.pptx: 6 slides"}

    monkeypatch.setattr(builtins, "_execute_code", fake)
    # test_tunables.py leaves the step limit at one, and a deck takes four.
    tunables.reset("tools.max_steps")
    settings.set_many({"sandbox.auto_approve": "all"})
    yield ran
    settings.set_many({"sandbox.auto_approve": ""})


@pytest.fixture
def model(monkeypatch):
    def install(*steps):
        state = {"n": 0, "sent": []}

        def fake_stream(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                        override_profile=None, on_wait=None, **_):
            state["sent"].append([dict(m) for m in messages])
            step = steps[min(state["n"], len(steps) - 1)]
            state["n"] += 1
            if usage is not None:
                usage["model"] = "scripted"
            yield step(messages) if callable(step) else step

        monkeypatch.setattr(gateway, "stream_completion", fake_stream)
        return state
    return install


def _run(messages) -> str:
    return f'<tool name="run_workspace_script">{{"workspace_id": "{_wid(messages)}", "file": "deck.js"}}</tool>'


def _edit(messages) -> str:
    return (f'<tool name="update_workspace">{{"workspace_id": "{_wid(messages)}", "edits": '
            '[{"path": "deck.js", "old": "one", "new": "two"}]}</tool>')


def test_a_changed_script_runs_again_with_the_same_call(conversation, runs, model):
    from conftest import run_turn, wait_for_turn
    model(MAKE, _run, _edit, _run, "Done.")
    assert wait_for_turn(run_turn(conversation, "Make a deck")) == "completed"
    assert runs == ["build('one')", "build('two')"]


def test_an_unchanged_script_is_still_not_run_twice(conversation, runs, model):
    from conftest import run_turn, wait_for_turn
    state = model(MAKE, _run, _run, "Done.")
    assert wait_for_turn(run_turn(conversation, "Make a deck")) == "completed"
    assert runs == ["build('one')"]
    assert "already ran" in state["sent"][3][-1]["content"]


def test_a_run_with_the_workspace_left_out_runs_the_one_there_is(conversation, runs, model):
    from conftest import run_turn, wait_for_turn
    model(MAKE, '<tool name="run_workspace_script">\n{}\n</tool>', "Done.")
    assert wait_for_turn(run_turn(conversation, "Make a deck")) == "completed"
    assert runs == ["build('one')"]


def test_the_note_after_making_one_is_the_call_to_run_it():
    wid = "ws_" + "0" * 32
    [note] = validator.validate("create_workspace", {"files": {"deck.js": "x"}}, {"status": "success", "workspace_id": wid})
    call = rt.parse_call(note)
    assert call["name"] == "run_workspace_script" and call["arguments"] == {"workspace_id": wid, "file": "deck.js"}
    assert "run_python" not in note
    # Nothing to run in a note, and no one file to name when there are two.
    [note] = validator.validate("create_workspace", {"files": {"notes.md": "x"}}, {"status": "success", "workspace_id": wid})
    assert "run_workspace_script" not in note
    [note] = validator.validate("create_workspace", {"files": {"a.js": "x", "b.js": "y"}}, {"status": "success", "workspace_id": wid})
    assert "a.js, b.js" in note


class TestWhichWorkspace:
    def ask(self, conversation, turn=None, **args):
        return builtins._script_workspace(args, ToolContext(conversation_id=conversation, turn_id=turn))

    def make(self, conversation, title, turn, files=None):
        return workspaces.create("node", title, files or {"deck.js": title}, origin_turn_id=turn,
                                 conversation_id=conversation)["workspace_id"]

    @pytest.fixture
    def turn(self, conversation, model):
        from conftest import run_turn, wait_for_turn

        def go():
            model("Hello.")
            tid = run_turn(conversation, "hi")
            wait_for_turn(tid)
            return tid
        return go

    def test_none_yet(self, conversation):
        wid, problem = self.ask(conversation)
        assert not wid and "create_workspace" in problem

    def test_the_only_one_with_a_script(self, conversation, turn):
        t = turn()
        self.make(conversation, "Shopping", t, {"list.md": "tea"})
        deck = self.make(conversation, "Deck", t)
        assert self.ask(conversation, turn()) == (deck, "")

    def test_the_one_this_turn_wrote_last_but_never_a_guess_between_older_ones(self, conversation, turn):
        t = turn()
        first, second = self.make(conversation, "First", t), self.make(conversation, "Second", t)
        assert self.ask(conversation, t) == (second, "")
        wid, problem = self.ask(conversation, turn())
        assert not wid and first in problem and second in problem

    def test_an_id_that_is_wrong_is_never_swapped_for_another(self, conversation, turn):
        deck = self.make(conversation, "Deck", turn())
        wid, problem = self.ask(conversation, workspace_id="ws_nope")
        assert not wid and "ws_nope" in problem and deck in problem

    def test_another_chats_script_is_not_offered(self, conversation, turn):
        from primnox2.chat import turns
        self.make(conversation, "Deck", turn())
        other = turns.create_conversation()["id"]
        assert self.ask(other)[0] == ""

    def test_nobody_is_asked_to_allow_a_run_of_nothing(self, conversation):
        asked = []
        ctx = ToolContext(conversation_id=conversation, ask_permission=lambda *a, **k: asked.append(a) or "deny")
        assert rt.execute("run_workspace_script", {}, ctx)["status"] == "error"
        assert not asked and get("run_workspace_script").precheck is not None


@pytest.mark.parametrize("tail", [f"<\\/{BAR} parameter>", f"</{BAR} parameter>", f"</{BAR} parameter>\n</{BAR} invoke>"])
def test_a_stray_closing_tag_costs_nothing(tail):
    call = rt.parse_call(f'<tool name="run_workspace_script">\n{{"file": "deck.js", "workspace_id": "ws_1"}}\n{tail}\n</tool>')
    assert call["arguments"] == {"file": "deck.js", "workspace_id": "ws_1"} and not call.get("malformed")
    code = rt.parse_call(f'<tool name="run_python">\n```python\nprint(1)\n```\n{tail}\n</tool>')
    assert code["arguments"] == {"code": "print(1)"}


def test_the_same_tag_inside_the_text_is_left_alone():
    code = f"print('</{BAR} parameter>')\nprint(2)"
    assert rt.parse_call(f'<tool name="run_python">\n{code}\n</tool>')["arguments"]["code"] == code
    assert scheduler._repeat_is_pointless("run_workspace_script", {"status": "success"})
