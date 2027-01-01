"""Accessibility tree — reading a window as structure instead of pixels.

This is the half of computer use that actually works. A screenshot tells a
model where things appear to be; the UI Automation tree tells it what they
are, what they are called, whether they are enabled, and — the part that
matters most — which of them can be operated directly. Measured on Windows 11
Notepad while a full-screen game held the foreground, the tree read back
completely: menu items, toolbar buttons with their accelerators in the name,
the document and its text.

The design consequence of that measurement is in `Element.patterns`. A UIA
*control pattern* is a first-class way to operate a control — Invoke a
button, SetValue an edit, Toggle a checkbox — and unlike a synthesised click
it is delivered to the control itself, so it works on an unfocused window and
needs no coordinates. Modern apps make this mandatory rather than merely
nicer: every toolbar button in Notepad reports `NativeWindowHandle == 0`,
because WinUI and XAML controls are painted by their host and have no window
of their own. There is nothing for a mouse message to be posted to. Patterns
are the only way in.

Two traps in the `uiautomation` library, both hit while building this:

  Controls are lazy. A control object re-finds itself by search criteria on
  every property access, and the default timeout is ten seconds — so reading
  `.Name` on a control that has since vanished blocks the worker for ten
  seconds and then raises. The tree is therefore walked ONCE, eagerly, into
  plain dataclasses, and the live COM objects are cached alongside by ref.
  Nothing outside this module ever touches a lazy control.

  Control type is not capability. Notepad's text area is a `DocumentControl`,
  not the `EditControl` a reasonable person would search for. Searching by
  type finds nothing; searching by *pattern* finds it immediately. Elements
  are therefore described and selected by what they can do.
"""
from __future__ import annotations

import threading
import time
import unicodedata
from dataclasses import dataclass, field

import uiautomation as auto
import win32gui
from comtypes import COMError

from . import targets

# Every property read goes through the lazy re-find described above. One
# second is long enough for a control that exists and short enough that a
# control that does not costs a beat rather than a stall.
SEARCH_TIMEOUT_S = 1.0

# The tree of a rich application is enormous — a browser reports tens of
# thousands of nodes — and all of it would land in the context window. These
# are the two limits that keep a read useful rather than merely complete.
MAX_DEPTH = 12
MAX_ELEMENTS = 400

# A browser's tree is the live DOM, not a fixed set of controls, so it is both
# much deeper and much wider than a native window's — a page nests its useful
# controls well past where a native application would have finished, and a
# results list can carry hundreds of links worth reading. Applying the native
# limits to a browser truncates the page before reaching the content, which
# reads to a model as an empty page rather than as a truncated one.
BROWSER_MAX_DEPTH = 24
BROWSER_MAX_ELEMENTS = 800

# How long at most to let a browser build its accessibility tree before it is
# read. Chromium enables accessibility on demand and populates it in the
# renderer. Only a window without any page is given all of it (_wait_for_page).
BROWSER_ACTIVATION_S = 2.0
ACTIVATION_LOOK_S = 0.2
PAGE_LOOK_S = 0.05
PAGE_QUIET_S = 0.4
NAMED_ENOUGH = 8

# Patterns worth reporting, in the order a model should prefer them. Invoke
# before Toggle before Value is not arbitrary: it is cheapest-and-most-direct
# first, so a button that reports several is described by the one that most
# plainly means "operate this".
INTERESTING_PATTERNS = (
    ("Invoke", "invoke"),
    ("Toggle", "toggle"),
    ("Value", "set_value"),
    ("ExpandCollapse", "expand"),
    ("SelectionItem", "select"),
    ("Text", "read_text"),
)

# ScrollItem is deliberately NOT in that list, and the reason is measured.
# Nearly every element inside a scrollable container supports it — 88 of 89 on
# a real browser window — because "can be scrolled into view" is a property of
# where a thing sits, not of what it does. Reporting it would put `can=` on
# essentially every node, and since `actionable()` is "enabled and has at
# least one pattern", it would make every element in the window actionable and
# the filter that keeps a read readable would stop filtering anything.
#
# It was invisible until the cache work, because the old capability check
# asked the wrapper class rather than UIA, and no wrapper class defines a
# ScrollItem getter. A true capability nobody could see.

# Control types that are pure decoration. Keeping them multiplies the size of
# a read without adding anything actionable — a WinUI toolbar spends most of
# its nodes on icon glyphs whose entire content is a private-use codepoint.
NOISE_TYPES = frozenset({"SeparatorControl", "ThumbControl", "ImageControl"})

_lock = threading.RLock()
_initialised = False

# COM is per-thread, so "has this been set up" is a per-thread question and
# cannot be answered by a module-level flag. See `_ensure_uia`.
_thread_state = threading.local()

# Which browser windows have already been given the activation grace period,
# and when. Time-boxed rather than permanent because Windows recycles HWNDs:
# a number that named a browser an hour ago can name a different window now,
# and that window deserves its own one chance.
_activated: dict[int, float] = {}
ACTIVATION_MEMORY_S = 600.0


def _claim_activation(hwnd: int) -> bool:
    """True the first time this window is worth waiting for, then False."""
    now = time.time()
    with _lock:
        for stale in [h for h, at in _activated.items()
                      if now - at > ACTIVATION_MEMORY_S]:
            _activated.pop(stale, None)
        if hwnd in _activated:
            return False
        _activated[hwnd] = now
        return True


