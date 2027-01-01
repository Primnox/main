"""What a page a Code session built looks like: pictures for the model, and what can be measured.

code_browser gave the model a page's words and nothing else. Measured 2026-12-22, three pages by Primnox
and by Claude Code on one model, scored without knowing whose was whose: Claude Code's looked better all
three times, and one of Primnox's had the first row of a table fallen apart, which its words don't show.

The browser is the one already on the computer (Edge on every Windows PC), started without a window and
with a profile of its own that is thrown away, so it has none of the person's cookies or sign-ins. Only
pages on this computer are looked at (tools.py _browser decides)."""
from __future__ import annotations

import base64
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.coding.look")

WIDE, PHONE = (1360, 900), (390, 844)
SLICE = 1500                # what a model is shown without it being scaled down (some providers do past 1568)
WIDE_SLICES, PHONE_SLICES = 2, 3
STOPS, STOP_S = 4, 1.1          # of a page that plays as it is scrolled, and how long each scene gets to settle
LOAD_S, SETTLE_S, ALL_S = 12.0, 0.9, 40.0
KEEP_S = 24 * 3600

_NAMES = ("microsoft-edge", "microsoft-edge-stable", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
          "brave-browser", "msedge", "chrome")
_MAC = ("Microsoft Edge", "Google Chrome", "Chromium", "Brave Browser")


def browser() -> "str | None":
    """The browser to look with, or None."""
    asked = os.environ.get("PRIMNOX2_BROWSER")
    if asked:
        return asked if Path(asked).is_file() else None
    if os.name == "nt":
        for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            root = os.environ.get(base)
            for at in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                       r"BraveSoftware\Brave-Browser\Application\brave.exe"):
                if root and (Path(root) / at).is_file():
                    return str(Path(root) / at)
    if sys.platform == "darwin":
        for name in _MAC:
            at = Path(f"/Applications/{name}.app/Contents/MacOS/{name}")
            if at.is_file():
                return str(at)
    return next((found for name in _NAMES if (found := shutil.which(name))), None)


class _Page:
    """One tab, spoken to over the browser's own debugging socket."""

    def __init__(self, socket) -> None:
        self.ws, self.n, self.session, self.events = socket, 0, None, []

    def _take(self, until: float) -> dict:
        return json.loads(self.ws.recv(timeout=max(0.05, until - time.monotonic())))

    def ask(self, method: str, wait: float = 15.0, **params) -> dict:
        self.n += 1
        at = self.n
        self.ws.send(json.dumps({"id": at, "method": method, "params": params,
                                 **({"sessionId": self.session} if self.session else {})}))
        until = time.monotonic() + wait
        while True:
            m = self._take(until)
            if m.get("id") == at:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error'].get('message')}")
                return m.get("result") or {}
            if "method" in m:
                self.events.append(m)

    def wait_for(self, method: str, seconds: float) -> bool:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            if any(e["method"] == method for e in self.events):
                return True
            try:
                m = self._take(until)
            except TimeoutError:
                return False
            if "method" in m:
                self.events.append(m)
        return False

    def run(self, script: str, wait: float = 15.0):
        r = self.ask("Runtime.evaluate", wait, expression=script, awaitPromise=True, returnByValue=True)
        return (r.get("result") or {}).get("value")


# Things appear as they are scrolled to; without this the picture has blank bands where they will be.
_SCROLL = """(async () => { const h = () => document.documentElement.scrollHeight, to = y => scrollTo({top: y, behavior: 'instant'});
for (let y = 0; y < Math.min(h(), 9000); y += 500) { to(y); await new Promise(r => setTimeout(r, 90)); }
to(0); await new Promise(r => setTimeout(r, 500)); return h(); })()"""

