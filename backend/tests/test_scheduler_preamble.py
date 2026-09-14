"""Kernel scheduler: the mid-turn tool-preamble rebuild.

A single-turn "find the window and act on it" request never benefited from
`focus="desktop"` narrowing (tools/registry.py) — the tool preamble is built
once, before the loop starts, before any session is live. Measured directly:
0/2 real-protocol trials completed the task with the full 33-tool catalogue
stuck for the whole turn; 2/2 completed it once the catalogue was
pre-narrowed (.primnox/construction/open-questions.md, 2026-09-13/14).
`kernel/scheduler.py::_run_chat` now rebuilds the preamble right after
`control_window`/`end_control` succeed and splices it into the system
message already built. This tests the splice in isolation — the riskiest
part of that change, and the part that doesn't need the scheduler's DB or
event-bus machinery to exercise.
"""
from __future__ import annotations

from primnox2.kernel.scheduler import _splice_preamble


def test_swaps_the_preamble_slice_and_nothing_else():
    system = "Background facts.\n\nOLD TOOL GRAMMAR HERE\n\nEnd of system prompt."
    result = _splice_preamble(system, "OLD TOOL GRAMMAR HERE", "NEW SHORTER GRAMMAR")
    assert result == "Background facts.\n\nNEW SHORTER GRAMMAR\n\nEnd of system prompt."


def test_only_the_first_occurrence_is_replaced():
    """The tool preamble should appear exactly once in a real system message,
    but a test guarding the actual replace count catches a future caller that
    accidentally passes a preamble short enough to also match by coincidence
    elsewhere in the surrounding text."""
    system = "X\n\nSAME\n\nSAME\n\nY"
    result = _splice_preamble(system, "SAME", "DIFFERENT")
    assert result == "X\n\nDIFFERENT\n\nSAME\n\nY"


def test_a_preamble_not_present_is_a_no_op():
    """Defensive: if the old preamble text can't be found (a caller passed
    the wrong one, or context.build()'s shape changed underneath this), the
    system message is returned unchanged rather than silently corrupted."""
    system = "Background facts.\n\nSOME GRAMMAR\n\nEnd."
    result = _splice_preamble(system, "TEXT THAT IS NOT IN THERE", "NEW GRAMMAR")
    assert result == system


def test_identical_old_and_new_preamble_is_a_true_no_op():
    system = "Background facts.\n\nSAME GRAMMAR\n\nEnd."
    result = _splice_preamble(system, "SAME GRAMMAR", "SAME GRAMMAR")
    assert result == system
