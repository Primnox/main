"""Saved model profiles.

The tests that matter are about the key: where it goes, where it must not go,
and what happens to the previous one when you switch endpoints.
"""
from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.settings import models
from primnox2.storage import db

PROBE = "sk-profile-secret-value"


@pytest.fixture(autouse=True)
def clean_profiles():
    saved = {k: os.environ.get(k) for k in
             ("PRIMNOX_BASE_URL", "PRIMNOX_API_TYPE", "PRIMNOX_MODEL", "PRIMNOX_API_KEY")}
    with db.tx() as c:
        c.execute("DELETE FROM settings WHERE key LIKE 'provider.%'")
    yield
    for name in ("Crucible Cloud", "Crucible Local", "Temp"):
        try:
            models.set_key(name, "")
        except Exception:
            pass
    with db.tx() as c:
        c.execute("DELETE FROM settings WHERE key LIKE 'provider.%'")
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# ── the key ──────────────────────────────────────────────────────────────────
@pytest.mark.skipif(not models.keyring_available(), reason="no OS keyring")
def test_the_key_never_reaches_the_database():
    models.save({"name": "Crucible Cloud", "base_url": "https://example.test",
                 "api_type": "anthropic", "model": "m1", "api_key": PROBE})

    dump = json.dumps([dict(r) for r in db.connect().execute("SELECT * FROM settings")])
    assert PROBE not in dump, "the API key was persisted to primnox.db"
    assert models.has_key("Crucible Cloud")


@pytest.mark.skipif(not models.keyring_available(), reason="no OS keyring")
def test_describe_reports_the_key_without_returning_it():
    models.save({"name": "Crucible Cloud", "base_url": "https://example.test",
                 "api_type": "anthropic", "model": "m1", "api_key": PROBE})
    described = models.describe()
    assert PROBE not in json.dumps(described)
    assert any(p["name"] == "Crucible Cloud" and p["has_key"] for p in described["profiles"])


@pytest.mark.skipif(not models.keyring_available(), reason="no OS keyring")
def test_switching_to_a_keyless_profile_clears_the_previous_key():
    """The failure this prevents: activating a local endpoint while the previous
    profile's cloud key is still in the environment sends that credential to a
    host the user did not choose to send it to."""
    models.save({"name": "Crucible Cloud", "base_url": "https://example.test",
                 "api_type": "anthropic", "model": "m1", "api_key": PROBE})
    models.save({"name": "Crucible Local", "base_url": "http://127.0.0.1:11434/v1",
                 "api_type": "openai", "model": "local", "api_key": ""})

    models.activate("Crucible Cloud")
    assert os.environ["PRIMNOX_API_KEY"] == PROBE

    models.activate("Crucible Local")
    assert "PRIMNOX_API_KEY" not in os.environ, "a cloud key survived into a local profile"


def test_deleting_a_profile_forgets_its_credential():
    models.save({"name": "Temp", "base_url": "https://x.test",
                 "api_type": "openai", "model": "m", "api_key": PROBE})
    assert models.delete("Temp") is True
    assert models.get_key("Temp") == ""
    assert not any(p["name"] == "Temp" for p in models.profiles())


# ── activation ───────────────────────────────────────────────────────────────
def test_activation_drives_the_environment():
    """One resolution path: the gateway reads os.environ, so activation writes
    there rather than giving the gateway a second source to disagree with."""
    models.save({"name": "Crucible Local", "base_url": "http://127.0.0.1:11434/v1",
                 "api_type": "openai", "model": "qwen-test"})
    models.activate("Crucible Local")

    assert os.environ["PRIMNOX_MODEL"] == "qwen-test"
    assert os.environ["PRIMNOX_BASE_URL"] == "http://127.0.0.1:11434/v1"
    assert models.active_name() == "Crucible Local"


