"""Claude Code working in a Code session, headless (coding/claude_code.py), with a fake `claude`.

The fake says what the real one (2.1.358) was recorded saying on 2026-12-28, when a scripted stand-in answered for its
model, and asks for permission the way it does: over HTTP, with the tool it was given. No account was used.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI

from conftest import run_turn, wait_for_turn, wait_until
from primnox2.chat import turns
from primnox2.coding import claude_code, engines, sessions, shared_memory
from primnox2.models import spend
from primnox2.storage import db
from primnox2.tools.permissions import broker

FAKE = r'''
import json, os, subprocess, sys, threading, urllib.request
home = os.path.expanduser("~"); args = sys.argv[1:]
if args == ["--version"]: print("2.1.358 (Claude Code)"); sys.exit()
at = lambda f: args[args.index(f) + 1]
settings = json.load(open(at("--settings")))
key = subprocess.run(settings["apiKeyHelper"], shell=True, capture_output=True, text=True).stdout.strip() if "apiKeyHelper" in settings else os.environ.get("ANTHROPIC_API_KEY", "")
server = json.load(open(at("--mcp-config")))["mcpServers"]["primnox-memory"]
new = "--session-id" in args; sid = at("--session-id" if new else "--resume")
out = threading.Lock()
def send(**m):
    with out: sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()
def note(**m): open(os.path.join(home, "heard.jsonl"), "a").write(json.dumps(m) + "\n")
def usage(): return {"input_tokens": 100, "cache_read_input_tokens": 20, "cache_creation_input_tokens": 5, "output_tokens": 12}
steps = json.load(open(os.path.join(home, "steps.json")))
heard = []; more = threading.Condition(); state = {"stop": False, "eof": False}
def read():
    for line in sys.stdin:
        m = json.loads(line); note(**m)
        with more:
            if m["type"] == "user": heard.append(m["message"]["content"])
            elif m["request"]["subtype"] == "interrupt": state["stop"] = True
            more.notify_all()
    with more: state["eof"] = True; more.notify_all()
threading.Thread(target=read, daemon=True).start()
with more: more.wait_for(lambda: heard)
place = os.path.dirname(at("--settings"))
note(type="started", args=args, key=key, env={k: v for k, v in os.environ.items() if k.startswith(("ANTHROPIC", "CLAUDE"))}, settings=settings,
     about=open(at("--append-system-prompt-file")).read(), files=sorted(os.listdir(place)))
if not new and os.path.exists(os.path.join(home, "forgot")):
    os.remove(os.path.join(home, "forgot")); why = "No conversation found with session ID: " + sid; sys.stderr.write(why + "\n")
    send(type="result", subtype="error_during_execution", is_error=True, total_cost_usd=0, usage={}, errors=[why], startup_failure_reason="resume_target_not_found"); sys.exit(1)
send(type="system", subtype="init", session_id=sid, model="claude-opus-5-6")
if not key: send(type="result", subtype="success", is_error=True, result="Not logged in · Please run /login", total_cost_usd=0, usage={}); sys.exit(1)
def ask(name, given, call):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ask_person", "arguments": {"tool_name": name, "input": given, "tool_use_id": call}}}
    got = {}
    def go():
        r = urllib.request.Request(server["url"], json.dumps(body).encode(), {"content-type": "application/json", **server["headers"]})
        got["it"] = json.loads(json.loads(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r).read())["result"]["content"][0]["text"])
        with more: more.notify_all()
    threading.Thread(target=go, daemon=True).start()
    with more: more.wait_for(lambda: got or state["stop"])
    return got.get("it") or {"behavior": "deny", "message": "stopped"}
said = ""; cost = 0.0
for n, s in enumerate(steps):
    if state["stop"]: break
    if "raw" in s: send(**s["raw"]); continue
    if "text" in s:
        said = s["text"]; send(type="stream_event", event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": said}}, parent_tool_use_id=None)
        send(type="assistant", message={"content": [{"type": "text", "text": said}]}, parent_tool_use_id=None); continue
    name, given, call = s["tool"], s["input"], f"toolu_{n}"
    send(type="assistant", message={"content": [{"type": "tool_use", "id": call, "name": name, "input": given}]}, parent_tool_use_id=None)
    note(type="files", files=sorted(os.listdir(place)))
    result, bad = "", False
    if name in settings["permissions"]["ask"] and not s.get("without_asking"):
        answer = ask(name, given, call)
        if answer["behavior"] != "allow": result, bad = answer["message"], True
    if state["stop"]: break
    if not bad:
        if name == "Edit":
            t = open(given["file_path"]).read() if given["old_string"] else ""; open(given["file_path"], "w").write(t.replace(given["old_string"], given["new_string"], 1) if t else given["new_string"]); result = "The file has been updated successfully."
        elif name == "Bash":
            r = subprocess.run(given["command"], shell=True, capture_output=True, text=True); bad = r.returncode != 0
            result = (f"Exit code {r.returncode}\n" if bad else "") + r.stdout
        else: result = s.get("result", "1\tone")
    send(type="user", message={"content": [{"type": "tool_result", "tool_use_id": call, "content": result, "is_error": bad}]}, parent_tool_use_id=None)
if state["stop"]:
    send(type="control_response", response={"subtype": "success"}); send(type="result", subtype="error_during_execution", is_error=True, total_cost_usd=0.001, usage=usage())
else: send(type="result", subtype="success", is_error=False, result=said, total_cost_usd=0.002, usage=usage())
with more: more.wait_for(lambda: state["eof"], 20)
'''


@pytest.fixture(scope="module")
def port():
    """The one address it asks on, served as the app serves it."""
    app = FastAPI()
    app.include_router(shared_memory.router)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=free, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    wait_until(lambda: server.started, what="the address to be served")
    yield free
    server.should_exit = True


class Claude:
    def __init__(self, home, project):
        self.home, self.project, self.file = home, project, project / "a.txt"
        self.file.write_text("one\ntwo\nthree\n")
        self.does([])

    def does(self, steps):
        (self.home / "steps.json").write_text(json.dumps(steps))

    def session(self, mode="ask"):
        return sessions.create(str(self.project), mode=mode, engine="claude")["id"]

    def edit(self, **more):
        return {"tool": "Edit", "input": {"file_path": str(self.file), "old_string": "two", "new_string": "TWO"}, **more}

    def heard(self, kind=None):
        log = self.home / "heard.jsonl"
        return [m for m in map(json.loads, log.read_text().splitlines()) if kind in (None, m["type"])] if log.exists() else []


@pytest.fixture
def claude(tmp_path, monkeypatch, port):
    home, project = tmp_path / "home", tmp_path / "proj"
    home.mkdir(), project.mkdir()
    exe = tmp_path / ("claude.cmd" if os.name == "nt" else "claude")
    (tmp_path / "fake.py").write_text(FAKE, encoding="utf-8")
    exe.write_text(f'@"{sys.executable}" "{tmp_path / "fake.py"}" %*\n' if os.name == "nt" else f'#!/bin/sh\nexec "{sys.executable}" "{tmp_path / "fake.py"}" "$@"\n')
    exe.chmod(0o755)
    monkeypatch.setenv("HOME", str(home)), monkeypatch.setenv("USERPROFILE", str(home)), monkeypatch.setenv("PRIMNOX2_PORT", str(port))
    monkeypatch.setattr(claude_code, "find", lambda: str(exe))
    monkeypatch.setattr(claude_code, "_key", lambda: "sk-ant-test")
    monkeypatch.setattr(claude_code, "_known", None)
    yield Claude(home, project)
    claude_code.close_all()


def of(conversation_id, kind):
    return [json.loads(r["payload"]) for r in db.connect().execute(
        "SELECT payload FROM events WHERE conversation_id = ? AND kind = ? ORDER BY sequence", (conversation_id, kind))]


def go(conversation_id, text, *answers):
    tid = run_turn(conversation_id, text)
    for answer in answers:
        wait_until(lambda: broker.pending_for_turn(tid) or turns.status_of(tid) in turns.TERMINAL, what="a question")
        asked = broker.pending_for_turn(tid)
        assert asked, "it asked for less than was answered"
        broker.resolve(asked["id"], *(answer if isinstance(answer, tuple) else (answer,)))
        wait_until(lambda: (broker.pending_for_turn(tid) or {}).get("id") != asked["id"], what="the answer to arrive")
    return tid, wait_for_turn(tid)


def run(command):
    return {"tool": "Bash", "input": {"command": command, "description": "Try it"}}


# ── What Anthropic allows ────────────────────────────────────────────────────
def test_it_never_runs_on_a_claude_plan(claude):
    """Not before Anthropic has approved it (claude_code.py). `--bare` is its maker's own way of leaving a plan out."""
    assert claude_code.PLAN_APPROVED is False
    claude.does([{"text": "Hi."}])
    go(claude.session(), "hi")
    assert "--bare" in claude.heard("started")[0]["args"]


