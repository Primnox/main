"""The Cua Driver backend: identity, capability, and the error protocol.

Mocked at the `cua_driver.call` boundary rather than at `subprocess`, because
the thing worth pinning is how this adapter behaves given driver answers, and
routing every assertion through a fake CLI would test `json.dumps` at length
and the adapter barely at all. `test_cua_driver_*` covers the transport itself,
where the subprocess IS the subject.

The centrepiece is `test_identity_survives_the_label_being_rewritten`. It exists
because the first version of this adapter keyed element identity on role+label,
which is correct right up until the element is a text field — a Win32 EDIT
publishes its own contents as its UIA Name, so a successful `SetValue` renames
the very element the verifier is about to read back. Measured on the real test
window: `Edit '1001'` became `Edit 'HELLO FROM THE CUA BACKEND'`, `locate`
declared the field gone, and the write that had actually landed was reported as
`Stale`. A false negative on the elements most worth writing to.
"""
from __future__ import annotations

import pytest

from primnox2.computer import cua, cua_driver, targets


def element(index, role, label, **extra):
    row = {"element_index": index, "element_token": f"s1:{index}",
           "role": role, "label": label, "enabled": True, "depth": 1,
           "frame": {"x": 0, "y": 0, "w": 10, "h": 10}}
    row.update(extra)
    return row


def snapshot(*rows, **extra):
    payload = {"snapshot_id": "s1", "elements": list(rows),
               "element_count": len(rows), "total_element_count": len(rows),
               "elements_complete": True}
    payload.update(extra)
    return payload


@pytest.fixture
def target():
    return targets.Target(
        handle="win_1_2", hwnd=1, pid=2, title="Probe", window_class="X",
        process="probe.exe", bounds=(0, 0, 400, 300), foreground=False,
        minimized=False)


@pytest.fixture
def driver(monkeypatch):
    """A stand-in driver that records calls and serves a scripted window."""

    class Fake:
        def __init__(self):
            self.calls: list[tuple[str, dict]] = []
            self.window = snapshot(element(0, "Edit", "1001", value=""),
                                   element(1, "Button", "Press Me"))

        def call(self, tool, **args):
            self.calls.append((tool, args))
            if tool == "get_window_state":
                return self.window
            return {"ok": True}

    fake = Fake()
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    monkeypatch.setattr(cua_driver, "call", fake.call)
    return fake


# ── Reading ─────────────────────────────────────────────────────────────────

def test_read_maps_roles_and_infers_capability(driver, target):
    snap = cua.read(target)
    assert [e.ref for e in snap.elements] == ["c1", "c2"]
    assert [e.role for e in snap.elements] == ["Edit", "Button"]
    # Capability is inferred from role, since the driver reports none.
    assert snap.elements[0].patterns == ["set_value", "read_text"]
    assert snap.elements[1].patterns == ["invoke"]


def test_refs_are_c_prefixed_so_three_backends_can_coexist(driver, target):
    # `e3@7`, `p3@7` and `c3@7` have to be three different elements — the
    # prefix is the whole mechanism by which a model may hold refs from more
    # than one read at once.
    assert all(e.ref.startswith("c") for e in cua.read(target).elements)


def test_text_gets_no_patterns_so_the_actionable_filter_keeps_filtering(
        driver, target):
    """44 of 112 elements on a real window are Text. Handing every one of them
    `read_text` would make almost the whole tree actionable, which is the
    mistake `tree.py` records against ScrollItem."""
    driver.window = snapshot(element(0, "Text", "just a label"),
                             element(1, "Button", "Go"))
    snap = cua.read(target)
    assert snap.elements[0].patterns == []
    assert not snap.elements[0].actionable()
    assert [e.ref for e in snap.actionable()] == ["c2"]


