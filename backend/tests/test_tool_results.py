"""What a tool brought back is for the reply that asked, and is written nowhere (`tools/results.py`).

Until 2026-12-24 every result of every tool (a mail, a page, a memory search) went into a file of its own, `primnox_v2.db` in
the app data folder: as plain text also when the database is encrypted, from incognito chats too, never deleted with its chat or
with a memory that was forgotten, and left behind by whoever deleted the data folder.
"""
from __future__ import annotations

import contextlib
import io
import os
import sqlite3
from pathlib import Path

import httpx
import pytest

from primnox2 import paths
from primnox2.assets import service as assets
from primnox2.chat import turns
from primnox2.context.service import estimate_tokens
from primnox2.models import gateway
from primnox2.storage import db
from primnox2.tools import builtins, registry, results
from primnox2.tools.registry import LOW, ToolContext, ToolSpec

from conftest import run_turn, wait_for_turn, wait_until

SECRET = "zebra-lantern-4417"
MAIL = "\n".join(f"line {i}: nothing new" for i in range(60)) + f"\nThe landlord wrote: {SECRET}\n" + "\n".join(
    f"line {i}: nothing new" for i in range(60, 90))


@pytest.fixture
def a_tool():
    """A tool whose result nothing else in the app copies."""
    said = {"text": MAIL}
    registry.register(ToolSpec(name="look_it_up", description="Looks it up.", parameters={}, danger=LOW,
                               handler=lambda _a, _c: {"status": "success", "summary": "found it", "output": said["text"]}))
    yield said
    registry._REGISTRY.pop("look_it_up", None)


@pytest.fixture
def old_file(tmp_path, monkeypatch):
    """As 2.0.0-alpha.4 leaves it: open in WAL mode, with a result in it."""
    at = tmp_path / "primnox_v2.db"
    monkeypatch.setenv("PRIMNOX_V2_DB", str(at))
    c = sqlite3.connect(at)
    c.execute("PRAGMA journal_mode = WAL")
    c.execute("CREATE TABLE results (id TEXT PRIMARY KEY, content TEXT)")
    c.execute("CREATE TABLE facts (id TEXT PRIMARY KEY, text TEXT)")
    c.executemany("INSERT INTO results VALUES (?, ?)", [(f"res_{i}", MAIL) for i in range(20)])
    c.commit()
    yield at, c
    c.close()


def _on_disk(word: str) -> list[str]:
    # Beside the database too: a test before this one can have left the data folder pointing at a folder of its own.
    places = {Path(paths.root()), Path(db._db_path).parent, Path.home() / ".primnox_extension"}
    if os.environ.get("APPDATA"):
        places.add(Path(os.environ["APPDATA"]) / "primnox_extension")
    # Not SQLite's -shm: it holds page numbers, no words, and on Windows a part of it can be locked while it is read.
    return sorted(str(f) for place in places if place.exists() for f in place.rglob("*")
                  if f.is_file() and f.suffix != ".db-shm" and word.encode() in f.read_bytes())


@pytest.mark.parametrize("incognito", [True, False])
def test_it_is_written_nowhere(scripted, a_tool, incognito):
    scripted('<tool name="look_it_up">{}</tool>', "It is sorted.")
    turn = run_turn(turns.create_conversation("x", incognito=incognito)["id"], "what did he write?")
    assert wait_for_turn(turn) == "completed"
    assert _on_disk(SECRET) == []


def test_a_long_one_from_an_incognito_chat_is_written_nowhere_either(scripted, a_tool):
    """Longer than what goes inline: in other chats that becomes a file of the chat, which is deleted with it."""
    a_tool["text"] = MAIL * 20
    scripted('<tool name="look_it_up">{}</tool>', "It is sorted.")
    turn = run_turn(turns.create_conversation("x", incognito=True)["id"], "what did he write?")
    assert wait_for_turn(turn) == "completed"
    assert _on_disk(SECRET) == []


