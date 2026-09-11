"""cognition/session.py — the Session Context Manager.

Mirrors the shape of test_knowledge_graph.py's LiveGraph tests where the
two modules share a concern (persistence, incognito, drop-on-delete) and
otherwise tests the pieces LiveGraph has no equivalent for: goal
transitions, open questions, assumptions vs facts, TTL-based expiry, and
the explicit, never-automatic promotion path into Memory.
"""
from __future__ import annotations

import pytest

from primnox2.cognition import session
from primnox2.memory import service as memory
from primnox2.storage import db


@pytest.fixture
def clean_session():
    session.drop_all()
    with db.tx() as c:
        c.execute("DELETE FROM session_context")
        c.execute("DELETE FROM memories")
    yield
    session.drop_all()
    with db.tx() as c:
        c.execute("DELETE FROM session_context")
        c.execute("DELETE FROM memories")


# ── goal ─────────────────────────────────────────────────────────────────────
def test_a_goal_is_set_and_rendered(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("ship the export feature", turn=1)
    assert ctx.goal == "ship the export feature"
    assert "ship the export feature" in ctx.render()


def test_a_goal_change_keeps_the_old_one_in_history(clean_session, conversation):
    """"Go back to what we were doing before" needs the earlier goal to still
    exist somewhere, not be silently overwritten."""
    ctx = session.for_conversation(conversation)
    ctx.set_goal("build the export feature", turn=1)
    ctx.set_goal("fix the crash it caused", turn=9)

    assert ctx.goal == "fix the crash it caused"
    assert ctx.goal_history == [{"text": "build the export feature", "turn": 9}]
    # render() only shows the CURRENT goal — history is not conversation noise
    assert "build the export feature" not in ctx.render()


def test_setting_the_same_goal_again_is_a_no_op(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("ship the export feature", turn=1)
    ctx.set_goal("ship the export feature", turn=5)
    assert ctx.goal_history == []


# ── open questions ───────────────────────────────────────────────────────────
def test_an_open_question_is_unresolved_until_answered(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    qid = ctx.ask("which environment should this deploy to?", turn=2)

    assert len(ctx.unresolved()) == 1
    assert "which environment" in ctx.render()

    assert ctx.resolve(qid, "staging") is True
    assert ctx.unresolved() == []
    assert "which environment" not in ctx.render()


def test_resolving_an_unknown_question_fails_quietly(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.resolve("sq_does_not_exist", "anything") is False


# ── assumptions ──────────────────────────────────────────────────────────────
def test_an_unconfirmed_assumption_is_labelled_as_such(clean_session, conversation):
    """"The project probably uses Postgres" and "the project uses Postgres"
    are different claims — render() must not blur them."""
    ctx = session.for_conversation(conversation)
    ctx.assume("the project uses Postgres", turn=3, confidence=0.6)

    rendered = ctx.render()
    assert "not yet confirmed" in rendered
    assert "the project uses Postgres" in rendered


def test_confirming_an_assumption_removes_it_from_the_unconfirmed_list(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    aid = ctx.assume("the project uses Postgres", turn=3, confidence=0.6)
    assert ctx.confirm(aid) is True

    a = next(x for x in ctx.assumptions if x["id"] == aid)
    assert a["confirmed"] is True
    assert a["confidence"] == 1.0
    assert "not yet confirmed" not in ctx.render()
    # still on the record as an assumption, not silently reclassified
    assert a in ctx.assumptions


# ── working facts and expiry ─────────────────────────────────────────────────
def test_a_working_fact_defaults_to_task_scope(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("the deploy is scheduled for Friday", turn=1)
    f = next(x for x in ctx.working_facts if x["id"] == fid)
    assert f["scope"] == session.TASK
    assert f["expires_at_turn"] is None   # task-scoped facts don't expire on a clock


def test_a_temporary_fact_expires_after_its_default_ttl(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_fact("scratch value for this calculation", turn=10, scope=session.TEMPORARY)

    assert ctx.prune_expired(current_turn=14) == 0   # still inside the 5-turn TTL
    assert ctx.prune_expired(current_turn=16) == 1   # now past it
    assert ctx.working_facts == []


def test_an_explicit_ttl_overrides_the_scope_default(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_fact("holds for exactly two turns", turn=1, scope=session.GLOBAL, ttl_turns=2)
    assert ctx.prune_expired(current_turn=2) == 0
    assert ctx.prune_expired(current_turn=3) == 1


def test_prune_never_touches_questions_or_assumptions(clean_session, conversation):
    """Those go stale when something ANSWERS them, not on a clock — pruning
    them by turn count would drop a question nobody got round to yet."""
    ctx = session.for_conversation(conversation)
    ctx.ask("still open", turn=1)
    ctx.assume("still unconfirmed", turn=1)
    ctx.note_fact("expires fast", turn=1, scope=session.TEMPORARY)

    ctx.prune_expired(current_turn=100)
    assert len(ctx.unresolved()) == 1
    assert len(ctx.assumptions) == 1


# ── promotion ────────────────────────────────────────────────────────────────
def test_promoting_a_fact_writes_it_to_memory(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("ZPROMOTE the API key rotates every 90 days", turn=1)

    result = ctx.promote(fid)
    assert result is not None
    assert result["stored"] is True
    assert any(m["text"] == "ZPROMOTE the API key rotates every 90 days"
               for m in memory.live())


def test_a_fact_is_never_promoted_twice(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    fid = ctx.note_fact("ZPROMOTE twice check", turn=1)
    ctx.promote(fid)
    assert ctx.promote(fid) is None
    assert len([m for m in memory.live() if m["text"] == "ZPROMOTE twice check"]) == 1


def test_promoting_an_unknown_fact_returns_none(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.promote("sf_does_not_exist") is None


def test_an_incognito_session_refuses_to_promote(clean_session, conversation):
    """The tool layer enforces this for `remember` itself, but promote() calls
    memory.remember() directly — it must carry the same guarantee on its own
    rather than relying on every future caller to re-check incognito."""
    ctx = session.SessionContext(conversation, persistent=False)
    fid = ctx.note_fact("ZPROMOTE should never reach memory", turn=1)
    assert ctx.promote(fid) is None
    assert memory.live() == []


# ── contradiction detection ──────────────────────────────────────────────────
def test_a_conflicting_working_fact_is_reported_as_a_contradiction(clean_session, conversation):
    """The standing form: callable on its own, no render or turn required."""
    ctx = session.for_conversation(conversation)
    ctx.note_fact("I use MySQL for this project", turn=1)
    memories = [{"id": "m1", "text": "I use Postgres for this project"}]

    found = ctx.contradictions(memories)
    assert len(found) == 1
    assert found[0]["fact_text"] == "I use MySQL for this project"
    assert found[0]["memory_id"] == "m1"
    assert found[0]["memory_text"] == "I use Postgres for this project"


def test_an_unrelated_fact_is_not_a_contradiction(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_fact("the deploy window is Friday afternoons", turn=1)
    memories = [{"id": "m1", "text": "I use Postgres for this project"}]

    assert ctx.contradictions(memories) == []


def test_no_working_facts_is_no_contradictions(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.contradictions([{"id": "m1", "text": "anything"}]) == []


def test_no_memories_is_no_contradictions(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.note_fact("I use MySQL for this project", turn=1)
    assert ctx.contradictions([]) == []


def test_multiple_facts_each_report_their_own_contradiction(clean_session, conversation):
    """Adversarial: "I use X for Y" / "I use Z for Y" templates were tried
    here first and dropped — a fact and an UNRELATED memory sharing the
    same template score exactly 0.5 (the conflict floor, inclusive) purely
    off shared scaffolding words ("I", "use", "for", "the"), the identical
    trap the real CONFLICT_FLOOR value was tuned against. Measured before
    trusting these: the two pairs below score 0.71 for their intended match
    and 0.0 for every cross pair."""
    ctx = session.for_conversation(conversation)
    ctx.note_fact("the primary database runs on MySQL", turn=1)
    ctx.note_fact("background jobs are queued through Redis", turn=1)
    memories = [
        {"id": "m1", "text": "the primary database runs on Postgres"},
        {"id": "m2", "text": "background jobs are queued through RabbitMQ"},
        {"id": "m3", "text": "my favorite color is blue"},
    ]

    found = ctx.contradictions(memories)
    assert len(found) == 2
    assert {f["memory_id"] for f in found} == {"m1", "m2"}


def test_nothing_is_promoted_on_its_own(clean_session, conversation):
    """The whole point: a session can accumulate facts all conversation and
    Memory must stay untouched unless promote() is called."""
    ctx = session.for_conversation(conversation)
    ctx.note_fact("ZNOPROMOTE never explicitly promoted", turn=1)
    ctx.save()
    session.evict(conversation)
    assert memory.live() == []


# ── task state ───────────────────────────────────────────────────────────────
def test_task_state_defaults_to_not_started(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.task_state == session.NOT_STARTED


def test_an_invalid_task_state_is_refused(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.set_task_state("halfway there") is False
    assert ctx.task_state == session.NOT_STARTED
    assert ctx.set_task_state(session.IN_PROGRESS) is True
    assert ctx.task_state == session.IN_PROGRESS


# ── priority ─────────────────────────────────────────────────────────────────
def test_a_user_command_outranks_everything():
    assert session.higher_priority("user_command", "session_decision") == "user_command"
    assert session.higher_priority("long_term_memory", "user_command") == "user_command"


def test_session_facts_outrank_long_term_memory():
    assert session.higher_priority("session_fact", "long_term_memory") == "session_fact"


def test_an_unknown_source_loses_to_a_known_one():
    assert session.higher_priority("session_fact", "made_up_source") == "session_fact"
    assert session.higher_priority("made_up_source", "inference") == "inference"


# ── checkpoint / recovery / forking ─────────────────────────────────────────
def test_a_snapshot_round_trips_through_restore(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("goal A", turn=1)
    ctx.ask("question A", turn=1)
    ctx.assume("assumption A", turn=1)
    ctx.note_fact("fact A", turn=1)
    ctx.set_task_state(session.IN_PROGRESS)
    checkpoint = ctx.snapshot()

    ctx.set_goal("goal B", turn=5)
    ctx.set_task_state(session.DONE)
    assert ctx.goal == "goal B"

    ctx.restore(checkpoint)
    assert ctx.goal == "goal A"
    assert ctx.task_state == session.IN_PROGRESS


def test_forking_leaves_the_source_untouched(clean_session, conversation):
    source = session.for_conversation(conversation)
    source.set_goal("shared starting point", turn=1)
    source.note_fact("shared fact", turn=1)

    forked = session.fork(conversation, "conv_forked_probe")
    forked.set_goal("a different direction", turn=2)
    forked.note_fact("only in the fork", turn=2)

    assert source.goal == "shared starting point"
    assert len(source.working_facts) == 1
    assert forked.goal == "a different direction"
    assert len(forked.working_facts) == 2

    session.drop("conv_forked_probe")


def test_forking_onto_a_conversation_that_already_has_context_is_refused(clean_session, conversation):
    """Adversarial: reproduced without this guard — forking A onto an
    EXISTING conversation B silently discarded B's own goal and facts with
    no error at all. A fresh conversation_id (the normal, intended use)
    always starts empty, so this only fires on the destructive case."""
    source = session.for_conversation(conversation)
    source.set_goal("source goal", turn=1)

    target_id = "conv_target_with_its_own_state"
    target = session.for_conversation(target_id)
    target.set_goal("target's own goal, already in progress", turn=1)
    target.note_fact("target's own fact", turn=1)

    with pytest.raises(ValueError, match="already has its own session context"):
        session.fork(conversation, target_id)

    # And the refusal must actually be a no-op — not a partial overwrite.
    still_target = session.for_conversation(target_id)
    assert still_target.goal == "target's own goal, already in progress"
    assert len(still_target.working_facts) == 1

    session.drop(target_id)


def test_forking_with_overwrite_true_replaces_it_anyway(clean_session, conversation):
    source = session.for_conversation(conversation)
    source.set_goal("source goal", turn=1)

    target_id = "conv_target_explicit_overwrite"
    target = session.for_conversation(target_id)
    target.set_goal("will be explicitly replaced", turn=1)

    forked = session.fork(conversation, target_id, overwrite=True)
    assert forked.goal == "source goal"

    session.drop(target_id)


# ── persistence ──────────────────────────────────────────────────────────────
def test_state_survives_eviction_and_reload(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("persisted goal", turn=1)
    ctx.note_fact("persisted fact", turn=1)
    session.evict(conversation)   # saves, then drops from memory

    reloaded = session.for_conversation(conversation)
    assert reloaded.goal == "persisted goal"
    assert len(reloaded.working_facts) == 1
    assert reloaded.working_facts[0]["text"] == "persisted fact"


def test_an_incognito_session_never_touches_disk(clean_session, conversation):
    ctx = session.SessionContext(conversation, persistent=False)
    ctx.set_goal("incognito goal", turn=1)
    assert ctx.save() is False
    row = db.connect().execute(
        "SELECT 1 FROM session_context WHERE conversation_id=?", (conversation,)).fetchone()
    assert row is None


def test_a_clean_state_saves_nothing(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert ctx.save() is False   # nothing set, nothing dirty


def test_drop_removes_the_row_and_the_in_memory_copy(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("to be dropped", turn=1)
    ctx.save()

    assert session.drop(conversation) is True
    assert conversation not in session.active()
    row = db.connect().execute(
        "SELECT 1 FROM session_context WHERE conversation_id=?", (conversation,)).fetchone()
    assert row is None


# ── stated-fact extraction ────────────────────────────────────────────────────
# The failure this closes: a bare `x = value` in plain conversation was
# measured, repeatedly (real A/B against a live model, not a hunch), not to
# survive as history the model actually leans on. `extract_stated_facts` is
# the deterministic harvester; `note_stated_facts` is what actually writes.
def test_a_bare_assignment_is_extracted():
    assert session.extract_stated_facts("so if a = 2 then") == [("a", "a = 2")]


def test_an_assignment_with_trailing_punctuation_is_extracted():
    assert session.extract_stated_facts("a = 2. Just say OK.") == [("a", "a = 2")]


def test_a_labelled_codeword_is_extracted_without_a_copula():
    assert session.extract_stated_facts(
        "Remember codeword PLATYPUS-7731. Reply with just: OK"
    ) == [("codeword", "The codeword is PLATYPUS-7731")]


def test_a_labelled_password_with_is_is_extracted():
    assert session.extract_stated_facts("the password is hunter2, remember that") == [
        ("password", "The password is hunter2"),
    ]


def test_an_equality_comparison_is_not_a_statement():
    """`==` must never read as `x = value` — it is a question, not a fact."""
    assert session.extract_stated_facts("is a == b?") == []


def test_plain_english_with_no_equals_sign_extracts_nothing():
    assert session.extract_stated_facts("what is a?") == []
    assert session.extract_stated_facts("if that is the case then what") == []


def test_a_name_sentence_is_out_of_scope_here():
    """Identity facts ('my name is X') already work via the `remember` tool
    the model reliably calls for them — this extractor exists for the
    things it does NOT reliably call `remember` for."""
    assert session.extract_stated_facts("My name is Zorblax. Just say OK.") == []


def test_multiple_assignments_in_one_message_are_each_extracted():
    assert session.extract_stated_facts("x = 5 and y = 10") == [
        ("x", "x = 5"), ("y", "y = 10"),
    ]


def test_extraction_is_capped_per_message(clean_session):
    text = " and ".join(f"v{i} = {i}" for i in range(10))
    facts = session.extract_stated_facts(text)
    assert len(facts) == session._MAX_FACTS_PER_MESSAGE


def test_note_stated_facts_writes_into_working_facts(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    added = session.note_stated_facts(ctx, "so if a = 2 then", turn=1)
    assert len(added) == 1
    assert ctx.working_facts[0]["text"] == "a = 2"
    assert ctx.working_facts[0]["scope"] == session.TASK
    assert "a = 2" in ctx.render()


def test_a_later_assignment_supersedes_the_earlier_one_for_the_same_subject(
    clean_session, conversation,
):
    ctx = session.for_conversation(conversation)
    session.note_stated_facts(ctx, "a = 2", turn=1)
    session.note_stated_facts(ctx, "actually a = 5 now.", turn=2)
    a_facts = [f for f in ctx.working_facts if f["text"].lower().startswith("a ")]
    assert len(a_facts) == 1
    assert a_facts[0]["text"] == "a = 5 now"


def test_note_stated_facts_is_a_noop_when_nothing_is_stated(clean_session, conversation):
    ctx = session.for_conversation(conversation)
    assert session.note_stated_facts(ctx, "what is a?", turn=1) == []
    assert ctx.working_facts == []
