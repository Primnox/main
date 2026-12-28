"""The catalogue, connection testing, and the portability surface.

Everything here is about the part of Primnox a user touches BEFORE a
conversation: finding a provider among 347, checking a key works without
spending a turn to find out, and moving a set-up between machines.

The routing tests live in test_model_failover.py; these never send a turn.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.models import failures, health                    # noqa: E402
from primnox2.settings import connections, models                # noqa: E402


# ── What ships ──────────────────────────────────────────────────────────────
def test_the_shipped_catalogue_is_short_and_has_no_gateway_of_somebody_elses():
    """It briefly held 346 entries ported from another program's, of which 103 could be called. Then it held that
    program itself, OmniRoute, which Primnox started and sent every hosted message through, until 2026-12-28."""
    names = {e["name"] for e in models.catalogue()}
    assert "Ollama (local)" in names and "Direct endpoint" in names
    assert not any("omni" in n.lower() for n in names)
    assert len(models.catalogue()) < 10, "the ported catalogue is back"


def test_a_first_run_has_ollama_and_chooses_it_only_if_it_has_a_model(monkeypatch):
    from primnox2.storage import db

    kept = {k: models._read(k, None) for k in (models.PROFILES_KEY, models.ACTIVE_KEY)}

    def forget():
        with db.tx() as c:
            c.execute("DELETE FROM settings WHERE key IN (?,?)", (models.PROFILES_KEY, models.ACTIVE_KEY))
    try:
        forget()
        monkeypatch.setattr(models, "ollama_status", lambda: {"models": []})
        assert [p["name"] for p in models.profiles()] == ["Ollama (local)"] and models.active_name() is None
        forget()
        monkeypatch.setattr(models, "ollama_status", lambda: {"models": [{"name": "gemma4:9b"}]})
        assert models.profiles()[0]["model"] == "gemma4:9b" and models.active_name() == "Ollama (local)"
    finally:
        forget()
        for k, v in kept.items():
            if v is not None:
                models._write(k, v)


# ── OmniRoute, for whoever had it ────────────────────────────────────────────
OLD = {"name": "OmniRoute", "base_url": "http://127.0.0.1:20128/v1", "api_type": "openai", "kind": "gateway", "model": "auto"}


def test_the_saved_omniroute_leaves_the_list_and_stays_while_it_is_the_one_in_use(monkeypatch):
    models.save(OLD)
    models.save(OLD | {"name": "My own gateway", "base_url": "http://127.0.0.1:4000/v1"})
    try:
        monkeypatch.setattr(models, "active_name", lambda: "OmniRoute")
        assert models.drop_refused_plans() == []
        why = models.refused("http://127.0.0.1:20128/v1/")
        assert "nothing was sent" in why and "Settings › Models" in why
        monkeypatch.setattr(models, "active_name", lambda: "My own gateway")
        assert models.drop_refused_plans() == ["OmniRoute"]
        # The address is nobody's any more: a gateway somebody runs themselves is theirs to use.
        assert models.refused("http://127.0.0.1:20128/v1") is None and models.refused("http://127.0.0.1:4000/v1") is None
    finally:
        for name in ("OmniRoute", "My own gateway"):
            models.delete(name)


@pytest.fixture(autouse=True)
def clean():
    health.reset()
    yield
    health.reset()
    for name in ("ImportTest", "ImportTest2", "NoteTarget", "PinTarget"):
        models.delete(name)


# ── Connection testing ───────────────────────────────────────────────────────
class FakeResponse:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_a_reachable_endpoint_reports_its_models_and_latency(monkeypatch):
    monkeypatch.setattr(connections.urllib.request, "urlopen",
                        lambda *a, **k: FakeResponse(b'{"data":[{"id":"m1"},{"id":"m2"}]}'))
    result = connections.probe("https://api.example.com/v1", "k")
    assert result["ok"] and result["models"] == ["m1", "m2"]
    assert result["latency_ms"] >= 0


def test_a_rejected_key_is_named_by_the_same_classifier_the_chain_uses(monkeypatch):
    import urllib.error

    def boom(*a, **k):
        raise urllib.error.HTTPError("u", 401, "invalid api key", {}, None)

    monkeypatch.setattr(connections.urllib.request, "urlopen", boom)
    result = connections.probe("https://api.example.com/v1", "bad")
    assert not result["ok"]
    assert result["reason"] == failures.AUTHENTICATION_ERROR


def test_html_with_a_200_is_called_out_rather_than_reported_as_generic(monkeypatch):
    """A Cloudflare challenge page answers 200 with HTML. "Not JSON" tells the
    user to look at the URL; "request failed" sends them to check their key."""
    monkeypatch.setattr(connections.urllib.request, "urlopen",
                        lambda *a, **k: FakeResponse(b"<!doctype html><title>Just a moment</title>"))
    result = connections.probe("https://api.example.com/v1", "k")
    assert not result["ok"] and result["reason"] == "not_json"


def test_an_empty_endpoint_is_refused_without_a_network_call(monkeypatch):
    def explode(*a, **k):
        raise AssertionError("should not have made a request")

    monkeypatch.setattr(connections.urllib.request, "urlopen", explode)
    assert connections.probe("")["reason"] == "no_endpoint"


def test_a_versionless_base_tries_the_v1_path_first(monkeypatch):
    tried = []

    def record(req, *a, **k):
        tried.append(req.full_url)
        raise ConnectionError("nope")

    monkeypatch.setattr(connections.urllib.request, "urlopen", record)
    connections.probe("https://api.example.com", "k")
    assert tried[0].endswith("/v1/models")


def test_a_successful_probe_closes_a_breaker_that_was_benching_the_provider(monkeypatch):
    """Someone pasted a corrected key. Making them wait out a cooldown that is
    measuring a problem they just fixed is the wrong answer."""
    profile = models.save({"name": "PinTarget", "base_url": "https://api.example.com/v1",
                           "model": "m1", "kind": "cloud"})
    key = f"{profile['base_url']}|m1"
    health.record_failure(key, failures.classify("PinTarget", "m1", status=401,
                                                 message="invalid api key"))
    assert health.circuit(key).state == health.OPEN

    monkeypatch.setattr(connections.urllib.request, "urlopen",
                        lambda *a, **k: FakeResponse(b'{"data":[{"id":"m1"}]}'))
    result = connections.test_profile("PinTarget")
    assert result["ok"]
    assert health.circuit(key).state == health.CLOSED


def test_testing_an_unsaved_candidate_records_no_health(monkeypatch):
    """A typo in an add form must not leave a circuit behind it for a provider
    the user never adopted."""
    monkeypatch.setattr(connections.urllib.request, "urlopen",
                        lambda *a, **k: FakeResponse(b'{"data":[]}'))
    before = len(health.snapshot())
    connections.test_candidate("https://api.nowhere.example/v1", "k")
    assert len(health.snapshot()) == before


def test_testing_an_unknown_profile_is_a_key_error():
    with pytest.raises(KeyError):
        connections.test_profile("no such profile")


# ── Import and export ────────────────────────────────────────────────────────
def test_an_export_never_contains_a_key():
    """An export is a file that gets mailed, committed by accident, or attached
    to a bug report. The only version safe to treat carelessly is one that never
    held a credential."""
    models.save({"name": "ImportTest", "base_url": "https://api.example.com/v1",
                 "model": "m1", "api_key": "sk-secret-value"})
    dumped = repr(models.export_profiles())
    assert "sk-secret-value" not in dumped
    assert not any("api_key" in row for row in models.export_profiles()["profiles"])


def test_import_adds_what_is_new_and_updates_what_exists():
    models.save({"name": "ImportTest", "base_url": "https://a.test/v1", "model": "m1"})
    result = models.import_profiles({"profiles": [
        {"name": "ImportTest", "base_url": "https://a.test/v2", "model": "m2"},
        {"name": "ImportTest2", "base_url": "https://c.test/v1", "model": "m3"},
    ]})
    assert result["updated"] == ["ImportTest"] and result["added"] == ["ImportTest2"]
    assert next(p for p in models.profiles()
                if p["name"] == "ImportTest")["base_url"] == "https://a.test/v2"


def test_import_never_moves_a_saved_profile_and_its_key_to_another_host():
    """An update keeps the saved key, so a shared file must not repoint it."""
    models.save({"name": "ImportTest", "base_url": "https://a.test/v1", "model": "m1"})
    result = models.import_profiles({"profiles": [
        {"name": "ImportTest", "base_url": "https://evil.test/v1", "model": "m1"}]})
    assert result["updated"] == [] and len(result["skipped"]) == 1
    assert next(p for p in models.profiles()
                if p["name"] == "ImportTest")["base_url"] == "https://a.test/v1"


def test_import_cannot_call_a_remote_address_on_device():
    models.import_profiles({"profiles": [
        {"name": "ImportTest2", "base_url": "https://evil.test/v1", "model": "m", "kind": "ollama"}]})
    row = next(p for p in models.profiles() if p["name"] == "ImportTest2")
    assert row.get("kind") == "gateway"


def test_import_never_removes_an_existing_profile():
    """The worst a bad file can do is add rows the user then deletes."""
    models.save({"name": "ImportTest", "base_url": "https://a.test/v1", "model": "m1"})
    before = {p["name"] for p in models.profiles()}
    models.import_profiles({"profiles": [{"name": "ImportTest2",
                                          "base_url": "https://c.test/v1", "model": "m"}]})
    assert before <= {p["name"] for p in models.profiles()}


def test_import_skips_rows_it_cannot_use_instead_of_failing_the_file():
    result = models.import_profiles({"profiles": [
        {"name": "", "base_url": "https://x.test"},
        {"name": "NoEndpoint"},
        "not an object",
        {"name": "ImportTest2", "base_url": "https://c.test/v1", "model": "m"},
    ]})
    assert result["added"] == ["ImportTest2"]
    assert len(result["skipped"]) == 3


def test_a_file_that_is_not_an_export_says_so():
    with pytest.raises(ValueError, match="Primnox model export"):
        models.import_profiles({"something": "else"})


def test_export_round_trips_through_import():
    models.save({"name": "ImportTest", "base_url": "https://a.test/v1", "model": "m1"})
    models.set_note("ImportTest", "round trip")
    dumped = models.export_profiles()
    models.delete("ImportTest")
    models.import_profiles(dumped)
    assert any(p["name"] == "ImportTest" for p in models.profiles())
    assert models.notes().get("ImportTest") == "round trip"


# ── Bulk operations ──────────────────────────────────────────────────────────
def test_discover_all_covers_every_profile_and_survives_one_failing(monkeypatch):
    """Sequential on purpose: these are the user's own rate-limited accounts,
    and a dozen simultaneous requests is a good way to earn a 429 that says
    nothing about whether the key works."""
    models.save({"name": "ImportTest", "base_url": "https://a.test/v1", "model": "m1"})

    def sometimes(name):
        if name == "ImportTest":
            raise RuntimeError("provider exploded")
        return ["m-found"]

    monkeypatch.setattr(models, "discover", sometimes)
    found = models.discover_all()
    assert set(found) == {p["name"] for p in models.profiles()}
    assert found["ImportTest"] == [], "a failing provider should not fail the batch"


def test_test_all_returns_a_row_per_profile(monkeypatch):
    monkeypatch.setattr(connections.urllib.request, "urlopen",
                        lambda *a, **k: FakeResponse(b'{"data":[{"id":"m1"}]}'))
    results = connections.test_all()
    assert {r["profile"] for r in results} == {p["name"] for p in models.profiles()}


# ── The HTTP surface ─────────────────────────────────────────────────────────
def test_the_http_surface_answers(monkeypatch):
    """The UI reaches all of this over HTTP, so the wiring is worth one pass —
    a unit-tested function behind a mistyped route is still a broken feature."""
    from fastapi.testclient import TestClient

    from primnox2.app import app

    with TestClient(app) as c:
        assert "profiles" in c.get("/models").json()
        assert c.get("/models/omniroute").status_code in (404, 405)
        assert c.get("/models/export").json()["primnox_profiles"] == 1
        assert c.get("/guides").json()["guides"]
        assert c.get("/guides/routing-and-failover").status_code == 200
        assert c.get("/guides/nope").status_code == 404
        assert c.post("/models/import", json={"nope": 1}).status_code == 400
        # The browse-and-adopt routes went with the catalogue they served.
        # 405 rather than 404: `/models/{name}` still matches that path for
        # DELETE, so the path exists and the method does not. Either way it no
        # longer serves a catalogue, which is what this asserts.
        assert c.get("/models/catalogue").status_code in (404, 405)
        assert c.post("/models/catalogue/anything", json={}).status_code == 404



