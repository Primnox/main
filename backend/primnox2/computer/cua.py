"""Cua Driver as an execution backend — a third route to the same window.

`chromium.py` established the shape and stated the design claim: an element from
another backend has to LOOK to the rest of this package exactly like a UIA one,
so `actions.invoke`, `actions.set_value` and `tree.live_value` work with no
branch and the model never learns which route carried it. This holds that claim
against a second, very different transport — a subprocess talking to a daemon
instead of a socket talking to a renderer — which is the real test of whether
the seam was in the right place.

Two things made the adapter smaller than expected, both measured against 0.21.0
rather than assumed:

  THE ROLE VOCABULARY IS ALREADY OURS. `tree.read` names a role by
  `ControlTypeName.replace("Control", "")`, and `get_window_state` walks the same
  UIA tree and reports the same strings — `Button`, `Edit`, `TabItem`, `Pane`.
  Sampled across three real windows (Settings, PowerShell, Opera): 112 elements,
  fifteen distinct roles, every one of them already in this package's
  vocabulary. So there is no role-mapping table here, unlike `chromium.py`,
  because there is nothing to map.

  CAPABILITY IS NOT REPORTED, SO IT IS INFERRED. UIA answers "does this element
  support InvokePattern" per element; the driver does not forward that. What it
  gives instead is role, `enabled`, an optional `selected`, and an optional
  `value`. So `PATTERNS` below derives capability from role, exactly as
  `chromium.ROLES` does for the DOM and for the same reason — the contract is
  that a button is a thing you click.

Where that inference is deliberately conservative, it is conservative in one
direction: `Text` gets NO patterns. On the native path a Text element is
actionable only when UIA really does answer TextPattern, and across the same
sample 44 of 112 elements were Text. Handing `read_text` to all of them would
make almost every node actionable and `render(only_actionable=True)` would stop
filtering anything — which is precisely the mistake `tree.py` records against
ScrollItem, in its own words a capability that "describes where a thing sits,
not what it does". A model that wants the words reads the label, which is on the
element line already.

THE STALENESS MODEL IS THE INTERESTING PART. The driver's own contract is that
`get_window_state` REPLACES the element-index map for that (pid, window_id):
`element_token` is `"<snapshot_id>:<index>"` and the previous snapshot's tokens
stop resolving. That is the same hazard `targets.Stale` and generational refs
exist for here, one layer down — so `Link` owns the current snapshot and
re-resolves a node against it by identity (index first, then role+label) rather
than trusting an index across refreshes. A node whose identity no longer appears
raises `Stale`, which `recovery.py` already classifies as REGROUND. What must
never happen is the failure this package was built around: an index that still
resolves, to something else, succeeding and verifying and being wrong.
"""
from __future__ import annotations

import threading
import time

from . import cua_driver, targets, tree
from .cua_driver import DriverError, Unavailable      # noqa: F401  — re-exported

# What a role can do, in this package's verb vocabulary (tree.INTERESTING_PATTERNS).
# Derived from role because the driver reports no per-element capability; see the
# module docstring for why Text is deliberately absent rather than read_text.
PATTERNS: dict[str, list[str]] = {
    "Button": ["invoke"],
    "SplitButton": ["invoke", "expand"],
    "Hyperlink": ["invoke"],
    "MenuItem": ["invoke"],
    "Edit": ["set_value", "read_text"],
    "Document": ["set_value", "read_text"],
    "ComboBox": ["set_value", "expand"],
    "CheckBox": ["toggle"],
    "RadioButton": ["select"],
    "TabItem": ["select"],
    "ListItem": ["select"],
    "TreeItem": ["select", "expand"],
    "Slider": ["set_value"],
    "Spinner": ["set_value"],
}

# Structural containers and chrome. Kept out for the same reason `NOISE_TYPES`
# keeps them out of a native read: they multiply the size of a snapshot without
# ever being the thing a model meant to operate.
SKIP_ROLES = frozenset({"TitleBar", "ScrollBar", "Thumb", "Separator", "Image"})

# The driver's walk is capped at ~5000 elements by default and says so. These are
# this package's own limits, matched to `tree.MAX_ELEMENTS` / `BROWSER_MAX_*`, so
# a window read through either route comes back the same size.
MAX_ELEMENTS = 400
BROWSER_MAX_ELEMENTS = 800
BROWSER_FETCH_ELEMENTS = 5000
MAX_DEPTH = 25


# What a newer driver has to be asked for. Its answer to a plain read is a text for a model to read, with no elements in it, so a window
# came back empty. It also takes a picture of the window unless told not to, and Primnox takes its own when it needs one.
WHOLE_READ = {"full_output": True, "include_screenshot": False, "timeout_ms": 5000}


