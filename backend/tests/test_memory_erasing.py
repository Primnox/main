"""What was forgotten is erased, a month later or at once (memory/erasing.py).

"Forget that" only marked it: its words stayed in the database for good and went into every backup, and the Memory screen, where
the chat said it could be put back, had no list of it (2026-12-24)."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.chat import turns
from primnox2.memory import erasing, folders, kept_out, service as memory
from primnox2.storage import db
from test_memory_lately import fresh  # noqa: F401 - a fixture

SECRET = "zebrawood"


def everywhere(word=SECRET):
    """The tables in which the word still stands."""
    conn, out = db.connect(), []
    for (table,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
        if any(word in json.dumps([str(v) for v in tuple(r)]).lower() for r in conn.execute(f'SELECT * FROM "{table}"')):
            out.append(table)
    return out


def ids():
    return {m["text"]: m["id"] for m in memory.live()}


def days_ago(n):
    with db.tx() as c:
        c.execute("UPDATE memories SET deleted_at = deleted_at - ? WHERE deleted_at IS NOT NULL", (n * 86_400_000,))


def test_after_a_month_no_word_of_it_is_left(fresh):
    memory.remember("Works at Zebrawood as a designer")
    memory.remember("Joined Google as a designer")                    # and in the log of what replaced what
    folder = folders.new_folder("Zebrawood", "organisation", link="employer")
    folders.file(ids()["Works at Zebrawood as a designer"], [folder["id"]], f"{folder['id']}.employer", "fact")
    folders.log("replace", actor="agent", memory_id=ids()["Works at Zebrawood as a designer"], detail={"new_id": ids()["Joined Google as a designer"], "old_text": "Works at Zebrawood as a designer"})
    memory.forget(ids()["Works at Zebrawood as a designer"])
    assert everywhere() and memory.live()[0]["text"] == "Joined Google as a designer"
    days_ago(29)
    assert erasing.clear_out() == 0 and everywhere()
    days_ago(1)
    assert erasing.clear_out() == 1 and everywhere() == [] and [m["text"] for m in memory.live()] == ["Joined Google as a designer"]


def test_its_bytes_are_gone_too(fresh):
    memory.remember("Wants to work at Zebrawood one day")
    memory.forget(ids()["Wants to work at Zebrawood one day"])
    erasing.erase()
    conn = db.connect()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    assert b"Zebrawood" not in open(path, "rb").read()


def test_until_then_it_can_be_put_back(fresh):
    api = TestClient(app)
    memory.remember("Weighs 92 kg")
    memory.forget(ids()["Weighs 92 kg"])
    listed = api.get("/memories/forgotten").json()
    assert [f["text"] for f in listed["forgotten"]] == ["Weighs 92 kg"] and listed["days"] == 30 and listed["forgotten"][0]["until"] - listed["forgotten"][0]["at"] == 30 * 86_400_000
    api.patch(f"/memories/{listed['forgotten'][0]['id']}", json={"restore": True})
    assert api.get("/memories/forgotten").json()["forgotten"] == [] and "Weighs 92 kg" in ids()


def test_or_erased_at_once_one_or_all(fresh):
    api = TestClient(app)
    for f in ("Weighs 92 kg", "Is learning Zebrawood carving", "Lives in Pune"):
        memory.remember(f)
    one = ids()["Is learning Zebrawood carving"]
    memory.forget(one)
    memory.forget(ids()["Weighs 92 kg"])
    got = api.delete(f"/memories/forgotten/{one}")
    assert got.status_code == 200 and got.json()["erased"] and everywhere() == [], (got.status_code, got.text, one, everywhere())
    assert api.delete(f"/memories/forgotten/{one}").status_code == 404
    assert api.delete(f"/memories/forgotten/{ids()['Lives in Pune']}").status_code == 404 and "Lives in Pune" in ids()         # it stands
    assert api.delete("/memories/forgotten").json() == {"erased": 1} and api.get("/memories/forgotten").json()["forgotten"] == []


def test_its_versions_go_with_it_and_what_stood_before_finds_what_came_after(fresh):
    for f in ("Lives in Pune", "Lives in Goa now", "Lives in Berlin now"):
        memory.remember(f)
    memory.forget(ids()["Lives in Goa now"])
    erasing.erase()
    left = {m["text"]: m["superseded_by"] for m in memory.live()}
    assert left == {"Lives in Pune": None, "Lives in Berlin now": None} or left["Lives in Pune"] == ids()["Lives in Berlin now"]
    memory.forget(ids()["Lives in Berlin now"])
    assert [f["text"] for f in erasing.listed()] == ["Lives in Berlin now"]


def test_it_still_isnt_brought_up_from_an_old_chat(fresh):
    cid = turns.create_conversation("Gym")["id"]
    turns.complete(turns.create_turn(cid, "i weigh 92 kilos and want to get to 80")["turn_id"], "Good goal.")
    memory.remember("Weighs 92 kilos, wants to get to 80")
    memory.forget(ids()["Weighs 92 kilos, wants to get to 80"])
    assert kept_out.hides(cid, "i weigh 92 kilos and want to get to 80")
    erasing.erase()
    assert kept_out.hides(cid, "i weigh 92 kilos and want to get to 80") and not kept_out.hides(cid, "how do i cook rice?")
    marks = db.connect().execute("SELECT marks FROM memory_erased").fetchone()[0]
    assert "kilo" not in marks and "92" not in json.loads(marks)


def test_a_fact_that_stands_is_never_erased(fresh):
    memory.remember("Lives in Pune")
    assert erasing.erase([ids()["Lives in Pune"]]) == 0 and erasing.erase() == 0 and "Lives in Pune" in ids()


@pytest.mark.parametrize("n", [3_000])
def test_a_large_store_is_cleared_quickly(fresh, n):
    import time
    now = memory.now_ms()
    with db.tx() as c:
        c.executemany("INSERT INTO memories (id, text, category, provenance, topic, kind, created_at, updated_at, deleted_at) VALUES (?,?,?,?,?,?,?,?,?)",
                      [(f"mem_{i}", f"Read book number {i} about zebrawood", "personal", "explicit", "", "fact", 1, 1, now - 40 * 86_400_000) for i in range(n)])
    began = time.monotonic()
    assert erasing.clear_out() == n and time.monotonic() - began < 8 and everywhere() == []
