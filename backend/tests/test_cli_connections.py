"""The three subscription CLIs Primnox can connect: Claude Code, Codex, Antigravity.

Nothing here runs a real CLI. `shutil.which`, the install folders and the status
command are faked, so the tests say what each state looks like to the user
rather than what happens to be installed on the machine running them.
"""
from __future__ import annotations

import time
import types
import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.settings import cli_connections as cc  # noqa: E402


class Ran:
    """A fake CompletedProcess."""

    def __init__(self, code=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = code, out, err


@pytest.fixture
def machine(monkeypatch, tmp_path):
    """A machine with nothing installed. Tests add what they need."""
    found: dict[str, str] = {}
    outputs: dict[tuple, Ran] = {}
    monkeypatch.setattr(cc.shutil, "which", lambda name: found.get(name))
    monkeypatch.setattr(cc, "_home", lambda: tmp_path)
    monkeypatch.setattr(cc, "_local_appdata", lambda: tmp_path / "AppData" / "Local")

    def run(argv, **_kw):
        return outputs.get(tuple(argv[1:]), Ran(1, "", "unexpected call"))

    monkeypatch.setattr(cc, "_run", run)
    return type("M", (), {"found": found, "outputs": outputs, "home": tmp_path})


def state_of(cli_id):
    return {c["id"]: c for c in cc.detect_all()}[cli_id]


def test_three_clis_are_always_listed_in_a_fixed_order(machine):
    assert [c["id"] for c in cc.detect_all()] == ["claude", "codex", "agy"]


def test_nothing_installed_means_not_installed_with_a_command_to_copy(machine):
    for cli in cc.detect_all():
        assert cli["state"] == "not_installed"
        assert cli["install_command"]


# ── Claude Code ──────────────────────────────────────────────────────────────
def test_claude_signed_in_reads_the_json_status(machine):
    machine.found["claude"] = "C:/bin/claude.exe"
    machine.outputs[("--version",)] = Ran(0, "2.1.337 (Claude Code)")
    machine.outputs[("auth", "status", "--json")] = Ran(
        0, json.dumps({"loggedIn": True, "subscriptionType": "pro", "email": "a@b.c"}))
    c = state_of("claude")
    assert c["state"] == "ready"
    assert c["plan"] == "pro"
    assert c["version"] == "2.1.337"
    assert "email" not in c, "the account's email never goes to the screen"


def test_claude_signed_out(machine):
    machine.found["claude"] = "C:/bin/claude.exe"
    machine.outputs[("auth", "status", "--json")] = Ran(0, json.dumps({"loggedIn": False}))
    assert state_of("claude")["state"] == "needs_sign_in"


def test_claude_found_only_in_its_default_install_folder(machine):
    exe = machine.home / ".local" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    machine.outputs[("auth", "status", "--json")] = Ran(0, json.dumps({"loggedIn": True}))
    assert state_of("claude")["state"] == "ready"


def test_claude_status_that_is_not_json_is_a_problem_not_a_crash(machine):
    machine.found["claude"] = "C:/bin/claude.exe"
    machine.outputs[("auth", "status", "--json")] = Ran(0, "garbage")
    assert state_of("claude")["state"] == "needs_sign_in"


# ── Codex ────────────────────────────────────────────────────────────────────
def test_codex_signed_in_is_exit_code_zero(machine):
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(0, "Logged in using ChatGPT")
    assert state_of("codex")["state"] == "ready"


def test_codex_signed_out_is_a_non_zero_exit(machine):
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(1, "Not logged in")
    assert state_of("codex")["state"] == "needs_sign_in"


# ── Antigravity ──────────────────────────────────────────────────────────────
def test_antigravity_has_no_status_command_so_installed_means_ready_to_try(machine):
    """Its docs name no way to ask. The first test message decides."""
    machine.found["agy"] = "C:/bin/agy.exe"
    c = state_of("agy")
    assert c["state"] == "ready"
    assert c["sign_in_unverified"] is True


def test_antigravity_found_in_its_default_folder(machine):
    exe = machine.home / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
    exe.parent.mkdir(parents=True)
    exe.write_text("")
    assert state_of("agy")["state"] == "ready"


# ── Whatever goes wrong while looking ────────────────────────────────────────
def test_a_cli_that_hangs_or_fails_to_start_is_reported_per_cli_not_for_all(machine, monkeypatch):
    machine.found["claude"] = "C:/bin/claude.exe"
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(0, "ok")

    def run(argv, **_kw):
        if "claude" in argv[0]:
            raise TimeoutError("too slow")
        return machine.outputs.get(tuple(argv[1:]), Ran(1))

    monkeypatch.setattr(cc, "_run", run)
    by_id = {c["id"]: c for c in cc.detect_all()}
    assert by_id["claude"]["state"] == "problem"
    assert by_id["claude"]["problem"]["kind"] == "timeout"
    assert by_id["codex"]["state"] == "ready"


def test_the_environment_given_to_a_cli_carries_no_parent_session_routing(monkeypatch):
    """Claude Code run from inside another Claude Code session inherits that
    session's routing and answers as it, not as the user's own login."""
    monkeypatch.setenv("CLAUDE_CODE_SESSION", "x")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://elsewhere")
    monkeypatch.setenv("KEEP_ME", "1")
    env = cc.clean_env()
    assert "CLAUDE_CODE_SESSION" not in env and "ANTHROPIC_BASE_URL" not in env
    assert env["KEEP_ME"] == "1"


# ── Failures in plain words ──────────────────────────────────────────────────
@pytest.mark.parametrize("text,kind", [
    ("Claude Code can't use your Claude subscription, usually because a payment is past due", "billing"),
    ("Please run /login · Invalid API key", "signed_out"),
    ("Error: authentication required", "signed_out"),
    ("You've hit your usage limit. Resets 5pm", "usage_limit"),
    ("429 rate limit exceeded", "usage_limit"),
    ("error: unknown option '--sandbox'", "cli_too_old"),
    ("something nobody planned for", "unknown"),
])
def test_failures_are_sorted_into_kinds_a_person_can_act_on(text, kind):
    got_kind, message = cc.classify_failure("Claude Code", text)
    assert got_kind == kind
    assert message and "Traceback" not in message


def test_a_billing_failure_says_what_to_do_about_it():
    _, message = cc.classify_failure("Claude Code", "a payment is past due")
    assert "payment" in message.lower()


# ── The command each CLI is run with ─────────────────────────────────────────
def test_claude_command_keeps_its_own_tools_off_and_the_prompt_off_argv():
    argv = cc.build_argv("claude", "claude", "haiku", system_file="sys.md")
    assert argv[:2] == ["claude", "-p"]
    assert "--tools" in argv and argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--system-prompt-file") + 1] == "sys.md"


def test_codex_command_is_read_only_ephemeral_and_reads_the_prompt_from_stdin():
    argv = cc.build_argv("codex", "codex", "gpt-5")
    assert argv[:3] == ["codex", "exec", "-"]
    assert "--json" in argv and "--ephemeral" in argv
    assert argv[argv.index("--sandbox") + 1] == "read-only"


def test_antigravity_command_never_skips_permissions():
    argv = cc.build_argv("agy", "agy", "some-model")
    assert "--dangerously-skip-permissions" not in argv
    assert "--sandbox" in argv
    assert argv[argv.index("--model") + 1] == "some-model"


def test_unknown_cli_is_refused():
    with pytest.raises(ValueError):
        cc.build_argv("nope", "nope", "m")


# ── Reading what each CLI printed ────────────────────────────────────────────
def test_codex_final_text_is_the_last_agent_message():
    out = "\n".join(json.dumps(e) for e in [
        {"type": "thread.started"},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "first"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "OK"}},
        {"type": "turn.completed"},
    ])
    assert cc.parse_output("codex", out) == "OK"


