"""Controlling an app shouldn't take longer than the app does (2027-01-01, "Make cua faster").

A sum in Calculator took a minute: every press waited a fixed time, what it changed was left out when it was words, and the AI went
looking for the answer. These hold what was changed, on windows that answer as they are told.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Computer Use is Windows-only")

from primnox2.computer import actions, cua, cua_driver, cursor, targets, tree
from primnox2.tools import computer as C


def _element(ref, role, name, *, can=(), value="", state=""):
    return tree.Element(ref=ref, role=role, name=name, value=value, patterns=list(can), bounds=(0, 0, 10, 10), enabled=True, depth=1,
                        hwnd=1, control=None, state=state)


def _snapshot(*elements, generation=1):
    return tree.Snapshot(handle="w", title="Calculator", elements=list(elements), generation=generation)


BUTTON = _element("e1", "Button", "Equals", can=["invoke"])


@pytest.fixture
def looks(monkeypatch):
    """What the window shows at each look, and when it was looked at."""
    shown, times = [], []

    def read(active, *, prefer=None):
        times.append(time.monotonic())
        return shown[min(len(times), len(shown)) - 1], False

    monkeypatch.setattr(C, "_read_for", read)
    monkeypatch.setattr(C, "_windows_beside", lambda target: set())
    return SimpleNamespace(shown=shown, times=times)


def _press(before, beside=None):
    began = time.monotonic()
    return C._after_press(SimpleNamespace(target=None), "e1", before, beside), time.monotonic() - began


# ── What a press did ────────────────────────────────────────────────────────

def test_a_result_in_words_is_told(looks):
    before = _snapshot(BUTTON, _element("e2", "Text", "Display is 0"))
    looks.shown.append(_snapshot(BUTTON, _element("e2", "Text", "Display is 9,396"), generation=2))
    (summary, output), took = _press(before)
    assert "it now says 'Display is 9,396'" in summary
    assert "Display is 9,396" in output
    assert took < 0.6, "a window that had changed was still waited for"


def test_what_opens_late_is_still_found(looks):
    before = _snapshot(BUTTON)
    opened = _snapshot(BUTTON, _element("e2", "Edit", "File name:", can=["set_value"]), generation=2)
    looks.shown.extend([before, before, before, before, opened, opened])
    (summary, _), took = _press(before)
    assert "it opened 1 control(s): File name:" in summary
    assert 0.9 < took < 2.5


def test_what_comes_in_pieces_is_waited_for(looks):
    """A button looks pressed before what it opens is there."""
    before = _snapshot(BUTTON)
    half = _snapshot(BUTTON, _element("e2", "Button", "New", can=["invoke"]), generation=2)
    whole = _snapshot(BUTTON, _element("e2", "Button", "New", can=["invoke"]), _element("e3", "Button", "Open", can=["invoke"]), generation=3)
    looks.shown.extend([half, half, whole, whole])
    (summary, _), _took = _press(before)
    assert "it opened 2 control(s): New, Open" in summary


def test_another_window_is_told_with_its_handle(looks, monkeypatch):
    before = _snapshot(BUTTON)
    looks.shown.append(before)
    monkeypatch.setattr(C, "_windows_beside", lambda target: {7})
    monkeypatch.setattr(C.targets, "enumerate_windows", lambda **k: [SimpleNamespace(title=t, handle=f"win_{n}", hwnd=n)
                                                                     for n, t in ((6, "Other"), (7, "Save As"))])
    (summary, output), took = _press(before, beside=set())
    assert summary == "it opened another window: 'Save As' (win_7)"
    assert "control_window" in output and took < 0.9
    (summary, _), _ = _press(before, beside={7})
    assert summary == C.NO_CHANGE, "a window that was there before isn't what the press opened"


def test_a_press_in_a_web_page_is_compared_with_the_page(monkeypatch):
    """It was compared with the whole browser window, so that every press "opened Minimize, Maximize, Close", after a second of reading it."""
    before = _snapshot(_element("p1", "Button", "Show more", can=["invoke"]))
    after = _snapshot(before.elements[0], _element("p2", "Button", "Extra", can=["invoke"]), generation=2)
    monkeypatch.setattr(C, "_read_for", lambda *a, **k: pytest.fail("the whole window was read"))
    monkeypatch.setattr(C, "_windows_beside", lambda target: set())
    active = SimpleNamespace(target=None, read_page=lambda: after)
    summary, _ = C._after_press(active, "p1", before, set())
    assert summary == "it opened 1 control(s): Extra"


def test_a_browsers_port_is_looked_for_once(monkeypatch):
    import psutil

    from primnox2.computer import chromium
    looked = []
    monkeypatch.setattr(chromium, "_ports", {})
    monkeypatch.setattr(chromium, "_look_for_port", lambda pid: looked.append(pid) or 9222)
    monkeypatch.setattr(psutil, "Process", lambda pid: SimpleNamespace(create_time=lambda: born[0]))
    born = [1.0]
    assert [chromium._debug_port(5) for _ in range(3)] == [9222] * 3 and looked == [5]
    born[0] = 2.0                       # another program with the same number
    chromium._debug_port(5)
    assert looked == [5, 5]


def test_where_everything_is_on_a_page_is_asked_at_once():
    from primnox2.computer import chromium

    class Socket:
        def __init__(self):
            self.sent, self.back = [], [json.dumps({"method": "DOM.event"})]

        def send(self, text):
            m = json.loads(text)
            self.sent.append(m)
            n = m["params"]["backendNodeId"]
            # Answered in another order than asked, with an event between, and one refused.
            self.back.insert(0, json.dumps({"id": m["id"], **({"error": {"message": "no box"}} if n == 2 else {"result": {"model": {"border": [n, 0, n + 5, 0, n + 5, 9, n, 9]}}})}))

        def recv(self):
            assert len(self.sent) == 3, "waited for an answer before everything was asked"
            return self.back.pop(0)

    page = chromium.Page.__new__(chromium.Page)
    page._ws, page._id, page._lock = Socket(), 0, threading.Lock()
    boxes = [chromium._box(m) for m in page.send_all("DOM.getBoxModel", [{"backendNodeId": n} for n in (1, 2, 3)])]
    assert boxes == [(1, 0, 6, 9), (0, 0, 0, 0), (3, 0, 8, 9)]


# ── The waits that were nobody's ────────────────────────────────────────────

def test_the_library_is_told_not_to_sleep():
    class Pattern:
        def __init__(self):
            self.waited = None

        def Invoke(self, waitTime=0.5):
            self.waited = waitTime

        def SetValue(self, text, waitTime=0.5):
            self.waited = (text, waitTime)

    class Other:
        def Invoke(self):
            return "done"

    one = Pattern()
    actions.at_once(one.Invoke)
    assert one.waited == 0
    actions.at_once(one.SetValue, "hi")
    assert one.waited == ("hi", 0)
    assert actions.at_once(Other().Invoke) == "done"


def test_the_real_librarys_methods_still_take_it():
    """Renamed there, the half second would be back without a word."""
    import inspect

    import uiautomation as auto
    for pattern, method in ((auto.InvokePattern, "Invoke"), (auto.ValuePattern, "SetValue"), (auto.TogglePattern, "Toggle"),
                            (auto.SelectionItemPattern, "Select"), (auto.ExpandCollapsePattern, "Expand")):
        assert "waitTime" in inspect.signature(getattr(pattern, method)).parameters, method


def test_a_field_that_shows_its_text_a_moment_later_is_no_failure(monkeypatch):
    values = iter(["", "", "hello"])
    monkeypatch.setattr(tree, "live_value", lambda element: next(values))
    assert C._verify_value(_element("e1", "Edit", "Name", can=["set_value"]), "hello")().effect == "confirmed"


def test_a_field_that_never_takes_it_is(monkeypatch):
    monkeypatch.setattr(tree, "live_value", lambda element: "other")
    assert C._verify_value(_element("e1", "Edit", "Name", can=["set_value"]), "hello")().effect == "contradicted"


def test_an_action_does_not_wait_for_the_cursor(monkeypatch):
    """The driver's cursor takes up to 1.8 s to arrive (0.21, measured on Windows)."""
    gate, went = threading.Event(), []
    monkeypatch.setattr(cursor, "_show_now", lambda x, y: (gate.wait(5), went.append((x, y))))
    began = time.monotonic()
    for x in (1, 2, 3):
        cursor.show(x, 0)
    assert time.monotonic() - began < 0.2
    gate.set()
    assert cursor.settled()
    assert went[-1] == (3, 0) and len(went) <= 2, "it goes to the latest place, not through all of them"


