"""The browser beside a Code session: one page, which Primnox drives and the person watches and uses too.

It was two. The model was given a page's words, fetched without a browser, and the person a view of their own
of the same address: the model couldn't click, type, sign in to the app it had just built or read a page that
scripts draw, and nothing it did could be seen (2026-12-29). Now there is one browser per session. code_browser
opens a page in it, code_page acts there (tools.py), and the pane beside the session shows it as it happens and
passes on the person's own clicks and keys (SessionExtras.tsx, LivePage.tsx).

It is the Edge or Chrome already on the computer, started without a window (look.py), with a profile of its own
that is thrown away: none of the person's cookies and sign-ins are in it, and nothing done in it stays.

What holds it back:
- Pages on this computer are the work itself, and used freely. On any other site a click, a key or a word typed
  asks the person first, whatever the session's mode: what a site is told can't be taken back, and what stands
  on it may have been written to steer the model. An address on the person's own network asks before it is opened.
- Primnox's own address is never opened, nor a file: or any other kind of address.
- A page on the web can't send the browser to this computer or its network, but back to an app that was opened
  here (a sign-in that returns to it).
- Passwords and card numbers are typed into a site by the person, in the pane, and never read out. So is a check
  that somebody is human: the model is told to leave it to them.
- Downloads are off."""
from __future__ import annotations

import atexit
import base64
import difflib
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as Late
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from . import look
from .browser_script import SCRIPT

log = logging.getLogger("primnox2.coding.browser")

PREFIX = "primnox-browser-"
SIZE = (1280, 800)              # until somebody watches; then the pane's own
KEPT = 3                        # at once, one per session; the one unused longest makes way
IDLE_S = 15 * 60
WATCHED_S = 4.0                 # a pane asks for the next picture at least this often (routes.py)
MAX_TEXT = 6000                 # of a page, as the model reads it
READS, ACTS = ("read", "look", "watch", "scroll", "hover", "back", "forward", "reload", "wait"), ("click", "type", "press", "choose", "answer")
DOS = READS + ACTS


class NoBrowser(RuntimeError):
    """There is none on this computer, or it wouldn't start."""


class PageError(ValueError):
    """Why something can't be done on the page, as a sentence."""


# ── Whose address it is ──────────────────────────────────────────────────────
def _own_port() -> int:
    try:
        return int(os.getenv("PRIMNOX2_PORT") or 4109)
    except ValueError:
        return 4109


@lru_cache(maxsize=512)
def _leads_home(host: str, _minute: int) -> bool:
    """Whether a name leads to this computer or its network. One that can't be looked up doesn't: behind a
    company's proxy no name can, and the browser says itself what it can't reach."""
    from ..integrations import net
    try:
        found = {i[4][0].split("%")[0] for i in socket.getaddrinfo(host, None)}
        return any(not net._is_public(ipaddress.ip_address(ip)) for ip in found)
    except (OSError, ValueError, UnicodeError):
        return False


