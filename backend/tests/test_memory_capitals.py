"""Names are kept with a capital however they were typed (primnox2/memory/capitals.py)."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.memory import kept_out, service as memory
from primnox2.memory.capitals import with_capitals
from primnox2.storage import db
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "c.db")
    db.init()
    yield
    db.configure(was)


@pytest.mark.parametrize("text, names, kept", [
    ("Girlfriend is riya, whose birthday is 2 january.", ["riya"], "Girlfriend is Riya, whose birthday is 2 january."),
    ("riya's brother lives in new delhi", ["riya", "new delhi"], "Riya's brother lives in New Delhi"),
    ("Riya likes RIYA.", ["riya"], "Riya likes RIYA."),
    ("Works in the folder C:\\users\\bruno and mails bruno@example.com about bruno.md.", ["bruno"], "Works in the folder C:\\users\\bruno and mails bruno@example.com about bruno.md."),
    ("He will go to the mall.", ["will"], "He will go to the mall."),
    ("Has a car.", ["ca"], "Has a car."),
])
def test_only_the_name_and_only_where_it_is_one(text, names, kept):
    assert with_capitals(text, names) == kept


def test_what_the_mirror_put_back_is_kept_like_a_name_and_can_be_forgotten_by_it():
    cid = turns.create_conversation()["id"]
    turn = turns.create_turn(cid, "my girlfriend riya loves sunflowers")["turn_id"]
    ctx = ToolContext(conversation_id=cid, turn_id=turn, names=("riya",))
    builtins._remember({"text": "Girlfriend riya loves sunflowers."}, ctx)
    assert [m["text"] for m in memory.live()] == ["Girlfriend Riya loves sunflowers."]
    turns.complete(turn, "Noted.")
    asks = turns.create_turn(cid, "forget everything about riya")["turn_id"]
    out = builtins._forget_memory({"query": "riya"}, ToolContext(conversation_id=cid, turn_id=asks, names=("riya",)))
    assert out["summary"] == "forgot 1" and kept_out.hides("cnv_another", "Riya called about the flowers.")