def test_codex_turn_failed_raises_with_its_message():
    out = json.dumps({"type": "turn.failed", "error": {"message": "usage limit reached"}})
    with pytest.raises(cc.CliError) as err:
        cc.parse_output("codex", out)
    assert err.value.kind == "usage_limit"


def test_antigravity_final_text_is_the_result_event():
    out = "\n".join(json.dumps(e) for e in [
        {"event": "step_update", "text_delta": "par"},
        {"event": "result", "result": {"response": "OK", "status": "SUCCESS"}},
    ])
    assert cc.parse_output("agy", out) == "OK"


def test_antigravity_auth_error_becomes_signed_out():
    with pytest.raises(cc.CliError) as err:
        cc.parse_output("agy", "authentication required")
    assert err.value.kind == "signed_out"


def test_claude_error_json_is_a_billing_error_not_a_generic_one():
    out = json.dumps({"is_error": True, "result": "a payment is past due"})
    with pytest.raises(cc.CliError) as err:
        cc.parse_output("claude", out)
    assert err.value.kind == "billing"


# ── Use: bridge, profile, test message ───────────────────────────────────────
@pytest.fixture
def wired(monkeypatch):
    """Use with the bridge, the profile store and the test message faked."""
    from primnox2.settings import models as store
    saved, state = {}, {"activated": None, "bridge": True, "reply": "OK"}
    monkeypatch.setattr(cc, "ensure_bridge", lambda: state["bridge"])
    monkeypatch.setattr(cc, "detect", lambda cli: {"id": cli["id"], "state": state.get("state", "ready")})

    def ask(cli_id, model):
        if isinstance(state["reply"], Exception):
            raise state["reply"]
        return state["reply"]

    monkeypatch.setattr(cc, "ask_ok", ask)
    monkeypatch.setattr(store, "save", lambda p: saved.update({p["name"]: p}) or p)
    monkeypatch.setattr(store, "activate", lambda n: state.update(activated=n) or saved[n])
    monkeypatch.setattr(store, "delete", lambda n: saved.pop(n, None) is not None)
    return type("W", (), {"saved": saved, "state": state})


