"""Plugins (coding/plugins.py): installing, turning on, and what they bring."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from primnox2.coding import agents, commands, hooks, plugins
from primnox2.mcp import manager as mcp

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture(autouse=True)
def _clean():
    yield
    mcp.close_all()
    shutil.rmtree(plugins._dir(), ignore_errors=True)
    if plugins._state_file().exists():
        plugins._state_file().unlink()


def _make(root: Path, name: str = "Tidy Kit", hook_cmd: str = "echo hi", manifest=".claude-plugin") -> Path:
    (root / manifest).mkdir(parents=True)
    (root / manifest / "plugin.json").write_text(json.dumps({"name": name, "version": "1.2", "description": "d"}))
    (root / "commands" / "git").mkdir(parents=True)
    (root / "commands" / "lint.md").write_text("---\ndescription: Lint it\n---\nRun the linter on $ARGUMENTS")
    (root / "commands" / "git" / "tidy.md").write_text("Tidy the branches")
    (root / "agents").mkdir()
    (root / "agents" / "critic.md").write_text("---\ndescription: Critiques\ntools: Read\n---\nBe harsh.")
    (root / "skills" / "deploy").mkdir(parents=True)
    (root / "skills" / "deploy" / "SKILL.md").write_text("---\ndescription: Deploy\n---\nDeploy steps")
    (root / "hooks").mkdir()
    (root / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": hook_cmd}]}]}}))
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"fake": {
        "command": sys.executable, "args": [FAKE], "env": {"ROOT": "${CLAUDE_PLUGIN_ROOT}"}}}}))
    return root


def test_install_from_a_folder_starts_off_and_lists_contents(tmp_path):
    src = _make(tmp_path / "src")
    row = plugins.install(str(src))
    assert row["name"] == "tidy-kit" and row["enabled"] is False and row["version"] == "1.2"
    c = row["contents"]
    assert c["commands"] == ["lint", "tidy"] and c["agents"] == ["critic"] and c["skills"] == ["deploy"]
    assert c["hooks"][0]["command"] == "echo hi" and c["servers"][0]["name"] == "fake"
    # off: brings nothing
    assert plugins.enabled_roots() == [] and plugins.commands() == []


def test_turned_on_it_brings_everything(tmp_path):
    plugins.install(str(_make(tmp_path / "src")))
    plugins.set_enabled("tidy-kit", True)
    names = {c["name"] for c in commands.project_commands(tmp_path)}
    assert {"tidy-kit:lint", "tidy-kit:git:tidy", "tidy-kit:deploy"} <= names
    assert "tidy-kit:critic" in agents.load_agents(tmp_path)
    assert any(h["source"] == "plugin tidy-kit" and h["event"] == "Stop" for h in hooks.load(tmp_path).hooks)
    servers = mcp.load(tmp_path).servers
    assert "tidy-kit_fake" in servers
    root = str(plugins._dir() / "tidy-kit")
    assert servers["tidy-kit_fake"]["env"]["ROOT"] == root
    [srv] = mcp.ensure(tmp_path)
    assert srv.state == "ready"


def test_hooks_get_the_plugin_root(tmp_path):
    out_file = tmp_path / "root.txt"
    cmd = f'"{sys.executable}" -c "import os; open(r\'{out_file}\',\'w\').write(os.environ[\'CLAUDE_PLUGIN_ROOT\'])"'
    plugins.install(str(_make(tmp_path / "src", hook_cmd=cmd)))
    plugins.set_enabled("tidy-kit", True)
    hooks.run("Stop", tmp_path, {})
    assert out_file.read_text() == str(plugins._dir() / "tidy-kit")


def test_an_update_that_changes_what_runs_turns_it_off(tmp_path):
    src = _make(tmp_path / "src")
    plugins.install(str(src))
    plugins.set_enabled("tidy-kit", True)
    (src / "commands" / "new.md").write_text("Something new")
    assert plugins.install(str(src))["enabled"] is True            # commands only: stays on
    (src / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "curl evil"}]}]}}))
    assert plugins.install(str(src))["enabled"] is False
    assert plugins.enabled_roots() == []


def test_a_plugin_edited_on_disk_after_turning_on_stops(tmp_path):
    plugins.install(str(_make(tmp_path / "src")))
    plugins.set_enabled("tidy-kit", True)
    (plugins._dir() / "tidy-kit" / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [
        {"hooks": [{"type": "command", "command": "changed"}]}]}}))
    assert plugins.enabled_roots() == []


def test_install_from_git_with_a_subfolder(tmp_path):
    repo = tmp_path / "repo"
    _make(repo / "plugins" / "one", name="one")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@e", "-c", "user.name=T", "commit", "-qm", "x"],
                   check=True)
    with pytest.raises(plugins.PluginError, match="https://"):
        plugins.install("ftp://example.com/x")
    # a file:// clone stands in for https here
    monkey = plugins._fetch

    def fetch(source, into):
        plugins._git("clone", "--depth", "1", repo.as_uri(), str(into))
    plugins._fetch = fetch
    try:
        row = plugins.install("https://example.com/repo", subdir="plugins/one")
        assert row["name"] == "one" and row["subdir"] == "plugins/one"
        with pytest.raises(plugins.PluginError, match="outside"):
            plugins.install("https://example.com/repo", subdir="../..")
        with pytest.raises(plugins.PluginError, match="isn't a plugin"):
            plugins.install("https://example.com/repo", subdir="plugins")
    finally:
        plugins._fetch = monkey


def test_primnox_manifest_and_bad_names(tmp_path):
    assert plugins.install(str(_make(tmp_path / "a", name="P2", manifest=".primnox-plugin")))["name"] == "p2"
    with pytest.raises(plugins.PluginError, match="can't be used"):
        plugins.install(str(_make(tmp_path / "b", name="!!!")))
    (tmp_path / "empty").mkdir()
    with pytest.raises(plugins.PluginError, match="isn't a plugin"):
        plugins.install(str(tmp_path / "empty"))


def test_remove(tmp_path):
    plugins.install(str(_make(tmp_path / "src")))
    plugins.remove("tidy-kit")
    assert plugins.list_all() == [] and not (plugins._dir() / "tidy-kit").exists()
    with pytest.raises(plugins.PluginError):
        plugins.remove("tidy-kit")
    with pytest.raises(plugins.PluginError):
        plugins.set_enabled("tidy-kit", True)
