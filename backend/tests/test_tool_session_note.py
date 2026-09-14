"""The `session_note` tool — tools/builtins.py's dispatch onto
cognition/session.py. Mirrors test_memory.py's direct-handler pattern for
`remember`, since the two tools are the same shape: a model-callable write
into a store, gated the same way at incognito, and rehydrated the same way
before it lands on disk.
"""
from __future__ import annotations

import pytest

from primnox2.cognition import session
from primnox2.memory import service as memory


@pytest.fixture
def clean_session_tool():
    session.drop_all()
    from primnox2.storage import db
    with db.tx() as c:
        c.execute("DELETE FROM session_context")
    yield
    session.drop_all()
    with db.tx() as c:
        c.execute("DELETE FROM session_context")


def test_noting_a_goal_reaches_session_context(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation)
    out = registry.get("session_note").handler(
        {"kind": "goal", "text": "ship the export feature"}, ctx)

    assert out["status"] == "success"
    assert session.for_conversation(conversation).goal == "ship the export feature"


def test_an_unknown_kind_is_refused(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation)
    out = registry.get("session_note").handler(
        {"kind": "opinion", "text": "anything"}, ctx)

    assert out["status"] == "error"


def test_a_fact_defaults_to_task_scope_through_the_tool(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation)
    registry.get("session_note").handler(
        {"kind": "fact", "text": "the deploy is scheduled for Friday"}, ctx)

    facts = session.for_conversation(conversation).working_facts
    assert facts and facts[0]["scope"] == session.TASK


def test_task_state_needs_no_text(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation)
    out = registry.get("session_note").handler(
        {"kind": "task_state", "state": "in_progress"}, ctx)

    assert out["status"] == "success"
    assert session.for_conversation(conversation).task_state == session.IN_PROGRESS


def test_an_invalid_task_state_is_refused_through_the_tool(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation)
    out = registry.get("session_note").handler(
        {"kind": "task_state", "state": "kind of done maybe"}, ctx)

    assert out["status"] == "error"


def test_an_incognito_chat_still_notes_session_context_but_never_persists_it(
    clean_session_tool,
):
    """Session context is safe for incognito the same way LiveGraph is — it
    stays in memory for the life of the chat, it just never reaches disk."""
    from primnox2.chat import turns
    from primnox2.tools import registry, runtime  # noqa: F401
    from primnox2.storage import db

    cid = turns.create_conversation("Incognito", incognito=True)["id"]
    ctx = registry.ToolContext(conversation_id=cid)
    out = registry.get("session_note").handler(
        {"kind": "fact", "text": "incognito working fact"}, ctx)

    assert out["status"] == "success"
    assert session.for_conversation(cid).working_facts[0]["text"] == "incognito working fact"
    row = db.connect().execute(
        "SELECT 1 FROM session_context WHERE conversation_id=?", (cid,)).fetchone()
    assert row is None


def test_a_placeholder_is_rehydrated_before_it_is_noted(clean_session_tool, conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(
        conversation_id=conversation,
        rehydrate=lambda text: text.replace("§FIRSTNAME_1§", "kalani"))
    registry.get("session_note").handler(
        {"kind": "fact", "text": "the reviewer is §FIRSTNAME_1§"}, ctx)

    facts = session.for_conversation(conversation).working_facts
    assert facts[0]["text"] == "the reviewer is kalani"


def test_the_model_is_told_the_tool_exists(clean_session_tool):
    from primnox2.tools import registry, runtime  # noqa: F401

    spec = registry.get("session_note")
    assert spec is not None
    assert "remember" in spec.description   # points at its sibling, same as
                                             # recall_memory/graph_query do