def test_structural_chrome_is_dropped(driver, target):
    driver.window = snapshot(element(0, "TitleBar", "Probe"),
                             element(1, "ScrollBar", ""),
                             element(2, "Button", "Go"))
    assert [e.role for e in cua.read(target).elements] == ["Button"]


def test_a_capped_walk_is_reported_as_truncated(driver, target):
    """The driver's `elements_complete: false` has to reach `Snapshot.truncated`.
    Reporting a cap as a complete read is how a model concludes a window is
    empty when it is merely large."""
    driver.window = snapshot(element(0, "Button", "Go"),
                             elements_complete=False, total_element_count=900)
    assert cua.read(target).truncated is True


def test_unavailable_driver_raises_rather_than_returning_an_empty_window(
        monkeypatch, target):
    monkeypatch.setattr(cua_driver, "available", lambda: False)
    monkeypatch.setattr(cua_driver, "unavailable_reason", lambda: "daemon down")
    with pytest.raises(cua.Unavailable):
        cua.read(target)


# ── Identity ────────────────────────────────────────────────────────────────

def test_identity_survives_the_label_being_rewritten(driver, target):
    """The regression this adapter's first version failed.

    A Win32 EDIT reports its text as its Name, so writing to it renames it. If
    identity requires the label, the verifier's readback cannot find the field
    it just wrote to and reports Stale on a write that succeeded.
    """
    field = cua.read(target).elements[0]
    pattern = field.control.GetValuePattern()

    pattern.SetValue("HELLO FROM THE CUA BACKEND")
    # The window now reports the element under its NEW name, as the real one does.
    driver.window = snapshot(
        element(0, "Edit", "HELLO FROM THE CUA BACKEND",
                value="HELLO FROM THE CUA BACKEND"),
        element(1, "Button", "Press Me"))

    assert pattern.Value == "HELLO FROM THE CUA BACKEND"


def test_identity_survives_the_element_moving(driver, target):
    """Label held, index did not — a dialog opened above it."""
    field = cua.read(target).elements[0]
    driver.window = snapshot(element(0, "Text", "A dialog"),
                             element(1, "Edit", "1001", value="unchanged"),
                             element(2, "Button", "Press Me"))
    assert field.control.GetValuePattern().Value == "unchanged"


def test_a_vanished_element_is_refused_not_approximated(driver, target):
    """"I cannot find what you meant" and "here is something else" are not
    close together — the silent misclick this package exists to prevent."""
    field = cua.read(target).elements[0]
    driver.window = snapshot(element(0, "Button", "Press Me"))
    with pytest.raises(targets.Stale):
        field.control.GetValuePattern().Value


def test_a_same_role_neighbour_is_not_mistaken_for_the_element(driver, target):
    driver.window = snapshot(element(0, "Button", "Save"),
                             element(1, "Button", "Delete"))
    save, delete = cua.read(target).elements
    save.control.GetInvokePattern().Invoke()
    delete.control.GetInvokePattern().Invoke()
    tokens = [args["element_token"] for tool, args in driver.calls
              if tool == "click"]
    assert tokens == ["s1:0", "s1:1"]


# ── Acting ──────────────────────────────────────────────────────────────────

def test_set_value_addresses_the_element_by_token(driver, target):
    cua.read(target).elements[0].control.GetValuePattern().SetValue("x")
    tool, args = next(c for c in driver.calls if c[0] == "set_value")
    assert args["element_token"] == "s1:0"
    assert args["value"] == "x"
    assert args["pid"] == 2 and args["window_id"] == 1


def test_invoke_does_not_ask_for_the_foreground(driver, target):
    """`delivery_mode` is left unset on purpose: the driver's default is
    background, and it decides when background is impossible. Passing
    `foreground` pre-emptively steals the user's focus on a guess."""
    cua.read(target).elements[1].control.GetInvokePattern().Invoke()
    tool, args = next(c for c in driver.calls if c[0] == "click")
    assert "delivery_mode" not in args


