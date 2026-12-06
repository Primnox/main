"""Front-end bug hunt, 2026-09-24 — the backend half of the fixes.

Each test states what a user saw and what must hold instead. Written against
the code as it stood, so a pass is a fix, not a description.
"""
from __future__ import annotations

import json
import sys

import pytest

from primnox2.chat import turns
from primnox2.kernel.events import bus
from primnox2.settings import service as settings
from primnox2.settings import tunables
from primnox2.tools import permissions as perms
from primnox2.tools import registry
from primnox2.tools import runtime as _tools  # noqa: F401 — registers the built-in tools
from primnox2.workspaces import service as workspaces

from conftest import run_turn, wait_for_turn

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")


def _history_turn(conversation_id: str, turn_id: str) -> dict:
    return next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)


# ── Permissions ──────────────────────────────────────────────────────────────
def test_settings_report_the_approval_mode_actually_in_force(monkeypatch):
    """Settings → Advanced showed "Ask for shell only" on a fresh install while
    every shell command ran unasked. The screen needs the real default."""
    monkeypatch.delenv("PRIMNOX2_AUTO_APPROVE", raising=False)
    described = settings.describe()
    assert described["defaults"]["sandbox.auto_approve"] == perms.DEFAULT_AUTO_APPROVE
    assert perms.auto_approve_mode() == perms.DEFAULT_AUTO_APPROVE


def test_changing_the_approval_mode_applies_without_a_restart(monkeypatch, conversation):
    """"Always ask" + Save said "Applies from the next message", and tools kept
    running unasked: the mode was read once, at import."""
    monkeypatch.setenv("PRIMNOX2_AUTO_APPROVE", "all")
    turn_id = turns.create_turn(conversation, "run it")["turn_id"]
    turns.set_status(turn_id, "building_context")
    first = perms.broker.request(request_id="req_hunt_1", action="run_shell", detail="dir",
                                 turn_id=turn_id, conversation_id=conversation)
    assert first == perms.ALLOW_AUTO

    settings.set_many({"sandbox.auto_approve": "off"})
    try:
        second = perms.broker.request(request_id="req_hunt_2", action="run_shell", detail="dir",
                                      turn_id=turn_id, conversation_id=conversation,
                                      timeout_s=0.3)
        assert second != perms.ALLOW_AUTO, "the new setting was ignored"
    finally:
        settings.set_many({"sandbox.auto_approve": ""})


# ── What a turn showed survives a reload ─────────────────────────────────────
def test_tool_steps_reasoning_and_grants_are_stored_with_the_reply(conversation):
    """Reopening a chat lost every tool chip ("saved to memory" included) and
    every Reasoning block: they existed only as live events."""
    turn_id = turns.create_turn(conversation, "remember my diet")["turn_id"]
    emit = lambda kind, payload: bus.emit(kind, payload, conversation_id=conversation, turn_id=turn_id)
    emit("thinking", {"text": "The user wants "})
    emit("thinking", {"text": "a memory saved."})
    emit("permission.request", {"job_id": "perm_x", "action": "remember", "detail": "save",
                                "options": [], "auto": True})
    emit("permission.resolved", {"job_id": "perm_x", "choice": "allow_auto"})
    emit("tool.call", {"job_id": "j", "name": "remember", "arguments": {"text": "Vegetarian."}})
    emit("tool.result", {"job_id": "j", "name": "remember", "status": "success",
                         "summary": "saved to memory"})
    turns.complete(turn_id, "Noted.")

    blocks = _history_turn(conversation, turn_id)["assistant_message"]["blocks"]
    kinds = [b["type"] for b in blocks]
    assert "thinking" in kinds and "tool_call" in kinds and "permission" in kinds
    thinking = next(b for b in blocks if b["type"] == "thinking")
    assert thinking["text"] == "The user wants a memory saved."
    call = next(b for b in blocks if b["type"] == "tool_call")
    assert call["name"] == "remember" and call["summary"] == "saved to memory"
    grant = next(b for b in blocks if b["type"] == "permission")
    assert grant["resolved"] == "allow_auto" and grant["auto"] is True


def test_a_failed_turn_keeps_its_tool_steps(conversation):
    turn_id = turns.create_turn(conversation, "try")["turn_id"]
    bus.emit("tool.call", {"job_id": "j", "name": "read_workspace", "arguments": {"id": "ws_x"}},
             conversation_id=conversation, turn_id=turn_id)
    bus.emit("tool.result", {"job_id": "j", "name": "read_workspace", "status": "error",
                             "summary": "no such workspace"},
             conversation_id=conversation, turn_id=turn_id)
    turns.fail(turn_id, "empty_reply", "nothing came back", retryable=True)
    row = _history_turn(conversation, turn_id)
    assert row["status"] == "failed"
    assert [b["name"] for b in row["assistant_message"]["blocks"] if b["type"] == "tool_call"] \
        == ["read_workspace"]


