"""The defects the 2026-09-18 real-desktop evaluation found, pinned closed.

That run drove real File Explorer, Notepad and Settings through Primnox's own
agent loop with `PRIMNOX_COMPUTER_BACKEND=cua` — the value in `.env` — and
passed 1 of 17 tasks. The model was not the cause. The two tools that change
anything crashed on every call through the driver, the driver's output was
decoded with the wrong code page, the desktop tools were hidden from 13 of the
17 requests by a phrasing check, and a real Explorer window was cut off before
its files.

Nothing here is a stand-in. The window tests open real File Explorer on a
folder of real files, and real Notepad on a real file, and drive them through
the installed Cua Driver; every outcome is read back off the disk. They skip
when the driver is not running, and never touch a window they did not open.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.cognition.tool_domain import wants_desktop
from primnox2.computer import cua_driver, session as sessions, targets
from primnox2.tools import computer as computer_tools
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext

WINDOW_WAIT_S = 15
POLL_S = 0.25


def _wait_for_new_window(match, before: set[int]) -> "targets.Target | None":
    deadline = time.time() + WINDOW_WAIT_S
    while time.time() < deadline:
        for window in targets.enumerate_windows():
            if window.hwnd not in before and match(window):
                return window
        time.sleep(POLL_S)
    return None


def _close(target: targets.Target) -> None:
    import win32con
    import win32gui

    if win32gui.IsWindow(target.hwnd):
        win32gui.PostMessage(target.hwnd, win32con.WM_CLOSE, 0, 0)


@pytest.fixture
def cua_route(monkeypatch):
    if not cua_driver.available():
        pytest.skip(f"the Cua Driver is not running: {cua_driver.unavailable_reason()}")
    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "cua")


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / f"primnox-cua-{time.time_ns()}"
    root.mkdir()
    for name in ("alpha.txt", "draft.txt", "gamma.txt"):
        (root / name).write_text(f"{name}\n", encoding="utf-8")
    return root


@pytest.fixture
def explorer(folder, cua_route):
    """A real File Explorer window on `folder`, opened for this test only."""
    before = {w.hwnd for w in targets.enumerate_windows()}
    subprocess.Popen(["explorer.exe", str(folder)])
    window = _wait_for_new_window(lambda w: folder.name in (w.title or ""), before)
    if window is None:
        pytest.skip("File Explorer did not open a new window on the test folder")
    try:
        yield window
    finally:
        _close(window)


@pytest.fixture
def notepad(tmp_path, cua_route):
    """Real Notepad on a real file. Skipped when Notepad is already open: it
    would open as a tab in the user's window, and closing it would close theirs."""
    if any((w.process or "").lower() == "notepad.exe" for w in targets.enumerate_windows()):
        pytest.skip("Notepad is already open; the test would join the user's window")
    path = tmp_path / f"primnox-notes-{time.time_ns()}.txt"
    path.write_text("", encoding="utf-8")
    before = {w.hwnd for w in targets.enumerate_windows()}
    subprocess.Popen(["notepad.exe", str(path)])
    window = _wait_for_new_window(lambda w: path.stem in (w.title or ""), before)
    if window is None:
        pytest.skip("Notepad did not open a window on the test file")
    try:
        yield window, path
    finally:
        _close(window)


def _control(window: targets.Target) -> ToolContext:
    ctx = ToolContext(conversation_id=f"conv_cua_defects_{time.time_ns()}")
    opened = computer_tools._control_window(
        {"window": window.handle, "reason": "test the cua route on a real app"}, ctx)
    assert opened["status"] != "error", opened
    return ctx


def _release(ctx: ToolContext) -> None:
    session = sessions.current(ctx.conversation_id)
    if session:
        session.close("test finished")


def _ref_of(output: str, name: str) -> str:
    """The ref printed on the line that names `name`."""
    for line in output.splitlines():
        if repr(name) in line or f"'{name}'" in line:
            return line.strip().split("]")[0].lstrip("[")
    raise AssertionError(f"{name!r} is not in the read:\n{output}")


# ── Reading a real Explorer window ──────────────────────────────────────────