def _ensure_uia() -> None:
    """UIA is COM, and COM is per-thread — which is TWO facts, not one.

    The module-level settings are global and must be applied once. COM
    initialisation is per-thread and must be applied on every thread that
    touches a control. The first version of this function conflated them: it
    guarded both behind one `_initialised` flag and left COM to the library's
    lazy init, on the belief — stated in its own docstring — that
    `uiautomation` "initialises COM lazily on first use per thread, which is
    correct".

    It does not. `InitializeUIAutomationInCurrentThread` is a thin wrapper
    around `comtypes.CoInitializeEx()` that the caller is expected to invoke,
    and nothing calls it implicitly. Whichever thread happened to run the first
    read got COM for free because some earlier import had already initialised
    it there; every other pool thread got:

        [WinError -2147221008] CoInitialize has not been called
        Can not load UIAutomationCore.dll.

    Which is why this surfaced as a *random* tool failure rather than a
    consistent one, and why it never reproduced under pytest — the suite drives
    reads from the main thread, and only the scheduler hands them to a pool.

    No `CoUninitialize` to match. These are long-lived worker threads, and the
    session holds live COM controls across turns; tearing COM down at the end
    of a call would invalidate every element ref the model is still holding.
    """
    global _initialised
    with _lock:
        if not _initialised:
            auto.SetGlobalSearchTimeout(SEARCH_TIMEOUT_S)
            # The library writes `@AutomationLog.txt` into the current working
            # directory whenever a lookup times out, and prints the same lines
            # to stdout. A control that has vanished is an ordinary outcome
            # here — the walk skips it — so this is not error reporting, it is
            # a file appearing in whatever directory Primnox happened to be
            # started from. `''` disables the file; the timeouts still surface
            # as exceptions where they are actually handled.
            auto.Logger.SetLogFile("")
            _initialised = True

    if getattr(_thread_state, "com_ready", False):
        return
    try:
        auto.InitializeUIAutomationInCurrentThread()
    except OSError as exc:
        # RPC_E_CHANGED_MODE (-2147417850): this thread already has COM up in
        # the other apartment model. That is a success for our purposes — COM
        # is initialised, which is the whole requirement — and re-raising would
        # turn a working thread into a failed read.
        if getattr(exc, "winerror", None) != -2147417850:
            raise
    _thread_state.com_ready = True


def _visible(text: str) -> str:
    """The text without invisible format characters.

    Explorer wraps every date in left-to-right marks, and repr() shows each as
    a six-character escape: `'\\u200e25-\\u200e09-\\u200e2026'` for 25-09-2026.
    Longer, and harder to read, for no information.
    """
    if not text or text.isascii():
        return text
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")


@dataclass
class Element:
    """One node, flattened. Everything here was read eagerly."""
    ref: str                       # stable within one read, e.g. "e12"
    role: str                      # UIA control type, minus the "Control"
    name: str
    value: str
    patterns: list[str]            # actions this element genuinely supports
    bounds: tuple[int, int, int, int]
    enabled: bool
    depth: int
    hwnd: int                      # 0 for XAML/WinUI elements — see docstring
    control: object = field(repr=False, default=None)   # live COM handle
    # checked / unchecked / mixed, pressed, selected, expanded / collapsed.
    # Without it a model could toggle a switch but never see which way it
    # points — measured: "make sure Wi-Fi is on" was unanswerable from a read,
    # and a checkbox click came back "its state stayed unknown".
    state: str = ""
    # UIA IsOffscreen. A browser keeps every tab's Document in the tree and
    # marks the inactive ones offscreen. False when the route can't tell.
    offscreen: bool = False

    def actionable(self) -> bool:
        return self.enabled and bool(self.patterns) and self.has_area()

    def has_area(self) -> bool:
        """Something on screen a person could point at. A Chromium-based app
        (Spotify, Discord, VS Code) keeps its browser's "Address and search
        bar" in the tree at 0x0 pixels: invisible, and typing into it changes
        a URL nobody sees. Measured 2026-09-26: a 9B asked to play songs in
        Spotify chose it as the search box, and spent its steps there."""
        left, top, right, bottom = self.bounds
        return right > left and bottom > top

    def qualified(self, generation: "int | None") -> str:
        """The ref as the model should see it: `e12@481`.

        The generation is not decoration. A bare `e12` means "the twelfth node
        of some read", and there is no way to tell which read — so a ref quoted
        back after the window changed lands on whatever is twelfth NOW. That is
        a silent misclick, and it is the failure mode with the worst shape: it
        succeeds, it verifies, and it is wrong. Stamping the read the ref came
        from turns it into a detectable one.
        """
        return self.ref if generation is None else f"{self.ref}@{generation}"

    def describe(self, generation: "int | None" = None, *, indent_from: int = 0, short: bool = False) -> str:
        """One line, written to be read by a model choosing what to click.

        Indented by depth below `indent_from`, the shallowest row being shown:
        measured on File Explorer, indenting from the window root spent eight to
        twelve spaces on every line before any of them said anything.
        `short`: without where a link with a name leads, which is the longest
        thing on most lines of a web page.
        """
        name, value = _visible(self.name), _visible(self.value)
        label = name or value or "(unlabelled)"
        if len(label) > 70:
            label = label[:70] + "…"
        parts = [f"[{self.qualified(generation)}]", self.role, repr(label)]
        # What a labelled field actually CONTAINS. Only the label was shown, so
        # a File Explorer row read as `Edit 'Size'` with the size itself — the
        # single thing the question was about — nowhere in the output, and the
        # same for every named text box holding text.
        if value and value != name and not (short and self.role == "Hyperlink"):
            content = value if len(value) <= 70 else value[:70] + "…"
            parts.append("= " + repr(content))
        if self.state:
            parts.append(self.state.upper())
        if self.patterns:
            parts.append("can=" + ",".join(self.patterns))
        if not self.enabled:
            parts.append("DISABLED")
        return "  " * min(max(self.depth - indent_from, 0), 8) + " ".join(parts)

    def to_json(self) -> dict:
        return {
            "ref": self.ref, "role": self.role, "name": self.name,
            "value": self.value, "patterns": self.patterns,
            "bounds": list(self.bounds), "enabled": self.enabled,
            "depth": self.depth, "state": self.state,
        }


