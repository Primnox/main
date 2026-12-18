"""A chat's desk tile is designed by the model (chat/tiles.py).

Asked in the same call that names the chat, so it costs nothing extra; asked
on its own for a chat from before tiles (POST /conversations/{id}/tile). Data
only and read again before it is kept: a headline, a colour and a drawing off
fixed lists, a short figure. Never for an incognito chat, never raising.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from conftest import run_turn, wait_for_turn

from primnox2.app import app
from primnox2.chat import tiles, titles, turns
from primnox2.kernel.events import bus

import pytest

TILE = {"headline": "Paris on a budget", "colour": "amber", "drawing": "hills", "big": "₹80,000", "line": "Four days in May"}


@pytest.fixture(autouse=True)
def tiles_on(monkeypatch):
    """Smart titles, which tiles follow, are on in the app and off in the suite (conftest.py)."""
    monkeypatch.setattr(tiles, "wanted", lambda: True)


def row_of(cid: str) -> dict:
    return next(c for c in turns.list_conversations(limit=500) if c["id"] == cid)


def answer(data, seen=None):
    def call(messages, schema, **kw):
        if seen is not None:
            seen.append((messages, schema, kw))
        return SimpleNamespace(data=data)
    return call


def first_turn(scripted, text="plan me a cheap trip to paris for four days in may " * 2):
    cid = turns.create_conversation()["id"]
    scripted("Here is a plan that keeps it under ₹80,000.")
    assert wait_for_turn(run_turn(cid, text)) == "completed"
    return cid


def test_a_tile_is_read_off_fixed_lists_and_cut_short():
    assert tiles.clean(TILE) == TILE
    # Words a model reaches for become the tile's five colours; anything else is left to the desk.
    assert tiles.clean({"headline": "Hi", "colour": "orange"})["colour"] == "amber"
    odd = tiles.clean({"headline": "Hi", "colour": "#ff00ff", "drawing": "<svg onload=x>"})
    assert "colour" not in odd and "drawing" not in odd
    long = tiles.clean({"headline": "a very long headline that keeps going far past what a tile can hold", "big": "this is a sentence not a figure"})
    assert len(long["headline"]) <= tiles.HEADLINE_MAX and long["headline"].endswith("…")
    assert "big" not in long
    assert tiles.clean({"headline": " "}) is None
    assert tiles.clean("Paris") is None
    assert tiles.clean({"headline": "Same", "big": "same"}) == {"headline": "Same"}
    # A picture of the topic is the model's to pick.
    assert tiles.clean({"headline": "Paris", "drawing": "travel"})["drawing"] == "travel"
    assert tiles.clean({"headline": "Paris", "drawing": "eiffel tower"}).get("drawing") is None


def test_the_model_is_asked_to_picture_the_topic():
    for name in tiles.MOTIFS:
        assert name in tiles.PROMPT
    assert "topic" in tiles.PROMPT and "not look alike" in tiles.PROMPT


def test_the_naming_call_also_designs_the_tile(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    assert row_of(cid)["tile"] is None
    asked = []
    assert titles.name_conversation(cid, "q", "r", call=answer({"title": "Paris trip plan", "tile": TILE}, asked)) == "Paris trip plan"
    # One call asked for both.
    (messages, schema, kw), = asked
    assert set(schema["required"]) == {"title", "tile"}
    assert "tile" in messages[0]["content"] and "headline" in messages[0]["content"]
    assert row_of(cid)["tile"] == TILE
    assert row_of(cid)["title"] == "Paris trip plan"


def test_a_chat_the_person_named_still_gets_a_tile(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    turns.rename_conversation(cid, "May")
    seen = []
    sid = bus.subscribe(lambda e: seen.append(e) if e.get("kind") == "conversation.titled" else None)
    try:
        asked = []
        assert titles.name_conversation(cid, "q", "r", call=answer({"tile": TILE}, asked)) is None
    finally:
        bus.unsubscribe(sid)
    assert asked[0][1]["required"] == ["tile"]           # no name asked for
    assert row_of(cid)["title"] == "May"
    assert row_of(cid)["tile"] == TILE
    assert [e["payload"] for e in seen] == [{"tile": True}]


def test_a_tile_is_designed_once(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    assert tiles.design(cid, call=answer({"tile": TILE})) == TILE
    asked = []
    assert tiles.design(cid, call=answer({"tile": {"headline": "Other"}}, asked)) == TILE
    assert asked == []


def test_no_tile_for_a_chat_never_answered_or_an_unreadable_one(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    empty = turns.create_conversation()["id"]
    assert tiles.design(empty, call=answer({"tile": TILE})) is None
    cid = first_turn(scripted)
    assert tiles.design(cid, call=answer({"tile": "a nice blue one"})) is None

    def broken(*a, **k):
        raise TimeoutError("model is down")
    assert tiles.design(cid, call=broken) is None
    assert row_of(cid)["tile"] is None


def test_an_incognito_chat_keeps_no_tile(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = turns.create_conversation(incognito=True)["id"]
    scripted("Sure.")
    assert wait_for_turn(run_turn(cid, "plan a surprise party for my partner")) == "completed"
    assert tiles.design(cid, call=answer({"tile": TILE})) is None
    assert tiles.put(cid, TILE) is False


def test_a_deleted_chat_takes_its_tile_with_it(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    assert tiles.put(cid, TILE)
    turns.delete_conversation(cid)
    assert tiles.get(cid) is None


def test_a_stored_tile_is_checked_again_when_read(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    from primnox2.storage import db
    with db.tx() as c:
        c.execute("INSERT INTO conversation_tiles (conversation_id, tile, made_at) VALUES (?, ?, 0)",
                  (cid, json.dumps({"headline": "Ok", "drawing": "javascript:alert(1)", "colour": "teal"})))
    assert row_of(cid)["tile"] == {"headline": "Ok", "colour": "teal"}


def test_the_desk_asks_for_a_tile_by_route(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    monkeypatch.setattr("primnox2.models.oneshot.complete_json_any", answer({"tile": TILE}))
    with TestClient(app) as client:
        got = client.post(f"/conversations/{cid}/tile")
        assert got.status_code == 200
        assert got.json() == {"id": cid, "tile": TILE}
        listed = client.get("/conversations").json()
    rows = listed if isinstance(listed, list) else listed.get("conversations", [])
    assert next(c for c in rows if c["id"] == cid)["tile"] == TILE


def test_with_smart_titles_off_no_tile_is_asked_for(scripted, monkeypatch):
    monkeypatch.setattr(titles, "schedule", lambda *a, **k: False)
    cid = first_turn(scripted)
    monkeypatch.setattr(tiles, "wanted", lambda: False)
    asked = []
    monkeypatch.setattr("primnox2.models.oneshot.complete_json_any", answer({"tile": TILE}, asked))
    with TestClient(app) as client:
        assert client.post(f"/conversations/{cid}/tile").json() == {"id": cid, "tile": None}
    assert asked == []
