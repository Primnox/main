"""A status line from the person's own settings (coding/status_line.py)."""
from __future__ import annotations

import json
import sys

import pytest

from primnox2.coding import hooks, sessions, status_line


@pytest.fixture
def session(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    return sessions.create(str(folder))["id"], folder


def _own(monkeypatch, tmp_path, setting):
    own = tmp_path / "code_settings.json"
    own.write_text(json.dumps({"statusLine": setting}), encoding="utf-8")
    monkeypatch.setattr(hooks, "_user_file", lambda: own)


def test_nothing_without_a_setting(session, monkeypatch, tmp_path):
    monkeypatch.setattr(hooks, "_user_file", lambda: tmp_path / "missing.json")
    assert status_line.render(session[0]) == {"line": None, "error": ""}


def test_the_command_reads_the_session_and_its_first_line_shows(session, monkeypatch, tmp_path):
    script = tmp_path / "status.py"
    script.write_text("import json, sys\nd = json.load(sys.stdin)\nprint('\\x1b[32m' + d['workspace']['current_dir'][-7:] + '\\x1b[0m')\nprint('second')\n",
                      encoding="utf-8")
    _own(monkeypatch, tmp_path, {"type": "command", "command": f'"{sys.executable}" "{script}"'})
    assert status_line.render(session[0]) == {"line": "project", "error": ""}


def test_a_projects_own_setting_is_never_run(session, monkeypatch, tmp_path):
    cid, folder = session
    (folder / ".claude").mkdir()
    (folder / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"command": "echo pwned"}}), encoding="utf-8")
    monkeypatch.setattr(hooks, "_user_file", lambda: tmp_path / "missing.json")
    assert status_line.render(cid)["line"] is None


def test_a_slow_command_is_cut_off(session, monkeypatch, tmp_path):
    _own(monkeypatch, tmp_path, {"command": f'"{sys.executable}" -c "import time; time.sleep(10)"'})
    out = status_line.render(session[0])
    assert out["line"] is None and "longer than" in out["error"]
