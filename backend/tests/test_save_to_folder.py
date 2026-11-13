"""Getting a file Primnox made out of the sandbox and into the user's folders.

Sandbox output stays in the sandbox's own folder by design, and the run card
listed it: that was as far as a generated report could get. Launch-video gap 5
("final artifact lands on desktop"): a "Save to…" action on the file, and a
`save_file` step in change_files for the model, both on change_files' terms —
only the known folders, never over an existing file.

The known folders are Windows' (SHGetKnownFolderPath); here they are pointed
at temporary folders, so the rules are checked on every platform. The real
folders are covered by test_computer_files.py on Windows.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.assets import service as assets
from primnox2.tools import builtins, files
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id=None)


@pytest.fixture
def folders(tmp_path, monkeypatch):
    known = {name: tmp_path / name.capitalize() for name in files._KNOWN}
    for path in known.values():
        path.mkdir()
    monkeypatch.setattr(files, "roots", lambda: {k: Path(v) for k, v in known.items()})
    monkeypatch.setattr(files, "available", lambda: True)
    return known


@pytest.fixture
def report():
    return assets.ingest_bytes(b"%PDF-1.4 quarterly", "Q3 report.pdf", source="tool_output")


def test_the_button_saves_into_the_folder_under_the_files_own_name(folders, report):
    shown = files.save_asset(report["id"], "desktop")
    saved = folders["desktop"] / "Q3 report.pdf"
    assert saved.read_bytes() == b"%PDF-1.4 quarterly" and shown == "Desktop\\Q3 report.pdf"


def test_a_name_already_taken_gets_a_number_and_nothing_is_overwritten(folders, report):
    (folders["documents"] / "Q3 report.pdf").write_bytes(b"the user's own")
    (folders["documents"] / "Q3 report (2).pdf").write_bytes(b"also theirs")
    assert files.save_asset(report["id"], "documents") == "Documents\\Q3 report (3).pdf"
    assert (folders["documents"] / "Q3 report.pdf").read_bytes() == b"the user's own"
    assert (folders["documents"] / "Q3 report (2).pdf").read_bytes() == b"also theirs"


@pytest.mark.parametrize("folder", ["", "system32", "../.."])
def test_only_the_known_folders(folders, report, folder):
    with pytest.raises(files.Refused):
        files.save_asset(report["id"], folder)


def test_a_file_that_is_not_there_is_said_so(folders):
    with pytest.raises(files.Refused, match="no file"):
        files.save_asset("asset_missing", "desktop")


def test_the_model_saves_through_a_plan_that_names_the_file(folders, report):
    steps = [{"op": "make_folder", "path": "Documents/Reports"},
             {"op": "save_file", "asset_id": report["id"], "path": "Documents/Reports"}]
    card = files._describe_plan({"steps": steps})
    assert "Save Q3 report.pdf (made by Primnox) as Documents" in card
    result = files._change_files({"steps": steps}, CTX)
    assert result["status"] == "success", result
    assert (folders["documents"] / "Reports" / "Q3 report.pdf").read_bytes() == b"%PDF-1.4 quarterly"


def test_the_models_plan_refuses_to_overwrite(folders, report):
    (folders["desktop"] / "Q3 report.pdf").write_bytes(b"theirs")
    result = files._change_files({"steps": [{"op": "save_file", "asset_id": report["id"],
                                             "path": "Desktop"}]}, CTX)
    assert result["status"] == "error" and "never overwritten" in result["output"]
    assert (folders["desktop"] / "Q3 report.pdf").read_bytes() == b"theirs"


def test_the_route_saves_and_explains_a_refusal(folders, report):
    client = TestClient(app)
    ok = client.post(f"/assets/{report['id']}/save", json={"folder": "downloads"})
    assert ok.status_code == 200 and ok.json() == {"saved": "Downloads\\Q3 report.pdf"}
    bad = client.post(f"/assets/{report['id']}/save", json={"folder": "C:/Windows"})
    assert bad.status_code == 400 and "Desktop" in bad.json()["detail"]


def test_the_route_says_where_it_works_when_the_folders_are_not_there(monkeypatch, report):
    monkeypatch.setattr(files, "available", lambda: False)
    response = TestClient(app).post(f"/assets/{report['id']}/save", json={"folder": "desktop"})
    assert response.status_code == 501 and "Windows" in response.json()["detail"]


def test_a_run_tells_the_model_how_to_save_what_it_made(monkeypatch, report):
    monkeypatch.setattr(builtins.manager, "execute", lambda **_: {
        "ok": True, "stdout": "done\n", "stderr": "", "exit_code": 0, "execution_id": "ex_1",
        "changes": {"created": ["Q3 report.pdf"]},
        "artifacts": [{"asset_id": report["id"], "name": "Q3 report.pdf"}]})
    result = builtins._execute_code("python", "print('done')", CTX, "safe")
    assert '"op": "save_file"' in result["summary"] and f"Q3 report.pdf = {report['id']}" in result["summary"]
