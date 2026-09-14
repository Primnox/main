"""Reads have to work on a pool thread, because that is where they happen.

The restored suite drives `tree.read` from the main thread — the one thread that
gets COM for free, because importing `uiautomation` initialises it there.
Production never does: `scheduler.py` hands every turn to a worker pool, so the
first real desktop request in the running app died with

    [WinError -2147221008] CoInitialize has not been called
    Can not load UIAutomationCore.dll.

211 tests were green at the time. The gap was not in what a read does; it was
that every test asked for one from the wrong thread.

THESE TESTS MUST RUN IN A SUBPROCESS, and the reason is the whole subtlety of
the bug. `uiautomation` builds one `IUIAutomation` singleton on first use. Once
ANY thread has created it with COM up, calls from a COM-less thread often still
work — undefined behaviour that happens not to throw. So a test that reads once
on the main thread and then again on a worker passes whether or not the fix is
present, which is exactly how this survived a green suite. Only the FIRST read
in a fresh process is diagnostic, and that is what the harness below arranges.

It also explains the shape the plan document recorded — "in production this
surfaces as a random tool failure". It is not random. It is first-read-wins.
"""
from __future__ import annotations

import subprocess
import sys
import textwrap

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import targets            # noqa: E402
from test_computer_use import window             # noqa: F401,E402  (fixture)

BACKEND = str(__import__("pathlib").Path(__file__).resolve().parents[1])

PROBE = """
import sys, threading
sys.path.insert(0, {backend!r})
from primnox2.computer import targets, tree
{sabotage}
target = targets.resolve({handle!r})
box = {{}}
def body():
    try:
        box['ok'] = len(tree.read(target).elements)
    except BaseException as exc:
        box['err'] = '%s: %s' % (type(exc).__name__, exc)
t = threading.Thread(target=body)
t.start(); t.join(60)
print(box.get('err') or 'OK %d' % box.get('ok', 0))
"""

# What the module did before the fix: leave COM to the library's lazy init,
# which does not exist. `InitializeUIAutomationInCurrentThread` is a thin
# wrapper over `comtypes.CoInitializeEx` that nothing calls implicitly.
SABOTAGE = "tree.auto.InitializeUIAutomationInCurrentThread = lambda: None"


def _first_read_on_a_worker(handle: str, *, sabotage: str = "") -> str:
    source = PROBE.format(backend=BACKEND, handle=handle, sabotage=sabotage)
    done = subprocess.run([sys.executable, "-c", textwrap.dedent(source)],
                          capture_output=True, text=True, timeout=180)
    return (done.stdout or done.stderr or "").strip().splitlines()[-1]


def test_the_first_read_of_a_process_works_on_a_worker_thread(window):
    """The reproduction, from the running app's own error."""
    assert _first_read_on_a_worker(window.handle).startswith("OK ")


def test_without_the_per_thread_init_that_same_read_fails(window):
    """The guard is load-bearing, and this is the assertion that says so.

    Without it the test above passes for the wrong reason forever — which is
    precisely what happened to the 211 tests that shipped alongside the bug.
    """
    outcome = _first_read_on_a_worker(window.handle, sabotage=SABOTAGE)
    assert "CoInitialize has not been called" in outcome, outcome


def test_enumeration_needs_no_com(window):
    """`targets.enumerate_windows` is pure Win32. Asserted so that if it ever
    grows a UIA dependency, the thread contract is already written down."""
    import threading

    box: dict = {}
    thread = threading.Thread(
        target=lambda: box.update(
            handles=[t.handle for t in targets.enumerate_windows()]))
    thread.start()
    thread.join(30)
    assert window.handle in box["handles"]
