"""The repo map (coding/repomap.py), session search and usage (coding/history.py),
and the helpers' model (coding/agents.py)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from primnox2.coding import agents, history, hooks, repomap, sessions
from primnox2.coding import tools as code_tools
from primnox2.models import gateway
from primnox2.tools.registry import ToolContext


def test_the_map_names_what_each_file_defines(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "auth.py").write_text("import os\n\nclass Session:\n    def inner(self): pass\n\n"
                                              "async def login(user):\n    pass\n\ndef _private(): pass\n")
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "api.ts").write_text("export async function fetchUser() {}\nexport interface User {}\n"
                                             "export default class Api {}\nconst local = 1\n")
    (tmp_path / "main.go").write_text("package main\nfunc (s *Srv) Serve() {}\ntype Srv struct{}\n")
    (tmp_path / "lib.rs").write_text("pub fn parse() {}\nstruct Inner;\nimpl Display for Inner {}\n")
    (tmp_path / "node_modules" / "x").mkdir(parents=True)
    (tmp_path / "node_modules" / "x" / "i.js").write_text("function hidden() {}")
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    text, n, cut = repomap.build(tmp_path)
    assert "pkg/auth.py: Session, login" in text and "inner" not in text and "_private" not in text
    assert "web/api.ts: fetchUser, User, Api, local" in text
    assert "main.go: Serve, Srv" in text and "lib.rs: parse, Inner" in text
    assert "node_modules" not in text and "image.png" not in text and n == 4 and not cut
    text, n, _ = repomap.build(tmp_path, "pkg")
    assert n == 1
    text, n, _ = repomap.build(tmp_path, pattern="*.ts")
    assert text.startswith("web/api.ts")


def test_the_map_is_cut_short_not_overlong(tmp_path, monkeypatch):
    monkeypatch.setattr(repomap, "MAX_CHARS", 200)
    for i in range(50):
        (tmp_path / f"m{i:02}.py").write_text(f"def function_number_{i}(): pass\n")
    text, n, cut = repomap.build(tmp_path)
    assert cut and len(text) <= 200 and 0 < n < 50


def test_the_map_cache_follows_changes(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("def one(): pass\n")
    assert repomap.names_in(f) == ["one"]
    import os
    import time
    f.write_text("def two(): pass\n")
    os.utime(f, (time.time() + 5, time.time() + 5))
    assert repomap.names_in(f) == ["two"]


def test_code_map_tool_stays_inside_the_project(tmp_path):
    (tmp_path / "a.py").write_text("def f(): pass\n")
    conv = sessions.create(str(tmp_path), "ask")["id"]
    ctx = ToolContext(job_id="j", conversation_id=conv)
    assert "a.py: f" in code_tools._map({}, ctx)["output"]
    assert code_tools._map({"path": "../.."}, ctx)["status"] == "error"


# ── history ──────────────────────────────────────────────────────────────────
@pytest.fixture
def model(monkeypatch):
    def install(reply, usage_extra=None):
        def fake(messages, usage=None, **_):
            if usage is not None:
                usage["model"] = "scripted-7b"
                usage["input_tokens"] = 100
                usage["output_tokens"] = 20
            yield reply
        monkeypatch.setattr(gateway, "stream_completion", fake)
    return install


def test_search_finds_sessions_by_what_was_said(tmp_path, model):
    from conftest import run_turn, wait_for_turn
    model("I fixed the login redirect loop in auth.py.")
    a = sessions.create(str(tmp_path), "ask")["id"]
    wait_for_turn(run_turn(a, "why does login keep redirecting?"))
    model("Added pagination.")
    b = sessions.create(str(tmp_path), "ask")["id"]
    wait_for_turn(run_turn(b, "add paging to the list"))
    hits = history.search("login redirect")
    assert [h["id"] for h in hits][:1] == [a] and b not in [h["id"] for h in hits]
    assert "redirect" in hits[0]["snippet"].lower()
    assert history.search("") == [] and history.search("zzzz-nothing") == []
    assert history.search("100%") == []                     # LIKE wildcards are literal
    assert history.search("login", folder="/elsewhere") == []


def test_usage_adds_up_a_session(tmp_path, model):
    from conftest import run_turn, wait_for_turn
    model("ok")
    conv = sessions.create(str(tmp_path), "ask")["id"]
    for _ in range(2):
        wait_for_turn(run_turn(conv, "hi"))
    u = history.usage(conv)
    assert u["requests"] == 2 and u["models"] == {"scripted-7b": 2}
    assert u["input_tokens"] >= 200 and u["output_tokens"] >= 40


# ── helpers' model ───────────────────────────────────────────────────────────
def test_helpers_use_the_chosen_model(tmp_path, monkeypatch):
    seen = []

    def fake(messages, usage=None, **kw):
        seen.append(kw.get("override_profile"))
        yield "report"
    monkeypatch.setattr(gateway, "stream_completion", fake)
    conv = sessions.create(str(tmp_path), "ask")["id"]
    ctx = ToolContext(job_id="j", conversation_id=conv)
    agents.run(["look"], str(tmp_path), ctx)
    assert seen == [None]
    hooks._user_file().write_text(json.dumps({"helperModel": "local-qwen"}))
    try:
        agents.run(["look"], str(tmp_path), ctx)
        d = tmp_path / ".primnox" / "agents"
        d.mkdir(parents=True)
        (d / "big.md").write_text("---\nmodel: cloud-big\n---\n")
        (d / "same.md").write_text("---\nmodel: inherit\n---\n")
        found = agents.load_agents(tmp_path)
        agents.run(["x"], str(tmp_path), ctx, [found["big"]])
        agents.run(["x"], str(tmp_path), ctx, [found["same"]])
        assert seen[1:] == ["local-qwen", "cloud-big", "local-qwen"]
    finally:
        hooks._user_file().unlink()
