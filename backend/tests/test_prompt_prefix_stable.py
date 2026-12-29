"""Each step of a tool loop re-sends the conversation. A local model reuses the
work it already did on a prompt only up to the first character that changed,
so a step must send everything the last step sent, unchanged, and add to it."""
from __future__ import annotations

import pytest

from primnox2.models import gateway
from primnox2.tools import registry
from primnox2.tools.registry import LOW, ToolSpec

from conftest import run_turn, wait_for_turn


@pytest.fixture
def probe_tool():
    registry.register(ToolSpec(name="probe_note", description="t", danger=LOW, parameters={
        "text": {"type": "string", "required": True}},
        handler=lambda args, ctx: {"status": "success", "summary": f"noted {args['text']}"}))
    yield
    registry._REGISTRY.pop("probe_note", None)


def _flat(messages: list[dict]) -> str:
    return "".join(f"<{m['role']}>{m['content']}" for m in messages)


def test_each_step_extends_the_last_one(conversation, probe_tool, monkeypatch):
    sent: list[str] = []
    replies = iter(['<tool name="probe_note">{"text": "a"}</tool>',
                    '<tool name="probe_note">{"text": "b"}</tool>',
                    '<tool name="probe_note">{"text": "c"}</tool>',
                    "All three are noted."])

    def fake_stream(messages, **_):
        # Another test's background work can still ask a model, and took one of these replies.
        if "note a, b and c" not in _flat(messages):
            yield "Nothing to add."
            return
        sent.append(_flat(messages))
        yield next(replies)

    monkeypatch.setattr(gateway, "stream_completion", fake_stream)
    tid = run_turn(conversation, "note a, b and c")
    assert wait_for_turn(tid) == "completed"
    assert len(sent) == 4
    for step, (before, after) in enumerate(zip(sent, sent[1:]), start=1):
        same = next((i for i, (x, y) in enumerate(zip(before, after)) if x != y), len(before))
        assert same == len(before), (
            f"step {step + 1} changed the prompt at character {same} of {len(before)}: "
            f"{before[max(0, same - 60):same + 60]!r} became {after[max(0, same - 60):same + 60]!r}")


def test_a_code_session_keeps_its_tools_so_that_what_was_sent_is_read_back(tmp_path):
    """They stand before the conversation. Eight more came at the first message with "page" in it, and the whole session was
    bought again at full price: 21% of the request before was kept (measured 2026-12-29)."""
    from conftest import wait_for_turn

    from primnox2.coding import sessions
    from primnox2.models import gateway as gw
    sent: list[str] = []
    asked = [0]

    def fake_stream(messages, **_):
        # The first request of each message: "Done." without having done it is asked about once more.
        if "[the session]" in _flat(messages) and len(sent) < asked[0]:
            sent.append(_flat(messages))
        yield "Done."

    with pytest.MonkeyPatch.context() as m:
        m.setattr(gw, "stream_completion", fake_stream)
        # Room for the whole session: the tests' own model has too little for a Code session's earlier messages.
        m.setattr("primnox2.context.service.budget_for_model", lambda *a, **k: 100_000)
        for first, more in (("[the session] Why does the login fail?", True), ("[the session] Make a page for my shop", False)):
            sent.clear()
            c = sessions.create(str(tmp_path), "auto")["id"]
            for n, said in enumerate((first, "Now build a page with a chart, from the pdf we discussed last week", "Remind me every Friday to look at the slides"), 1):
                asked[0] = n
                assert wait_for_turn(run_turn(c, said)) == "completed"
            assert len(sent) == 3
            for before, after in zip(sent, sent[1:]):
                assert after.startswith(before[:len(before) - 200]), "the start of the request changed between two messages"
            # What isn't described is named, with how to ask for it.
            assert "artifact_create" in sent[0] and ('<tool name="artifact_create">' not in sent[0]) is more