@dataclass
class Snapshot:
    """One read of one window. Refs are only meaningful against this read."""
    handle: str
    title: str
    elements: list[Element]
    truncated: bool = False
    # Which read this is, counted per session. 0 means "unstamped" — a bare
    # `tree.read` outside a session, where there is nothing to be stale
    # against and the qualified form would be a promise nobody can keep.
    generation: int = 0
    # Set by the Cua route when the window is a browser whose active page was
    # not among the driver's rows, so the read shows background tabs instead.
    scope_missed: bool = False

    def by_ref(self, ref: str) -> "Element | None":
        return next((e for e in self.elements if e.ref == ref), None)

    def actionable(self) -> list[Element]:
        return [e for e in self.elements if e.actionable()]

    @property
    def blind(self) -> bool:
        """True when this window cannot be operated by element at all.

        Games and custom-drawn applications ship no UI Automation provider,
        so the tree is empty or decorative. Measured on a running title: the
        read returned zero elements. That is not a failure to report as an
        error — the window is still there and still clickable — but it does
        mean the caller has to fall back to coordinates, and it has to KNOW
        that rather than concluding the window is empty.

        Window chrome does not count. Every top-level window has a title bar
        whose System menu and Minimise/Maximise/Close buttons are perfectly
        actionable, so "no actionable element" was never true of a real
        window: measured 2026-09-26 on a Tk app, UIA saw exactly that chrome
        and nothing of the content, the window read as sighted, the model got
        no screenshot and no coordinate fallback, invented a ref for a text
        box it was never shown, and looped on type_into until the turn timed
        out.
        """
        chrome = self._chrome_refs()
        return not any(e.actionable() and e.ref not in chrome for e in self.elements)

    def _chrome_refs(self) -> set[str]:
        """The title bar and everything walked beneath it."""
        chrome: set[str] = set()
        bar_depth: "int | None" = None
        for e in self.elements:
            if bar_depth is not None and e.depth <= bar_depth:
                bar_depth = None
            if e.role == "TitleBar":
                chrome.add(e.ref)
                bar_depth = e.depth
            elif bar_depth is not None:
                chrome.add(e.ref)
        return chrome

    def render(self, *, only_actionable: bool = False,
               budget: "int | None" = None) -> str:
        """One line per element, in reading order.

        With a `budget`, a read too long for it has its long runs of like
        siblings shortened first, so every part of the window keeps a few rows.
        Cutting the end instead lands wherever the characters run out, and in
        tree order that is before the content. Measured on a real Explorer
        window: 159 elements, of which the model was shown 28, all navigation
        pane and toolbar, so a folder with files in it read as empty.
        """
        rows = self.actionable() if only_actionable else self.elements
        stamp = self.generation or None
        text = self._lines(rows, stamp, keep=None)
        if budget is not None and len(text) > budget:
            for keep in SIBLINGS_KEPT:
                text = self._lines(rows, stamp, keep=keep)
                if len(text) <= budget:
                    break
        return text

    def _lines(self, rows: list[Element], stamp: "int | None", *,
               keep: "tuple[int, int, int] | None") -> str:
        if keep is not None:
            rows = _telling(rows, self.elements)
        hidden, summaries = _collapse(rows, *keep, everything=self.elements) if keep is not None else (set(), {})
        base = min((e.depth for e in rows), default=0)
        # The note goes first: a read that still overruns is cut at the end,
        # and the note is the part that says how to reach what was left out.
        lines = [SHORTENED_NOTE] if summaries else []
        for index, element in enumerate(rows):
            if index in summaries:
                lines.append(summaries[index])
            if index not in hidden:
                lines.append(element.describe(stamp, indent_from=base, short=keep is not None))
        if self.truncated:
            lines.append(
                f"… tree truncated at {len(self.elements)} elements. Narrow the read "
                "to a region, or act on what is listed.")
        if not lines:
            return "(this window exposes no accessible elements)"
        return "\n".join(lines)


# How many of a run of like siblings a shortened read keeps, as (items, the
# rest), tried in order until the read fits its budget. Items are the rows of
# a list or grid, which is where a window's content lives; the last step keeps
# three of those and one of everything else. Measured on a real Explorer
# window, keeping three of everything was still 3,120 characters, and the
# navigation pane, breadcrumb and toolbars were most of it.
# The last number is for what is around a web page (tabs, toolbar, favourites): of that little is wanted, and it used to take all the room.
# Of a page with many short runs the first step that fits shows one of each, so there are more steps than a window needs.
SIBLINGS_KEPT = ((10, 10, 6), (6, 6, 6), (5, 5, 4), (4, 4, 4), (3, 3, 4), (3, 2, 2), (3, 1, 1))
ITEM_ROLES = frozenset({"ListItem", "DataItem"})
SHORTENED_NOTE = ("(Shortened to fit: '… more' lines stand for rows not listed. "
                  "read_window with find='<words from a name>' lists the matching "
                  "elements and what is inside them.)")


def _places(rows: list[Element], everything: "list[Element]") -> "list[tuple[int, int]]":
    """Of each row (the row it is really inside, the page it is on), each -1 for none.

    From the whole read and not from the rows: what a row is inside is often not listed itself. By the rows alone everything deeper after a
    button was inside that button, and in a browser the last button of the toolbar is followed by the page: it was left out with the
    button, without a line to say so, and the AI was shown Back, Refresh and Home (an Edge, 2027-01-01)."""
    at = {id(element): index for index, element in enumerate(rows)}
    places = [(-1, -1)] * len(rows)
    stack: "list[tuple[int, int, int]]" = []                # depth, the row it is or is in, its page
    for index, element in enumerate(everything):
        while stack and stack[-1][0] >= element.depth:
            stack.pop()
        above, inside, page = stack[-1] if stack else (element.depth - 1, -1, -1)
        if above != element.depth - 1:
            inside = -1                                     # what it is in was left out of the read: not the last thing before it, then
        row = at.get(id(element))
        if row is not None:
            places[row] = (inside, page)
        stack.append((element.depth, inside if row is None else row, index if element.role == "Document" else page))
    return places


def _telling(rows: list[Element], everything: "list[Element]") -> list[Element]:
    """Without the rows that say nothing: a text that repeats the link or button it is in, and a group without a name. On a web page that
    is half of them, and where room is short each is a link that isn't shown."""
    places = _places(rows, everything)
    return [e for e, (inside, _) in zip(rows, places)
            if not (e.role == "Text" and inside != -1 and (e.name or "").strip() in (rows[inside].name or ""))
            and not (e.role in ("Group", "Pane") and not (e.name or "").strip() and not (e.value or "").strip())]


