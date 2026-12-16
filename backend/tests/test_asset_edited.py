"""A file changed by hand in the viewer: kept as a new version, and the one Primnox works from."""
from __future__ import annotations

import io
import time

import pytest
from conftest import run_turn, wait_for_turn, wait_until
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.assets import service as assets
from primnox2.assets import versions
from primnox2.context import service as context
from primnox2.sandbox import manager


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1:4109") as c:
        yield c


def book(price: int) -> bytes:
    import openpyxl
    w = openpyxl.Workbook()
    w.active.append(["Rope", price, time.time()])
    buf = io.BytesIO()
    w.save(buf)
    return buf.getvalue()


def ready(aid: str) -> str:
    wait_until(lambda: assets.get(aid)["status"] != "ingesting", what="file read")
    return aid


def in_chat(conversation, scripted, price=1200) -> str:
    scripted("Here it is.")
    aid = ready(assets.ingest_bytes(book(price), "costs.xlsx")["id"])
    wait_for_turn(run_turn(conversation, "look", asset_ids=(aid,)))
    return aid


def save(client, aid: str, data: bytes, name="costs.xlsx"):
    return client.post(f"/assets/{aid}/edited", files={"file": (name, data)})


def test_a_change_is_a_new_version_and_the_old_one_is_kept(client):
    first = assets.ingest_bytes(book(1), "costs.xlsx")["id"]
    changed = book(2)
    made = save(client, first, changed).json()
    assert made["version"] == 2 and made["name"] == "costs.xlsx"
    history = client.get(f"/assets/{first}/versions").json()
    assert [v["summary"] for v in history["versions"]] == ["created", versions.EDITED]
    assert history["head"] == made["asset_id"]
    # Exactly the version asked for, unless the newest is asked for.
    assert client.get(f"/assets/{first}/download").content != changed
    assert client.get(f"/assets/{first}/download?latest=1").content == changed
    listed = [a["id"] for a in client.get("/assets").json()["assets"]]
    assert made["asset_id"] in listed and first not in listed


def test_saving_over_a_newer_version_is_refused(client):
    first = assets.ingest_bytes(book(3), "costs.xlsx")["id"]
    assert save(client, first, book(4)).status_code == 200
    again = save(client, first, book(5))
    assert again.status_code == 409 and "changed while you were editing" in again.json()["detail"]


def test_only_documents_and_only_whole_ones(client):
    pdf = assets.ingest_bytes(b"%%PDF %f" % time.time(), "a.pdf")["id"]
    assert save(client, pdf, b"x").status_code == 400
    sheet = assets.ingest_bytes(book(6), "costs.xlsx")["id"]
    assert save(client, sheet, b"half a file").status_code == 400
    assert save(client, "asset_nowhere", b"PK").status_code == 404
    assert versions.versions(sheet) == []


def test_the_next_message_says_what_the_person_changed(client, conversation, scripted):
    first = in_chat(conversation, scripted)
    before = context._files_block(conversation, set())
    assert "costs.xlsx" in before and "by hand" not in before
    made = save(client, first, book(7777)).json()["asset_id"]
    ready(made)
    said = " ".join(m["content"] for m in context.build(conversation, "make it cheaper").messages)
    assert "changed costs.xlsx by hand" in said and "7777" in said


def test_a_chat_without_documents_says_nothing_about_them(conversation):
    assert context._files_block(conversation, set()) == ""


def test_code_opens_the_persons_version_and_its_change_is_the_next_one(client, conversation, scripted, sandbox_ready):
    first = in_chat(conversation, scripted)
    made = save(client, first, book(5000)).json()["asset_id"]
    turn = run_turn(conversation, "double it")
    wait_for_turn(turn)
    result = manager.execute(
        code="import openpyxl\nw = openpyxl.load_workbook('costs.xlsx')\ns = w.active\ns['B1'] = s['B1'].value * 2\nw.save('costs.xlsx')\nprint(s['B1'].value)",
        conversation_id=conversation, turn_id=turn)
    assert result["ok"], result
    assert result["stdout"].strip() == "10000"
    history = versions.versions(first)
    assert [v["summary"] for v in history] == ["created", versions.EDITED, "Changed by Primnox"]
    assert history[1]["asset_id"] == made
    # Primnox made this one, so there is nothing of the person's left to point out.
    assert "by hand" not in context._files_block(conversation, set())


def test_a_file_the_code_does_not_name_stays_out(conversation, scripted, sandbox_ready):
    in_chat(conversation, scripted)
    result = manager.execute(code="import os\nprint(os.path.exists('costs' + '.xlsx'))", conversation_id=conversation)
    assert result["stdout"].strip() == "False"
