"""What a careless client or a careless person sends, answered with a reason.

Live probe run, 2026-11-20 (78 odd inputs against one running copy): each of
these was an HTTP 500 — "Internal Server Error" and nothing else — or was
stored as garbage. None needs a model to reproduce.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.assets.service import _extract_text
from primnox2.context import service as context


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def chat(client):
    return client.post("/conversations", json={"title": "careless"}).json()["id"]


# ── chat titles ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("title", [["a"], {"x": 1}, 123, True])
def test_a_title_that_is_not_text_is_refused_with_a_reason(client, title):
    r = client.post("/conversations", json={"title": title})
    assert r.status_code == 400, r.text
    assert "title" in r.json()["detail"].lower()


def test_a_blank_title_becomes_new_chat(client):
    assert client.post("/conversations", json={"title": "   "}).json()["title"] == "New Chat"


def test_a_huge_title_is_kept_to_the_same_length_a_rename_allows(client):
    assert len(client.post("/conversations", json={"title": "a" * 10_000}).json()["title"]) == 200


@pytest.mark.parametrize("title", [5, ["x"], None])
def test_renaming_to_something_that_is_not_text_is_refused(client, chat, title):
    r = client.patch(f"/conversations/{chat}", json={"title": title})
    assert r.status_code == 400, r.text


# ── messages ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text", [42, ["hi"], {"t": "hi"}])
def test_a_message_that_is_not_text_is_refused(client, chat, text):
    r = client.post(f"/conversations/{chat}/turns", json={"text": text})
    assert r.status_code == 400, r.text


def test_a_model_profile_that_is_not_text_is_ignored_not_a_crash(client, chat):
    r = client.post(f"/conversations/{chat}/turns", json={"text": "hi", "model_profile": 5})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("raw", [b"[1, 2]", b'"hi"', b"7"])
def test_a_body_that_is_not_a_json_object_is_refused(client, chat, raw):
    r = client.post(f"/conversations/{chat}/turns", content=raw,
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 400, r.text


# ── settings and courses ─────────────────────────────────────────────────────
@pytest.mark.parametrize("value", ["on", ["privacy.mirror_enabled"], 1])
def test_settings_that_are_not_an_object_are_refused(client, value):
    r = client.patch("/settings", json={"settings": value})
    assert r.status_code == 400, r.text


def test_an_exam_date_past_any_real_calendar_is_refused(client):
    r = client.post("/courses", json={"name": "Bio", "subject": "biology", "exam_at": 10 ** 20})
    assert r.status_code == 400, r.text
    assert "exam" in r.json()["detail"].lower()


# ── text files that aren't plain UTF-8 ───────────────────────────────────────
# A binary file named .txt went to the model as 10 KB of control characters;
# Notepad's "Unicode" (UTF-16) and ANSI saves came out garbled.
def test_a_binary_file_named_txt_gives_no_text_and_says_why(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_bytes(bytes(range(256)) * 40)
    text, meta = _extract_text(path, "text")
    assert not text and meta.get("binary") is True
    block, _, _ = context._render_assets(
        [{"id": "a1", "original_name": "notes.txt", "extracted_text": text,
          "metadata": meta}], 2000)
    assert "not readable text" in block


def test_a_utf16_file_from_notepad_is_read(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_bytes("﻿café meeting at 10\r\n".encode("utf-16-le"))
    text, meta = _extract_text(path, "text")
    assert text.strip() == "café meeting at 10" and not meta.get("binary")


def test_a_windows_ansi_file_is_read(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_bytes("café — résumé".encode("cp1252"))
    assert _extract_text(path, "text")[0] == "café — résumé"


def test_utf8_with_a_bom_loses_the_bom(tmp_path):
    path = tmp_path / "notes.md"
    path.write_bytes("﻿# Notes".encode("utf-8"))
    assert _extract_text(path, "text")[0] == "# Notes"


def test_ordinary_utf8_is_unchanged(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_bytes("plain notes\twith a tab\nनमस्ते\n".encode("utf-8"))   # no CRLF on Windows
    assert _extract_text(path, "text")[0] == "plain notes\twith a tab\nनमस्ते\n"


def test_a_model_name_that_is_not_text_is_refused(client):
    r = client.post("/models/Ollama (local)/model", json={"model": 5})
    assert r.status_code == 400, r.text


# Live chat run, 2026-11-20: in ordinary chats the assistant answered "my code
# word is lark-77, remember it" with "I cannot save that. Memory is off in this
# incognito chat." The memory guide says "an incognito chat saves nothing" and
# nothing said which kind of chat this was; a small model took it as this one.
def test_the_tool_prompt_says_whether_this_chat_is_incognito():
    from primnox2.tools import runtime
    normal = runtime.system_prompt(incognito=False)
    private = runtime.system_prompt(incognito=True)
    assert "This chat is not incognito" in normal and "remember" in normal
    assert "This chat is incognito" in private and "This chat is not incognito" not in private


# ── round 2: folders, memories, a lesson's own value ─────────────────────────
@pytest.mark.parametrize("name", [5, ["a"], {"n": 1}])
def test_a_folder_name_that_is_not_text_is_refused(client, name):
    assert client.post("/folders", json={"name": name}).status_code == 400
    folder = client.post("/folders", json={"name": "School"}).json()["id"]
    assert client.patch(f"/folders/{folder}", json={"name": name}).status_code == 400


def test_editing_a_memory_to_nothing_or_a_number_says_why(client):
    made = client.post("/memories", json={"text": "My test cat is called Miso"}).json()
    for text in ("", "   ", 5):
        r = client.patch(f"/memories/{made['id']}", json={"text": text})
        assert r.status_code == 400, (text, r.text)


def _avl_lesson(client):
    return client.post("/lessons", json={"topic": "AVL rotations", "quick": True}).json()["id"]


@pytest.mark.parametrize("value", [True, False])
def test_true_or_false_is_not_a_number_to_add(client, value):
    r = client.post(f"/lessons/{_avl_lesson(client)}/insert", json={"value": value})
    assert r.status_code in (400, 422), r.text


@pytest.mark.parametrize("value", [10 ** 30, "1000000", -10 ** 7])
def test_a_value_too_big_to_draw_is_refused_with_the_range(client, value):
    r = client.post(f"/lessons/{_avl_lesson(client)}/insert", json={"value": value})
    assert r.status_code == 400, r.text
    assert "between" in r.json()["detail"]


def test_an_ordinary_value_still_goes_in(client):
    r = client.post(f"/lessons/{_avl_lesson(client)}/insert", json={"value": " 42 "})
    assert r.status_code == 200, r.text


# Attachment run, 2026-11-20: a file named report.pdf that was not a PDF at all
# was filed as "needs OCR", and the model told the user to run OCR on it —
# which can't help. A file that won't open is reported as damaged.
def test_a_pdf_that_will_not_open_is_damaged_not_a_scan(tmp_path):
    path = tmp_path / "bank-statement.pdf"
    path.write_bytes(b"this is not really a pdf")
    text, meta = _extract_text(path, "pdf")
    assert not text and meta.get("damaged") is True and not meta.get("ocr_required")
    block, _, _ = context._render_assets(
        [{"id": "a1", "original_name": path.name, "extracted_text": text, "metadata": meta}], 2000)
    assert "could not be opened" in block and "OCR" not in block