def available_for(target: targets.Target) -> bool:
    """Whether this route can be used for this window at all.

    Cheap on purpose — the caller is choosing a route, not committing to one, so
    this must not cost a UIA walk. The daemon probe behind it is cached.
    """
    return bool(target.pid) and cua_driver.available()


class Link:
    """The live snapshot of one window, and the identity map over it.

    The analogue of `chromium.Link`, and it exists for the mirror-image reason.
    There, a socket was NOT held because reconnecting was cheaper than
    reconciling a tab that may have navigated. Here the snapshot IS held,
    because taking a new one is a full UIA walk of the target window AND it
    invalidates every token the last one handed out — so refreshing casually
    would be both slow and destructive.

    Refresh therefore happens only when a token is refused, which is the
    driver's way of saying the window moved on underneath us.
    """
    __slots__ = ("pid", "window_id", "_snapshot", "_lock")

    def __init__(self, pid: int, window_id: int) -> None:
        self.pid = pid
        self.window_id = window_id
        self._snapshot: "dict | None" = None
        self._lock = threading.RLock()

    # ── Snapshot lifecycle ──────────────────────────────────────────────

    def snapshot(self, *, refresh: bool = False, limit: int = MAX_ELEMENTS) -> dict:
        with self._lock:
            if self._snapshot is None or refresh:
                asked = {k: v for k, v in WHOLE_READ.items() if cua_driver.takes("get_window_state", k)}
                self._snapshot = cua_driver.call(
                    "get_window_state", pid=self.pid, window_id=self.window_id,
                    max_elements=limit, max_depth=MAX_DEPTH, **asked)
            return self._snapshot

    def elements(self, *, refresh: bool = False, limit: int = MAX_ELEMENTS) -> list[dict]:
        return self.snapshot(refresh=refresh, limit=limit).get("elements") or []

    # ── Identity ────────────────────────────────────────────────────────

    def locate(self, index: int, role: str, label: str, ordinal: int = 0, *,
               refresh: bool = False) -> dict:
        """The element this node names, in the CURRENT snapshot.

        THE LABEL CANNOT BE PART OF THE IDENTITY, and finding that out cost a
        working write. A Win32 EDIT reports its own text as its UIA Name, so
        `Edit '1001'` became `Edit 'HELLO FROM THE CUA BACKEND'` the moment
        SetValue landed — and a match keyed on role+label then declared the
        field gone. The verifier's readback raised `Stale` on a write that had
        in fact succeeded, which is the false-NEGATIVE twin of the false-success
        bug this whole layer exists to prevent, and it fires on exactly the
        elements most worth writing to.

        So identity is index-then-ordinal, with the label demoted to a
        confirming signal. The four steps are ordered by how much they claim:

          1. index + role + label  — nothing moved and nothing was rewritten.
          2. index + role + ordinal — the index held; the label was rewritten,
             which is what a successful write to a text field looks like.
          3. role + label          — the element moved but still says the same.
          4. role + ordinal        — it moved AND was rewritten. `selector_for`
             already treats "the Nth thing of this role" as durable identity;
             this is that, restated where the token has expired.

        Anything else is refused rather than approximated, because "I cannot
        find what you meant" and "here is something else" are not close
        together.

        A label several rows share is not an identity either. Explorer labels
        every file's name cell 'Name'. Measured on a real window: after
        draft.txt was renamed, its old index held alpha.txt's 'Name' cell, the
        index+role+label match took it, and a rename that had landed on disk
        was reported as "did not take". A model told that retries, on whatever
        the wrong match points at. So a shared label only counts together with
        the ordinal, and position alone is trusted only when the label is gone
        from the window — the rewrite in step 4 — not when it names several.
        """
        rows = self.elements(refresh=refresh)
        same = [r for r in rows if r.get("role") == role]
        carrying = sum(1 for r in same if (r.get("label") or "") == label)

        def nth(row: dict) -> int:
            return same.index(row) if row in same else -1

        for row in same:
            if (row.get("element_index") == index and (row.get("label") or "") == label
                    and (carrying == 1 or nth(row) == ordinal)):
                return row
        for row in same:
            if row.get("element_index") == index and nth(row) == ordinal:
                return row
        if carrying == 1:
            for row in same:
                if (row.get("label") or "") == label:
                    return row
        if carrying == 0:
            for row in same:
                if nth(row) == ordinal:
                    return row
        if not refresh:
            return self.locate(index, role, label, ordinal, refresh=True)
        raise targets.Stale(
            f"{role} {label!r} is no longer in that window. It has closed, been "
            "renamed, or been replaced since the last read — read the window "
            "again and use a ref from the new read.")

    def token(self, index: int, role: str, label: str, ordinal: int = 0) -> str:
        return self.locate(index, role, label, ordinal)["element_token"]

    # ── Acting ──────────────────────────────────────────────────────────

    def act(self, tool: str, index: int, role: str, label: str,
            ordinal: int = 0, **args) -> dict:
        """One driver call against one element, retried once against a fresh
        snapshot when the token has expired.

        The retry is not a general one. `recovery.py` is emphatic that the
        question is whether the operation RAN, not whether repeating it is
        harmless — and a refused token is proof that it did not run, because the
        driver rejects the address before it delivers anything.
        """
        try:
            return cua_driver.call(
                tool, pid=self.pid, window_id=self.window_id,
                element_token=self.token(index, role, label, ordinal), **args)
        except DriverError as exc:
            if "stale" not in str(exc).lower():
                raise
            self.snapshot(refresh=True)
            return cua_driver.call(
                tool, pid=self.pid, window_id=self.window_id,
                element_token=self.token(index, role, label, ordinal), **args)

    def live(self, index: int, role: str, label: str, ordinal: int,
             field: str) -> str:
        """One field, read fresh from the window rather than from the snapshot.

        This is what the verifier runs on, so it must not be served from the
        read that the write was based on — a cached value would confirm every
        write by definition, which is the false-success bug the whole
        verification layer exists to prevent.
        """
        return str(self.locate(index, role, label, ordinal,
                               refresh=True).get(field) or "")