def test_the_model_can_read_a_shortened_result_back_while_it_answers(scripted, a_tool, monkeypatch):
    """A reply that looks long gets every result as a summary; the handle in it has to lead back to the whole text."""
    sent: list[str] = []
    state = {"n": 0}

    def model(messages, **_kw):
        state["n"] += 1
        sent.append(messages[-1]["content"])
        if state["n"] == 1:
            yield '<tool name="look_it_up">{}</tool>'
        elif state["n"] == 2:
            handle = sent[-1].split("Full output is ")[1].split(" ")[0]
            yield f'<tool name="read_result">{{"result_id": "{handle}", "find": "landlord"}}</tool>'
        else:
            yield "It is sorted."

    monkeypatch.setattr(gateway, "stream_completion", lambda messages, *a, **kw: model(messages))
    turn = run_turn(turns.create_conversation("x")["id"], "refactor every file for him")
    assert wait_for_turn(turn) == "completed"
    assert "Observation R1: look_it_up completed." in sent[1] and SECRET not in sent[1]
    assert f"The landlord wrote: {SECRET}" in sent[2]
    assert turn not in results._kept, "nothing can ask for it once the reply is finished"


def test_another_reply_cannot_read_it():
    handle, _ = results.keep("turn-a", "mail", MAIL, budget_tokens=120)
    try:
        read = lambda turn: builtins._read_result({"result_id": handle, "find": "landlord"}, ToolContext(turn_id=turn))
        assert SECRET in read("turn-a")["output"]
        assert read("turn-b")["status"] == "error" and SECRET not in read("turn-b")["output"]
        results.forget("turn-a")
        gone = read("turn-a")
        assert gone["status"] == "error" and "run the tool again" in gone["output"]
    finally:
        results.forget("turn-a")


# ── the file it used to be in ────────────────────────────────────────────────
def test_the_old_file_goes_whole(old_file):
    at, c = old_file
    c.close()
    results.erase_old_file()
    assert not list(at.parent.glob("primnox_v2.db*"))


def test_what_version_1_kept_beside_it_stays_and_the_results_go(old_file):
    at, c = old_file
    c.execute("INSERT INTO facts VALUES ('f1', 'prefers dark mode')")
    c.commit()
    c.close()
    results.erase_old_file()
    assert not any(SECRET.encode() in f.read_bytes() for f in at.parent.glob("primnox_v2.db*"))
    c = sqlite3.connect(at)
    assert c.execute("SELECT text FROM facts").fetchall() == [("prefers dark mode",)]
    c.close()


def test_a_file_still_in_use_is_left_for_the_next_start(old_file, monkeypatch):
    at, c = old_file
    c.isolation_level = None
    c.execute("BEGIN IMMEDIATE")
    real = sqlite3.connect
    monkeypatch.setattr(results.sqlite3, "connect", lambda path, **kw: real(path, **{**kw, "timeout": 0.1}))
    results.erase_old_file()
    assert at.exists()
    c.execute("ROLLBACK")
    c.close()
    results.erase_old_file()
    assert not at.exists()


def test_no_file_and_a_broken_one_stop_nothing(tmp_path, monkeypatch):
    at = tmp_path / "primnox_v2.db"
    monkeypatch.setenv("PRIMNOX_V2_DB", str(at))
    results.erase_old_file()
    at.write_bytes(b"not a database" * 100)
    results.erase_old_file()


# ── what the model sees of a result ──────────────────────────────────────────
def log_of(lines: int = 500) -> str:
    return "\n".join(f"line {i}: routing decision for module_{i}" for i in range(lines))


def summary(result, budget: int = 120) -> str:
    return results.summarize(result, budget_tokens=budget)


def test_a_short_result_is_passed_through_and_an_empty_one_says_so():
    assert summary("ok") == "ok"
    assert summary("  \n ") == "(empty result)"


def test_a_long_result_is_trimmed_and_says_so():
    said = summary("x" * 10000, 50)
    assert "[truncated]" in said and estimate_tokens(said) <= 60


def test_many_lines_say_how_many():
    assert "500 lines" in summary(log_of()) and "more line" in summary(log_of())


def test_a_failure_is_summarised_from_the_end():
    """A traceback's useful line is the last one; its first lines are the least informative summary there is."""
    trace = "Traceback (most recent call last):\n" + "\n".join(
        f'  File "f{i}.py", line {i}' for i in range(50)) + "\nValueError: vault is locked"
    assert "ValueError: vault is locked" in summary(trace)


def test_json_is_described_by_its_shape():
    listed = summary([{"path": f"m{i}.py", "imports": ["b"]} for i in range(47)])
    assert "47 items" in listed and "path" in listed and "imports" in listed
    assert "3 keys" in summary({"status": "ok", "count": 3, "items": list(range(100))})
    assert "list of 3 items" in summary('[{"a": 1}, {"a": 2}, {"a": 3}]')


