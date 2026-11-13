"""The beta with no PyTorch models: Privacy Mirror says it runs on patterns and
loads nothing, and voice stays on the computer. A recording goes to a cloud
speech service only when Whisper is missing AND the user named one.

The cloud speech service is faked at httpx, so these say what is sent and how
each answer and failure is read, not whether a provider is up.
"""
from __future__ import annotations

import json

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.privacy import mirror
from primnox2.settings import service as settings_service
from primnox2.voice import cloud, engines, router

SECOND = np.zeros(16000, dtype=np.float32)


@pytest.fixture(autouse=True)
def no_local_speech(monkeypatch):
    """Whisper missing, so the cloud path is the one under test."""
    monkeypatch.setattr(engines.engine("whisper"), "available", lambda: False)
    for name in ("PRIMNOX2_VOICE_CLOUD_URL", "PRIMNOX2_VOICE_CLOUD_KEY", "PRIMNOX2_VOICE_CLOUD_MODEL",
                 "PRIMNOX2_VOICE_CLOUD_PROTOCOL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("PRIMNOX_API_TYPE", "openai")
    monkeypatch.setenv("PRIMNOX_BASE_URL", "https://chat.example.com/v1")
    monkeypatch.setenv("PRIMNOX_API_KEY", "chat-key")


def fake_post(monkeypatch, status=200, body=None):
    sent: list[dict] = []

    def post(url, headers=None, data=None, files=None, json=None, timeout=None):
        sent.append({"url": url, "headers": headers, "data": data, "files": files, "json": json})
        request = httpx.Request("POST", url)
        return httpx.Response(status, json=body or {}, request=request)
    monkeypatch.setattr(cloud.httpx, "post", post)
    return sent


@pytest.fixture
def named(monkeypatch):
    """The user named their chat provider as the speech service."""
    monkeypatch.setenv("PRIMNOX2_VOICE_CLOUD_URL", "https://chat.example.com/v1")


def test_a_recording_goes_nowhere_unless_a_speech_service_is_named(monkeypatch):
    sent = fake_post(monkeypatch, body={"text": "hello"})
    assert not engines.engine("cloud").available() and cloud.settings()["url"] == ""
    with pytest.raises(router.VoiceError, match="isn't installed"):
        router.transcribe(SECOND)
    assert sent == []


def test_named_it_uses_the_chat_providers_key_unless_given_one(named):
    s = cloud.settings()
    assert (s["url"], s["key"], s["shared"], s["model"], s["protocol"]) == \
        ("https://chat.example.com/v1", "chat-key", True, "whisper-1", "transcriptions")


def test_a_speech_service_of_its_own_uses_its_own_key(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_VOICE_CLOUD_URL", "https://api.groq.com/openai/v1/")
    monkeypatch.setenv("PRIMNOX2_VOICE_CLOUD_KEY", "groq-key")
    s = cloud.settings()
    assert (s["url"], s["key"], s["shared"]) == ("https://api.groq.com/openai/v1", "groq-key", False)


def test_speech_to_text_sends_the_recording_and_reads_the_language(monkeypatch, named):
    sent = fake_post(monkeypatch, body={"text": "नमस्ते, आज की बैठक कब है?", "language": "hindi"})
    heard = router.transcribe(SECOND)
    assert sent[0]["url"] == "https://chat.example.com/v1/audio/transcriptions"
    assert sent[0]["headers"]["Authorization"] == "Bearer chat-key"
    assert sent[0]["data"]["model"] == "whisper-1" and sent[0]["data"]["response_format"] == "verbose_json"
    assert sent[0]["files"]["file"][1][:4] == b"RIFF"                  # a WAV
    assert (heard.engine, heard.language, heard.uncertain) == ("cloud", "hi", False)
    assert heard.text.startswith("नमस्ते")


def test_a_language_picked_is_sent_and_kept(monkeypatch, named):
    sent = fake_post(monkeypatch, body={"text": "வணக்கம்"})
    heard = router.transcribe(SECOND, "ta")
    assert sent[0]["data"]["language"] == "ta" and (heard.language, heard.picked) == ("ta", True)


def test_no_language_from_the_service_is_read_from_the_script_and_said_as_unsure(monkeypatch, named):
    fake_post(monkeypatch, body={"text": "வணக்கம் எப்படி இருக்கீங்க"})
    heard = router.transcribe(SECOND)
    assert (heard.language, heard.uncertain) == ("ta", True)


def test_a_chat_model_that_hears_audio(monkeypatch, named):
    monkeypatch.setenv("PRIMNOX2_VOICE_CLOUD_PROTOCOL", "chat-audio")
    monkeypatch.setenv("PRIMNOX2_VOICE_CLOUD_MODEL", "gemini-3.8-flash")
    reply = {"choices": [{"message": {"content": '```json\n{"language": "en", "text": "Remind me at six."}\n```'}}]}
    sent = fake_post(monkeypatch, body=reply)
    heard = router.transcribe(SECOND)
    part = sent[0]["json"]["messages"][1]["content"][0]
    assert sent[0]["url"].endswith("/chat/completions") and part["type"] == "input_audio"
    assert (heard.text, heard.language) == ("Remind me at six.", "en")


@pytest.mark.parametrize("status, says", [
    (404, "doesn't offer speech recognition"),     # APInex, measured 2026-11-13
    (401, "check its key"),
    (402, "needs credit"),
    (502, "couldn't transcribe that"),
])
def test_a_service_that_cannot_says_why(monkeypatch, named, status, says):
    fake_post(monkeypatch, status=status)
    with pytest.raises(router.VoiceError, match=says):
        router.transcribe(SECOND)


def test_status_says_the_cloud_is_in_use_and_there_are_no_live_captions(named):
    st = router.status()
    assert st["engines"]["cloud"]["in_use"] and st["engines"]["cloud"]["host"] == "chat.example.com"
    assert st["live"] is False
    assert all(lang["recognised"] for lang in st["languages"])


def test_privacy_mirror_says_patterns_only_and_loads_nothing(monkeypatch):
    monkeypatch.setattr(mirror, "included", lambda: False)
    monkeypatch.setattr(mirror, "_load_model", lambda: pytest.fail("a model was loaded"))
    mirror._ensure_model_loading()
    assert mirror.model_status() == "not_included"
    assert "§EMAIL_1§" in mirror.ScrubSession().scrub("write to ada@example.com")


def test_the_speech_key_is_kept_in_env_not_the_database(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_service, "ENV_FILE", tmp_path / ".env")
    monkeypatch.delenv("PRIMNOX2_VOICE_CLOUD_KEY", raising=False)
    client = TestClient(app)
    body = client.patch("/settings", json={"settings": {"voice.cloud_url": "https://api.groq.com/openai/v1",
                                                       "voice.cloud_protocol": "transcriptions"},
                                          "voice_cloud_key": "groq-key"}).json()
    try:
        assert body["voice_cloud_key_present"] is True and not body.get("rejected")
        assert "PRIMNOX2_VOICE_CLOUD_KEY=groq-key" in (tmp_path / ".env").read_text()
        assert "groq-key" not in json.dumps(body["stored"])
        assert cloud.settings()["key"] == "groq-key"
    finally:
        client.patch("/settings", json={"settings": {"voice.cloud_url": ""}, "voice_cloud_key": ""})
        monkeypatch.delenv("PRIMNOX2_VOICE_CLOUD_URL", raising=False)
