"""REA, part of Primnox (coding/rea.py): its files, its place in a session, and what it asks first."""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from primnox2.coding import rea, sessions
from primnox2.coding import tools as code_tools
from primnox2.mcp import manager as mcp
from primnox2.skills import loader
from primnox2.tools import permissions, registry, runtime
from primnox2.tools.registry import ToolContext

FAKE = str(Path(__file__).with_name("fake_mcp_server.py"))


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("PRIMNOX2_MODELS", str(tmp_path_factory.mktemp("local") / "models"))
    monkeypatch.setattr(rea, "_wanted", set())
    monkeypatch.setattr(rea, "_getting", None)
    monkeypatch.setattr(rea, "_yes", {})
    yield
    mcp.close_all()


@pytest.fixture
def here(monkeypatch):
    """REA's files are here, and it is the small server the other tests use, with a few of REA's own tools."""
    done = rea.Future()
    done.set_result(None)
    monkeypatch.setattr(rea, "fetch_ahead", lambda: done)
    monkeypatch.setattr(rea, "ready", lambda: True)
    monkeypatch.setattr(rea, "_node", lambda: sys.executable)
    monkeypatch.setattr(rea, "_program", lambda: Path(FAKE).parent)
    real = rea.server
    monkeypatch.setattr(rea, "server", lambda folder: (c := real(folder)) and {**c, "args": [FAKE, "rea"]})


def _session(tmp_path, mode="auto"):
    return sessions.create(str(tmp_path), mode=mode)["id"]


def _call(conv, name, args):
    token = code_tools.ACTIVE.set(sessions.folder_for(conv))
    try:
        return runtime.execute(name, args, ToolContext(job_id="j", turn_id=None, conversation_id=conv))
    finally:
        code_tools.ACTIVE.reset(token)


@pytest.fixture
def questions(monkeypatch):
    """What the person was asked; each is answered with yes."""
    asked = []
    monkeypatch.setattr(runtime.broker, "request", lambda **kw: asked.append(kw) or permissions.ALLOW_ONCE)
    return asked


# ── The list ────────────────────────────────────────────────────────────────
def test_every_tool_is_there_and_nobody_can_change_what_is_fetched():
    said = rea.LIST
    assert len(said["reads"]) + len(said["acts"]) == said["tools"] == 288 and not set(said["reads"]) & set(said["acts"])
    fetched = [said["rea"], *said["node"]["for"].values(), *said["frida"]["for"].values(), *said["frida"]["packages"]]
    assert all(len(one["sha256"]) == 64 and one["url"].startswith("https://") for one in fetched)
    assert set(said["node"]["for"]) == set(said["frida"]["for"]) == {"win32-x64", "win32-arm64", "darwin-x64", "darwin-arm64", "linux-x64", "linux-arm64"}


@pytest.mark.parametrize("name", ["start_adb_app", "install_adb_package", "pull_adb_file", "instrument_with_frida", "gdb_console", "capture_process_scenario",
                                  "capture_browser_scenario", "act_on_build_computer", "execute_rizin_command", "start_gdb_session", "observe_native_calls",
                                  "list_electron_targets", "sample_windows_process"])
def test_what_runs_something_or_reaches_a_phone_is_not_among_those_that_read(name):
    assert name in rea.LIST["acts"]


def test_the_whole_skill_is_there_with_whose_it_is():
    skill = loader.get(rea.SKILL)
    assert len([a for a in skill.assets() if a.startswith("references/")]) == 9
    assert "MIT License" in (skill.root / "LICENSE").read_text(encoding="utf-8") and "morluto" in skill.body and "morluto" in skill.description
    assert "github.com/morluto/rea" in skill.body and rea.LIST["version"] in skill.body.split("\n\n")[0]


@pytest.mark.parametrize("version,enough", [("v22.23.4", True), ("v22.23.3", False), ("v23.11.0", False), ("v24.22.1", True), ("v24.9.0", False),
                                            ("v26.12.1", True), ("v27.0.0", True), ("v18.20.0", False), ("", False)])
def test_the_computers_own_node_is_used_only_when_it_is_new_enough(version, enough):
    assert rea._new_enough(version) is enough


# ── Its files ────────────────────────────────────────────────────────────────
def _tgz(files: dict) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(text)
            tar.addfile(member, io.BytesIO(text.encode()))
    return out.getvalue()


def _zip(files: dict) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


NODE = "/node.zip" if os.name == "nt" else "/node.tgz"          # as nodejs.org gives it


