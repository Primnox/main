"""The routes behind the Project setup dialog, over HTTP: each answers with the
fields the frontend's types (frontend/src/lib/crs.ts) read."""
from __future__ import annotations

import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.coding import hooks, schedules


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@e", "PATH": __import__("os").environ["PATH"]})


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    schedules.stop()


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("def f():\n    return 1\n")
    (root / ".primnox").mkdir()
    (root / ".primnox" / "settings.json").write_text(json.dumps({
        "permissions": {"allow": ["Bash(npm test)"], "deny": ["Bash(rm -rf *)"]},
        "hooks": {"PostToolUse": [{"matcher": "Edit", "hooks": [{"type": "command", "command": "echo hi"}]}]},
    }))
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"demo": {"command": "demo-server", "args": ["--x"]}}}))
    (root / ".primnox" / "agents").mkdir()
    (root / ".primnox" / "agents" / "reviewer.md").write_text(
        "---\nname: reviewer\ndescription: Reviews code\ntools: code_read, code_search, NotATool\n---\nReview it.\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "init")
    yield root
    hooks.revoke(root)


def _session(client, folder, **extra):
    r = client.post("/code/sessions", json={"folder": str(folder), **extra})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_hooks_route_shape_and_trust(client, project):
    sid = _session(client, project)
    data = client.get(f"/code/sessions/{sid}/hooks").json()
    assert set(data) >= {"deny", "allow", "hooks", "waiting"}
    assert "Bash(rm -rf *)" in data["deny"]
    assert data["allow"] == [] and data["hooks"] == []
    assert data["waiting"]["allow"] == ["Bash(npm test)"]
    hook = data["waiting"]["hooks"][0]
    assert {"event", "matcher", "command", "source"} <= set(hook)
    assert hook["source"] == ".primnox/settings.json"

    data = client.post(f"/code/sessions/{sid}/hooks/trust").json()
    assert data["waiting"] is None and data["allow"] == ["Bash(npm test)"] and len(data["hooks"]) == 1
    data = client.delete(f"/code/sessions/{sid}/hooks/trust").json()
    assert data["waiting"] is not None


def test_mcp_route_shape(client, project):
    sid = _session(client, project)
    data = client.get(f"/code/sessions/{sid}/mcp").json()
    assert set(data) >= {"servers", "waiting"}
    assert data["waiting"] and {"name", "type", "target"} <= set(data["waiting"][0])
    assert data["waiting"][0]["name"] == "demo"


def test_agents_route_shape(client, project):
    sid = _session(client, project)
    agents = client.get(f"/code/sessions/{sid}/agents").json()["agents"]
    a = next(a for a in agents if a["name"] == "reviewer")
    assert {"name", "description", "tools", "acts", "source", "unknown_tools"} <= set(a)
    assert a["acts"] is False and "NotATool" in a["unknown_tools"]


def test_memory_route_round_trip(client, project):
    sid = _session(client, project)
    mem = client.get(f"/code/sessions/{sid}/memory", params={"scope": "project"}).json()
    assert {"scope", "file", "path", "exists", "text"} <= set(mem)
    saved = client.put(f"/code/sessions/{sid}/memory", json={"scope": "project", "text": "Use pytest.\n"}).json()
    assert saved["exists"] and saved["text"] == "Use pytest.\n"
    assert client.put(f"/code/sessions/{sid}/memory", json={"scope": "nope", "text": "x"}).status_code == 400


def test_schedules_route_shape(client, project):
    sid = _session(client, project)
    made = client.post(f"/code/sessions/{sid}/schedules", json={"prompt": "run tests", "every": "15m", "until": "PASS"})
    assert made.status_code == 200, made.text
    row = made.json()
    assert {"id", "prompt", "kind", "every_s", "until", "times_left", "enabled", "runs", "last_status", "ended"} <= set(row)
    assert row["every_s"] == 900
    rows = client.get(f"/code/sessions/{sid}/schedules").json()["schedules"]
    assert [r["id"] for r in rows] == [row["id"]]
    assert client.patch(f"/code/schedules/{row['id']}", json={"enabled": False}).json()["enabled"] is False
    assert client.post(f"/code/sessions/{sid}/schedules", json={"prompt": "x", "every": "10s"}).status_code == 400
    assert client.delete(f"/code/schedules/{row['id']}").status_code == 200
    assert client.get(f"/code/sessions/{sid}/schedules").json()["schedules"] == []


def test_worktree_and_usage_shape(client, project):
    sid = _session(client, project)
    assert client.get(f"/code/sessions/{sid}/worktree").json()["worktree"] is None
    usage = client.get(f"/code/sessions/{sid}/usage").json()
    assert {"requests", "input_tokens", "output_tokens", "model_calls", "tool_calls", "models"} <= set(usage)

    wsid = _session(client, project, worktree=True, worktree_name="feature")
    wt = client.get(f"/code/sessions/{wsid}/worktree").json()["worktree"]
    assert {"branch", "folder", "main_folder", "main_branch", "ahead", "behind", "dirty"} <= set(wt)
    assert wt["main_branch"] == "main" and wt["ahead"] == 0 and wt["dirty"] is False


def test_plugins_route_shape(client, tmp_path):
    src = tmp_path / "plug"
    (src / ".claude-plugin").mkdir(parents=True)
    (src / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "demo-plug", "version": "1.0"}))
    (src / "commands").mkdir()
    (src / "commands" / "hello.md").write_text("Say hello.\n")
    try:
        r = client.post("/code/plugins", json={"source": str(src)})
        assert r.status_code == 200, r.text
        p = r.json()
        assert {"name", "source", "enabled", "version", "description", "folder", "contents"} <= set(p)
        assert p["enabled"] is False and p["contents"]["commands"] == ["hello"]
        assert client.patch("/code/plugins/demo-plug", json={"enabled": True}).json()["enabled"] is True
        names = [x["name"] for x in client.get("/code/plugins").json()["plugins"]]
        assert "demo-plug" in names
    finally:
        client.delete("/code/plugins/demo-plug")