class _Node:
    """One driver-side element, wearing the interface `actions.py` calls.

    Holds identity (index, role, label), never a token: a token is scoped to one
    snapshot and this outlives snapshots, exactly as `chromium._Node` holds a
    backendNodeId and resolves it per call rather than caching an object id that
    a re-render would detach.
    """
    __slots__ = ("_link", "_index", "_role", "_label", "_ordinal")

    def __init__(self, link: Link, index: int, role: str, label: str,
                 ordinal: int = 0) -> None:
        self._link = link
        self._index = index
        self._role = role
        self._label = label
        # Which one of its role it was in the read that produced it. The half of
        # the identity that survives the element's own label being rewritten —
        # see `Link.locate`.
        self._ordinal = ordinal

    def _act(self, tool: str, **args) -> dict:
        return self._link.act(tool, self._index, self._role, self._label,
                              self._ordinal, **args)

    def _live(self, field: str) -> str:
        return self._link.live(self._index, self._role, self._label,
                               self._ordinal, field)

    # ── The pattern interface ───────────────────────────────────────────
    #
    # Instances, never classes — `chromium._Node` records what happens
    # otherwise: `_Value.Value` on the CLASS hands back the property descriptor
    # rather than the window's value, so every verification compares against
    # `<property object at 0x...>` and comes back unconfirmed without ever
    # raising. The shape is right and the content is nonsense.
    def GetInvokePattern(self):
        return _Invoke(self)

    def GetValuePattern(self):
        return _Value(self)

    def GetTogglePattern(self):
        return _Toggle(self)

    def GetSelectionItemPattern(self):
        return _Clickable(self)

    def GetExpandCollapsePattern(self):
        return _Clickable(self)

    def GetTextPattern(self):
        return _Text(self)

    def bounds(self) -> "tuple[int, int, int, int]":
        frame = self._link.locate(self._index, self._role, self._label,
                                  self._ordinal).get("frame")
        if not frame:
            return (0, 0, 0, 0)
        x, y = int(frame.get("x", 0)), int(frame.get("y", 0))
        return (x, y, x + int(frame.get("w", 0)), y + int(frame.get("h", 0)))


class _Invoke:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    def Invoke(self):
        # `delivery_mode` is left at its default deliberately. The driver's own
        # documentation is unusually firm that background is the mandatory first
        # attempt and that fronting on a guess — because a target "looks like"
        # Electron or GTK — needlessly steals the user's focus. That is the same
        # position this package takes, so there is nothing to override.
        self._node._act("click")


class _Clickable(_Invoke):
    """Select and Expand both arrive as a click. The distinction is real to a
    model choosing an action and absent from the transport."""

    def Select(self):
        self.Invoke()

    @property
    def IsSelected(self):
        # Read fresh, never from the snapshot the click was based on. Raises
        # when the driver has no `selected` for this element, so the caller
        # treats the state as unknown rather than as "not selected".
        #
        # Only for tabs. A fresh read replaces the Link's snapshot and the
        # driver expires every token the old one handed out, so checking a
        # list row broke the next action on a ref read before the select
        # (Explorer: select a file, then write its Name cell, which then
        # refused the direct write). A tab strip is what ignores a background
        # select; a row does not, and its state stays unknown here.
        if self._node._role != "TabItem":
            raise LookupError("selected state is only re-read for tabs")
        row = self._node._link.locate(self._node._index, self._node._role,
                                      self._node._label, self._node._ordinal,
                                      refresh=True)
        if "selected" not in row:
            raise LookupError("no selected state reported")
        return bool(row["selected"])

    def Expand(self):
        self.Invoke()


