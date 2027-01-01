"""What a browser window is showing: the active tab, the tab strip, and
whether a keystroke changed either.

Measured on 2026-11-21 against Nimbus (firefox.exe) and Arc: "reopen the last
closed tab" sent ctrl+shift+t, reported NOT VERIFIED with nothing to check it
against, and the model then spent six reads hunting for tabs. The answer to
"what is the active tab" was already in the window title. So the title and the
UIA tab strip are read here, once, in a form both reads and verifiers share.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

from . import session as sessions
from . import targets

MAX_TABS = 40
# A key press needs a moment to show up in the title or tab strip.
SETTLE_TRIES = 6
SETTLE_STEP_S = 0.15

_sleep = time.sleep

_BROWSER_NAMES = (
    "Mozilla Firefox", "Firefox", "Nimbus", "Google Chrome", "Chromium", "Chrome",
    "Microsoft Edge", "Microsoft​ Edge", "Edge", "Arc", "Brave", "Opera",
    "Vivaldi", "Zen Browser", "Zen",
)
_SEPARATORS = r"\s+[-–—]\s+"
_SUFFIX = re.compile(
    r"(?:" + _SEPARATORS + r"[^-–—]*?)?" + _SEPARATORS
    + r"(?:" + "|".join(re.escape(n) for n in _BROWSER_NAMES) + r")\s*$", re.I)
_EDGE_MORE = re.compile(r"\s+and \d+ more pages?(?:\s+[-–—]\s+[^-–—]+)?\s*$", re.I)


def is_browser(target: targets.Target) -> bool:
    return target.is_browser or target.window_class == "Chrome_WidgetWin_1" and \
        target.process.lower() in targets.BROWSER_PROCESSES


def active_title(title: str) -> str:
    """The window title without the browser's own name — the active tab's title."""
    text = (title or "").strip()
    text = _SUFFIX.sub("", text).strip()
    text = _EDGE_MORE.sub("", text).strip()
    # Arc titles its window "Arc" whatever page is showing. Returning that as
    # the tab title made the model answer "the active tab is titled Arc"
    # (measured 2026-11-21, CUA-007). Unknown is the honest answer.
    if text.lower() in _BROWSER_NAMES:
        return ""
    return text


_BROWSER_NAMES = {"arc", "firefox", "mozilla firefox", "nimbus", "primnox's nimbus",
                  "google chrome", "chrome", "microsoft edge", "edge", "brave",
                  "opera", "vivaldi", "zen", "new tab"}


# Edge and Chrome put what a tab costs in the tab's own name ("Inbox - Memory usage - 26.0 MB"), and it is another
# number every few seconds: a key press that did nothing would read as one that changed tabs.
_MEMORY = re.compile(_SEPARATORS + r"(?:high )?memory usage" + _SEPARATORS + r"[\d.,]+\s*[KMGT]?B\b", re.I)


def _role_key(role: str) -> str:
    return re.sub(r"[\s_-]+", "", (role or "").lower()).replace("control", "")


def _tabs(elements) -> "list[tuple[object, str, bool]]":
    out = []
    for element in elements:
        if _role_key(element.role) != "tabitem":
            continue
        name = _MEMORY.sub("", (element.name or "").strip()).strip()
        if name:
            out.append((element, name, "selected" in (element.state or "").lower()))
    return out


def tabs_from(elements) -> "list[tuple[str, bool]]":
    """(name, is_active) for every TabItem, in tree order."""
    return [(name, on) for _, name, on in _tabs(elements)]


def header(target: targets.Target, elements, title: "str | None" = None, generation: "int | None" = None) -> str:
    """The text that opens a browser window read. Empty for other windows.

    Each tab with the ref that click_element takes: the rows below it are shortened to fit, and the tab strip is among
    the first to go (2026-12-30, Edge on Windows: the tab to go to was named here and nowhere in the read).
    """
    if not is_browser(target):
        return ""
    found = _tabs(elements)
    tabs = [(name, on) for _, name, on in found]
    current = active_title(title if title is not None else target.title)
    if not current:
        current = next((name for name, on in tabs if on), "")
    lines = [f"Active tab: {current or '(unknown: not in the window title or the tab list; look for the page heading or address bar below)'}"]
    if tabs:
        shown = [f"{i}. {name[:80]} [{element.qualified(generation)}]{' [active]' if on else ''}"
                 for i, (element, name, on) in enumerate(found[:MAX_TABS], 1)]
        more = f" (+{len(tabs) - MAX_TABS} more)" if len(tabs) > MAX_TABS else ""
        lines.append(f"Tabs ({len(tabs)}): " + " ".join(shown) + more)
    return "\n".join(lines)


@dataclass(frozen=True)
class Observed:
    title: str
    tab_count: "int | None" = None
    active: "str | None" = None


def _live_title(target: targets.Target) -> str:
    try:
        import win32gui
        return win32gui.GetWindowText(target.hwnd) or target.title
    except Exception:
        return target.title


def _live_tabs(target: targets.Target) -> "list[tuple[str, bool]] | None":
    try:
        from . import tree
        return tabs_from(tree.read(target, cached=False).elements)
    except Exception:
        return None


def observe(target: targets.Target) -> Observed:
    """The window's title now and, for a browser, its tab strip now."""
    title = _live_title(target)
    if not is_browser(target):
        return Observed(title)
    tabs = _live_tabs(target)
    if not tabs:
        return Observed(title)
    return Observed(title, len(tabs), next((n for n, on in tabs if on), None))


