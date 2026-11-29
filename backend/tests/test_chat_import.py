"""Bring your chats: import a ChatGPT or Claude data export.

Both export a zip with conversations.json. ChatGPT's is a tree of messages
(edits and regenerations are branches); the import follows the branch the
user last saw (`current_node`). Claude's is a flat list. Everything is
synthetic here.
"""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from primnox2.chat import importer, turns
from primnox2.context import service as context


def _chatgpt_export(n: int = 1, title: str = "Trip to Goa") -> list[dict]:
    out = []
    for k in range(n):
        out.append({
            "id": f"cg-{title}-{k}",
            "title": f"{title} {k}" if n > 1 else title,
            "create_time": 1_700_000_000.0 + k,
            "update_time": 1_700_000_500.0 + k,
            "current_node": "a2",
            "mapping": {
                "root": {"id": "root", "message": None, "parent": None, "children": ["sys"]},
                "sys": {"id": "sys", "parent": "root", "children": ["u1"],
                        "message": {"author": {"role": "system"}, "content": {"content_type": "text", "parts": [""]},
                                    "metadata": {"is_visually_hidden_from_conversation": True}}},
                "u1": {"id": "u1", "parent": "sys", "children": ["a1"],
                       "message": {"author": {"role": "user"}, "create_time": 1_700_000_010.0,
                                   "content": {"content_type": "text", "parts": ["best beaches in Goa?"]}}},
                "a1": {"id": "a1", "parent": "u1", "children": ["u2", "u2-old"],
                       "message": {"author": {"role": "assistant"}, "create_time": 1_700_000_020.0,
                                   "content": {"content_type": "text", "parts": ["Palolem and Agonda."]}}},
                "u2-old": {"id": "u2-old", "parent": "a1", "children": [],
                           "message": {"author": {"role": "user"},
                                       "content": {"content_type": "text", "parts": ["an abandoned branch"]}}},
                "u2": {"id": "u2", "parent": "a1", "children": ["a2"],
                       "message": {"author": {"role": "user"}, "create_time": 1_700_000_030.0,
                                   "content": {"content_type": "multimodal_text",
                                               "parts": [{"asset_pointer": "file-service://x"}, "and in the north?"]}}},
                "a2": {"id": "a2", "parent": "u2", "children": [],
                       "message": {"author": {"role": "assistant"}, "create_time": 1_700_000_040.0,
                                   "content": {"content_type": "text", "parts": ["Morjim and Ashwem."]}}},
            },
        })
    return out


def _claude_export(uuid: str = "cl-1") -> list[dict]:
    return [{
        "uuid": uuid,
        "name": "Hostel budget",
        "created_at": "2024-03-01T10:00:00.000000Z",
        "updated_at": "2024-03-01T10:05:00.000000Z",
        "chat_messages": [
            {"uuid": "m1", "sender": "human", "text": "Monthly budget for a hostel in Pune?",
             "content": [{"type": "text", "text": "Monthly budget for a hostel in Pune?"}],
             "created_at": "2024-03-01T10:00:00.000000Z"},
            {"uuid": "m2", "sender": "assistant", "text": "",
             "content": [{"type": "text", "text": "About 12,000 rupees."},
                         {"type": "tool_use", "name": "web_search", "input": {}}],
             "created_at": "2024-03-01T10:01:00.000000Z"},
            {"uuid": "m3", "sender": "human", "text": "Without food?", "content": [],
             "created_at": "2024-03-01T10:02:00.000000Z"},
            {"uuid": "m4", "sender": "assistant", "text": "About 7,000.", "content": [],
             "created_at": "2024-03-01T10:03:00.000000Z"},
        ],
    }]