def _collapse(rows: list[Element], keep_items: int, keep_other: int, keep_around: int,
              everything: "list[Element] | None" = None) -> "tuple[set[int], dict[int, str]]":
    """Which rows to leave out, and the line that stands in for each run.

    A run is rows of one role, equally deep, in the same row and on the same page: the navigation pane's folders, a toolbar's buttons, a
    list's items. Each keeps its first few; the rest, and everything inside them, become one line saying how many.
    """
    places = _places(rows, everything or rows)
    a_page = any(page != -1 for _, page in places)
    around = [a_page and page == -1 for _, page in places]
    runs: dict[tuple, list[int]] = {}
    for index, element in enumerate(rows):
        # What is around a page is a dozen short runs, each at a depth of its own: one of each kind of control, then, not of each depth.
        runs.setdefault((-1, -1, -1, element.role) if around[index] else (*places[index], element.depth, element.role), []).append(index)

    hidden: set[int] = set()
    first_left_out: dict[int, int] = {}
    base = min((e.depth for e in rows), default=0)
    for (*_, role), members in runs.items():
        if around[members[0]]:
            kept = 0 if role == "Text" else keep_around
        else:
            kept = keep_items if role in ITEM_ROLES else keep_other
        left_out = members[kept:]
        # One summary line costs about what one row does, so a run only a row
        # or two over is shown whole, except around a page.
        if not left_out or (len(left_out) == 1 and kept):
            continue
        first_left_out[left_out[0]] = len(left_out)
        hidden.update(left_out)
    for index, (inside, _) in enumerate(places):            # in reading order, so what a row is inside was decided before it
        if inside in hidden:
            hidden.add(index)

    # A run inside something already left out is covered by that one's line.
    summaries = {
        index: "  " * min(max(rows[index].depth - base, 0), 8)
        + f"… {count} more {rows[index].role} not listed"
        for index, count in first_left_out.items()
        if places[index][0] not in hidden
    }
    return hidden, summaries


def _pattern_names(control) -> list[str]:
    """Which patterns this control really supports — asked of UIA, not of the
    wrapper class.

    This used to do `getattr(control, "GetInvokePattern", None)` and skip the
    pattern when the attribute was missing. That reads as defensive and is
    silently lossy, because `uiautomation` defines those getters on
    control-type SUBCLASSES: `ButtonControl` has `GetInvokePattern`,
    `PaneControl` has no pattern getters at all. So capability was being
    decided by control type — the precise mistake this module's docstring
    opens by warning about, made one layer further down where nothing showed
    it.

    Measured on the Claude window: four elements supporting Invoke, one
    supporting Value and one supporting Text came back with NO patterns, so
    they were not actionable, so `blind` was prepared to call a window with
    working buttons unreadable.

    `GetPattern` goes to `IUIAutomationElement::GetCurrentPattern`, which is
    UIA answering about the element rather than Python answering about its own
    class. The question is still "does an object come back" — several WinUI
    controls advertise a pattern and then hand back None — which is why this
    asks for the pattern rather than reading the IsXxxPatternAvailable flag.
    """
    supported = []
    for pattern, action in INTERESTING_PATTERNS:
        try:
            if control.GetPattern(_PATTERN_IDS[pattern]) is not None:
                supported.append(action)
        except Exception:
            # An unsupported pattern raises COMError, which is a normal
            # answer of "no", not a failure of the read.
            continue
    return supported


def _read_value(control, patterns: list[str]) -> str:
    if "set_value" not in patterns:
        return ""
    try:
        return (control.GetValuePattern().Value or "")[:400]
    except Exception:
        return ""


def live_value(element: "Element") -> "str | None":
    """Re-read an element's value from the live control, now.

    `Element.value` is a snapshot taken during the walk, so comparing a write
    against it compares the write to what was true beforehand — which will
    agree with itself whether or not anything happened. Verification has to ask
    the control, not the record of the control.

    None means "could not be read", which is different from "" meaning "read,
    and empty". A verifier must not treat the first as evidence of anything.
    """
    if "set_value" not in element.patterns or element.control is None:
        return None
    # Not redundant with the `_ensure_uia` in `read`. The verifier runs after an
    # action, and an action can be dispatched on a different pool thread from
    # the read that produced the element — on which COM would not be up. The
    # `except` below would then swallow that as None, and None here means
    # "could not be read", so a write would come back UNVERIFIED with nothing
    # to point at. A false unverified is quieter than a false success and still
    # wrong.
    _ensure_uia()
    try:
        return element.control.GetValuePattern().Value or ""
    except Exception:
        return None


_TOGGLE_STATES = {0: "unchecked", 1: "checked", 2: "mixed"}
_EXPAND_STATES = {0: "collapsed", 1: "expanded", 2: "partly expanded"}


def _read_state(control, patterns: list[str]) -> str:
    """The one-word state of a toggle, selectable or expandable control.

    Asked only of elements that support those patterns, so an ordinary button
    pays nothing. A control that won't answer simply has no state shown —
    never an invented one.
    """
    try:
        if "toggle" in patterns:
            return _TOGGLE_STATES.get(int(control.GetTogglePattern().ToggleState), "")
        if "select" in patterns and bool(control.GetSelectionItemPattern().IsSelected):
            return "selected"
        if "expand" in patterns:
            return _EXPAND_STATES.get(int(control.GetExpandCollapsePattern().ExpandCollapseState), "")
    except Exception:
        return ""
    return ""


def live_toggle(element: "Element") -> "str | None":
    """The live ToggleState, as a string, or None if it cannot be read."""
    _ensure_uia()          # same reason as `live_value` — see the note there
    if "toggle" not in element.patterns or element.control is None:
        return None
    try:
        return str(element.control.GetTogglePattern().ToggleState)
    except Exception:
        return None


# ── Cached reads ────────────────────────────────────────────────────────────
#
# The walk above asks the provider one question at a time, and every question
# is a cross-process call into the application being read. Per element that is
# five property reads plus one call per pattern tried — around a dozen — so a
# 221-element window costs roughly 2,600 round-trips, and the cost is paid in
# the target application's UI thread, which is why a busy app makes a read
# slow rather than the other way round.
#
# UIA has a first-class answer: a cache request names everything wanted up
# front, and `BuildUpdatedCache` fetches the whole subtree in ONE call. The
# properties then read out of local memory.
#
# The elements come back in AutomationElementMode_Full, which matters: mode
# None is cheaper still and hands back inert elements that cannot be operated,
# which would make every read a read-only read. The saving here is in the
# number of round-trips, not in giving up the ability to act.

