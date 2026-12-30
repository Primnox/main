"""Browser windows: the active tab, the tab strip, find by role, and a key
press verified against what the window shows. All fakes, no live desktop."""
from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import actions, browser_tabs, session as sessions, targets, tree
from primnox2.tools import computer as computer_tools
from primnox2.tools.registry import ToolContext


def _target(process="firefox.exe", cls="MozillaWindowClass", title="Docs - Nimbus", hwnd=11):
    return targets.Target(handle=f"win_{hwnd}_1", hwnd=hwnd, pid=1, title=title, window_class=cls,
                          process=process, bounds=(0, 0, 800, 600), foreground=False, minimized=False)


def _el(ref, role, name, state="", patterns=("select",)):
    return tree.Element(ref=ref, role=role, name=name, value="", patterns=list(patterns),
                        bounds=(0, 0, 50, 20), enabled=True, depth=1, hwnd=0, state=state)


def _tabs(n=3, active=2):
    return [_el(f"e{i}", "TabItem", f"Tab {i}", "selected" if i == active else "") for i in range(1, n + 1)]


def test_header_lists_tabs_and_active_title():
    text = browser_tabs.header(_target(), _tabs() + [_el("e9", "Button", "Back")])
    lines = text.splitlines()
    assert lines[0] == "Active tab: Docs"
    assert lines[1] == "Tabs (3): 1. Tab 1 [e1] 2. Tab 2 [e2] [active] 3. Tab 3 [e3]"


def test_the_tab_strip_says_what_to_click_also_when_its_rows_are_shortened_away():
    assert "2. Tab 2 [e2@7] [active] 3. Tab 3 [e3@7]" in browser_tabs.header(_target(), _tabs(), generation=7)


def test_what_a_tab_costs_is_not_part_of_its_name():
    """Edge writes it into the name, and it changes by itself: a key press that did nothing looked confirmed."""
    def strip(mb):
        return [_el("e1", "TabItem", f"Inbox (3) - Memory usage - {mb} MB", "selected"),
                _el("e2", "TabItem", "Memory usage - a talk - High memory usage - 1.2 GB")]
    assert browser_tabs.tabs_from(strip("26.0")) == [("Inbox (3)", True), ("Memory usage - a talk", False)]
    before, after = (browser_tabs.Observed("Inbox", 2, next(n for n, on in browser_tabs.tabs_from(strip(mb)) if on))
                     for mb in ("26.0", "31,4"))
    assert _verify(before, after).effect == "unconfirmed"


def test_header_caps_at_forty_and_skips_non_browsers():
    text = browser_tabs.header(_target(), _tabs(55, 1))
    assert "Tabs (55)" in text and "40. Tab 40" in text and "41." not in text and "+15 more" in text
    assert browser_tabs.header(_target("notepad.exe", "Notepad", "a.txt - Notepad"), _tabs()) == ""


@pytest.mark.parametrize("title,expected", [
    ("Inbox - Mozilla Firefox", "Inbox"),
    ("Pull request - Google Chrome", "Pull request"),
    ("Site and 3 more pages - Personal - Microsoft​ Edge", "Site"),
    ("Home — Nimbus", "Home"),
    ("Plain title", "Plain title"),
])
def test_active_title_strips_browser_suffix(title, expected):
    assert browser_tabs.active_title(title) == expected


def test_find_matches_role_when_no_name_matches():
    elements = _tabs() + [_el("e9", "Button", "Back")]
    for needle in ("TabItem", "tab item"):
        assert computer_tools._matching(elements, needle, only=False) == [0, 1, 2]
    # a name match still wins over role matches
    assert computer_tools._matching(elements, "Back", only=False) == [3]


def test_read_window_starts_with_header():
    target = _target()
    snapshot = tree.Snapshot(handle=target.handle, title=target.title, elements=_tabs())

    class Active:
        def __init__(self):
            self.target, self.reads_since_action, self.cua, self.snapshot = target, 0, None, snapshot
        def read_tree(self): return snapshot
        def seen_before(self, *a): return None
        def point_at(self, *a): pass
        def snapshot_for(self, ref): return snapshot

    active = Active()
    computer_tools_session = computer_tools._session
    computer_tools._session = lambda ctx, args: active
    try:
        result = computer_tools._read_window({"find": "TabItem", "only_actionable": False},
                                             ToolContext(conversation_id="c"))
    finally:
        computer_tools._session = computer_tools_session
    assert result["status"] == "success", result
    assert result["output"].startswith("Active tab: Docs\nTabs (3): 1. Tab 1 [e1]")
    assert "3 element(s) matching 'TabItem'" in result["output"]