def _short(text: str, limit: int = 70) -> str:
    return text if len(text) <= limit else text[:limit] + "…"


def describe_change(before: Observed, after: Observed) -> "str | None":
    parts = []
    if before.title != after.title:
        parts.append(f"window title changed from {_short(before.title)!r} to {_short(after.title)!r}")
    if (before.tab_count is not None and after.tab_count is not None
            and before.tab_count != after.tab_count):
        parts.append(f"tabs: {before.tab_count} -> {after.tab_count}")
    elif (before.active is not None and after.active is not None
            and before.active != after.active and before.title == after.title):
        parts.append(f"active tab changed from {_short(before.active)!r} to {_short(after.active)!r}")
    return "; ".join(parts) or None


def key_verifier(target: targets.Target, before: Observed, *, take_focus: bool,
                 observer=None, tries: int = SETTLE_TRIES):
    """A verifier for press_keys: did the window's title or tabs change?

    Changed is evidence the keys did something (confirmed at moderate
    confidence: the change could in principle have another cause). Unchanged
    is NOT a failure and never a success — it is unconfirmed, and says why.

    `tries` is how many looks it gets. Few for a caller that reads the whole window after, where waiting here first is waiting twice.
    """
    look = observer or observe

    def check() -> sessions.Verification:
        outcome = _decide()
        check.last = outcome
        return outcome

    check.last = None

    def _decide() -> sessions.Verification:
        after = before
        for _ in range(tries):
            after = look(target)
            if describe_change(before, after):
                break
            _sleep(SETTLE_STEP_S)
        change = describe_change(before, after)
        if change:
            return sessions.Verification(
                "confirmed", 0.7, [{"kind": "window_change", "source": "title_and_tabs"}], change)
        if take_focus:
            return sessions.Verification.unavailable(
                "nothing changed in the window title or tab list; the keys were sent with the window "
                "in front, so the application received them, but whatever they did is not visible "
                "there. Read the window to look for the effect")
        return sessions.Verification.unavailable(
            "nothing changed: this application likely ignores background keystrokes; "
            "call press_keys again with take_focus=true")
    return check


def _intersects(bounds, window) -> bool:
    left, top, right, bottom = bounds
    wl, wt, wr, wb = window
    return right > left and bottom > top and left < wr and right > wl and top < wb and bottom > wt


def native_active_document(target: targets.Target) -> "tuple[str, int] | None":
    """(name, occurrence) of the page UI Automation reports on screen.

    For the Cua route, whose rows carry no offscreen flag. `occurrence` counts
    same-named top-level pages in tree order ("the 7th 'Example Domain'"), the
    only identity two readers of one tree can share. Cheap (~0.2 s: the walk
    stops at the pages). None when it can't be told.
    """
    try:
        import uiautomation as auto
        root = auto.ControlFromHandle(target.hwnd)
        if root is None:
            return None
        seen: dict[str, int] = {}
        live: list[tuple[str, int]] = []

        def walk(control, depth: int) -> None:
            for child in control.GetChildren():
                if child.ControlTypeName == "DocumentControl":
                    name = child.Name or ""
                    n = seen.get(name, 0)
                    seen[name] = n + 1
                    if not child.IsOffscreen:
                        live.append((name, n))
                elif depth < 6:
                    walk(child, depth + 1)

        walk(root, 0)
        return live[0] if len(live) == 1 else None
    except Exception:
        return None


