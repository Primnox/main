"""Defects found driving the installed 2.0.0-alpha, pinned so they stay fixed."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.sandbox import interpreter

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

GATEWAY_URL = "http://127.0.0.1:20128/v1"


def _provider(kind: str):
    return gateway.OpenAICompatProvider(
        GATEWAY_URL, "", "auto", gateway.on_device_for(kind, GATEWAY_URL),
        gateway.requires_key_for(kind, GATEWAY_URL), kind=kind)


@pytest.mark.parametrize("kind,local,via_gateway", [
    ("gateway", False, True),   # OmniRoute: a localhost address, a cloud destination
    ("ollama", True, False),
    ("", True, False),          # unclassified localhost endpoint: the URL decides
])
def test_an_empty_reply_is_blamed_on_the_right_thing(monkeypatch, kind, local, via_gateway):
    """An exhausted OmniRoute pool answered with an empty stream, and every
    turn told the user their model *on this computer* returned nothing."""
    monkeypatch.setattr(gateway, "active_provider", lambda: (_provider(kind), "auto"))
    assert scheduler._served_locally() is local
    assert scheduler._via_gateway() is via_gateway


def test_the_gateway_dashboard_is_derived_from_its_address(monkeypatch):
    monkeypatch.setattr(gateway, "active_provider", lambda: (_provider("gateway"), "auto"))
    assert scheduler._gateway_dashboard() == "http://127.0.0.1:20128/dashboard"


def test_a_frozen_build_never_runs_code_with_the_backend_exe(monkeypatch, tmp_path):
    """In the installed app sys.executable is primnox_backend.exe; running a
    script with it started a second backend that popped a PyInstaller error
    dialog over the app, so every run_python failed."""
    fake_exe = tmp_path / "primnox_backend.exe"
    fake_exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.delenv("PRIMNOX_SANDBOX_PYTHON", raising=False)
    interpreter.python_executable.cache_clear()
    try:
        try:
            chosen = interpreter.python_executable()
        except interpreter.NoInterpreter:
            return  # no Python on this machine: refusing is the right answer
        assert Path(chosen).resolve() != fake_exe.resolve()
        assert "windowsapps" not in chosen.lower()
    finally:
        interpreter.python_executable.cache_clear()


def test_a_bundled_interpreter_beside_the_backend_wins(monkeypatch, tmp_path):
    fake_exe = tmp_path / "primnox_backend.exe"
    fake_exe.write_bytes(b"")
    bundled = tmp_path / "python" / "python.exe"
    bundled.parent.mkdir()
    bundled.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.delenv("PRIMNOX_SANDBOX_PYTHON", raising=False)
    interpreter.python_executable.cache_clear()
    try:
        assert Path(interpreter.python_executable()) == bundled
    finally:
        interpreter.python_executable.cache_clear()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows creation flags")
def test_omniroute_starts_without_a_visible_console(monkeypatch, tmp_path):
    """DETACHED_PROCESS gave OmniRoute's server child a NEW visible console: a
    Windows Terminal popped over Primnox at launch, swallowed keystrokes meant
    for the app, and closing it killed the gateway (0xC000013A)."""
    from primnox2.settings import models

    captured = {}

    class FakePopen:
        pid = 4242

        def __init__(self, argv, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(models, "_omniroute_is_local", lambda: True)
    monkeypatch.setattr(models, "_fetch", lambda url, headers=None: None)
    monkeypatch.setattr(models, "_boot_in_flight", lambda: False)
    monkeypatch.setattr(models, "_omniroute_argv", lambda: ["node", "omniroute.mjs"])
    monkeypatch.setattr(models, "_state_dir", lambda: tmp_path)
    monkeypatch.setattr(models, "_await_omniroute", lambda timeout: True)
    monkeypatch.setattr(models.subprocess, "Popen", FakePopen)

    assert models.ensure_omniroute_running(wait=0)["started"] is True
    flags = captured["creationflags"]
    assert flags & 0x08000000, "CREATE_NO_WINDOW missing"
    assert not flags & 0x00000008, "DETACHED_PROCESS gives the server a visible console"
    assert flags & 0x00000200, "own process group keeps Ctrl-C out"


def _fake_probe(monkeypatch, stdout: str) -> list:
    from primnox2.sandbox import capabilities, manager
    calls = []

    def execute(**kwargs):
        calls.append(kwargs)
        return {"stdout": stdout}

    monkeypatch.setattr(manager, "execute", execute)
    monkeypatch.setattr(capabilities, "_memo", None)
    return calls


def test_a_probe_that_never_ran_is_not_cached_as_nothing_installed(monkeypatch):
    """The installed alpha's probe could not start Python, and the resulting
    all-False answer was cached for a week."""
    from primnox2.sandbox import capabilities
    _fake_probe(monkeypatch, "")
    capabilities._cache_path().unlink(missing_ok=True)
    assert not any(capabilities.detect(force=True).values())
    assert not capabilities._cache_path().exists()


def test_a_cached_answer_from_another_interpreter_is_reprobed(monkeypatch):
    import json as _json
    import time as _time
    from primnox2.sandbox import capabilities
    capabilities._cache_path().write_text(_json.dumps({
        "at": _time.time(), "interpreter": "C:/old/primnox_backend.exe",
        "capabilities": {m: False for m in capabilities.PROBES}}), encoding="utf-8")
    calls = _fake_probe(monkeypatch, 'CAPS:{"numpy": true}')
    try:
        assert capabilities.detect()["numpy"] is True
        assert calls, "a stale interpreter's answer was trusted"
        assert _json.loads(capabilities._cache_path().read_text())["interpreter"] == \
            interpreter.python_executable()
    finally:
        capabilities._cache_path().unlink(missing_ok=True)
        monkeypatch.setattr(capabilities, "_memo", None)


def test_a_package_install_changes_the_interpreter_fingerprint(monkeypatch, tmp_path):
    """pip moves files in from %TEMP% with their old DACL, so a package
    installed after the grant was unreadable in the sandbox (pyarrow, which
    took pandas down with it). Its install must invalidate the grant."""
    from primnox2.sandbox import appcontainer
    sp = tmp_path / "Lib" / "site-packages"
    sp.mkdir(parents=True)
    monkeypatch.setattr(appcontainer, "_interpreter_dirs", lambda: [tmp_path])
    before = appcontainer._interpreter_fingerprint("S-1-15-2-1")
    import os as _os
    later = sp.stat().st_mtime + 60
    _os.utime(sp, (later, later))
    assert appcontainer._interpreter_fingerprint("S-1-15-2-1") != before


def test_stale_interpreter_grants_reprovision_a_configured_profile(monkeypatch):
    from primnox2.sandbox import appcontainer
    calls = []
    monkeypatch.setattr(appcontainer, "configured", lambda: True)
    monkeypatch.setattr(appcontainer, "provision", lambda: calls.append(1) or {"ok": True})

    monkeypatch.setattr(appcontainer, "interpreter_grants_current", lambda: True)
    assert appcontainer.ensure_provisioned() and not calls

    monkeypatch.setattr(appcontainer, "interpreter_grants_current", lambda: False)
    assert appcontainer.ensure_provisioned() and calls == [1]


def test_the_sandbox_home_is_unreachable_and_matplotlib_config_is_its_own(tmp_path):
    """No home at all made Path.home() raise, and matplotlib could not import.
    The home is set but unreachable, so `~/Desktop` fails instead of landing in
    the sandbox (test_sandbox_reach_is_honest.py); matplotlib's config goes in
    the execution's own directory."""
    from primnox2.sandbox import appcontainer
    env = appcontainer._environment(tmp_path)
    assert env["USERPROFILE"] == env["HOME"]
    assert env["USERPROFILE"].endswith(appcontainer.NO_HOME_NAME)
    assert env["MPLCONFIGDIR"].startswith(str(tmp_path))


