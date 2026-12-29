"""See the page: a web page a Code session made, shown to the person who asked for it.

"Make a page for my shop" ended with files in a folder and nothing to look at, unless the model happened to
start a server, which it then had to ask for. A page of plain HTML, CSS and JavaScript needs none of that:
this gives its folder an address, and the pane beside the session opens it (SessionExtras.tsx).

The page's scripts are the project's, not Primnox's, so it never shares an address with the service: each
folder has a port of its own, and app.py refuses every origin but the interface's. What the port gives out
is as little as a page needs:
- only to this computer, and only under its own address (Host), so a name that leads here is not enough;
- only reading, only files of the kinds a page is made of, never one that starts with a dot or holds a key;
- only inside the folder, links included;
- and to its own page alone (Cross-Origin-Resource-Policy): another site open on this PC can't load them."""
from __future__ import annotations

import logging
import re
import shutil
import threading
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import project

log = logging.getLogger("primnox2.coding.site")

# Written out, and not asked of `mimetypes`: on Windows that reads the registry, where some installers
# leave .js as text/plain, and a browser then refuses to run it.
TYPES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json",
    ".webmanifest": "application/manifest+json", ".map": "application/json", ".wasm": "application/wasm",
    ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8", ".xml": "application/xml",
    ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".avif": "image/avif", ".ico": "image/x-icon", ".bmp": "image/bmp",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4",
    ".mp4": "video/mp4", ".webm": "video/webm", ".pdf": "application/pdf",
    ".glb": "model/gltf-binary", ".gltf": "model/gltf+json",
}
# A page asks for data.json, not for these.
_PRIVATE = re.compile(r"secret|credential|password|private[-_]?key|service[-_]?account|adminsdk|^tokens?$", re.I)
_KEY = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY")
_WORDS = (".json", ".txt", ".csv", ".xml")
KEPT = 6            # folders with an address at once; the one used longest ago gives its up

_sites: "OrderedDict[str, _Site]" = OrderedDict()
_lock = threading.Lock()


class NotAPage(ValueError):
    """Why it can't be shown, as a sentence for the person."""


def _file(root: Path, asked: str) -> "Path | None":
    """The file behind an address, or None: missing, outside, hidden, or no part of a page."""
    rel = unquote(urlsplit(asked).path).lstrip("/")
    if "\x00" in rel or "\\" in rel or ":" in rel or any(part.startswith(".") for part in rel.split("/") if part):
        return None
    try:
        at = project._inside(root, rel) if rel else root.resolve()
        if at.is_dir():
            at = project._inside(root, f"{rel.rstrip('/')}/index.html".lstrip("/"))
        # Asked again of where it really is: a link inside the folder may lead to a hidden file of it.
        real = at.relative_to(root.resolve())
        if any(part.startswith(".") for part in real.parts) or at.suffix.lower() not in TYPES or not at.is_file():
            return None
    except (project.PathError, OSError, ValueError):
        return None
    if at.suffix.lower() in _WORDS and (_PRIVATE.search(at.stem) or _holds_a_key(at)):
        return None
    return at


def _holds_a_key(at: Path) -> bool:
    try:
        with at.open("rb") as f:
            return bool(_KEY.search(f.read(64_000)))
    except OSError:
        return True


def _part(asked: "str | None", size: int) -> "tuple[int, int] | None":
    """The first and last byte of the one part of a file that is asked for; None: all of it. Without this a video on
    a page can't be moved along: the browser goes back to its beginning (2026-12-29)."""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", (asked or "").strip())
    if not m or not (m[1] or m[2]) or not size:
        return None
    first, last = (int(m[1]), min(int(m[2] or size - 1), size - 1)) if m[1] else (max(0, size - int(m[2])), size - 1)
    return (first, last) if first <= last else None