def test_profile_points_each_cli_at_its_own_bridge_path_and_is_a_gateway():
    p = cc.profile_for("codex")
    assert p["name"] == "Codex" and p["base_url"].endswith("/codex/v1")
    assert p["kind"] == "gateway", "gateway, so the Privacy Mirror scrubs every turn"
    assert cc.profile_for("claude")["name"] == "Claude Code (local)"
    assert cc.profile_for("agy")["base_url"].endswith("/agy/v1")


def test_use_saves_the_profile_and_makes_it_active_once_the_test_message_works(wired):
    cc.use("codex")
    assert "Codex" in wired.saved
    assert wired.state["activated"] == "Codex"


def test_use_refuses_a_cli_that_is_not_ready(wired):
    wired.state["state"] = "needs_sign_in"
    with pytest.raises(cc.CliError) as err:
        cc.use("claude")
    assert err.value.kind == "signed_out"
    assert wired.state["activated"] is None


def test_use_does_not_switch_when_the_test_message_fails(wired):
    """The 9 Dec case: signed in, but the account cannot reply."""
    wired.state["reply"] = cc.CliError("billing", "payment problem")
    with pytest.raises(cc.CliError) as err:
        cc.use("claude")
    assert err.value.kind == "billing"
    assert wired.state["activated"] is None


def test_use_says_so_when_the_bridge_will_not_start(wired):
    wired.state["bridge"] = False
    with pytest.raises(cc.CliError) as err:
        cc.use("claude")
    assert err.value.kind == "unknown" and "bridge" in err.value.message.lower()


def test_disconnect_removes_the_profile_only(wired):
    cc.use("codex")
    assert cc.disconnect("codex") is True
    assert "Codex" not in wired.saved


def test_sign_in_and_install_open_a_terminal_with_the_clis_own_command(monkeypatch):
    opened = []
    monkeypatch.setattr(cc, "_open_terminal", lambda command: opened.append(command))
    cc.open_sign_in("codex")
    cc.open_install("agy")
    assert opened == ["codex login", "irm https://antigravity.google/cli/install.ps1 | iex"]


def test_sign_in_for_an_unknown_cli_is_refused(monkeypatch):
    monkeypatch.setattr(cc, "_open_terminal", lambda c: None)
    with pytest.raises(ValueError):
        cc.open_sign_in("nope")


def test_the_active_cli_is_reported_in_use(machine, monkeypatch):
    from primnox2.settings import models as store
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(0)
    monkeypatch.setattr(store, "active_name", lambda: "Codex")
    assert {c["id"]: c for c in cc.detect_all()}["codex"]["state"] == "in_use"


def test_antigravity_gets_an_empty_print_value_plan_mode_and_a_no_tools_instruction():
    """-p takes the prompt as its value, so with the prompt on stdin it is given
    an empty one. Plan mode stops edits; the instruction stops it trying tools,
    which headless mode denies and then answers with nothing."""
    argv = cc.build_argv("agy", "agy", "")
    assert argv[argv.index("-p") + 1] == ""
    assert argv[argv.index("--mode") + 1] == "plan"
    sent = json.loads(cc.stdin_for("agy", "be brief", "hi"))
    assert "Do not use any tools" in sent["message"]["content"]
    assert "be brief" in sent["message"]["content"] and "hi" in sent["message"]["content"]


def test_antigravity_empty_reply_is_an_error_not_a_blank_answer():
    out = json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": ""}})
    with pytest.raises(cc.CliError):
        cc.parse_output("agy", out)


def test_codex_and_antigravity_profiles_carry_a_model_name_because_an_empty_one_means_no_provider():
    """The gateway falls back to the echo provider when a profile has no model."""
    for cli_id in ("codex", "agy"):
        assert cc.profile_for(cli_id)["model"] == "default"


