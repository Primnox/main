"""A message too long for the model is cut in the middle, and the user is told.

Token run, 2026-11-20 (scripts/relay/tokens.py, 'over'): an 800,000-character
paste reached the model as its first 510,000 characters. The end — where
people put "…so what's wrong?" — was gone, nothing in the reply or the turn
said so, and the model answered as though it had read the whole thing.
"""
from __future__ import annotations

from conftest import run_turn, wait_for_turn

from primnox2.chat import turns
from primnox2.context import service as context


def _paste(n_lines: int) -> str:
    return "".join(f"2026-11-19T10:00:{i % 60:02d}Z INFO worker processed job {i}\n" for i in range(n_lines))


def test_the_model_gets_the_start_and_the_end_with_the_gap_marked(conversation):
    text = "summarize this log please\n" + _paste(4000) + "AND THE LAST LINE SAYS PINEAPPLE"
    bundle = context.build(conversation, text, budget=12_000)
    sent = bundle.messages[-1]["content"]
    assert sent.startswith("summarize this log please")
    assert sent.rstrip().endswith("PINEAPPLE")
    assert "left out" in sent and len(sent) < len(text)
    assert bundle.prompt_cut is not None
    kept, total = bundle.prompt_cut
    assert total == len(text) and 0 < kept < total
    assert bundle.tokens <= bundle.budget


def test_a_message_that_fits_is_sent_whole_with_no_cut(conversation):
    bundle = context.build(conversation, "hi there", budget=12_000)
    assert bundle.messages[-1]["content"] == "hi there" and bundle.prompt_cut is None


def test_a_short_message_is_not_called_cut_when_the_system_prompt_overflows(conversation):
    # Seen live on the echo provider (2026-11-25): the tool grammar alone is
    # bigger than a small model's window, so the prompt went through the cut
    # path, kept its 200-character floor — which a short message fits in
    # whole — and the turn said "only 100% of it was sent".
    text = "Give me three tips for writing clean Python."
    bundle = context.build(conversation, text, budget=1024, extra_system="x " * 6000)
    assert bundle.messages[-1]["content"] == text
    assert bundle.prompt_cut is None


def _notices(conversation_id: str, turn_id: str) -> list[dict]:
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return [b for b in row["assistant_message"]["blocks"] if b["type"] == "notice"]


def test_the_turn_says_how_much_of_the_message_was_sent(scripted, conversation, monkeypatch):
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 12_000)
    scripted("Here's the summary of what I could read.")
    turn_id = run_turn(conversation, "summarize\n" + _paste(4000))
    assert wait_for_turn(turn_id) == "completed"
    notices = [n for n in _notices(conversation, turn_id) if n["code"] == "prompt_truncated"]
    assert len(notices) == 1, _notices(conversation, turn_id)
    assert "too long" in notices[0]["message"] and "%" in notices[0]["message"]


def test_a_normal_message_gets_no_such_notice(scripted, conversation):
    scripted("Hello!")
    turn_id = run_turn(conversation, "hi")
    assert wait_for_turn(turn_id) == "completed"
    assert not [n for n in _notices(conversation, turn_id) if n["code"] == "prompt_truncated"]


# ── an old message too big for what is left of the budget ───────────────────
# Token run, 2026-11-20 ('giant'): a 350,000-character log, then "how many
# errors were there?". The log was one message bigger than the budget, so the
# follow-up went with no log at all and nothing said so: history stops at the
# first message that does not fit. It now goes cut, start and end.

def _history(bundle) -> list[dict]:
    return [m for m in bundle.messages[1:-1] if m["role"] != "system"]


def test_an_old_paste_too_big_to_resend_goes_as_its_start_and_end(scripted, conversation, monkeypatch):
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 12_000)
    scripted("I see a few timeouts.")
    log = "here's our log, whats wrong?\n" + _paste(4000) + "LAST LINE: PINEAPPLE"
    assert wait_for_turn(run_turn(conversation, log)) == "completed"

    bundle = context.build(conversation, "how many errors were there?", budget=12_000)
    history = _history(bundle)
    assert [m["role"] for m in history] == ["user", "assistant"]
    sent = history[0]["content"]
    assert sent.startswith("here's our log") and sent.rstrip().endswith("PINEAPPLE")
    assert "left out" in sent and len(sent) < len(log)
    assert history[1]["content"] == "I see a few timeouts."
    assert bundle.tokens <= bundle.budget and bundle.included_turns == 1


def test_an_old_reply_too_big_keeps_its_question(scripted, conversation, monkeypatch):
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 12_000)
    essay = "Containers standardised shipping. " * 3000 + "THE END"
    scripted(essay)
    assert wait_for_turn(run_turn(conversation, "write me a very long essay on containers")) == "completed"

    bundle = context.build(conversation, "thanks, now shorter", budget=12_000)
    history = _history(bundle)
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "write me a very long essay on containers"
    assert history[1]["content"].rstrip().endswith("THE END") and "left out" in history[1]["content"]
    assert bundle.tokens <= bundle.budget


def test_with_no_real_room_left_the_old_message_is_left_out(scripted, conversation, monkeypatch):
    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 12_000)
    scripted("ok")
    assert wait_for_turn(run_turn(conversation, "log:\n" + _paste(4000))) == "completed"
    # A hundred tokens are left: too few for any part of it that says something. With a few hundred it is shortened.
    room = context.build(conversation, "hi", budget=12_000).room
    filler = "word " * int((room - 100) / (context.estimate_tokens("word " * 1_000) / 1_000))
    bundle = context.build(conversation, filler, budget=12_000)
    assert bundle.room < 150 and _history(bundle) == [] and bundle.dropped_turns == 1
