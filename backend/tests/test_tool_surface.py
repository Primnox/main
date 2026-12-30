"""What a small model is actually shown, and why it matters.

The goal these defend is the one that was asked for in plain words: a 0.5B
model should be able to do basic desktop things. Measured on qwen2.5:0.5b
across ten desktop tasks, replaying the real message shapes through the real
parser and the real registry:

    baseline                          right tool  1/10
    + success-path continuation                   4/10
    + ownership line                              5/10
    + capability retrieval                        7/10
    (ceiling: desktop tools only)                 8/10

Each step was measured before it was kept, and one of them — the ownership
line — barely moved the number and is kept only because it is true and cheap.
The harness is `scripts/bench_tool_surface.py`.

The two findings worth protecting with tests are both about asymmetries that
nobody had noticed:

  `format_result` told the model how to continue only when something FAILED.
  On success it said nothing, and a 0.5B pattern-matched the previous message
  — a success report — and wrote another success report. Nine of ten replies
  were fabricated outcomes: "I have successfully controlled the Notepad
  window". None of it had happened.

  A general-purpose tool is where a small model goes when it is unsure.
  `run_python` was winning desktop tasks it cannot possibly perform, and no
  amount of description fixed it, because the model was not reading that far.
"""
from __future__ import annotations

import pytest

from primnox2.tools import registry, runtime


# ── The success path has to say what happens next ───────────────────────────

def test_a_successful_result_says_a_turn_can_continue():
    """The asymmetry this closes: the model was told how to carry on only
    when something went wrong."""
    text = runtime.format_result(
        {"tool": "control_window", "status": "success",
         "summary": "Session open on Untitled - Notepad"})
    assert "<tool" in text
    assert "next" in text.lower()


def test_a_successful_result_forbids_inventing_the_outcome():
    """The measured failure, in the model's own words: "I have successfully
    controlled the Notepad window", when nothing had been controlled."""
    text = runtime.format_result(
        {"tool": "control_window", "status": "success", "summary": "ok"})
    assert "Do not write a result you were not given" in text


def test_a_failing_result_still_explains_how_to_retry():
    """The older half of the same idea, which must not regress."""
    text = runtime.format_result(
        {"tool": "run_python", "status": "error", "summary": "boom"})
    assert "To retry" in text
    assert "code fence" in text


def test_success_and_failure_say_different_things():
    """If they converged, one of the two situations would be getting advice
    written for the other."""
    ok = runtime.format_result({"tool": "t", "status": "success", "summary": "s"})
    bad = runtime.format_result({"tool": "t", "status": "error", "summary": "s"})
    assert ok != bad
    assert "To retry" not in ok


# ── Capability retrieval ────────────────────────────────────────────────────