def test_the_default_model_leaves_the_choice_to_the_cli():
    for cli_id in ("codex", "agy"):
        assert "--model" not in cc.build_argv(cli_id, cli_id, "default")
        assert "-m" not in cc.build_argv(cli_id, cli_id, "default")


# ── Model picker ─────────────────────────────────────────────────────────────
AGY_MODELS_OUT = ("Fetching available models...\n"
                  "gemini-4-hydrogen-high\tGemini 4 Hydrogen (High)\n"
                  "gemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n")


def test_antigravity_models_come_from_its_own_list_with_default_first(machine):
    machine.found["agy"] = "C:/bin/agy.exe"
    machine.outputs[("models",)] = Ran(0, AGY_MODELS_OUT)
    assert cc.list_models("agy") == ["default", "gemini-4-hydrogen-high", "gemini-4-hydrogen-low"]


def test_a_failing_model_list_still_leaves_default(machine):
    machine.found["agy"] = "C:/bin/agy.exe"
    machine.outputs[("models",)] = Ran(1, "", "boom")
    assert cc.list_models("agy") == ["default"]


def test_claude_models_are_its_aliases(machine):
    assert cc.list_models("claude") == ["sonnet", "opus", "haiku"]


def test_use_saves_the_fetched_models_so_the_picker_has_them(wired, monkeypatch):
    monkeypatch.setattr(cc, "list_models", lambda cli_id: ["default", "m1"])
    cc.use("agy")
    assert wired.saved["Antigravity"]["models"] == ["default", "m1"]


def test_the_connected_cli_reports_its_models_and_chosen_model(machine, monkeypatch):
    from primnox2.settings import models as store
    machine.found["agy"] = "C:/bin/agy.exe"
    machine.outputs[("models",)] = Ran(0, AGY_MODELS_OUT)
    monkeypatch.setattr(store, "active_name", lambda: "Antigravity")
    monkeypatch.setattr(store, "profiles", lambda: [{"name": "Antigravity", "model": "gemini-4-hydrogen-low"}])
    card = {c["id"]: c for c in cc.detect_all()}["agy"]
    assert card["state"] == "in_use"
    assert card["model"] == "gemini-4-hydrogen-low"
    assert "gemini-4-hydrogen-high" in card["models"]


def test_a_cli_profile_is_recognised_so_the_bridge_can_start_with_primnox():
    assert cc.is_cli_profile("Antigravity") and cc.is_cli_profile("Codex")
    assert cc.is_cli_profile("Claude Code (local)")
    assert not cc.is_cli_profile("OmniRoute") and not cc.is_cli_profile(None)


def test_starting_primnox_with_a_cli_active_starts_the_bridge_and_otherwise_does_not(monkeypatch):
    started = []
    monkeypatch.setattr(cc, "ensure_bridge", lambda: started.append(1) or True)
    cc.start_bridge_for_active("OmniRoute")
    assert started == []
    cc.start_bridge_for_active("Codex")
    assert started == [1]


def test_an_account_the_vendor_will_not_serve_is_its_own_kind_with_what_to_do():
    kind, message = cc.classify_failure(
        "Antigravity", "Eligibility check failed: Your current account is not eligible for Antigravity.")
    assert kind == "not_eligible"
    assert "verify" in message.lower() and "another" in message.lower()


# ── Streaming ────────────────────────────────────────────────────────────────
def test_a_text_delta_is_read_only_from_the_agent_response_step():
    line = json.dumps({"event": "step_update", "step_update": {
        "step_type": "agent_response", "state": "ACTIVE", "text_delta": "Blue "}})
    assert cc.agy_text_delta(line) == "Blue "
    tool = json.dumps({"event": "step_update", "step_update": {"step_type": "tool", "text_delta": "x"}})
    assert cc.agy_text_delta(tool) is None
    assert cc.agy_text_delta("not json") is None
    assert cc.agy_text_delta(json.dumps({"event": "init"})) is None


def test_plain_text_streams_through_unchanged():
    hold = cc.MarkupHold()
    assert hold.feed("Hello ") + hold.feed("world.") + hold.finish() == "Hello world."


def test_text_before_tool_markup_streams_and_the_markup_is_held_back():
    hold = cc.MarkupHold()
    out = hold.feed("Let me check. ") + hold.feed('<tool_call>{"name": "x"') + hold.feed("}</tool_call>")
    assert out == "Let me check. "
    assert hold.held.startswith("<tool_call>") and hold.held.endswith("</tool_call>")


def test_a_lone_angle_bracket_that_is_not_markup_is_released_at_the_end():
    hold = cc.MarkupHold()
    out = hold.feed("if a < b then") + hold.finish()
    assert out == "if a < b then"