# A page whose picture depends on how far it is scrolled: a scene that fills the screen and stays there while the page moves under
# it, or a part of its own that scrolls while the page itself doesn't. One tall picture shows such a page wrongly. 2026-12-30: an
# ice block in three.js behind a page of 6,000 px. Everything under the first screen was black in the pictures, and the model that
# had built the second scene and the particles never saw them. How far there is to scroll, or 0 for an ordinary page.
_PLAYS = r"""(() => { const W = innerWidth, H = innerHeight, doc = document.scrollingElement || document.documentElement, all = [...document.body.querySelectorAll('*')].slice(0, 6000);
const fills = (e, w, h) => { const r = e.getBoundingClientRect(); return r.width >= W * w && r.height >= H * h; };
const paints = e => { const s = getComputedStyle(e); if (s.visibility === 'hidden' || +s.opacity < .1) return false; const c = s.backgroundColor.match(/[\d.]+/g) || [];
  return /^(CANVAS|VIDEO|IMG|IFRAME|svg)$/.test(e.tagName) || s.backgroundImage !== 'none' || c.length === 3 || +c[3] > .02 || [...e.querySelectorAll('canvas,video,img')].some(x => fills(x, .6, .5)); };
window.__pnxScroller = doc; const far = doc.scrollHeight - H;
if (far > H * .3) return all.some(e => { const s = getComputedStyle(e); return fills(e, .8, .6) && (s.position === 'fixed' || s.position === 'sticky' && e.parentElement.getBoundingClientRect().height > e.getBoundingClientRect().height * 1.5) && paints(e); }) ? far : 0;
const own = all.filter(e => /(auto|scroll)/.test(getComputedStyle(e).overflowY) && fills(e, .5, .6) && e.scrollHeight - e.clientHeight > H * .3).sort((a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight)[0];
if (!own) return 0; window.__pnxScroller = own; return own.scrollHeight - own.clientHeight; })()"""