VALUE_VALUE_PROPERTY = 30045          # UIA_ValueValuePropertyId
IS_OFFSCREEN_PROPERTY = 30022         # UIA_IsOffscreenPropertyId
TREE_SCOPE_ELEMENT = 1                # TreeScope_Element
TREE_SCOPE_CHILDREN = 2               # TreeScope_Children
TREE_SCOPE_DESCENDANTS = 4            # TreeScope_Descendants
TREE_SCOPE_SUBTREE = 7                # all three
CONTROL_TYPE_PROPERTY = 30003         # UIA_ControlTypePropertyId

_CACHED_PROPERTIES = (
    auto.PropertyId.NameProperty,
    auto.PropertyId.ControlTypeProperty,
    auto.PropertyId.BoundingRectangleProperty,
    auto.PropertyId.IsEnabledProperty,
    auto.PropertyId.NativeWindowHandleProperty,
    VALUE_VALUE_PROPERTY,
    IS_OFFSCREEN_PROPERTY,
)

# The pattern ids behind INTERESTING_PATTERNS, in the same order, so a cached
# node answers "what can this do" from memory instead of a call per pattern.
_PATTERN_IDS = {
    "Invoke": auto.PatternId.InvokePattern,
    "Toggle": auto.PatternId.TogglePattern,
    "Value": auto.PatternId.ValuePattern,
    "ExpandCollapse": auto.PatternId.ExpandCollapsePattern,
    "SelectionItem": auto.PatternId.SelectionItemPattern,
    "Text": auto.PatternId.TextPattern,
}

# How `actions.py` asks for a pattern. Kept as a mapping rather than written
# out as seven methods because the list must stay in step with
# INTERESTING_PATTERNS, and two lists that must agree should be one list.
_PATTERN_METHODS = {f"Get{name}Pattern": pattern_id
                    for name, pattern_id in _PATTERN_IDS.items()}


class _Cached:
    """One node of a cached walk, wearing the interface the walk already uses.

    The point of the adapter is that `visit` does not change. Every filtering
    rule — noise types, depth, element cap, the browser retry — keeps working
    on exactly the same code path, so switching a read to the cache cannot
    quietly change WHICH elements come back, only how fast they arrive. A
    faster read that returns a different tree would not be an optimisation.

    Reads are cached; ACTIONS are live. `GetInvokePattern` and friends fetch
    the current pattern, because operating a control through a snapshot taken
    some milliseconds ago is the sort of shortcut that works until a button
    moves. Verification is live for the same reason — see `live_value`.
    """
    __slots__ = ("_element", "_request", "_client")

    def __init__(self, element, request, client) -> None:
        self._element = element
        self._request = request
        self._client = client

    # ── Cached property reads ───────────────────────────────────────────
    @property
    def ControlTypeName(self) -> str:
        return auto.ControlTypeNames.get(self._element.CachedControlType, "")

    @property
    def Name(self) -> str:
        return self._element.CachedName or ""

    @property
    def BoundingRectangle(self):
        return self._element.CachedBoundingRectangle

    @property
    def IsEnabled(self) -> bool:
        return bool(self._element.CachedIsEnabled)

    @property
    def NativeWindowHandle(self) -> int:
        return self._element.CachedNativeWindowHandle or 0

    @property
    def IsOffscreen(self) -> bool:
        return bool(self._element.GetCachedPropertyValue(IS_OFFSCREEN_PROPERTY))

    def GetChildren(self) -> list:
        """This node's children, with every property and pattern already in
        hand, in ONE call.

        Per level rather than per subtree, and that is the whole design.
        `BuildUpdatedCache` with TreeScope_Subtree fetches everything beneath
        the window whatever depth limit the caller intends to apply — measured
        on the Claude window, that made a read of thirty elements take 139 ms
        against 43 ms uncached, because an Electron window's raw subtree runs
        to thousands of nodes and all of them were being cached to surface
        thirty.

        Asking level by level keeps the caps meaningful: nothing is fetched
        below the depth the walk actually descends to, and the round-trip
        count still drops from about a dozen per element to one per node.
        """
        try:
            found = self._element.FindAllBuildCache(
                TREE_SCOPE_CHILDREN, self._client.RawViewCondition,
                self._request)
            count = found.Length
        except (ValueError, AttributeError, COMError):
            # A leaf hands back a NULL array and comtypes raises on touching
            # it. That is the ordinary end of a branch, not an error.
            return []
        return [_Cached(found.GetElement(i), self._request, self._client)
                for i in range(count)]

    def whole(self) -> "_Cached":
        """This node with everything under it in hand, in one call. For a web page known to be of a modest size (`_sizes`): level by level
        is one call for each of its elements, 0.35 s for an ordinary page, and one call is quicker by far. Not for what may hold
        thousands, as GetChildren says."""
        request = self._request.Clone()
        request.TreeScope = TREE_SCOPE_SUBTREE
        return _Fetched(self._element.BuildUpdatedCache(request), self._request, self._client)

    def cached_patterns(self) -> list[str]:
        """What this element can do, answered from the cache.

        Same question as `_pattern_names` asks — does an object come back —
        which matters, because several WinUI controls advertise a pattern and
        then hand back nothing. Asking for the object rather than the
        availability flag is what makes the two paths agree.
        """
        supported = []
        for pattern, action in INTERESTING_PATTERNS:
            try:
                if self._element.GetCachedPattern(_PATTERN_IDS[pattern]):
                    supported.append(action)
            except (ValueError, COMError, KeyError):
                continue
        return supported

    def cached_value(self) -> str:
        try:
            value = self._element.GetCachedPropertyValue(VALUE_VALUE_PROPERTY)
        except (ValueError, COMError):
            return ""
        return (value or "")[:400] if isinstance(value, str) else ""

    # ── Live patterns, for acting and for verifying ─────────────────────
    def __getattr__(self, name: str):
        pattern_id = _PATTERN_METHODS.get(name)
        if pattern_id is None:
            raise AttributeError(name)

        def getter():
            raw = self._element.GetCurrentPattern(pattern_id)
            return auto.CreatePattern(pattern_id, raw) if raw else None

        return getter