def test_without_a_key_nothing_is_started_and_the_way_for_a_plan_is_said(claude, monkeypatch):
    monkeypatch.setattr(claude_code, "_key", lambda: "")
    c = claude.session()
    assert go(c, "hi")[1] == "failed" and not claude.heard()
    said = of(c, "turn.failed")[0]["message"]
    assert "needs a Claude API key" in said and "Open Claude Code" in said
    assert claude_code.state(True)["state"] == "needs_key"


def test_only_a_key_saved_for_anthropic_is_used(monkeypatch):
    from primnox2.settings import models
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(models, "active_name", lambda: "Claude")
    saved = [{"name": "Other", "base_url": "https://api.anthropic.com.evil.example/v1"}, {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1"}]
    monkeypatch.setattr(models, "profiles", lambda: saved)
    monkeypatch.setattr(models, "get_key", lambda name: f"key of {name}")
    assert claude_code._key() == ""
    saved.append({"name": "Claude", "base_url": "https://api.anthropic.com/v1"})
    assert claude_code._key() == "key of Claude"


def test_the_key_is_out_of_reach_of_what_it_runs(claude):
    claude.does([run("echo [$ANTHROPIC_API_KEY]" if os.name != "nt" else "echo [%ANTHROPIC_API_KEY%]")])
    c = claude.session()
    go(c, "look", "allow_once")
    [started] = claude.heard("started")
    assert started["key"] == "sk-ant-test" and "sk-ant-test" not in json.dumps([started["args"], started["env"], started["settings"]])
    assert started["env"]["ANTHROPIC_BASE_URL"] == started["settings"]["env"]["ANTHROPIC_BASE_URL"] == "https://api.anthropic.com"
    assert "sk-ant" not in of(c, "tool.result")[0]["output_tail"]
    from primnox2 import paths
    assert list((paths.root() / "claude-runs").iterdir()) == [], "nothing of a run is left"


# ── Who says yes ─────────────────────────────────────────────────────────────
def test_an_edit_is_seen_first_then_made(claude):
    claude.does([{"text": "Let me look."}, {"tool": "Read", "input": {"file_path": str(claude.file)}}, claude.edit(), {"text": "Done."}])
    c = claude.session()
    _, status = go(c, "change it", "allow_once")
    assert status == "completed" and claude.file.read_text() == "one\nTWO\nthree\n"
    [asked] = of(c, "permission.request")
    assert asked["action"] == "code_edit" and "-two\n+TWO" in asked["code"]
    assert [(p["name"], p["summary"]) for p in of(c, "tool.result")] == [("code_read", "1\tone"), ("code_edit", "Edited a.txt (+1 −1)")]
    end = of(c, "turn.completed")[0]
    assert end["assistant_message"]["text"] == "Done." and end["usage"]["prompt_tokens_total"] == 125 and end["usage"]["model"] == "claude-opus-5-6"


def test_after_a_no_it_goes_on_and_says_what_it_would_have_done(claude):
    claude.does([claude.edit(), {"text": "What would you like instead?"}])
    c = claude.session()
    assert go(c, "change it", "deny")[1] == "completed" and claude.file.read_text() == "one\ntwo\nthree\n"
    assert of(c, "tool.result")[0]["summary"] == "not allowed" and not of(c, "turn.notice")
    assert of(c, "turn.completed")[0]["assistant_message"]["text"] == "What would you like instead?"


def test_while_it_plans_nothing_changes_and_nobody_is_asked(claude):
    """Its own plan mode didn't hold with `--bare`: it edited the file (measured)."""
    claude.does([claude.edit(), {"text": "The plan."}])
    c = claude.session("plan")
    go(c, "plan it")
    assert claude.file.read_text() == "one\ntwo\nthree\n" and not of(c, "permission.request")


def test_in_edits_the_project_is_open_and_the_rest_of_the_computer_is_not(claude):
    outside = claude.home / "notes.txt"
    claude.does([claude.edit(), {"tool": "Edit", "input": {"file_path": str(outside), "old_string": "", "new_string": "x"}}, {"text": "ok"}])
    c = claude.session("edits")
    go(c, "change it", "deny")
    assert claude.file.read_text() == "one\nTWO\nthree\n" and not outside.exists()
    assert [bool(p.get("auto")) for p in of(c, "permission.request")] == [True, False]


def test_a_command_asks_and_auto_stops_at_the_risky_ones(claude):
    claude.does([run("echo hi && exit 3")])
    c = claude.session("edits")
    go(c, "run it", "allow_once")
    [ran] = of(c, "tool.result")
    assert (ran["status"], ran["exit_code"], ran["output_tail"]) == ("success", 3, "hi")
    sessions.set_mode(c, "auto")
    claude.does([run("echo hi"), run("rm -rf ~/stuff"), {"text": "ok"}])
    go(c, "run them", "deny")
    assert [bool(p.get("auto")) for p in of(c, "permission.request")] == [False, True, False]


def test_its_own_and_the_projects_settings_cannot_wave_anything_through(claude):
    claude.does([{"text": "Hi."}])
    go(claude.session(), "hi")
    [started] = claude.heard("started")
    given, args = started["settings"], started["args"]
    assert {"Edit", "Write", "Bash", "PowerShell"} <= set(given["permissions"]["ask"]) and given["disableAllHooks"] is True
    assert args[args.index("--setting-sources") + 1] == "user" and "--strict-mcp-config" in args


def test_a_change_made_without_asking_stops_it(claude):
    claude.does([claude.edit(without_asking=True), run("echo never")])
    c = claude.session()
    assert go(c, "change it")[1] == "failed"
    failed = of(c, "turn.failed")[0]
    assert failed["code"] == "engine_unasked" and "Claude Code changed a.txt without asking" in failed["message"] and "claude update" in failed["message"]


# ── A turn ───────────────────────────────────────────────────────────────────
def test_stopping_at_a_question_and_then_going_on(claude):
    claude.does([run("echo never")])
    c = claude.session()
    tid = run_turn(c, "run it")
    wait_until(lambda: broker.pending_for_turn(tid), what="the question")
    turns.cancel(tid), broker.cancel_for_turn(tid)
    assert wait_for_turn(tid) == "cancelled" and not claude_code._running
    claude.does([{"text": "Going on."}])
    assert go(c, "go on")[1] == "completed"
    first, second = claude.heard("started")
    assert first["args"][first["args"].index("--session-id") + 1] == second["args"][second["args"].index("--resume") + 1]


def test_quitting_does_not_wait_for_an_answer(claude):
    claude.does([run("echo never")])
    c = claude.session()
    tid = run_turn(c, "run it")
    wait_until(lambda: broker.pending_for_turn(tid), what="the question")
    began = time.monotonic()
    engines.close_all()
    assert wait_for_turn(tid) in turns.TERMINAL and time.monotonic() - began < 8 and not claude_code._running


def test_when_its_own_copy_is_gone_it_is_told_what_was_said(claude):
    claude.does([{"text": "It is called Blue."}])
    c = claude.session()
    go(c, "Give it a name")
    (claude.home / "forgot").touch()
    claude.does([{"text": "Blue."}])
    assert go(c, "What is it called?")[1] == "completed"
    last = json.dumps(claude.heard("user")[-1])
    assert "It is called Blue." in last and "What is it called?" in last


def test_the_projects_instructions_reach_it(claude):
    """With `--bare` it reads none by itself. Which file counts is Primnox's own rule (tools.py)."""
    (claude.project / "CLAUDE.md").write_text("Always say please.")
    claude.does([{"text": "Hi."}])
    go(claude.session(), "hi")
    assert "Always say please." in claude.heard("started")[0]["about"]


def test_its_model_is_chosen_from_its_own(claude):
    c = claude.session()
    assert [o["value"] for o in engines.options(c)["options"]] == ["default", "default"]
    engines.choose(c, "model", "haiku"), engines.choose(c, "thought_level", "low")
    with pytest.raises(engines.EngineError):
        engines.choose(c, "model", "gpt")
    claude.does([{"text": "Hi."}])
    go(c, "hi")
    args = claude.heard("started")[0]["args"]
    assert args[args.index("--model") + 1] == "haiku" and args[args.index("--effort") + 1] == "low"


@pytest.mark.parametrize("told,said", [
    ({"type": "system", "subtype": "api_retry", "error": "authentication_failed", "error_status": 401}, "didn't accept your Claude API key"),
    ({"type": "result", "subtype": "success", "is_error": True, "result": "Credit balance is too low", "usage": {}}, "out of credit"),
    ({"type": "result", "subtype": "error_max_budget_usd", "is_error": True, "errors": ["Reached maximum budget ($0.01)"], "usage": {}}, "Today's limit"),
])
def test_what_went_wrong_is_said_in_words(claude, told, said):
    claude.does([{"raw": told}])
    c = claude.session()
    assert go(c, "hi")[1] == "failed" and said in of(c, "turn.failed")[0]["message"]


def test_what_it_costs_counts_towards_the_days_limit(claude, monkeypatch):
    kept = spend.settings()["limit"]
    try:
        spend.change(limit=spend.summary()["spent"] + 0.05)
        before = spend.summary()["spent"]
        claude.does([{"text": "Hi."}])
        c = claude.session()
        go(c, "hi")
        assert spend.summary()["spent"] == pytest.approx(before + 0.002)
        args = claude.heard("started")[0]["args"]
        assert 0 < float(args[args.index("--max-budget-usd") + 1]) <= 0.05
        spend.change(limit=0.0001)
        assert go(c, "again")[1] == "failed" and len(claude.heard("started")) == 1
    finally:
        spend.change(limit=kept)


# ── The address it asks on ───────────────────────────────────────────────────
def test_the_question_tool_is_there_only_while_somebody_answers(claude):
    lent = shared_memory.lend("c-x")
    names = lambda: [t["name"] for t in shared_memory._answer("c-x", {"method": "tools/list"})["result"]["tools"]]      # noqa: E731
    assert names() == ["recall_memory"] and lent["url"].endswith("/code/shared-memory")
    shared_memory.answers("c-x", lambda _: None)
    assert names() == ["recall_memory", "ask_person"]
    shared_memory.take_back("c-x")
    assert names() == ["recall_memory"]
