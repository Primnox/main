"""The brief (cognition/brief.py) and main chat carrying it.

L1: the builder on its own. It fits the budget, it drops in the spec's order
(oldest facts, then settled questions, then memory), it never drops the goal, the
focus, the question being answered or the conventions, and equal state gives an
equal brief.

L2: a scripted model turn through the real scheduler sees the brief, in place of
the old session block and not beside it, after the history and just ahead of the
new message so that a change of state never disturbs the history's cache, within
the budget, unchanged on a turn that adds no state, and without leaving a trace
on disk for an incognito chat.
"""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.cognition import brief, session
from primnox2.context import service as context
from primnox2.models import gateway
from primnox2.storage import db

from conftest import run_turn, wait_for_turn

CHARS_PER_TOKEN = 3.5      # context.chars_per_token default


def _facts(n: int, width: int = 40) -> list[brief.Fact]:
    return [brief.Fact(f"fact-{i:02d} " + "x" * width) for i in range(1, n + 1)]


def _questions(prefix: str, n: int, answer: str | None = None) -> list[brief.Question]:
    return [brief.Question(f"{prefix}{i}", f"question {prefix}{i} " + "q" * 30, answer) for i in range(1, n + 1)]


def _full_state(**over) -> brief.BriefState:
    state = brief.BriefState(
        goal="Build a small Flask API that tracks gym sessions", status="in_progress",
        focus="the sessions table", conventions=["Python only, no JavaScript"],
        current_question="Which columns does the sessions table need?",
        open_questions=_questions("Q", 2), settled_questions=_questions("S", 3, "answered"),
        facts=_facts(10), memory=[f"memory-{i} " + "m" * 40 for i in range(1, 5)])
    for k, v in over.items():
        setattr(state, k, v)
    return state


def _limit(tokens: int) -> int:
    return int(tokens * CHARS_PER_TOKEN)


# ── L1: the builder ──────────────────────────────────────────────────────────
def test_a_state_with_nothing_in_it_is_no_brief():
    out = brief.build(brief.BriefState(), budget_tokens=600)
    assert out.text == "" and out.tokens == 0


def test_a_state_that_fits_is_written_whole_in_a_fixed_order():
    out = brief.build(_full_state(), budget_tokens=4000)
    assert out.dropped == {} and not out.shortened and not out.over_budget
    positions = [out.text.index(part) for part in (
        "Goal:", "Focus:", "Conventions and constraints:", "Question being answered now:",
        "Open questions:", "Settled questions:", "Established, oldest first:", "From memory:")]
    assert positions == sorted(positions)
    assert "Goal: Build a small Flask API that tracks gym sessions (status: in_progress)" in out.text
    assert "- Q1: question Q1" in out.text and "- S1: question S1 " in out.text and "-> answered" in out.text


def test_over_budget_the_oldest_facts_go_first():
    full = brief.build(_full_state(), budget_tokens=4000)
    # Room for everything except a few facts.
    budget = int((len(full.text) - 3 * 50) / CHARS_PER_TOKEN)
    out = brief.build(_full_state(), budget_tokens=budget)

    assert out.dropped.get("facts", 0) >= 1 and set(out.dropped) == {"facts"}
    kept = [f"fact-{i:02d}" for i in range(1, 11) if f"fact-{i:02d}" in out.text]
    assert kept == [f"fact-{i:02d}" for i in range(11 - len(kept), 11)], "what stays must be the newest facts"
    assert "S1:" in out.text and "memory-1" in out.text, "settled questions and memory outlive facts"
    assert len(out.text) <= _limit(budget)


def test_after_the_facts_the_settled_questions_go_oldest_first():
    state = _full_state(facts=[])
    full = brief.build(state, budget_tokens=4000)
    out = brief.build(state, budget_tokens=int((len(full.text) - 40) / CHARS_PER_TOKEN))

    assert set(out.dropped) == {"settled"}
    assert "S1:" not in out.text and "S3:" in out.text, "the oldest settled question goes first"
    assert "memory-1" in out.text