def test_the_same_result_twice_in_a_reply_costs_a_mention():
    try:
        first, said = results.keep("t", "deps", log_of(), budget_tokens=120)
        again, short = results.keep("t", "deps", log_of(), budget_tokens=120)
        assert again == first and first in short and estimate_tokens(short) < estimate_tokens(said)
        assert results.keep("t", "grep", log_of(), budget_tokens=120)[0] != first
        assert results.whole("t", first) == log_of()
        # In another reply the model has not seen it yet.
        assert "identical" not in results.keep("u", "deps", log_of(), budget_tokens=120)[1]
    finally:
        results.forget("t"), results.forget("u")


def test_only_the_lines_asked_for_come_back():
    count, found = results.matching(log_of(), r"module_250\b")
    assert count == 1 and "module_248" in found and "module_252" in found and "module_260" not in found
    count, found = results.matching(log_of(), r"module_(10|400)\b")
    assert count == 2 and "…" in found
    assert results.matching(log_of(), "nowhere") == (0, "")


def test_a_search_that_is_no_pattern_is_looked_for_as_it_is():
    assert results.matching("a\nitems[0] = 1\nb", "items[0]")[0] == 1
    assert results.matching("a\nf(x\nb", "f(x")[0] == 1


# ── how long a question looks ────────────────────────────────────────────────
@pytest.mark.parametrize("question, steps", [
    ("", 1), ("What is this function?", 1), ("Explain the vault", 1), ("Why is login failing?", 2),
    ("Fix the failing test", 4), ("Refactor the retrieval router across the codebase", 8),
    ("What is wrong in every file here?", 8),
])
def test_a_question_gets_the_steps_it_looks_like_it_needs(question, steps):
    from primnox2.tools import observations
    assert observations.steps_for(question) == steps


# ── the long ones, which are files ───────────────────────────────────────────
def _long_results() -> list[str]:
    return [r["original_name"] for r in db.connect().execute("SELECT original_name FROM assets WHERE original_name = 'look_it_up-output.txt'")]


def test_a_deleted_chat_is_gone_from_the_disk_with_its_long_results(scripted, a_tool):
    """The Library doesn't show those, so one that outlived its chat could be seen and removed by nobody."""
    word = "marmalade-otter"
    a_tool["text"] = MAIL.replace(SECRET, word) * 20
    scripted('<tool name="look_it_up">{}</tool>', f"He wrote {word}.")
    chat = turns.create_conversation(f"About {word}")["id"]
    assert wait_for_turn(run_turn(chat, f"what did he write about {word}?")) == "completed"
    wait_until(lambda: db.connect().execute("SELECT 1 FROM assets WHERE status = 'ingesting'").fetchone() is None, what="the file to be read")
    assert _long_results() and _on_disk(word)
    turns.delete_conversation(chat)
    assert not _long_results()
    assert [f for f in _on_disk(word) if "primnox.db" not in f] == []
    c = db.connect()
    left = [n for (n,) in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            if any(word in repr(tuple(r)) for r in c.execute(f'SELECT * FROM "{n}"'))]
    assert left == []


def test_what_is_wiped_is_written_over_in_the_file():
    """SQLite drops the row and leaves its words lying in the file. A deleted chat and a forgotten fact are wiped."""
    c = db.connect()

    def lies_there(how, n: int) -> bool:
        word = f"quince-{how.__name__}-{n}-"
        with db.tx() as t:
            t.execute("CREATE TABLE IF NOT EXISTS wipe_try (x TEXT)")
            t.execute("INSERT INTO wipe_try VALUES (?)", (word * 3,))
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        with how(), db.tx() as t:
            t.execute("DELETE FROM wipe_try")
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return bool(_on_disk(word))
    try:
        assert not any([lies_there(db.wiping, n) for n in range(5)])
        # And that is the wiping: left alone, they lie there, unless something else is written over them in that moment.
        assert any(lies_there(contextlib.nullcontext, n) for n in range(5)), (
            str(paths.root()), str(db._db_path), [o[0] for o in c.execute("PRAGMA compile_options") if "DELETE" in o[0] or "VERSION" in o[0]])
    finally:
        with db.tx() as t:
            t.execute("DROP TABLE wipe_try")


