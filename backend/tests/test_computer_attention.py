"""Attention: the cursor goes to what Primnox just looked for.

Spec: .planning/specs/agent-presence.md, requirement 4. The cursor showed
where the last action landed, and nothing while Primnox read — which is most
of what it does — so the user watched a still cursor while it searched a
window. A `find` now moves it to the first match.
"""
from __future__ import annotations

import sys
import time
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import cursor, session as sessions
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext
from test_computer_cua_defects import explorer, folder, cua_route  # noqa: F401  (fixtures)


def _row(name, bounds, *, actionable=True):
    return SimpleNamespace(name=name, value="", bounds=bounds, actionable=lambda: actionable)


def test_the_cursor_goes_to_the_first_match_that_is_on_screen():
    pointed = []
    active = SimpleNamespace(point_at=pointed.append)
    snapshot = SimpleNamespace(elements=[
        _row("Report (collapsed)", (0, 0, 0, 0)),          # no area: an offscreen row
        _row("Report.docx", (100, 200, 300, 220)),
        _row("Report old.docx", (100, 240, 300, 260)),
    ])
    computer_tools._look_at(active, snapshot, "report", only=True)
    assert pointed == [(200, 210)]


def test_a_find_with_no_match_leaves_the_cursor_where_it_is():
    pointed = []
    snapshot = SimpleNamespace(elements=[_row("alpha.txt", (0, 0, 10, 10))])
    computer_tools._look_at(SimpleNamespace(point_at=pointed.append), snapshot, "zeta", only=True)
    assert pointed == []


def test_finding_a_file_in_real_explorer_puts_the_cursor_on_its_row(explorer, monkeypatch):  # noqa: F811
    import uiautomation as auto

    shown = []
    real_show = cursor.show
    monkeypatch.setattr(cursor, "show", lambda x, y: (shown.append((x, y)), real_show(x, y)))
    ctx = ToolContext(conversation_id=f"conv_attention_{time.time_ns()}")
    computer_tools._control_window({"window": explorer.handle, "reason": "attention"}, ctx)
    try:
        shown.clear()
        result = computer_tools._read_window({"find": "gamma"}, ctx)
        assert result["status"] != "error", result
    finally:
        sessions.current(ctx.conversation_id).close("test finished")

    row = auto.ControlFromHandle(explorer.hwnd).ListItemControl(Name="gamma.txt", searchDepth=20)
    assert row.Exists(3), "Explorer shows no gamma.txt row to compare with"
    rect = row.BoundingRectangle
    assert shown, "reading with find did not move the cursor"
    x, y = shown[0]
    assert rect.left <= x <= rect.right and rect.top <= y <= rect.bottom, (
        f"the cursor went to ({x}, {y}), not to gamma.txt at {rect}")
