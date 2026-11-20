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


def _notices(conversation_id: str, turn_id: str) -> list[dict]:
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return [b for b in row["assistant_message"]["blocks"] if b["type"] == "notice"]


def test_the_turn_says_how_much_of_the_message_was_sent(scripted, conversation, monkeypatch):
    monkeypatch.setattr(context, "budget_for_model", lambda: 12_000)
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
