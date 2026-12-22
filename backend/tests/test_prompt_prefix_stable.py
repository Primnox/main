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