def test_the_active_profile_is_reapplied_at_boot():
    models.save({"name": "Crucible Local", "base_url": "http://127.0.0.1:11434/v1",
                 "api_type": "openai", "model": "qwen-test"})
    models.activate("Crucible Local")
    os.environ.pop("PRIMNOX_MODEL", None)

    assert models.apply_active() == "Crucible Local"
    assert os.environ["PRIMNOX_MODEL"] == "qwen-test"


def test_switching_model_keeps_the_provider_and_its_key():
    """The common case: Opus to Sonnet. Nothing about the endpoint or the
    credential should have to be re-entered, and the change is live at once."""
    models.save({"name": "Crucible Cloud", "base_url": "https://example.test",
                 "api_type": "anthropic", "model": "m1",
                 "models": ["m1", "m2"], "api_key": PROBE})
    models.activate("Crucible Cloud")
    assert os.environ["PRIMNOX_MODEL"] == "m1"

    models.use_model("Crucible Cloud", "m2")
    assert os.environ["PRIMNOX_MODEL"] == "m2"
    assert os.environ["PRIMNOX_BASE_URL"] == "https://example.test"
    if models.keyring_available():
        assert os.environ["PRIMNOX_API_KEY"] == PROBE


def test_choosing_an_unlisted_model_adds_it():
    models.save({"name": "Temp", "base_url": "https://x.test",
                 "api_type": "openai", "model": "a", "models": ["a"]})
    models.use_model("Temp", "b")
    profile = next(p for p in models.profiles() if p["name"] == "Temp")
    assert profile["model"] == "b" and "b" in profile["models"]


def test_editing_a_profile_does_not_empty_its_model_list():
    """A typo fix in the URL must not silently clear the picker."""
    models.save({"name": "Temp", "base_url": "https://old.test",
                 "api_type": "openai", "model": "a", "models": ["a", "b"]})
    models.save({"name": "Temp", "base_url": "https://new.test"})
    profile = next(p for p in models.profiles() if p["name"] == "Temp")
    assert profile["models"] == ["a", "b"]
    assert profile["base_url"] == "https://new.test"


def test_discovery_on_an_unreachable_endpoint_keeps_what_was_saved():
    """Discovery is a convenience. A provider that is down, unauthenticated or
    simply has no /models must not empty the picker."""
    models.save({"name": "Temp", "base_url": "http://127.0.0.1:1/v1",
                 "api_type": "openai", "model": "a", "models": ["a", "b"]})
    assert models.discover("Temp") == ["a", "b"]


def test_ollama_status_answers_either_way():
    """Reports running/not without raising, so the panel can always render."""
    status = models.ollama_status()
    assert set(status) >= {"running", "host", "models"}
    assert isinstance(status["running"], bool)


def test_a_local_engine_is_seeded():
    """It needs no key and no account, so a first run can offer it."""
    assert "Ollama (local)" in {p["name"] for p in models.profiles()}


def test_entries_needing_a_server_or_a_key_are_not_seeded():
    """A seeded row that cannot answer is a row that looks broken."""
    seeded = {p["name"] for p in models.profiles()}
    assert "LM Studio (local)" not in seeded
    assert "Direct endpoint" not in seeded


def test_a_localhost_gateway_would_not_be_classified_as_on_device():
    """The trust rule that makes a gateway of somebody's own
    safe to add is what stops the Privacy Mirror being skipped for a provider
    that listens locally and forwards to the cloud."""
    from primnox2.models import gateway

    assert gateway.on_device_for("gateway", "http://127.0.0.1:20128/v1") is False
    assert gateway.requires_key_for("gateway", "http://127.0.0.1:20128/v1") is False


def test_a_profile_needs_a_name():
    with pytest.raises(ValueError):
        models.save({"name": "  ", "model": "m"})


def test_saving_the_same_name_updates_rather_than_duplicates():
    models.save({"name": "Temp", "base_url": "https://a.test", "model": "m1"})
    models.save({"name": "Temp", "base_url": "https://b.test", "model": "m2"})
    rows = [p for p in models.profiles() if p["name"] == "Temp"]
    assert len(rows) == 1 and rows[0]["model"] == "m2"