def scope_to_active_document(target: targets.Target, elements: list, *,
                             hint: "tuple[str, int] | None" = None,
                             missed: "list | None" = None) -> list:
    """Keep the browser chrome and only the ACTIVE tab's page.

    A browser's tree holds a Document per tab. Firefox/Nimbus leaves the
    inactive ones in it, so a read with Gmail's compose tab in front returned
    another tab's dashboard and none of To/Subject/Send (CUA-013, 2026-11-21).

    The active Document is the one that is on screen: not offscreen, with a
    rectangle inside the window. If several qualify, the one named like the
    window title's tab breaks the tie. When that cannot be decided the read
    is returned unchanged — keeping too much is recoverable, dropping the
    page is not.
    """
    try:
        if not is_browser(target):
            return elements
        # Top-level documents only: an iframe's Document belongs to its page.
        docs: list[tuple[int, int]] = []        # (start, end) of each page subtree
        i = 0
        while i < len(elements):
            e = elements[i]
            if e.role == "Document":
                end = i + 1
                while end < len(elements) and elements[end].depth > e.depth:
                    end += 1
                docs.append((i, end))
                i = end
            else:
                i += 1
        if len(docs) < 2:
            return elements

        window = target.bounds
        visible = [d for d in docs
                   if not getattr(elements[d[0]], "offscreen", False)
                   and _intersects(elements[d[0]].bounds, window)]
        keep = None
        if hint is not None:
            name, occurrence = hint
            same = [d for d in docs if (elements[d[0]].name or "") == name]
            if occurrence < len(same):
                keep = same[occurrence]
            else:
                # The page is past what was read; scoping would drop the
                # window's real content, so the read stays as it is.
                if missed is not None:
                    missed.append(True)
                return elements
        elif len(visible) == 1:
            keep = visible[0]
        else:
            pool = visible or docs
            title = active_title(target.title).strip().lower()
            if title:
                named = [d for d in pool
                         if (elements[d[0]].name or "").strip().lower() == title]
                if len(named) == 1:
                    keep = named[0]
        if keep is None:
            return elements

        drop = set()
        for start, end in docs:
            if (start, end) != keep:
                drop.update(range(start, end))
        return [e for n, e in enumerate(elements) if n not in drop]
    except Exception:
        return elements


# ── Page text without the browser's debug protocol ───────────────────────────
#
# read_page needs --remote-debugging-port, which Nimbus and Arc are not started
# with, so on every real browser task the model fell back to dozens of
# read_window searches: "find heading" found 0, "count 'domain' with find in
# page" could not see Firefox's match counter, and scenario after scenario
# ended on the 4-reads-in-a-row guard (2026-11-21, CUA-007/009/011/012). The
# active tab's Document exposes its whole text through UIA TextPattern (88k
# characters of the Windows 11 article in one call) and its headings as
# elements whose localized type is "heading" (34, in order, in ~5 s).

MAX_PAGE_CHARS = 400_000
MAX_HEADINGS = 300


@dataclass(frozen=True)
class PageText:
    title: str
    headings: "list[str]"
    text: str


def page_text(target: targets.Target) -> "PageText | None":
    """The active tab's page as text plus its headings outline, or None when
    the window has no readable active document."""
    try:
        import uiautomation as auto
    except ImportError:
        return None
    try:
        window = auto.ControlFromHandle(target.hwnd)
    except Exception:
        return None
    if window is None:
        return None

    documents = []

    def find_docs(control, depth=0):
        if depth > 14:
            return
        for child in control.GetChildren():
            if child.ControlTypeName == "DocumentControl":
                documents.append(child)
            else:
                find_docs(child, depth + 1)

    try:
        find_docs(window)
    except Exception:
        return None
    visible = [d for d in documents if not _offscreen(d)]
    if not visible:
        return None
    wanted = active_title(_live_title(target)).lower()
    document = next((d for d in visible if (d.Name or "").lower() == wanted), visible[0])

    text = ""
    try:
        pattern = document.GetPattern(auto.PatternId.TextPattern)
        if pattern:
            text = pattern.DocumentRange.GetText(MAX_PAGE_CHARS) or ""
    except Exception:
        text = ""

    headings: list[str] = []

    def find_headings(control, depth=0):
        if depth > 30 or len(headings) >= MAX_HEADINGS:
            return
        for child in control.GetChildren():
            if "heading" in (child.LocalizedControlType or "").lower():
                name = (child.Name or "").strip()
                if name:
                    headings.append(name)
                continue
            find_headings(child, depth + 1)

    try:
        find_headings(document)
    except Exception:
        pass
    return PageText(title=document.Name or "", headings=headings, text=text)


def _offscreen(control) -> bool:
    try:
        return bool(control.IsOffscreen)
    except Exception:
        return False


def count_occurrences(text: str, needle: str) -> "tuple[int, list[str]]":
    """Case-insensitive count, as a browser's find-in-page counts, plus up to
    ten snippets around the matches."""
    if not needle:
        return 0, []
    hits = [m.start() for m in re.finditer(re.escape(needle), text, re.IGNORECASE)]
    snippets = []
    for start in hits[:10]:
        lo, hi = max(0, start - 40), min(len(text), start + len(needle) + 40)
        snippets.append(" ".join(text[lo:hi].split()))
    return len(hits), snippets