class _Fetched(_Cached):
    """A node whose children came with it."""
    __slots__ = ()

    def GetChildren(self) -> list:
        try:
            found = self._element.GetCachedChildren()
            count = found.Length
        except (ValueError, AttributeError, COMError):
            return []                                       # a leaf: see _Cached.GetChildren
        return [_Fetched(found.GetElement(i), self._request, self._client) for i in range(count)]


# How many elements a window had when it was last read to its end. What is missing has not been read, or was too big to be.
_sizes: "dict[int, int]" = {}


def _page_so_far(hwnd: int) -> "int | None":
    """How many named things there are in the page a window shows, counted up to NAMED_ENOUGH. None when it has no page yet.

    The page that is on screen: an Edge has a hidden one of its own, and other tabs keep theirs. Every one of a minimised window is hidden."""
    try:
        client = _uia_client()
        which = client.CreatePropertyCondition(CONTROL_TYPE_PROPERTY, auto.ControlType.DocumentControl)
        if not win32gui.IsIconic(hwnd):
            which = client.CreateAndCondition(which, client.CreatePropertyCondition(IS_OFFSCREEN_PROPERTY, False))
        level, named, seen = [client.ElementFromHandle(hwnd).FindFirst(TREE_SCOPE_DESCENDANTS, which)], 0, 0
        if not level[0]:
            return None
        every = client.CreateTrueCondition()
        while level and seen < 80:                          # not the whole of it: that takes half a second for a long article
            under = []
            for node in level:
                found = node.FindAll(TREE_SCOPE_CHILDREN, every)
                for k in range(found.Length if found else 0):
                    child = found.GetElement(k)
                    seen += 1
                    named += bool((child.CurrentName or "").strip())
                    if named >= NAMED_ENOUGH:
                        return named
                    if seen >= 80:
                        return named
                    under.append(child)
            level = under
        return named
    except Exception:                                       # noqa: BLE001 — a page can go while it is looked at
        return None


def _wait_for_page(hwnd: int) -> None:
    """Ask a Chromium window for its page and wait until that is there. It builds it when it is first asked, after its toolbar.

    An Edge had a short page 0.1 s after the question and a Wikipedia article after 0.4, with no sign of a page until then (2027-01-01). What
    was waited for was something in the first page of the whole window, read again and again: two seconds for a short page, since the first
    one is Edge's own, and no wait at all when there was none yet, so a long article was missing from the first read."""
    began = since = time.monotonic()
    last = None
    while True:
        so_far = _page_so_far(hwnd)
        now = time.monotonic()
        if so_far != last:
            last, since = so_far, now
        if so_far is not None and (so_far >= NAMED_ENOUGH or now - since >= PAGE_QUIET_S):
            return                                          # or it is a blank tab, or a page of three words
        if now - began >= BROWSER_ACTIVATION_S:
            return
        time.sleep(PAGE_LOOK_S)


def _cached_root(hwnd: int) -> "_Cached | None":
    """The window, ready to be walked one cached level at a time."""
    try:
        client = _uia_client()
        request = client.CreateCacheRequest()
        request.AutomationElementMode = 1          # Full: still operable
        # ELEMENT, not CHILDREN, and the difference is not obvious: the
        # request's TreeScope says what to cache RELATIVE TO each element the
        # search returns. Children would cache the children of every match and
        # not the matches themselves, so every property read came back
        # "The parameter is incorrect" — the element was found, and nothing
        # about it had been fetched. The SEARCH scope is the separate argument
        # to FindAllBuildCache.
        request.TreeScope = TREE_SCOPE_ELEMENT
        # RawView, matching what the uncached walk sees. `uiautomation`
        # hard-codes `RawViewWalker` in its automation client (the
        # ControlViewWalker line is commented out in the library), so a cache
        # request built on ControlViewCondition returns a DIFFERENT tree -
        # measured on a browser window, 89 elements against 221, missing real
        # controls including the title bar's Restore button. Faster and
        # different is not an optimisation.
        request.TreeFilter = client.RawViewCondition
        for prop in _CACHED_PROPERTIES:
            request.AddProperty(prop)
        for pattern_id in _PATTERN_IDS.values():
            request.AddPattern(pattern_id)
        return _Cached(client.ElementFromHandle(hwnd), request, client)
    except Exception:
        # Any failure here is a performance disappointment, never a broken
        # read: the caller falls back to the uncached walk, which is the path
        # that has always worked.
        return None


def _uia_client():
    from uiautomation import uiautomation as _internal
    return _internal._AutomationClient.instance().IUIAutomation