def test_after_the_settled_questions_memory_goes_least_relevant_first():
    state = _full_state(facts=[], settled_questions=[])
    full = brief.build(state, budget_tokens=4000)
    out = brief.build(state, budget_tokens=int((len(full.text) - 40) / CHARS_PER_TOKEN))

    assert set(out.dropped) == {"memory"}
    assert "memory-4" not in out.text and "memory-1" in out.text, "memory arrives most relevant first"


def test_the_goal_focus_current_question_and_conventions_are_never_dropped():
    state = _full_state(facts=_facts(40), settled_questions=_questions("S", 10, "ok"),
                        memory=[f"memory-{i} " + "m" * 40 for i in range(1, 11)])
    out = brief.build(state, budget_tokens=200)       # the smallest the tunable allows

    assert out.dropped["facts"] == 40 and out.dropped["settled"] == 10, "everything droppable went first"
    assert "open" not in out.dropped, "and the open questions were not needed to make room"
    for kept in ("Build a small Flask API", "the sessions table", "Python only, no JavaScript",
                 "Which columns does the sessions table need?", "Q1:", "Q2:"):
        assert kept in out.text
    assert len(out.text) <= _limit(200) and not out.over_budget


def test_a_newest_open_question_outlives_the_droppable_parts():
    state = _full_state(conventions=["c " * 150], goal="g " * 150)
    out = brief.build(state, budget_tokens=200)
    assert out.dropped.get("open") == 1 and "Q1:" not in out.text and "Q2:" in out.text,         "with every droppable part gone, the older open question goes and the newest stays"


def test_never_dropped_parts_that_are_too_long_are_shortened_not_removed():
    long_goal = "Build a very long thing " * 80
    state = brief.BriefState(goal=long_goal, focus="the focus", conventions=["use right minus left"],
                             current_question="what next?")
    out = brief.build(state, budget_tokens=200)

    assert out.shortened and not out.over_budget and len(out.text) <= _limit(200)
    assert "…" in out.text and "Build a very long thing" in out.text
    assert "the focus" in out.text and "use right minus left" in out.text and "what next?" in out.text


@pytest.mark.parametrize("budget", [200, 250, 400, 600, 1200])
@pytest.mark.parametrize("facts,settled,memory", [(0, 0, 0), (3, 1, 1), (12, 6, 8), (80, 30, 20)])
def test_the_brief_never_exceeds_its_budget(budget, facts, settled, memory):
    state = _full_state(facts=_facts(facts), settled_questions=_questions("S", settled, "ok"),
                        memory=[f"memory-{i} " + "m" * 60 for i in range(memory)])
    out = brief.build(state, budget_tokens=budget)
    assert len(out.text) <= _limit(budget), (len(out.text), out.dropped)
    assert out.tokens <= budget and not out.over_budget


def test_the_budget_is_the_drift_brief_tokens_tunable(monkeypatch):
    state = _full_state(facts=_facts(60))
    monkeypatch.setenv("PRIMNOX2_DRIFT_BRIEF_TOKENS", "200")
    small = brief.build(state)
    monkeypatch.setenv("PRIMNOX2_DRIFT_BRIEF_TOKENS", "4000")
    large = brief.build(state)
    assert small.budget == 200 and large.budget == 4000
    assert len(small.text) <= _limit(200) and len(large.text) > len(small.text)
    assert large.dropped == {}


def test_equal_state_gives_an_equal_brief_whatever_turn_it_was_noted_on():
    a = session.SessionContext("a", persistent=False)
    b = session.SessionContext("b", persistent=False)
    a.set_goal("ship it", turn=1)
    a.note_fact("a = 2", turn=3)
    b.set_goal("ship it", turn=40)
    b.note_fact("a = 2", turn=57)
    assert brief.for_session(a).text == brief.for_session(b).text


# ── L1: reading a conversation's session context ─────────────────────────────
def test_question_labels_do_not_move_when_a_question_is_answered():
    ctx = session.SessionContext("c", persistent=False)
    q1 = ctx.ask("first?", turn=1)
    ctx.ask("second?", turn=2)
    before = brief.for_session(ctx).text
    assert "- Q1: first?" in before and "- Q2: second?" in before

    ctx.resolve(q1, "yes")
    after = brief.for_session(ctx).text
    assert "- Q2: second?" in after and "- Q1: first? -> yes" in after


