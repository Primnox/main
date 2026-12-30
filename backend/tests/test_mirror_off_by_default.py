"""The Privacy Mirror is off until somebody asks for it, and says so when a picture is sent with it on (2026-12-30)."""
import json
import sqlite3

import pytest

from primnox2.models import gateway, parts
from primnox2.privacy import mirror
from primnox2.settings import service as settings
from primnox2.storage import db

PIC = [{"mime": "image/png", "data": "iVBORw0KGgo=", "name": "shop.png"}]


@pytest.fixture(autouse=True)
def nothing_said(monkeypatch, tmp_path):
    monkeypatch.setenv("PRIMNOX2_MODELS", str(tmp_path))
    monkeypatch.delenv("PRIMNOX2_PRIVACY_MIRROR", raising=False)
    yield
    with db.tx() as c:
        c.execute("DELETE FROM settings WHERE key = 'privacy.mirror_enabled'")


def test_it_is_off_until_somebody_asks_for_it():
    assert not settings.mirror_on() and settings.describe()["defaults"]["privacy.mirror_enabled"] == "off"
    parts.write("mirror", True)                                     # ticked in Setup
    assert settings.mirror_on() and settings.describe()["defaults"]["privacy.mirror_enabled"] == "on"
    settings.set_many({"privacy.mirror_enabled": "off"})            # and switched off since
    assert not settings.mirror_on()


def test_off_the_words_go_as_they_are():
    said = [{"role": "user", "content": "Write to priya@example.com", "images": PIC}]
    assert gateway._scrub_outbound(said) == (None, said)


def test_who_had_it_keeps_it():
    """It was on by itself, and nothing was stored of that."""
    old = sqlite3.connect(":memory:")
    old.row_factory = sqlite3.Row
    db._m019_keep_the_mirror_on(old)                                # a new database: no tables yet
    old.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at INTEGER NOT NULL)")
    db._m019_keep_the_mirror_on(old)
    assert json.loads(old.execute("SELECT value FROM settings").fetchone()["value"]) == "on"
    old.execute("UPDATE settings SET value = '\"off\"'")             # who had switched it off isn't asked again
    db._m019_keep_the_mirror_on(old)
    assert json.loads(old.execute("SELECT value FROM settings").fetchone()["value"]) == "off"
    assert not db.connect().execute("SELECT 1 FROM settings WHERE key = 'privacy.mirror_enabled'").fetchone()


def test_switched_on_its_model_is_fetched_at_once(monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client, fetched = TestClient(app), []
    monkeypatch.setattr(mirror, "switched_on", lambda: fetched.append(1))
    client.patch("/settings", json={"settings": {"privacy.mirror_enabled": "off"}})
    assert not fetched
    client.patch("/settings", json={"settings": {"privacy.mirror_enabled": "on"}})
    assert fetched


class Sees:
    base_url, is_local, requires_key, api_key = "https://api.anthropic.com", False, False, "k"

    def __init__(self):
        self.got = []

    def stream(self, messages, model=None, usage=None, **_kw):
        self.got.append(messages)
        yield "A bakery."


@pytest.mark.parametrize("on, local, model, sent", [
    (True, False, "claude-sonnet-5-5", False), (False, False, "claude-sonnet-5-5", True),
    (True, True, "claude-sonnet-5-5", True)])
def test_a_picture_with_the_mirror_on_is_an_error_that_says_what_to_do(monkeypatch, on, local, model, sent):
    provider = Sees()
    provider.is_local = local
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, model))
    settings.set_many({"privacy.mirror_enabled": "on" if on else "off"})
    asked = [{"role": "user", "content": "What is this?", "images": PIC}]
    if not sent:
        with pytest.raises(gateway.MirrorHidesPictures, match="Switch it off in Settings"):
            list(gateway.stream_completion(asked))
        assert not provider.got
        return
    assert list(gateway.stream_completion(asked)) == ["A bakery."]
    assert provider.got[0][0]["images"] == PIC


def test_what_a_tool_saw_or_a_model_that_only_reads_words_is_no_error():
    settings.set_many({"privacy.mirror_enabled": "on"})
    gateway._refuse_pictures([{"role": "user", "content": "x", "images": PIC, "pictured": "page.png"}], Sees.base_url, "claude-sonnet-5-5")
    gateway._refuse_pictures([{"role": "user", "content": "x", "images": PIC}], "https://api.groq.com/openai/v1", "llama-3.3-70b")
    with pytest.raises(gateway.MirrorHidesPictures):
        gateway._refuse_pictures([{"role": "user", "content": "x", "images": PIC}], Sees.base_url, "claude-sonnet-5-5")
