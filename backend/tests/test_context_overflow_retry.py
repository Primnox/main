"""A chat too long for the model is shortened and asked once more."""
from primnox2.kernel import scheduler


def _m(role, text):
    return {"role": role, "content": text}


def test_the_older_half_goes_and_the_prompt_stays():
    messages = [_m("system", "s"), _m("user", "q1"), _m("assistant", "a1"),
                _m("user", "q2"), _m("assistant", "a2"),
                _m("user", "q3"), _m("assistant", "a3"), _m("user", "now")]
    kept = [m["content"] for m in scheduler._without_older_half(messages)]
    assert kept == ["s", "q3", "a3", "now"]


def test_the_history_never_starts_with_an_orphaned_reply():
    messages = [_m("system", "s"), _m("user", "q1"), _m("assistant", "a1"), _m("user", "now")]
    assert [m["content"] for m in scheduler._without_older_half(messages)] == ["s", "now"]


def test_with_no_history_there_is_nothing_to_drop():
    assert scheduler._without_older_half([_m("system", "s"), _m("user", "now")]) is None


def test_a_turn_that_overflows_is_answered_on_the_second_try(monkeypatch):
    from conftest import run_turn, wait_for_turn
    from primnox2.chat import turns
    from primnox2.models import gateway

    from primnox2.context import service as context

    monkeypatch.setattr(context, "budget_for_model", lambda *_a, **_k: 100_000)
    sizes = []

    def fake(messages, *args, **kwargs):
        sizes.append(len(messages))
        if "tell me more" in messages[-1]["content"] and len(sizes) == 2:
            raise RuntimeError("prompt is too long: 210000 tokens > 200000 maximum")
        yield "fine."

    monkeypatch.setattr(gateway, "stream_completion", fake)
    conversation = turns.create_conversation("long one")["id"]
    wait_for_turn(run_turn(conversation, "first question"))
    tid = run_turn(conversation, "tell me more")
    status = wait_for_turn(tid)
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    assert status == "completed", (sizes, row)
    assert sizes[2] < sizes[1], sizes
    row = next(t for t in turns.get_history(conversation) if t["turn_id"] == tid)
    assert row["assistant_message"]["text"] == "fine."
    assert [b["code"] for b in row["assistant_message"]["blocks"] if b["type"] == "notice"] == ["context_trimmed"]
