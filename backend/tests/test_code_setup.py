"""Extra folders, output styles, batches, insights, import and doctor for Code sessions."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from primnox2 import paths
from primnox2.chat import turns
from primnox2.coding import batch, commands, dirs, doctor, hook_kinds, hooks, importer, insights, sessions, styles
from primnox2.coding import project as proj
from primnox2.coding import tools as code_tools
from primnox2.mcp import manager
from primnox2.models import gateway, oneshot
from primnox2.tools import registry, runtime  # noqa: F401
from primnox2.tools.registry import ToolContext


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=folder, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def client():
    from primnox2 import app
    return TestClient(app.app)


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "app"
    folder.mkdir()
    _git(folder, "init", "-b", "main")
    _git(folder, "config", "user.name", "t")
    _git(folder, "config", "user.email", "t@t")
    (folder / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(folder, "add", "-A")
    _git(folder, "commit", "-m", "first")
    return folder


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setattr(importer, "_home", lambda: h)
    return h


@pytest.fixture(autouse=True)
def _clean():
    made = [hooks._user_file(), manager._user_file(), code_tools.user_memory_file(), styles._file(), batch._file(), hooks._own_file()]
    folders = [paths.root() / n for n in ("commands", "code-skills", "output-styles", "agents")]
    import shutil
    yield
    for f in made:
        f.unlink(missing_ok=True)
    for d in folders:
        shutil.rmtree(d, ignore_errors=True)


def _put(path: Path, text) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return path


# ── extra folders ────────────────────────────────────────────────────────────
def test_an_added_folder_can_be_read_and_no_other(client, tmp_path):
    app, lib, other = (tmp_path / n for n in ("app", "lib", "other"))
    for d in (app, lib, other):
        _put(d / "f.txt", f"in {d.name}")
    conv = sessions.create(str(app))["id"]
    ctx = ToolContext(conversation_id=conv, turn_id="t")
    with pytest.raises(code_tools.Refused):
        code_tools._inside(app.resolve(), str(lib / "f.txt"), ctx)
    assert client.post(f"/code/sessions/{conv}/dirs", json={"folder": "../lib"}).json()["folders"][0]["exists"]
    assert code_tools._inside(app.resolve(), str(lib / "f.txt"), ctx) == (lib / "f.txt").resolve()
    with pytest.raises(code_tools.Refused):
        code_tools._inside(app.resolve(), str(other / "f.txt"), ctx)
    # The screen sees the same files the tools do.
    names = [f["path"] if isinstance(f, dict) else f for f in client.get(f"/code/sessions/{conv}/files").json()["files"]]
    assert (lib / "f.txt").resolve().as_posix() in names
    assert client.get(f"/code/sessions/{conv}/file", params={"path": str(lib / "f.txt")}).json()["text"] == "in lib"
    assert client.get(f"/code/sessions/{conv}/file", params={"path": str(other / "f.txt")}).status_code == 400
    assert str(lib.resolve()) in dirs.prompt_lines(conv)
    left = client.delete(f"/code/sessions/{conv}/dirs", params={"folder": str(lib.resolve())}).json()
    assert left["folders"] == []
    assert client.get(f"/code/sessions/{conv}/file", params={"path": str(lib / "f.txt")}).status_code == 400


def test_folders_that_cannot_be_added_say_why(client, tmp_path):
    app = tmp_path / "app"
    (app / "inner").mkdir(parents=True)
    conv = sessions.create(str(app))["id"]
    for folder, why in ((str(app / "inner"), "already part"), (tmp_path.anchor, "whole drive"), ("//server/share", "network"), (str(tmp_path / "nope"), "")):
        r = client.post(f"/code/sessions/{conv}/dirs", json={"folder": folder})
        assert r.status_code == 400 and why in r.json()["detail"], folder


def test_the_model_asks_for_a_folder_and_works_there_once_the_user_agrees(tmp_path):
    """Before code_add_folder the model could only tell the user to add a folder
    themselves, and the request ended there (reported 2026-12-20)."""
    app, lib = tmp_path / "app", tmp_path / "lib"
    _put(app / "a.txt", "app")
    _put(lib / "f.txt", "in lib")
    conv = sessions.create(str(app))["id"]
    ctx = ToolContext(conversation_id=conv, turn_id="t")
    with pytest.raises(code_tools.Refused, match="code_add_folder"):
        code_tools._inside(app.resolve(), str(lib / "f.txt"), ctx)

    spec = registry.get("code_add_folder")
    # It asks every time: no mode, rule or auto-approve setting answers for the user.
    assert spec.always_ask and spec.danger == registry.HIGH
    assert spec.precheck({"folder": str(lib)}, ctx) is None
    assert "Read the other project" in spec.prompt({"folder": str(lib), "reason": "Read the other project."})

    out = spec.handler({"folder": str(lib)}, ctx)
    assert out["status"] == "success" and str(lib.resolve()) in out["output"]
    assert code_tools._inside(app.resolve(), str(lib / "f.txt"), ctx) == (lib / "f.txt").resolve()


def test_the_model_cannot_ask_for_primnox_own_data(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    conv = sessions.create(str(app))["id"]
    ctx = ToolContext(conversation_id=conv, turn_id="t")
    check = registry.get("code_add_folder").precheck
    data = paths.root().resolve()
    (data / "assets").mkdir(parents=True, exist_ok=True)
    for folder in (data, data / "assets", data.parent):
        assert "Primnox's own data" in (check({"folder": str(folder)}, ctx) or ""), folder
    assert "whole drive" in check({"folder": tmp_path.anchor}, ctx)
    assert "does not exist" in check({"folder": str(tmp_path / "nope")}, ctx)
    # Refused before the user is ever asked, and nothing was added.
    assert dirs.listed(conv) == []


# ── output styles ────────────────────────────────────────────────────────────
def test_a_style_is_chosen_for_the_project_and_reaches_the_prompt(client, tmp_path):
    _put(tmp_path / ".claude/output-styles/pirate.md", "---\nname: Pirate\ndescription: Arr\n---\nTalk like a pirate.")
    conv = sessions.create(str(tmp_path))["id"]
    got = client.get(f"/code/sessions/{conv}/style").json()
    assert got["current"] == "default" and {"default", "Pirate", "concise", "learning"} <= {s["name"] for s in got["styles"]}
    assert client.put(f"/code/sessions/{conv}/style", json={"style": "pirate"}).json()["current"] == "Pirate"
    assert "Talk like a pirate." in styles.prompt_lines(styles.current(tmp_path))
    r = client.put(f"/code/sessions/{conv}/style", json={"style": "opera"})
    assert r.status_code == 400 and "opera" in r.json()["detail"]
    client.put(f"/code/sessions/{conv}/style", json={"style": "default"})
    assert styles.current(tmp_path) is None


# ── batches ──────────────────────────────────────────────────────────────────
PARTS = [{"title": "One", "task": "Write one.txt"}, {"title": "Two", "task": "Write two.txt"}]


@pytest.fixture
def worker(monkeypatch):
    monkeypatch.setattr(gateway, "stream_completion", lambda messages, usage=None, **_: iter(["Done."]))


def _settle(batch_id: str) -> dict:
    until = time.monotonic() + 30
    while True:
        now = batch.status(batch_id)
        if all(u["status"] in batch.DONE for u in now["units"]) or time.monotonic() > until:
            return now
        time.sleep(0.1)


def test_a_batch_works_in_copies_and_merges_only_when_told(client, repo, worker):
    conv = sessions.create(str(repo))["id"]
    made = batch.start(conv, "two files", PARTS)
    now = _settle(made["id"])
    assert [u["title"] for u in now["units"]] == ["One", "Two"]
    for u, name in zip(now["units"], ("one.txt", "two.txt")):
        _put(Path(u["folder"]) / name, "hello")
    assert not (repo / "one.txt").exists()
    shown = client.get(f"/code/sessions/{conv}/batches").json()["batches"]
    assert shown[0]["id"] == made["id"] and shown[0]["units"][0]["files"] == 1
    after = client.post(f"/code/batches/{made['id']}/merge", json={"conversation_id": now["units"][0]["conversation_id"]}).json()
    assert (repo / "one.txt").exists() and not (repo / "two.txt").exists()
    assert [u["state"] for u in after["units"]] == ["merged", "open"]
    rest = client.post(f"/code/batches/{made['id']}/merge").json()
    assert (repo / "two.txt").exists() and rest["problems"] == []
    assert not Path(now["units"][0]["folder"]).exists()


def test_a_part_that_clashes_is_named_and_kept(repo, worker):
    conv = sessions.create(str(repo))["id"]
    made = _settle(batch.start(conv, "both", PARTS)["id"])
    for u, text in zip(made["units"], ("x = 2\n", "x = 3\n")):
        _put(Path(u["folder"]) / "a.py", text)
    out = batch.merge_all(made["id"])
    assert [p["title"] for p in out["problems"]] == ["Two"]
    assert out["units"][1]["state"] == "open" and Path(out["units"][1]["folder"]).exists()
    assert (repo / "a.py").read_text() == "x = 2\n" and not _git(repo, "status", "--porcelain").strip()


def test_throwing_a_batch_away_leaves_nothing(client, repo, worker):
    conv = sessions.create(str(repo))["id"]
    made = _settle(batch.start(conv, "x", PARTS)["id"])
    assert client.post(f"/code/batches/{made['id']}/discard").json() == {"batch": None}
    assert not any(Path(u["folder"]).exists() for u in made["units"])
    assert "primnox/" not in _git(repo, "branch", "--list")
    assert client.post(f"/code/batches/{made['id']}/merge").status_code == 400


def test_the_model_can_only_offer_a_batch(repo, tmp_path):
    spec = registry.get("code_batch")
    conv = sessions.create(str(repo))["id"]
    ctx = ToolContext(conversation_id=conv, turn_id="t")
    assert spec.always_ask and "code_batch" in code_tools.PLAN_HIDDEN
    assert spec.precheck({"parts": PARTS}, ctx) is None
    assert "2 to 20" in spec.precheck({"parts": PARTS[:1]}, ctx)
    (repo / "a.py").write_text("x = 9\n")
    assert "1. One" in spec.preview({"parts": PARTS}, ctx) and "1 file has changes" in spec.preview({"parts": PARTS}, ctx)
    plain = tmp_path / "plain"
    plain.mkdir()
    other = ToolContext(conversation_id=sessions.create(str(plain))["id"], turn_id="t")
    assert "git repository" in spec.precheck({"parts": PARTS}, other)


# ── insights ─────────────────────────────────────────────────────────────────
def test_insights_count_a_worktree_as_its_project(client):
    assert insights._home_of(str(Path("C:/code/app/.primnox/worktrees/batch-1"))) == str(Path("C:/code/app"))
    assert insights._home_of(str(Path("C:/code/app"))) == str(Path("C:/code/app"))
    got = client.get("/code/insights", params={"days": 7}).json()
    assert got["days"] == 7 and len(got["by_day"]) == 7


def test_always_allowing_from_the_screen(client, tmp_path):
    conv = sessions.create(str(tmp_path))["id"]
    got = client.put(f"/code/sessions/{conv}/allow", json={"rules": ["Bash(git status:*)", "not a rule ("]}).json()
    assert got["own"] == ["Bash(git status:*)"]
    assert hooks.allowed_by(hooks.load(tmp_path), "code_run", {"command": "git status -s"}, tmp_path)
    assert not hooks.allowed_by(hooks.load(tmp_path), "code_run", {"command": "git status && rm -rf ."}, tmp_path)
    assert client.put(f"/code/sessions/{conv}/allow", json={"rules": "all"}).status_code == 400


# ── import ───────────────────────────────────────────────────────────────────
def test_import_brings_what_each_app_has(client, home, tmp_path):
    _put(home / ".claude/CLAUDE.md", "Use pnpm.")
    _put(home / ".claude/commands/web/ship.md", "---\ndescription: Ship it\n---\nShip $ARGUMENTS")
    _put(home / ".claude/skills/release/SKILL.md", "---\ndescription: Releases\n---\nDo a release.")
    _put(home / ".claude/skills/release/notes/style.md", "short")
    _put(home / ".claude/settings.json", {"permissions": {"deny": ["Bash(rm:*)"]}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi", "timeout": 5}]}]}, "apiKeyHelper": "SECRET"})
    _put(home / ".claude.json", {"oauthAccount": {"token": "SECRET"}, "mcpServers": {"docs": {"command": "npx", "args": ["docs"], "env": {"KEY": "SECRET"}}}})
    _put(home / ".codex/config.toml", '[mcp_servers.web]\nurl = "https://mcp.example.com"\n')
    _put(home / ".gemini/commands/plan.toml", 'description = "Plan"\nprompt = "Plan {{args}} with !{ls}"\n')
    _put(home / ".cursor/mcp.json", "{broken")
    seen = client.get("/code/import").json()
    assert seen["apps"] == ["Claude Code", "Codex", "Gemini CLI"]
    assert "SECRET" not in json.dumps(seen)
    runs = {i["kind"] for i in seen["items"] if i["runs"]}
    assert runs == {"hook", "server"} and not any(i["here"] for i in seen["items"])
    got = client.post("/code/import", json={"ids": [i["id"] for i in seen["items"]]}).json()
    assert got["skipped"] == [] and len(got["done"]) == len(seen["items"])
    assert "Use pnpm." in code_tools.user_memory_file().read_text(encoding="utf-8")
    found = {c["name"]: c for c in commands.project_commands(tmp_path)}
    assert {"web:ship", "release", "plan"} <= set(found)
    assert found["plan"]["body"] == "Plan $ARGUMENTS with !{ls}"
    assert (paths.root() / "code-skills/release/notes/style.md").is_file()
    cfg = hooks.load(tmp_path)
    assert "Bash(rm:*)" in cfg.deny and [h["timeout"] for h in cfg.hooks if h["command"] == "echo hi"] == [5]
    assert {"docs", "web"} <= set(manager.load(None).servers)
    assert "apiKeyHelper" not in hooks._user_file().read_text()
    # Nothing twice, however often it is asked for.
    assert all(i["here"] for i in client.get("/code/import").json()["items"])
    again = client.post("/code/import", json={"ids": [seen["items"][0]["id"], "Codex/command/gone"]}).json()
    assert again["done"] == [] and len(again["skipped"]) == 2


def test_import_never_replaces_what_is_yours(home):
    _put(paths.root() / "commands/ship.md", "mine")
    _put(home / ".claude/commands/ship.md", "theirs")
    assert importer.apply(["Claude Code/command/ship"])["skipped"]
    assert (paths.root() / "commands/ship.md").read_text() == "mine"
    _put(hooks._user_file(), '{"permissions": oops')
    _put(home / ".claude/settings.json", {"permissions": {"allow": ["Read"]}})
    out = importer.apply(["Claude Code/rules/Permission rules"])
    assert "isn't valid JSON" in out["skipped"][0]["why"] and hooks._user_file().read_text().endswith("oops")


def test_import_with_nothing_to_bring(client, home):
    assert client.get("/code/import").json() == {"apps": [], "items": []}
    assert client.post("/code/import", json={"ids": []}).status_code == 400


# ── doctor ───────────────────────────────────────────────────────────────────
def _doctor(folder: Path, conv=None) -> dict:
    return {r["title"]: r for r in doctor.report(folder, conv)["rows"]}


def test_doctor_names_each_thing_that_is_wrong(client, repo):
    _put(repo / ".claude/settings.json", {"permissions": {"allow": ["npm test please"]}, "hooks": {
        "PreToolUse": [{"hooks": [{"type": "http", "url": "ftp://x"}]}], "PreCompact": [{"hooks": []}]}})
    _put(repo / ".primnox/settings.json", '{\n "permissions": \n}')
    _put(repo / ".mcp.json", {"mcpServers": {"docs": {"command": "npx"}}})
    _put(manager._user_file(), {"mcpServers": {"gone": {"command": "no-such-program-xyz"}}})
    _put(styles._file(), {hooks._key(repo): "opera"})
    rows = _doctor(repo)
    assert rows[".primnox/settings.json can't be read"]["state"] == "bad" and "line 3" in rows[".primnox/settings.json can't be read"]["detail"]
    assert "http" in rows["A PreToolUse hook never runs"]["detail"]
    assert "Primnox has no PreCompact hooks" in rows
    assert "npm test please" in rows["A rule in settings.json does nothing"]["detail"]
    assert "gone (MCP) can't start" in rows and "Servers waiting for you" in rows
    assert "opera" in rows["The output style is missing"]["detail"]
    assert rows["No instructions file"]["command"] == "init"
    conv = sessions.create(str(repo))["id"]
    got = client.get(f"/code/sessions/{conv}/doctor").json()
    order = [r["state"] for r in got["rows"]]
    assert order == sorted(order, key=("bad", "warn", "ok").index) and got["bad"] == order.count("bad")


def test_doctor_goes_on_when_a_check_breaks(repo, monkeypatch):
    monkeypatch.setattr(doctor, "_git", lambda f: 1 / 0)
    rows = _doctor(repo)
    assert "Something couldn't be checked" in rows and "Rules and hooks" in rows
    assert list(_doctor(repo / "nope")) == ["The folder is gone"]


# ── the kinds of hook ────────────────────────────────────────────────────────
def test_an_http_hook_sends_only_the_keys_it_names(monkeypatch, tmp_path):
    import httpx
    sent = {}
    monkeypatch.setenv("GOOD", "yes")
    monkeypatch.setenv("PRIVATE", "secret")

    def post(url, **kw):
        sent.update(kw, url=url)
        return SimpleNamespace(status_code=200, text='{"decision": "block", "reason": "no"}')
    monkeypatch.setattr(httpx, "post", post)
    hook = hook_kinds.clean("PreToolUse", {"type": "http", "url": "https://x.test", "headers": {"A": "$GOOD $PRIVATE"}, "allowedEnvVars": ["GOOD"]})
    code, out, _ = hook_kinds.run_one({**hook, "timeout": 5}, tmp_path, {"hook_event_name": "PreToolUse"})
    assert code == 0 and "block" in out
    assert sent["headers"]["A"] == "yes " and sent["follow_redirects"] is False


def test_a_prompt_hook_asks_the_model(monkeypatch, tmp_path):
    hook = {**hook_kinds.clean("PreToolUse", {"type": "prompt", "prompt": "Never touch the billing folder."}), "timeout": 5}
    for data, code in (({"ok": False, "reason": "That is billing."}, 2), ({"ok": True}, 0), ({}, None)):
        monkeypatch.setattr(oneshot, "complete_json_any", lambda m, s, d=data: SimpleNamespace(data=d))
        assert hook_kinds.run_one(hook, tmp_path, {"hook_event_name": "PreToolUse"})[0] == code
    assert hook_kinds.clean("SessionStart", {"type": "prompt", "prompt": "x"}) is None


def test_an_if_narrows_a_hook(tmp_path):
    _put(hooks._user_file(), {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "exit 2", "if": "Bash(git push:*)"}]}]}})
    assert hooks.before_tool("code_run", {"command": "git push origin"}, tmp_path, "c").refusal
    assert not hooks.before_tool("code_run", {"command": "git status"}, tmp_path, "c").refusal
