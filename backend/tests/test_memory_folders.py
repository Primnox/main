"""Memory folders: where the memory agent files what it remembers (memory/folders.py).

Folders, slots and filing are derived data over `memories`: a memory with no
filing is still a memory. Every change is logged and can be undone.
"""
from __future__ import annotations

import pytest

from primnox2.memory import folders
from primnox2.memory import service as memory
from primnox2.storage import db


@pytest.fixture(autouse=True)
def clean():
    def wipe():
        with db.tx() as c:
            for table in ("memory_actions", "memory_filing", "memory_slots", "memory_folders", "memories"):
                c.execute(f"DELETE FROM {table}")
    wipe()
    yield
    memory.drain_verifications()
    wipe()


def saved(text):
    return memory.remember(text)["id"]


# ── folders ──────────────────────────────────────────────────────────────────
def test_the_speaker_folder_is_made_once_and_is_first():
    me = folders.speaker()
    assert (me["id"], me["type"]) == (folders.SPEAKER, "speaker")
    assert folders.speaker()["id"] == me["id"]
    assert [f["id"] for f in folders.folders()] == [folders.SPEAKER]


def test_new_folders_get_short_ids_in_order():
    folders.speaker()
    ana = folders.new_folder("Ana", "person", link="my sister", aliases=["my sister", "sis"])
    rex = folders.new_folder("Rex", "pet", link="my dog")
    assert (ana["id"], rex["id"]) == ("F2", "F3")
    assert ana["aliases"] == ["my sister", "sis"] and ana["link"] == "my sister"


def test_an_unknown_folder_type_is_refused():
    with pytest.raises(ValueError):
        folders.new_folder("Work", "category")


def test_the_same_name_and_link_is_one_folder_but_the_same_name_alone_is_not():
    ana = folders.new_folder("Ana", "person", link="my sister")
    assert folders.find_folder("ana", link="My sister")["id"] == ana["id"]
    assert folders.find_folder("Ana", link="my colleague") is None


def test_update_adds_aliases_once_and_renames():
    ana = folders.new_folder("my sister", "person", link="my sister", aliases=["sis"])
    out = folders.update_folder(ana["id"], name="Ana", add_aliases=["sis", "my sister"])
    assert out["name"] == "Ana" and out["aliases"] == ["sis", "my sister"]
    assert folders.update_folder("F99", name="x") is None


def test_named_finds_folders_by_name_or_alias_as_whole_words():
    ana = folders.new_folder("Ana", "person", link="my sister", aliases=["my sister"])
    rex = folders.new_folder("Rex", "pet", link="my dog")
    assert folders.named("Ana got a new job") == [ana["id"]]
    assert folders.named("My sister moved to Galway") == [ana["id"]]
    assert folders.named("I bought bananas for Rex") == [rex["id"]]   # whole words: no "Ana" in "bananas"
    assert folders.named("nothing here") == []


# ── slots and filing ─────────────────────────────────────────────────────────
def test_a_slot_keeps_how_many_values_it_holds():
    me = folders.speaker()
    assert folders.ensure_slot(f"{me['id']}.commute", "one") == "one"
    assert folders.ensure_slot(f"{me['id']}.commute", "many") == "one"     # first word stands
    assert folders.slots(me["id"]) == {f"{me['id']}.commute": "one"}


@pytest.mark.parametrize("bad", ["commute", "F1.", "F1.Lives In!", "F99.commute"])
def test_a_badly_formed_or_unknown_slot_is_refused(bad):
    folders.speaker()
    with pytest.raises(ValueError):
        folders.ensure_slot(bad, "one")


def test_filing_puts_a_memory_in_every_folder_it_is_about_with_the_slot_folder_first():
    me = folders.speaker()
    ana = folders.new_folder("Ana", "person", link="my sister")
    m = saved("My sister Ana and I booked a trip to Rome.")
    folders.file(m, [me["id"], ana["id"]], f"{ana['id']}.trip", "plan")
    got = folders.filing(m)
    assert got == {"slot": f"{ana['id']}.trip", "slots": [f"{ana['id']}.trip"], "kind": "plan",
                   "folders": [ana["id"], me["id"]]}
    assert [r["id"] for r in folders.members(ana["id"])] == [m]
    assert [r["id"] for r in folders.members(me["id"])] == [m]


def test_a_memory_can_set_several_slots_and_only_keeps_one():
    me = folders.speaker()
    m = saved("Hi, I'm Ingrid, 58, a nurse.")
    for key in ("name", "age", "job"):
        folders.file(m, [me["id"]], f"{me['id']}.{key}", "fact")
    assert folders.filing(m)["slots"] == ["F1.name", "F1.age", "F1.job"]
    assert [r["id"] for r in folders.members(me["id"])] == [m]          # once, however many slots
    folders.file(m, [me["id"]], "F1.job", "fact", only=True)
    assert folders.filing(m)["slots"] == ["F1.job"]