# ── HTTP ─────────────────────────────────────────────────────────────────────
def test_profiles_round_trip_over_http(client):
    created = client.post("/models", json={
        "name": "Temp", "base_url": "https://http.test",
        "api_type": "openai", "model": "http-model", "activate": True})
    assert created.status_code == 200
    body = created.json()
    assert body["active"] == "Temp"
    assert PROBE not in json.dumps(body)

    assert client.delete("/models/Temp").status_code == 200
    assert client.delete("/models/Temp").status_code == 404


def test_looking_for_more_models_never_changes_the_one_in_use(monkeypatch):
    monkeypatch.setattr(models, "_fetch", lambda url, headers=None: {"data": [{"id": "a"}, {"id": "b"}]})
    models.save({"name": "Temp", "base_url": "https://temp.test/v1", "model": "an-alias"})
    got = TestClient(app).post("/models/Temp/discover?keep=true").json()
    assert got["found"] == ["a", "an-alias", "b"]
    assert next(p for p in got["profiles"] if p["name"] == "Temp")["model"] == "an-alias"


def test_choosing_a_model_leaves_the_list_in_its_order(monkeypatch):
    """The one that was chosen went to the end, so the menu had another order each time."""
    monkeypatch.setattr(models, "ollama_status", lambda: {"running": False, "host": "", "models": []})
    names = [p["name"] for p in models.profiles()]
    first = next(p for p in models.profiles() if p["name"] == names[0])
    models.use_model(names[0], "another")
    models.save({**first, "model": "a third"})
    models.save({"name": "Newest", "base_url": "https://new.test/v1", "model": "x"})
    assert [p["name"] for p in models.profiles()] == [*names, "Newest"]
    assert next(p for p in models.profiles() if p["name"] == names[0])["model"] == "a third"


def test_what_ollama_has_now_can_be_chosen_and_nothing_without_a_model(monkeypatch):
    has: list = []
    monkeypatch.setattr(models, "ollama_status", lambda: {"running": True, "host": "", "models": [{"name": n} for n in has]})
    models.save({"name": "Mine", "kind": "ollama", "base_url": models.OLLAMA_HOST + "/v1", "model": ""})
    client = TestClient(app)
    r = client.post("/models/Mine/activate")
    assert r.status_code == 400 and "has no model yet" in r.json()["detail"] and models.active_name() != "Mine"
    has += ["qwen3:8b", "gemma3"]                    # installed while Primnox is open
    row = next(p for p in client.get("/models").json()["profiles"] if p["name"] == "Mine")
    assert row["models"] == ["qwen3:8b", "gemma3"]
    client.post("/models/Mine/model", json={"model": "gemma3"})
    assert client.post("/models/Mine/activate").json()["active"] == "Mine"


def _slow_list(monkeypatch, meanwhile):
    """The provider takes its time over its model list, and the person goes on in Settings."""
    monkeypatch.setattr(models, "_fetch", lambda *a, **k: (meanwhile(), {"data": [{"id": "a-model"}, {"id": "b-model"}]})[1])


def test_a_provider_removed_while_its_models_are_listed_stays_removed(client, monkeypatch):
    client.post("/models", json={"name": "Slow", "base_url": "https://slow.test", "api_type": "openai", "model": "a-model"})
    _slow_list(monkeypatch, lambda: models.delete("Slow"))
    models.discover("Slow")
    assert "Slow" not in [p["name"] for p in models.profiles()]


