"""A Code session's requests go out as they are; a chat's, and memory's reading, still pass the Privacy Mirror
(the owner's decision, 2026-12-22)."""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.coding import sessions
from primnox2.models import gateway
from primnox2.privacy import mirror

pytestmark = pytest.mark.usefixtures("mirror_on")

MAIL = "priya.sharma@example.com"
ASK = [{"role": "system", "content": "rules"}, {"role": "user", "content": f"write to {MAIL}", "images": [{"mime": "image/png", "data": "AA"}]}]


@pytest.fixture
def hosted(monkeypatch):
    class Hosted:
        name, base_url, api_key, is_local, sent = "hosted", "https://models.example.test/v1", "k", False, None

        def stream(self, messages, model=None, usage=None, **_kw):
            self.sent = messages
            yield "ok"
    provider = Hosted()
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, "m"))
    return provider


def reaches(provider, conversation) -> str:
    with gateway.conversation(conversation):
        assert "".join(gateway.stream_completion([dict(m) for m in ASK])) == "ok"
    return provider.sent[-1]


def test_code_goes_as_it_is_and_a_chat_does_not(hosted, tmp_path):
    code = reaches(hosted, sessions.create(str(tmp_path), mode="auto")["id"])
    assert MAIL in code["content"] and code["images"]
    chat = reaches(hosted, turns.create_conversation("chat")["id"])
    assert MAIL not in chat["content"] and "images" not in chat


@pytest.mark.parametrize("conversation", ["", None, "conv_gone"])
def test_what_is_not_known_to_be_code_is_scrubbed(hosted, conversation):
    assert MAIL not in reaches(hosted, conversation)["content"]


def test_so_is_a_code_session_that_cannot_be_looked_up(hosted, tmp_path, monkeypatch):
    cid = sessions.create(str(tmp_path), mode="auto")["id"]

    def broken(_cid):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(sessions, "folder_for", broken)
    assert MAIL not in reaches(hosted, cid)["content"]


def test_memory_reading_a_code_session_still_passes_it(tmp_path, monkeypatch):
    monkeypatch.setattr(mirror, "_pipeline", None)
    with gateway.conversation(sessions.create(str(tmp_path), mode="auto")["id"]):
        assert MAIL not in gateway._scrub_outbound([dict(m) for m in ASK])[1][-1]["content"]