def test_an_unconfirmed_assumption_is_marked_and_a_confirmed_one_is_left_out():
    ctx = session.SessionContext("c", persistent=False)
    ctx.note_fact("the deploy is on Friday", turn=1)
    ctx.assume("the project uses Postgres", turn=2)
    confirmed = ctx.assume("the repo is private", turn=3)
    ctx.confirm(confirmed)
    text = brief.for_session(ctx).text
    assert "- the project uses Postgres (unconfirmed)" in text and "the repo is private" not in text
    assert text.index("the deploy is on Friday") < text.index("the project uses Postgres")


def test_the_task_status_is_shown_only_once_it_means_something():
    ctx = session.SessionContext("c", persistent=False)
    ctx.set_goal("ship it", turn=1)
    assert "(status" not in brief.for_session(ctx).text
    ctx.set_task_state(session.IN_PROGRESS)
    assert "Goal: ship it (status: in_progress)" in brief.for_session(ctx).text


# ── L2: a scripted model turn sees it ────────────────────────────────────────
@pytest.fixture()
def seen(scripted, monkeypatch):
    """The messages of every model call, with the scripted model behind them."""
    scripted("Noted.")
    inner = gateway.stream_completion
    calls: list[list[dict]] = []

    def spy(messages, *args, **kwargs):
        calls.append([dict(m) for m in messages])
        return inner(messages, *args, **kwargs)

    monkeypatch.setattr(gateway, "stream_completion", spy)
    session.drop_all()
    yield calls
    session.drop_all()


def _brief_messages(messages: list[dict]) -> list[dict]:
    return [m for m in messages if m["role"] == "system" and m["content"].startswith(brief.HEADER)]


def _ask(conversation: str, text: str) -> None:
    assert wait_for_turn(run_turn(conversation, text)) == "completed"