def test_list_windows_shows_active_tab(monkeypatch):
    found = [_target(), _target("notepad.exe", "Notepad", "a.txt - Notepad", hwnd=12)]
    monkeypatch.setattr(targets, "enumerate_windows", lambda: found)
    out = computer_tools._list_windows({}, ToolContext(conversation_id="c"))["output"].splitlines()
    assert out[0].endswith("active tab: Docs") and "BROWSER" in out[0]
    assert "active tab" not in out[1]


# ── the press_keys verifier ──────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr(browser_tabs, "_sleep", lambda s: None)


def _verify(before, after, take_focus=False):
    check = browser_tabs.key_verifier(_target(), before, take_focus=take_focus, observer=lambda t: after)
    return check()


def test_verifier_reports_title_change():
    out = _verify(browser_tabs.Observed("A - Nimbus", 2, "A"), browser_tabs.Observed("B - Nimbus", 2, "B"))
    assert out.effect == "confirmed"
    assert "window title changed from 'A - Nimbus' to 'B - Nimbus'" in out.detail


def test_verifier_reports_tab_count_change():
    out = _verify(browser_tabs.Observed("A", 2, "A"), browser_tabs.Observed("A", 3, "A"))
    assert out.effect == "confirmed" and "tabs: 2 -> 3" in out.detail


def test_verifier_unchanged_background_says_take_focus():
    same = browser_tabs.Observed("A", 2, "A")
    out = _verify(same, same)
    assert out.effect == "unconfirmed"
    assert out.detail == ("nothing changed: this application likely ignores background keystrokes; "
                          "call press_keys again with take_focus=true")


def test_verifier_unchanged_foreground_does_not_blame_background():
    same = browser_tabs.Observed("A", 2, "A")
    out = _verify(same, same, take_focus=True)
    assert out.effect == "unconfirmed" and "take_focus" not in out.detail and "nothing changed" in out.detail


@pytest.mark.parametrize("take_focus,changed,needle", [
    (False, True, "tabs: 2 -> 3"),
    (False, False, "take_focus=true"),
    (True, False, "NOT VERIFIED"),
])
def test_press_keys_end_to_end(monkeypatch, take_focus, changed, needle):
    target = _target()
    before = browser_tabs.Observed("A", 2, "A")
    after = browser_tabs.Observed("A", 3, "A") if changed else before
    seq = iter([before, after, after, after, after, after, after, after])
    monkeypatch.setattr(browser_tabs, "observe", lambda t: next(seq))
    monkeypatch.setattr(computer_tools.chromium, "page_link", lambda t: None)
    monkeypatch.setattr(actions, "press_keys", lambda t, k, take_focus=False: "pressed ctrl+shift+t")

    class Active:
        def __init__(self): self.target = target
        def act(self, kind, description, operation, *, verify=None, **kw):
            result = operation()
            outcome = verify()
            return result if outcome.effect == "confirmed" else f"{result} — NOT VERIFIED ({outcome.detail})"

    monkeypatch.setattr(computer_tools, "_session", lambda ctx, args: Active())
    result = computer_tools._press_keys({"keys": "ctrl+shift+t", "take_focus": take_focus},
                                        ToolContext(conversation_id="c"))
    assert needle in result["summary"] + result["output"]
    assert result["verified"] is changed


def test_a_title_that_is_only_the_browser_name_is_not_a_tab_title():
    """Arc titles its window "Arc" on every page; the model reported that as
    the page title (2026-11-21, CUA-007)."""
    from primnox2.computer import browser_tabs
    assert browser_tabs.active_title("Arc") == ""
    assert browser_tabs.active_title("Mozilla Firefox") == ""
    assert browser_tabs.active_title("Ada Lovelace - Wikipedia - Arc") == "Ada Lovelace - Wikipedia" \
        or browser_tabs.active_title("Ada Lovelace - Wikipedia - Arc").startswith("Ada Lovelace")


