"""Search, message by message (primnox2/chat/find.py): what the filters from:, in:, has:, before: and after: find."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.chat import find, told, turns
from primnox2.coding import sessions
from primnox2.storage import db

DAY = 86_400_000
T0 = 1_790_000_000_000


@pytest.fixture
def chat(tmp_path):
    """Two chats and a Code session, a day between each message and the next."""
    with db.tx() as c:
        c.execute("DELETE FROM conversations")
    made = {}
    def say(where, *pairs):
        if where not in made:
            (tmp_path / where).mkdir()
            made[where] = sessions.create(str(tmp_path / where))["id"] if where == "shop" else turns.create_conversation(where)["id"]
        for asked, answered in pairs:
            tid = turns.create_turn(made[where], asked)["turn_id"]
            turns.complete(tid, answered)
            n = db.connect().execute("SELECT count(*) FROM turns").fetchone()[0]
            with db.tx() as c:
                c.execute("UPDATE messages SET created_at = ? + (role = 'assistant') WHERE turn_id = ?", (T0 + n * DAY, tid))
            made[f"{where}{n}"] = tid
        return made
    say("Trip", ("Which train goes to Hampi?", "The night train to Hosapete, see https://irctc.co.in"),
        ("Book the train for Friday", "I can't book it, but here is how."))
    say("Garden", ("When do I plant tomatoes?", "In February. A train of thought: start inside."))
    return say("shop", ("Fix the train icon", "Done:\n```css\n.train { color: red }\n```"))


def seen(**k):
    got = find.messages(**k)
    return got["total"], [(r["title"] if r["folder"] is None else "code", r["role"][0]) for r in got["results"]]


def test_every_message_that_has_the_words_newest_first(chat):
    total, found = seen(q="train")
    assert total == 6 and found == [("code", "a"), ("code", "u"), ("Garden", "a"), ("Trip", "u"), ("Trip", "a"), ("Trip", "u")]
    assert seen(q="train", sort="old")[1] == found[::-1]
    assert seen(q="TRAIN hampi") == (1, [("Trip", "u")]) and seen(q='"night train"') == (1, [("Trip", "a")])
    assert seen(q="zeppelin") == (0, [])


def test_the_words_together_come_first_when_the_best_is_asked_for(chat):
    chat_id = turns.create_conversation("Later")["id"]
    turns.complete(turns.create_turn(chat_id, "the icon of a train")["turn_id"], "ok")
    assert [r["text"] for r in find.messages("train icon", sort="new")["results"]] == ["the icon of a train", "Fix the train icon"]
    assert [r["text"] for r in find.messages("train icon", sort="best")["results"]] == ["Fix the train icon", "the icon of a train"]


def test_who_where_and_with_what(chat):
    assert seen(q="train", who="me")[0] == 3 and seen(q="train", who="primnox")[0] == 3
    assert seen(q="train", kinds=["code"]) == (2, [("code", "a"), ("code", "u")]) and seen(q="train", kinds=["chats"])[0] == 4
    assert seen(q="train", places=[chat["Garden"]]) == (1, [("Garden", "a")])
    assert seen(q="train", places=[chat["Garden"]], kinds=["code"])[0] == 3, "either place"
    assert seen(q="train", places=["conv_gone"]) == (0, [])
    assert seen(has=["link"]) == (1, [("Trip", "a")]) and seen(has=["code"]) == (1, [("code", "a")])
    assert seen(has=["link", "code"])[0] == 0, "all of them"


def test_filters_need_no_words_and_days_have_edges(chat):
    assert seen(who="me")[0] == 4 and seen()[0] == 8
    assert seen(after=T0 + 3 * DAY)[0] == 4 and seen(before=T0 + 2 * DAY)[0] == 2
    assert seen(after=T0 + 2 * DAY, before=T0 + 3 * DAY) == (2, [("Trip", "a"), ("Trip", "u")])


def test_pinned_and_archived(chat):
    turns.set_pinned(chat["Garden"], True), turns.archive_conversation(chat["Trip"], True)
    assert seen(q="train", pinned=True) == (1, [("Garden", "a")])
    assert [r["archived"] for r in find.messages("hampi")["results"]] == [True]


def test_a_page_at_a_time(chat):
    whole = [r["turn_id"] + r["role"] for r in find.messages("train")["results"]]
    first, rest = find.messages("train", limit=4), find.messages("train", limit=4, offset=4)
    assert (first["total"], len(first["results"]), len(rest["results"])) == (6, 4, 2)
    assert [r["turn_id"] + r["role"] for r in first["results"] + rest["results"]] == whole


def test_a_question_asked_again_stands_once(chat):
    again = turns.create_turn(chat["Garden"], "When do I plant tomatoes?", retry_of=chat["Garden3"])["turn_id"]
    turns.complete(again, "In March.")
    assert seen(q="tomatoes")[0] == 1 and seen(q="February")[0] == 0 and find.messages("tomatoes")["results"][0]["turn_id"] == again


def test_a_file_that_came_with_it(chat):
    from primnox2.assets import service as assets
    a = assets.ingest_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 40, "beach-map.png")
    with db.tx() as c:
        c.execute("INSERT INTO turn_assets (turn_id, asset_id) VALUES (?, ?)", (chat["Trip1"], a["id"]))
    assert seen(has=["file"]) == (1, [("Trip", "u")]) == seen(has=["image"]) == seen(q="beach-map") == seen(q="hampi beach", has=["image"])
    assert [f["name"] for f in find.messages(has=["file"])["results"][0]["files"]] == ["beach-map.png"]


def test_what_was_said_on_a_card_or_in_a_note_is_said(chat):
    told.noted(chat["Garden3"], "only the cherry ones")
    [hit] = find.messages("cherry")["results"]
    assert hit["turn_id"] == chat["Garden3"] and hit["role"] == "user" and "only the cherry ones" in hit["text"]


def test_a_cards_own_markup_is_no_match(chat):
    card = "```card\n" + json.dumps({"type": "list", "title": "Packing", "items": [{"text": "Socks"}]}) + "\n```"
    turns.complete(turns.create_turn(chat["Trip"], "what do I pack")["turn_id"], card)
    assert seen(q="socks")[0] == 1
    from primnox2.context.cards import in_words
    if in_words(card) != card:
        assert seen(q="items")[0] == 0


def test_the_piece_shown_is_round_the_words(chat):
    long = "Start here. " + "filler " * 200 + "the needle is here " + "filler " * 200
    turns.complete(turns.create_turn(chat["Garden"], long)["turn_id"], "ok")
    text = find.messages("needle")["results"][0]["text"]
    assert "the needle is here" in text and text.startswith("…") and text.endswith("…") and len(text) < 300
    assert find.messages("start here")["results"][0]["text"].startswith("Start here.")


def test_incognito_is_never_found(chat):
    secret = turns.create_conversation("x", incognito=True)["id"]
    turns.create_turn(secret, "a private zeppelin")
    assert seen(q="zeppelin")[0] == 0


def test_over_http(chat):
    c = TestClient(app)
    got = c.get("/search/messages", params={"q": "train", "who": "me", "kind": ["chats"], "has": [], "sort": "old"}).json()
    assert got["total"] == 2 and got["results"][0]["text"] == "Which train goes to Hampi?"
    assert c.get("/search/messages", params={"has": ["nonsense"], "place": ["'; DROP TABLE turns"]}).json()["total"] == 0
