"""The subscription CLI Primnox can connect, Codex, and the two it may not any more.

Nothing here runs a real CLI. `shutil.which`, the install folders and the status
command are faked, so the tests say what each state looks like to the user
rather than what happens to be installed on the machine running them.
"""
from __future__ import annotations

import io
import json
import os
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
def machine(monkeypatch):
    """A machine with nothing installed. Tests add what they need."""
    found: dict[str, str] = {}
    outputs: dict[tuple, Ran] = {}
    monkeypatch.setattr(cc.shutil, "which", lambda name: found.get(name))

    def run(argv, **_kw):
        return outputs.get(tuple(argv[1:]), Ran(1, "", "unexpected call"))

    monkeypatch.setattr(cc, "_run", run)
    return type("M", (), {"found": found, "outputs": outputs})


def state_of(cli_id):
    return {c["id"]: c for c in cc.detect_all()}[cli_id]


def test_only_codex_is_offered(machine):
    assert [c["id"] for c in cc.detect_all()] == ["codex"]


def test_nothing_installed_means_not_installed_with_a_command_to_copy(machine):
    for cli in cc.detect_all():
        assert cli["state"] == "not_installed"
        assert cli["install_command"]


# ── Codex ────────────────────────────────────────────────────────────────────
def test_codex_signed_in_is_exit_code_zero(machine):
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(0, "Logged in using ChatGPT")
    assert state_of("codex")["state"] == "ready"


def test_codex_signed_out_is_a_non_zero_exit(machine):
    machine.found["codex"] = "C:/bin/codex.cmd"
    machine.outputs[("login", "status")] = Ran(1, "Not logged in")
    assert state_of("codex")["state"] == "needs_sign_in"


# ── Whatever goes wrong while looking ────────────────────────────────────────
def test_a_cli_that_hangs_is_reported_and_not_raised(machine, monkeypatch):
    machine.found["codex"] = "C:/bin/codex.cmd"

    def run(argv, **_kw):
        raise TimeoutError("too slow")

    monkeypatch.setattr(cc, "_run", run)
    assert state_of("codex")["state"] == "problem"
    assert state_of("codex")["problem"]["kind"] == "timeout"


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
def test_codex_command_is_read_only_ephemeral_and_reads_the_prompt_from_stdin():
    argv = cc.build_argv("codex", "codex", "gpt-5")
    assert argv[:3] == ["codex", "exec", "-"]
    assert "--json" in argv and "--ephemeral" in argv
    assert argv[argv.index("--sandbox") + 1] == "read-only"


def test_unknown_cli_is_refused():
    for cli_id in ("nope", "claude", "agy"):
        with pytest.raises(ValueError):
            cc.build_argv(cli_id, cli_id, "m")


def test_the_instructions_stand_above_the_prompt():
    assert cc.stdin_for("be brief", "hi") == "be brief\n\nhi"
    assert cc.stdin_for("", "hi") == "hi"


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


def test_use_saves_the_profile_and_makes_it_active_once_the_test_message_works(wired):
    cc.use("codex")
    assert "Codex" in wired.saved
    assert wired.state["activated"] == "Codex"


def test_use_refuses_a_cli_that_is_not_ready(wired):
    wired.state["state"] = "needs_sign_in"
    with pytest.raises(cc.CliError) as err:
        cc.use("codex")
    assert err.value.kind == "signed_out"
    assert wired.state["activated"] is None


def test_use_does_not_switch_when_the_test_message_fails(wired):
    """The 9 Dec case: signed in, but the account cannot reply."""
    wired.state["reply"] = cc.CliError("billing", "payment problem")
    with pytest.raises(cc.CliError) as err:
        cc.use("codex")
    assert err.value.kind == "billing"
    assert wired.state["activated"] is None


def test_use_says_so_when_the_bridge_will_not_start(wired):
    wired.state["bridge"] = False
    with pytest.raises(cc.CliError) as err:
        cc.use("codex")
    assert err.value.kind == "unknown" and "couldn't start its connection" in err.value.message


def test_disconnect_removes_the_profile_only(wired):
    cc.use("codex")
    assert cc.disconnect("codex") is True
    assert "Codex" not in wired.saved


def test_sign_in_and_install_open_a_terminal_with_the_clis_own_command(monkeypatch):
    opened = []
    monkeypatch.setattr(cc, "_open_terminal", lambda command: opened.append(command))
    cc.open_sign_in("codex")
    cc.open_install("codex")
    assert opened == ["codex login", "npm i -g @openai/codex"]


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


def test_the_codex_profile_carries_a_model_name_because_an_empty_one_means_no_provider():
    """The gateway falls back to the echo provider when a profile has no model."""
    assert cc.profile_for("codex")["model"] == "default"


def test_the_default_model_leaves_the_choice_to_the_cli():
    assert "-m" not in cc.build_argv("codex", "codex", "default")