# What a ruler finds. Each line names the element, so that it can be found in the source.
_MEASURE = r"""(() => {
const W = innerWidth, phone = W < 600, out = [], all = [...document.body.querySelectorAll('*')].slice(0, 6000);
const css = new Map(), S = e => css.get(e) || (css.set(e, getComputedStyle(e)), css.get(e));
const shown = e => { const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return false;
  if (e.checkVisibility && !e.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return false;   // a closed <details> too
  for (let p = e; p && p !== document.documentElement; p = p.parentElement) { const s = S(p); if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity < .1) return false; } return true; };
const say = e => { const t = (e.getAttribute('aria-label') || e.innerText || '').trim().replace(/\s+/g, ' ').slice(0, 36);
  return '<' + e.tagName.toLowerCase() + (e.id ? '#' + e.id : typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/)[0] : '') + '>' + (t ? ' "' + t + '"' : ''); };
const add = (what, list, most = 3) => { if (list.length) out.push(what + ': ' + list.slice(0, most).join('; ') + (list.length > most ? ' and ' + (list.length - most) + ' more' : '')); };
const scroller = e => { for (let p = e.parentElement; p; p = p.parentElement) if (/(auto|scroll|hidden|clip)/.test(S(p).overflowX) && p !== document.body && p !== document.documentElement) return true; return false; };
if (!document.querySelector('meta[name=viewport]')) out.push('No <meta name="viewport">: a phone shows the whole page shrunk');
if (document.documentElement.scrollWidth > W + 1) add('The page scrolls sideways (' + document.documentElement.scrollWidth + ' px wide at ' + W + ')', all.filter(e => shown(e) && e.getBoundingClientRect().right > W + 2 && !scroller(e)).map(say));
const every = all.filter(e => !/^(SCRIPT|STYLE|OPTION|TITLE|TEXT|TSPAN)$/i.test(e.tagName) && !e.closest('svg') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim().length > 1) && shown(e));
const box = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
// Whether its text can be seen at all: a closed answer in a list of questions is there, in a box of no height.
const open = e => { const t = box(e); let a = t.top, b = t.bottom; for (let p = e; p && p !== document.body; p = p.parentElement) if (S(p).overflowY !== 'visible') { const r = p.getBoundingClientRect(); a = Math.max(a, r.top); b = Math.min(b, r.bottom); } return b - a > .4 * t.height; };
add('Text cut off by its box', every.filter(e => { const s = S(e); return /(hidden|clip)/.test(s.overflowX) && s.textOverflow !== 'ellipsis' && !+s.webkitLineClamp && e.scrollWidth > e.clientWidth + 3 && e.clientWidth > 4; }).map(say));
add('Text spilling out of its control', every.filter(open).filter(e => { const c = e.closest('button,a,td,th,label,[role=button]'); if (!c || !shown(c)) return false; const t = box(e), b = c.getBoundingClientRect(); return S(c).display !== 'inline' && (t.right > b.right + 4 || t.left < b.left - 4); }).map(say));
const leaf = every.filter(open), boxes = leaf.slice(0, 700).map(e => [e, box(e)]).filter(([, r]) => r.width > 4 && r.height > 4), laps = [];
for (let i = 0; i < boxes.length && laps.length < 8; i++) for (let j = i + 1; j < boxes.length; j++) { const [a, p] = boxes[i], [b, q] = boxes[j]; if (a.contains(b) || b.contains(a)) continue;
  const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
  if (w > 6 && h > 6 && w * h > .3 * Math.min(p.width * p.height, q.width * q.height) && S(a).position !== 'fixed' && S(b).position !== 'fixed' && !a.closest('header,nav,dialog,[aria-hidden=true]') && !b.closest('header,nav,dialog,[aria-hidden=true]')) laps.push(say(a) + ' and ' + say(b)); }
add('Text on top of other text', laps);
add('A table row that is not laid out as one (its cells no longer line up)', all.filter(e => e.tagName === 'TR' && shown(e) && !/^table-row$/.test(S(e).display) && [...e.parentElement.children].some(o => o !== e && S(o).display === 'table-row')).map(say));
const odd = []; for (const p of all) { const k = [...p.children].filter(shown); if (k.length < 4 || new Set(k.map(e => e.tagName)).size > 1 || new Set(k.map(e => e.childElementCount)).size > 1 || !k[0].childElementCount) continue;
  const h = k.map(e => e.getBoundingClientRect().height), m = [...h].sort((a, b) => a - b)[h.length >> 1]; k.forEach((e, i) => { if (h[i] > 2.2 * m && h[i] - m > 40 && !e.querySelector('[aria-expanded=true],details[open]') && !e.matches('details[open]')) odd.push(say(e) + ' is ' + Math.round(h[i]) + ' px tall, the others ' + Math.round(m)); }); }
add('One of a row of like things is a different size', odd);
const rgb = c => { const m = c.match(/[\d.]+/g); return m ? [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] : null; };
const lum = c => { const f = v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
const under = e => { for (let p = e; p; p = p.parentElement) { const s = S(p); if (s.backgroundImage !== 'none' || s.backdropFilter && s.backdropFilter !== 'none') return null; const c = rgb(s.backgroundColor); if (c && c[3] > .98) return c; if (c && c[3] > .02) return null; if (/(absolute|fixed)/.test(s.position)) return null; } return [255, 255, 255, 1]; };
const faint = []; for (const e of leaf) { const s = S(e), c = rgb(s.color); if (!/^rgb/.test(s.color) || !c || c[3] < .98 || s.webkitTextFillColor !== s.color || e.disabled || e.closest('[disabled],[aria-disabled=true]')) continue; const b = under(e); if (!b) continue;
  const x = lum(c), y = lum(b), r = (Math.max(x, y) + .05) / (Math.min(x, y) + .05), z = parseFloat(s.fontSize), big = z >= 24 || z >= 18.6 && +s.fontWeight >= 700; if (r < (big ? 3 : 4.5)) faint.push([r, say(e) + ' ' + r.toFixed(1) + ':1']); }
add('Text too faint for its background (4.5:1 is the least, 3:1 when large)', faint.sort((a, b) => a[0] - b[0]).map(x => x[1]));
add('Text under 12 px', [...new Set(leaf.filter(e => parseFloat(S(e).fontSize) < 11.6).map(e => say(e) + ' ' + +parseFloat(S(e).fontSize).toFixed(1) + ' px'))]);
add('Pictures that did not load', [...document.images].filter(i => i.complete && !i.naturalWidth && shown(i)).map(i => i.getAttribute('src')?.slice(0, 60)));
const press = all.filter(e => e.matches('button,a[href],[role=button],input[type=submit]') && shown(e));
add('Buttons and links with no name', press.filter(e => !(e.innerText || '').trim() && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby') && !e.title && !e.value && !e.querySelector('img[alt]:not([alt=""]),svg title')).map(say));
if (!phone) add('Links that go nowhere', press.filter(e => e.tagName === 'A' && /^(#|javascript:.*)?$/.test(e.getAttribute('href'))).map(say));
if (phone) add('Too small to press with a finger (under 24 px)', press.filter(e => { const r = e.getBoundingClientRect(); return S(e).display !== 'inline' && Math.min(r.width, r.height) < 24; }).map(say));
return out; })()"""