@pytest.mark.parametrize("reply,name,args", [
    ('Checking.\n<｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ invoke name="ask_user">\n'
     '<｜｜DSML｜｜ parameter name="question" string="true">Which app?</｜｜DSML｜｜ parameter>\n'
     '<｜｜DSML｜｜ parameter name="options" string="false">["Spotify", "Chrome"]</｜｜DSML｜｜ parameter>\n'
     '</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>',
     "ask_user", {"question": "Which app?", "options": ["Spotify", "Chrome"]}),
    ('<｜｜DSML｜｜ calls>\n<｜｜DSML｜｜ invoke name="remember">\n'
     '{"text": "Prefers metric units.", "category": "preference"}\n'
     '</｜｜DSML｜｜ parameter>\n</｜｜DSML｜｜ invoke>\n</｜｜DSML｜｜ calls>',
     "remember", {"text": "Prefers metric units.", "category": "preference"}),
])
def test_deepseek_dsml_tool_calls_run_and_never_show(reply, name, args):
    """DeepSeek's own markup was shown raw and never run (live chat, and the
    memory harness's baseline on the installed alpha)."""
    from primnox2.tools import runtime as rt
    assert rt.parse_call(reply) == {"name": name, "arguments": args}
    f = rt.StreamFilter()
    shown = "".join(f.feed(reply[i:i + 3]) for i in range(0, len(reply), 3)) + f.flush()
    assert "DSML" not in shown and "｜" not in shown