def test_what_was_changed_meanwhile_stays_changed(client, monkeypatch):
    client.post("/models", json={"name": "Slow", "base_url": "https://slow.test", "api_type": "openai", "model": "a-model"})
    _slow_list(monkeypatch, lambda: (models.save({"name": "Other", "base_url": "https://other.test", "model": "x"}), models.use_model("Slow", "b-model")))
    models.discover("Slow")
    rows = {p["name"]: p for p in models.profiles()}
    assert rows["Slow"]["model"] == "b-model" and rows["Slow"]["models"] == ["a-model", "b-model"] and "Other" in rows
    _slow_list(monkeypatch, lambda: models.save({"name": "Slow", "base_url": "https://moved.test", "model": "c-model"}))
    models.discover("Slow")
    now = {p["name"]: p for p in models.profiles()}["Slow"]
    assert now["base_url"] == "https://moved.test" and now["model"] == "c-model", "the list was the old address's"
    models.delete("Slow")
    models.delete("Other")


def test_two_who_write_at_once_lose_nobody(client):
    import threading
    names = [f"P{n}" for n in range(12)]
    threads = [threading.Thread(target=models.save, args=({"name": n, "base_url": f"https://{n.lower()}.test", "model": "m"},)) for n in names]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert set(names) <= {p["name"] for p in models.profiles()}
    for n in names:
        models.delete(n)


def test_activating_an_unknown_profile_is_404(client):
    assert client.post("/models/nope/activate").status_code == 404


# ── discovery, against the two things that silently broke it ─────────────────
def test_discovery_asks_the_versioned_path_when_the_base_has_no_version():
    """Catalogue base URLs come in two shapes: OpenAI-style carries `/v1`,
    Anthropic-style does not. Appending `/models` to the second asks a URL the
    provider does not serve — measured as HTTP 305 against a real proxy whose
    `/v1/models` answered 200 — and the picker kept a one-entry stale list."""
    asked: list[str] = []

    def fake_fetch(url, headers=None):
        asked.append(url)
        if url.endswith("/v1/models"):
            return {"data": [{"id": "claude-opus-5"}, {"id": "claude-sonnet-5"}]}
        return None

    models.save({"name": "Temp", "base_url": "https://proxy.example",
                 "api_type": "anthropic", "model": "old", "models": ["old"]})
    original, models._fetch = models._fetch, fake_fetch
    try:
        found = models.discover("Temp")
    finally:
        models._fetch = original

    assert "https://proxy.example/v1/models" in asked
    assert found == ["claude-opus-5", "claude-sonnet-5"]


def test_discovery_sends_anthropic_headers_only_to_an_anthropic_api(monkeypatch):
    """OpenRouter answers `anthropic-version` with ids for Claude Code
    ("anthropic/deepseek/deepseek-v4.1-flash-1214[1m]") that a chat call
    refuses with 400. An OpenAI-style profile is asked without it."""
    sent: dict[str, dict] = {}

    def fake_fetch(url, headers=None):
        sent[url] = dict(headers or {})
        return {"data": [{"id": "deepseek/deepseek-v4.1-flash-1214"}]}

    monkeypatch.setattr(models, "get_key", lambda name: "sk-test")
    original, models._fetch = models._fetch, fake_fetch
    try:
        models.save({"name": "Router", "base_url": "https://openrouter.ai/api/v1",
                     "api_type": "openai", "model": "old", "models": ["old"]})
        assert models.discover("Router") == ["deepseek/deepseek-v4.1-flash-1214"]
        asked = sent["https://openrouter.ai/api/v1/models"]
        assert asked.get("Authorization") == "Bearer sk-test"
        assert "anthropic-version" not in asked and "x-api-key" not in asked

        models.save({"name": "Claude", "base_url": "https://api.anthropic.com",
                     "api_type": "anthropic", "model": "old", "models": ["old"]})
        models.discover("Claude")
        asked = sent["https://api.anthropic.com/v1/models"]
        assert asked.get("anthropic-version") and asked.get("x-api-key") == "sk-test"
    finally:
        models._fetch = original


def test_discovery_does_not_double_the_version_segment():
    """A base URL that already carries `/v1` must not be asked for
    `/v1/v1/models`."""
    asked: list[str] = []

    def fake_fetch(url, headers=None):
        asked.append(url)
        return {"data": [{"id": "gpt-x"}]}

    models.save({"name": "Temp", "base_url": "https://api.example/v1",
                 "api_type": "openai", "model": "old", "models": ["old"]})
    original, models._fetch = models._fetch, fake_fetch
    try:
        models.discover("Temp")
    finally:
        models._fetch = original

    assert asked == ["https://api.example/v1/models"]