def _wrong(events: list) -> list[str]:
    """Script errors and files that didn't arrive, from what the page reported."""
    said = []
    for e in events:
        p = e.get("params") or {}
        if e["method"] == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails") or {}
            what = (d.get("exception") or {}).get("description") or d.get("text") or ""
            said.append(f"Script error at line {int(d.get('lineNumber') or 0) + 1}: {what.splitlines()[0][:200] if what else 'unknown'}")
        elif e["method"] == "Runtime.consoleAPICalled" and p.get("type") == "error":
            said.append("console.error: " + " ".join(str(a.get("value") or a.get("description") or "") for a in p.get("args") or [])[:200])
        elif e["method"] == "Log.entryAdded" and (p.get("entry") or {}).get("level") == "error":
            entry = p["entry"]
            if "favicon" not in (entry.get("url") or ""):
                said.append(f"{entry.get('text', '')[:140]} {entry.get('url') or ''}"[:240].strip())
    return list(dict.fromkeys(said))[:6]


def _shot(page: _Page, y: int, width: int, height: int) -> bytes:
    r = page.ask("Page.captureScreenshot", 20.0, format="jpeg", quality=78, captureBeyondViewport=True,
                 clip={"x": 0, "y": y, "width": width, "height": height, "scale": 1})
    return base64.b64decode(r["data"])


