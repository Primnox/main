"""Chromium windows — reading the page instead of the painting of it.

A browser is not one application, it is a different application per tab, and
its accessibility tree is the live DOM rather than a fixed set of controls.
UIA can see that tree, and does, at a price: measured on one ordinary browser
window, 221 elements taking 310 ms uncached and 83 ms cached, against a
BROWSER_MAX_ELEMENTS cap of 800 that a real page routinely blows through. The
model then reads a truncated view of a page and has no way to know which part
it lost.

Chromium already exposes exactly what is wanted, over its own protocol. The
same page read through CDP came back as 13 accessibility nodes — not a
compressed version of the 221, a semantically better one: the DOM's own roles
and names, with none of the browser chrome, none of the nodes that exist for
layout, and no truncation.

The design decision that matters here is what a CDP element LOOKS like to the
rest of this package, and the answer is: exactly like a UIA one. `_Node`
implements the same pattern-getter interface `actions.py` already calls, so
`actions.invoke`, `actions.set_value` and `tree.live_value` work on a page
element with no changes and no branch. One logical target, two execution
paths, and the model never learns which one carried it — which is the whole
point of having a substrate rather than a special case.

**This requires the browser to have been started with
`--remote-debugging-port`.** An ordinary browser has not been, and there is no
way to switch it on from outside: the flag is read at launch. So discovery
answers honestly — if the port is not there, this reports that it cannot help
and the UIA path handles the window as it always has. Turning it on for a
browser the user is already signed into is their decision to make, not
Primnox's, and it is worth them knowing that anything holding the port can
read every page in that browser.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request

from . import targets, tree

CDP_FLAG = "--remote-debugging-port="

# How long any single protocol call may take. A page mid-navigation can leave
# a request unanswered, and the caller is a turn worker that must not be lost
# to a browser tab.
TIMEOUT_S = 8.0

# Bounds cost one call per element, so they are fetched only for the elements
# that can actually be operated — which is where a coordinate is ever needed.
# A content-heavy page has thousands of nodes and tens of actionable ones.
MAX_BOUNDS_LOOKUPS = 120

# How a DOM role maps onto the vocabulary the rest of this package speaks, and
# what such an element can do. Derived from role rather than probed, because
# unlike UIA there is no per-element capability query — the DOM's contract is
# that a button is a thing you click.
ROLES = {
    "button": ("Button", ["invoke"]),
    "link": ("Hyperlink", ["invoke"]),
    "textbox": ("Edit", ["set_value", "read_text"]),
    "searchbox": ("Edit", ["set_value", "read_text"]),
    "combobox": ("ComboBox", ["set_value", "expand"]),
    "checkbox": ("CheckBox", ["toggle"]),
    "switch": ("CheckBox", ["toggle"]),
    "radio": ("RadioButton", ["select"]),
    "menuitem": ("MenuItem", ["invoke"]),
    "tab": ("TabItem", ["select"]),
    "option": ("ListItem", ["select"]),
    "heading": ("Text", ["read_text"]),
    "StaticText": ("Text", ["read_text"]),
    "paragraph": ("Text", ["read_text"]),
    "list": ("List", []),
    "listitem": ("ListItem", []),
    "table": ("Table", []),
    "img": ("Image", []),
    "image": ("Image", []),
}

# Structural roles that carry nothing and exist only to hold other nodes.
# Dropping them is the same judgement `NOISE_TYPES` makes for UIA.
SKIP_ROLES = frozenset({
    "generic", "none", "presentation", "InlineTextBox", "LineBreak",
    "RootWebArea", "group", "section",
})


class Unavailable(RuntimeError):
    """This window cannot be driven over CDP, and why."""


# ── Discovery ───────────────────────────────────────────────────────────────

def _http(endpoint: str, path: str):
    with urllib.request.urlopen(f"{endpoint}{path}", timeout=TIMEOUT_S) as response:
        return json.loads(response.read())


_ports: "dict[tuple[int, float], int | None]" = {}


def _debug_port(pid: int) -> "int | None":
    """What `_look_for_port` found. Kept: a browser can't be given a port while it runs, and reading the command lines of five programs
    was done again for every look at a page."""
    import psutil
    try:
        which = (pid, psutil.Process(pid).create_time())
    except Exception:                                       # noqa: BLE001 — gone, or not ours to ask about
        return None
    if which not in _ports:
        if len(_ports) > 100:
            _ports.clear()
        _ports[which] = _look_for_port(pid)
    return _ports[which]


def _look_for_port(pid: int) -> "int | None":
    """The debugging port a process was started with, if any.

    Walked up the process tree as well as checked directly, because a browser
    window belongs to a renderer or a window process whose parent holds the
    flag — asking only the window's own pid finds nothing on a real browser.
    """
    import psutil

    try:
        process = psutil.Process(pid)
    except Exception:
        return None
    for candidate in [process] + list(process.parents())[:4]:
        try:
            for argument in candidate.cmdline():
                if argument.startswith(CDP_FLAG):
                    port = argument[len(CDP_FLAG):].strip()
                    if port.isdigit() and int(port) > 0:
                        return int(port)
        except Exception:
            continue
    return None


def endpoint_for(target: targets.Target) -> "str | None":
    """The CDP endpoint serving this window, or None.

    None is the ordinary answer and not a failure: a browser started normally
    has no debugging port, and the UIA path reads it perfectly well. This only
    ever adds a route, it never removes one.
    """
    if not target.is_browser and "electron" not in target.process.lower():
        # Electron and WebView2 windows are Chromium too, and they do not
        # report as browsers. They are reachable the same way when their host
        # opted in, which is why this is not gated on `is_browser` alone.
        if target.window_class != "Chrome_WidgetWin_1":
            return None
    port = _debug_port(target.pid)
    if port is None:
        return None
    endpoint = f"http://127.0.0.1:{port}"
    try:
        _http(endpoint, "/json/version")
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return endpoint


def _page_for(endpoint: str, target: targets.Target) -> dict:
    """Which tab this window is showing.

    Matched on title, because that is the only thing a window and a CDP target
    share. Ambiguity is refused rather than guessed for the same reason it is
    everywhere else here: two tabs with one title is exactly when picking the
    first one types into the wrong page.
    """
    pages = [p for p in _http(endpoint, "/json/list") if p.get("type") == "page"]
    if not pages:
        raise Unavailable("that browser has no pages open over the protocol")

    # A browser window is titled "<page title> - <browser>"; take the page's
    # own title as the prefix to match on.
    window_title = (target.title or "").strip()
    matches = [p for p in pages
               if p.get("title") and window_title.startswith(p["title"])]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise Unavailable(
            f"{len(matches)} open tabs are titled {matches[0]['title']!r}, so "
            "which one this window is showing cannot be decided from the "
            "title alone. Read this window through the accessibility tree "
            "instead.")
    if len(pages) == 1:
        return pages[0]
    raise Unavailable(
        f"none of the {len(pages)} open tabs match this window's title "
        f"{window_title!r}")


# ── One connection to one page ──────────────────────────────────────────────

class Page:
    """A protocol session against a single tab.

    Not pooled and not long-lived on purpose. A socket held open across turns
    is a socket that has to be reconciled with a tab that may have navigated,
    closed, or been moved to another window, and the reconciliation is more
    machinery than reconnecting costs — the handshake is a few milliseconds
    against a local port.
    """

    def __init__(self, ws_url: str) -> None:
        import websocket

        # `suppress_origin` matters. Chromium rejects a WebSocket carrying an
        # Origin header unless it was launched with --remote-allow-origins,
        # and requiring that flag would mean asking users to relax a
        # cross-origin protection to use this. Sending no Origin at all is
        # what a native client does and needs no flag.
        self._ws = websocket.create_connection(
            ws_url, timeout=TIMEOUT_S, suppress_origin=True)
        self._id = 0
        self._lock = threading.Lock()

    def send(self, method: str, params: "dict | None" = None) -> dict:
        with self._lock:
            self._id += 1
            message_id = self._id
            self._ws.send(json.dumps(
                {"id": message_id, "method": method, "params": params or {}}))
            while True:
                message = json.loads(self._ws.recv())
                # Events arrive interleaved with replies and are not wanted
                # here; the reply is the one carrying our id.
                if message.get("id") != message_id:
                    continue
                if "error" in message:
                    raise Unavailable(
                        f"{method} failed: {message['error'].get('message')}")
                return message.get("result", {})

    def send_all(self, method: str, every: "list[dict]") -> "list[dict | None]":
        """The same question about many things, all asked before the first answer is waited for. None where it was refused."""
        with self._lock:
            waiting = {}
            for n, params in enumerate(every):
                self._id += 1
                waiting[self._id] = n
                self._ws.send(json.dumps({"id": self._id, "method": method, "params": params}))
            answers: "list[dict | None]" = [None] * len(every)
            while waiting:
                message = json.loads(self._ws.recv())
                n = waiting.pop(message.get("id"), None)
                if n is not None:
                    answers[n] = message.get("result")
            return answers

    def close(self) -> None:
        try:
            self._ws.close()
        except Exception:
            pass

    def __enter__(self) -> "Page":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


class Link:
    """A connection to one page that reopens itself when it is needed again.

    Sockets are not held across turns. A socket kept open has to be reconciled
    with a tab that may have navigated, closed, or moved to another window,
    and that reconciliation is more machinery than reconnecting costs — the
    handshake is a few milliseconds against a local port.

    So a read opens, reads, and drops the socket; the element refs it handed
    out keep working, because acting on one opens a new socket against the
    same tab. A ref survives the turn boundary exactly as a UIA element does,
    which is the property that lets the rest of the package stay ignorant of
    which backend it is talking to.
    """
    __slots__ = ("_url", "_page", "_lock")

    def __init__(self, ws_url: str) -> None:
        self._url = ws_url
        self._page: "Page | None" = None
        self._lock = threading.Lock()

    def send(self, method: str, params: "dict | None" = None) -> dict:
        with self._lock:
            for final in (False, True):
                try:
                    if self._page is None:
                        self._page = Page(self._url)
                    return self._page.send(method, params)
                except Unavailable:
                    # The protocol answered and said no. Reconnecting would
                    # ask the same question and get the same answer.
                    raise
                except Exception:
                    self.close_locked()
                    if final:
                        raise
        raise Unavailable("the page could not be reached")   # pragma: no cover

    def send_all(self, method: str, every: "list[dict]") -> "list[dict | None]":
        """Page.send_all, on a connection that is open already. One that breaks here says nothing of any of them."""
        with self._lock:
            try:
                if self._page is None:
                    self._page = Page(self._url)
                return self._page.send_all(method, every)
            except Exception:                               # noqa: BLE001
                self.close_locked()
                return [None] * len(every)

    def close_locked(self) -> None:
        if self._page is not None:
            self._page.close()
            self._page = None

    def close(self) -> None:
        with self._lock:
            self.close_locked()


class _Node:
    """One DOM element, wearing the interface `actions.py` already calls.

    This is what makes the adapter an adapter rather than a second
    implementation. `actions.invoke` calls `control.GetInvokePattern().Invoke()`
    and does not care whether that reaches a UIA provider or a page; the
    verifier calls `GetValuePattern().Value` and gets a live read either way.

    Every call resolves the node fresh from its backend id. Holding a
    JavaScript object reference across calls would be faster and would break
    the moment the page re-rendered — a React list that re-keys invalidates
    every object id it handed out, and the failure is a stale reference
    silently pointing at a detached node.
    """
    __slots__ = ("_link", "_backend_id")

    def __init__(self, link: Link, backend_id: int) -> None:
        self._link = link
        self._backend_id = backend_id

    def _object_id(self) -> str:
        return self._link.send(
            "DOM.resolveNode", {"backendNodeId": self._backend_id}
        )["object"]["objectId"]

    def _call(self, body: str, *, returns: bool = False):
        result = self._link.send("Runtime.callFunctionOn", {
            "objectId": self._object_id(),
            "functionDeclaration": f"function() {{ {body} }}",
            "returnByValue": returns,
        })
        return result.get("result", {}).get("value") if returns else None

    # ── The pattern interface ───────────────────────────────────────────
    #
    # Instances, never classes. Returning the class looks identical until
    # something reads a property off it: `_Value.Value` on the CLASS hands
    # back the property descriptor object rather than the page's value, so
    # verification compared a write against `<property object at 0x...>` and
    # every check came back unconfirmed. It never raised — the shape was
    # right and the content was nonsense.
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
        try:
            return _box(self._link.send("DOM.getBoxModel", {"backendNodeId": self._backend_id}))
        except Exception:
            return (0, 0, 0, 0)


def _box(model: "dict | None") -> "tuple[int, int, int, int]":
    try:
        quad = model["model"]["border"]
    except (KeyError, TypeError):
        return (0, 0, 0, 0)
    xs, ys = quad[0::2], quad[1::2]
    return (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))


class _Invoke:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    def Invoke(self):
        self._node._call("this.click();")


class _Clickable(_Invoke):
    """Select and Expand are both a click on the web. Naming them separately
    matters to the model choosing an action; the delivery is the same."""

    def Select(self):
        self.Invoke()

    def Expand(self):
        self.Invoke()


class _Value:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def Value(self):
        return self._node._call(
            "return this.value ?? this.textContent ?? '';", returns=True) or ""

    def SetValue(self, text):
        # Assigning `.value` does not tell the page anything happened, and a
        # modern page is listening rather than polling. Without the events a
        # React or Vue field shows the new text while its own state still
        # holds the old — the write lands visually and is discarded on submit.
        # The native setter is used because frameworks replace the property on
        # the element instance to intercept exactly this.
        self._node._call(
            "this.focus();"
            "const d = Object.getOwnPropertyDescriptor("
            "  Object.getPrototypeOf(this), 'value');"
            f"if (d && d.set) d.set.call(this, {json.dumps(text)});"
            f"else this.value = {json.dumps(text)};"
            "this.dispatchEvent(new Event('input', {bubbles: true}));"
            "this.dispatchEvent(new Event('change', {bubbles: true}));")


class _Toggle:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def ToggleState(self):
        return "On" if self._node._call("return !!this.checked;",
                                        returns=True) else "Off"

    def Toggle(self):
        self._node._call("this.click();")


class _Text:
    __slots__ = ("_node",)

    def __init__(self, node): self._node = node

    @property
    def DocumentRange(self):
        return self._node._call("return this.textContent ?? '';", returns=True)


# ── Input the page receives directly ────────────────────────────────────────
#
# Keys and wheel messages posted to a browser's window are delivered to the
# browser process, which decides what to do with them — and a background or
# minimised window mostly drops them. Measured in the CUA benchmark: `ctrl+s`
# "sent in the background" never reached the page's keydown handler, and
# scrolling a lazy list never loaded its tail. Over the protocol the page
# gets the event itself, focus or no focus, which is the same reason
# `click_element` on a page element already goes through `this.click()`.

MODIFIER_BITS = {"alt": 1, "ctrl": 2, "control": 2, "meta": 4, "win": 4, "cmd": 4, "shift": 8}
NAMED_KEYS = {
    "enter": ("Enter", "Enter", 13, "\r"), "return": ("Enter", "Enter", 13, "\r"),
    "tab": ("Tab", "Tab", 9, ""), "escape": ("Escape", "Escape", 27, ""), "esc": ("Escape", "Escape", 27, ""),
    "backspace": ("Backspace", "Backspace", 8, ""), "delete": ("Delete", "Delete", 46, ""),
    "space": (" ", "Space", 32, " "), "up": ("ArrowUp", "ArrowUp", 38, ""), "down": ("ArrowDown", "ArrowDown", 40, ""),
    "left": ("ArrowLeft", "ArrowLeft", 37, ""), "right": ("ArrowRight", "ArrowRight", 39, ""),
    "home": ("Home", "Home", 36, ""), "end": ("End", "End", 35, ""), "pageup": ("PageUp", "PageUp", 33, ""),
    "pagedown": ("PageDown", "PageDown", 34, ""),
    **{f"f{i}": (f"F{i}", f"F{i}", 111 + i, "") for i in range(1, 13)},
}


def page_link(target: targets.Target) -> "Link | None":
    """A connection to the tab this window is showing, or None if there is none."""
    endpoint = endpoint_for(target)
    if endpoint is None:
        return None
    try:
        return Link(_page_for(endpoint, target)["webSocketDebuggerUrl"])
    except Unavailable:
        return None


def press_keys(link: Link, keys: list[str]) -> str:
    names = [k.strip().lower() for k in keys if k.strip()]
    modifiers = [k for k in names if k in MODIFIER_BITS]
    main = [k for k in names if k not in MODIFIER_BITS]
    if len(main) != 1:
        raise Unavailable("A key press needs exactly one non-modifier key, e.g. 'ctrl+s'.")
    key = main[0]
    if key in NAMED_KEYS:
        dom_key, code, vk, text = NAMED_KEYS[key]
    elif len(key) == 1:
        dom_key = key.upper() if "shift" in modifiers else key
        code = f"Key{key.upper()}" if key.isalpha() else (f"Digit{key}" if key.isdigit() else "")
        vk, text = ord(key.upper()), dom_key
    else:
        raise Unavailable(f"{key!r} is not a key this can send.")
    bits = 0
    for m in modifiers:
        bits |= MODIFIER_BITS[m]
    # A shortcut produces no text; typing it would insert the letter.
    if bits & (1 | 2 | 4):
        text = ""
    common = {"modifiers": bits, "key": dom_key, "code": code, "windowsVirtualKeyCode": vk,
              "nativeVirtualKeyCode": vk}
    link.send("Input.dispatchKeyEvent", {"type": "keyDown" if text else "rawKeyDown", **common,
                                         **({"text": text} if text else {})})
    link.send("Input.dispatchKeyEvent", {"type": "keyUp", **common})
    return f"pressed {'+'.join(names)} in the page"


_SCROLL_JS = """
(dy) => {
  const probe = innerWidth && innerHeight ? document.elementFromPoint(innerWidth / 2, innerHeight / 2) : null;
  let node = probe;
  const scrollable = (n) => n && n.scrollHeight > n.clientHeight + 1 && /(auto|scroll)/.test(getComputedStyle(n).overflowY);
  while (node && node !== document.body && node !== document.documentElement && !scrollable(node)) node = node.parentElement;
  const box = scrollable(node) ? node : document.scrollingElement;
  const before = box.scrollTop;
  box.dispatchEvent(new WheelEvent('wheel', {deltaY: dy, bubbles: true, cancelable: true}));
  box.scrollBy(0, dy);
  // Chromium delivers scroll events with the next rendered frame, and a
  // minimised window renders none — so a page that loads more on scroll
  // would never hear it. Said explicitly instead.
  if (box.scrollTop !== before) {
    if (box === document.scrollingElement) document.dispatchEvent(new Event('scroll', {bubbles: true}));
    else box.dispatchEvent(new Event('scroll'));
  }
  return [before, box.scrollTop];
}"""


def wheel(link: Link, clicks: int) -> str:
    """Scroll the page, or the scrollable part of it under the middle of the view.

    Done in the page rather than with `Input.dispatchMouseEvent`: a synthesised
    wheel waits for the renderer to acknowledge it, and a minimised or occluded
    window's renderer never does — measured, the call timed out after 8s. A
    real scroll of the right container fires the same `scroll` events and
    intersection updates a lazy list loads on, and a `wheel` event goes with it
    for pages that listen for that instead.
    """
    delta = -int(clicks) * 120
    result = link.send("Runtime.evaluate", {"expression": f"({_SCROLL_JS})({delta})", "returnByValue": True})
    before, after = (result.get("result", {}).get("value") or [0, 0])[:2]
    return (f"scrolled the page {'up' if clicks > 0 else 'down'}"
            + ("" if before != after else " — the page did not move; it may already be at the end"))


_POINTER_JS = """
function(kind) {
  this.scrollIntoView({block: 'center', inline: 'center'});
  const r = this.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const opts = {bubbles: true, cancelable: true, composed: true, clientX: x, clientY: y, view: window};
  if (kind === 'right') {
    this.dispatchEvent(new PointerEvent('pointerdown', {...opts, button: 2, buttons: 2}));
    this.dispatchEvent(new MouseEvent('mousedown', {...opts, button: 2, buttons: 2}));
    this.dispatchEvent(new PointerEvent('pointerup', {...opts, button: 2}));
    this.dispatchEvent(new MouseEvent('mouseup', {...opts, button: 2}));
    this.dispatchEvent(new MouseEvent('contextmenu', {...opts, button: 2}));
  } else if (kind === 'double') {
    this.click(); this.click();
    this.dispatchEvent(new MouseEvent('dblclick', {...opts, button: 0, detail: 2}));
  }
}"""

_DRAG_JS = """
function(target) {
  const centre = (el) => { el.scrollIntoView({block: 'center'}); const r = el.getBoundingClientRect();
    return {clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}; };
  const data = new DataTransfer();
  const from = centre(this), to = centre(target);
  const ev = (type, el, at) => el.dispatchEvent(new DragEvent(type, {bubbles: true, cancelable: true, composed: true,
                                                                   dataTransfer: data, ...at}));
  const mouse = (type, el, at) => el.dispatchEvent(new MouseEvent(type, {bubbles: true, cancelable: true, ...at}));
  mouse('mousedown', this, from);
  ev('dragstart', this, from);
  ev('drag', this, from);
  ev('dragenter', target, to);
  ev('dragover', target, to);
  const accepted = !ev('drop', target, to) || true;
  ev('dragend', this, to);
  mouse('mouseup', target, to);
  return accepted;
}"""


def pointer(node: "_Node", kind: str) -> None:
    node._link.send("Runtime.callFunctionOn", {
        "objectId": node._object_id(), "functionDeclaration": _POINTER_JS,
        "arguments": [{"value": kind}]})


def drag(source: "_Node", target: "_Node") -> None:
    target_object = target._object_id()
    source._link.send("Runtime.callFunctionOn", {
        "objectId": source._object_id(), "functionDeclaration": _DRAG_JS,
        "arguments": [{"objectId": target_object}], "returnByValue": True})


# ── Reading ─────────────────────────────────────────────────────────────────

EMPTY_PAGE_S = (0.05, 0.1, 0.2, 0.3)


def read(target: targets.Target) -> tree.Snapshot:
    """The page as a Snapshot, in the same shape a UIA read produces.

    Raises `Unavailable` when this window cannot be reached over the protocol,
    which the caller turns into "use the accessibility tree instead" rather
    than into a failure.
    """
    endpoint = endpoint_for(target)
    if endpoint is None:
        raise Unavailable(
            "That browser was not started with --remote-debugging-port, so "
            "its pages cannot be read directly. The accessibility tree still "
            "works and is what this window will be read with.")

    page_info = _page_for(endpoint, target)
    link = Link(page_info["webSocketDebuggerUrl"])
    try:
        link.send("Accessibility.enable")
        nodes = _nodes(link)

        elements: list[tree.Element] = []
        named_already: set[str] = set()
        depths = _depths(nodes)
        placed: "list[tuple[int, int]]" = []                # (which element, which node) of those whose place is wanted

        for node in nodes:
            role = (node.get("role") or {}).get("value") or ""
            if role in SKIP_ROLES:
                continue
            if node.get("ignored"):
                continue
            mapped = ROLES.get(role)
            if mapped is None:
                continue
            our_role, patterns = mapped
            backend_id = node.get("backendDOMNodeId")
            if backend_id is None:
                continue

            name = ((node.get("name") or {}).get("value") or "")[:200]
            # A button's label is also a StaticText child carrying the same
            # words, and an input's value shows up twice for the same reason.
            # Keeping both doubles the read to say nothing — this is the same
            # judgement `NOISE_TYPES` makes about UIA's decorative nodes,
            # applied where the DOM makes it.
            if our_role == "Text" and name and name in named_already:
                continue
            named_already.add(name)

            handle = _Node(link, backend_id)
            value = ((node.get("value") or {}).get("value") or "")
            if patterns and len(placed) < MAX_BOUNDS_LOOKUPS:
                placed.append((len(elements), backend_id))

            elements.append(tree.Element(
                state=_state(node),
                ref=f"e{len(elements) + 1}",
                role=our_role,
                name=name,
                value=str(value)[:400],
                patterns=list(patterns),
                bounds=(0, 0, 0, 0),
                enabled=not _disabled(node),
                depth=depths.get(node.get("nodeId"), 0),
                hwnd=target.hwnd,
                control=handle,
            ))

        for (n, _), model in zip(placed, link.send_all("DOM.getBoxModel", [{"backendNodeId": b} for _, b in placed])):
            elements[n].bounds = _box(model)

        return tree.Snapshot(handle=target.handle, title=target.title,
                             elements=elements)
    finally:
        # The socket is dropped and the `_Node`s outlive it, which is
        # deliberate: they are identifiers, not connections. Acting on one
        # reopens, so a ref stays usable across the turn boundary in exactly
        # the way a UIA element does.
        link.close()


def _nodes(link) -> list:
    """What is on the page. Just opened, it has a title and nothing in it yet (the Windows tests, 2027-01-01): then again, for a moment."""
    for wait in (*EMPTY_PAGE_S, None):
        nodes = link.send("Accessibility.getFullAXTree").get("nodes", [])
        if wait is None or sum(not n.get("ignored") for n in nodes) > 1:
            return nodes
        time.sleep(wait)
    return []


def _depths(nodes: list) -> dict:
    """Nesting depth per node, so a page renders with the same shape a window
    does. The AX tree gives parent/child by id and no depth of its own."""
    children = {n.get("nodeId"): n.get("childIds") or [] for n in nodes}
    roots = set(children) - {c for kids in children.values() for c in kids}
    depths: dict = {}
    stack = [(root, 0) for root in roots]
    while stack:
        node_id, depth = stack.pop()
        if node_id in depths:
            continue
        depths[node_id] = depth
        stack.extend((child, depth + 1) for child in children.get(node_id, []))
    return depths


def _state(node: dict) -> str:
    """checked / pressed / selected / expanded, from the page's own AX properties."""
    props = {p.get("name"): (p.get("value") or {}).get("value") for p in node.get("properties") or []}
    checked = props.get("checked")
    if checked is not None:
        return {"true": "checked", True: "checked", "mixed": "mixed"}.get(checked, "unchecked")
    pressed = props.get("pressed")
    if pressed is not None:
        return {"true": "pressed", True: "pressed", "mixed": "mixed"}.get(pressed, "not pressed")
    if props.get("selected") in (True, "true"):
        return "selected"
    expanded = props.get("expanded")
    if expanded is not None:
        return "expanded" if expanded in (True, "true") else "collapsed"
    return ""


def _disabled(node: dict) -> bool:
    for prop in node.get("properties") or []:
        if prop.get("name") == "disabled":
            return bool((prop.get("value") or {}).get("value"))
    return False