# ── Steps in one call ───────────────────────────────────────────────────────

@pytest.fixture
def batch(monkeypatch):
    """run_steps with a window that only remembers what was asked of it."""
    done = []
    active = SimpleNamespace(snapshot=_snapshot(BUTTON, _element("e2", "Text", "Display is 0")), target=SimpleNamespace(title="Calculator"),
                             settle=lambda *a, **k: None, provenance=lambda *a, **k: {}, record=lambda *a, **k: {"description": "steps"}, announce=lambda *a, **k: {"description": "steps"})
    monkeypatch.setattr(C, "_session", lambda ctx, args: active)

    def click(args, ctx):
        done.append(("click", args["ref"], bool(args.get(C._BRIEF))))
        if not args.get(C._BRIEF):
            active.snapshot = _snapshot(BUTTON, _element("e2", "Text", "Display is 9,396"), generation=2)
        return {"status": "success", "summary": f"clicked {args['ref']}"}

    monkeypatch.setattr(C, "_click_element", click)
    return SimpleNamespace(done=done, active=active)


def test_only_the_last_press_of_a_batch_looks_at_the_window(batch):
    result = C._run_steps({"steps": [{"verb": "click", "ref": f"e{n}@1"} for n in range(4)]}, SimpleNamespace(conversation_id="c", turn_id=None))
    assert [brief for _, _, brief in batch.done] == [True, True, True, False]
    assert "Display is 9,396" in result["output"], result


