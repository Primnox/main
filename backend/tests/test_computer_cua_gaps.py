"""The gaps the CUA benchmark measured, pinned closed.

Each test names the measured failure it guards against — see
`scripts/cua_bench/README.md` for the runs that found them. None of these
drive a real window: they exercise the decision or the translation that was
wrong, with the desktop and the browser stubbed out.
"""
from __future__ import annotations

import pytest

from primnox2.cognition.tool_domain import names_open_window, wants_desktop
from primnox2.computer import chromium, operations, targets, tree
from primnox2.tools import computer as computer_tools
from primnox2.tools import registry


# ── the desktop tools stay listed when the request is about an interface ─────
@pytest.mark.parametrize("text", [
    "In the Editor, press the Underline button in the formatting toolbar.",
    "Toggle dark mode on",
    "open the File menu and pick Export",
    "tick the checkbox that says remember me",
])
def test_operating_an_interface_wants_the_desktop(text):
    assert wants_desktop(text) is True


def test_a_request_naming_an_open_app_wants_the_desktop():
    """Measured: 'In Settings, make sure Wi-Fi is turned on' hid the desktop
    tools and the model said it could not control the computer."""
    titles = [("Settings · bench-0004 - Opera", "opera.exe"), ("Claude", "claude.exe")]
    assert names_open_window("In Settings, make sure Wi-Fi is turned on.", titles) is True
    assert names_open_window("In Mail, open the invoice", titles) is False


def test_generic_title_words_do_not_count_as_naming_an_app():
    titles = [("New Tab - Opera", "opera.exe"), ("Untitled - Notepad", "notepad.exe")]
    assert names_open_window("open a new tab and write an untitled poem", titles) is False


def test_plain_questions_still_narrow_away_from_the_desktop():
    assert wants_desktop("what's the capital of France?") is False
    assert names_open_window("what's the capital of France?", [("Mail · x", "opera.exe")]) is False


# ── finding a window by what a person calls it ──────────────────────────────
def _window(title: str, process: str) -> targets.Target:
    return targets.Target(handle=f"win_{abs(hash(title)) % 10000}_1", hwnd=1, pid=1, title=title,
                          window_class="Chrome_WidgetWin_1", process=process, bounds=(0, 0, 10, 10),
                          foreground=False, minimized=False)


def test_find_matches_words_not_the_whole_phrase(monkeypatch):
    """Measured: list_windows(query='Files app') found nothing, and the model
    concluded the app wasn't open."""
    windows = [_window("Files · bench-0011 - Opera", "opera.exe"), _window("Discord", "Discord.exe")]
    monkeypatch.setattr(targets, "enumerate_windows", lambda **_: windows)
    assert [t.title for t in targets.find("Files app")] == ["Files · bench-0011 - Opera"]
    assert targets.find("Files window")[0].process == "opera.exe"
    assert targets.find("Spotify app") == []


# ── state is part of what a read shows ──────────────────────────────────────
def element(**kw) -> tree.Element:
    base = dict(ref="e1", role="CheckBox", name="Wi-Fi", value="", patterns=["toggle"], bounds=(0, 0, 1, 1),
                enabled=True, depth=0, hwnd=0)
    return tree.Element(**{**base, **kw})


def test_a_checkbox_says_which_way_it_points():
    assert "CHECKED" in element(state="checked").describe()
    assert "UNCHECKED" in element(state="unchecked").describe()
    assert "CHECKED" not in element().describe()


def test_a_toggle_that_flipped_shows_up_in_the_diff():
    before = tree.Snapshot(handle="h", title="t", elements=[element(state="unchecked")], generation=1)
    after = tree.Snapshot(handle="h", title="t", elements=[element(state="checked")], generation=2)
    changes = tree.diff(before, after)
    assert len(changes) == 1 and changes[0].kind == "changed"
    assert "state 'unchecked' -> 'checked'" in changes[0].describe(2)