def _zip(conversations: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("conversations.json", json.dumps(conversations))
        z.writestr("user.json", "{}")
    return buf.getvalue()


def test_chatgpt_export_follows_the_branch_the_user_last_saw():
    result = importer.import_export(io.BytesIO(_zip(_chatgpt_export())))
    assert result["source"] == "chatgpt" and result["imported"] == 1
    conv_id = result["conversation_ids"][0]
    history = turns.get_history(conv_id)
    assert [t["user_message"]["text"] for t in history] == ["best beaches in Goa?", "and in the north?"]
    assert [t["assistant_message"]["text"] for t in history] == ["Palolem and Agonda.", "Morjim and Ashwem."]
    assert all(t["status"] == "completed" for t in history)
    assert history[0]["user_message"]["created_at"] == 1_700_000_010_000


def test_claude_export_reads_text_blocks_and_skips_tool_use():
    result = importer.import_export(io.BytesIO(_zip(_claude_export())))
    assert result["source"] == "claude" and result["imported"] == 1
    history = turns.get_history(result["conversation_ids"][0])
    assert history[0]["assistant_message"]["text"] == "About 12,000 rupees."
    assert history[1]["user_message"]["text"] == "Without food?"


def test_imported_chats_land_in_a_project_with_their_titles():
    result = importer.import_export(io.BytesIO(_zip(_claude_export(uuid="cl-project"))))
    folder = next(f for f in turns.list_folders() if f["id"] == result["folder_id"])
    assert folder["name"] == "Imported from Claude"
    from primnox2.storage import db
    row = db.connect().execute("SELECT title, folder_id FROM conversations WHERE id = ?",
                               (result["conversation_ids"][0],)).fetchone()
    assert row["title"] == "Hostel budget" and row["folder_id"] == result["folder_id"]


def test_importing_the_same_export_twice_skips_what_is_already_here():
    data = _zip(_chatgpt_export(n=3, title="Twice"))
    first = importer.import_export(io.BytesIO(data))
    second = importer.import_export(io.BytesIO(data))
    assert first["imported"] == 3
    assert second["imported"] == 0 and second["already_imported"] == 3


def test_an_imported_chat_continues_with_its_history_in_context():
    result = importer.import_export(io.BytesIO(_zip(_chatgpt_export(title="Continue"))))
    conv_id = result["conversation_ids"][0]
    texts = [m["content"] for m in context.build(conv_id, "and the south?").messages if m["role"] != "system"]
    assert "Morjim and Ashwem." in texts


def test_a_bare_conversations_json_is_accepted_too():
    raw = json.dumps(_claude_export(uuid="cl-bare")).encode()
    assert importer.import_export(io.BytesIO(raw))["source"] == "claude"


@pytest.mark.parametrize("payload", [b"not a zip or json", b"{}", b"[]"])
def test_something_that_is_not_an_export_is_refused_with_a_reason(payload):
    with pytest.raises(ValueError):
        importer.import_export(io.BytesIO(payload))


def test_a_zip_without_conversations_json_is_refused():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("other.txt", "x")
    with pytest.raises(ValueError, match="conversations.json"):
        importer.import_export(io.BytesIO(buf.getvalue()))


def test_api_imports_an_upload():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    with TestClient(app) as c:
        r = c.post("/import/conversations",
                   files={"file": ("export.zip", _zip(_chatgpt_export(title="Via API")), "application/zip")})
        assert r.status_code == 200, r.text
        assert r.json()["imported"] == 1
        bad = c.post("/import/conversations", files={"file": ("x.txt", b"hello", "text/plain")})
        assert bad.status_code == 400


def test_imported_user_messages_are_queued_for_memory(monkeypatch):
    from primnox2.memory import capture
    queued = []
    monkeypatch.setattr(capture, "submit_imported", lambda cid, msgs, **kw: queued.append((cid, msgs)))
    result = importer.import_export(io.BytesIO(_zip(_claude_export(uuid="cl-memory"))))
    assert queued == [(result["conversation_ids"][0], ["Monthly budget for a hostel in Pune?", "Without food?"])]
