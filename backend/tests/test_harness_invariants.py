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