# ── Documents keep the version their turn produced ───────────────────────────
def test_an_older_turn_keeps_the_document_version_it_made(conversation):
    """After a revision, turn 1's card redrew at v2 — the transcript rewrote
    what the first turn had produced."""
    t1 = turns.create_turn(conversation, "draft it")["turn_id"]
    ws = workspaces.create("markdown", "Offsite agenda", {"agenda.md": "v1"}, origin_turn_id=t1)
    turns.complete(t1, "Drafted.")
    t2 = turns.create_turn(conversation, "revise it")["turn_id"]
    workspaces.update(ws["workspace_id"], {"agenda.md": "v2"}, turn_id=t2)
    turns.complete(t2, "Revised.")

    assert [w["turn_version"] for w in workspaces.for_turn(t1)] == [1]
    assert [w["turn_version"] for w in workspaces.for_turn(t2)] == [2]


# ── Search reads what chats and documents say ────────────────────────────────
def test_search_finds_words_inside_replies_and_documents(conversation):
    t = turns.create_turn(conversation, "plan a day in Kyoto")["turn_id"]
    turns.complete(t, "Start at Fushimi Inari before the crowds.")
    workspaces.create("markdown", "Offsite agenda", {"a.md": "Roadmap review at 3pm"}, origin_turn_id=t)

    hits = turns.search_conversations("fushimi")
    assert any(h["id"] == conversation and "Fushimi" in h["snippet"] for h in hits)
    assert any(d["title"] == "Offsite agenda" for d in workspaces.search("roadmap"))
    assert turns.search_conversations("%") == [] or all("%" in (h["snippet"] + h["title"])
                                                         for h in turns.search_conversations("%"))


# ── Archived elsewhere, then written in ──────────────────────────────────────
def test_writing_in_an_archived_conversation_brings_it_back(conversation):
    turns.archive_conversation(conversation, True)
    turns.create_turn(conversation, "still here?")
    listed = [c["id"] for c in turns.list_conversations()]
    assert conversation in listed, "the conversation stayed hidden with new content in it"


# ── Incognito is never offered memory ────────────────────────────────────────
def test_incognito_is_not_offered_the_memory_tools():
    """Offered anyway, `remember` refused with "incognito" and a small model
    retried it eight times, until the step limit ended the turn."""
    listed = registry.describe_for_prompt(exclude_persistent=True)
    for name in ("remember", "forget_memory"):
        assert registry.get(name).persistent
        assert f'<tool name="{name}">' not in listed


# ── The Tools page does not call typing into a window "low risk" ─────────────
@windows_only
def test_desktop_tools_that_act_are_shown_as_high_risk():
    for name in ("type_into", "click_at", "press_keys"):
        risk, note = registry.shown_risk(registry.get(name))
        assert risk == "high" and note
        # Still gated by the control_window grant, not a prompt per keystroke.
        assert registry.get(name).danger == "low"
    assert registry.shown_risk(registry.get("read_window"))[0] == "low"


# ── The tool loop ────────────────────────────────────────────────────────────
@pytest.fixture
def two_steps():
    tunables.set_many({"tools.max_steps": 2})
    yield
    tunables.reset("tools.max_steps")


def _recall(q: str) -> str:
    return f'<tool name="recall_memory">\n{{"query": "{q}"}}\n</tool>'


def test_the_step_limit_ends_with_an_answer_and_a_notice(scripted, events, conversation, two_steps):
    """A capped turn used to end on "[Stopped: too many tool steps in one
    turn.]" as its whole reply, stored as completed, with no Retry."""
    scripted(_recall("a"), _recall("b"), _recall("c"), "From what I found: nothing saved about that.")
    turn_id = run_turn(conversation, "what do you know about me?")
    assert wait_for_turn(turn_id) == "completed"

    row = _history_turn(conversation, turn_id)
    text = row["assistant_message"]["text"]
    assert "[Stopped" not in text and "From what I found" in text
    notices = [b for b in row["assistant_message"]["blocks"] if b["type"] == "notice"]
    assert [n["code"] for n in notices] == ["step_limit"]
    assert [e["payload"]["code"] for e in events.of_kind("turn.notice", turn_id)] == ["step_limit"]


def test_the_step_limit_with_no_answer_is_a_retryable_failure(scripted, conversation, two_steps):
    scripted(_recall("a"), _recall("b"), _recall("c"), _recall("d"))
    turn_id = run_turn(conversation, "loop forever")
    assert wait_for_turn(turn_id) == "failed"
    error = _history_turn(conversation, turn_id)["error"]
    assert error["code"] == "step_limit" and error["retryable"] is True