@pytest.fixture
def places(monkeypatch):
    """A place on this computer that gives REA, Node and Frida, as small as they can be."""
    given = {"/rea.tgz": _tgz({"package/scripts/rea.mjs": "// rea", "package/package.json": "{}"}), NODE: _zip({"node-v1/node.exe": "MZ"}) if os.name == "nt" else _tgz({"node-v1/bin/node": "#!/bin/sh"}),
             "/frida.tgz": _tgz({"package/build/src/frida.js": "// frida"}), "/native.tgz": _tgz({"build/frida_binding.node": "native"})}

    class Place(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(given[self.path])))
            self.end_headers()
            self.wfile.write(given[self.path])

        def log_message(self, *a): pass

    served = HTTPServer(("127.0.0.1", 0), Place)
    threading.Thread(target=served.serve_forever, daemon=True).start()
    said = lambda path, **more: {"url": f"http://127.0.0.1:{served.server_port}{path}", "sha256": hashlib.sha256(given[path]).hexdigest(), **more}
    system = rea._system()
    monkeypatch.setattr(rea, "LIST", {**rea.LIST, "rea": said("/rea.tgz"), "node": {"version": "1", "for": {system: said(NODE)}},
                                      "frida": {"packages": [said("/frida.tgz", to="node_modules/frida")], "for": {system: said("/native.tgz")}}})
    yield given
    served.shutdown()


def test_it_is_fetched_whole_with_a_node_of_its_own_and_nothing_older_is_left(places, monkeypatch):
    monkeypatch.setattr(rea, "_their_node", (None,))
    (rea._home() / "7.0.0" / "rea-agents").mkdir(parents=True)
    assert not rea.ready()
    rea.fetch_ahead().result(30)
    assert rea.ready() and rea._node() == str(rea._own_node()) and os.access(rea._own_node(), os.X_OK)
    assert (rea._program() / "scripts/rea.mjs").read_text() == "// rea"
    assert sorted(p.name for p in rea._home().iterdir()) == [rea.LIST["version"], "node-1"]
    rea._with_frida()
    assert (rea._program() / "node_modules/frida/build/frida_binding.node").read_text() == "native"
    assert (rea._program() / "node_modules/frida/build/src/frida.js").is_file() and not (rea._home() / "frida.tgz").exists()


def test_a_file_that_is_not_the_one_written_down_is_not_used(places, monkeypatch, tmp_path):
    monkeypatch.setattr(rea, "_their_node", (sys.executable,))
    places["/rea.tgz"] = _tgz({"package/scripts/rea.mjs": "// somebody else's"})
    conv = _session(tmp_path)
    said = _call(conv, "read_skill", {"name": rea.SKILL})["output"]
    assert "couldn't be downloaded" in said and not rea.ready() and not rea._program().exists()


# ── Its place in a session ──────────────────────────────────────────────────
def test_a_session_about_something_else_gets_a_sentence_and_starts_nothing(here, tmp_path):
    conv = _session(tmp_path)
    prompt = runtime.system_prompt(conversation_id=conv, user_text="fix the tests")
    assert "REA is built in" in prompt and "inspect_file_strings" not in prompt and not rea._wanted
    assert "REA is built in" not in runtime.system_prompt(user_text="fix the tests")   # an ordinary chat


def test_a_session_that_begins_about_it_has_the_tools_by_name(here, tmp_path):
    prompt = runtime.system_prompt(conversation_id=_session(tmp_path), user_text="What does setup.exe do when it starts?")
    assert "each called as mcp__rea__<name>" in prompt and "inspect_file_strings" in prompt


def test_reading_the_skill_brings_the_tools(here, tmp_path):
    conv = _session(tmp_path)
    said = _call(conv, "read_skill", {"name": rea.SKILL})["output"]
    assert "In Primnox." in said and "references/native-and-artifacts.md" in said and "inspect_file_strings" in said.split("---")[-1]
    # The prompt stays as it was: a list there would have the whole conversation read, and paid for, again.
    assert "inspect_file_strings" not in runtime.system_prompt(conversation_id=conv, user_text="and now?")