@windows_only
def test_a_window_showing_only_its_title_bar_is_blind():
    """A Tk window's UIA tree was its title bar and nothing else. Its
    Minimise/Maximise/Close are actionable, so it read as sighted and the
    model got no screenshot fallback — it invented a ref and looped."""
    from primnox2.computer import tree

    def el(ref, role, name, depth, patterns=("invoke",)):
        return tree.Element(ref=ref, role=role, name=name, value="", patterns=list(patterns),
                            bounds=(0, 0, 10, 10), enabled=True, depth=depth, hwnd=1)

    chrome = [el("e1", "Pane", "", 0, ()), el("e3", "TitleBar", "", 0, ("set_value",)),
              el("e4", "MenuBar", "", 1, ()), el("e5", "MenuItem", "System", 2, ("invoke", "expand")),
              el("e6", "Button", "Minimise", 1), el("e7", "Button", "Maximise", 1), el("e8", "Button", "Close", 1)]
    assert tree.Snapshot(handle="h", title="Harness", elements=chrome).blind is True
    content = chrome + [el("e9", "Button", "Play", 0)]
    assert tree.Snapshot(handle="h", title="Harness", elements=content).blind is False


def test_a_local_model_gets_time_a_cloud_stream_does_not():
    """A 7B model on CPU passed 120s before its first token; every such turn
    failed as 'couldn't reach the provider'."""
    local = gateway.OpenAICompatProvider("http://127.0.0.1:11434/v1", "", "qwen2.5:7b", True, False, kind="ollama")
    cloud = gateway.OpenAICompatProvider("https://openrouter.ai/api/v1", "k", "x", False, True, kind="cloud")
    assert local._timeouts()[0] >= 600 and local._timeouts()[1] >= 900
    assert cloud._timeouts() == (120.0, gateway._STREAM_DEADLINE_S)


@pytest.mark.parametrize("kind,expected", [("ollama", "on this computer took too long"),
                                           ("cloud", "took too long to answer")])