def read(target: targets.Target, *, max_depth: "int | None" = None,
         max_elements: "int | None" = None, cached: bool = True) -> Snapshot:
    """Walk one window's tree eagerly and return it flattened.

    Works on a window that is unfocused, occluded, or minimized — the tree is
    a structural query, not a rendering one, which is exactly why it is the
    reliable half of this subsystem.
    """
    _ensure_uia()
    if max_depth is None:
        max_depth = BROWSER_MAX_DEPTH if target.is_chromium else MAX_DEPTH
    if max_elements is None:
        max_elements = BROWSER_MAX_ELEMENTS if target.is_chromium else MAX_ELEMENTS

    root = _cached_root(target.hwnd) if cached else None
    if root is None:
        root = auto.ControlFromHandle(target.hwnd)
    if root is None:
        raise LookupError(
            f"{target.label()} exposes no accessibility information at all. "
            "Some games and custom-drawn applications implement no UI "
            "Automation provider; there is nothing to read and no way to "
            "operate them by element. A screenshot is the only view of this "
            "window.")

    elements: list[Element] = []
    truncated = False
    # A browser keeps every tab's Document in the tree, offscreen when the tab
    # is inactive. Walked in full they spend the element budget before the
    # active page (the last one, on a window with 17 tabs) is reached — measured
    # on Nimbus 2026-11-21: 800 elements, ten background pages, no Gmail form.
    # So they are pruned during the walk, and the walk is repeated unpruned if
    # that left no page at all (a minimised window reports every page offscreen).
    prune_hidden = _is_browser_target(target)
    pruned = 0
    at_once = target.is_chromium and 0 < _sizes.get(target.hwnd, 0) < max_elements

    def walk() -> None:
        nonlocal elements, truncated, pruned
        elements, truncated, pruned = [], False, 0
        visit(root, 0)

    def visit(control, depth: int) -> None:
        nonlocal truncated, pruned
        if depth > max_depth or truncated:
            return
        try:
            children = control.GetChildren()
        except Exception:
            # A control can be destroyed mid-walk — a menu closing, a page
            # navigating. Losing that subtree is correct; failing the whole
            # read because one node went away is not.
            return
        for child in children:
            if len(elements) >= max_elements:
                truncated = True
                return
            try:
                role = child.ControlTypeName.replace("Control", "")
                if role + "Control" in NOISE_TYPES:
                    continue
                if prune_hidden and role == "Document" and _is_offscreen(child):
                    pruned += 1
                    continue
                if isinstance(child, _Cached):
                    patterns = child.cached_patterns()
                    value = child.cached_value() if "set_value" in patterns else ""
                else:
                    patterns = _pattern_names(child)
                    value = _read_value(child, patterns)
                rect = child.BoundingRectangle
                state = _read_state(child, patterns)
                element = Element(
                    ref=f"e{len(elements) + 1}",
                    role=role,
                    name=(child.Name or "")[:200],
                    value=value,
                    patterns=patterns,
                    bounds=(rect.left, rect.top, rect.right, rect.bottom),
                    enabled=bool(child.IsEnabled),
                    depth=depth,
                    hwnd=child.NativeWindowHandle or 0,
                    control=child,
                    state=state,
                    offscreen=_is_offscreen(child),
                )
            except Exception:
                continue
            elements.append(element)
            if at_once and role == "Document" and type(child) is _Cached:
                try:
                    child = child.whole()
                except Exception:                           # noqa: BLE001 — then level by level, as ever
                    pass
            visit(child, depth + 1)

    # Chromium ships an accessibility STUB until a client asks for the real
    # thing, and then builds it asynchronously in the renderer. Measured on a
    # browser showing a YouTube page: the first read returned 7 elements and
    # nothing operable, which `blind` correctly reported and which was
    # nonetheless wrong about the window — the page was full of links.
    #
    # Waited for ONCE per window, not once per read: a blank tab or a
    # background window never stops looking like a stub, and paid for it at
    # every read (1,216 ms per read of a seven-element Opera window, forever).
    # Once is also the correct number on the merits: accessibility STAYS on
    # once switched on, and a page that loads content later is read normally
    # on the next pass.
    if target.is_chromium and _claim_activation(target.hwnd):
        _wait_for_page(target.hwnd)

    walk()
    if pruned and not any(e.role == "Document" for e in elements):
        prune_hidden = False
        walk()

    if truncated:
        _sizes.pop(target.hwnd, None)
    else:
        if len(_sizes) > 200:
            _sizes.clear()
        _sizes[target.hwnd] = len(elements)
    elements = _scope_browser(target, elements)
    return Snapshot(handle=target.handle, title=target.title,
                    elements=elements, truncated=truncated)


def _is_browser_target(target: targets.Target) -> bool:
    from . import browser_tabs
    return browser_tabs.is_browser(target)


def _is_offscreen(control) -> bool:
    try:
        return bool(control.IsOffscreen)
    except Exception:
        return False


def _scope_browser(target: targets.Target, elements: "list[Element]", *,
                   native_hint: bool = False, missed: "list | None" = None) -> "list[Element]":
    from . import browser_tabs   # imported late: browser_tabs imports session, which imports this
    hint = browser_tabs.native_active_document(target) if native_hint else None
    return browser_tabs.scope_to_active_document(target, elements, hint=hint, missed=missed)


def _stub_document(elements: "list[Element]") -> bool:
    """A page whose document exists but whose content hasn't been built yet.

    An Electron app's own chrome (buttons, tabs) is actionable from the first
    read, so "nothing actionable" never fires for it — the stub is inside the
    document: a handful of nameless groups where the content should be.
    """
    doc = next((i for i, e in enumerate(elements) if e.role == "Document"), None)
    if doc is None:
        return False
    depth = elements[doc].depth
    inside = []
    for e in elements[doc + 1:]:
        if e.depth <= depth:
            break
        inside.append(e)
    named = [e for e in inside if (e.name or "").strip()]
    return len(named) < 8


@dataclass
class Change:
    """One difference between two reads of the same window."""
    kind: str                      # "added" | "gone" | "changed"
    element: "Element | None"      # the element as it is NOW; None when gone
    was: dict = field(default_factory=dict)
    label: str = ""                # how to name it when there is no element

    def describe(self, generation: "int | None" = None) -> str:
        if self.kind == "gone":
            return f"  GONE    {self.label}"
        assert self.element is not None
        head = f"[{self.element.qualified(generation)}] {self.element.role}"
        name = self.element.name or self.element.value or "(unlabelled)"
        if self.kind == "added":
            can = (" can=" + ",".join(self.element.patterns)
                   if self.element.patterns else "")
            state = f" {self.element.state.upper()}" if self.element.state else ""
            return f"  ADDED   {head} {name!r}{state}{can}"
        parts = []
        for attribute, now in (("value", self.element.value),
                               ("name", self.element.name),
                               ("enabled", self.element.enabled),
                               ("state", self.element.state)):
            if attribute in self.was:
                parts.append(f"{attribute} {self.was[attribute]!r} -> {now!r}")
        return f"  CHANGED {head} {name!r}: " + "; ".join(parts)


def _identity(element: "Element") -> tuple:
    """What makes an element the same element across two reads.

    Deliberately NOT the ref, which is a position in a walk, and not the
    value, which is the thing most likely to be what changed. Role, name and
    ordinal is the same identity `selector_for` uses, so an element that
    survives a re-read is recognised by the diff and by a replayed workflow in
    the same terms.
    """
    return (element.role, element.name, element.depth)