def _stops(page: _Page, far: int, height: int) -> "list[tuple[int, bytes]]":
    """The screen at up to STOPS places from top to end, each as it looks once it has settled there."""
    n = max(2, min(STOPS, -(-(far + height) // height)))
    shots = []
    for i in range(n):
        y = round(far * i / (n - 1))
        page.run(f"__pnxScroller.scrollTo({{top: {y}, behavior: 'instant'}})")
        time.sleep(STOP_S)
        r = page.ask("Page.captureScreenshot", 20.0, format="jpeg", quality=78)
        shots.append((y, base64.b64decode(r["data"])))
    page.run("__pnxScroller.scrollTo({top: 0, behavior: 'instant'})")
    return shots


def _beside(slices: "list[bytes]") -> bytes:
    """A tall phone page as columns, read left to right: in one strip it would be scaled past reading."""
    if len(slices) == 1:
        return slices[0]
    from PIL import Image
    ims = [Image.open(io.BytesIO(s)).convert("RGB") for s in slices]
    sheet = Image.new("RGB", (sum(i.width for i in ims) + 24 * (len(ims) - 1), max(i.height for i in ims)), (128, 128, 128))
    x = 0
    for i in ims:
        sheet.paste(i, (x, 0))
        x += i.width + 24
    out = io.BytesIO()
    sheet.save(out, format="JPEG", quality=78)
    return out.getvalue()


def _folder() -> Path:
    from .. import paths
    at = paths.root() / "cache" / "looks"
    at.mkdir(parents=True, exist_ok=True)
    for old in at.glob("*.jpg"):
        try:
            if time.time() - old.stat().st_mtime > KEEP_S:
                old.unlink()
        except OSError:
            pass
    return at


def _socket_address(profile: Path, proc: subprocess.Popen) -> str:
    until = time.monotonic() + 15
    note = profile / "DevToolsActivePort"
    while time.monotonic() < until and proc.poll() is None:
        try:
            port, path = note.read_text(encoding="utf-8").split("\n")[:2]
            return f"ws://127.0.0.1:{int(port)}{path.strip()}"
        except (OSError, ValueError):
            time.sleep(0.05)
    raise RuntimeError("the browser did not start")


def start(exe: str, profile: Path, *more: str) -> subprocess.Popen:
    """The browser without a window, with nothing of the person's in it: here for a picture, and in
    browser.py for the page beside a session."""
    args = [exe, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
            "--disable-extensions", "--disable-sync", "--disable-background-networking", "--disable-component-update", "--mute-audio", *more]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args.append("--no-sandbox")             # it refuses to start as root otherwise
    return subprocess.Popen([*args, "about:blank"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=child_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def remove(profile: Path) -> None:
    """The profile of a browser that has just been ended. Windows lets go of its files a moment later: removed once, one was
    left on the disk after every look (2026-12-30)."""
    for _ in range(12):
        shutil.rmtree(profile, ignore_errors=True)
        if not profile.exists():
            return
        time.sleep(0.25)
    log.warning("a browser's profile could not be removed: %s", profile)


def look(url: str) -> "dict | None":
    """{"pictures": [(what it shows, path)], "wide": [...], "phone": [...], "errors": [...]}, or None when
    there is no browser here or it wouldn't. "plays": how far there is to scroll on a page that changes with it. Never raises: the page's words are still an answer."""
    exe = browser()
    if exe is None:
        return None
    from websockets.sync.client import connect

    from .background import kill_tree
    profile = Path(tempfile.mkdtemp(prefix="primnox-look-"))
    proc = start(exe, profile, "--hide-scrollbars", "--force-device-scale-factor=1")
    ends = time.monotonic() + ALL_S
    found: dict = {"pictures": [], "wide": [], "phone": [], "errors": []}
    try:
        with connect(_socket_address(profile, proc), max_size=None, open_timeout=10) as ws:
            page = _Page(ws)
            target = page.ask("Target.createTarget", url="about:blank")["targetId"]
            page.session = page.ask("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
            for domain in ("Page", "Runtime", "Log"):
                page.ask(f"{domain}.enable")
            stamp = f"{int(time.time() * 1000):x}"
            for kind, (width, height), slices in (("wide", WIDE, WIDE_SLICES), ("phone", PHONE, PHONE_SLICES)):
                if time.monotonic() > ends:
                    break
                page.events.clear()
                page.ask("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=kind == "phone")
                page.ask("Page.navigate", LOAD_S, url=url)
                page.wait_for("Page.loadEventFired", LOAD_S)
                time.sleep(SETTLE_S)
                tall = int(page.run(_SCROLL) or height)
                found[kind] = [str(x) for x in page.run(_MEASURE) or []]
                if kind == "wide":
                    found["errors"] = _wrong(page.events)
                far = int(page.run(_PLAYS) or 0)
                if far:
                    stops = _stops(page, far, height)
                    shots, froms = [s for _, s in stops], [f"scrolled {round(100 * y / far)}% of the way" for y, _ in stops]
                    found["plays"] = far
                else:
                    shots = [_shot(page, y, width, min(SLICE, max(tall, height) - y))
                             for y in range(0, min(max(tall, height), SLICE * slices), SLICE) if max(tall, height) - y > 40]
                    froms = [f"from {n * SLICE} px down" for n in range(len(shots))]
                for n, data in enumerate(shots if kind == "wide" else [_beside(shots)]):
                    at = _folder() / f"{stamp}-{kind}-{n + 1}.jpg"
                    at.write_bytes(data)
                    says = (f"desktop, {width} px wide, {froms[n]}" if kind == "wide" else
                            f"phone, {width} px wide" + (f", {', '.join(froms)}, side by side" if far else ", in columns from left to right" if len(shots) > 1 else ""))
                    found["pictures"].append((says, str(at)))
                found[f"{kind}_height"] = tall
    except Exception as exc:                                    # noqa: BLE001 - the words are still an answer
        log.warning("could not look at %s: %s: %s", url, type(exc).__name__, exc)
        if not found["pictures"]:
            return None
    finally:
        kill_tree(proc)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        remove(profile)
    return found