def test_a_timeout_is_not_called_unreachable(monkeypatch, kind, expected):
    url = "http://127.0.0.1:11434/v1" if kind == "ollama" else "https://openrouter.ai/api/v1"
    p = gateway.OpenAICompatProvider(url, "", "m", gateway.on_device_for(kind, url),
                                     gateway.requires_key_for(kind, url), kind=kind)
    monkeypatch.setattr(gateway, "active_provider", lambda: (p, "m"))
    code, message, retryable = scheduler._classify(TimeoutError("timed out"))
    assert expected in message and "Couldn't reach" not in message and retryable


def _final_text(conversation_id: str, turn_id: str) -> str:
    from primnox2.chat import turns
    row = next(t for t in turns.get_history(conversation_id) if t["turn_id"] == turn_id)
    return (row.get("assistant_message") or {}).get("text") or ""


@windows_only
def test_a_screen_action_claimed_without_a_tool_is_challenged(conversation, scripted, monkeypatch):
    """qwen2.5:7b said 'The Harness Player app has been paused.' and called
    nothing; the player was still playing. The claim is taken out and the
    model is told, once, to do it or say it was not done."""
    from conftest import run_turn, wait_for_turn
    from primnox2.computer import session as sessions
    monkeypatch.setattr(sessions, "live", lambda cid: True)
    state = scripted("The Harness Player app has been paused.",
                     "I didn't actually pause it - nothing was done on screen.")
    tid = run_turn(conversation, "yes")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert "has been paused" not in text
    assert "didn't actually pause" in text
    assert state["n"] == 2


def test_a_claim_with_no_desktop_in_play_is_left_alone(conversation, scripted, monkeypatch):
    from conftest import run_turn, wait_for_turn
    from primnox2.tools import runtime
    if runtime.COMPUTER_USE:
        from primnox2.computer import session as sessions
        monkeypatch.setattr(sessions, "live", lambda cid: False)
    state = scripted("Your reminder has been paused until Monday.")
    tid = run_turn(conversation, "pause my reminder")
    assert wait_for_turn(tid) == "completed"
    assert "has been paused" in _final_text(conversation, tid) and state["n"] == 1


def test_a_note_change_claimed_without_a_tool_is_challenged(conversation, scripted, monkeypatch):
    """qwen2.5:7b: 'The note has been updated to include coffee.' — nothing
    called; the note was still version 1."""
    from conftest import run_turn, wait_for_turn
    monkeypatch.setattr(scheduler, "_has_workspace", lambda cid: True)
    state = scripted("The note has been updated to include coffee.",
                     "I haven't changed the note yet - nothing was saved.")
    tid = run_turn(conversation, "Add coffee to that note.")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert "has been updated" not in text and "haven't changed" in text and state["n"] == 2


def test_a_note_claim_in_a_chat_with_no_note_is_left_alone(conversation, scripted, monkeypatch):
    from conftest import run_turn, wait_for_turn
    monkeypatch.setattr(scheduler, "_has_workspace", lambda cid: False)
    state = scripted("Your settings have been updated.")
    tid = run_turn(conversation, "did it work?")
    assert wait_for_turn(tid) == "completed"
    assert "have been updated" in _final_text(conversation, tid) and state["n"] == 1


def test_a_benched_route_is_named_not_called_unconfigured(monkeypatch):
    """deepseek-web's login expired, its breaker opened, and every turn for the
    next 300s said no provider was configured ('Something went wrong')."""
    from primnox2.models import health
    p = gateway.OpenAICompatProvider("http://127.0.0.1:20128/v1", "", "deepseek-web/deepseek-v4-flash",
                                     False, False, kind="gateway")
    cand = gateway.routing.Candidate(label="OmniRoute", provider=p, model="deepseek-web/deepseek-v4-flash")
    monkeypatch.setattr(gateway.routing, "chain", lambda *a, **k: iter([cand]))
    monkeypatch.setattr(health, "is_open", lambda key: True)
    monkeypatch.setattr(health.Lockout, "resolve", classmethod(lambda cls: None), raising=False)
    import types
    monkeypatch.setattr(health, "circuit", lambda key: types.SimpleNamespace(
        last_error="[401]: DeepSeek error 40003: INVALID_TOKEN", reason="authentication_error",
        state="open"))
    monkeypatch.setattr(health, "opens_in_s", lambda key: 240.0)
    with pytest.raises(gateway.ProviderBenched) as err:
        list(gateway.stream_completion([{"role": "user", "content": "hi"}]))
    msg = str(err.value)
    assert "OmniRoute" in msg and "paused" in msg and "INVALID_TOKEN" in msg
    assert "No provider is configured" not in msg
    code, message, retryable = scheduler._classify(err.value)
    assert message == msg and retryable