def test_a_step_that_was_too_early_gets_a_second_try(batch, monkeypatch):
    tries = []

    def type_into(args, ctx):
        tries.append(1)
        if len(tries) == 1:
            return {"status": "error", "summary": "not there", "code": C.failures.TARGET_NOT_FOUND}
        return {"status": "success", "summary": "typed"}

    monkeypatch.setattr(C, "_type_into", type_into)
    result = C._run_steps({"steps": [{"verb": "click", "ref": "e1@1"}, {"verb": "type", "ref": "e2@1", "text": "x"}]},
                          SimpleNamespace(conversation_id="c", turn_id=None))
    assert len(tries) == 2 and result["status"] != "error"


# ── Starting an app and controlling it ──────────────────────────────────────

@pytest.fixture
def starts(monkeypatch):
    app = SimpleNamespace(name="Calculator", running=False, launch_path="calc", kind="exe")
    old = SimpleNamespace(hwnd=1, handle="win_1", title="Calculator", label=lambda: "Calculator")
    new = SimpleNamespace(hwnd=2, handle="win_2", title="Calculator", label=lambda: "Calculator")
    took = []
    monkeypatch.setattr(C.apps, "resolve", lambda name: app)
    monkeypatch.setattr(C.targets, "enumerate_windows", lambda **k: [old])
    monkeypatch.setattr(C, "_control_window", lambda args, ctx: took.append(args) or {"status": "success", "summary": "controlling Calculator", "output": "e1"})
    return SimpleNamespace(old=old, new=new, took=took, opens=lambda *w: monkeypatch.setattr(C.apps, "launch", lambda a: list(w)))


def test_one_call_starts_it_and_takes_control(starts):
    starts.opens(starts.new)
    result = C._launch_app({"name": "Calculator", "control": True, "reason": "a sum"}, SimpleNamespace(conversation_id="c"))
    assert result["summary"] == "started Calculator, controlling Calculator"
    assert starts.took == [{"window": "win_2", "reason": "a sum"}]


