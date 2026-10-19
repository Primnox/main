"""Anti-drift harness, state layer (plan tasks 1 and 2).

The harness keeps the conversation's thread in `cognition/session.py`'s
SessionContext rather than in a store of its own. These tests cover what the
harness adds to it: the user's own questions (verbatim, with stable Q refs),
the current focus with its history, conventions, level, item origins, and the
edit / remove / supersede path a person uses from the "Keeping in mind" panel.

What they guard most closely is the old contract: a snapshot written before
these fields existed must still load, an empty session must still render
nothing, and anything superseded or removed must leave `working_facts`, the
list other modules read as "currently true".
"""
from __future__ import annotations

import pytest

from primnox2.cognition import session
from primnox2.storage import db


@pytest.fixture
def clean_session():
    session.drop_all()
    with db.tx() as c:
        c.execute("DELETE FROM session_context")
    yield
    session.drop_all()
    with db.tx() as c:
        c.execute("DELETE FROM session_context")


# ── user questions ───────────────────────────────────────────────────────────
def test_a_user_question_is_kept_verbatim_with_a_stable_ref(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    q1 = ctx.note_user_question("Wait, why +2 and not -2?", turn=3)
    q2 = ctx.note_user_question("Is that the left-left case?", turn=4)

    assert q1["ref"] == "Q1" and q2["ref"] == "Q2"
    assert q1["text"] == "Wait, why +2 and not -2?"
    assert q1["status"] == "open" and q1["origin"] == "user"
    assert [q["ref"] for q in ctx.open_user_questions()] == ["Q1", "Q2"]


def test_a_user_question_resolves_by_ref_or_id(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    q1 = ctx.note_user_question("Why +2?", turn=1)
    q2 = ctx.note_user_question("And the right side?", turn=2)

    assert ctx.resolve_user_question("Q1", turn=2) is True
    assert ctx.resolve_user_question(q2["id"], turn=3) is True
    assert ctx.resolve_user_question("Q9", turn=3) is False
    assert ctx.open_user_questions() == []
    assert q1["answered_turn"] == 2


def test_a_blank_question_is_ignored(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.note_user_question("   ", turn=1) is None
    assert ctx.user_questions == []


def test_refs_never_repeat_after_a_question_is_removed(clean_session, conversation):
    """A removed Q1 must not hand its ref to the next question: a reply that
    says it answers Q1 would then point at the wrong thing."""
    ctx = session.for_conversation(conversation)
    q1 = ctx.note_user_question("first", turn=1)
    ctx.remove_item(q1["id"])
    assert ctx.note_user_question("second", turn=2)["ref"] == "Q2"


# ── focus, level, conventions, origins ───────────────────────────────────────
def test_a_focus_change_keeps_the_previous_focus(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_focus("object", "node 30", ref="n30", turn=4)
    ctx.set_focus("lesson_step", "Step 5: rotate right", ref="step:5", turn=6)

    assert ctx.focus["label"] == "Step 5: rotate right"
    assert ctx.focus_history[-1]["label"] == "node 30"
    assert ctx.focus_history[-1]["ref"] == "n30"


def test_an_unknown_focus_kind_is_refused(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.set_focus("weather", "sunny", turn=1) is False
    assert ctx.focus is None


def test_level_and_style_are_recorded(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.set_level("beginner", style="visual first") is True
    assert ctx.level == {"level": "beginner", "style": "visual first"}
    assert ctx.set_level("wizard") is False


def test_a_convention_is_recorded_once_with_its_origin(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    cid = ctx.note_convention("Balance = left height minus right height",
                              origin="source:as_41:309:1180-1242", turn=2)
    again = ctx.note_convention("balance = LEFT height minus right height", turn=5)

    assert again == cid
    assert len(ctx.conventions) == 1
    assert ctx.conventions[0]["ref"] == "C1"
    assert ctx.conventions[0]["origin"] == "source:as_41:309:1180-1242"


def test_a_fact_carries_an_origin_and_a_ref(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    f1 = ctx.note_fact("Node 30 has balance +2", turn=4, origin="engine:avl.insert(10)")
    f2 = ctx.note_fact("The user's deadline is Friday", turn=5)

    facts = {f["id"]: f for f in ctx.working_facts}
    assert facts[f1]["origin"] == "engine:avl.insert(10)" and facts[f1]["ref"] == "F1"
    assert facts[f2]["origin"] == "conversation" and facts[f2]["ref"] == "F2"


# ── snapshot compatibility, render, incognito ────────────────────────────────
def test_a_snapshot_round_trips_every_new_field(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_user_question("Why +2?", turn=1)
    ctx.set_focus("object", "node 30", ref="n30", turn=1)
    ctx.set_level("detailed")
    ctx.note_convention("Use Python, not JavaScript", turn=1)
    fid = ctx.note_fact("a = 2", turn=1)
    ctx.remove_item(fid)

    copy = session.SessionContext("other")
    copy.restore(ctx.snapshot())
    assert copy.snapshot() == ctx.snapshot()


def test_a_snapshot_from_before_the_harness_still_loads(clean_session, conversation):
    """Exactly the keys a v9-era SessionContext wrote, and nothing else."""
    old = {
        "goal": "ship it", "goal_history": [],
        "open_questions": [], "assumptions": [],
        "working_facts": [{"id": "sf_1", "text": "a = 2", "turn": 1, "scope": "task",
                           "expires_at_turn": None, "promoted": False}],
        "task_state": "in_progress",
    }
    ctx = session.SessionContext(conversation)
    ctx.restore(old)

    assert ctx.user_questions == [] and ctx.conventions == [] and ctx.retired == []
    assert ctx.focus is None and ctx.level is None and ctx.focus_history == []
    assert ctx.working_facts[0]["origin"] == "conversation"
    assert ctx.working_facts[0]["ref"] == "F1"
    assert "a = 2" in ctx.render()


def test_an_empty_session_still_renders_nothing(clean_session, conversation):
    assert session.for_conversation(conversation).render() == ""


def test_render_names_the_new_fields_when_present(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_focus("object", "node 30", ref="n30", turn=1)
    ctx.note_user_question("Why +2?", turn=1)
    ctx.note_convention("Balance = left height minus right height", turn=1)
    ctx.set_level("beginner", style="visual first")
    out = ctx.render()

    assert "node 30" in out
    assert 'Q1 "Why +2?"' in out
    assert "Balance = left height minus right height" in out
    assert "beginner" in out


def test_is_empty_counts_the_new_fields(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.is_empty()
    ctx.note_user_question("Why?", turn=1)
    assert not ctx.is_empty()


def test_an_incognito_session_never_writes(clean_session, conversation):
    ctx = session.for_conversation("incognito-x", persistent=False)
    ctx.note_user_question("Why +2?", turn=1)
    ctx.note_convention("Use Python", turn=1)
    assert ctx.save() is False
    row = db.connect().execute(
        "SELECT COUNT(*) AS n FROM session_context WHERE conversation_id=?",
        ("incognito-x",)).fetchone()
    assert row["n"] == 0


def test_the_new_fields_persist_through_save_and_load(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_user_question("Why +2?", turn=1)
    ctx.set_focus("object", "node 30", ref="n30", turn=1)
    assert ctx.save() is True

    session.drop_all()
    reloaded = session.for_conversation(conversation)
    assert reloaded.open_user_questions()[0]["text"] == "Why +2?"
    assert reloaded.focus["ref"] == "n30"


# ── edit, remove, supersede (task 2) ─────────────────────────────────────────
def test_a_user_correction_supersedes_a_convention(clean_session, conversation):
    """The same five words in a different order: a word-overlap check sees a
    duplicate, so a correction must supersede explicitly, never by similarity."""
    ctx = session.for_conversation(conversation)
    old = ctx.note_convention("Balance = left height minus right height",
                              origin="source:as_41:309:1180-1242", turn=2)
    new = ctx.edit_item(old, "Balance = right height minus left height", turn=7)

    assert new is not None and new["origin"] == "user"
    assert [c["text"] for c in ctx.conventions] == ["Balance = right height minus left height"]
    retired = next(r for r in ctx.retired if r["id"] == old)
    assert retired["status"] == "superseded" and retired["superseded_by"] == new["id"]
    assert retired["kind"] == "convention"
    assert "left height minus right height" not in ctx.render()


def test_editing_a_fact_supersedes_it_and_keeps_the_old_one(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("The deadline is Friday", turn=1)
    new = ctx.edit_item(fid, "The deadline is Monday", turn=3)

    assert [f["text"] for f in ctx.working_facts] == ["The deadline is Monday"]
    assert next(r for r in ctx.retired if r["id"] == fid)["superseded_by"] == new["id"]


def test_supersede_records_where_the_new_text_came_from(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("Node 30 has balance +1", turn=1, origin="model")
    new = ctx.supersede(fid, "Node 30 has balance +2", origin="engine:avl.insert(10)", turn=2)
    assert new["origin"] == "engine:avl.insert(10)"


def test_removing_an_item_hides_it_but_keeps_it_retired(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("a = 2", turn=1)
    assert ctx.remove_item(fid) is True

    assert ctx.working_facts == []
    assert next(r for r in ctx.retired if r["id"] == fid)["status"] == "removed"
    assert "a = 2" not in ctx.render()


def test_a_replacement_never_inherits_the_old_items_ref(clean_session, conversation):
    """Superseding Q1 must give the rewording Q2: a reply that cited Q1 was
    answering the old wording, and the two must stay distinguishable."""
    ctx = session.for_conversation(conversation)
    q1 = ctx.note_user_question("Why +2?", turn=1)
    fid = ctx.note_fact("a = 2", turn=1)
    assert ctx.edit_item(q1["id"], "Why is the balance +2?", turn=2)["ref"] == "Q2"
    assert ctx.edit_item(fid, "a = 3", turn=2)["ref"] == "F2"


def test_unknown_ids_are_refused(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.remove_item("sf_nope") is False
    assert ctx.edit_item("sf_nope", "x") is None
    assert ctx.supersede("sf_nope", "x", origin="user") is None


def test_editing_the_goal_goes_through_goal_history(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("revise trees", turn=1)
    assert ctx.edit_item("goal", "revise AVL trees for the midterm", turn=2) is not None
    assert ctx.goal == "revise AVL trees for the midterm"
    assert ctx.goal_history[-1]["text"] == "revise trees"


def test_items_lists_live_and_retired_entries_for_the_panel(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("revise trees", turn=1)
    ctx.set_focus("object", "node 30", ref="n30", turn=1)
    ctx.note_user_question("Why +2?", turn=1)
    old = ctx.note_convention("left minus right", turn=1)
    ctx.edit_item(old, "right minus left", turn=2)

    kinds = {(i["kind"], i["status"]) for i in ctx.items()}
    assert ("goal", "open") in kinds
    assert ("focus", "open") in kinds
    assert ("question", "open") in kinds
    assert ("convention", "open") in kinds
    assert ("convention", "superseded") in kinds
    for item in ctx.items():
        assert {"id", "kind", "text", "origin", "status"} <= set(item)
