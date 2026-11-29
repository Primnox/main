"""Background tasks: "/task …" hands a long job off to run on its own."""
from __future__ import annotations

import pytest

from primnox2.kernel import background
from primnox2.tools import runtime
from primnox2.tools import registry
from primnox2.tools.registry import ToolContext, ToolSpec, register


@pytest.fixture(autouse=True)
def _restore_click_at():
    before = registry.get("click_at")
    yield
    registry.unregister("click_at")
    if before is not None:
        register(before)


@pytest.mark.parametrize("text, expected", [
    ("/task research laptops under 60k", (True, "research laptops under 60k")),
    ("/background clean up my notes", (True, "clean up my notes")),
    ("/bg: sort my Downloads", (True, "sort my Downloads")),
    ("/TASK find flights", (True, "find flights")),
    ("/task", (False, "/task")),
    ("what is a /task?", (False, "what is a /task?")),
    ("research laptops", (False, "research laptops")),
])
def test_the_marker_is_the_text(text, expected):
    assert background.split(text) == expected


def test_desktop_control_refuses_inside_a_background_task():
    ran = []
    register(ToolSpec(name="click_at", description="t", parameters={},
                      handler=lambda a, c: ran.append(1) or {"status": "success"}))
    result = runtime.execute("click_at", {}, ToolContext(background=True))
    assert result["status"] == "error" and ran == []
    assert "background" in result["summary"]


def test_desktop_control_still_works_in_an_ordinary_turn():
    ran = []
    register(ToolSpec(name="click_at", description="t", parameters={},
                      handler=lambda a, c: ran.append(1) or {"status": "success", "summary": "ok"}))
    runtime.execute("click_at", {}, ToolContext())
    assert ran == [1]


def test_budgets_are_tunables():
    assert background.max_steps() >= 8 and background.time_limit_s() >= 60