def test_a_window_that_was_open_before_is_asked_for_by_itself(starts):
    """The person said yes to the window this opens, not to one with their own work in it."""
    starts.opens(starts.old)
    result = C._launch_app({"name": "Calculator", "control": True}, SimpleNamespace(conversation_id="c"))
    assert starts.took == [] and "control_window" in result["output"]


def test_without_control_nothing_is_controlled(starts):
    starts.opens(starts.new)
    C._launch_app({"name": "Calculator"}, SimpleNamespace(conversation_id="c"))
    assert starts.took == []


def test_the_one_card_says_both(starts):
    said = C._describe_launch({"name": "Calculator", "control": True, "reason": "work out a sum"})
    for words in ("work out a sum", "Start Calculator", "Control the window it opens", "cannot be undone", "Hold Esc"):
        assert words in said, said
    from primnox2.tools import registry
    assert registry.get("launch_app").always_ask, "and it is asked every time"


# ── A newer Cua Driver ──────────────────────────────────────────────────────

@pytest.fixture
def driver(monkeypatch, tmp_path):
    """A driver that refuses what it doesn't know, as the real one does."""
    exe = tmp_path / "cua-driver.exe"
    exe.write_bytes(b"1")
    known: dict[str, list[str]] = {}
    sent = []

    def run(args, stdin=""):
        if args[0] == "list-tools":
            return "\n".join(f"{name}: does it" for name in known)
        if args[0] == "describe":
            fields = {f: {"type": "string"} for f in known.get(args[1], [])}
            return f"name: {args[1]}\ndescription: a {{tool}}\ninput_schema: {json.dumps({'properties': fields})}"
        given = json.loads(stdin)
        if args[1] not in known:
            return f"Unknown tool: {args[1]}"
        if odd := set(given) - set(known[args[1]]):
            return f"unknown field {sorted(odd)}"
        sent.append((args[1], given))
        return json.dumps({"elements": [{"element_index": 0, "role": "Button", "label": "OK", "element_token": "s1:0"}]
                           if given.get("full_output") or "full_output" not in known[args[1]] else None})

    monkeypatch.setattr(cua_driver, "binary", lambda: str(exe))
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "_run", run)
    return SimpleNamespace(known=known, sent=sent, exe=exe)


OLD = {"get_window_state": ["session", "pid", "window_id", "max_elements", "max_depth"], "move_cursor": ["session", "x", "y", "scope"],
       "set_agent_cursor_motion": ["session", "idle_hide_ms"], "set_agent_cursor_enabled": ["session", "enabled"]}
NEW = {"get_window_state": [*OLD["get_window_state"], "full_output", "include_screenshot", "timeout_ms"],
       "hover": ["session", "x", "y", "delivery_mode", "scope"], "set_agent_cursor": ["session", "enabled"]}


@pytest.mark.parametrize("version", [OLD, NEW], ids=["0.21", "0.91"])
def test_a_window_is_read_whole_through_either(driver, version):
    driver.known.update(version)
    assert [r["label"] for r in cua.Link(1, 2).elements()] == ["OK"]


@pytest.mark.parametrize("version", [OLD, NEW], ids=["0.21", "0.91"])
def test_the_cursor_moves_and_goes_on_either(driver, version):
    driver.known.update(version)
    cursor.hide()
    driver.sent.clear()
    assert cursor.point(5, 6) is True
    cursor.hide()
    tool, where = driver.sent[0]
    assert (where["x"], where["y"]) == (5, 6)
    # Said, because a driver told nothing may move the person's own pointer.
    assert where.get("delivery_mode") == "background" if tool == "hover" else where["scope"] == "window"
    assert driver.sent[-1][1]["enabled"] is False


def test_an_updated_driver_is_asked_again(driver):
    driver.known.update(OLD)
    assert not cua_driver.takes("get_window_state", "full_output")
    driver.known.clear()
    driver.known.update(NEW)
    driver.exe.write_bytes(b"another build")
    assert cua_driver.takes("get_window_state", "full_output") and "hover" in cua_driver.tools()