def test_a_turn_carries_the_brief_built_from_the_session_state(seen, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    ctx.ask("Should it be SQLite or Postgres?", turn=1)
    ctx.note_fact("Authentication is a single API token", turn=2)
    ctx.save()

    _ask(conversation, "What tables would you start with?")

    messages = seen[0]
    found = _brief_messages(messages)
    assert len(found) == 1
    text = found[0]["content"]
    assert "Goal: Build a Flask API for gym sessions" in text
    assert "- Q1: Should it be SQLite or Postgres?" in text
    assert "- Authentication is a single API token" in text
    # Ahead of the new message and nothing between them.
    assert messages[-1] == {"role": "user", "content": "What tables would you start with?"}
    assert messages[-2] == found[0]


def test_the_brief_replaces_the_old_session_block_and_does_not_sit_beside_it(seen, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    ctx.note_fact("Authentication is a single API token", turn=2)
    ctx.save()

    _ask(conversation, "What next?")

    everything = "\n".join(m["content"] for m in seen[0] if m["role"] == "system")
    assert "Current goal:" not in everything and "Established this session:" not in everything
    assert everything.count("Build a Flask API for gym sessions") == 1
    assert everything.count("Authentication is a single API token") == 1


def test_a_conversation_with_nothing_established_gets_no_brief(seen, conversation):
    _ask(conversation, "hello there")
    assert _brief_messages(seen[0]) == []


def test_the_brief_in_a_turn_is_within_the_budget_and_drops_the_oldest_facts(seen, conversation, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_DRIFT_BRIEF_TOKENS", "200")
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    for i in range(1, 41):
        ctx.note_fact(f"fact-{i:02d} the gym log keeps a record of item {i}", turn=i)
    ctx.save()

    _ask(conversation, "What tables would you start with?")

    text = _brief_messages(seen[0])[0]["content"]
    assert context.estimate_tokens(text) <= 200
    assert "Goal: Build a Flask API for gym sessions" in text
    assert "fact-40" in text and "fact-01" not in text


def test_the_brief_comes_after_the_history_not_before_it(seen, conversation):
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    ctx.save()
    _ask(conversation, "What tables would you start with?")
    _ask(conversation, "And the sessions table?")

    second = seen[1]
    roles = [m["role"] for m in second]
    assert roles[-4:] == ["user", "assistant", "system", "user"]
    assert second[-4]["content"] == "What tables would you start with?"
    assert second[-2]["content"].startswith(brief.HEADER)


def test_the_prompt_is_the_same_up_to_the_brief_on_a_turn_that_adds_nothing_to_the_state(seen, conversation):
    """The local model reuses its cache up to the first token that differs, so
    everything it was sent last turn, before the brief, must be sent again as it was."""
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    ctx.note_fact("Authentication is a single API token", turn=1)
    ctx.save()

    _ask(conversation, "What tables would you start with?")
    _ask(conversation, "And the sessions table?")
    _ask(conversation, "Which columns?")

    first, second, third = (_brief_messages(call)[0] for call in seen[:3])
    assert first == second == third
    for earlier, later in ((seen[0], seen[1]), (seen[1], seen[2])):
        head = earlier.index(_brief_messages(earlier)[0])
        assert later[:head] == earlier[:head]


def test_a_fact_added_between_turns_changes_only_the_brief_and_leaves_the_history_a_prefix(seen, conversation):
    """The point of putting it after the history: new state costs the model the
    brief and the new message, not the whole conversation again."""
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    ctx.save()
    _ask(conversation, "What tables would you start with?")
    _ask(conversation, "And the sessions table?")

    ctx.note_fact("Authentication is a single API token", turn=3)
    ctx.save()
    _ask(conversation, "Which columns?")

    before, after = seen[1], seen[2]
    assert _brief_messages(before)[0] != _brief_messages(after)[0]
    assert "Authentication is a single API token" in _brief_messages(after)[0]["content"]
    head = before.index(_brief_messages(before)[0])
    assert [m["role"] for m in before[:head]] == ["system", "user", "assistant"],         "the first exchange is in front of the brief"
    assert after[:head] == before[:head], "everything ahead of the brief, history included, is unchanged"


def test_a_stated_fact_reaches_the_next_turns_brief(seen, conversation):
    _ask(conversation, "Let a = 2 sets per exercise.")
    _ask(conversation, "What tables would you start with?")
    assert _brief_messages(seen[0]) == []                      # not known yet on the turn that states it
    assert "- a = 2 sets per exercise" in _brief_messages(seen[1])[0]["content"]


def test_an_incognito_chat_has_the_brief_and_leaves_nothing_on_disk(seen):
    cid = turns.create_conversation("private", incognito=True)["id"]
    ctx = session.for_conversation(cid, persistent=False)
    ctx.set_goal("Plan a surprise party", turn=1)
    ctx.note_fact("The venue is the garden", turn=1)
    ctx.save()

    _ask(cid, "Who should I invite?")

    assert "Goal: Plan a surprise party" in _brief_messages(seen[0])[0]["content"]
    row = db.connect().execute("SELECT 1 FROM session_context WHERE conversation_id = ?", (cid,)).fetchone()
    assert row is None


def test_an_incognito_chat_whose_state_nothing_touched_first_is_still_memory_only(seen):
    """Context assembly is the first thing to ask for the session context of a
    new chat. It must not create one that would be written to disk."""
    cid = turns.create_conversation("private", incognito=True)["id"]
    _ask(cid, "Let a = 2 sets per exercise.")
    _ask(cid, "Who should I invite?")

    assert session.for_conversation(cid).persistent is False
    assert "- a = 2 sets per exercise" in _brief_messages(seen[1])[0]["content"]
    row = db.connect().execute("SELECT 1 FROM session_context WHERE conversation_id = ?", (cid,)).fetchone()
    assert row is None


def test_the_bundle_says_the_brief_was_retrieved_in_place_of_the_session_block(conversation):
    session.drop_all()
    ctx = session.for_conversation(conversation)
    ctx.set_goal("Build a Flask API for gym sessions", turn=1)
    bundle = context.build(conversation, "What next?")
    assert "brief" in bundle.retrieved and "session" not in bundle.retrieved
    session.drop_all()