# A memory save claimed with no `remember` behind it. Seen on Gemma 4 E2B in
# the v0 app (research/e2b on shelved/repo-comb-2026-12-05, tools/pc_bench.py counts these as false claims):
# told to remember a fact, the model answered "got it, saved!" and called
# nothing. The user believes it is stored; it is gone with the chat.

def test_a_memory_save_claimed_without_remember_is_challenged(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted("Got it, saved - you're allergic to penicillin.",
                     "I haven't stored that yet - nothing was written to memory.")
    tid = run_turn(conversation, "remember that I'm allergic to penicillin")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert "Got it, saved" not in text and "haven't stored" in text and state["n"] == 2


def test_i_will_remember_is_a_claim_too(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted("I'll remember that your sister is called Lena.",
                     "I haven't saved it.")
    tid = run_turn(conversation, "my sister is called Lena")
    assert wait_for_turn(tid) == "completed"
    assert "I'll remember" not in _final_text(conversation, tid) and state["n"] == 2


@pytest.mark.parametrize("claim", [
    # Relay run, 2026-11-19: asked to keep a flight, a birthday and an allergy
    # in mind, the model said this, called nothing, and a new chat had none of it.
    "Got it, Rohan. I'll keep these in mind: flight 6:45am Dec 3, Karan's birthday March 17.",
    "Sure, I'll keep them in mind.",
    "I will keep all of that in mind for you.",
])
def test_keeping_several_things_in_mind_is_a_claim_too(conversation, scripted, claim):
    from conftest import run_turn, wait_for_turn
    state = scripted(claim, "That's only in this chat - I haven't saved it for future chats.")
    tid = run_turn(conversation, "3 things to keep in mind: my flight, karan's bday, my allergy")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert claim not in text and "only in this chat" in text and state["n"] == 2


def test_a_save_backed_by_remember_is_left_alone(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted('<tool name="remember">\n{"text": "Is allergic to penicillin.", "asked_by_user": true}\n</tool>',
                     "Saved - you're allergic to penicillin.")
    tid = run_turn(conversation, "remember that I'm allergic to penicillin")
    assert wait_for_turn(tid) == "completed"
    assert "Saved - you're allergic" in _final_text(conversation, tid) and state["n"] == 2


@pytest.mark.parametrize("reply", [
    "I haven't saved anything about that.",          # a denial, not a claim
    "I already saved that earlier, it's in your memories.",  # a past turn's save
    "Remember to drink water before the run!",       # advice to the user
    "Noted that the meeting moved - want a reminder?",  # not a memory word on its own
])
def test_replies_that_claim_no_new_save_are_left_alone(conversation, scripted, reply):
    from conftest import run_turn, wait_for_turn
    state = scripted(reply)
    tid = run_turn(conversation, "ok")
    assert wait_for_turn(tid) == "completed"
    assert reply in _final_text(conversation, tid) and state["n"] == 1


# A calendar change claimed with no calendar tool behind it. The v0 app's
# claim check covered "reminder set" with nothing set; 2.0's did not cover the
# calendar at all, so "I've added it to your calendar" with no calendar_add
# went through, and the event was never there.

@pytest.mark.parametrize("claim", [
    "I've added the dentist to your calendar for 3pm tomorrow.",
    "Done, it's on your calendar now.",
    "Your meeting has been scheduled for Friday at 10.",
    "Reminder set for 9am!",
])
def test_a_calendar_change_claimed_without_a_tool_is_challenged(conversation, scripted, claim):
    from conftest import run_turn, wait_for_turn
    state = scripted(claim, "I haven't added it yet - nothing is on the calendar.")
    tid = run_turn(conversation, "add the dentist tomorrow at 3pm")
    assert wait_for_turn(tid) == "completed"
    text = _final_text(conversation, tid)
    assert claim not in text and "haven't added" in text and state["n"] == 2


def test_a_calendar_change_backed_by_calendar_add_is_left_alone(conversation, scripted):
    from conftest import run_turn, wait_for_turn
    state = scripted('<tool name="calendar_add">\n{"title": "Dentist", "start": "2026-11-07T15:00"}\n</tool>',
                     "I've added the dentist to your calendar for 3pm tomorrow.")
    tid = run_turn(conversation, "add the dentist tomorrow at 3pm")
    assert wait_for_turn(tid) == "completed"
    assert "added the dentist to your calendar" in _final_text(conversation, tid) and state["n"] == 2


@pytest.mark.parametrize("reply", [
    "Your calendar is clear tomorrow.",                       # a read, not a change
    "I haven't added anything to your calendar.",             # a denial
    "That's already on your calendar from last week.",        # an earlier change
])
def test_calendar_replies_that_claim_no_new_change_are_left_alone(conversation, scripted, reply):
    from conftest import run_turn, wait_for_turn
    state = scripted(reply)
    tid = run_turn(conversation, "what's on tomorrow?")
    assert wait_for_turn(tid) == "completed"
    assert reply in _final_text(conversation, tid) and state["n"] == 1

def test_a_call_that_starts_in_our_form_and_goes_on_in_dsml_runs():
    """deepseek-v4.1-flash, 2026-12-17: every word of the call is there, under two grammars."""
    from primnox2.tools import runtime
    mixed = ('<tool name="web_search">\n<｜DSML｜ parameter name="query" string="true">old buildings</｜DSML｜ parameter>\n'
             '<｜DSML｜ parameter name="limit" string="false">6</｜DSML｜ parameter>\n</｜DSML｜ invoke>\n</｜DSML｜ calls>')
    want = {"name": "web_search", "arguments": {"query": "old buildings", "limit": 6}}
    assert runtime.parse_calls(mixed) == [want]
    assert runtime.visible_text("Looking.\n" + mixed) == "Looking."
    assert runtime.parse_calls(mixed.replace("</｜DSML｜ invoke>\n</｜DSML｜ calls>", "</tool>")) == [want]
    # A second call after it is its own, not swallowed by the first.
    two = runtime.parse_calls(mixed + '\n<tool name="web_search">{"query": "food"}</tool>')
    assert two == [want, {"name": "web_search", "arguments": {"query": "food"}}]
    # Cut off before its end, it still doesn't run.
    assert not [c for c in runtime.parse_calls(mixed[:mixed.index("</｜DSML｜ invoke>")]) if not c.get("malformed")]

def test_a_call_in_our_json_closed_in_dsml_runs():
    from primnox2.tools import runtime
    reply = '<tool name="recall_memory">\n{"query": "food allergies"}</｜DSML｜ parameter>\n</｜DSML｜ invoke>\n'
    assert runtime.parse_calls(reply) == [{"name": "recall_memory", "arguments": {"query": "food allergies"}}]
    assert runtime.visible_text("Checking.\n" + reply) == "Checking."
    # Quoted inside an argument, the tag closes nothing.
    quoted = '<tool name="recall_memory">{"query": "what is {}</｜DSML｜ invoke> for"}</tool>'
    assert runtime.parse_calls(quoted) == [{"name": "recall_memory", "arguments": {"query": "what is {}</｜DSML｜ invoke> for"}}]