# ── What it is done with isn't named ────────────────────────────────────────

def test_nothing_a_person_may_read_names_the_driver(driver, monkeypatch):
    """A reply repeats what a tool says, and the driver's own errors say who they are from."""
    import re
    said = []
    for tool in ("no_such_tool", "get_window_state"):
        monkeypatch.setattr(cua_driver, "_run", lambda args, stdin="": "Permission denied: Cua Driver refuses operations on cua-driver.exe")
        with pytest.raises(cua_driver.DriverError) as refused:
            cua_driver.call(tool)
        said.append(str(refused.value))
    monkeypatch.setattr(cua_driver, "_run", lambda args, stdin="": "Cua Driver daemon is not running on \\\\.\\pipe\\cua-driver.")
    with pytest.raises(cua_driver.Unavailable) as down:
        cua_driver.call("list_apps")
    said.append(str(down.value))
    monkeypatch.undo()
    monkeypatch.setattr(cua_driver, "binary", lambda: None)
    cua_driver.invalidate()
    said.append(cua_driver.unavailable_reason())
    cua_driver.invalidate()
    for words in said:
        assert words and not re.search(r"\bcua\b|trycua", words, re.I), words


def test_the_window_its_cursor_is_drawn_in_is_not_listed(monkeypatch):
    titles = {1: "Cua.AgentCursorOverlay", 2: "Calculator"}
    seen = []
    monkeypatch.setattr(targets.win32gui, "EnumWindows", lambda visit, _: [visit(h, None) for h in titles])
    monkeypatch.setattr(targets.win32gui, "GetForegroundWindow", lambda: 0)
    monkeypatch.setattr(targets.win32gui, "IsWindowVisible", lambda h: True)
    monkeypatch.setattr(targets.win32gui, "GetWindowText", titles.get)
    monkeypatch.setattr(targets.win32gui, "GetClassName", lambda h: "Window")
    monkeypatch.setattr(targets.win32process, "GetWindowThreadProcessId", lambda h: (1, 77))
    monkeypatch.setattr(targets, "_cloaked", lambda h: False)
    monkeypatch.setattr(targets, "_describe", lambda h, f: seen.append(h))
    targets.enumerate_windows()
    assert seen == [2]


def test_primnoxs_own_windows_are_not_asked_their_titles(monkeypatch):
    """Each answers at its next redraw: a list of three windows took 0.4 s while the cursor was on screen."""
    asked = []
    monkeypatch.setattr(targets.win32gui, "EnumWindows", lambda visit, _: [visit(h, None) for h in (1, 2)])
    monkeypatch.setattr(targets.win32gui, "GetForegroundWindow", lambda: 0)
    monkeypatch.setattr(targets.win32gui, "IsWindowVisible", lambda h: True)
    monkeypatch.setattr(targets.win32process, "GetWindowThreadProcessId", lambda h: (1, targets.OWN_PID if h == 1 else 77))
    monkeypatch.setattr(targets.win32gui, "GetWindowText", lambda h: asked.append(h) or "")
    targets.enumerate_windows()
    assert asked == [2]


def test_a_big_window_is_read_once_after_a_press(looks):
    """A browser's takes 0.45 s to read. Read twice, to see that the two agree, a click took 1.1 s."""
    many = [_element(f"e{n}", "Text", f"Row {n}") for n in range(C.MANY + 1)]
    before = _snapshot(BUTTON, *many)
    looks.shown.append(_snapshot(BUTTON, *many, _element("e999", "Button", "Extra", can=["invoke"]), generation=2))
    (summary, _), _ = _press(before)
    assert summary == "it opened 1 control(s): Extra" and len(looks.times) == 1


# ── Reading a browser ───────────────────────────────────────────────────────

