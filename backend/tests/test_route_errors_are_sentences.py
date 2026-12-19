"""A route's error `detail` is shown to the person as-is, so it is a sentence:
never an OSError's "[Errno 13] …" text, and never an HTTP 500 for a typo."""
import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.coding import routes as code_routes
from primnox2.coding import tools as code_tools


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(code_routes, "_session_folder", lambda _id: tmp_path)
    return TestClient(app)


@pytest.mark.parametrize("exc, says", [
    (PermissionError(13, "Permission denied", "C:\\work\\CLAUDE.md"), "isn't allowed"),
    (FileNotFoundError(2, "No such file", "C:\\gone"), "isn't there any more"),
    (OSError(5, "Access is denied"), "couldn't read or write"),
])
def test_a_file_error_is_a_sentence(client, monkeypatch, exc, says):
    def fail(*_a, **_k):
        raise exc

    monkeypatch.setattr(code_tools, "remember", fail)
    r = client.post("/code/sessions/s1/remember", json={"text": "use pnpm"})
    assert r.status_code == 400
    detail = r.json()["detail"]
    assert says in detail and "Errno" not in detail and "C:\\" not in detail


def test_our_own_sentence_passes_through(client, monkeypatch):
    def fail(*_a, **_k):
        raise ValueError("Write something to remember first.")

    monkeypatch.setattr(code_tools, "remember", fail)
    r = client.post("/code/sessions/s1/remember", json={"text": ""})
    assert r.json()["detail"] == "Write something to remember first."


@pytest.mark.parametrize("version", ["two", None, [1]])
def test_a_workspace_version_that_is_not_a_number_is_not_a_500(version):
    r = TestClient(app).post("/workspaces/w1/revert", json={"version": version})
    assert r.status_code == 400 and r.json()["detail"] == "Pick a version number to restore."
