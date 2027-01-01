"""A reply with no tool call ends the turn, so one that only announces work
("I'll map the project first…") leaves the user with nothing. _promised_next
finds those, and must leave finished answers alone."""
import pytest

from conftest import run_turn, wait_for_turn
from primnox2.chat import turns
from primnox2.kernel.scheduler import _gives_up, _promised_next
from primnox2.models import gateway
from primnox2.tools import runtime


@pytest.mark.parametrize("reply", [
    # 2026-12-20, DeepSeek Flash in a Code session: the whole reply, no call.
    "I'll map the project first, then dig into what it actually does.",
    "First, I'll read the config and see how the routes are wired.",
    "Let me start by listing the files in the project.",
    "I'll begin with the tests, since they show what the code is meant to do.",
    "I'm going to check the logs first.",
    "Next I'll make the backup folder and copy the files.",
    "I'll read it next.",
])
def test_announced_work_is_caught(reply):
    assert _promised_next(reply)


@pytest.mark.parametrize("reply", [
    "Done: the backup is in D:\\Backups\\photos, 214 files.",
    "Should I map the project first, or go straight to the tests?",
    "The first time you run it, it asks for a key. After that it remembers.",
    "I'll be here if you need anything else.",
    "Read the first chapter first; the rest builds on it.",
    "Here are the three features worth marketing:\n\n1. Offline sync\n2. Shared boards\n3. Export to PDF",
])
def test_finished_answers_are_left_alone(reply):
    assert _promised_next(reply) is None


# ── A script that failed, and a reply that leaves it there ──────────────────

@pytest.mark.parametrize("reply", [
    # GPT-5.4 mini, 2026-12-31: each the end of a turn that was to make a presentation, with no file made.
    "The script failed because `pptx` was never defined. It used `pptx.ShapeType.rect`, but only `pptxgen` had been created.\n\nI\u2019ll fix the workspace code and rerun it.",
    "The deck build is still failing because `pptx` is referenced on line 191, but that variable does not exist. The script needs one more edit.",
    "The theme object is incomplete for this kit, which is why it failed on `theme.bg is undefined`. I\u2019m fixing the theme fields and rerunning the script.",
])
def test_a_failed_document_is_not_the_end(reply):
    assert _gives_up("run_workspace_script", reply) and _gives_up("run_node", reply)


def test_an_answer_found_without_the_script_is_left_alone():
    assert not _gives_up("run_python", "The average of your runs is 6.81 km.")
    assert not _gives_up("run_workspace_script", "The script needs your logo, which isn't attached. Can you send it?")


def _answered(conversation, monkeypatch, replies, runs):
    """The last words of a turn in which the model says `replies`, and its scripts end as `runs` says. And how often it was sent back."""
    sent, left, ended = [], list(replies), list(runs)

    def stream(messages, **_):
        sent.append(messages[-1]["content"])
        yield left.pop(0) if len(left) > 1 else left[0]

    def execute(name, arguments, ctx):
        ok = ended.pop(0)
        return {"status": "success" if ok else "error", "summary": "ran" if ok else "exited with code 1", "output": "" if ok else "ReferenceError: pptx is not defined", "changes": {}}
    monkeypatch.setattr(gateway, "stream_completion", stream)
    monkeypatch.setattr(runtime, "execute", execute)
    tid = run_turn(conversation, "a deck on bees")
    assert wait_for_turn(tid) == "completed"
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    return row["assistant_message"]["text"], sum("The last thing you ran failed" in str(m) for m in sent)


def _run(n):
    return f'<tool name="run_workspace_script">{{"file": "deck{n}.js"}}</tool>'


def test_the_model_is_sent_back_to_mend_it(conversation, monkeypatch):
    said, times = _answered(conversation, monkeypatch, [_run(1), "It failed because pptx is not defined. I\u2019ll fix it.", _run(2), "Your deck is ready."], [False, True])
    assert said == "Your deck is ready." and times == 1


def test_and_twice_at_most(conversation, monkeypatch):
    said, times = _answered(conversation, monkeypatch, [_run(1), "It failed.", "It failed again.", "The deck could not be made here."], [False])
    assert said == "The deck could not be made here." and times == 2


def test_a_slip_in_the_script_is_not_searched_for(monkeypatch):
    from primnox2.tools.registry import ToolContext
    monkeypatch.setattr(runtime, "_advertised", lambda name: True)

    def told(output, turn):
        return runtime._when_stuck("run_workspace_script", {"status": "error", "output": output}, ToolContext(conversation_id="c", turn_id=turn))["output"]
    assert "web_search" not in told("/x/deck.js:191\nReferenceError: pptx is not defined\n    at main", "t-slip")
    assert "web_search" in told("Error: EPERM: operation not permitted", "t-other")