def test_a_cli_profile_is_recognised_so_the_bridge_can_start_with_primnox():
    assert cc.is_cli_profile("Codex")
    for other in ("Antigravity", "Claude Code (local)", "My gateway", None):
        assert not cc.is_cli_profile(other)


def test_starting_primnox_with_a_cli_active_starts_the_bridge_and_otherwise_does_not(monkeypatch):
    started = []
    retired = []
    monkeypatch.setattr(cc, "ensure_bridge", lambda: started.append(1) or True)
    monkeypatch.setattr(cc, "_retire_stale_bridge", lambda: retired.append(1))
    cc.start_bridge_for_active("My gateway")
    assert started == [] and retired == [1], "a bridge left from before still offered Claude and Antigravity"
    cc.start_bridge_for_active("Codex")
    assert started == [1]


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


def test_another_program_on_the_bridges_port_is_not_told_to_quit(monkeypatch):
    """Asked at every launch now, so it has to be sure whom it is talking to."""
    for said in (b'{"status": "up"}', b'[]', b'{"ok": true, "code": "1"}'):
        monkeypatch.setattr(cc.urllib.request, "urlopen", lambda url, timeout=0, said=said: io.BytesIO(said))
        assert cc._bridge_code() is None
    monkeypatch.setattr(cc.urllib.request, "urlopen", lambda url, timeout=0: io.BytesIO(b'{"clis": [], "code": "7"}'))
    assert cc._bridge_code() == "7"


# ── The bridge's key ─────────────────────────────────────────────────────────
def test_the_bridges_key_is_made_once_and_only_the_person_can_read_it(monkeypatch, tmp_path):
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path / "new"))
    key = cc.bridge_key()
    assert len(key) > 30 and cc.bridge_key() == key, "the bridge outlives Primnox, so the next launch needs the same one"
    path = tmp_path / "new" / cc.KEY_FILE
    if os.name != "nt":
        assert path.stat().st_mode & 0o077 == 0
    path.write_text("")
    assert cc.bridge_key(), "a file cut off while it was written is made again, never taken for no key"


def test_with_nowhere_to_keep_a_key_nobody_gets_in(monkeypatch, tmp_path):
    (tmp_path / "a file").write_text("")
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path / "a file"))
    assert cc.bridge_key() and cc.bridge_key() != cc.bridge_key()


def test_the_key_goes_to_the_bridge_and_nowhere_else():
    from primnox2.models.gateway import OpenAICompatProvider
    bridge = f"http://127.0.0.1:{cc.BRIDGE_PORT}/codex/v1"
    assert OpenAICompatProvider(bridge, "", "default", kind="gateway").api_key == cc.bridge_key()
    for other in ("http://127.0.0.1:11434/v1", f"http://example.com:{cc.BRIDGE_PORT}/codex/v1", "https://api.openai.com/v1",
                  f"http://127.0.0.1:{cc.BRIDGE_PORT}/other/v1", "", "http://["):
        assert OpenAICompatProvider(other, "", "m").api_key == ""


# ── The two plans Primnox may not send requests through ──────────────────────
BRIDGE = f"http://127.0.0.1:{cc.BRIDGE_PORT}"


@pytest.mark.parametrize("base,who", [
    (f"{BRIDGE}/v1", "Anthropic"), (f"{BRIDGE}/claude/v1", "Anthropic"), (f"{BRIDGE}/agy/v1", "Google"),
    (f"http://localhost:{cc.BRIDGE_PORT}/v1/", "Anthropic"),
])
def test_an_address_of_a_claude_plan_or_antigravity_is_refused_with_what_to_do(base, who):
    why = cc.plan_refused(base)
    assert why and who in why and "API key" in why and "Settings › Models" in why


@pytest.mark.parametrize("base", [
    f"{BRIDGE}/codex/v1", "http://127.0.0.1:11434/v1", "https://api.anthropic.com", "https://example.com:4119/v1", "", None, "http://[",
])
def test_every_other_address_is_left_alone(base):
    assert cc.plan_refused(base) is None


@pytest.fixture
def saved_plans():
    """An install from before: both plans saved beside Codex and a model of the person's own."""
    from primnox2.settings import models as store
    from primnox2.storage import db

    def clean():
        with db.tx() as c:
            c.execute("DELETE FROM settings WHERE key LIKE 'provider.%'")
    clean()
    kept = {k: os.environ.get(k) for k in ("PRIMNOX_BASE_URL", "PRIMNOX_API_TYPE", "PRIMNOX_MODEL", "PRIMNOX_API_KEY",
                                           "PRIMNOX_PROVIDER_KIND", "PRIMNOX_REPLY_TIMEOUT_S", "PRIMNOX_PROVIDER")}
    os.environ.pop("PRIMNOX_PROVIDER", None)
    for name, path in (("Claude Code (local)", "/v1"), ("Antigravity", "/agy/v1"), ("Codex", "/codex/v1")):
        store.save({"name": name, "base_url": BRIDGE + path, "api_type": "openai", "kind": "gateway", "model": "default"})
    store.save({"name": "Mine", "base_url": "http://127.0.0.1:1/v1", "api_type": "openai", "kind": "local", "model": "m"})
    yield store
    clean()
    for k, v in kept.items():
        os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def test_saved_plans_leave_the_list_at_launch_but_for_the_one_in_use(saved_plans):
    saved_plans.activate("Antigravity")
    assert saved_plans.drop_refused_plans() == ["Claude Code (local)"]
    names = {p["name"] for p in saved_plans.profiles()}
    assert {"Antigravity", "Codex", "Mine"} <= names and "Claude Code (local)" not in names
    saved_plans.activate("Mine")
    assert saved_plans.drop_refused_plans() == ["Antigravity"]
    assert saved_plans.drop_refused_plans() == []