def test_a_long_result_two_chats_share_goes_with_the_last(scripted, a_tool):
    a_tool["text"] = MAIL.replace(SECRET, "shared") * 20
    chats = [turns.create_conversation("x")["id"] for _ in range(2)]
    for chat in chats:
        scripted('<tool name="look_it_up">{}</tool>', "It is sorted.")
        assert wait_for_turn(run_turn(chat, "what did he write?")) == "completed"
    turns.delete_conversation(chats[0])
    assert _long_results()
    turns.delete_conversation(chats[1])
    assert not _long_results()


def test_what_earlier_versions_left_goes_at_the_next_start_and_a_document_stays(monkeypatch):
    left = assets.ingest_bytes(b"what a mail said, long ago", "gmail_read-output.txt", source="tool_output")["id"]
    fresh = assets.ingest_bytes(b"written a moment ago", "fetch_url-output.txt", source="tool_output")["id"]
    report = assets.ingest_bytes(b"a report it made", "report.txt", source="tool_output")["id"]
    mine = assets.ingest_bytes(b"my own notes", "notes-output.txt", source="upload")["id"]
    with db.tx() as c:
        c.execute("UPDATE assets SET created_at = created_at - 700000 WHERE id IN (?,?,?)", (left, report, mine))
    path = assets.get(left)["path"]
    assert assets.drop_left_scratch() >= 1
    assert assets.get(left) is None and not Path(path).exists()
    assert all(assets.get(i) for i in (fresh, report, mine))


# ── incognito: no files ──────────────────────────────────────────────────────
@pytest.fixture
def incognito():
    chat = turns.create_conversation("x", incognito=True)["id"]
    yield ToolContext(conversation_id=chat, turn_id="turn_incognito")
    turns.delete_conversation(chat)


def _a_pdf(words: str) -> bytes:
    from reportlab.pdfgen import canvas
    out = io.BytesIO()
    page = canvas.Canvas(out, pageCompression=0)
    page.drawString(72, 720, words)
    page.save()
    return out.getvalue()


def test_a_picture_of_a_window_is_refused_before_it_is_written(incognito):
    before = {r["id"] for r in db.connect().execute("SELECT id FROM assets")}
    with pytest.raises(assets.NotKept):
        assets.ingest_bytes(b"\x89PNG zebra-window", "Notepad.png", source="screenshot",
                            conversation_id=incognito.conversation_id, turn_id=incognito.turn_id)
    assert _on_disk("zebra-window") == [] and before == {r["id"] for r in db.connect().execute("SELECT id FROM assets")}


def test_a_pdf_from_the_web_is_read_and_not_saved(incognito, monkeypatch):
    from primnox2.integrations import web
    body = _a_pdf(f"Rent is due, {SECRET}.")
    monkeypatch.setattr(web.net, "fetch_public", lambda url, **_kw: (httpx.Response(
        200, content=body, headers={"content-type": "application/pdf"}, request=httpx.Request("GET", url)), body))
    said = web._fetch_url({"url": "https://example.org/letter.pdf"}, incognito)
    assert said["status"] == "success" and SECRET in said["output"] and "not saved" in said["output"]
    assert _on_disk(SECRET) == []


def test_a_drive_file_is_read_and_not_saved_or_said_to_need_saving(incognito, monkeypatch):
    from primnox2.integrations import google
    files = {"letter.pdf": ("application/pdf", _a_pdf(f"Rent is due, {SECRET}.")),
             "budget.xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", b"PK not read")}
    for name, (mime, data) in files.items():
        monkeypatch.setattr(google, "_api", lambda _app, _verb, _url, params=None, **_kw: httpx.Response(
            200, content=data) if (params or {}).get("alt") == "media" else httpx.Response(
            200, json={"id": "f", "name": name, "mimeType": mime, "size": str(len(data)), "modifiedTime": "2026-12-01T10:00:00Z"}))
        said = google._drive_read({"file_id": "f"}, incognito)
        assert (SECRET in said["output"]) == (name == "letter.pdf")
        assert "keeps no files" in said["output"]
    assert _on_disk(SECRET) == []


def test_the_old_file_goes_even_when_memory_cannot_be_looked_over(old_file, monkeypatch):
    from primnox2 import app
    from primnox2.memory import service as memory
    at, c = old_file
    c.close()
    monkeypatch.setattr(memory, "backfill_topics", lambda: 1 / 0)
    app._bring_back_memories()
    assert not at.exists()