def test_a_memory_has_at_most_four_slots():
    me = folders.speaker()
    m = saved("Hi, I'm Ingrid, 58, a nurse in Bergen with a dog.")
    for key in ("name", "age", "job", "city"):
        folders.file(m, [me["id"]], f"{me['id']}.{key}", "fact")
    with pytest.raises(ValueError):
        folders.file(m, [me["id"]], "F1.pet", "fact")
    folders.file(m, [me["id"]], "F1.job", "fact")                       # one it has is fine


def test_members_leave_out_forgotten_and_retired_memories_and_can_stop_at_a_moment():
    me = folders.speaker()
    a, b, c = saved("I take the tram to work."), saved("I play the piano."), saved("I knit on Sundays.")
    for m, key in ((a, "commute"), (b, "hobby"), (c, "craft")):
        folders.file(m, [me["id"]], f"{me['id']}.{key}", "fact")
    memory.forget(b)
    with db.tx() as conn:
        conn.execute("UPDATE memories SET superseded_by=? WHERE id=?", (a, c))
    assert [r["id"] for r in folders.members(me["id"])] == [a]
    assert folders.members(me["id"], before_ms=memory.get(a)["created_at"]) == []


def test_the_index_reads_one_line_per_folder_with_its_slots():
    me = folders.speaker()
    ana = folders.new_folder("Ana", "person", link="my sister", aliases=["sis"])
    folders.ensure_slot(f"{me['id']}.commute", "one")
    folders.ensure_slot(f"{ana['id']}.hobby", "many")
    lines = folders.index_text().splitlines()
    assert lines[0] == "F1 Me (speaker) - slots: commute (one)"
    assert lines[1] == "F2 Ana (person; my sister; also: sis) - slots: hobby (many)"


# ── the log ──────────────────────────────────────────────────────────────────
def test_every_change_is_logged_and_can_be_undone():
    me = folders.speaker()
    m = saved("I take the tram to work.")
    folders.file(m, [me["id"]], f"{me['id']}.transport", "fact", actor="agent")
    folders.file(m, [me["id"]], f"{me['id']}.commute", "fact", actor="agent")
    ana = folders.new_folder("Ana", "person", link="my sister", actor="agent")
    folders.update_folder(ana["id"], add_aliases=["sis"], actor="agent")
    ops = [a["op"] for a in folders.actions()]
    assert ops == ["new_folder", "file", "file", "new_folder", "update_folder"]   # the speaker is logged too

    by_op = {}
    for a in folders.actions():
        by_op.setdefault(a["op"], []).append(a)
    assert folders.undo(by_op["update_folder"][0]["id"])
    assert folders.folder(ana["id"])["aliases"] == []
    assert folders.undo(by_op["file"][1]["id"])
    assert folders.filing(m)["slot"] == f"{me['id']}.transport"
    assert folders.undo(by_op["new_folder"][1]["id"])
    assert folders.folder(ana["id"]) is None
    assert not folders.undo(by_op["new_folder"][1]["id"])                       # once only


def test_deleting_a_memory_row_takes_its_filing_with_it():
    me = folders.speaker()
    m = saved("I take the tram to work.")
    folders.file(m, [me["id"]], f"{me['id']}.commute", "fact")
    with db.tx() as c:
        c.execute("DELETE FROM memories WHERE id=?", (m,))
    assert folders.filing(m) is None


def test_the_memory_screen_is_told_who_and_what_each_one_is_about():
    from fastapi.testclient import TestClient
    from primnox2 import app as app_module
    me = folders.speaker()
    ana = folders.new_folder("Ana", "person", link="my sister")
    gone = folders.new_folder("Old club", "activity")
    tram, both, plain = saved("I take the tram to work."), saved("Ana and I sing on Mondays."), saved("I drink tea.")
    folders.file(tram, [me["id"]], f"{me['id']}.commute", "fact")
    folders.file(both, [me["id"], ana["id"], gone["id"]], f"{ana['id']}.hobby", "fact")
    with db.tx() as c:
        c.execute("UPDATE memory_folders SET deleted_at=1 WHERE id=?", (gone["id"],))
    # The user's own folder isn't somebody else, and a folder that went isn't there.
    assert folders.about([tram, both, plain]) == {
        both: [{"id": ana["id"], "name": "Ana", "type": "person", "link": "my sister"}]}
    rows = {r["id"]: r["about"] for r in TestClient(app_module.app).get("/memories").json()["memories"]}
    assert rows[tram] == [] and rows[plain] == [] and rows[both][0]["name"] == "Ana"