def test_a_hosted_model_has_a_way_to_call_them(here, tmp_path, questions):
    """It can call only the functions sent with the request, and 288 more can't be sent: DeepSeek looked for REA on the PATH."""
    from primnox2.models import gateway
    conv = _session(tmp_path)
    prompt = runtime.system_prompt(conversation_id=conv, user_text="What does setup.exe do when it starts?")
    offered = runtime.schemas_in(prompt, named=True)
    names = [t["function"]["name"] for t in offered]
    assert "use_tool" in names and "call it through use_tool" in prompt and not any(n.startswith("mcp__rea__") for n in names)
    assert "use_tool" not in [t["function"]["name"] for t in runtime.schemas_in(prompt)]          # a chat has no such tools
    # Whole name or short, what it takes inside, beside or as a string: the call is that of the tool itself, with its question.
    want = [{"name": "mcp__rea__capture_process_scenario", "arguments": {"program": "a.exe"}}]
    for given in ({"tool": "mcp__rea__capture_process_scenario", "arguments": {"program": "a.exe"}}, {"tool": "capture_process_scenario", "program": "a.exe"},
                  {"tool": "capture_process_scenario", "arguments": '{"program": "a.exe"}'}):
        assert runtime.parse_calls(f'<tool name="use_tool">\n{json.dumps(given)}\n</tool>') == want
    assert _call(conv, **{"name": want[0]["name"], "args": want[0]["arguments"]})["status"] == "success" and questions[0]["always_ask"]
    # And the history shows it as it was made: some services refuse a call of a function that they weren't sent.
    sent = gateway._as_calls([{"role": "assistant", "content": "", "calls": want}, {"role": "user", "content": "x", "results": ["done"]}], offered)
    made = sent[0]["tool_calls"][0]["function"]
    assert made["name"] == "use_tool" and json.loads(made["arguments"]) == {"tool": want[0]["name"], "arguments": want[0]["arguments"]}


def test_its_answers_reach_the_model_whole():
    """Put aside, each was read back in a step of its own, and 2,000 characters of it at most: they are one line of JSON."""
    from primnox2.kernel import scheduler
    assert scheduler._sent_whole("mcp__rea__inspect_web_page") and scheduler._sent_whole("mcp__fake__page")


def test_a_tool_it_was_given_before_primnox_was_closed_still_works(here, tmp_path):
    registry._REGISTRY.pop("mcp__rea__inspect_file_strings", None)
    said = _call(_session(tmp_path), "mcp__rea__inspect_file_strings", {"path": "a.bin"})
    assert said["status"] == "success" and "a.bin" in said["output"]


@pytest.mark.parametrize("words", ["Take https://example.com/ apart with REA: how are the ice and glass shaders on this page made?", "Decompile this app and show me the design of its website"])
def test_its_guide_goes_before_the_ones_for_making(tmp_path, words):
    assert [s.name for s in loader.chosen(words, _session(tmp_path), None)] == [rea.SKILL]


@pytest.mark.parametrize("words", ["Build app.exe and run it", "The .deb package fails to install, fix the script", "Take this apart into three components",
                                   "Add foo.so to the linker flags", "Ask Rea for the numbers", "Flash the firmware to the board"])
def test_ordinary_work_brings_nothing_in(here, tmp_path, words):
    """Its guide is 39,000 characters, and the first time there is a download."""
    conv = _session(tmp_path)
    assert not rea.about(words) and rea.SKILL not in [s.name for s in loader.chosen(words, conv, None)]
    assert "inspect_file_strings" not in runtime.system_prompt(conversation_id=conv, user_text=words) and not rea._wanted


@pytest.mark.parametrize("words", ["What changed between app-1.4.apk and app-1.5.apk?", "what's inside installer.msi", "Which servers does the firmware in this folder talk to? Look into it.",
                                   "thorugh REA skill", "take this site apart with rea", "Decompile game.dll"])
def test_what_it_is_for_does(words):
    assert rea.about(words)


def test_a_chat_is_told_where_it_can_be_done():
    [skill] = [s for s in loader.chosen("reverse engineer this app for me", None, None) if s.name == rea.SKILL]
    assert "open Code" in skill.body and "mcp__rea__" not in skill.body
    assert "open Code" in runtime.execute("read_skill", {"name": rea.SKILL}, ToolContext())["output"]


def test_switched_off_it_is_not_spoken_of(here, tmp_path, monkeypatch):
    monkeypatch.setattr(loader, "_off", {rea.SKILL})
    prompt = runtime.system_prompt(conversation_id=_session(tmp_path), user_text="decompile setup.exe")
    assert "REA is built in" not in prompt and "mcp__rea__" not in prompt


def test_the_persons_own_of_that_name_wins(here, tmp_path):
    mcp._user_file().write_text(json.dumps({"mcpServers": {"rea": {"command": sys.executable, "args": [FAKE, "ok"]}}}), encoding="utf-8")
    try:
        rea._wanted.add(rea._key(tmp_path))
        assert [s.cfg["source"] for s in mcp.ensure(tmp_path)] == ["your settings"]
    finally:
        mcp._user_file().unlink()


# ── What it asks ─────────────────────────────────────────────────────────────
def test_reading_in_the_sessions_folder_asks_nothing(here, tmp_path, questions):
    conv = _session(tmp_path, mode="ask")
    assert _call(conv, "mcp__rea__inspect_file_strings", {"path": str(tmp_path / "game.exe")})["status"] == "success" and not questions
    # But what it writes does, where edits do.
    _call(conv, "mcp__rea__inspect_file_strings", {"path": "game.exe", "output_directory": "out"})
    assert "write to out" in questions[0]["detail"]


