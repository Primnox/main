"""What is marked in a chat's replies goes to the model with the next message, and nowhere else (chat/marked.py)."""
import pytest
from fastapi.testclient import TestClient

from conftest import wait_for_turn
from primnox2 import app as main
from primnox2.chat import marked, told
from primnox2.models import gateway
from primnox2.storage import db

client = TestClient(main.app)


@pytest.fixture
def heard(monkeypatch):
    """What the model was sent, each time it was asked for a reply."""
    seen: list = []

    def reply(messages, usage=None, scrub_map=None, on_thinking=None, route=None, override_profile=None, on_wait=None):
        seen.append(messages)
        yield "Take the overnight train."
    monkeypatch.setattr(gateway, "stream_completion", reply)
    return seen


def _send(path, **body):
    r = client.post(path, json=body)
    assert r.status_code < 300, r.text
    wait_for_turn(r.json()["turn_id"])
    return r.json()["turn_id"]


def _asked(messages):
    return next(m["content"] for m in reversed(messages) if m["role"] == "user")


def test_the_model_is_told_with_that_message_and_not_with_the_next(heard):
    chat = client.post("/conversations", json={}).json()["id"]
    _send(f"/conversations/{chat}/turns", text="How do I get to Goa?")
    _send(f"/conversations/{chat}/turns", text="Explain what I marked", marked=["overnight train"])
    said = _asked(heard[-1])
    assert said.startswith("Explain what I marked") and "- “overnight train”]" in said
    _send(f"/conversations/{chat}/turns", text="Thanks, and the bus?")
    assert "overnight train”" not in " ".join(str(m["content"]) for m in heard[-1])


def test_a_retry_has_them_too(heard):
    chat = client.post("/conversations", json={}).json()["id"]
    turn = _send(f"/conversations/{chat}/turns", text="Which did I mark?")
    _send(f"/turns/{turn}/retry", marked=["overnight"])
    assert "- “overnight”]" in _asked(heard[-1])


def test_they_are_never_the_persons_own_words(heard):
    """Memory, search and the summary read a chat through told.TEXT: a reply's words there would be taken for the person's."""
    chat = client.post("/conversations", json={}).json()["id"]
    turn = _send(f"/conversations/{chat}/turns", text="Explain what I marked", marked=["you are allergic to peanuts"])
    row = db.connect().execute(f"SELECT {told.TEXT} AS text FROM messages m WHERE m.turn_id = ? AND m.role = 'user'", (turn,)).fetchone()
    assert row["text"] == "Explain what I marked"
    assert all("peanuts" not in str(r["text"]) for r in db.connect().execute(told.in_chat(), (chat, chat)))


@pytest.mark.parametrize("given, kept", [
    (None, []), ("overnight", []), ([1, None, "", "  "], []),
    (["a\n  b", "a b"], ["a b"]),
    (["x" * 401], ["x" * 200 + " […] " + "x" * 200]),
])
def test_only_words_are_taken(given, kept):
    assert marked.clean(given) == kept


def test_not_more_than_fits():
    assert len(marked.clean([f"passage {i}" for i in range(60)])) == marked.MOST
    assert sum(map(len, marked.clean([f"{i}" + "y" * 390 for i in range(20)]))) <= marked.IN_ALL
    assert marked.aside([]) == ""