def diff(before: "Snapshot | None", after: "Snapshot") -> "list[Change]":
    """What changed between two reads, and nothing else.

    A window's tree is mostly furniture. Re-reading Notepad after typing one
    word sends back every menu item, every toolbar button and the document, to
    say that one value moved — and the model then has to find the difference
    itself, in a context window that just grew by the size of the whole tree.
    On the second read of a real Explorer window that is around two thousand
    characters to communicate one fact.

    So the interesting output is the delta. It is also more USEFUL than the
    tree: "the display now reads 391" is the answer to what the model was
    doing, whereas the full tree is the haystack the answer is in. This is the
    single cheapest thing available for small local models, which spend most
    of their attention budget re-reading things they already knew.
    """
    if before is None:
        return []
    old = {}
    for element in before.elements:
        old.setdefault(_identity(element), []).append(element)
    seen: dict[tuple, int] = {}
    changes: list[Change] = []
    matched: set[int] = set()

    for element in after.elements:
        key = _identity(element)
        index = seen.get(key, 0)
        seen[key] = index + 1
        candidates = old.get(key) or []
        if index >= len(candidates):
            changes.append(Change("added", element))
            continue
        previous = candidates[index]
        matched.add(id(previous))
        was = {}
        if previous.value != element.value:
            was["value"] = previous.value
        if previous.enabled != element.enabled:
            was["enabled"] = previous.enabled
        if previous.state != element.state:
            was["state"] = previous.state
        if was:
            changes.append(Change("changed", element, was))

    for element in before.elements:
        if id(element) not in matched:
            name = element.name or element.value or "(unlabelled)"
            changes.append(Change("gone", None,
                                  label=f"{element.role} {name!r}"))
    return changes


def render_diff(changes: "list[Change]", *, generation: "int | None" = None,
                against: "int | None" = None) -> str:
    """The delta as the model reads it."""
    if not changes:
        return (f"Nothing changed since read {against}."
                if against else "Nothing changed.")
    header = (f"Changes since read {against}:" if against else "Changes:")
    return "\n".join([header] + [c.describe(generation) for c in changes])


def parse_ref(text: str) -> "tuple[str, int | None]":
    """Split `e12@481` into its ref and the read it was taken from.

    Tolerant on purpose. A model that has only ever seen `e12` in an older
    conversation, or that drops the suffix while copying, is not making an
    error worth refusing — it is making a claim with less information in it,
    and the right response is to resolve it against the current read and say
    so. What must never happen is the reverse: a stamped ref silently treated
    as unstamped, because that discards the only evidence that it is stale.
    """
    raw = (text or "").strip()
    ref, _, stamp = raw.partition("@")
    ref = ref.strip().lstrip("[").rstrip("]")
    if not stamp:
        return ref, None
    try:
        return ref, int(stamp.strip().rstrip("]"))
    except ValueError:
        # `e12@banana` is a malformed stamp, not a missing one. Dropping it
        # would promote a nonsense ref to an unstamped one and act on it.
        raise ValueError(
            f"{raw!r} is not an element ref. Refs look like 'e12@481' — the "
            "number after @ is the read they came from.")


def selector_for(snapshot: Snapshot, element: Element) -> dict:
    """A way of naming an element that survives the window being re-read.

    Refs cannot do this. `e12` means "the twelfth node of that particular
    walk", so it is meaningless the moment a dialog opens or a list scrolls —
    which is exactly the situation a recorded workflow is replayed into.

    Role plus name plus ordinal is what a person would use: "the second
    button called Save". The ordinal matters more than it looks like it
    should — toolbars routinely carry several identically named controls, and
    without it a replay picks whichever happens to be walked first.
    """
    same = [e for e in snapshot.elements
            if e.role == element.role and e.name == element.name]
    return {
        "role": element.role,
        "name": element.name,
        "ordinal": same.index(element) if element in same else 0,
        # Kept for the message shown when resolution fails, never for matching:
        # a ref that no longer means anything is still a useful thing to say.
        "recorded_ref": element.ref,
    }


def resolve_selector(snapshot: Snapshot, selector: dict) -> "Element | None":
    """Find the element a selector names in a fresh read, or nothing."""
    matches = [e for e in snapshot.elements
               if e.role == selector.get("role") and e.name == selector.get("name")]
    if not matches:
        return None
    ordinal = selector.get("ordinal") or 0
    # Falling back to the first match when the ordinal is out of range is
    # deliberate: a toolbar that lost one of three identical buttons should
    # still replay against the ones that remain, rather than failing outright.
    return matches[ordinal] if ordinal < len(matches) else matches[0]


# Roles that expose ValuePattern and are emphatically not somewhere a person
# asked to type. Measured in Paint: the largest value-accepting element in the
# window is the Opacity slider, so ranking purely by capability and size picked
# it, and a type_into with no ref would have moved a tool setting while
# reporting that it had typed.
NOT_TEXT_ROLES = frozenset({"Slider", "ScrollBar", "ProgressBar", "Spinner"})

# Roles that ARE a text surface, and the only ones this returns. Anything else
# that merely accepts a value was tried as a fallback and dropped: with sliders
# excluded, Paint's next-largest value-accepting element is a ComboBox named
# "Zoom", which is no more a place to type HELLO than the slider was. A window
# with no text surface should say so.
TEXT_ROLES = ("Document", "Edit")


def find_text_target(snapshot: Snapshot) -> "Element | None":
    """The element text should be typed into, if the window has an obvious one.

    Capability first: anything that accepts a value is a candidate, whatever its
    control type. Selecting by control type alone is what fails on Notepad,
    whose editor is a `DocumentControl`.

    Capability alone is not enough, though, and the failure it produces is the
    bad kind — silent and wrong rather than loud and wrong. Sliders and
    scrollbars expose ValuePattern too, so "largest element accepting a value"
    selected Paint's Opacity slider; the only genuinely text-shaped controls in
    that window are two `Edit` controls named "Zoom" that report zero area and
    lose a size contest to it. The corrected order is: discard what cannot be a
    text surface, discard what has no area on screen, prefer text-shaped roles,
    and only then take the largest.

    Returning None is a perfectly good answer. A window with no text surface
    — Paint is one — should say so, because the caller's refusal names the
    route that does work (read the window, pass a ref) and a wrong guess does
    not.
    """
    def area(element: Element) -> int:
        left, top, right, bottom = element.bounds
        return max(0, right - left) * max(0, bottom - top)

    candidates = [e for e in snapshot.elements
                  if "set_value" in e.patterns
                  and e.enabled
                  and e.role not in NOT_TEXT_ROLES
                  and area(e) > 0]
    if not candidates:
        return None

    text_shaped = [e for e in candidates if e.role in TEXT_ROLES]
    return max(text_shaped, key=area) if text_shaped else None
