"""GET /workspaces for the wall in Notes: how each note begins, in one answer."""
from fastapi.testclient import TestClient

from primnox2 import app as app_module


def _note(client, title, content):
    r = client.post("/workspaces", json={"title": title, "content": content})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_each_note_says_how_it_begins_only_when_it_is_asked_for():
    client = TestClient(app_module.app)
    short, long = _note(client, "Short", "Less water in the monsoon."), _note(client, "Long", "word " * 900)
    _note(client, "Empty", "")
    plain = client.get("/workspaces").json()["workspaces"]
    assert len(plain) >= 3 and all("start" not in d for d in plain)
    got = {d["id"]: d for d in client.get("/workspaces?limit=1000&starts=true").json()["workspaces"]}
    assert got[short]["start"] == "Less water in the monsoon." and got[short]["cut"] is False
    assert len(got[long]["start"]) == 1200 and got[long]["cut"] is True
    assert got[short]["files"] == 1 and got[short]["path"].endswith(".md")


def test_it_begins_as_it_is_now_and_not_as_it_was():
    client = TestClient(app_module.app)
    note = _note(client, "Prices", "Poi 10")
    path = client.get(f"/workspaces/{note}").json()["files"]
    client.post(f"/workspaces/{note}/files", json={"files": {next(iter(path)): "Poi 12"}})
    assert client.get("/workspaces?starts=true").json()["workspaces"][0]["start"] == "Poi 12"


def test_a_limit_that_makes_no_sense_is_brought_into_range():
    client = TestClient(app_module.app)
    _note(client, "One", "a"), _note(client, "Two", "b")
    assert len(client.get("/workspaces?limit=0").json()["workspaces"]) == 1
    assert len(client.get("/workspaces?limit=99999999").json()["workspaces"]) >= 2