def test_focusing_on_the_desktop_hides_the_general_purpose_tools():
    """`run_python` was winning tasks it cannot perform — it cannot see or
    touch another application's window."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build, so there is no desktop "
                    "family to narrow to")
    focused = registry.describe_for_prompt(focus="desktop")
    assert "read_window" in focused
    assert "run_python" not in focused


def test_focusing_on_the_desktop_keeps_the_tools_the_prompt_mandates():
    """Narrowing must not contradict the prompt that does the narrowing.

    `focus` was an allowlist, so opening a control session removed everything
    outside the desktop family — including three tools the system prompt gives
    standing instructions to call ("call `ask_user` with the real
    alternatives", "when the user tells you to remember something ... call
    `remember`"). Combined with "Do not invent tool names", that told the model
    to use tools it could not see.

    Reported from the running app as "context retrieval is dead, it does the
    same task on and on": with no way to recall what it had already tried and
    no way to ask which window was meant, the model reissued the same two calls
    until the step budget ran out. The grant lives 300s, so it outlasted the
    desktop work that triggered it.
    """
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build, so there is no desktop "
                    "family to narrow to")
    focused = registry.describe_for_prompt(focus="desktop")
    for tool in ("ask_user", "remember", "recall_memory", "recall_conversation"):
        assert tool in focused, f"{tool} was narrowed away by focus=desktop"
    # And the thing narrowing exists for is still narrowed away.
    assert "run_python" not in focused
    assert "create_workspace" not in focused


def test_narrowing_still_narrows_when_the_desktop_family_is_absent():
    """The empty-guard has to test the DESKTOP set, not the result.

    With ALWAYS_ADVERTISED folded in, the chosen list is never empty, so a
    guard written as `if chosen:` would stop guarding — and a build without
    Computer Use would advertise four tools instead of its whole catalogue.
    """
    if runtime.COMPUTER_USE:
        pytest.skip("this asserts the no-Computer-Use build's behaviour")
    focused = registry.describe_for_prompt(focus="desktop")
    assert "run_python" in focused, "narrowed to nothing on a build with no desktop family"


def test_no_focus_shows_everything():
    """The turn where the model is deciding which family of work it is in
    needs to see both families."""
    everything = registry.describe_for_prompt()
    assert "run_python" in everything
    if runtime.COMPUTER_USE:
        assert "list_windows" in everything


def test_narrowing_advertises_less_without_removing_anything():
    """The property that makes this safe: the registry executes whatever is
    registered, and the catalogue only advertises. A tool left out of the
    description is still callable."""
    registry.describe_for_prompt(focus="desktop")
    assert registry.get("run_python") is not None
    assert "run_python" in registry.tool_names()


def test_an_unknown_focus_narrows_nothing():
    """A typo in a focus name must not silently empty the catalogue."""
    assert registry.describe_for_prompt(focus="nonsense") == \
        registry.describe_for_prompt()


# ── The mirror case: narrowing AWAY from the desktop ────────────────────────

def test_no_desktop_focus_drops_exactly_the_desktop_family():
    """2026-09-13: the generalization of focus. Removes DESKTOP_TOOLS and
    nothing else — deliberately NOT the memory-tool cluster, which stays
    whole-catalogue-or-nothing after isolating it on its own was measured to
    make recall worse, not better (.primnox/construction/predictions.md)."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build, so there is no desktop "
                    "family to narrow away")
    focused = registry.describe_for_prompt(focus="no_desktop")
    for tool in registry.DESKTOP_TOOLS - registry.ALWAYS_ADVERTISED:
        assert f'<tool name="{tool}"' not in focused, f"{tool} should be narrowed away by focus=no_desktop"
    # Except what answers requests that do not sound like desktop work — the
    # user's files, and opening something for them (2026-09-26, Ornith 9B).
    for tool in ("list_folder", "change_files", "open_item"):
        assert f'<tool name="{tool}"' in focused, f"{tool} must survive focus=no_desktop"


def test_no_desktop_focus_keeps_everything_else():
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build")
    focused = registry.describe_for_prompt(focus="no_desktop")
    for tool in ("run_python", "ask_user", "remember", "recall_memory",
                 "recall_conversation", "create_workspace"):
        assert tool in focused, f"{tool} was wrongly narrowed away by focus=no_desktop"


def test_focus_never_leaves_the_model_with_no_tools():
    """On a build without the desktop tools registered, narrowing to them
    would advertise an empty list."""
    hidden = {name: spec for name, spec in registry._REGISTRY.items()
              if name in registry.DESKTOP_TOOLS}
    for name in hidden:
        del registry._REGISTRY[name]
    try:
        assert registry.describe_for_prompt(focus="desktop").strip()
    finally:
        registry._REGISTRY.update(hidden)


def test_the_focused_prompt_is_materially_smaller():
    """The saving is per desktop turn, and tool descriptions are re-sent on
    every iteration of the tool loop."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    wide = len(registry.describe_for_prompt())
    narrow = len(registry.describe_for_prompt(focus="desktop"))
    assert narrow < wide * 0.8, f"{narrow} against {wide} is not a saving"


# ── When focus is chosen ────────────────────────────────────────────────────

def test_focus_follows_a_live_control_session(monkeypatch):
    """The one unambiguous signal available: the user has approved driving a
    specific window, so the work in front of the model is that window."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    monkeypatch.setattr(sessions, "live", lambda cid: ["a session"])
    assert runtime._focus("conv") == "desktop"


def test_nothing_is_narrowed_without_a_session(monkeypatch):
    """The turn that OPENS a session is exactly the turn that needs to see
    every tool — the model is still deciding what kind of work this is."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    monkeypatch.setattr(sessions, "live", lambda cid: [])
    assert runtime._focus("conv") is None


def test_no_conversation_means_no_narrowing():
    assert runtime._focus(None) is None


def test_no_desktop_words_and_no_session_narrows_away_from_desktop(monkeypatch):
    """The new, second signal: no live session AND the turn's own words give
    no hint it wants one — narrow the other direction instead of leaving the
    full catalogue up, which was the only option before 2026-09-13."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    monkeypatch.setattr(sessions, "live", lambda cid: [])
    assert runtime._focus("conv", "what's the capital of France?") == "no_desktop"