def test_antigravity_is_told_to_do_the_work_instead_of_asking_to_proceed():
    """2026-12-10: run with --mode plan, it answered "make a calculator" with a
    plan and "should I proceed?", so nothing was made and nothing opened."""
    sent = json.loads(cc.stdin_for("agy", "SYSTEM", "make a calculator"))["message"]["content"]
    assert "Do not write a plan" in sent
    assert "ask for permission to proceed" in sent


def test_starting_primnox_with_antigravity_active_has_it_started_before_the_first_reply(monkeypatch):
    """agy spends 6-7 s starting before it reads a prompt; the bridge can do that early."""
    monkeypatch.setattr(cc, "ensure_bridge", lambda: True)
    monkeypatch.setattr(cc, "_chosen_model", lambda name: "default")
    warmed = []
    monkeypatch.setattr(cc, "warm_agy", lambda model="": warmed.append(model))
    cc.start_bridge_for_active("Codex")
    assert warmed == []
    cc.start_bridge_for_active("Antigravity")
    assert warmed == ["default"]


def test_asking_the_bridge_to_warm_never_stops_anything(monkeypatch):
    def refuse(*a, **k):
        raise OSError("connection refused")
    monkeypatch.setattr(cc.urllib.request, "urlopen", refuse)
    cc.warm_agy("default")  # a bridge that is not there only means a cold first reply


def test_a_bridge_running_older_code_is_asked_to_make_way(monkeypatch, tmp_path):
    """The bridge outlives Primnox; a changed one never ran until the PC restarted."""
    script = tmp_path / "bridge.py"
    script.write_text("# new", encoding="utf-8")
    monkeypatch.setattr(cc, "_BRIDGE_SCRIPT", script)
    asked = []
    monkeypatch.setattr(cc.urllib.request, "urlopen", lambda req, timeout=0: asked.append(req.full_url) or io.BytesIO(b"{}"))
    monkeypatch.setattr(cc, "bridge_healthy", lambda: False)

    monkeypatch.setattr(cc, "_bridge_code", lambda: str(script.stat().st_mtime_ns))
    cc._retire_stale_bridge()
    assert asked == [], "the bridge running this very code stays"

    monkeypatch.setattr(cc, "_bridge_code", lambda: "older")
    cc._retire_stale_bridge()
    assert asked and asked[0].endswith("/quit")

    asked.clear()
    monkeypatch.setattr(cc, "_bridge_code", lambda: None)
    cc._retire_stale_bridge()
    assert asked == [], "nothing is asked when no bridge is running"


AGY_USAGE = json.dumps({"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": [{
    "name": "Gemini Models", "buckets": [
        {"id": "gemini-weekly", "name": "Weekly Limit Remaining", "window": "weekly",
         "remaining_fraction": 0.879, "reset_time": "2026-12-24T19:07:07Z"},
        {"id": "gemini-5h", "name": "Five Hour Limit Remaining", "window": "5h",
         "remaining_fraction": 0.944, "reset_time": "2026-12-18T22:01:25Z"},
        {"id": "broken", "name": "No number"}]}]}}})


def test_what_is_left_of_antigravity_is_read_from_its_usage_command():
    """Nothing in Primnox asked, so the limits were shown nowhere."""
    limits = cc.parse_agy_usage(AGY_USAGE)
    assert [(l["name"], round(l["remaining"], 3), l["resets_at"]) for l in limits] == [
        ("Weekly", 0.879, "2026-12-24T19:07:07Z"), ("Five-hour", 0.944, "2026-12-18T22:01:25Z")]
    assert cc.parse_agy_usage("not json") == [] and cc.parse_agy_usage("{}") == []


def test_the_quota_is_kept_and_an_old_one_is_given_while_a_new_one_is_asked(monkeypatch):
    calls = []
    monkeypatch.setattr(cc, "_quota_cache", {})
    monkeypatch.setattr(cc, "find", lambda cli: "agy")
    monkeypatch.setattr(cc, "_run", lambda argv: calls.append(argv) or types.SimpleNamespace(returncode=0, stdout=AGY_USAGE))
    first = cc.quota("agy")
    assert first and len(calls) == 1
    assert cc.quota("agy") == first and len(calls) == 1, "kept, not asked again"
    cc._quota_cache["agy"] = (time.monotonic() - cc.QUOTA_TTL_S - 1, first)
    assert cc.quota("agy") == first, "an old answer is given at once"
    deadline = time.monotonic() + 2
    while len(calls) < 2 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert len(calls) == 2, "and a new one asked for in the background"
    assert cc.quota("claude") is None, "Claude Code has no command for it"