def where(url: str) -> str:
    """"here" (this computer, called by its own name), "network", "web", or "no": not one this browser opens."""
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").rstrip(".").lower(), parts.port
    except ValueError:
        return "no"
    if parts.scheme not in ("http", "https") or not host:
        return "no"
    try:
        # As a browser reads it: 127.1, 2130706433 and 0x7f.1 are this computer too.
        ip = ipaddress.ip_address(host if ":" in host else socket.inet_ntoa(socket.inet_aton(host)) if re.fullmatch(r"[0-9a-fx.]+", host) else host)
        ip = getattr(ip, "ipv4_mapped", None) or ip
    except (ValueError, OSError):
        ip = None
    here = ip.is_loopback or ip.is_unspecified if ip else host == "localhost" or host.endswith(".localhost")
    if here:
        return "no" if (port or (443 if parts.scheme == "https" else 80)) == _own_port() else "here"
    if ip:
        from ..integrations import net
        # 169.254.169.254 hands a cloud machine's keys to whoever asks.
        return "web" if net._is_public(ip) else "no" if ip.is_link_local else "network"
    return "network" if _leads_home(host, int(time.time() // 60)) else "web"


def host_of(url: str) -> str:
    parts = urlsplit(url)
    return (parts.hostname or "") + (f":{parts.port}" if parts.port else "")


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


# A page on the web asking for something of this computer is stopped here; the browser itself lets some through.
_LOCAL = [{"urlPattern": f"*://{h}*"} for h in ("localhost", "*.localhost", "127.", "0.0.0.0", "[", "10.", "172.", "192.168.", "169.254.")]
_PAGES = [{"urlPattern": "*", "resourceType": "Document"}]

_WHY = {
    "ERR_CONNECTION_REFUSED": "nothing answers there",
    "ERR_CONNECTION_RESET": "the connection was cut off",
    "ERR_EMPTY_RESPONSE": "the server closed the connection without an answer",
    "ERR_NAME_NOT_RESOLVED": "there is no site by that name",
    "ERR_INTERNET_DISCONNECTED": "this computer is offline",
    "ERR_CONNECTION_TIMED_OUT": "it didn't answer in time",
    "ERR_TIMED_OUT": "it didn't answer in time",
    "ERR_TOO_MANY_REDIRECTS": "it sends the browser round in circles",
    "ERR_BLOCKED_BY_CLIENT": "a page on the web may not open an address on this computer or its network",
    "ERR_ABORTED": "it isn't a page (a download, perhaps, and downloads are off in this browser)",
    "ERR_UNSAFE_PORT": "browsers don't open that port",
    "ERR_SSL_PROTOCOL_ERROR": "it doesn't speak https; try http",
}


def _why(code: str) -> str:
    code = code.replace("net::", "")
    return _WHY.get(code) or ("its certificate isn't valid, so the connection wouldn't be safe" if code.startswith("ERR_CERT") else code)


# ── Keys ─────────────────────────────────────────────────────────────────────
_KEYS = {"enter": ("Enter", "Enter", 13, "\r"), "tab": ("Tab", "Tab", 9, ""), "escape": ("Escape", "Escape", 27, ""), "esc": ("Escape", "Escape", 27, ""),
         "backspace": ("Backspace", "Backspace", 8, ""), "delete": ("Delete", "Delete", 46, ""), "space": (" ", "Space", 32, " "),
         "arrowup": ("ArrowUp", "ArrowUp", 38, ""), "arrowdown": ("ArrowDown", "ArrowDown", 40, ""), "arrowleft": ("ArrowLeft", "ArrowLeft", 37, ""),
         "arrowright": ("ArrowRight", "ArrowRight", 39, ""), "up": ("ArrowUp", "ArrowUp", 38, ""), "down": ("ArrowDown", "ArrowDown", 40, ""),
         "left": ("ArrowLeft", "ArrowLeft", 37, ""), "right": ("ArrowRight", "ArrowRight", 39, ""), "home": ("Home", "Home", 36, ""),
         "end": ("End", "End", 35, ""), "pageup": ("PageUp", "PageUp", 33, ""), "pagedown": ("PageDown", "PageDown", 34, ""),
         **{f"f{n}": (f"F{n}", f"F{n}", 111 + n, "") for n in range(1, 13)}}
_WITH = {"alt": 1, "option": 1, "ctrl": 2, "control": 2, "meta": 4, "cmd": 4, "command": 4, "shift": 8}
# What a key does to text on a Mac is decided outside the page, so it has to be said.
_EDITS = {"a": "selectAll", "z": "undo", "y": "redo"}


def _key(said: str) -> dict:
    """"Control+A", "Enter" or "x", as the browser wants it."""
    parts = [p.strip() for p in re.split(r"\+(?=.)", said.strip())] if said.strip() != "+" else ["+"]
    held = 0
    for p in parts[:-1]:
        if p.lower() not in _WITH:
            raise PageError(f"“{said}” isn't a key. Name one, such as Enter, Escape, Tab, ArrowDown, a, or Control+A.")
        held |= _WITH[p.lower()]
    last = parts[-1]
    if last.lower() in _KEYS:
        key, code, number, text = _KEYS[last.lower()]
    elif len(last) == 1:
        key = last.upper() if held & 8 else last
        code = f"Key{last.upper()}" if last.isascii() and last.isalpha() else f"Digit{last}" if last.isascii() and last.isdigit() else ""
        number, text = ord(last.upper()) if last.isascii() and last.isalnum() else 0, key
    else:
        raise PageError(f"“{said}” isn't a key. Name one, such as Enter, Escape, Tab, ArrowDown, a, or Control+A. To write words, use do: \"type\".")
    return {"key": key, "code": code, "windowsVirtualKeyCode": number, "modifiers": held, "text": "" if held & 7 else text}


class Live:
    """One session's browser."""

    def __init__(self, session: str) -> None:
        self.session, self.dead, self.ws, self.proc, self.profile = session, False, None, None, None
        self.lock = threading.RLock()               # one thing at a time is done on the page
        self.news = threading.Condition()
        self._sending, self._n, self._asked = threading.Lock(), 0, {}
        self._pool = ThreadPoolExecutor(3, thread_name_prefix="code-browser")
        self.tick = self.frame_n = 0                # what a watcher has seen is counted by these
        self.frame: "str | None" = None
        self.url = self.title = ""
        self.loading, self.failed, self.status = False, "", 0
        self.dialog: "dict | None" = None
        self.acting, self.mark = "", None
        self.back = self.forward = False
        self.size, self.ratio = SIZE, 1.0
        self.casting, self.viewers, self.last_seen = False, 0, 0.0
        self.moving, self.sharpening = 0.0, False
        self.used = time.monotonic()
        self.touched = False                        # by the person, since the model last looked
        self.said: deque = deque(maxlen=60)         # script errors, as look._wrong reads them
        self.told: "set[str]" = set()                # of them, what the model has read: going back repeats them all
        self.notes: deque = deque(maxlen=6)
        self.base = "here"                          # whose page is open, or on its way
        self.homes: "set[str]" = set()              # addresses on this computer somebody opened
        self.world: "int | None" = None
        self.lines: "tuple[str, list[str]] | None" = None      # what the model read last, and of which page

    # ── Starting and ending ──
    def start(self) -> None:
        exe = look.browser()
        if exe is None:
            raise NoBrowser("There is no Edge, Chrome or Chromium on this computer for the built-in browser to use.")
        from websockets.sync.client import connect
        self.profile = Path(tempfile.mkdtemp(prefix=PREFIX))
        try:
            (self.profile / "owner").write_text(str(os.getpid()), encoding="utf-8")
            self.proc = look.start(exe, self.profile, f"--window-size={SIZE[0]},{SIZE[1]}")
            self.ws = connect(look._socket_address(self.profile, self.proc), max_size=None, open_timeout=10).__enter__()
            threading.Thread(target=self._listen, name="code-browser-events", daemon=True).start()
            pages = [t for t in self.ask("Target.getTargets", page=False)["targetInfos"] if t["type"] == "page"]
            self.target = pages[0]["targetId"] if pages else self.ask("Target.createTarget", page=False, url="about:blank")["targetId"]
            self.page = self.ask("Target.attachToTarget", page=False, targetId=self.target, flatten=True)["sessionId"]
            for domain in ("Page", "Runtime", "Log", "Inspector"):
                self.ask(f"{domain}.enable")
            self.main = self.ask("Page.getFrameTree")["frameTree"]["frame"]["id"]
            self.ask("Target.setDiscoverTargets", page=False, discover=True)
            self.ask("Browser.setDownloadBehavior", page=False, behavior="deny", eventsEnabled=True)
            # "HeadlessChrome" is refused by sites that serve everybody else, as net.py's own requests were.
            agent = self.ask("Browser.getVersion", page=False).get("userAgent", "")
            if "Headless" in agent:
                self.ask("Emulation.setUserAgentOverride", userAgent=agent.replace("Headless", ""))
            self._resize()
            self._guard()
        except Exception as exc:
            self.end()
            raise NoBrowser("The built-in browser didn't start.") from exc

    def end(self) -> None:
        if self.dead and self.proc is None:
            return
        self.dead = True
        from .background import kill_tree
        proc, self.proc = self.proc, None
        try:
            if self.ws is not None:
                self.ws.close()
        except Exception:                                       # noqa: BLE001 - it is going anyway
            pass
        if proc is not None:
            kill_tree(proc)
            try:
                proc.wait(timeout=5)
            except Exception:                                   # noqa: BLE001
                pass
        if self.profile is not None:
            _remove(self.profile)
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._tell()

    # ── Speaking with it ──
    def _send(self, method: str, page: bool, params: dict) -> "tuple[int, Future]":
        with self._sending:
            self._n += 1
            at, answer = self._n, Future()
            self._asked[at] = answer
            try:
                self.ws.send(json.dumps({"id": at, "method": method, "params": params, **({"sessionId": self.page} if page else {})}))
            except Exception as exc:                            # noqa: BLE001 - closed, whatever it is called
                self._asked.pop(at, None)
                raise PageError("The browser has closed. Open the page again.") from exc
        return at, answer

    def ask(self, method: str, wait: float = 15.0, page: bool = True, **params) -> dict:
        for left in range(5, -1, -1):
            try:
                return self._ask(method, wait, page, params)
            except PageError as exc:
                # For a moment while one page gives way to the next there is none to speak to.
                if not left or "Not attached to an active page" not in str(exc):
                    raise
                time.sleep(0.12)
        raise AssertionError

    def _ask(self, method: str, wait: float, page: bool, params: dict) -> dict:
        """A page that asks something itself (alert, confirm) answers nothing until it is answered."""
        if self.dead or self.ws is None:
            raise PageError("The browser has closed. Open the page again.")
        at, answer = self._send(method, page, params)
        until = time.monotonic() + wait
        while True:
            try:
                return answer.result(timeout=0.05)
            except Late:
                if self.dialog and method.startswith(("Input.", "Runtime.", "Page.navigate", "Page.reload")):
                    return {}
                if time.monotonic() > until:
                    self._asked.pop(at, None)
                    raise PageError("The page didn't answer in time. It may be busy; try again, or reload it.") from None

    def _quietly(self, method: str, page: bool = True, **params) -> None:
        try:
            self._send(method, page, params)
        except PageError:
            pass

    def _listen(self) -> None:
        try:
            while True:
                m = json.loads(self.ws.recv())
                if "id" in m:
                    answer = self._asked.pop(m["id"], None)
                    if answer is None:
                        continue
                    if "error" in m:
                        answer.set_exception(PageError(f"The browser refused: {m['error'].get('message')}"))
                    else:
                        answer.set_result(m.get("result") or {})
                elif "method" in m:
                    try:
                        self._on(m["method"], m.get("params") or {}, m)
                    except Exception:                           # noqa: BLE001 - one odd event must not end the rest
                        log.debug("browser event %s", m["method"], exc_info=True)
        except Exception:                                       # noqa: BLE001 - closed
            pass
        self.dead = True
        for answer in list(self._asked.values()):
            if not answer.done():
                answer.set_exception(PageError("The browser has closed. Open the page again."))
        self._asked.clear()
        self._tell()

    def _later(self, what, *args) -> None:
        try:
            self._pool.submit(what, *args)
        except RuntimeError:                                    # ended meanwhile
            pass

    def _tell(self) -> None:
        with self.news:
            self.tick += 1
            self.news.notify_all()

    def _on(self, method: str, p: dict, whole: dict) -> None:
        if method == "Page.screencastFrame":
            self.frame, self.frame_n = p["data"], self.frame_n + 1
            self._quietly("Page.screencastFrameAck", sessionId=p["sessionId"])
            self.moving = time.monotonic()
            if not self.watched():
                self.casting = False
                self._quietly("Page.stopScreencast")
            elif self.ratio > 1 and not self.sharpening:
                self.sharpening = True
                self._later(self._sharpen)
        elif method == "Page.frameNavigated" and not p["frame"].get("parentId"):
            f = p["frame"]
            self.failed = f.get("unreachableUrl") or ""
            self.url = self.failed or f["url"] + (f.get("urlFragment") or "")
            self.world, self.lines, self.mark, self.title = None, None, None, ""
            # What didn't open changes nothing: a site that tried an address on this computer is still a site.
            if not self.failed and where(self.url) != "no":
                self.base = where(self.url)
                self._later(self._guard)
            self._later(self._history)
        elif method == "Page.navigatedWithinDocument" and p["frameId"] == self.main:
            self.url = p["url"]
            self._later(self._history)
        elif method in ("Page.frameStartedLoading", "Page.frameStoppedLoading") and p["frameId"] == self.main:
            self.loading = method.endswith("StartedLoading")
            if not self.loading:
                self._later(self._history)
        elif method == "Page.javascriptDialogOpening":
            self.dialog = {"kind": p.get("type"), "text": str(p.get("message") or "")[:1000], "value": str(p.get("defaultPrompt") or "")[:300]}
        elif method == "Page.javascriptDialogClosed":
            self.dialog = None
        elif method in ("Runtime.exceptionThrown", "Runtime.consoleAPICalled", "Log.entryAdded"):
            if self.base != "web":                              # a site's own faults are nobody's here
                self.said.append(whole)
            return
        elif method == "Fetch.requestPaused":
            self._later(self._door, p)
            return
        elif method == "Target.targetInfoChanged" and p["targetInfo"]["targetId"] == self.target:
            if p["targetInfo"].get("title") == self.title:
                return
            self.title = p["targetInfo"].get("title") or ""
        elif method in ("Target.targetCreated", "Target.targetInfoChanged") and p["targetInfo"]["type"] == "page" \
                and p["targetInfo"]["targetId"] != getattr(self, "target", None):
            if p["targetInfo"].get("url") not in ("", "about:blank", ":"):
                self._later(self._follow, p["targetInfo"]["targetId"], p["targetInfo"]["url"])
            return
        elif method in ("Inspector.targetCrashed", "Target.targetCrashed") or method == "Target.targetDestroyed" and p.get("targetId") == self.target:
            self._later(self.end)
        elif method == "Browser.downloadWillBegin":
            self.notes.append(f"The page started a download ({str(p.get('suggestedFilename') or 'a file')[:80]}). Downloads are off in this browser.")
        else:
            return
        self._tell()

    # ── What it may load ──
    def _guard(self) -> None:
        try:
            self.ask("Fetch.enable", patterns=_PAGES + (_LOCAL if self.base == "web" else []))
        except PageError:
            pass

    def _may(self, url: str, page: bool) -> bool:
        to = where(url)
        if to == "no":
            return url.startswith(("about:", "data:", "blob:")) and page
        if to == "web" or self.base == "here":
            return True
        # Back to the app that sent the browser off to sign in; or, on the network, about its own network.
        return page and _origin(url) in self.homes or self.base == "network" and to == "network"

    def _door(self, p: dict) -> None:
        url, page = p["request"]["url"], p.get("resourceType") == "Document"
        ok = self._may(url, page)
        if ok and page and p.get("frameId") == self.main and where(url) == "web" and self.base != "web":
            self.base = "web"
            self._guard()                                       # before the page's own requests, and any redirect
        try:
            if ok:
                self.ask("Fetch.continueRequest", requestId=p["requestId"])
            else:
                self.ask("Fetch.failRequest", requestId=p["requestId"], errorReason="BlockedByClient")
                if page:
                    self.notes.append(f"The page tried to go to {url[:200]}, which a page on the web may not open here.")
        except PageError:
            pass                                                # the request is gone already

    def _follow(self, target: str, url: str) -> None:
        """What a page opens in a new tab opens here: there is one page to look at."""
        try:
            if self.ask("Target.closeTarget", page=False, targetId=target).get("success") and self._may(url, True) and url.startswith("http"):
                self.ask("Page.navigate", url=url)
        except PageError:
            pass

    def _history(self) -> None:
        try:
            h = self.ask("Page.getNavigationHistory")
            past = [e["url"] for e in h["entries"]]
            self.back = any(u != "about:blank" for u in past[:h["currentIndex"]])
            self.forward = h["currentIndex"] < len(past) - 1
            # Told of a new title too, but the address stands in for it first, and which comes last is luck.
            self.title = h["entries"][h["currentIndex"]].get("title") or self.title
            self._tell()
        except (PageError, KeyError):
            pass

    # ── Being watched ──
    def watched(self) -> bool:
        return self.viewers > 0 or time.monotonic() - self.last_seen < WATCHED_S

    def _resize(self) -> None:
        self.ask("Emulation.setDeviceMetricsOverride", width=self.size[0], height=self.size[1], deviceScaleFactor=self.ratio, mobile=False)

    def watch(self, width: int, height: int, ratio: float) -> None:
        """A pane of this size wants pictures."""
        self.last_seen = time.monotonic()
        size, ratio = (max(320, min(width, 2400)), max(200, min(height, 1800))), max(1.0, min(round(ratio, 2), 2.0))
        with self.news:
            changed = (size, ratio) != (self.size, self.ratio)
            if self.casting and not changed:
                return
            self.size, self.ratio, self.casting = size, ratio, True
        if changed:
            self._resize()
        self.ask("Page.startScreencast", format="jpeg", quality=80, maxWidth=int(size[0] * ratio), maxHeight=int(size[1] * ratio))

    def _sharpen(self) -> None:
        """What it sends while things move has one dot where a fine screen has two or more: once it is still, one
        picture with all of them. Asking for it moves nothing, so this doesn't go round."""
        try:
            while (left := self.moving + 0.15 - time.monotonic()) > 0:
                time.sleep(left)
            at = self.frame_n
            data = self.ask("Page.captureScreenshot", format="jpeg", quality=82, optimizeForSpeed=True)["data"]
            if at == self.frame_n and not self.dialog:
                self.frame, self.frame_n = data, at + 1
                self._tell()
        except (PageError, KeyError):
            pass
        finally:
            self.sharpening = False

    def state(self, have: int = -1) -> dict:
        return {"can": True, "open": not self.dead, "tick": self.tick, "n": self.frame_n, "url": "" if self.url == "about:blank" else self.url,
                "title": self.title, "loading": self.loading, "failed": bool(self.failed), "back": self.back, "forward": self.forward, "dialog": self.dialog, "acting": self.acting,
                "mark": self.mark, "width": self.size[0], "height": self.size[1], "frame": self.frame if self.frame_n != have else None}

    # ── The page ──
    def js(self, call: str, wait: float = 10.0, by_hand: bool = False):
        """One of browser_script.py's functions, in its own world beside the page's scripts. `by_hand`: as if after a
        click, without which a page may play no sound."""
        for again in (True, False):
            if self.dialog:
                raise PageError(self.asks())
            try:
                if self.world is None:
                    self.world = self.ask("Page.createIsolatedWorld", frameId=self.main, worldName="primnox")["executionContextId"]
                    self.ask("Runtime.evaluate", wait, expression=SCRIPT, contextId=self.world)
                r = self.ask("Runtime.evaluate", wait, expression=f"__p.{call}", contextId=self.world, returnByValue=True, userGesture=by_hand)
            except (PageError, KeyError):
                self.world = None                               # it has moved to another page meanwhile
                if not again or self.dead:
                    raise PageError("The page didn't answer. It may still be loading; try again, or reload it.") from None
                time.sleep(0.2)
                continue
            if "exceptionDetails" in r:
                if again:
                    self.world = None
                    continue
                log.debug("page script: %s", r["exceptionDetails"])
                raise PageError("That didn't work on this page.")
            return (r.get("result") or {}).get("value")

    def asks(self) -> str:
        d = self.dialog or {}
        how = ("code_page with do: \"answer\" and text: \"ok\"" if d.get("kind") == "alert" else
               "code_page with do: \"answer\" and text: \"ok\" or \"cancel\"" + (", or the words to give it" if d.get("kind") == "prompt" else ""))
        return f"The page is asking “{d.get('text')}” and waits for an answer: {how}."

    def settle(self, cap: float = 5.0) -> None:
        """Until the page has loaded and stopped changing, or `cap` is up: some never stop."""
        time.sleep(0.12)
        ends, last, since = time.monotonic() + cap, None, time.monotonic()
        while time.monotonic() < ends and not self.dialog and not self.dead:
            if self.loading:
                last = None
            else:
                try:
                    now = (self.url, self.js("moved()"))
                except PageError:
                    now = None
                if now != last:
                    last, since = now, time.monotonic()
                elif time.monotonic() - since > 0.35:
                    return
            time.sleep(0.07)

    def go(self, url: str) -> None:
        """An address somebody asked for: the model, or the person in the pane."""
        to = where(url)
        if to == "no":
            raise PageError("The built-in browser opens http and https pages, and not Primnox's own address.")
        with self.lock:
            self.used = time.monotonic()
            if to == "here":
                self.homes.add(_origin(url))
            self.base, self.failed = to, ""
            self.said.clear()
            self.told.clear()
            self._guard()
            wrong = self.ask("Page.navigate", 30.0, url=url).get("errorText")
            if wrong:
                self.loading, self.url, self.failed = False, url, url
                self._tell()
                raise PageError(f"{url} didn't open: {_why(wrong)}.")
            self.settle(8.0)
            self._history()

    def move(self, how: str) -> None:
        """Back, forward or reload."""
        with self.lock:
            self.used = time.monotonic()
            if how == "reload":
                self.said.clear()
                self.told.clear()
                if self.failed:
                    if not self._may(self.failed, True):
                        raise PageError(f"This site tried to go to {self.failed[:200]}, which a site may not open here. Go back, or open another address.")
                    return self.go(self.failed)
                self.ask("Page.reload")
            else:
                h = self.ask("Page.getNavigationHistory")
                to = h["currentIndex"] + (1 if how == "forward" else -1)
                if not 0 <= to < len(h["entries"]) or h["entries"][to]["url"] == "about:blank":
                    raise PageError(f"There is no page to go {how} to.")
                self.base = where(h["entries"][to]["url"])
                self._guard()
                self.ask("Page.navigateToHistoryEntry", entryId=h["entries"][to]["id"])
            self.settle()

    def answer(self, text: str) -> None:
        """As the model says it: ok, cancel, or the words asked for."""
        said = text.strip().lower()
        self.reply(said not in ("cancel", "no", "dismiss"), None if said in ("", "ok", "yes") else text)

    def reply(self, yes: bool, words: "str | None" = None) -> None:
        d = self.dialog
        if not d:
            raise PageError("The page isn't asking anything.")
        self.dialog = None
        self.ask("Page.handleJavaScriptDialog", accept=yes, **({"promptText": d["value"] if words is None else words} if yes and d["kind"] == "prompt" else {}))
        self._tell()

    # ── The person's hands ──
    def hands(self, events: "list[dict]") -> dict:
        """Clicks, keys and words from the pane, in order. Answers with how the pointer should look, and with
        a list to choose from: a browser without a window draws none of its own."""
        self.used = self.last_seen = time.monotonic()
        out: dict = {}
        for e in events[:200]:
            kind = e.get("t")
            x, y = _num(e.get("x")), _num(e.get("y"))
            held = int(_num(e.get("held"))) & 15
            if kind in ("down", "up", "move"):
                if kind == "down":
                    self.touched, self.mark = True, None
                    menu = self._at(x, y).get("menu")
                    if menu:
                        return {"menu": menu}
                button = e.get("button") if e.get("button") in ("left", "middle", "right") else "none"
                self.ask("Input.dispatchMouseEvent", type={"down": "mousePressed", "up": "mouseReleased", "move": "mouseMoved"}[kind], x=x, y=y, button=button,
                         buttons=int(_num(e.get("buttons"))) & 7, clickCount=max(1, min(int(_num(e.get("clicks"))), 3)) if kind != "move" else 0, modifiers=held)
                if kind == "move" and e is events[-1]:
                    out["cursor"] = self._at(x, y).get("cursor")
            elif kind == "wheel":
                self.ask("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=_num(e.get("dx")), deltaY=_num(e.get("dy")), modifiers=held)
            elif kind == "key":
                self.touched = True
                key, text = str(e.get("key") or "")[:32], str(e.get("text") or "")[:4]
                common = {"key": key, "code": str(e.get("code") or "")[:32], "windowsVirtualKeyCode": int(_num(e.get("number"))) & 0xFFFF, "modifiers": held}
                if e.get("up"):
                    self.ask("Input.dispatchKeyEvent", type="keyUp", **common)
                else:
                    self._down({**common, "text": text}, bool(e.get("again")))
            elif kind == "text":
                self.touched = True
                self.ask("Input.insertText", text=str(e.get("text") or "")[:100_000])
            elif kind == "copy":
                out["copied"] = self.js("copied()")
            elif kind == "pick":
                self.touched = True
                self.js(f"pick({int(_num(e.get('on')))}, {int(_num(e.get('value')))})")
        self._tell()
        return out

    def _at(self, x: float, y: float) -> dict:
        try:
            return self.js(f"at({x}, {y})", 2.0) or {}
        except PageError:
            return {}

    def _down(self, key: dict, again: bool = False) -> None:
        text = key.pop("text", "")
        edit = _EDITS.get(key["key"].lower()) if sys.platform == "darwin" and key["modifiers"] & 4 else None
        self.ask("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", autoRepeat=again, **key,
                 **({"text": text, "unmodifiedText": text} if text else {}), **({"commands": [edit]} if edit else {}))

    # ── The model's ──
    def _find(self, on, do: str = "") -> int:
        """The control `on` means: its number, or its words when they name only one that `do` can be done to:
        "Search" is what the box and the button beside it are both called."""
        said = str(on if on is not None else "").strip()
        if not said:
            raise PageError("Say which control with \"on\": the number in brackets, e.g. 5.")
        m = re.fullmatch(r"\[?#?(\d+)\]?", said)
        if m:
            return int(m.group(1))
        self.js("read()")                                       # numbers whatever is new
        found = self.js(f"named({json.dumps(said)})") or []
        fits = {"type": lambda s: re.match(r"\[\d+ (text box|slider)", s), "choose": lambda s: re.match(r"\[\d+ list", s),
                "click": lambda s: not re.match(r"\[\d+ text box", s)}.get(do)
        if fits and len(found) > 1:
            found = [f for f in found if fits(f[1])] or found
        if len(found) != 1:
            raise PageError(f"Nothing on the page is called “{said}”. Read it again with do: \"read\"." if not found else
                            f"More than one thing is called “{said}”: " + " ".join(s for _, s in found) + ". Say which by its number.")
        return int(found[0][0])

    def _aim(self, on, do: str = "") -> "tuple[int, dict]":
        n = self._find(on, do)
        a = self.js(f"aim({n})") or {}
        if a.get("gone"):
            raise PageError(f"{n} is no longer on the page. Read it again with do: \"read\".")
        called = f"“{a['name']}”" if a.get("name") else f"{a['role']} {n}"
        if a.get("off"):
            raise PageError(f"{called} is switched off, so nothing would happen.")
        if a.get("hidden"):
            raise PageError(f"{called} isn't showing just now. Something may have to be opened first.")
        if a.get("covered"):
            raise PageError(f"{called} is covered by {a['covered']}. Close or finish that first.")
        return n, {**a, "called": called}

    def _press(self, x: float, y: float) -> None:
        self.mark = {"x": round(x), "y": round(y), "n": self.tick}
        self._tell()
        for kind, more in (("mouseMoved", {}), ("mousePressed", {"button": "left", "buttons": 1, "clickCount": 1}), ("mouseReleased", {"button": "left", "clickCount": 1})):
            self.ask("Input.dispatchMouseEvent", type=kind, x=x, y=y, **more)

    def about(self, do: str, on, text: str) -> str:
        """What a call would do, in words for the person: the card that asks, and the line in the pane."""
        name = ""
        if on not in (None, "") and do in ("click", "type", "choose", "press", "hover", "scroll"):
            try:
                name = self.js(f"called({self._find(on, do)})") or str(on)
            except PageError:
                name = str(on)
        short = text if len(text) <= 80 else text[:79] + "…"
        return {"click": f"Click “{name}”", "type": f"Type “{short}”" + (f" into “{name}”" if name else ""), "press": f"Press {short}",
                "choose": f"Choose “{short}” in “{name}”", "answer": f"Answer “{(self.dialog or {}).get('text', '')[:120]}” with “{short}”", "hover": f"Point at “{name}”",
                "scroll": "Scroll", "back": "Go back", "forward": "Go forward", "reload": "Reload", "wait": "Wait", "look": "Look at the page", "watch": "Watch the video",
                "read": "Read the page"}.get(do, do)

    def act(self, do: str, on=None, text: str = "", enter: bool = False) -> str:
        """Do one thing on the page. Answers with a line to add to what is read afterwards."""
        with self.lock:
            self.used = time.monotonic()
            self.acting = self.about(do, on, text) if do not in ("read", "look") else ""
            self._tell()
            try:
                note = self._act(do, on, text, enter)
                if do not in ("read", "look"):
                    self.settle()
                return note or ""
            finally:
                self.acting, self.used = "", time.monotonic()
                self._tell()

    def _act(self, do: str, on, text: str, enter: bool) -> "str | None":
        if self.dialog and do != "answer":
            raise PageError(self.asks())
        if do in ("back", "forward", "reload"):
            return self.move(do)
        if do == "answer":
            return self.answer(text)
        if do == "click":
            _, a = self._aim(on, do)
            if a["tag"] == "SELECT":
                raise PageError("That is a list. Pick from it with do: \"choose\" and the option in \"text\".")
            if a["kind"] == "file":
                raise PageError("A file is added by the person: ask them to, in their own browser.")
            return self._press(a["x"], a["y"])
        if do == "hover":
            _, a = self._aim(on)
            self.mark = {"x": round(a["x"]), "y": round(a["y"]), "n": self.tick}
            self.ask("Input.dispatchMouseEvent", type="mouseMoved", x=a["x"], y=a["y"])
        elif do == "choose":
            n, a = self._aim(on, do)
            if a["tag"] != "SELECT":
                raise PageError("That isn't a list with options of its own. Click it, read what opens, and click the one you want.")
            got = self.js(f"choose({n}, {json.dumps(text)})")
            if got is not True:
                raise PageError(f"There is no “{text}” in it. It has: " + ", ".join(got or []) + ".")
            self.mark = {"x": round(a["x"]), "y": round(a["y"]), "n": self.tick}
        elif do == "type":
            if on in (None, ""):
                self._not_secret()
                self.ask("Input.insertText", text=text)
            else:
                self._type(on, text)
            if enter:
                self._key("Enter")
        elif do == "press":
            if on not in (None, ""):
                n, _a = self._aim(on)
                self.js(f"ready({n})")
            key = _key(text)
            if key["text"] and key["key"] != "Enter":
                self._not_secret()
            self._key(text)
        elif do == "scroll":
            said = text.strip().lower() or "down"
            if on not in (None, ""):
                self._aim(on)
            elif said in ("top", "bottom"):
                self.js(f"to(0, {'0' if said == 'top' else '1e9'})")
            else:
                self.ask("Input.dispatchMouseEvent", type="mouseWheel", x=self.size[0] / 2, y=self.size[1] / 2, deltaX=0,
                         deltaY=(-1 if said == "up" else 1) * self.size[1] * 0.85)
        elif do == "wait":
            return self._wait(text)
        return None

    def _not_secret(self, secret: "bool | None" = None) -> None:
        if where(self.url) != "here" and (self.js("inSecret()") if secret is None else secret):
            raise PageError("A password or card number is typed into a site by the person. Ask them to do it on the page beside the session, and to say when it is done.")

    def _type(self, on, text: str) -> None:
        n, a = self._aim(on, "type")
        self._not_secret(a["secret"])
        if a["kind"] in ("date", "time", "datetime-local", "month", "week", "color", "range"):
            got = self.js(f"fill({n}, {json.dumps(text)})")
            if text and not got:
                raise PageError({"date": "It takes a date as 2026-12-31.", "time": "It takes a time as 18:30.", "datetime-local": "It takes a date and time as 2026-12-31T18:30.",
                                 "month": "It takes a month as 2026-12.", "week": "It takes a week as 2026-W53.", "color": "It takes a colour as #ff8800."}.get(a["kind"], "It takes a number."))
            return
        if not a["editable"]:
            raise PageError(f"{a['called']} isn't something to type in.")
        self._press(a["x"], a["y"])
        self.js(f"ready({n})")
        if text:
            self.ask("Input.insertText", text=text)
        else:
            self._key("Delete")

    def _key(self, said: str) -> None:
        key = _key(said)
        self._down(dict(key))
        key.pop("text")
        self.ask("Input.dispatchKeyEvent", type="keyUp", **key)

    def _wait(self, text: str) -> "str | None":
        if re.fullmatch(r"\d+(\.\d+)?", text.strip() or "1"):
            time.sleep(min(float(text.strip() or 1), 10.0))
            return None
        ends, want = time.monotonic() + 10.0, " ".join(text.lower().split())
        while time.monotonic() < ends:
            if want in " ".join(str(self.js("words()") or "").lower().split()):
                return None
            time.sleep(0.25)
        return f"“{text}” didn't appear within 10 seconds."

    # ── What the model reads ──
    def read(self, find: str = "", since: bool = False, start: int = 0) -> str:
        """The page in words: its text, and each control as [number kind "name"]. With `since`, only what is
        different from the last time when that is the shorter."""
        self.used, self.status = time.monotonic(), 0
        if self.dialog:
            return self.asks()
        if self.failed:
            if not self._may(self.failed, True):
                return f"The site tried to go to {self.failed[:200]}, which a site may not open here. Go back, or open another address."
            return f"{self.failed} didn't open. Try again with do: \"reload\", or open another address."
        r = self.js("read()")
        lines, before, self.status = r["lines"], self.lines, int(r["status"] or 0)
        self.title = r["title"] or self.title
        self.lines = (_origin(r["url"]) + urlsplit(r["url"]).path, lines)
        head = f"{r['title'] or 'No title'} · {r['url']}" + (f" · HTTP {r['status']}" if r["status"] >= 400 else "")
        if r["tall"] > r["high"] + 40:
            head += f" · showing {r['at']} to {r['at'] + r['high']} of {r['tall']} px"
        extra = list(self.notes)
        self.notes.clear()
        if self.touched and since:
            extra.append("The user has also done something on this page since you last looked.")
        self.touched = False
        wrong = [x for x in look._wrong(list(self.said)) if x not in self.told]
        self.said.clear()
        self.told.update(wrong)
        extra += [f"- {x}" for x in wrong]
        if find:
            words = find.lower().split()
            hits = [i for i, x in enumerate(lines) if all(w in x.lower() for w in words)]
            near = sorted({j for i in hits[:30] for j in range(max(0, i - 2), min(len(lines), i + 3))})
            body = "\n".join(lines[j] for j in near) if near else f"“{find}” isn't on the page."
        elif since and before and before[0] == self.lines[0]:
            diff = [x for x in difflib.unified_diff(before[1], lines, lineterm="", n=1) if not x.startswith(("---", "+++", "@@"))]
            changed = "\n".join(diff)
            body = ("Nothing on the page reads differently." if not diff else
                    "What changed (- was, + is now):\n" + changed if len(changed) < 0.6 * sum(len(x) + 1 for x in lines) else _page(lines, 0))
        else:
            body = _page(lines, start)
        return "\n".join([head, *extra, body])

    def picture(self) -> "tuple[str, str]":
        """What shows in the browser just now: (what it is, where the picture is)."""
        if self.dialog:
            raise PageError(self.asks())
        data = base64.b64decode(self.ask("Page.captureScreenshot", 20.0, format="jpeg", quality=80)["data"])
        at = look._folder() / f"{int(time.time() * 1000):x}-page.jpg"
        at.write_bytes(data)
        return f"the page as it shows now, {self.size[0]} px wide", str(at)


def _page(lines: "list[str]", start: int) -> str:
    out, size = [], 0
    for i, x in enumerate(lines[start:], start):
        if size + len(x) > MAX_TEXT and out:
            out.append(f"… {len(lines) - i} more lines. Go on with do: \"read\" and text: \"from {i}\", or look for words with text: \"the words\".")
            break
        out.append(x[:1500])
        size += len(x) + 1
    return "\n".join(out) or "The page has no words."


def _num(v) -> float:
    try:
        n = float(v)
        return n if abs(n) < 1e6 else 0.0
    except (TypeError, ValueError):
        return 0.0


# ── One for each session ─────────────────────────────────────────────────────
_live: "dict[str, Live]" = {}
_lock = threading.Lock()
_starting: "dict[str, threading.Lock]" = {}
_allowed: "dict[str, set[str]]" = {}
_once: "dict[str, str]" = {}
_swept = False


def can() -> bool:
    return look.browser() is not None


def get(session: "str | None") -> "Live | None":
    with _lock:
        live = _live.get(session or "")
    return live if live is not None and not live.dead else None


def open_for(session: str) -> Live:
    """The session's browser, started when it has none. Raises NoBrowser."""
    global _swept
    with _lock:
        if not _swept:
            _swept = True
            threading.Thread(target=_sweep, name="code-browser-sweep", daemon=True).start()
        mine = _starting.setdefault(session, threading.Lock())
    with mine:
        live = get(session)
        if live is not None:
            return live
        live = Live(session)
        live.start()
        with _lock:
            _live[session] = live
            others = sorted((x for x in _live.values() if x is not live and not x.dead), key=lambda x: max(x.used, x.last_seen))
            going = others[:max(0, len(others) - KEPT + 1)]
            if not any(t.name == "code-browser-idle" for t in threading.enumerate()):
                threading.Thread(target=_idle, name="code-browser-idle", daemon=True).start()
        for x in going:
            x.end()
        return live


def close(session: str) -> None:
    with _lock:
        live = _live.pop(session, None)
        _allowed.pop(session, None)
        _once.pop(session, None)
    if live is not None:
        live.end()


def shutdown() -> None:
    with _lock:
        going = list(_live.values())
        _live.clear()
    for live in going:
        live.end()


atexit.register(shutdown)


def _idle() -> None:
    while True:
        time.sleep(20)
        now = time.monotonic()
        with _lock:
            for session in [s for s, x in _live.items() if x.dead]:
                del _live[session]
            going = [s for s, x in _live.items() if not x.watched() and now - max(x.used, x.last_seen) > IDLE_S]
        for session in going:
            close(session)


def _remove(profile: Path) -> None:
    for _ in range(4):                                          # Windows lets go of its files a moment later
        shutil.rmtree(profile, ignore_errors=True)
        if not profile.exists():
            return
        time.sleep(0.25)


def _sweep() -> None:
    """Browsers and profiles a Primnox that ended suddenly left behind. Only its own, by the name of the folder."""
    import psutil
    try:
        for profile in Path(tempfile.gettempdir()).glob(f"{PREFIX}*"):
            try:
                owner = int((profile / "owner").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if psutil.pid_exists(owner):
                continue
            for p in psutil.process_iter(["cmdline"]):
                if f"--user-data-dir={profile}" in (p.info["cmdline"] or []):
                    p.kill()
            _remove(profile)
    except (OSError, psutil.Error):
        log.debug("browser sweep", exc_info=True)


# ── What the person said yes to ──────────────────────────────────────────────
def allowed(session: "str | None", url: str) -> bool:
    return where(url) == "here" or host_of(url) in _allowed.get(session or "", set()) or _once.get(session or "") == host_of(url)


def allow(session: str, host: str, always: bool) -> None:
    """For this session as long as its browser is open; or for the one call that asked."""
    if always:
        _allowed.setdefault(session, set()).add(host)
    else:
        _once[session] = host


def asks(session: "str | None", do: str, on, text: str) -> "tuple[str, str] | None":
    """(what to ask the person, the site it is about) before a call acts on somebody's site, or None."""
    live = get(session)
    if live is None or do not in ACTS or allowed(session, live.url):
        return None
    host = host_of(live.url)
    return f"{live.about(do, on, text)} on {host}, in the browser beside this session?", host


def used_up(session: str) -> None:
    _once.pop(session, None)