def test_desktop_words_without_a_session_narrow_neither_way(monkeypatch):
    """A turn ABOUT the desktop that hasn't opened a session yet still needs
    to see every tool — this is exactly the turn where the model is deciding
    which family of work it's in, same reasoning as the no-narrowing default
    this replaces for that case."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    monkeypatch.setattr(sessions, "live", lambda cid: [])
    assert runtime._focus("conv", "please click the save button") is None


def test_no_user_text_falls_back_to_the_old_unnarrowed_behavior(monkeypatch):
    """`user_text` is optional — a caller that doesn't pass it (there is
    exactly one right now: nothing) gets the pre-2026-09-13 behavior exactly,
    not a crash and not an unexpected narrowing."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    monkeypatch.setattr(sessions, "live", lambda cid: [])
    assert runtime._focus("conv") is None


def test_a_broken_session_lookup_does_not_break_the_prompt(monkeypatch):
    """Losing the focus hint costs a bigger prompt. Losing the prompt costs
    the turn."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    from primnox2.computer import session as sessions

    def explode(cid):
        raise RuntimeError("session store unavailable")

    monkeypatch.setattr(sessions, "live", explode)
    assert runtime._focus("conv") is None
    assert runtime.system_prompt(conversation_id="conv")


# ── The desktop guidance ────────────────────────────────────────────────────

def test_the_desktop_family_is_named_as_owning_screen_work():
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    prompt = runtime.system_prompt()
    assert "never with run_python" in prompt


def test_the_three_call_sequence_survives():
    """The measured shape a 0.5B imitates. Everything added since has gone
    after it rather than into it, for that reason."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    prompt = runtime.system_prompt()
    # Only within the taught block. Searching the whole prompt finds the
    # alphabetical tool catalogue first, where control_window precedes
    # list_windows — which says nothing about what is being taught.
    start = prompt.find("Using the desktop takes three calls")
    assert start > 0, "the taught sequence is gone"
    taught = prompt[start:]
    order = [taught.find(t) for t in
             ("list_windows", "control_window", "type_into", "run_steps")]
    assert all(i > 0 for i in order), order
    assert order == sorted(order), "the taught sequence is out of order"


# ── Truncation ──────────────────────────────────────────────────────────────

def test_a_call_cut_off_inside_its_closing_tag_is_recovered():
    """The most expensive two characters measured in this codebase.

    qwen3.5:9b, desktop task, real run:

        <tool name="list_windows">
        {"query": "Primnox E2E 1788678637455203600"}
        </

    Right tool, valid JSON, correct argument — generation stopped inside the
    closing tag. `_unterminated` exists for a block that never closed, but it
    defers to `_looks_complete`, which ran `json.loads` on a body ending
    `}\n</` and refused it. The turn reported "no tool call" and the model
    looked as though it had narrated an intention instead of acting.

    That misattribution was the real cost: from outside it is indistinguishable
    from a model too weak to emit tool calls, which is exactly what was
    concluded for several turns before the raw reply was read. Fixing it took
    the same prompt from 0 tool calls to 2.
    """
    for tail in ("</", "</t", "</to", "</too", "</tool", "</tool>"):
        text = '<tool name="list_windows">\n{"query": "x"}\n' + tail
        call = runtime.parse_call(text)
        assert call and not call.get("malformed"), f"lost the call ending {tail!r}"
        assert call["name"] == "list_windows"
        assert call["arguments"] == {"query": "x"}


def test_truncated_json_is_still_refused():
    """Only a PREFIX OF THE CLOSER is stripped, never arbitrary trailing text.

    A body cut mid-JSON is a model that stopped partway through generating,
    and running half of it executes the beginning of something larger.
    """
    call = runtime.parse_call('<tool name="list_windows">\n{"query": "x"')
    assert call is None or call.get("malformed")


def test_a_whole_call_runs_whatever_is_said_after_it():
    """Refused until a model said "Fact about Lena has been deleted." after one, and nothing had been (runtime.parse_calls)."""
    assert runtime.parse_call('<tool name="list_windows">\n{"query": "x"}\nand then I will also') == {
        "name": "list_windows", "arguments": {"query": "x"}}
    # Half of one never does, nor one whose words belong to no such tool.
    for body in ('{"query": "x\nand then I will also', '{"colour": "red"}\nand then I will also'):
        call = runtime.parse_call(f'<tool name="list_windows">\n{body}')
        assert call is None or call.get("malformed"), body