# ── take_focus is foreground delivery, not only a fallback ───────────────────

@pytest.mark.computer
def test_take_focus_delivers_in_the_foreground_and_restores(monkeypatch):
    import types
    events, foreground = [], {"hwnd": 99}
    arc = _target("Arc.exe", "Chrome_WidgetWin_1", "Inbox - Arc", hwnd=5)

    def bring(hwnd):
        foreground["hwnd"] = hwnd
        return True

    def give_back(previous, target):               # presence.py has asked its own win32gui since it was split off
        events.append(("restore", previous))
        foreground["hwnd"] = previous
        return True

    fake_gui = types.SimpleNamespace(GetForegroundWindow=lambda: foreground["hwnd"])
    fake_api = types.SimpleNamespace(
        keybd_event=lambda vk, scan, flags, extra: events.append(("key", vk, flags)))
    monkeypatch.setattr(actions, "win32gui", fake_gui)
    monkeypatch.setattr(actions, "win32api", fake_api)
    monkeypatch.setattr(actions, "bring_to_front", bring)
    monkeypatch.setattr(actions.presence, "give_back", give_back)

    def no_background(*a, **k):
        raise AssertionError("take_focus must not go through the background route")
    monkeypatch.setattr(actions, "_press_background", no_background)

    result = actions.press_keys(arc, ["ctrl", "l"], take_focus=True)
    assert "in the foreground" in result and "background" not in result
    assert events[0][0] == "key" and events[-1] == ("restore", 99)
    assert foreground["hwnd"] == 99


@pytest.mark.computer
def test_take_focus_refuses_when_window_does_not_come_forward(monkeypatch):
    import types
    arc = _target("Arc.exe", "Chrome_WidgetWin_1", "Inbox - Arc", hwnd=5)
    sent = []
    monkeypatch.setattr(actions, "win32gui", types.SimpleNamespace(GetForegroundWindow=lambda: 99))
    monkeypatch.setattr(actions, "win32api", types.SimpleNamespace(keybd_event=lambda *a: sent.append(a)))
    monkeypatch.setattr(actions, "bring_to_front", lambda h: False)
    with pytest.raises(actions.ActionFailed, match="NOT"):
        actions.press_keys(arc, ["ctrl", "l"], take_focus=True)
    assert sent == []


# ── read scoped to the active tab's document ─────────────────────────────────

def _doc(ref, name, bounds, offscreen=False):
    return tree.Element(ref=ref, role="Document", name=name, value="", patterns=[], bounds=bounds,
                        enabled=True, depth=2, hwnd=0, offscreen=offscreen)


def _child(ref, name, bounds=(10, 100, 200, 130)):
    return tree.Element(ref=ref, role="Edit", name=name, value="", patterns=["set_value"],
                        bounds=bounds, enabled=True, depth=3, hwnd=0)


def _two_documents():
    return [
        _el("e1", "Button", "Back"),
        _el("e2", "TabItem", "Gmail", "selected"),
        _doc("e3", "Bunkwise", (0, 0, 0, 0), offscreen=True),
        _child("e4", "Attendance %", (0, 0, 0, 0)),
        _doc("e5", "Gmail", (0, 80, 800, 600)),
        _child("e6", "Subject"),
        _child("e7", "To"),
    ]


def test_scope_keeps_chrome_and_only_the_visible_document():
    kept = browser_tabs.scope_to_active_document(_target(title="Gmail - Nimbus"), _two_documents())
    assert [e.ref for e in kept] == ["e1", "e2", "e5", "e6", "e7"]


def test_scope_uses_the_title_when_both_look_visible():
    elements = _two_documents()
    elements[2] = _doc("e3", "Bunkwise", (0, 80, 800, 600))   # on screen, not flagged offscreen
    kept = browser_tabs.scope_to_active_document(_target(title="Gmail - Nimbus"), elements)
    assert "e4" not in [e.ref for e in kept] and "e6" in [e.ref for e in kept]