class _Handler(BaseHTTPRequestHandler):
    server: "_Site"
    timeout = 20

    def do_GET(self) -> None:  # noqa: N802 - http.server's name
        self._answer(True)

    def do_HEAD(self) -> None:  # noqa: N802
        self._answer(False)

    def _answer(self, body: bool) -> None:
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self._say(403, body)
        bare = urlsplit(self.path).path
        # "/style.css" in public/index.html means the one in public, as it will where the page is put online.
        at = _file(self.server.root, self.path) or next(
            (found for home in list(self.server.homes) if (found := _file(self.server.root, f"{quote(home)}{bare}"))), None)
        if at is None:
            return self._say(404, body)
        # "/shop" for a folder: what the page links to beside it would be looked for beside "shop".
        if at.name == "index.html" and not bare.endswith(("/", "index.html")):
            self.send_response(301)
            self.send_header("Location", f"/{quote(unquote(bare).strip('/'))}/")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        try:
            with at.open("rb") as f:
                size = at.stat().st_size
                part = _part(self.headers.get("Range"), size)
                if part is None:
                    self.send_response(200)
                    self.send_header("Accept-Ranges", "bytes")
                    self._heads(TYPES[at.suffix.lower()], size)
                    if body:
                        shutil.copyfileobj(f, self.wfile)
                    return
                first, last = part
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
                self._heads(TYPES[at.suffix.lower()], last - first + 1)
                f.seek(first)
                left = last - first + 1 if body else 0
                while left > 0 and (some := f.read(min(left, 1 << 16))):
                    self.wfile.write(some)
                    left -= len(some)
        except OSError:
            self.close_connection = True      # the page went away, or the file did: nothing to tell anybody

    def _heads(self, kind: str, size: int) -> None:
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")          # it is being worked on: always the newest
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()

    def _say(self, code: int, body: bool) -> None:
        words = b"There is nothing at this address in the project."
        self.send_response(code)
        self._heads("text/plain; charset=utf-8", len(words))
        if body:
            self.wfile.write(words)

    def log_message(self, *_args) -> None:
        pass


class _Site(ThreadingHTTPServer):
    daemon_threads = True
    # Windows lets a second program take a port that is "reused" while it is in use.
    allow_reuse_address = False

    def __init__(self, root: Path) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.root = root
        self.homes: set[str] = set()        # folders of the pages opened, from the root
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.5}, name="code-site", daemon=True).start()

    def handle_error(self, _request, _client) -> None:
        log.debug("a page's request failed", exc_info=True)

    def stop(self) -> None:
        self.shutdown()
        self.server_close()


def address(folder: Path, page: str) -> str:
    """Where the page is open, starting its folder's address when it has none."""
    root = folder.resolve()
    rel = page.replace("\\", "/").lstrip("/")
    at = _file(root, quote(rel))
    if at is None or at.suffix.lower() not in (".html", ".htm"):
        raise NotAPage("That page is no longer in the project. It may have been moved or renamed.")
    _runs_as_it_is(at)
    # A session on the whole home folder, or a disk: its pages get at their own folder and no further.
    if root == Path.home().resolve() or root == root.parent:
        root = at.parent
    gone = None
    with _lock:
        site = _sites.pop(str(root), None) or _Site(root)
        _sites[str(root)] = site
        if at.parent != root:
            site.homes.add(at.parent.relative_to(root).as_posix())
        if len(_sites) > KEPT:
            _, gone = _sites.popitem(last=False)
    if gone:
        gone.stop()
    return f"http://127.0.0.1:{site.server_address[1]}/{quote(at.relative_to(root).as_posix())}"


def _runs_as_it_is(at: Path) -> None:
    """Refuses a page only a running project can show: it would open blank, and look broken."""
    with at.open("rb") as f:
        text = f.read(400_000).decode("utf-8", "replace")
    if re.search(r"""<script[^>]+src\s*=\s*["'][^"']+\.(tsx?|jsx|vue|svelte)\b""", text, re.I) or re.search(r"\{%.{1,200}?%\}|<\?php", text, re.S):
        raise NotAPage("This page needs its project running. Ask Primnox to start the project, and it opens here.")


def shutdown() -> None:
    with _lock:
        sites = list(_sites.values())
        _sites.clear()
    for site in sites:
        site.stop()
