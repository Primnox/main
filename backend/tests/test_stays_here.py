"""A chat held with a model on this PC doesn't reach one in the cloud by itself: not when it is read for memory later, not
when a reply is asked for again, not when a goal goes on (2026-12-24)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from primnox2.app import app
from primnox2.chat import tiles, turns
from primnox2.coding import goals
from primnox2.kernel import scheduler
from primnox2.memory import lately
from primnox2.models import gateway, oneshot, routing
from primnox2.storage import db

BOTH = 2                        # what lasts (memory/lasting.py), and what is going on (memory/lately.py)
HERE, CLOUD = SimpleNamespace(is_local=True, base_url="http://127.0.0.1:11434"), SimpleNamespace(is_local=False, base_url="https://api.example.com")


@pytest.fixture
def asked(monkeypatch):
    """Which model was asked, and with what."""
    calls = []
    monkeypatch.setattr(oneshot, "complete_json_for", lambda profile, messages, schema, **kw: (calls.append((profile, messages[-1]["content"])), oneshot.JsonResult({"notes": []}, None, "", 1, 0, None))[1])
    return calls


def active(monkeypatch, provider):
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, "some-model"))


def chat(*said, local, profile=None):
    cid = turns.create_conversation()["id"]
    for text in said:
        tid = turns.create_turn(cid, text)["turn_id"]
        if profile:
            with db.tx() as c:
                c.execute("INSERT INTO jobs (id, turn_id, kind, status, payload, created_at) VALUES (?,?,?,?,?,?)", (f"job_{tid}", tid, "chat.reply", "completed", json.dumps({"model_profile": profile}), 1))
        turns.complete(tid, "I see.", usage={"model": "gemma", "local": local})
    return cid


def test_yesterdays_talk_with_a_local_model_is_not_read_by_todays_cloud_one(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    cid = chat("my dad has his operation tomorrow, i'm so scared", local=True)
    assert lately.read(cid) == 0 and asked == []
    active(monkeypatch, HERE)
    lately.read(cid)
    assert len(asked) == BOTH, "and as soon as there is one on this PC again, it is"


def test_a_talk_that_was_in_the_cloud_anyway_is_read_there(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    lately.read(chat("my dad has his operation tomorrow", local=False))
    assert len(asked) == BOTH


def test_continued_with_a_cloud_model_the_person_has_chosen(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    cid = chat("my dad has his operation tomorrow", local=True)
    turns.complete(turns.create_turn(cid, "what should i take along?")["turn_id"], "A charger.", usage={"model": "big", "local": False})
    lately.read(cid)
    assert len(asked) == BOTH


def test_a_chat_whose_own_local_model_is_still_there_is_read_by_that_one(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    monkeypatch.setattr(routing, "head_candidate_for", lambda profile: SimpleNamespace(provider=HERE, model="gemma") if profile == "Mine" else None)
    lately.read(chat("my dad has his operation tomorrow", local=True, profile="Mine"))
    assert [p for p, _ in asked] == ["Mine"] * BOTH


def test_what_lasts_is_not_looked_for_by_a_cloud_model_either(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    cid = chat("suggest a dinner, i'm vegetarian and i live in lisbon", local=True)
    assert lately.read(cid) == 0 and asked == []
    active(monkeypatch, HERE)
    lately.read(cid)
    assert asked and "vegetarian" in asked[0][1]


def test_its_tile_on_the_desk_isnt_designed_in_the_cloud(monkeypatch, asked):
    active(monkeypatch, CLOUD)
    assert tiles.design(chat("my dad has his operation tomorrow", local=True)) is None and asked == []


@pytest.fixture
def client(monkeypatch):
    """The routes, and what the scheduler was given."""
    from fastapi.testclient import TestClient
    jobs = []
    monkeypatch.setattr(scheduler, "enqueue", lambda turn_id, kind, payload, **kw: jobs.append(payload))
    monkeypatch.setattr("primnox2.app.scheduler.enqueue", lambda turn_id, kind, payload, **kw: jobs.append(payload), raising=False)
    client = TestClient(app)                       # without its start and end, which are the whole app's
    client.jobs = jobs
    return client


@pytest.mark.parametrize("route, body", [("retry", None), ("retry", {"adjust": "shorter"}), ("retry-focused", None), ("branch", {"text": "and what about my mom?"})])
def test_asked_again_it_is_asked_of_the_same_model(client, route, body):
    cid = chat("is this rash bad?", local=True, profile="Mine")
    tid = turns.get_history(cid)[-1]["turn_id"]
    assert client.post(f"/turns/{tid}/{route}", json=body).status_code == 200
    assert client.jobs[-1]["model_profile"] == "Mine"


def test_unless_another_one_is_named(client):
    cid = chat("is this rash bad?", local=True, profile="Mine")
    tid = turns.get_history(cid)[-1]["turn_id"]
    client.post(f"/turns/{tid}/retry", json={"model_profile": "Other"})
    assert client.jobs[-1]["model_profile"] == "Other"
    client.post(f"/turns/{chat('hi', local=False) and turns.get_history(chat('hi', local=False))[-1]['turn_id']}/retry", json={})
    assert client.jobs[-1]["model_profile"] is None, "none was chosen: the active one, as ever"


def test_a_goal_goes_on_with_the_sessions_model(monkeypatch):
    jobs = []
    monkeypatch.setattr(scheduler, "enqueue", lambda turn_id, kind, payload, **kw: jobs.append(payload))
    goals._continue(chat("make the tests pass", local=True, profile="Mine"), "Go on.")
    assert jobs[0]["model_profile"] == "Mine"


def test_words_changed_in_an_edit_are_heard_like_any_others(client, monkeypatch):
    """ "Never mention my dad again", written as an edit, went to the model only."""
    heard = []
    monkeypatch.setattr("primnox2.memory.kept_out.heard", lambda text, before=(): heard.append(text))
    cid = chat("hello", "how are you", local=False)
    first, last = [t["turn_id"] for t in turns.get_history(cid)]
    client.post(f"/turns/{last}/retry", json={"text": "never mention my dad again"})
    client.post(f"/turns/{first}/branch", json={"text": "never mention my boss again"})
    client.post(f"/turns/{first}/retry", json={})
    assert heard == ["never mention my dad again", "never mention my boss again"]
