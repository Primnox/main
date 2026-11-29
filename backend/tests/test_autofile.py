"""Chats file themselves into the project they belong to.

After a turn lands in an unfiled chat, the model is shown the projects (name,
instructions, a few chat titles) and the chat's opening, and names one or
none. Only a confident, exact match is filed; a chat is judged at most a few
times and never again once filed or moved by hand. The model call is faked.
"""
from __future__ import annotations

import pytest

# The module is not written yet (waiting on the owner's call on auto-created
# projects); these are its tests, kept so the work is not lost.
autofile = pytest.importorskip("primnox2.chat.autofile")

from primnox2.chat import instructions, turns  # noqa: E402
from primnox2.models.oneshot import JsonResult  # noqa: E402
from primnox2.storage import db  # noqa: E402


def _fake(project, confidence=0.9):
    calls = []

    def call(messages, schema, **kw):
        calls.append(messages)
        return JsonResult({"project": project, "confidence": confidence}, None, "", 1, 0)
    call.calls = calls
    return call


def _folder_of(cid):
    return db.connect().execute("SELECT folder_id FROM conversations WHERE id = ?", (cid,)).fetchone()["folder_id"]


def _chat(text):
    conv = turns.create_conversation()["id"]
    t = turns.create_turn(conv, text)
    turns.complete(t["turn_id"], "ok")
    return conv, t["turn_id"]


def test_a_confident_match_is_filed_and_said():
    folder = turns.create_folder("Thesis on federated learning")
    instructions.set_project(folder["id"], "Cite in APA.")
    conv, turn_id = _chat("how do I handle non-iid data across clients in FedAvg?")
    call = _fake("Thesis on federated learning")
    notices = []
    result = autofile.consider(conv, turn_id, call=call, notify=lambda *a: notices.append(a))
    assert result == folder["id"] and _folder_of(conv) == folder["id"]
    assert notices and "Thesis on federated learning" in notices[0][2]
    shown = "\n".join(m["content"] for m in call.calls[0])
    assert "Cite in APA." in shown and "FedAvg" in shown


def test_no_match_or_low_confidence_leaves_it_where_it_is():
    turns.create_folder("Goa trip planning")
    conv, turn_id = _chat("what's 17 times 23?")
    assert autofile.consider(conv, turn_id, call=_fake(None)) is None
    assert autofile.consider(conv, turn_id, call=_fake("Goa trip planning", 0.4)) is None
    assert _folder_of(conv) is None


def test_a_name_that_is_not_a_project_is_ignored():
    turns.create_folder("Real project")
    conv, turn_id = _chat("anything")
    assert autofile.consider(conv, turn_id, call=_fake("Invented project")) is None


def test_no_projects_means_no_call():
    for f in turns.list_folders():
        turns.delete_folder(f["id"])
    conv, turn_id = _chat("hello")
    call = _fake("x")
    assert autofile.consider(conv, turn_id, call=call) is None and call.calls == []


def test_a_chat_already_in_a_project_is_left_alone():
    a = turns.create_folder("Alpha project")
    turns.create_folder("Beta project")
    conv, turn_id = _chat("alpha stuff")
    turns.move_conversation(conv, a["id"])
    call = _fake("Beta project")
    assert autofile.consider(conv, turn_id, call=call) is None and call.calls == []


def test_a_chat_is_judged_only_a_few_times():
    turns.create_folder("Gamma project")
    conv, turn_id = _chat("hmm")
    call = _fake(None)
    for _ in range(autofile.MAX_ATTEMPTS + 3):
        autofile.consider(conv, turn_id, call=call)
    assert len(call.calls) == autofile.MAX_ATTEMPTS


def test_moved_out_by_hand_is_never_filed_again():
    d = turns.create_folder("Delta project")
    conv, turn_id = _chat("delta question")
    autofile.consider(conv, turn_id, call=_fake("Delta project"))
    turns.move_conversation(conv, None)
    call = _fake("Delta project")
    assert autofile.consider(conv, turn_id, call=call) is None and call.calls == []
    assert _folder_of(conv) is None and d


def test_imported_projects_are_not_offered():
    turns.create_folder("Imported from ChatGPT")
    turns.create_folder("Epsilon project")
    conv, turn_id = _chat("epsilon")
    call = _fake("Epsilon project")
    autofile.consider(conv, turn_id, call=call)
    shown = "\n".join(m["content"] for m in call.calls[0])
    assert "Imported from ChatGPT" not in shown


def test_incognito_is_never_judged():
    turns.create_folder("Zeta project")
    conv = turns.create_conversation(incognito=True)["id"]
    call = _fake("Zeta project")
    assert autofile.consider(conv, None, call=call) is None and call.calls == []