@pytest.mark.parametrize("props, state", [
    ([{"name": "checked", "value": {"value": "true"}}], "checked"),
    ([{"name": "checked", "value": {"value": "false"}}], "unchecked"),
    ([{"name": "pressed", "value": {"value": "true"}}], "pressed"),
    ([{"name": "selected", "value": {"value": True}}], "selected"),
    ([{"name": "expanded", "value": {"value": False}}], "collapsed"),
    ([{"name": "focusable", "value": {"value": True}}], ""),
])
def test_page_elements_take_state_from_their_accessibility_properties(props, state):
    assert chromium._state({"properties": props}) == state


# ── reaching the far end of a long page ─────────────────────────────────────
def test_find_lists_only_matching_elements_with_usable_refs():
    from primnox2.tools.computer import _found

    items = [element(ref=f"e{i}", role="Button", name=f"📄 filler-{i}.txt", patterns=["invoke"]) for i in range(60)]
    items.append(element(ref="e61", role="Button", name="📄 report.pdf", patterns=["invoke"]))
    snapshot = tree.Snapshot(handle="h", title="t", elements=items, generation=7)
    out = _found(snapshot, "report", only=False)
    assert "1 element(s)" in out and "[e61@7] Button '📄 report.pdf'" in out and "filler" not in out
    assert "No element" in _found(snapshot, "invoice", only=False)


# ── input the page receives directly ────────────────────────────────────────
class FakeLink:
    def __init__(self):
        self.sent = []

    def send(self, method, params=None):
        self.sent.append((method, params or {}))
        if method == "Page.getLayoutMetrics":
            return {"cssLayoutViewport": {"clientWidth": 1000, "clientHeight": 800}}
        if method == "Runtime.evaluate":
            return {"result": {"value": [0, 360]}}
        return {}


def test_a_shortcut_is_sent_as_a_modified_key_with_no_text():
    """Measured: ctrl+s posted to a background browser window never reached the page."""
    link = FakeLink()
    chromium.press_keys(link, ["ctrl", "s"])
    down, up = [p for m, p in link.sent if m == "Input.dispatchKeyEvent"]
    assert down["type"] == "rawKeyDown" and down["modifiers"] == 2 and down["key"] == "s" and "text" not in down
    assert up["type"] == "keyUp" and down["windowsVirtualKeyCode"] == ord("S")


def test_a_plain_key_carries_its_text():
    link = FakeLink()
    chromium.press_keys(link, ["enter"])
    down = link.sent[0][1]
    assert down["type"] == "keyDown" and down["key"] == "Enter" and down["text"] == "\r"


def test_a_shortcut_needs_exactly_one_real_key():
    with pytest.raises(chromium.Unavailable):
        chromium.press_keys(FakeLink(), ["ctrl", "shift"])


def test_scrolling_happens_in_the_page_and_never_waits_on_the_renderer():
    """Measured: Input.dispatchMouseEvent timed out on a minimised window."""
    link = FakeLink()
    out = chromium.wheel(link, -3)
    methods = [m for m, _ in link.sent]
    assert methods == ["Runtime.evaluate"] and "(360)" in link.sent[0][1]["expression"]
    assert out.startswith("scrolled the page down")


def test_drag_is_a_declared_operation_and_an_advertised_desktop_tool():
    assert operations.spec("drag").routes == ("devtools_protocol",)
    assert "drag_element" in registry.DESKTOP_TOOLS
    assert "button" in registry.get("click_element").parameters
    assert "find" in registry.get("read_page").parameters and "find" in registry.get("read_window").parameters


# ── selecting without opening ───────────────────────────────────────────────
class _Selectable:
    def __init__(self):
        self.calls = []

    def GetSelectionItemPattern(self):
        outer = self

        class P:
            def Select(self):
                outer.calls.append("select")
        return P()

    def GetInvokePattern(self):
        outer = self

        class P:
            def Invoke(self):
                outer.calls.append("invoke")
        return P()


