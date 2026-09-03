"""cognition/validator.py — a post-execution check on what a tool's own
status/summary does not say.

The unit-level checks live here; test_l1_unit.py used to hold two of these
against `builtins._saved_not_run` directly — moved because the function
moved. What is new here is what test_l1_unit.py never could exercise: that
BOTH create_workspace and update_workspace carry the note through the real
runtime, not just the one call site that originally had it hand-written in.
"""
from __future__ import annotations

import pytest

from primnox2.cognition.validator import _files_saved_not_run, validate


# ── unit: the note itself ───────────────────────────────────────────────────
def test_a_script_is_flagged_as_saved_not_run():
    note = _files_saved_not_run({"main.py": "print(1)"})
    assert "NOTHING WAS EXECUTED" in note
    assert "run_python" in note


def test_a_deliverable_extension_is_called_out_by_name():
    note = _files_saved_not_run({"deck.pptx": "..."})
    assert "deck.pptx" in note
    assert "not a real document" in note


def test_a_plain_text_file_gets_no_binary_callout():
    note = _files_saved_not_run({"notes.md": "hello"})
    assert "not a real document" not in note


# ── unit: validate() dispatch ────────────────────────────────────────────────
def test_an_unregistered_tool_gets_no_notes():
    assert validate("recall_memory", {}, {"status": "success"}) == []


def test_a_failed_workspace_write_gets_no_note():
    """The note is about a WRITE that succeeded meaning less than it looks
    like. A write that failed already says so on its own."""
    notes = validate("create_workspace", {"files": {"main.py": "x"}},
                     {"status": "error"})
    assert notes == []


def test_a_successful_workspace_write_gets_the_note():
    notes = validate("create_workspace", {"files": {"main.py": "x"}},
                     {"status": "success"})
    assert len(notes) == 1
    assert "NOTHING WAS EXECUTED" in notes[0]


def test_update_workspace_gets_the_same_note_create_workspace_does():
    """The actual gap this module exists to close: before it, only
    create_workspace carried this — a model told to fix a script that
    produces a PDF could call update_workspace, see "success" again, and
    repeat the exact mistake the note exists to prevent."""
    notes = validate("update_workspace", {"files": {"main.py": "x"}},
                     {"status": "success"})
    assert len(notes) == 1
    assert "NOTHING WAS EXECUTED" in notes[0]


def test_a_json_encoded_files_string_is_parsed_the_same_as_a_dict():
    """A model's tool call can arrive with `files` as a JSON string rather
    than an already-parsed object — the same case create_workspace's own
    handler already has to handle."""
    notes = validate("update_workspace", {"files": '{"deck.pptx": "..."}'},
                     {"status": "success"})
    assert notes and "deck.pptx" in notes[0]


def test_malformed_json_is_not_a_crash():
    assert validate("update_workspace", {"files": "not json"},
                    {"status": "success"}) == []


def test_no_files_argument_is_not_a_crash():
    assert validate("update_workspace", {}, {"status": "success"}) == []


def test_a_broken_check_costs_the_result_nothing():
    """validate() must never raise — a validator that cannot run must not
    turn a working tool call into an error, the same guarantee retrieval
    sources behind cognition/relevance.py already keep."""
    from primnox2.cognition import validator

    original = validator.VALIDATORS["create_workspace"]
    validator.VALIDATORS["create_workspace"] = lambda a, r: 1 / 0
    try:
        assert validate("create_workspace", {}, {"status": "success"}) == []
    finally:
        validator.VALIDATORS["create_workspace"] = original


# ── integration: through the real runtime ────────────────────────────────────
def test_create_workspace_carries_the_note_through_the_real_runtime(conversation):
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation, turn_id=None, job_id="j1")
    result = runtime.execute(
        "create_workspace",
        {"kind": "python", "title": "validator probe", "files": {"main.py": "print(1)"}},
        ctx,
    )
    assert result["status"] == "success"
    assert "NOTHING WAS EXECUTED" in result["output"]


def test_update_workspace_now_also_carries_the_note_through_the_real_runtime(conversation):
    """The actual regression guard: before this module existed, this
    assertion would have failed — update_workspace's output had no such
    note at all."""
    from primnox2.tools import registry, runtime  # noqa: F401

    ctx = registry.ToolContext(conversation_id=conversation, turn_id=None, job_id="j1")
    created = runtime.execute(
        "create_workspace",
        {"kind": "python", "title": "validator probe 2", "files": {"main.py": "print(1)"}},
        ctx,
    )
    ws_id = created["workspace_id"]

    updated = runtime.execute(
        "update_workspace",
        {"workspace_id": ws_id, "files": {"main.py": "print(2)"}},
        ctx,
    )
    assert updated["status"] == "success"
    assert "NOTHING WAS EXECUTED" in updated["output"]