# ── A blind window must not read as a failure ───────────────────────────────

def test_a_blind_read_is_not_summarised_as_a_count(monkeypatch):
    """"read 0 elements" is a count, and zero reads as a transient failure.

    Measured on a live Opera window whose UIA tree comes back empty
    (`BuildUpdatedCache failed after 3 attempts`):

        control_window -> controlling "(343) ... - Opera"
        read_window    -> read 0 elements
        control_window -> controlling the same window again
        read_window    -> read 0 elements

    The read SUCCEEDED both times. A window with nothing to read is a
    different fact from a read that went wrong, and the model can only act on
    the difference if the SUMMARY says so — the advice in the body underneath
    is not what a small model reaches for first.

    Driven through `_read_window` itself rather than by re-asserting the
    sentence, because a test that restates the string under test passes
    whatever the code does.
    """
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build")

    from primnox2.computer import targets, tree
    from primnox2.tools import computer as computer_tools
    from primnox2.tools.registry import ToolContext

    window = targets.Target(
        handle="win_9_9", hwnd=9, pid=9, title="Opera", window_class="X",
        process="opera.exe", bounds=(0, 0, 800, 600), foreground=False,
        minimized=False)

    from primnox2.computer import vision

    class FakeSession:
        target = window
        reads_since_action = 0
        def capture(self):
            # The real code catches CaptureError specifically; a blind window
            # that also cannot be photographed is a real combination.
            raise vision.CaptureError("no screenshot in this test")

    blind = tree.Snapshot(handle=window.handle, title=window.title, elements=[])
    assert blind.blind

    monkeypatch.setattr(computer_tools, "_session", lambda ctx, args: FakeSession())
    monkeypatch.setattr(computer_tools, "_read_for", lambda active, prefer=None: (blind, False))

    result = computer_tools._read_window({}, ToolContext(conversation_id="c", turn_id="t"))
    summary = result.get("summary") or ""

    assert "0 elements" not in summary, f"a blind read still reads as a count: {summary}"
    assert "no accessibility information" in summary
    assert "again" in summary, "the summary must say retrying will not help"


def test_a_normal_read_still_reports_its_count(monkeypatch):
    """The blind wording must not swallow the ordinary case."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not in this build")

    from primnox2.computer import targets, tree
    from primnox2.tools import computer as computer_tools
    from primnox2.tools.registry import ToolContext

    window = targets.Target(
        handle="win_9_9", hwnd=9, pid=9, title="Notepad", window_class="X",
        process="notepad.exe", bounds=(0, 0, 800, 600), foreground=False,
        minimized=False)
    element = tree.Element(ref="e1", role="Button", name="Save", value="",
                           patterns=["invoke"], bounds=(0, 0, 10, 10),
                           enabled=True, depth=1, hwnd=9)
    snapshot = tree.Snapshot(handle=window.handle, title=window.title,
                             elements=[element])
    assert not snapshot.blind

    class FakeSession:
        target = window
        snapshot = None
        previous = None
        generation = 1
        reads_since_action = 0
        def capture(self):
            from primnox2.computer import vision
            raise vision.CaptureError("not needed")
        def seen_before(self, fingerprint, generation):
            return None                        # the first read of this window

    monkeypatch.setattr(computer_tools, "_session", lambda ctx, args: FakeSession())
    monkeypatch.setattr(computer_tools, "_read_for", lambda active, prefer=None: (snapshot, False))
    monkeypatch.setattr(computer_tools, "_tree_or_delta",
                        lambda active, snap, **kw: snap.render(only_actionable=True))

    result = computer_tools._read_window({}, ToolContext(conversation_id="c", turn_id="t"))
    assert "read 1 elements" in (result.get("summary") or "")


def test_a_wrong_name_is_answered_with_what_can_be_used_now():
    """It listed the tools of things that are switched off as well (2026-12-23)."""
    from primnox2.tools import registry
    said = runtime.execute("search_webb", {}, registry.ToolContext())["summary"]
    off = [s.name for s in registry.all_specs() if not s.is_available()]
    assert "web_search" in said or "fetch_url" in said or "recall_memory" in said
    assert off and not any(f" {n}," in said for n in off), [n for n in off if f" {n}," in said]