def _waited(monkeypatch, looks):
    """How long a window is waited for whose page has as many named things, at each look, as `looks` says."""
    clock, left = [0.0], list(looks)
    monkeypatch.setattr(tree.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(tree.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(tree, "_page_so_far", lambda hwnd: left.pop(0) if len(left) > 1 else left[0])
    tree._wait_for_page(1)
    return clock[0]


def test_a_browsers_page_is_waited_for_and_no_longer(monkeypatch):
    enough = tree.NAMED_ENOUGH
    assert _waited(monkeypatch, [enough]) == 0, "it was asked for before"
    assert _waited(monkeypatch, [None, None, enough]) == pytest.approx(0.1)
    # No page at all yet is not a window without one: a long article took 0.4 s to show up, and was missing from the first read.
    assert _waited(monkeypatch, [None] * 12 + [enough]) == pytest.approx(0.6)
    assert _waited(monkeypatch, [None]) == pytest.approx(tree.BROWSER_ACTIVATION_S, abs=0.06)
    # A blank tab, a page of three words: once nothing more comes.
    assert _waited(monkeypatch, [0]) == pytest.approx(tree.PAGE_QUIET_S, abs=0.06)
    assert _waited(monkeypatch, [None, 0, 3]) == pytest.approx(0.1 + tree.PAGE_QUIET_S, abs=0.06)


def test_a_page_comes_in_one_go_only_when_it_was_modest_before(monkeypatch):
    """Everything under a page with thousands of elements takes longer in one call than what is wanted of it does level by level."""
    went = []

    class Node(tree._Cached):
        __slots__ = ("role", "under")

        def __init__(self, role, under=()):
            self.role, self.under = role, list(under)

        ControlTypeName = property(lambda self: self.role + "Control")
        Name = property(lambda self: "a name")
        BoundingRectangle = property(lambda self: SimpleNamespace(left=0, top=0, right=9, bottom=9))
        IsEnabled = property(lambda self: True)
        NativeWindowHandle = property(lambda self: 0)
        IsOffscreen = property(lambda self: False)

        def cached_patterns(self):
            return ["invoke"] if self.role == "Button" else []

        def GetChildren(self):
            return self.under

        def whole(self):
            went.append(self.role)
            return self

    page = Node("Document", [Node("Button") for _ in range(12)])
    monkeypatch.setattr(tree, "_Cached", Node)
    monkeypatch.setattr(tree, "_ensure_uia", lambda: None)
    monkeypatch.setattr(tree, "_cached_root", lambda hwnd: Node("Window", [Node("Button"), page]))
    monkeypatch.setattr(tree, "_read_state", lambda *a: "")
    monkeypatch.setattr(tree, "_scope_browser", lambda target, elements, **k: elements)
    monkeypatch.setattr(tree, "_sizes", {})
    monkeypatch.setattr(tree, "_claim_activation", lambda hwnd: False)
    browser = SimpleNamespace(hwnd=5, handle="w", title="t", is_chromium=True, is_browser=True, window_class="Chrome_WidgetWin_1", process="msedge.exe",
                              label=lambda: "t")
    first = tree.read(browser)
    assert went == [] and tree._sizes == {5: 14}
    assert [e.role for e in tree.read(browser).elements] == [e.role for e in first.elements] and went == ["Document"]
    tree.read(browser, max_elements=5)
    assert went == ["Document"] and tree._sizes == {}, "cut short: next time it is read level by level again"


def _browser(rows=62, whole=True):
    """An Edge as it was read on 2027-01-01: the toolbar, and after it, deeper, the page. `whole`: with everything in between."""
    made = []

    def add(depth, role, name, can=("invoke",)):
        e = _element(f"e{len(made) + 1}", role, name, can=list(can))
        e.depth = depth
        made.append(e)
    for name in ("Minimize", "Maximize", "Close"):
        add(1, "Button", name)
    for depth in (1, 2, 3) if whole else ():
        add(depth, "Pane", "", can=())
    for name in ("Workspace", "Back", "Refresh", "Home", "Favorites", "Profile", "Settings and more", "Split", "Collections", "Copilot", "Share", "Save"):
        add(4, "Button", name)
    for depth in (4, 5) if whole else ():
        add(depth, "Pane", "", can=())
    add(6, "Edit", "Address and search bar", can=("set_value",))
    add(6, "Text", "Put your favourites here", can=("read_text",))
    for depth in (4, 5, 6, 7, 8) if whole else ():
        add(depth, "Pane", "", can=())
    add(9, "Document", "Page", can=())
    add(10, "Button", "Show more")
    for n in range(rows):
        add(10, "ListItem", "", can=())
        add(11, "Hyperlink", f"File {n}")
        add(11, "Button", f"Open {n}")
    return tree.Snapshot(handle="w", title="t", elements=made, truncated=False)


@pytest.mark.parametrize("whole", [True, False])
def test_the_page_is_in_what_the_ai_is_shown_of_a_browser(whole):
    """It was left out with the last buttons of the toolbar, with no line to say so."""
    shown = _browser(whole=whole).render(only_actionable=True, budget=1400)
    assert len(shown) <= 1400
    assert "Show more" in shown and "File 0" in shown and "Open 0" in shown and "Address and search bar" in shown
    assert "more Hyperlink not listed" in shown
    assert shown.count("File ") >= 3 and "favourites here" not in shown


def test_every_row_left_out_is_in_the_number_that_is_given():
    import re
    snapshot = _browser()
    shown = snapshot.render(only_actionable=True, budget=1400)
    listed = shown.count("can=")
    assert listed + sum(int(n) for n in re.findall(r"… (\d+) more", shown)) == len(snapshot.actionable())


def test_what_is_inside_a_row_left_out_goes_with_it():
    made = []
    for n in range(40):
        for depth, role, name in ((2, "ListItem", f"Song {n}"), (3, "Button", f"Play {n}")):
            e = _element(f"e{len(made) + 1}", role, name, can=["invoke"])
            e.depth = depth
            made.append(e)
    shown = tree.Snapshot(handle="w", title="t", elements=made, truncated=False).render(budget=900)
    assert "Play 0" in shown and "Play 39" not in shown and "more Button" not in shown and "more ListItem not listed" in shown


def test_of_a_link_the_address_goes_first_when_room_is_short():
    links = [_element(f"e{n}", "Hyperlink", f"Story {n}", can=["invoke"], value="https://example.com/a/long/address/that/says/nothing/more") for n in range(1, 40)]
    snapshot = tree.Snapshot(handle="w", title="t", elements=links, truncated=False)
    assert "https://" in snapshot.render(budget=90_000) and "https://" not in snapshot.render(budget=900)
    assert "= 'hello'" in _element("e1", "Edit", "Search", value="hello").describe(short=True), "what a field holds stays"


def test_a_short_list_has_no_line_that_says_nothing():
    made = []
    for n in range(40):
        for depth, role, name, can in ((2, "Group", "", ["invoke"]), (3, "Hyperlink", f"Story {n}", ["invoke"]), (4, "Text", f"Story {n}", ["read_text"]), (3, "Text", f"{n} points", ["read_text"])):
            e = _element(f"e{len(made) + 1}", role, name, can=can)
            e.depth = depth
            made.append(e)
    snapshot = tree.Snapshot(handle="w", title="t", elements=made, truncated=False)
    shown = snapshot.render(budget=900)
    assert "Group" not in shown and shown.count("Story 0") == 1 and "0 points" in shown
    assert snapshot.render().count("Story 0'") == 2, "with room for it, everything is there"


def test_a_page_that_has_just_opened_is_asked_again(monkeypatch):
    from primnox2.computer import chromium
    root, button = {"nodeId": "1", "role": {"value": "RootWebArea"}}, {"nodeId": "2", "role": {"value": "button"}}
    answers, slept = [[root], [root, {"nodeId": "3", "ignored": True}], [root, button]], []
    monkeypatch.setattr(chromium.time, "sleep", slept.append)
    link = SimpleNamespace(send=lambda what: {"nodes": answers.pop(0) if len(answers) > 1 else answers[0]})
    assert chromium._nodes(link) == [root, button] and len(slept) == 2
    answers[:] = [[root]]
    assert chromium._nodes(link) == [root], "a blank page is a page"
