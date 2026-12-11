"""A file over the limit is refused before it is read."""
from fastapi.testclient import TestClient

from primnox2 import app as server
from primnox2.assets import service as assets


def test_an_oversized_upload_is_refused_and_nothing_is_stored(monkeypatch):
    monkeypatch.setattr(server, "MAX_UPLOAD_BYTES", 10)
    stored = []
    monkeypatch.setattr(assets, "ingest_bytes", lambda *a, **k: stored.append(a) or {"asset_id": "x"})
    client = TestClient(server.app, base_url="http://127.0.0.1")
    reply = client.post("/assets", files={"file": ("big.txt", b"x" * 11)})
    assert reply.status_code == 413, reply.text
    assert not stored