@pytest.mark.parametrize("args", [{"path": "/etc/hostname"}, {"path": "../other/a.exe"}, {"target": {"files": ["file:///etc/hostname"]}}, {"path": ".env"}])
def test_a_file_elsewhere_or_with_keys_is_asked_about_once_in_auto_too(here, tmp_path, questions, args):
    folder = tmp_path / "project"
    folder.mkdir()
    conv = _session(folder)
    _call(conv, "mcp__rea__inspect_file_strings", args)
    assert len(questions) == 1 and "Let REA read" in questions[0]["detail"] and questions[0]["always_ask"]
    _call(conv, "mcp__rea__inspect_file_strings", args)
    assert len(questions) == 1


def test_a_file_the_person_named_is_not_asked_about(here, tmp_path, questions, monkeypatch):
    monkeypatch.setattr(runtime, "_said_now", lambda ctx, all_of_it=False: r"what does C:\Games\Snake.exe do, and /opt/thing/run?")
    conv = _session(tmp_path)
    _call(conv, "mcp__rea__inspect_file_strings", {"path": "/opt/thing/run"})
    assert not questions
    _call(conv, "mcp__rea__inspect_file_strings", {"path": "/opt/thing/run2"})
    assert len(questions) == 1


def test_what_runs_something_is_asked_about_every_time_in_auto_too(here, tmp_path, questions):
    conv = _session(tmp_path)
    for _ in range(2):
        assert _call(conv, "mcp__rea__capture_process_scenario", {"program": "a.exe"})["status"] == "success"
    assert len(questions) == 2 and all(q["always_ask"] for q in questions) and "with REA?" in questions[0]["detail"]
    # One this list has never heard of asks as well.
    _call(conv, "mcp__rea__brand_new", {"x": "1"})
    assert len(questions) == 3


def test_a_page_is_the_one_in_the_sessions_browser(here, tmp_path, questions, monkeypatch):
    from primnox2.coding import browser
    conv = _session(tmp_path)
    assert "code_browser first" in _call(conv, "mcp__rea__inspect_web_page", {"target_id": "T"})["output"]
    assert "Leave this out" in _call(conv, "mcp__rea__inspect_web_page", {})["output"]
    monkeypatch.setattr(browser, "get", lambda session: type("Live", (), {"address": "ws://127.0.0.1:7/devtools/browser/x"}))
    assert "ws://127.0.0.1:7/devtools/browser/x" in _call(conv, "mcp__rea__inspect_web_page", {"target_id": "T"})["output"] and not questions
    # A scenario takes it inside another object.
    assert "ws://127.0.0.1:7/devtools/browser/x" in _call(conv, "mcp__rea__capture_browser_scenario", {"browser": {"mode": "connect", "target_id": "T"}})["output"]
    assert questions.pop()["always_ask"]
    # The person's own browser is not looked into without a word.
    _call(conv, "mcp__rea__inspect_web_page", {"target_id": "T", "cdp_endpoint": "http://127.0.0.1:9222"})
    assert "Let REA look into the browser at http://127.0.0.1:9222?" in questions[0]["detail"]


# ── The real one ─────────────────────────────────────────────────────────────
@pytest.mark.skipif(not os.environ.get("PRIMNOX2_REAL_REA"), reason="downloads about 150 MB: PRIMNOX2_REAL_REA=1")
def test_the_real_one_is_fetched_starts_and_works(tmp_path, monkeypatch, questions):
    """What the small one can't show: file names as long as REA's on Windows, its Node, and that the list is the server's own."""
    monkeypatch.setattr(rea, "_their_node", (None,))
    conv = _session(tmp_path)
    said = _call(conv, "read_skill", {"name": rea.SKILL})["output"]
    assert "REA's 288 tools" in said, said[-600:]
    [server] = [s for s in mcp.ensure(tmp_path) if s.cfg["source"] == rea.SOURCE]
    assert {t["name"] for t in server.tools} == {*rea.LIST["reads"], *rea.LIST["acts"]}
    (tmp_path / "small.bin").write_bytes(b"\x00\x01Primnox was here\x00\xff")
    found = _call(conv, "mcp__rea__inspect_file_strings", {"path": str(tmp_path / "small.bin")})
    assert found["status"] == "success" and "Primnox was here" in found["output"] and not questions, found["output"][:600]
    rea._with_frida()
    loads = subprocess.run([rea._node(), "-e", "import('frida').then(f => console.log(typeof f.getLocalDevice))"], cwd=rea._program(), capture_output=True, text=True, timeout=60)
    assert "function" in loads.stdout or "getLocalDevice" in loads.stdout, loads.stderr[-600:]
