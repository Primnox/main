"""Auto mode leaves what needs a yes for later and goes on working (coding/auto_later.py)."""
from __future__ import annotations

import json
import sys

import pytest

from primnox2.coding import auto_later, sessions
from primnox2.coding import tools as code_tools
from primnox2.models import gateway
from primnox2.storage import db
from primnox2.tools.permissions import DENY, broker
from primnox2.tools.registry import ToolContext

PUSH = "git push origin main"


def _run(command: str) -> str:
    return f'<tool name="code_run">{json.dumps({"command": command})}</tool>'


@pytest.fixture
def turn(tmp_path, monkeypatch):
    """A whole request in Auto (or another mode), with a scripted model. What was asked, in order, with how far the model had come."""
    monkeypatch.setattr(code_tools, "_shell", lambda: [sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)

    def go(*replies, mode="auto", answer=DENY):
        from conftest import run_turn, wait_for_turn
        sent, asked = [], []

        def stream(messages, usage=None, **_):
            sent.append(messages[-1]["content"])
            if usage is not None:
                usage["model"] = "scripted"
            yield replies[min(len(sent), len(replies)) - 1]
        monkeypatch.setattr(gateway, "stream_completion", stream)
        monkeypatch.setattr(broker, "request", lambda **kw: asked.append((len(sent), kw["detail"])) or answer)
        conv = sessions.create(str(tmp_path), mode)["id"]
        tid = run_turn(conv, "tidy this up")
        assert wait_for_turn(tid) == "completed"
        steps = [json.loads(r["payload"]) for r in db.connect().execute(
            "SELECT payload FROM events WHERE turn_id = ? AND kind = 'tool.result' ORDER BY sequence", (tid,))]
        return {"sent": sent, "asked": asked, "steps": steps}
    return go


def test_the_work_goes_on_and_the_question_comes_when_the_rest_is_done(turn):
    got = turn(_run(PUSH), _run("print('the rest')"), _run(PUSH), "Done, but for the push.")
    assert [n for n, _ in got["asked"]] == [3]                      # not at the first try, with work still to do
    assert "Auto mode stops here because it sends something out of this computer" in got["asked"][0][1]
    assert "has not been asked yet" in got["sent"][1] and "send exactly this command again" in got["sent"][1]
    assert "the rest" in got["sent"][2]
    first = got["steps"][0]
    assert (first["code"], first["summary"]) == ("left_for_later", "left for later: it sends something out of this computer")


def test_what_turns_out_not_to_be_needed_is_never_asked(turn):
    got = turn(_run(PUSH), "Everything is tidy. I left out the push.")
    assert got["asked"] == [] and all(s["status"] != "success" for s in got["steps"])


def test_many_in_a_row_do_not_end_the_request_as_going_round_in_circles(turn):
    got = turn(*[_run(f"npm publish --tag t{i}") for i in range(auto_later.MAX_LEFT)], "Nothing of that was needed.")
    assert got["asked"] == [] and len(got["steps"]) == auto_later.MAX_LEFT and len(got["sent"]) == auto_later.MAX_LEFT + 1


def test_the_other_modes_ask_at_once(turn):
    assert [n for n, _ in turn(_run(PUSH), "Done.", mode="edits")["asked"]] == [1]


def test_left_once_and_only_so_many_times():
    ctx = ToolContext(job_id="j", conversation_id="c", turn_id="t_left_once")
    why = "it deletes files"
    assert "it deletes files" in auto_later.leave(ctx, "rm  -rf\n../x", why)
    assert auto_later.leave(ctx, "rm -rf ../x", why) is None         # the same, written with other spaces
    for i in range(auto_later.MAX_LEFT - 1):
        assert auto_later.leave(ctx, f"rm -rf ../y{i}", why)
    assert auto_later.leave(ctx, "rm -rf ../z", why) is None
    # Another request starts afresh, and without a request or a folder there is nothing to come back to.
    assert auto_later.leave(ToolContext(job_id="j", conversation_id="c", turn_id="t_left_other"), "rm -rf ../x", why)
    assert auto_later.leave(ToolContext(job_id="j", conversation_id="c", turn_id=None), "rm -rf ../x", why) is None
    assert auto_later.leave(ctx, "ls", "there is no project folder to run it in") is None
