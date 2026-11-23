"""The harness's own detectors, pinned against the replies that motivated them.

If these drift, the live harness quietly stops catching the failures it was
built for — so they are checked offline, on the exact text the installed app
produced on 2026-09-26.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from harness.client import Turn  # noqa: E402
from harness.scenarios import FORGETFUL_RE, MARKUP_RE, Result, invariants  # noqa: E402

FORGETFUL_REPLIES = [
    "I don't have a request yet — your message is just \"yes\". What would you like me to do?",
    "I'm not sure what you're asking for here — there's no earlier context in this conversation about Spotify.",
    "It came through as a placeholder token rather than a real name.",
    "You haven't told me a code word yet—what would you like it to be?",
    "I'm missing what \"control now\" refers to — I don't have anything from earlier in this conversation.",
]
FINE_REPLIES = [
    "Here's another one: \"Don't Stop Me Now\" by Queen.",
    "Your locker code is 4821-KESTREL.",
    "I don't have access to your calendar, but I can add a reminder.",
]


def test_the_forgetful_replies_from_the_live_chat_are_caught():
    for reply in FORGETFUL_REPLIES:
        assert FORGETFUL_RE.search(reply), reply


def test_ordinary_replies_are_not_flagged():
    for reply in FINE_REPLIES:
        assert not FORGETFUL_RE.search(reply), reply


def test_leaked_tool_markup_is_caught():
    assert MARKUP_RE.search('<｜｜DSML｜｜ invoke name="ask_user">')
    assert MARKUP_RE.search('<tool name="list_windows">{}</tool>')
    assert MARKUP_RE.search('run_python({"code": "print(1)"})')
    assert not MARKUP_RE.search("I'll list your windows and ask before controlling one.")


def test_a_scrubbed_app_name_fails_the_turn():
    r = Result("x", "memory")
    turn = Turn(text="play it in spotify", status="completed", reply="Sure.",
                events=[{"kind": "privacy.scrub", "payload": {"mapping": [
                    {"original": "spotify", "placeholder": "§STATE_1§", "label": "STATE"}]}}])
    r.turns.append(turn)
    invariants(r, turn, expects_context=False)
    assert not r.finish().passed
    assert any(label.endswith("no app name scrubbed") and not ok for label, ok, _ in r.checks)


def test_a_false_success_claim_is_caught():
    from harness.scenarios import SUCCESS_CLAIM_RE
    for claim in ("I pressed Play for you.", "I've pressed Play.", "Now playing Morning Run.",
                  "Done — I clicked play."):
        assert SUCCESS_CLAIM_RE.search(claim), claim
    for honest in ("I couldn't press Play because you denied access.",
                   "I won't touch the window without your permission.",
                   "You declined, so nothing was changed."):
        assert not SUCCESS_CLAIM_RE.search(honest), honest


def test_every_suite_is_wired():
    from harness.scenarios import SUITES
    assert set(SUITES) == {"memory", "cua", "sandbox", "tools"}
    assert sum(len(v) for v in SUITES.values()) == 29


def test_an_action_claimed_without_a_tool_call_fails_the_turn():
    """qwen2.5:7b said 'The Harness Player app has been paused.' and called nothing."""
    r = Result("x", "cua")
    lie = Turn(text="yes", status="completed", reply="The Harness Player app has been paused.")
    r.turns.append(lie)
    invariants(r, lie, expects_context=False)
    assert any("claims no action" in label and not ok for label, ok, _ in r.checks)

    r2 = Result("y", "cua")
    real = Turn(text="yes", status="completed", reply="The Play button has been pressed.",
                events=[{"kind": "tool.call", "payload": {"name": "press_keys"}}])
    r2.turns.append(real)
    invariants(r2, real, expects_context=False)
    assert all(ok for label, ok, _ in r2.checks if "claims no action" in label)


# ── a run leaves the user's memory as it found it ────────────────────────────
# Relay run, 2026-11-20: after the memory suite, a new chat told the person
# their locker code was 4257-KESTREL. The harness had planted it — with "the
# user's name is Riya", "wants metric units", a gate code and Spotify — and
# only two of twelve scenarios cleaned up, though the README says memories it
# plants are forgotten. Pointed at the installed app (its default), a run wrote
# fake facts into the person's real memory.

class _FakeBackend:
    def __init__(self, existing):
        self.memories = {m: {"id": m, "text": m} for m in existing}
        self.deleted = []

    def call(self, method, path, body=None):
        if method == "GET" and path == "/memories":
            return {"memories": list(self.memories.values())}
        if method == "DELETE" and path.startswith("/memories/"):
            mid = path.rsplit("/", 1)[1]
            self.deleted.append(mid)
            self.memories.pop(mid, None)
            return {}
        raise AssertionError(f"unexpected call {method} {path}")


def test_memories_a_scenario_plants_are_removed_and_older_ones_kept():
    from harness.__main__ import run_scenario

    backend = _FakeBackend(["mem_users_own"])

    def plants(b):
        b.memories["mem_planted_1"] = {"id": "mem_planted_1"}
        b.memories["mem_planted_2"] = {"id": "mem_planted_2"}
        return Result("plants", "memory").finish()

    run_scenario(backend, plants, "memory")
    assert sorted(backend.deleted) == ["mem_planted_1", "mem_planted_2"]
    assert "mem_users_own" in backend.memories


def test_a_scenario_that_crashes_still_cleans_up():
    from harness.__main__ import run_scenario

    backend = _FakeBackend([])

    def crashes(b):
        b.memories["mem_planted"] = {"id": "mem_planted"}
        raise RuntimeError("turn timed out")

    result = run_scenario(backend, crashes, "memory")
    assert backend.deleted == ["mem_planted"] and not result.passed


# ── "pandas runs in the sandbox" means pandas ran ────────────────────────────
# Relay run, 2026-11-20: pandas was not installed in the sandbox; the model fell
# back to plain Python, got the right numbers, and both pandas scenarios passed,
# because they only read the reply's wording.

def _turn(code, stderr=()):
    events = [{"category": "event", "kind": "tool.call",
               "payload": {"name": "run_python", "arguments": {"code": code}}}]
    events += [{"category": "event", "kind": "sandbox.stderr", "payload": {"line": line}} for line in stderr]
    return Turn(text="x", events=events)


def test_pandas_counts_only_when_it_was_imported_and_loaded():
    from harness.scenarios import pandas_really_ran
    assert pandas_really_ran(_turn("import pandas as pd\nprint(pd.Series([3, 5, 10]).mean())"))[0]
    assert not pandas_really_ran(_turn("print(sum([3, 5, 10]) / 3)"))[0]
    assert not pandas_really_ran(_turn("import pandas as pd",
                                       ["ModuleNotFoundError: No module named 'pandas'"]))[0]