def test_a_real_explorer_window_shows_its_files(explorer):
    """Measured on 2026-09-18: 159 elements, of which the model was shown 28 —
    the navigation pane and toolbar. A folder with files in it read as empty.

    Both reads a model gets: the one control_window opens with, and a full
    read_window (a plain re-read of an unchanged window is a 'nothing changed'
    delta, correctly)."""
    ctx = ToolContext(conversation_id=f"conv_cua_defects_{time.time_ns()}")
    try:
        opened = computer_tools._control_window(
            {"window": explorer.handle, "reason": "read a real folder"}, ctx)["output"]
        full = computer_tools._read_window({"full": True}, ctx)["output"]
    finally:
        _release(ctx)
    for output in (opened, full):
        assert "draft.txt" in output, output
        assert "more characters" not in output, output


def test_find_works_on_a_window_read_through_the_driver(explorer):
    """The advice for a shortened read is find='<words>', and it was ignored on
    exactly the route the shortened reads came from."""
    ctx = _control(explorer)
    try:
        whole = computer_tools._read_window({"full": True}, ctx)["output"]
        found = computer_tools._read_window({"find": "draft"}, ctx)["output"]
    finally:
        _release(ctx)
    assert "draft.txt" in found
    assert "alpha.txt" not in found
    assert len(found) < len(whole)


def test_a_window_read_reaches_the_model_whole_late_in_a_turn(explorer):
    """Measured through the app, not the scripted harness: past the ledger's
    threshold a read_window arrived as "Observation R9: read_window
    completed…", with none of the refs, so the model read again, and spent 7
    of its 16 steps re-reading one Notepad window. The harness never saw it:
    it appends results without the ledger."""
    from primnox2.kernel import scheduler
    from primnox2.tools import observations

    ctx = _control(explorer)
    try:
        result = computer_tools._read_window({"full": True}, ctx)
    finally:
        _release(ctx)
    result["tool"] = "read_window"
    formatted = runtime.format_result(result)

    stubbed = observations.Ledger(threshold=0).record(formatted, dict(result))
    assert "Observation R" in stubbed, "the ledger must be compacting at all, or this proves nothing"
    sent = observations.Ledger(threshold=0).record(
        formatted, dict(result), whole=scheduler._sent_whole("read_window"))
    assert "draft.txt" in sent and "Observation R" not in sent


def test_a_finished_batch_stops_showing_as_running(explorer):
    """Seen in the app: 'about to run 1 steps (type)' kept its spinner after
    the step had long finished, because the batch's announcement was never
    settled."""
    ctx = _control(explorer)
    try:
        result = computer_tools._run_steps({"steps": [{"verb": "read"}]}, ctx)
        assert result["status"] != "error", result
        session = sessions.current(ctx.conversation_id)
        batch = [entry for entry in session.log if entry["kind"] == "batch"]
    finally:
        _release(ctx)
    assert [entry["status"] for entry in batch] == ["done"]


def test_a_ref_is_resolved_against_the_read_it_came_from(explorer):
    ctx = _control(explorer)
    try:
        session = sessions.current(ctx.conversation_id)
        assert session.snapshot_for("c1@1") is session.cua
        assert session.snapshot_for("e3") is session.snapshot
    finally:
        _release(ctx)


# ── Changing things in real apps ────────────────────────────────────────────

def _name_cell(output: str, name: str) -> str:
    """The ref of the Name cell holding `name` in a details-view read."""
    for line in output.splitlines():
        if "Edit 'Name'" in line and repr(name) in line:
            return line.strip().split("]")[0].lstrip("[")
    raise AssertionError(f"no Name cell for {name!r}:\n{output}")


def test_renaming_a_file_in_real_explorer(explorer, folder):
    """The evaluation's rename task, done with the tools directly: select the
    file, then write the new name into its Name cell, the element that
    advertises set_value. Both `click_element` and `type_into` crashed on every
    call through the driver (`'NoneType' object has no attribute 'elements'`).

    And once they ran, the rename landed on disk while Primnox reported 'the
    change did not take: the field now reads alpha.txt'. Every file's cell is
    labelled 'Name', so the read-back found another file's. A model told that
    retries — on whichever file the wrong match points at."""
    ctx = _control(explorer)
    try:
        found = computer_tools._read_window({"find": "draft"}, ctx)["output"]
        selected = computer_tools._click_element(
            {"ref": _ref_of(found, "draft.txt"), "action": "select"}, ctx)
        assert selected["status"] != "error", selected
        typed = computer_tools._type_into(
            {"ref": _name_cell(found, "draft.txt"), "text": "final.txt"}, ctx)
    finally:
        _release(ctx)

    deadline = time.time() + WINDOW_WAIT_S
    while time.time() < deadline and not (folder / "final.txt").exists():
        time.sleep(POLL_S)
    assert sorted(p.name for p in folder.iterdir()) == ["alpha.txt", "final.txt", "gamma.txt"]
    assert "did not take" not in typed["summary"], typed["summary"]