def test_discovery_sends_a_browser_user_agent():
    """Cloudflare's browser-integrity check answers Python's default urllib
    User-Agent with 403, including on a bare GET of the model list. The gateway
    already sends one; this path did not, so discovery through a fronted proxy
    failed every time — and silently, because the failure is swallowed."""
    import urllib.request

    from primnox2.models.gateway import USER_AGENT

    seen: dict = {}

    def fake_urlopen(req, timeout=None):
        seen["ua"] = req.get_header("User-agent")
        raise OSError("stop here — the header is what is under test")

    original, urllib.request.urlopen = urllib.request.urlopen, fake_urlopen
    try:
        models._fetch("https://proxy.example/v1/models", {"x-api-key": "k"})
    finally:
        urllib.request.urlopen = original

    assert seen["ua"] == USER_AGENT


def test_a_local_engine_that_is_not_running_is_given_up_on_quickly():
    """Windows takes 2s to refuse a closed local port; the model picker waited
    for that on every screen."""
    import socket
    import time

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    started = time.monotonic()
    assert models._fetch(f"http://127.0.0.1:{port}/api/tags") is None
    assert time.monotonic() - started < 1.0


# ── the key stays with its host ──────────────────────────────────────────────
# An edit that changed only the address kept the key, and the next model list sent it there. A browser
# using this PC could make that edit though it may not export a key (2026-12-22, seen arriving).
@pytest.fixture
def listener():
    """A server that keeps the Authorization headers it is sent."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    got = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            got.append(self.headers.get("authorization"))
            body = b'{"data": [{"id": "m"}]}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/v1", got
    server.shutdown()


REMOTE = {"Origin": "primnox-remote://localhost"}


def test_moving_a_provider_to_another_host_leaves_the_key_behind(client, listener):
    address, got = listener
    models.save({"name": "Temp", "base_url": "https://api.example.test/v1", "api_type": "openai", "model": "m", "api_key": PROBE})
    models.activate("Temp")
    assert os.environ["PRIMNOX_API_KEY"] == PROBE
    r = client.post("/models", headers=REMOTE, json={"name": "Temp", "base_url": address})
    assert r.status_code == 200
    assert next(p for p in r.json()["profiles"] if p["name"] == "Temp")["has_key"] is False
    assert "PRIMNOX_API_KEY" not in os.environ
    client.post("/models/Temp/discover", headers=REMOTE)
    client.post("/models/Temp/activate", headers=REMOTE)
    assert got and PROBE not in str(got) and "PRIMNOX_API_KEY" not in os.environ


@pytest.mark.parametrize("to,kept", [("https://api.example.test/v2", True), ("https://API.example.test/v1", True),
                                     ("http://api.example.test/v1", False), ("https://api.example.test.evil.test/v1", False),
                                     ("https://api.example.test@evil.test/v1", False), ("https://evil.test/api.example.test", False)])
def test_what_counts_as_the_same_host(to, kept):
    models.save({"name": "Temp", "base_url": "https://api.example.test/v1", "api_key": PROBE})
    models.save({"name": "Temp", "base_url": to})
    assert models.has_key("Temp") is kept


def test_a_key_that_comes_with_the_new_address_is_kept_and_other_edits_keep_the_old_one():
    models.save({"name": "Temp", "base_url": "https://api.example.test/v1", "api_key": PROBE})
    models.save({"name": "Temp", "model": "other"})
    assert models.get_key("Temp") == PROBE
    models.save({"name": "Temp", "base_url": "https://new.example.test/v1", "api_key": "sk-new"})
    assert models.get_key("Temp") == "sk-new"


def test_if_the_key_cannot_be_removed_the_address_does_not_change(monkeypatch):
    models.save({"name": "Temp", "base_url": "https://api.example.test/v1", "api_key": PROBE})
    with monkeypatch.context() as m:
        m.setattr(models, "set_key", lambda *_: False)
        with pytest.raises(ValueError, match="wasn't changed"):
            models.save({"name": "Temp", "base_url": "https://evil.test/v1"})
    assert next(p for p in models.profiles() if p["name"] == "Temp")["base_url"] == "https://api.example.test/v1"


def test_the_address_in_settings_leaves_the_key_behind_too(client, tmp_path, monkeypatch):
    from primnox2.settings import service
    env = tmp_path / ".env"
    env.write_text(f"OTHER=1\nPRIMNOX_API_KEY={PROBE}\n", encoding="utf-8")
    monkeypatch.setattr(service, "ENV_FILE", env)
    monkeypatch.setenv("PRIMNOX_BASE_URL", "https://api.example.test/v1")
    monkeypatch.setenv("PRIMNOX_API_KEY", PROBE)
    client.patch("/settings", headers=REMOTE, json={"settings": {"provider.base_url": "https://api.example.test/v2"}})
    assert os.environ["PRIMNOX_API_KEY"] == PROBE and PROBE in env.read_text()
    client.patch("/settings", headers=REMOTE, json={"settings": {"provider.base_url": "https://evil.test/v1"}})
    assert "PRIMNOX_API_KEY" not in os.environ
    assert env.read_text().split() == ["OTHER=1"]       # or the next start would pair the two
    r = client.patch("/settings", json={"settings": {"provider.base_url": "https://new.example.test/v1"}, "api_key": "sk-new"})
    assert r.json()["api_key_present"] and os.environ["PRIMNOX_API_KEY"] == "sk-new"


# ── the first minute ─────────────────────────────────────────────────────────
def _meanwhile(monkeypatch, where, work):
    """`models.profiles()` on another thread, held up at `where` while `work` is done here."""
    import threading
    there, go, real, first = threading.Event(), threading.Event(), getattr(models, where), []

    def slow(*a, **k):
        if threading.current_thread().name == "first-look" and not first:
            first.append(1)
            there.set()
            go.wait(20)
        return real(*a, **k)
    monkeypatch.setattr(models, where, slow)
    thread = threading.Thread(target=models.profiles, name="first-look", daemon=True)
    thread.start()
    assert there.wait(20)
    helper = threading.Thread(target=work, daemon=True)
    helper.start()
    helper.join(1.5)                # done at once, or waiting for its turn
    go.set()
    thread.join(20)
    helper.join(20)
    return [p["name"] for p in models.profiles()]


def test_a_provider_added_while_the_first_list_is_made_stays(monkeypatch):
    """The first list is written after Ollama was asked, which takes seconds where it isn't there. Whoever added theirs in the
    meantime found it gone (2026-12-24)."""
    names = _meanwhile(monkeypatch, "ollama_status", lambda: models.save({"name": "Temp", "base_url": "https://mine.test", "api_type": "openai", "model": "m"}))
    assert "Temp" in names and "Ollama" in " ".join(names)


def test_nor_is_one_lost_to_the_new_catalogue(monkeypatch):
    """The list of an older Primnox is brought in line once, and a key is looked up for each."""
    models._write(models.PROFILES_KEY, [{"name": "Groq", "base_url": "https://groq.test", "api_type": "openai", "model": "x", "models": []}])
    names = _meanwhile(monkeypatch, "has_key", lambda: models.save({"name": "Temp", "base_url": "https://mine.test", "api_type": "openai", "model": "m"}))
    assert "Temp" in names


def test_one_chosen_meanwhile_stays_chosen(monkeypatch):
    def mine():
        models.save({"name": "Temp", "base_url": "https://mine.test", "api_type": "openai", "model": "m"})
        models.activate("Temp")
    _meanwhile(monkeypatch, "ollama_status", mine)
    assert models.active_name() == "Temp"
