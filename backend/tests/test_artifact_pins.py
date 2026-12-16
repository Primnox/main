"""Pinning an artifact to the sidebar: kept, listed, and gone with the artifact."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.artifacts import service
from primnox2.chat import turns

client = TestClient(app)


@pytest.fixture
def made():
    cid = turns.create_conversation("pins")["id"]
    a = service.create(cid, "Trip budget", "markdown", "# Trip")
    b = service.create(cid, "Other", "markdown", "# Other")
    yield a, b
    turns.delete_conversation(cid)


def test_a_pin_is_kept_and_listed_and_is_not_a_change(made):
    a, b = made
    before = service.get(a["id"])
    r = client.patch(f"/artifacts/{a['id']}", json={"pinned": True})
    assert r.status_code == 200 and r.json()["pinned_at"]
    after = service.get(a["id"])
    assert after["pinned_at"] and after["updated_at"] == before["updated_at"]
    assert after["current_version"] == 1
    ids = [x["id"] for x in client.get("/artifacts?pinned=true").json()["artifacts"]]
    assert a["id"] in ids and b["id"] not in ids
    # Pinned twice keeps its place.
    again = client.patch(f"/artifacts/{a['id']}", json={"pinned": True}).json()["pinned_at"]
    assert again == after["pinned_at"]
    assert client.patch(f"/artifacts/{a['id']}", json={"pinned": False}).json()["pinned_at"] is None
    assert a["id"] not in [x["id"] for x in service.list_artifacts(pinned=True)]


def test_a_name_and_a_pin_together_or_neither(made):
    a, _ = made
    r = client.patch(f"/artifacts/{a['id']}", json={"title": "Goa budget", "pinned": True}).json()
    assert r["title"] == "Goa budget" and r["pinned_at"]
    assert client.patch(f"/artifacts/{a['id']}", json={}).status_code == 400
    assert client.patch("/artifacts/art_none", json={"pinned": True}).status_code == 404


def test_a_deleted_artifact_leaves_no_pin(made):
    a, _ = made
    service.set_pinned(a["id"], True)
    service.delete(a["id"])
    assert a["id"] not in [x["id"] for x in service.list_artifacts(pinned=True)]
    from primnox2.storage import db
    assert db.connect().execute("SELECT COUNT(*) AS n FROM artifact_pins WHERE artifact_id=?",
                                (a["id"],)).fetchone()["n"] == 0