def test_typing_into_real_notepad_without_a_ref(notepad):
    """Without a ref, the text field is found by reading the window, and that
    read went native even with the driver configured."""
    window, path = notepad
    ctx = _control(window)
    try:
        typed = computer_tools._type_into({"text": "typed through the driver"}, ctx)
        assert typed["status"] != "error", typed
        saved = computer_tools._press_keys({"keys": "ctrl+s"}, ctx)
        assert saved["status"] != "error", saved
    finally:
        _release(ctx)

    deadline = time.time() + WINDOW_WAIT_S
    while time.time() < deadline and "typed through the driver" not in path.read_text(encoding="utf-8"):
        time.sleep(POLL_S)
    assert path.read_text(encoding="utf-8").strip() == "typed through the driver"


# ── Starting a program ──────────────────────────────────────────────────────

def _is_paint(window: targets.Target) -> bool:
    return "paint" in (window.title or "").lower() or "mspaint" in (window.process or "").lower()


def test_finding_a_real_installed_program(cua_route):
    ctx = ToolContext(conversation_id="conv_list_apps")
    output = computer_tools._list_apps({"query": "paint"}, ctx)["output"]
    assert "Paint" in output, output
    everything = computer_tools._list_apps({}, ctx)["output"]
    assert "Uninstall" not in everything, "uninstallers are not offered as programs to start"


def test_launching_real_paint_opens_a_window_primnox_can_control(cua_route):
    """L1-01, 'Open Microsoft Paint on this computer'. With no way to start a
    program, the agent tried `start mspaint`, `where mspaint` and `start
    ms-paint:` in the sandboxed shell, all exit 1, and then asked to control
    the user's Claude window instead."""
    if any(_is_paint(w) for w in targets.enumerate_windows()):
        pytest.skip("Paint is already open; the test would not know which window is its own")
    before = {w.hwnd for w in targets.enumerate_windows()}
    result = computer_tools._launch_app({"name": "Paint"}, ToolContext(conversation_id="conv_launch"))
    opened = [w for w in targets.enumerate_windows() if w.hwnd not in before and _is_paint(w)]
    try:
        assert result["status"] != "error", result
        assert opened, "no Paint window appeared"
        assert any(w.handle in result["output"] for w in opened), result["output"]
    finally:
        for window in opened:
            _close(window)


def test_an_uninstaller_is_never_started(cua_route):
    """The driver lists Start-menu shortcuts, and those include uninstallers:
    'Uninstall Node.js' is `msiexec /x {…}` on this machine."""
    rows = cua_driver.call("list_apps").get("apps") or []
    name = next((r["name"] for r in rows if (r.get("name") or "").lower().startswith("uninstall")), None)
    if name is None:
        pytest.skip("no uninstaller is registered on this machine")
    result = computer_tools._launch_app({"name": name}, ToolContext(conversation_id="conv_uninstall"))
    assert result["status"] == "error", result
    assert "uninstall" in result["summary"].lower()


def test_launch_app_always_asks_the_user():
    """Starting a program is outside any window grant, so nothing else asks."""
    from primnox2.tools import registry

    spec = registry.get("launch_app")
    assert spec.always_ask is True
    assert {"launch_app", "list_apps"} <= registry.DESKTOP_TOOLS


# ── The driver's output is UTF-8, whatever the machine's code page ──────────

def test_driver_output_is_read_as_utf8(monkeypatch):
    """Measured: an emoji in the Discord window title (U+FE0F, whose third
    byte 0x8F is undefined in cp1252) killed subprocess's reader thread, and
    every call on that desktop came back as 'returned nothing at all'. A real
    child process writes the bytes; only the executable is swapped."""
    monkeypatch.setattr(cua_driver, "binary", lambda: sys.executable)
    out = cua_driver._run([
        "-c", "import sys; sys.stdout.buffer.write("
              "'{\"title\": \"Discord \\u2764\\ufe0f\"}'.encode('utf-8'))"])
    assert "Discord \u2764\ufe0f" in out


