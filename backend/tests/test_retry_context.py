"""After Retry, the model is not shown the answer that was replaced."""
from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.storage import db


def _answer(conversation_id: str, question: str, answer: str, *, retry_of=None, status="completed") -> str:
    tid = turns.create_turn(conversation_id, question, retry_of=retry_of)["turn_id"]
    with db.tx() as c:
        done = 1 if status in ("completed", "failed") else None
        c.execute("UPDATE turns SET status = ?, completed_at = ? WHERE id = ?", (status, done, tid))
        if status == "completed":
            c.execute("INSERT INTO messages (id,turn_id,role,text,created_at) VALUES (?,?,?,?,?)",
                      (f"a-{tid}", tid, "assistant", answer, 0))
    return tid


def _texts(conversation_id: str) -> list[str]:
    return [r["text"] for r in context._history_rows(conversation_id, 20)]


def test_only_the_newest_attempt_is_remembered(conversation):
    first = _answer(conversation, "q", "first try")
    second = _answer(conversation, "q", "second try", retry_of=first)
    _answer(conversation, "q", "third try", retry_of=second)
    assert _texts(conversation) == ["third try", "q"]


def test_a_retry_still_being_written_already_hides_the_old_answer(conversation):
    first = _answer(conversation, "q", "first try")
    _answer(conversation, "q", "", retry_of=first, status="queued")
    assert _texts(conversation) == []


def test_a_retry_that_failed_replaces_nothing(conversation):
    first = _answer(conversation, "q", "first try")
    _answer(conversation, "q", "", retry_of=first, status="failed")
    assert _texts(conversation) == ["first try", "q"]
