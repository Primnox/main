"""MCP servers: a real stdio server, started, listed, called, removed.

tests/fixtures/mcp_probe_server.py is a two-tool server built on the SDK.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from primnox2.integrations import mcp as mcp_servers  # noqa: E402
from primnox2.tools import registry, runtime  # noqa: E402
from primnox2.tools.registry import ToolContext  # noqa: E402

PROBE = str(Path(__file__).parent / "fixtures" / "mcp_probe_server.py")


@pytest.fixture
def probe():
    server = mcp_servers.add_server({"name": "Probe Box", "command": sys.executable, "args": [PROBE]})
    yield server
    try:
        mcp_servers.remove_server(server["id"])
    except KeyError:
        pass


def test_a_server_connects_and_its_tools_become_primnox_tools(probe):
    assert probe["status"] == "connected", probe["error"]
    assert set(probe["tools"]) == {"mcp_probe_box_add", "mcp_probe_box_fail_loudly"}
    spec = registry.get("mcp_probe_box_add")
    assert spec.parameters["a"] == {"type": "integer", "required": True, "description": "A"}
    assert spec.description.startswith("[Probe Box] Add two numbers.")


def test_calling_a_tool_returns_its_output(probe):
    result = registry.get("mcp_probe_box_add").handler({"a": 2, "b": 3}, ToolContext())
    assert result["status"] == "success" and result["output"] == "5"


def test_a_tool_that_fails_says_so(probe):
    result = registry.get("mcp_probe_box_fail_loudly").handler({"why": "testing"}, ToolContext())
    # SDK 2.x servers keep a crashing tool's details to themselves; 1.x pass
    # the message on. Either way the model is told it failed, and which tool.
    assert result["status"] == "error" and "fail_loudly" in result["summary"] + result["output"]


def test_every_call_asks_first_and_no_grant_is_reused(probe):
    spec = registry.get("mcp_probe_box_add")
    assert runtime.needs_permission(spec)
    assert not runtime._reusable(spec)


def test_removing_a_server_removes_its_tools(probe):
    mcp_servers.remove_server(probe["id"])
    assert registry.get("mcp_probe_box_add") is None
    assert all(s["id"] != probe["id"] for s in mcp_servers.describe())


def test_a_command_that_does_not_exist_reports_why():
    server = mcp_servers.add_server({"name": "Missing", "command": "definitely-not-a-real-mcp-server-xyz"})
    try:
        assert server["status"] == "error"
        assert "no such program" in server["error"]
    finally:
        mcp_servers.remove_server(server["id"])


@pytest.mark.parametrize("body, needle", [
    ({"command": "x"}, "name"),
    ({"name": "Both", "command": "x", "url": "https://example.com/mcp"}, "either"),
    ({"name": "Neither"}, "either"),
    ({"name": "Bad url", "url": "ftp://x"}, "http"),
    ({"name": "Bad env", "command": "x", "env": {"A": 1}}, "env"),
])
def test_bad_configuration_is_refused(body, needle):
    with pytest.raises(ValueError, match=needle):
        mcp_servers.add_server(body)


def test_args_may_be_typed_as_one_line():
    cfg = mcp_servers._clean_config({"name": "Line", "command": "npx", "args": '-y "@scope/server" ~/Notes'})
    assert cfg["args"] == ["-y", "@scope/server", "~/Notes"]


def test_env_values_are_never_described(probe):
    server = mcp_servers.add_server({"name": "With Env", "command": sys.executable, "args": [PROBE],
                                     "env": {"PROBE_TOKEN": "value-not-for-display"}})
    try:
        assert server["env_names"] == ["PROBE_TOKEN"]
        assert "value-not-for-display" not in repr(mcp_servers.describe())
    finally:
        mcp_servers.remove_server(server["id"])


def test_api_round_trip():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    with TestClient(app) as c:
        r = c.post("/integrations/mcp", json={"name": "Api Probe", "command": sys.executable, "args": [PROBE]})
        assert r.status_code == 200, r.text
        server = r.json()
        assert server["status"] == "connected"
        assert any(s["id"] == server["id"] for s in c.get("/integrations/mcp").json()["servers"])
        assert c.post("/integrations/mcp", json={"name": "Api Probe", "command": "x"}).status_code == 400
        assert c.delete(f"/integrations/mcp/{server['id']}").status_code == 200
        assert c.delete(f"/integrations/mcp/{server['id']}").status_code == 404


def test_windows_paths_in_args_keep_their_backslashes():
    assert mcp_servers.split_args('-y "@scope/server" "C:\\My Notes" D:\\x', windows=True) == \
        ["-y", "@scope/server", "C:\\My Notes", "D:\\x"]
    assert mcp_servers.split_args("-y '@scope/server' ~/Notes", windows=False) == ["-y", "@scope/server", "~/Notes"]


def test_a_call_through_the_tool_runtime_reaches_the_server(probe):
    """The path the model's call takes: validation, the permission gate (auto-
    approved in the test environment), the handler, the structured result."""
    result = runtime.execute("mcp_probe_box_add", {"a": 40, "b": 2}, ToolContext())
    assert result["status"] == "success", result
    assert "42" in str(result.get("output"))