def test_an_identical_side_effect_is_not_run_twice(scripted, events, conversation):
    """qwen3.5:0.8b ran the same create_workspace seven times — seven identical
    documents — and the same run_python eight."""
    call = '<tool name="remember">\n{"text": "Prefers green tea."}\n</tool>'
    scripted(call, call, call, "Saved that you prefer green tea.")
    turn_id = run_turn(conversation, "remember I prefer green tea")
    assert wait_for_turn(turn_id) == "completed"

    ran = [e for e in events.of_kind("tool.call", turn_id) if e["payload"]["name"] == "remember"]
    assert len(ran) == 1, f"remember ran {len(ran)} times"
    row = _history_turn(conversation, turn_id)
    assert "green tea" in row["assistant_message"]["text"]
    assert [b["code"] for b in row["assistant_message"]["blocks"] if b["type"] == "notice"] == ["repeating"]


def test_the_internal_workspace_marker_never_reaches_the_reply(scripted, conversation):
    scripted('Updated the agenda.\n\n[workspace ws_01a0d38b43e67000af731bcc513bd704 '
             '"Offsite Agenda" (markdown, v2) — 1 file stored]')
    turn_id = run_turn(conversation, "update it")
    assert wait_for_turn(turn_id) == "completed"
    text = _history_turn(conversation, turn_id)["assistant_message"]["text"]
    assert text == "Updated the agenda."


# ── Preferences that change are caught against memory ────────────────────────
def test_a_changed_preference_disagrees_with_memory(conversation):
    from primnox2.cognition import session as session_context
    from primnox2.memory import service as memory

    memory.remember("Budget is 200 USD per day", category="personal")
    try:
        turn_id = turns.create_turn(conversation, "Change of plan: my budget is now 120 USD per day, not 200.")["turn_id"]
        turns.complete(turn_id, "Got it — 120 USD per day.")
        ctx = session_context.for_conversation(conversation)
        assert any("120 USD per day" in f["text"] for f in ctx.working_facts)
        found = ctx.contradictions(memory.live())
        assert any("200 USD" in c["memory_text"] for c in found)
        assert session_context.extract_stated_facts("my code is broken again") == []
    finally:
        for m in memory.live():
            if m["text"] == "Budget is 200 USD per day":
                memory.forget(m["id"])


# ── A file a tool makes is announced on its turn ─────────────────────────────
def test_a_file_made_during_a_turn_is_announced_on_that_turn(events, conversation):
    """A PDF run_python had just made showed nowhere — not on the reply, not in
    Files — until the chat was reopened: `asset.ready` named no turn, and the
    client drops a conversation event that names none."""
    from conftest import wait_until
    from primnox2.assets import service as assets

    turn_id = turns.create_turn(conversation, "make a report")["turn_id"]
    made = assets.ingest_bytes(b"%PDF-1.4 fe-hunt report", "report.pdf", source="tool_output",
                               conversation_id=conversation, turn_id=turn_id)
    wait_until(lambda: any(e["payload"].get("asset_id") == made["id"]
                           for e in events.of_kind("asset.ready", turn_id)),
               what="asset.ready on the turn that made the file")

    # The same bytes made again, by a later turn, are announced on THAT turn.
    later = turns.create_turn(conversation, "make it again")["turn_id"]
    assets.ingest_bytes(b"%PDF-1.4 fe-hunt report", "report.pdf", source="tool_output",
                        conversation_id=conversation, turn_id=later)
    assert any(e["payload"].get("asset_id") == made["id"] for e in events.of_kind("asset.ready", later))


def test_a_web_step_keeps_its_links_for_a_reopened_chat(conversation):
    """Tracker 1.15: reopened, a chat lost the pages its search found, so its
    sources list and the reply's link previews were empty."""
    turn_id = turns.create_turn(conversation, "look it up")["turn_id"]
    emit = lambda kind, payload: bus.emit(kind, payload, conversation_id=conversation, turn_id=turn_id)
    emit("tool.call", {"job_id": "j", "name": "web_search", "arguments": {"query": "x"}})
    links = [{"title": f"T{i}", "url": f"https://e{i}.example/p", "snippet": "s" * 500} for i in range(14)]
    links.insert(1, {"title": "no url"})
    links.insert(2, "not a dict")
    emit("tool.result", {"job_id": "j", "name": "web_search", "status": "success",
                         "summary": "14 results", "links": links})
    emit("tool.call", {"job_id": "k", "name": "remember", "arguments": {}})
    emit("tool.result", {"job_id": "k", "name": "remember", "status": "success", "summary": "saved"})
    turns.complete(turn_id, "Found it.")

    calls = [b for b in _history_turn(conversation, turn_id)["assistant_message"]["blocks"]
             if b["type"] == "tool_call"]
    kept = calls[0]["links"]
    assert len(kept) == 10, "bounded"
    assert all(l["url"].startswith("https://") for l in kept), "junk entries skipped"
    assert kept[0] == {"title": "T0", "url": "https://e0.example/p", "snippet": "s" * 300 + "…"}
    assert "links" not in calls[1], "a step with no links stores none"