class _Value:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def Value(self):
        return self._node._live("value")

    def SetValue(self, text):
        self._node._act("set_value", value=str(text))


class _Toggle:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def ToggleState(self):
        # `selected` is the only state the driver reports for a checkable
        # element, and it is absent rather than false when unchecked.
        row = self._node._link.locate(
            self._node._index, self._node._role, self._node._label,
            self._node._ordinal, refresh=True)
        return "On" if row.get("selected") else "Off"

    def Toggle(self):
        self._node._act("click")


class _Text:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def DocumentRange(self):
        return self._node._live("value") or self._node._label


# ── Reading ─────────────────────────────────────────────────────────────────

def read(target: targets.Target) -> tree.Snapshot:
    """The window as a Snapshot, in the same shape a UIA read produces.

    Raises `Unavailable` when the driver cannot be reached, which the caller
    turns into "use the native route" rather than into a failed turn — the same
    contract `chromium.read` has.
    """
    if not cua_driver.available():
        raise Unavailable(cua_driver.unavailable_reason())

    link = Link(target.pid, target.hwnd)
    limit = BROWSER_MAX_ELEMENTS if target.is_browser else MAX_ELEMENTS
    snapshot = _snapshot(target, link, limit)
    # A Chromium-based window builds its accessibility tree only once
    # something asks, so the first answer is a stub (tree.read does the same
    # wait on the native route). Measured on Spotify through the driver: 5
    # elements on the first read, then 271.
    if (target.is_chromium and (not any(e.actionable() for e in snapshot.elements)
                                or tree._stub_document(snapshot.elements))
            and tree._claim_activation(target.hwnd)):
        # As soon as it is there. A fresh read each time: the link keeps its last answer, which is the stub.
        ends, found = time.monotonic() + tree.BROWSER_ACTIVATION_S, -1
        while True:
            time.sleep(tree.ACTIVATION_LOOK_S)
            snapshot = _snapshot(target, link, limit, refresh=True)
            there = any(e.actionable() for e in snapshot.elements) and not tree._stub_document(snapshot.elements)
            if time.monotonic() >= ends or (there and len(snapshot.elements) == found):
                break
            found = len(snapshot.elements)
    return snapshot


def _snapshot(target: targets.Target, link: "Link", limit: int, *,
              refresh: bool = False) -> tree.Snapshot:
    # The driver walks depth-first and caps by count, and a browser keeps every
    # tab's page in the tree, so the active page can sit past the cap (Nimbus,
    # 17 tabs: 800 rows were all background pages). Browsers are fetched wide,
    # scoped to the active page, and only then cut to `limit`.
    wide = tree._is_browser_target(target)
    payload = link.snapshot(limit=BROWSER_FETCH_ELEMENTS if wide else limit, refresh=refresh)
    rows = payload.get("elements") or []

    elements: list[tree.Element] = []
    # Ordinal is counted over the DRIVER's rows, not over the elements kept, so
    # it still names the same control after SKIP_ROLES has dropped some of them
    # — the whole point of it is to be a coordinate in the window rather than in
    # this function's output.
    seen: dict[str, int] = {}
    for row in rows:
        role = row.get("role") or ""
        ordinal = seen.get(role, 0)
        seen[role] = ordinal + 1
        if role in SKIP_ROLES:
            continue
        label = (row.get("label") or "")[:200]
        index = row.get("element_index")
        if index is None:
            continue
        patterns = list(PATTERNS.get(role, ()))
        frame = row.get("frame") or {}
        x, y = int(frame.get("x", 0)), int(frame.get("y", 0))
        elements.append(tree.Element(
            ref=f"c{len(elements) + 1}",
            role=role,
            name=label,
            value=str(row.get("value") or "")[:400],
            patterns=patterns,
            bounds=(x, y, x + int(frame.get("w", 0)), y + int(frame.get("h", 0))),
            enabled=bool(row.get("enabled", True)),
            depth=int(row.get("depth") or 0),
            hwnd=target.hwnd,
            control=_Node(link, index, role, label, ordinal),
        ))

    # `elements_complete` is the driver's own word for "the walk hit its cap",
    # and it maps exactly onto what `Snapshot.truncated` promises the model —
    # that what is missing is missing because of a limit, not because it is not
    # there. Reporting the cap as a complete read is how a model concludes a
    # window is empty when it is merely large.
    truncated = payload.get("elements_complete") is False and bool(
        payload.get("total_element_count", 0) > len(rows))

    missed: list = []
    elements = tree._scope_browser(target, elements, native_hint=True, missed=missed)
    if wide and len(elements) > limit:
        elements = elements[:limit]
        truncated = True
    return tree.Snapshot(handle=target.handle, title=target.title,
                         elements=elements, truncated=truncated, scope_missed=bool(missed))
