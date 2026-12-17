"""Replay Recorder — "my response duplicated" becomes reproducible.

The point of these tests is that a recorded turn can answer the question that
prompted the report, without guessing: what states did it move through, what
did it emit, what did it run.
"""
from __future__ import annotations

import pytest
from conftest import run_turn, wait_for_turn

from primnox2.kernel.trace import recorder
from primnox2.chat import turns


@pytest.fixture(autouse=True)
def _recording():
    recorder.start()
    yield
    recorder.stop()


def test_records_a_watched_turn(conversation, scripted):
    scripted("A traced reply.")
    turn = turns.create_turn(conversation, "trace me")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply", {"conversation_id": conversation, "text": "trace me"})
    assert wait_for_turn(tid) == "completed"

    trace = recorder.dump(tid)
    assert trace is not None, "a watched turn produced no trace"
    kinds = [e.get("kind") for e in trace["entries"] if e["category"] == "event"]
    assert "turn.status" in kinds and "turn.completed" in kinds


def test_untraced_turns_are_not_recorded(conversation, scripted):
    """Off by default — recording every turn forever is its own problem."""
    scripted("Not traced.")
    tid = run_turn(conversation, "ignore me")
    wait_for_turn(tid)
    assert recorder.dump(tid) is None


def test_timeline_is_human_readable(conversation, scripted):
    scripted("Readable.")
    turn = turns.create_turn(conversation, "timeline me")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply", {"conversation_id": conversation, "text": "timeline me"})
    wait_for_turn(tid)

    lines = recorder.timeline(tid)
    assert lines, "no timeline was produced"
    assert any("turn.status" in line and "streaming" in line for line in lines), \
        "the timeline does not show the turn reaching streaming"


def test_a_run_of_streamed_thoughts_is_one_line_of_the_timeline(conversation):
    """Measured 2026-09-25: one thought of a local model was 232 lines of a
    317-line timeline, one per streamed chunk, burying the tool calls."""
    from primnox2.kernel.events import bus

    turn = turns.create_turn(conversation, "think a lot")
    tid = turn["turn_id"]
    recorder.watch(tid)
    for chunk in ("The", " user wants", " a sun."):
        bus.emit("thinking", {"text": chunk}, conversation_id=conversation, turn_id=tid)
    recorder.note(tid, "provider", action="stream_completion", messages=4, tokens=180)
    for chunk in ("Draw", " it."):
        bus.emit("thinking", {"text": chunk}, conversation_id=conversation, turn_id=tid)

    thoughts = [line for line in recorder.timeline(tid) if "thinking" in line]
    assert len(thoughts) == 2, thoughts
    assert '×3' in thoughts[0] and '"The user wants a sun."' in thoughts[0]
    assert '×2' in thoughts[1] and '"Draw it."' in thoughts[1]


def test_notes_capture_what_events_do_not(conversation):
    """Provider calls and transactions are not events, and are exactly what
    you need when reconstructing a turn."""
    turn = turns.create_turn(conversation, "note me")
    tid = turn["turn_id"]
    recorder.watch(tid)
    recorder.note(tid, "provider", action="stream_completion", messages=4, tokens=180)
    recorder.note(tid, "sandbox", action="execute", runtime="python", exit_code=0)

    trace = recorder.dump(tid)
    categories = {e["category"] for e in trace["entries"]}
    assert {"provider", "sandbox"} <= categories


def test_large_payloads_are_trimmed(conversation, scripted):
    """A trace is a diagnostic, not a second copy of the conversation."""
    scripted("x" * 5000, chunk=500)
    turn = turns.create_turn(conversation, "big reply")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply", {"conversation_id": conversation, "text": "big reply"})
    wait_for_turn(tid)

    trace = recorder.dump(tid)
    for entry in trace["entries"]:
        for value in entry.get("payload", {}).values():
            if isinstance(value, str):
                assert len(value) < 1000, "a trace entry stored an untrimmed payload"


