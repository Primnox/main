"""The Library's artifacts: folders, filing, and links to memories.

An artifact is a workspace or a Study lesson; these tests make both for real
and go through the HTTP routes the Library uses, so what is checked is what the
screen gets. The database is the session's scratch one, shared with other
tests, so each test clears the artifact tables first and uses its own memories.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.artifacts import routes as artifact_routes
from primnox2.artifacts import service
from primnox2.memory import service as memory
from primnox2.storage import db
from primnox2.study import lessons
from primnox2.study import routes as study_routes
from primnox2.workspaces import service as workspaces


@pytest.fixture
def client():
    with db.tx() as c:
        for table in ("artifact_memory_links", "artifact_filing", "artifact_folders"):
            c.execute(f"DELETE FROM {table}")
    app = FastAPI()
    app.include_router(study_routes.router)
    app.include_router(artifact_routes.router)
    return TestClient(app)


def make_workspace(title="Tip calculator", kind="html"):
    return workspaces.create(kind, title, {"index.html": "<p>hi</p>"})["workspace_id"]


def make_lesson(topic="Stack vs queue"):
    return lessons.create(topic, quick=True, background=False)["id"]


def make_memory():
    text = f"Prefers worked examples over theory ({uuid.uuid4().hex[:8]})"
    return memory.remember(text)["id"], text


def folder(client, name, parent=None):
    r = client.post("/artifact-folders", json={"name": name, "parent_id": parent})
    assert r.status_code == 200, r.text
    return r.json()


def listing(client, **params):
    return client.get("/artifacts", params=params).json()


def by_id(client, artifact_id):
    return next(a for a in listing(client)["artifacts"] if a["id"] == artifact_id)


# ── folders ─────────────────────────────────────────────────────────────────
def test_folders_nest_and_a_name_can_only_be_used_once_beside_its_siblings(client):
    school = folder(client, "School")
    folder(client, "Maths", school["id"])
    assert client.post("/artifact-folders", json={"name": "school"}).status_code == 400
    assert client.post("/artifact-folders", json={"name": " maths ", "parent_id": school["id"]}).status_code == 400
    folder(client, "Maths")                                  # the same name elsewhere is fine
    assert client.post("/artifact-folders", json={"name": "  "}).status_code == 400
    assert client.post("/artifact-folders", json={"name": "x" * 100}).status_code == 400
    assert client.post("/artifact-folders", json={"name": "x" * 500}).status_code == 422, "past the request's own limit"
    assert client.post("/artifact-folders", json={"name": "Lost", "parent_id": "af_nope"}).status_code == 404
    assert [f["name"] for f in client.get("/artifact-folders").json()["folders"]] == ["Maths", "Maths", "School"]


def test_folders_stop_at_four_levels(client):
    parent = None
    for n in range(4):
        parent = folder(client, f"Level {n}", parent)["id"]
    r = client.post("/artifact-folders", json={"name": "Too deep", "parent_id": parent})
    assert r.status_code == 400 and "4 levels" in r.json()["detail"]


def test_a_folder_is_renamed_and_moved_but_never_into_itself(client):
    a, b = folder(client, "A"), folder(client, "B")
    inner = folder(client, "Inner", a["id"])
    assert client.patch(f"/artifact-folders/{inner['id']}", json={"name": "Renamed"}).json()["name"] == "Renamed"
    moved = client.patch(f"/artifact-folders/{inner['id']}", json={"parent_id": b["id"]}).json()
    assert moved["parent_id"] == b["id"] and moved["name"] == "Renamed"
    top = client.patch(f"/artifact-folders/{inner['id']}", json={"parent_id": None}).json()
    assert top["parent_id"] is None
    assert client.patch(f"/artifact-folders/{a['id']}", json={"parent_id": a["id"]}).status_code == 400
    child = folder(client, "Child", a["id"])
    r = client.patch(f"/artifact-folders/{a['id']}", json={"parent_id": child["id"]})
    assert r.status_code == 400 and "inside itself" in r.json()["detail"]
    assert client.patch("/artifact-folders/af_nope", json={"name": "x"}).status_code == 404


def test_deleting_a_folder_keeps_its_artifacts_and_subfolders(client):
    outer = folder(client, "Outer")
    inner = folder(client, "Inner", outer["id"])
    ws = make_workspace()
    client.post(f"/artifacts/{ws}/folder", json={"folder_id": outer["id"]})
    assert client.delete(f"/artifact-folders/{outer['id']}").json()["unfiled"] == 1
    kept = {f["id"]: f for f in client.get("/artifact-folders").json()["folders"]}
    assert outer["id"] not in kept and kept[inner["id"]]["parent_id"] is None
    assert client.get(f"/artifacts/{ws}").json()["folder_id"] is None
    assert client.delete(f"/artifact-folders/{outer['id']}").status_code == 404


def test_a_subfolder_moved_up_beside_a_folder_of_the_same_name_keeps_both(client):
    folder(client, "Notes")
    outer = folder(client, "Outer")
    folder(client, "Notes", outer["id"])
    client.delete(f"/artifact-folders/{outer['id']}")
    names = sorted(f["name"] for f in client.get("/artifact-folders").json()["folders"])
    assert names == ["Notes", "Notes (moved)"]


# ── the list ────────────────────────────────────────────────────────────────
def test_the_list_holds_workspaces_and_lessons_together_newest_first(client):
    ws, ls = make_workspace("Budget page"), make_lesson()
    assert by_id(client, ws)["kind"] == "html" and by_id(client, ws)["title"] == "Budget page"
    assert by_id(client, ls)["kind"] == "lesson" and by_id(client, ls)["status"]
    ids = [a["id"] for a in listing(client)["artifacts"]]
    assert ids.index(ls) < ids.index(ws), "the lesson was made last"


def test_the_list_is_filtered_by_kind_folder_and_words_in_the_title(client):
    ws, ls = make_workspace("Quarterly budget"), make_lesson()
    maths = folder(client, "Maths")
    client.post(f"/artifacts/{ls}/folder", json={"folder_id": maths["id"]})
    assert {a["kind"] for a in listing(client, kind="lesson")["artifacts"]} == {"lesson"}
    assert [a["id"] for a in listing(client, folder=maths["id"])["artifacts"]] == [ls]
    unfiled = {a["id"] for a in listing(client, folder="none")["artifacts"]}
    assert ws in unfiled and ls not in unfiled
    assert [a["id"] for a in listing(client, q="QUARTERLY")["artifacts"]] == [ws]
    assert client.get("/artifacts", params={"folder": "af_nope"}).status_code == 404


def test_a_folder_counts_only_artifacts_that_still_exist(client):
    box = folder(client, "Box")
    ws, ls = make_workspace(), make_lesson()
    for a in (ws, ls):
        client.post(f"/artifacts/{a}/folder", json={"folder_id": box["id"]})

    def count():
        return next(f for f in listing(client)["folders"] if f["id"] == box["id"])["count"]

    assert count() == 2
    with db.tx() as c:
        c.execute("UPDATE study_lessons SET deleted_at=1 WHERE id=?", (ls,))
    assert count() == 1
    assert client.get(f"/artifacts/{ls}").status_code == 404


def test_filing_moves_an_artifact_between_folders_and_out_again(client):
    a, b = folder(client, "A"), folder(client, "B")
    ws = make_workspace()
    client.post(f"/artifacts/{ws}/folder", json={"folder_id": a["id"]})
    client.post(f"/artifacts/{ws}/folder", json={"folder_id": b["id"]})
    assert client.get(f"/artifacts/{ws}").json()["folder_id"] == b["id"]
    assert listing(client, folder=a["id"])["artifacts"] == []
    client.post(f"/artifacts/{ws}/folder", json={"folder_id": None})
    assert client.get(f"/artifacts/{ws}").json()["folder_id"] is None
    assert client.post(f"/artifacts/{ws}/folder", json={"folder_id": "af_nope"}).status_code == 404
    assert client.post("/artifacts/ws_nope/folder", json={"folder_id": a["id"]}).status_code == 404
    assert client.post("/artifacts/nonsense/folder", json={"folder_id": a["id"]}).status_code == 404


# ── links to memories ───────────────────────────────────────────────────────
def test_an_artifact_is_linked_to_a_memory_and_back(client):
    ls = make_lesson()
    mid, text = make_memory()
    assert client.post(f"/artifacts/{ls}/memories", json={"memory_id": mid}).status_code == 200
    client.post(f"/artifacts/{ls}/memories", json={"memory_id": mid})        # again: still one link
    got = client.get(f"/artifacts/{ls}").json()
    assert [m["id"] for m in got["memories"]] == [mid] and got["memories"][0]["text"] == text
    assert got["memory_count"] == 1
    back = client.get(f"/memories/{mid}/artifacts").json()["artifacts"]
    assert [a["id"] for a in back] == [ls] and back[0]["kind"] == "lesson"
    assert client.delete(f"/artifacts/{ls}/memories/{mid}").json() == {"removed": 1}
    assert client.get(f"/artifacts/{ls}/memories").json() == {"memories": []}


def test_links_refuse_what_does_not_exist_and_a_forgotten_memory_drops_out(client):
    ws = make_workspace()
    mid, _ = make_memory()
    assert client.post("/artifacts/ws_nope/memories", json={"memory_id": mid}).status_code == 404
    assert client.post(f"/artifacts/{ws}/memories", json={"memory_id": "mem_nope"}).status_code == 404
    client.post(f"/artifacts/{ws}/memories", json={"memory_id": mid})
    assert by_id(client, ws)["memory_count"] == 1
    assert memory.forget(mid)
    assert client.get(f"/artifacts/{ws}/memories").json() == {"memories": []}
    assert by_id(client, ws)["memory_count"] == 0
    assert client.get(f"/memories/{mid}/artifacts").status_code == 404


def test_a_prediction_links_the_memory_it_filed_to_its_lesson(client):
    ls = make_lesson("Stack vs queue")
    detail = client.get(f"/lessons/{ls}").json()
    step = next(b["index"] for b in detail["lesson"]["beats"] if b["beat"]["predict"])
    choice = detail["lesson"]["beats"][step]["beat"]["predict"]["answer"]
    made = client.post(f"/lessons/{ls}/predict", json={"step": step, "choice": choice}).json()
    assert made["memory_entry_id"]
    linked = client.get(f"/artifacts/{ls}/memories").json()["memories"]
    assert [m["id"] for m in linked] == [made["memory_entry_id"]] and linked[0]["source"] == "lesson"


def test_the_kind_of_an_id_is_decided_by_what_it_names_not_how_it_looks(client):
    assert service.kind_of(make_workspace(kind="markdown")) == "markdown"
    assert service.kind_of(make_lesson()) == "lesson"
    assert service.kind_of("ws_missing") is None and service.kind_of("ls_missing") is None
    assert service.kind_of("conv_123") is None and service.kind_of(None) is None
