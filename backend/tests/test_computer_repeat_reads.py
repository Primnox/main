"""A read that shows exactly what an earlier one did says so.

Measured on 2026-09-25 (.planning/plans/intent-layer.md, Step 0): 14 of 87
tool calls in the recorded app runs were exact repeats, mostly reads of a
window nothing had touched. Every read looked new to the model because its
refs carry a new generation, so it could not tell it was going round in a
circle. Tested on real File Explorer through the Cua Driver route, which is
the route those runs used.
"""
from __future__ import annotations

import re
import sys
import time

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import session as sessions
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_cua_defects import explorer, folder, cua_route  # noqa: F401  (fixtures)

SAME = re.compile(r"the same as read (\d+)")


def _read(ctx, **args):
    result = computer_tools._read_window(args, ctx)
    assert result["status"] != "error", result
    match = SAME.search(result["summary"])
    return result, (int(match.group(1)) if match else None)


def test_reading_an_untouched_window_again_says_nothing_changed(explorer, folder):  # noqa: F811
    ctx = ToolContext(conversation_id=f"conv_repeat_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "repeat reads"}, ctx)
    try:
        first, same = _read(ctx, find="gamma")
        assert same is None, "a first read cannot be a repeat"
        second, same = _read(ctx, find="gamma")
        assert same is not None, second["summary"]
        assert f"Same as read {same}" in second["output"]

        _, same = _read(ctx, find="alpha")
        assert same is None, "a different question about the same window is not a repeat"

        (folder / "zeta.txt").write_text("new\n", encoding="utf-8")
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            result, same = _read(ctx, find=".txt")
            if "zeta.txt" in result["output"]:
                break
            time.sleep(0.5)
        assert "zeta.txt" in result["output"], "Explorer never showed the new file"
        assert same is None, "a read of a window that changed was called a repeat"
    finally:
        sessions.current(ctx.conversation_id).close("test finished")