def test_a_watched_turn_records_why_it_retrieved_what_it_did(conversation, scripted):
    """cognition/relevance.py's GateResult.trace() docstring names this exact
    landing spot: "this is what observability... persists per turn." The
    router's decision and the gate's per-candidate accounting are computed
    on every turn already (context/service.py::_retrieve()) and were
    previously thrown away the moment the function returned — this is the
    only place "why did Primnox retrieve this" becomes answerable after
    the fact instead of only inspectable by reading source."""
    scripted("Traced retrieval.")
    turn = turns.create_turn(conversation, "what does update_workspace do")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply",
                      {"conversation_id": conversation, "text": "what does update_workspace do"})
    wait_for_turn(tid)

    trace = recorder.dump(tid)
    retrieval_entries = [e for e in trace["entries"] if e["category"] == "retrieval"]
    assert retrieval_entries, "no retrieval decision was recorded for a traced turn"

    entry = retrieval_entries[0]
    # A snake_case identifier — corpus should have opened (cognition/router.py).
    assert "corpus" in entry["domains"]
    assert entry["reason"]
    assert "trace" in entry


def test_the_retrieval_note_is_never_recorded_for_an_unwatched_turn(conversation, scripted):
    scripted("Not traced.")
    tid = run_turn(conversation, "what does update_workspace do")
    wait_for_turn(tid)
    assert recorder.dump(tid) is None


def test_a_watched_turn_records_a_priority_override(conversation, scripted):
    """When a session working fact hides a live memory (Context Priority —
    memory/service.py::render_for_prompt()), that is exactly the kind of
    thing "why did Primnox behave this way" needs an answer for, same as
    the retrieval decision above — a memory that silently stopped being
    mentioned is a much stranger bug report than a memory that was never
    stored."""
    from primnox2.memory import service as memory
    from primnox2.cognition import session

    memory.remember("I use Postgres for this project", conversation_id=conversation)
    ctx = session.for_conversation(conversation)
    ctx.note_fact("I use MySQL for this project", turn=1)

    scripted("Noted.")
    turn = turns.create_turn(conversation, "what database do we use?")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply",
                      {"conversation_id": conversation, "text": "what database do we use?"})
    wait_for_turn(tid)

    trace = recorder.dump(tid)
    overrides = [e for e in trace["entries"] if e["category"] == "priority_override"]
    assert overrides, "no priority_override was recorded for a turn that had one"
    assert "I use Postgres for this project" in overrides[0]["overridden"]

    session.drop_all()
    from primnox2.storage import db
    with db.tx() as c:
        c.execute("DELETE FROM memories WHERE text=?", ("I use Postgres for this project",))


def test_trace_persists_to_disk(conversation, scripted):
    scripted("Persisted.")
    turn = turns.create_turn(conversation, "persist me")
    tid = turn["turn_id"]
    recorder.watch(tid)

    from primnox2.kernel import scheduler
    scheduler.enqueue(tid, "chat.reply", {"conversation_id": conversation, "text": "persist me"})
    wait_for_turn(tid)

    # Flushed on terminal status, so a trace on disk always describes a
    # finished turn.
    from primnox2 import paths
    assert (paths.traces_dir() / f"{tid}.json").is_file()


def test_a_turn_watched_mid_flight_reads_back_before_its_next_event():
    """"Record trace" on a turn still waiting on its provider used to 404 —
    no entries yet — and the dialog said no trace was recorded, right after
    the user asked for one."""
    tid = "turn_watch_seed_probe"
    recorder.watch(tid)
    try:
        trace = recorder.dump(tid)
        assert trace is not None and trace["live"] is True
        assert recorder.timeline(tid)
    finally:
        recorder.flush(tid)


def test_a_trace_can_be_read_while_it_is_being_saved(monkeypatch):
    """It left memory before its file was written, and was "not recorded" in between."""
    import threading
    import time
    from pathlib import Path

    tid = "turn_being_saved"
    recorder.watch(tid)
    writing, real = threading.Event(), Path.write_text

    def slow(self, *args, **kwargs):
        writing.set()
        time.sleep(0.3)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", slow)
    saving = threading.Thread(target=recorder.flush, args=(tid,))
    saving.start()
    assert writing.wait(5)
    trace = recorder.dump(tid)
    saving.join()
    assert trace is not None and trace["entries"]