def test_a_stale_token_is_retried_once_against_a_fresh_snapshot(
        driver, target, monkeypatch):
    """A refused token is proof the action did NOT run — the driver rejects the
    address before delivering anything — so this is the one retry `recovery.py`
    permits without asking whether repeating would hurt."""
    field = cua.read(target).elements[1]
    attempts = []

    def flaky(tool, **args):
        driver.calls.append((tool, args))
        if tool == "get_window_state":
            return driver.window
        attempts.append(args["element_token"])
        if len(attempts) == 1:
            raise cua_driver.DriverError("element_token is stale")
        return {"ok": True}

    monkeypatch.setattr(cua_driver, "call", flaky)
    field.control.GetInvokePattern().Invoke()
    assert len(attempts) == 2


def test_a_refusal_that_is_not_staleness_is_not_retried(driver, target,
                                                        monkeypatch):
    field = cua.read(target).elements[1]
    attempts = []

    def refusing(tool, **args):
        if tool == "get_window_state":
            return driver.window
        attempts.append(args)
        raise cua_driver.DriverError("Permission denied")

    monkeypatch.setattr(cua_driver, "call", refusing)
    with pytest.raises(cua_driver.DriverError):
        field.control.GetInvokePattern().Invoke()
    assert len(attempts) == 1


def test_value_is_read_live_not_from_the_snapshot(driver, target):
    """Serving the verifier from the read the write was based on would confirm
    every write by definition — the false-success bug, reintroduced."""
    field = cua.read(target).elements[0]
    before = sum(1 for tool, _ in driver.calls if tool == "get_window_state")
    field.control.GetValuePattern().Value
    after = sum(1 for tool, _ in driver.calls if tool == "get_window_state")
    assert after > before


def test_toggle_state_reads_the_selected_flag(driver, target):
    driver.window = snapshot(element(0, "CheckBox", "Enabled", selected=True))
    box = cua.read(target).elements[0]
    assert box.control.GetTogglePattern().ToggleState == "On"
    driver.window = snapshot(element(0, "CheckBox", "Enabled"))
    assert box.control.GetTogglePattern().ToggleState == "Off"


def test_bounds_come_from_the_frame(driver, target):
    driver.window = snapshot(
        element(0, "Button", "Go", frame={"x": 5, "y": 7, "w": 20, "h": 10}))
    assert cua.read(target).elements[0].control.bounds() == (5, 7, 25, 17)


# ── The transport's error protocol ──────────────────────────────────────────

def test_non_json_output_is_an_error_even_though_the_exit_code_is_zero(
        monkeypatch):
    """`cua-driver call` exits 0 on failure and explains itself in prose, so
    whether stdout parses IS the error protocol."""
    monkeypatch.setattr(cua_driver, "_run",
                        lambda *a, **k: "No window with window_id 999 exists.")
    with pytest.raises(cua_driver.DriverError, match="999"):
        cua_driver.call("get_window_state", pid=1, window_id=999)


def test_a_down_daemon_is_unavailable_rather_than_a_refusal(monkeypatch):
    """The split decides the caller's next move: Unavailable means use the
    native route, DriverError means this request was wrong."""
    monkeypatch.setattr(
        cua_driver, "_run",
        lambda *a, **k: "Cua Driver daemon is not running on \\\\.\\pipe\\cua-driver.")
    with pytest.raises(cua_driver.Unavailable):
        cua_driver.call("list_windows")


def test_the_mcp_error_envelope_is_also_a_refusal(monkeypatch):
    monkeypatch.setattr(cua_driver, "_run",
                        lambda *a, **k: '{"isError": true, "error": "nope"}')
    with pytest.raises(cua_driver.DriverError, match="nope"):
        cua_driver.call("click")


