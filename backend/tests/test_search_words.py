"""The search box: every word, in any order; a quoted phrase exactly; files by what is in them."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.assets import service as assets, versions
from primnox2.chat import turns, words
from primnox2.workspaces import service as workspaces

from conftest import wait_until


def chat(title: str, *said: str) -> str:
    cid = turns.create_conversation(title)["id"]
    for text in said:
        turns.complete(turns.create_turn(cid, "go on")["turn_id"], text)
    return cid


def found(q: str) -> list[str]:
    return [h["id"] for h in turns.search_conversations(q, limit=50)]


@pytest.mark.parametrize("typed,looked_for", [
    ("Zebra  invoice", ["zebra", "invoice"]), ('"zebra invoice" paid', ["zebra invoice", "paid"]),
    ("“zebra invoice”", ["zebra invoice"]), ('"zebra inv', ["zebra", "inv"]), ("a a", ["a"]), ('  "" ', []), ("", [])])
def test_what_is_looked_for(typed, looked_for):
    assert words.terms(typed) == looked_for


def test_every_word_in_any_order_and_across_messages_the_exact_line_first():
    apart = chat("Quagga one", "the quillwort arrived", "and here is the quagga's bill")
    together = chat("Plain title", "see the quagga quillwort list")
    newer = chat("Quillwort only", "nothing else")
    assert found("quillwort quagga") == [together, apart]       # neither has the line as typed: newest first
    turns.create_turn(apart, "later")
    assert found("quagga quillwort") == [together, apart]       # as typed comes first, though `apart` is newer now
    assert found('"quagga quillwort"') == [together]
    assert newer not in found("quagga quillwort") and found("quagga nowhere-at-all") == []


def test_a_piece_of_a_word_and_the_signs_sql_uses_are_plain_text():
    cid = chat("Signs", "costs 100%_sure\\now, unhyphenatedly")
    assert found("hyphenated") == [cid] and found("100%_sure\\now") == [cid]
    assert found("100x_sure") == [] and found('100" sure') == [cid]


def test_capitals_outside_english_and_a_phrase_broken_over_a_line():
    cid = chat("Letters", "Ölfilter für МОСКВА")
    broken = chat("From a PDF", "the brindled\r\ngnu walks")
    assert found("ölfilter") == found("Ölfilter") == found("москва") == [cid]
    assert found('"brindled gnu"') == [broken]


def test_the_piece_shown_is_around_the_words():
    chat("Snip", "x " * 200 + "the okapi ledger is here " + "y " * 200)
    piece = turns.search_conversations("ledger okapi")[0]["snippet"]
    assert "okapi ledger" in piece and len(piece) < 200


def test_documents_and_files_too():
    workspaces.create("markdown", "Tapir plan", {"a.md": "Feeding at noon"})
    assert [d["title"] for d in workspaces.search("noon tapir")] == ["Tapir plan"]
    first = assets.ingest_bytes(b"numbat census: forty two animals", "report.txt")["id"]
    wait_until(lambda: assets.get(first)["status"] == "ready", what="file read")
    assert [(f["name"], "numbat census" in f["snippet"]) for f in assets.find("forty numbat")] == [("report.txt", True)]
    assert [f["name"] for f in assets.find("report numbat")] == ["report.txt"]
    # Changed: found once, as it is now.
    second = assets.ingest_bytes(b"numbat census: forty three animals", "report.txt")["id"]
    versions.supersede(first, second)
    wait_until(lambda: assets.get(second)["status"] == "ready", what="file read")
    assert [f["id"] for f in assets.find("numbat")] == [second]
    with TestClient(app) as c:
        body = c.get("/search", params={"q": "numbat forty"}).json()
    assert [f["id"] for f in body["files"]] == [second] and set(body) == {"conversations", "documents", "files", "events", "todos"}