def test_select_selects_a_file_that_invoke_would_open():
    """Measured on real File Explorer: a list item supports Invoke and Select,
    and click_element's Invoke opened the file."""
    from primnox2.computer import actions

    control = _Selectable()
    item = element(role="ListItem", name="report.txt", patterns=["invoke", "select"], control=control)
    assert actions.select(item) == "selected ListItem 'report.txt'" and control.calls == ["select"]
    with pytest.raises(actions.ActionFailed):
        actions.select(element(role="Button", name="Go", patterns=["invoke"], control=control))
    assert "action" in registry.get("click_element").parameters


# ── find reaches inside what it matches ──────────────────────────────────────
def _snapshot(elements):
    return tree.Snapshot(handle="win_1_1", title="hop - File Explorer", elements=elements,
                         generation=1, truncated=False)


def _explorer_like():
    """A window shaped like File Explorer: chrome, then a list of file rows."""
    rows = []
    ref = 0

    def add(role, name, depth, value=""):
        nonlocal ref
        ref += 1
        rows.append(element(ref=f"e{ref}", role=role, name=name, value=value, depth=depth, patterns=[]))

    add("Window", "hop - File Explorer", 0)
    add("ToolBar", "Command bar", 1)
    add("Button", "New", 2)
    add("Tree", "Navigation Pane", 1)
    add("TreeItem", "Desktop", 2)
    add("List", "Items View", 1)
    for name, size in (("notes.txt", "1 KB"), ("archive-2019.zip", "39 KB"), ("readme.md", "1 KB")):
        add("ListItem", name, 2)
        add("Edit", "Name", 3, name)
        add("Edit", "Size", 3, size)
    return rows


def test_find_returns_the_rows_inside_a_matching_list():
    """The measured failure: a full read of File Explorer is clipped before the
    files, and find='Items View' answered with the one line naming the list."""
    out = computer_tools._found(_snapshot(_explorer_like()), "Items View", only=False)

    assert "archive-2019.zip" in out and "39 KB" in out, "the rows inside the list are the point"
    assert "Navigation Pane" not in out, "only what is inside the match"
    assert "1 element(s) matching 'Items View', with the 9 element(s) inside them:" in out


def test_find_on_the_whole_window_does_not_repeat_the_full_read():
    """Matching the root would be a full read under another name — and would be
    clipped in the same place, which is what the model was trying to escape."""
    out = computer_tools._found(_snapshot(_explorer_like()), "hop - File Explorer", only=False)
    assert out.count("\n") == 1 and "Items View" not in out


def test_find_still_says_when_nothing_matches():
    assert "No element's name or text contains" in computer_tools._found(
        _snapshot(_explorer_like()), "Spotify", only=False)


# ── a key that cannot land must not be reported as pressed ───────────────────
def _target(**kw) -> targets.Target:
    base = dict(handle="win_1_2", hwnd=1, pid=2, title="Calculator",
                window_class="ApplicationFrameWindow", process="ApplicationFrameHost.exe",
                bounds=(0, 0, 10, 10), foreground=False, minimized=False)
    return targets.Target(**{**base, **kw})


def test_a_xaml_window_is_recognised():
    assert _target().is_xaml
    assert _target(window_class="Windows.UI.Core.CoreWindow", process="Calculator.exe").is_xaml
    assert not _target(window_class="CabinetWClass", process="explorer.exe").is_xaml
    assert not _target(window_class="Notepad", process="notepad.exe").is_xaml


def test_background_keys_are_refused_for_a_window_that_would_drop_them(monkeypatch):
    """Measured on Calculator: every digit came back 'pressed' and the display
    stayed at 0, so the model believed it had typed and went looking for why."""
    from primnox2.computer import actions

    with pytest.raises(actions.NeedsFocus) as caught:
        actions.press_keys(_target(), ["4 8 2"], take_focus=False)
    assert "click_element" in str(caught.value) and "take_focus" in str(caught.value)