def test_a_chat_on_a_claude_plan_sends_nothing_and_says_why(saved_plans, monkeypatch):
    from primnox2.kernel import scheduler
    from primnox2.models import gateway, routing
    saved_plans.activate("Claude Code (local)")
    monkeypatch.setattr(routing, "fallback_candidates", lambda allow_cloud: [])
    sent = []
    monkeypatch.setattr(gateway, "_open_stream", lambda *a, **k: sent.append(a) or iter(["no"]))
    with pytest.raises(gateway.PlanNotAllowed) as err:
        list(gateway.stream_completion([{"role": "user", "content": "hi"}]))
    assert sent == []
    code, message, retryable = scheduler._classify(err.value)
    assert code == "model_unavailable" and "Anthropic" in message and retryable is False


def test_the_reason_is_still_said_when_the_fallback_fails_too(saved_plans, monkeypatch):
    """Tried in the real app: Codex, saved but not running, turned it into "Couldn't reach the model provider"."""
    from primnox2.models import gateway, health
    health.reset()
    monkeypatch.setattr(gateway, "AGAIN_AFTER_S", ())
    saved_plans.activate("Claude Code (local)")

    def down(*a, **k):
        raise ConnectionRefusedError("refused")
        yield
    monkeypatch.setattr(gateway, "_open_stream", down)
    try:
        with pytest.raises(gateway.PlanNotAllowed):
            list(gateway.stream_completion([{"role": "user", "content": "hi"}]))
    finally:
        health.reset()


def test_when_another_model_answers_instead_the_notice_says_why():
    from primnox2.models import gateway
    notice = gateway.failover_notice([
        {"provider": "active", "model": "sonnet", "status": "skipped", "reason": "plan_not_allowed", "error": cc.plan_refused(f"{BRIDGE}/v1")},
        {"provider": "Mine", "model": "m", "status": "ok", "local": False}])
    assert "Anthropic" in notice and "plan_not_allowed" not in notice and notice.endswith("This reply came from Mine (m, cloud).")


def test_neither_is_ever_a_fallback_nor_read_by_memory(saved_plans):
    from primnox2.memory import agent
    from primnox2.models import routing
    saved_plans.activate("Codex")
    assert {c.label for c in routing.fallback_candidates(allow_cloud=True)}.isdisjoint({"Claude Code (local)", "Antigravity"})
    saved_plans.activate("Antigravity")
    assert agent._active_endpoint() is None


def test_the_installed_app_is_its_own_bridge(monkeypatch, tmp_path):
    """There is no Python in it to run a script with: it never had a bridge, and no ChatGPT plan could be connected."""
    exe = tmp_path / "primnox_backend.exe"
    exe.write_text("x")
    assert cc._bridge_argv() == [sys.executable, str(cc._BRIDGE_SCRIPT)]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert cc._bridge_argv() == [str(exe), "--bridge"]
    assert cc.bridge_code() == str(exe.stat().st_mtime_ns)


def test_a_bridge_goes_with_the_primnox_that_started_it(monkeypatch, tmp_path):
    """On Windows it would hold on to the files an update replaces, and the next Primnox starts one of its own."""
    import socket
    import subprocess
    import time
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setattr(cc, "BRIDGE_PORT", port)
    monkeypatch.setenv("PRIMNOX2_HOME", str(tmp_path))
    backend = str(cc._BRIDGE_SCRIPT.parent)
    primnox = subprocess.Popen([sys.executable, "-c", f"import sys; sys.path.insert(0, {backend!r})\n"
                                "from primnox2.settings import cli_connections as c\n"
                                f"c.BRIDGE_PORT = {port}\nprint(c.ensure_bridge(), flush=True)\nsys.stdin.read()"],
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert primnox.stdout.readline().strip() == "True"
        assert cc._bridge_code().endswith(f" for {primnox.pid}"), "it is another Primnox's, so not kept"
    finally:
        primnox.kill()
        primnox.wait(10)
    until = time.monotonic() + 8
    while cc.bridge_healthy() and time.monotonic() < until:
        time.sleep(0.1)
    assert not cc.bridge_healthy()
