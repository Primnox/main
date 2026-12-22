"""The lesson canvas's own data: trying your own value, and sticky notes.

Trying a value runs it through the lesson's engine and appends the new steps
as beats; the beats before must come back unchanged, narration and all.
"""
from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.study import lessons, routes


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


def quick(client, topic):
    return client.post("/lessons", json={"topic": topic, "quick": True}).json()


# ── trying your own value ────────────────────────────────────────────────────
def test_each_lesson_says_what_its_own_value_box_is_called(client):
    assert quick(client, "AVL rotations")["try_value"] == "Insert"
    assert quick(client, "Binary search")["try_value"] == "Find"
    assert quick(client, "Stacks")["try_value"] == "Push"
    assert quick(client, "Queues")["try_value"] == "Enqueue"
    assert quick(client, "Merge sort")["try_value"] is None


def test_inserting_a_key_appends_the_engines_steps_and_keeps_the_earlier_beats(client):
    lesson = quick(client, "AVL rotations")
    before = lesson["lesson"]["beats"]
    r = client.post(f"/lessons/{lesson['id']}/insert", json={"value": "25"})
    assert r.status_code == 200, r.text
    after = r.json()
    beats = after["lesson"]["beats"]
    assert [b["beat"] for b in beats[: len(before)]] == [b["beat"] for b in before]
    assert len(beats) > len(before)
    assert beats[len(before)]["beat"]["say"].startswith("Insert 25.")
    assert after["current_step"] == len(before)
    assert after["lesson"]["engine"]["ops"][-1] == {"op": "insert", "args": {"key": 25}}


def test_a_value_the_engine_refuses_comes_back_as_its_message(client):
    lesson = quick(client, "AVL rotations")
    r = client.post(f"/lessons/{lesson['id']}/insert", json={"value": 30})
    assert r.status_code == 400 and "30" in r.json()["detail"]
    r = client.post(f"/lessons/{lesson['id']}/insert", json={"value": "twelve"})
    assert r.status_code == 400 and "whole number" in r.json()["detail"]


def test_finding_a_new_target_searches_the_same_list_again(client):
    lesson = quick(client, "Binary search")
    after = client.post(f"/lessons/{lesson['id']}/insert", json={"value": 56}).json()
    new = after["lesson"]["beats"][len(lesson["lesson"]["beats"]):]
    assert new and new[0]["beat"]["say"].startswith("Look for 56")


def test_pushing_onto_a_stack_lesson(client):
    lesson = quick(client, "Stacks")
    after = client.post(f"/lessons/{lesson['id']}/insert", json={"value": "d"}).json()
    assert after["lesson"]["engine"]["ops"][-1] == {"op": "push", "args": {"value": "d"}}


def test_a_lesson_without_a_value_box_refuses(client):
    lesson = quick(client, "Merge sort")
    r = client.post(f"/lessons/{lesson['id']}/insert", json={"value": 4})
    assert r.status_code == 400 and "doesn't take a value" in r.json()["detail"]


# ── notes ────────────────────────────────────────────────────────────────────
def test_a_note_is_saved_moved_reworded_and_deleted(client):
    lesson = quick(client, "AVL rotations")
    made = client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [
        {"id": "co_1", "kind": "note", "x": 1206, "y": 92, "w": 150, "h": 110,
         "data": {"text": "Rotation changes who's on top"}}]}).json()
    assert made["objects"] == [{"id": "co_1", "kind": "note", "x": 1206.0, "y": 92.0, "w": 150.0, "h": 110.0,
                                "data": {"text": "Rotation changes who's on top"}, "created_by": "user"}]
    moved = client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [
        {"id": "co_1", "kind": "note", "x": 900, "y": 40, "w": 150, "h": 110, "data": {"text": "never the order"}}]}).json()
    assert (moved["objects"][0]["x"], moved["objects"][0]["data"]["text"]) == (900.0, "never the order")
    assert client.delete(f"/lessons/{lesson['id']}/objects/co_1").json() == {"deleted": True}
    assert client.get(f"/lessons/{lesson['id']}").json()["objects"] == []


def test_a_note_belongs_to_one_lesson(client):
    # Its id is the window's to choose. One already used elsewhere came back as a raw database error.
    note = {"id": "co_theirs", "kind": "note", "x": 0, "y": 0, "w": 150, "h": 110, "data": {"text": "mine"}}
    one, two = (client.post("/lessons", json={"topic": "bfs", "quick": True}).json()["id"] for _ in range(2))
    assert client.post(f"/lessons/{one}/objects", json={"objects": [note]}).status_code == 200
    refused = client.post(f"/lessons/{two}/objects", json={"objects": [{**note, "data": {"text": "changed"}}]})
    assert refused.status_code == 400 and refused.json()["detail"].startswith("That note is on another lesson")
    assert client.get(f"/lessons/{one}").json()["objects"][0]["data"]["text"] == "mine"


def test_only_notes_can_be_saved(client):
    lesson = quick(client, "AVL rotations")
    r = client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [{"kind": "engine", "x": 0, "y": 0}]})
    assert r.status_code == 400


def test_a_long_note_is_cut_to_the_limit(client):
    lesson = quick(client, "AVL rotations")
    out = client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [
        {"kind": "note", "x": 0, "y": 0, "data": {"text": "x" * 2000}}]}).json()
    assert len(out["objects"][0]["data"]["text"]) == lessons.NOTE_MAX_CHARS


def test_a_note_keeps_what_it_is_joined_to(client):
    lesson = quick(client, "AVL rotations")
    note = {"id": "co_links", "kind": "note", "x": 0, "y": 0,
            "data": {"text": "the root", "links": ["n30", "n30", 7, ""]}}
    client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [note]})
    [kept] = client.get(f"/lessons/{lesson['id']}").json()["objects"]
    assert kept["data"] == {"text": "the root", "links": ["n30"]}


def test_a_save_that_lands_after_the_delete_does_not_bring_the_note_back(client):
    lesson = quick(client, "AVL rotations")
    note = {"id": "co_gone", "kind": "note", "x": 0, "y": 0, "data": {"text": "hi"}}
    client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [note]})
    client.delete(f"/lessons/{lesson['id']}/objects/co_gone")
    assert client.post(f"/lessons/{lesson['id']}/objects", json={"objects": [note]}).json()["objects"] == []


def test_a_lesson_that_quotes_its_material_still_takes_a_value(client):
    """Its pages were not there when the new steps were checked, so every value
    was refused, and the pages would have been lost from the lesson."""
    made = quick(client, "AVL rotations")
    text = "An AVL tree rebalances itself with rotations after every insert."
    lesson = made["lesson"]
    lesson["material"] = [{"asset_id": "as_1", "page": 2, "text": text, "name": "Book.pdf", "unit": "page"}]
    lesson["beats"][0]["beat"]["sources"] = [{"asset_id": "as_1", "page": 2, "quote": text}]
    lessons._update(made["id"], lesson_json=json.dumps(lesson))
    r = client.post(f"/lessons/{made['id']}/insert", json={"value": 25})
    assert r.status_code == 200, r.text
    after = r.json()["lesson"]
    assert after["material"] == lesson["material"]
    assert after["beats"][0]["beat"]["sources"] == lesson["beats"][0]["beat"]["sources"]