def test_scope_falls_back_when_undecidable_or_not_a_browser():
    elements = _two_documents()
    elements[2] = _doc("e3", "Bunkwise", (0, 80, 800, 600))
    # both visible, title matches neither: keep everything
    assert browser_tabs.scope_to_active_document(_target(title="Other - Nimbus"), elements) == elements
    assert browser_tabs.scope_to_active_document(
        _target("notepad.exe", "Notepad", "a.txt - Notepad"), _two_documents()) == _two_documents()
    single = [_el("e1", "Button", "Back"), _doc("e2", "Gmail", (0, 80, 800, 600))]
    assert browser_tabs.scope_to_active_document(_target(), single) == single


def test_cua_read_drops_the_background_tab_document():
    from primnox2.computer import cua

    class FakeLink:
        def snapshot(self, limit=0, refresh=False):
            def row(i, role, label, frame):
                return {"element_index": i, "role": role, "label": label, "frame": frame,
                        "depth": 2 if role == "Document" else 3 if i > 1 else 1}
            zero = {"x": 0, "y": 0, "w": 0, "h": 0}
            live = {"x": 0, "y": 80, "w": 800, "h": 500}
            return {"elements": [
                row(1, "Button", "Back", {"x": 5, "y": 5, "w": 30, "h": 30}),
                row(2, "Document", "Bunkwise", zero),
                row(3, "Edit", "Attendance", zero),
                row(4, "Document", "Gmail", live),
                row(5, "Edit", "Subject", {"x": 10, "y": 100, "w": 200, "h": 30}),
            ]}

    snap = cua._snapshot(_target(title="Gmail - Nimbus"), FakeLink(), 100)
    names = [e.name for e in snap.elements]
    assert "Subject" in names and "Attendance" not in names and "Back" in names


# ── the Cua read that cannot reach the active page falls back to native ──────

from primnox2.computer import cua as cua_route, grants          # noqa: E402
from test_computer_use import window                            # noqa: E402,F401  (fixture)


@pytest.fixture
def live_session(window):                                       # noqa: F811
    session = sessions.open_session(window, grants.ACT, conversation_id="conv_scope_fallback", turn_id=None)
    try:
        yield session
    finally:
        session.close("test finished")


def _cua_snapshot(missed):
    el = tree.Element(ref="c1", role="Button", name="Stale tab button", value="", patterns=["invoke"],
                      bounds=(0, 0, 50, 20), enabled=True, depth=1, hwnd=0)
    return tree.Snapshot(handle="h", title="t", elements=[el], scope_missed=missed)


def test_scope_miss_reads_natively_and_its_refs_resolve(monkeypatch, live_session):
    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "cua")
    monkeypatch.setattr(cua_route, "available_for", lambda t: True)
    monkeypatch.setattr(live_session, "read_cua", lambda: _cua_snapshot(True))

    snapshot, via_cua = computer_tools._read_for(live_session)

    assert via_cua is False
    assert "read via native UIA: the Cua driver cap missed the active tab" in live_session.route_note
    ref = next(e.ref for e in snapshot.elements if e.ref.startswith("e") and e.actionable())
    # What click_element / type_into / run_steps do with the ref the model quotes back.
    assert live_session.snapshot_for(ref) is live_session.snapshot
    assert live_session.element(ref).ref == ref


def test_a_clean_cua_read_is_kept(monkeypatch, live_session):
    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "cua")
    monkeypatch.setattr(cua_route, "available_for", lambda t: True)
    monkeypatch.setattr(live_session, "read_cua", lambda: _cua_snapshot(False))
    snapshot, via_cua = computer_tools._read_for(live_session)
    assert via_cua is True and live_session.route_note == ""


def test_cua_snapshot_flags_a_missed_active_page(monkeypatch):
    monkeypatch.setattr(browser_tabs, "native_active_document", lambda t: ("Gmail", 0))

    class FakeLink:
        def snapshot(self, limit=0, refresh=False):
            zero = {"x": 0, "y": 0, "w": 0, "h": 0}
            return {"elements": [
                {"element_index": 1, "role": "Document", "label": "Bunkwise", "frame": zero, "depth": 2},
                {"element_index": 2, "role": "Edit", "label": "x", "frame": zero, "depth": 3},
                {"element_index": 3, "role": "Document", "label": "Other", "frame": zero, "depth": 2},
            ]}
    snap = cua_route._snapshot(_target(title="Gmail - Nimbus"), FakeLink(), 100)
    assert snap.scope_missed is True and len(snap.elements) == 3