def test_arguments_go_over_stdin(monkeypatch):
    """The driver's own error text recommends stdin, because the positional
    form loses its quotes when a caller is invoked through PowerShell."""
    seen = {}

    def record(args, stdin=""):
        seen["args"], seen["stdin"] = args, stdin
        return "{}"

    monkeypatch.setattr(cua_driver, "_run", record)
    cua_driver.call("click", pid=7, element_token="s1:0")
    assert seen["args"] == ["call", "click"]
    assert '"pid": 7' in seen["stdin"]


def test_availability_is_cached_but_droppable(monkeypatch):
    probes = []

    def counting(args, stdin=""):
        probes.append(args)
        return "Cua Driver daemon is running"

    monkeypatch.setattr(cua_driver, "_run", counting)
    cua_driver.invalidate()
    assert cua_driver.available() and cua_driver.available()
    assert len(probes) == 1, "the second call should have been served from cache"
    cua_driver.invalidate()
    assert cua_driver.available()
    assert len(probes) == 2


def test_available_for_needs_both_a_pid_and_a_daemon(monkeypatch, target):
    monkeypatch.setattr(cua_driver, "available", lambda: True)
    assert cua.available_for(target) is True
    monkeypatch.setattr(cua_driver, "available", lambda: False)
    assert cua.available_for(target) is False


# ── Route selection ─────────────────────────────────────────────────────────

def test_the_driver_is_selectable_and_not_only_a_blind_window_fallback(
        monkeypatch):
    """`auto` almost never reaches the driver, which made it untestable.

    Measured against a live desktop: of seven open windows, the only ones whose
    native read came back `blind` — the sole condition that triggered the
    fallback — were cua-driver's own cursor overlays. Every real application
    read fine natively. So the backend existed, imported, passed its unit
    tests, and could not be exercised on anything a user would ask for.
    """
    from primnox2.tools import computer

    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "cua")
    assert computer._backend() == "cua"
    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "native")
    assert computer._backend() == "native"
    monkeypatch.delenv("PRIMNOX_COMPUTER_BACKEND", raising=False)
    assert computer._backend() == "auto"
    monkeypatch.setenv("PRIMNOX_COMPUTER_BACKEND", "nonsense")
    assert computer._backend() == "auto", "an unknown value must not disable reads"


# ── A select is checked, not trusted ────────────────────────────────────────
# Firefox ignores a background click on its tab strip while the driver reports
# the click as delivered. Measured: "selected 'Gmail'" came back and the window
# went on showing the Bunkwise tab.

def _quick(monkeypatch):
    from primnox2.computer import actions
    monkeypatch.setattr(actions, "_settle", lambda: None)
    return actions


def test_a_select_the_application_ignored_is_reported_as_a_failure(
        driver, target, monkeypatch):
    actions = _quick(monkeypatch)
    driver.window = snapshot(element(0, "TabItem", "Gmail", selected=False))
    tab = cua.read(target).elements[0]
    with pytest.raises(actions.ActionFailed, match="still not selected"):
        actions.select(tab)
    with pytest.raises(actions.ActionFailed, match="still not selected"):
        actions.invoke(tab)


def test_a_select_that_took_effect_still_reports_success(
        driver, target, monkeypatch):
    actions = _quick(monkeypatch)
    driver.window = snapshot(element(0, "TabItem", "Gmail", selected=False))
    tab = cua.read(target).elements[0]

    real_call = driver.call

    def call(tool, **args):
        if tool == "click":
            driver.window = snapshot(element(0, "TabItem", "Gmail", selected=True))
        return real_call(tool, **args)

    monkeypatch.setattr(cua_driver, "call", call)
    assert actions.select(tab) == "selected TabItem 'Gmail'"
    assert actions.invoke(tab) == "selected 'Gmail'"


def test_a_select_with_no_readable_state_is_not_called_a_failure(
        driver, target, monkeypatch):
    actions = _quick(monkeypatch)
    driver.window = snapshot(element(0, "ListItem", "report.txt"))
    item = cua.read(target).elements[0]
    assert actions.select(item) == "selected ListItem 'report.txt'"