# ── The desktop tools are offered for ordinary desktop requests ─────────────

@pytest.mark.parametrize("goal", [
    "Open Microsoft Paint on this computer.",
    r"File Explorer is showing the folder C:\Users\me\work. Create a new folder called Alpha inside it.",
    r"In the folder C:\Users\me\work, rename draft.txt to final.txt. Leave everything else alone.",
    "In Documents, make a folder called PrimnoxTest with three text files in it.",
    "In the Downloads folder there is a file for the 2024 invoice. Rename it to invoice_final.txt.",
    r"Move report_final.pdf from C:\Users\me\in into C:\Users\me\out. Only that one.",
    r"Clear out C:\Users\me\old - I don't need what's in there any more.",
    "VS Code is open on my project. Write a Python program there called sum.py.",
    "Save the document as notes.txt using Save As",
])
def test_desktop_requests_from_the_evaluation_keep_the_desktop_tools(goal):
    """13 of the 17 goals never had the desktop tools offered. The agent used
    the sandboxed shell instead, which cannot reach the user's files, and
    reported 'Access is denied.'"""
    assert wants_desktop(goal) is True


@pytest.mark.parametrize("text", [
    "what's the capital of France?",
    "summarise the attached file",
    "what does update_workspace() do?",
    "move on to the next question",
])
def test_ordinary_questions_still_narrow_away_from_the_desktop(text):
    assert wants_desktop(text) is False


def test_a_turn_without_the_desktop_tools_is_not_taught_to_call_them(monkeypatch):
    """The how-to for the three desktop calls was added to every prompt, so on
    a turn whose catalogue had no desktop tools the model was told to call
    tools it did not have."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    monkeypatch.setattr(sessions, "live", lambda cid: [])
    monkeypatch.setattr(runtime, "_open_window_titles", lambda: [])
    prompt = runtime.system_prompt(conversation_id="conv",
                                   user_text="what's the capital of France?")
    assert "Using the desktop takes three calls" not in prompt
    assert "OBSERVED" in prompt, "the observed-content rule covers web pages too"


def test_a_desktop_turn_is_told_the_sandbox_cannot_see_the_users_files(monkeypatch):
    """Measured through the app: 'In the folder C:\\Users\\…\\L1-04, rename
    draft.txt to final.txt', with File Explorer open on that folder. The model
    ran four run_python probes, found nothing (the sandbox has its own
    directory), and told the user it could not access the folder."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    monkeypatch.setattr(sessions, "live", lambda cid: [])
    prompt = runtime.system_prompt(
        conversation_id="conv", user_text=r"In the folder C:\Users\me\x, rename a.txt to b.txt")
    desktop = prompt[prompt.find("Using the desktop takes three calls"):]
    assert "own files" in desktop and "change_files" in desktop and "File Explorer" in desktop


def test_a_desktop_turn_is_told_to_do_only_what_was_asked(monkeypatch):
    """Measured through the app: after drawing the sun it was asked for, a 9B
    clicked Paint's Save button unasked, until the user pressed Stop."""
    if not runtime.COMPUTER_USE:
        pytest.skip("Computer Use is not available on this platform")
    monkeypatch.setattr(sessions, "live", lambda cid: [])
    prompt = runtime.system_prompt(conversation_id="conv", user_text="Draw a sun in Paint.")
    desktop = prompt[prompt.find("Using the desktop takes three calls"):]
    assert "Do only what the user asked" in desktop and "don't save" in desktop


# ── Batch verbs are accepted by the names of the tools they stand for ───────

@pytest.mark.parametrize("verb", ["press_keys", "wait_for", "type_into", "click_element",
                                  "read_window", "scroll_window"])
def test_a_batch_step_may_use_the_tool_name(verb):
    """Measured: 4 of 18 steps lost to `press_keys` where the batch wanted
    `keys`. The batch refused the whole plan before running any of it."""
    result = computer_tools._run_steps(
        {"steps": [{"verb": verb, "ref": "e1", "keys": "enter"}]},
        ToolContext(conversation_id="conv_batch_aliases"))
    assert "is not something a batch can run" not in result["summary"], result["summary"]
