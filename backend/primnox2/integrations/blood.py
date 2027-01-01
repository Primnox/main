"""Blood Browser: a web page as a person sees it, for a chat (the owner's wish of 2027-01-01).

fetch_url reads a page's words without a browser: nothing its scripts draw, and not how it looks. This opens it in a real one, small enough to fetch
when it is first needed (18 MB): https://github.com/context-dot-dev/blood-browser, MIT. Its page comes back as a picture and as the words on it.

Its makers say that nobody has audited it, that its processes are no sandbox, and not to open pages one doesn't trust on a computer with secrets.
The address comes from a model and the page from anybody, so here it runs in an AppContainer of its own (sandbox/appcontainer.py): it can reach the
internet, and neither the person's files, nor this computer's other programs, nor their network. Without that it doesn't run at all. It is started for one page and
ends with it, so no page finds another's cookies. It says who it is and passes no site's check for people.

The version is fixed here with the hash of what npm serves for it, and nothing updates it but a change to these lines."""
from __future__ import annotations

import base64
import ctypes
import hashlib
import io
import json
import logging
import os
import platform
import shutil
import tarfile
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from ..models import parts

log = logging.getLogger("primnox2.integrations.blood")

VERSION = "0.1.14"
SHA512 = "sA9GCHLAxdhoKLe9PYrc0Gk8u18jzzEiS6adkcyhrU4TPs4JxWFfkDlX6NCu3AiKbUh4+bKvJ3MZripkb9SjFQ=="
URL = f"https://registry.npmjs.org/@context-dot-dev/blood-browser-win32-x64/-/blood-browser-win32-x64-{VERSION}.tgz"
EXE = "blood-browser.exe"
# What is taken out of the package, by name: nothing else in it is written anywhere.
TAKEN = {f"package/bin/{EXE}": EXE, "package/LICENSE": "LICENSE", "package/NOTICES.txt": "NOTICES.txt"}
MOST_BYTES = 60 * 1024 * 1024
CONTAINER = ("PrimnoxPageBrowser", "Primnox page browser", "Opens web pages for Primnox")

WIDTH, HEIGHT = 1280, 1600          # a tall window: twice what a laptop shows, and still read without being scaled down
PAGE_S, RUN_S = 30, 45
# Page time that passes after loading, without anybody waiting for it: an intro is over by then. Without it a picture of primnox.tech was of
# its opening, two words on black (2027-01-01). The same on the web: web/pages/server.mjs.
ADVANCE_MS = 6000
AT_ONCE = threading.BoundedSemaphore(2)
_PF_AVX2 = 40

_getting = threading.Lock()
_granted: set[str] = set()

_ABOUT = ("({title: document.title, url: location.href, "
          "height: Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0)})")


class CantLook(RuntimeError):
    """Why there is no picture of the page, as a sentence for the model."""


@dataclass
class Seen:
    title: str
    url: str
    words: str
    picture: bytes                  # a JPEG
    part: int
    parts: int


def can() -> bool:
    """Whether it runs on this computer: 64-bit Windows, and a processor from about 2013 on (AVX2)."""
    if os.name != "nt" or platform.machine().lower() not in ("amd64", "x86_64"):
        return False
    return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(_PF_AVX2))


def _folder() -> Path:
    return parts.folder().parent / "blood-browser" / VERSION


def program() -> Path:
    """Where it is, fetched if it isn't here yet."""
    exe = _folder() / EXE
    with _getting:
        if not exe.is_file():
            _fetch(exe.parent)
    return exe


def _fetch(to: Path) -> None:
    import httpx
    got, body = hashlib.sha512(), io.BytesIO()
    try:
        with httpx.stream("GET", URL, timeout=30, follow_redirects=False) as resp:
            resp.raise_for_status()
            for block in resp.iter_bytes():
                got.update(block)
                body.write(block)
                if body.tell() > MOST_BYTES:
                    raise CantLook("What came instead of the browser is far larger than it should be, so it wasn't used.")
    except httpx.HTTPError as exc:
        raise CantLook("The browser that shows pages couldn't be downloaded (18 MB, once). Check the internet connection.") from exc
    if base64.b64encode(got.digest()).decode() != SHA512:
        raise CantLook("What was downloaded isn't the browser Primnox expects, so it wasn't used.")
    to.parent.mkdir(parents=True, exist_ok=True)
    new = Path(tempfile.mkdtemp(prefix="new-", dir=to.parent))
    try:
        body.seek(0)
        with tarfile.open(fileobj=body, mode="r:gz") as package:
            for inside, name in TAKEN.items():
                with package.extractfile(inside) as src, open(new / name, "wb") as out:
                    shutil.copyfileobj(src, out)
        os.replace(new, to)                                 # whole or not at all
    except (OSError, KeyError, tarfile.TarError) as exc:
        shutil.rmtree(new, ignore_errors=True)
        if not (to / EXE).is_file():                        # not another Primnox that was quicker
            raise CantLook("The browser that shows pages couldn't be put on this computer. Is the disk full?") from exc


def _run(work: Path, arguments: list[str], should_cancel) -> tuple[int | None, str]:
    """Its exit code and what it said, run in its container. No argument holds anything from a model or a page: those are in files."""
    from ..sandbox import appcontainer
    exe = program()
    try:
        sid = appcontainer.sid_of(*CONTAINER)
        if str(exe.parent) not in _granted:
            if not appcontainer.grant(exe.parent, sid, read_only=True):
                raise CantLook("The browser couldn't be closed off from your files, so it wasn't started.")
            _granted.add(str(exe.parent))
        if not appcontainer.grant(work, sid, read_only=False):
            raise CantLook("The browser couldn't be closed off from your files, so it wasn't started.")
        said = work / appcontainer.STDERR_NAME
        shell = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
        line = " ".join([f'"{exe}"', *arguments])
        got = appcontainer.run(work, "", "", timeout_s=RUN_S, memory_mb=1536, disk_mb=200, should_cancel=should_cancel,
                               command=f'"{shell}" /d /c "{line} > "{work / appcontainer.STDOUT_NAME}" 2> "{said}""', sid=sid, internet=True)
    except appcontainer.SandboxUnavailable as exc:
        raise CantLook(f"The browser couldn't be closed off from your files, so it wasn't started ({exc}).") from exc
    if got["cancelled"]:
        raise CantLook("Stopped.")
    if got["timed_out"] or got["hung"]:
        raise CantLook(f"The page wasn't finished within {RUN_S} seconds.")
    return got["exit_code"], got["stderr"]


def look(url: str, part: int = 1, should_cancel=None) -> Seen:
    """The page at a public address (integrations/net.py has checked it), `part` windows down."""
    part = max(1, min(int(part or 1), 40))
    with AT_ONCE, tempfile.TemporaryDirectory(prefix="primnox-page-", ignore_cleanup_errors=True) as made:
        work = Path(made)
        (work / "temp").mkdir()
        (work / "url.txt").write_text(url + "\n", encoding="utf-8")
        (work / "about.js").write_text(_ABOUT, encoding="utf-8")
        arguments = ["render", "--urls-file", "url.txt", "--outputs", "markdown,screenshot,data", "--script", "@about.js", "--no-links", "--no-images",
                     "--format", "jpeg", "--quality", "85", "--viewport", f"{WIDTH}x{HEIGHT}", "--timeout", str(PAGE_S * 1000), "--advance-ms", str(ADVANCE_MS),
                     "--block-private-networks", "-o", "page.json"]
        if part > 1:
            (work / "scroll.json").write_text(json.dumps([{"evaluate": f"window.scrollTo(0, {(part - 1) * HEIGHT})"}, {"delay_ms": 400}]), encoding="utf-8")
            arguments += ["--actions", "@scroll.json"]
        code, said = _run(work, arguments, should_cancel)
        if code != 0:
            raise CantLook(_why(code, said))
        try:
            page = json.loads((work / "page.json").read_text(encoding="utf-8"))
            about = page.get("data") or {}
            height = int(about.get("height") or 0)
            return Seen(title=str(about.get("title") or "").strip(), url=str(about.get("url") or url), words=str(page.get("markdown") or "").strip(),
                        picture=base64.b64decode(page["screenshot"]["base64"]), part=part, parts=max(1, -(-height // HEIGHT)))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise CantLook("The browser opened the page, but what it gave back couldn't be read.") from exc


_WHYS = (("blocked", "It leads to an address on a private network, which isn't opened."), ("dns_failed", "There is no site at that address."),
         ("tls_failed", "The site's certificate isn't valid, so it wasn't opened."), ("connect_failed", "The site didn't answer."),
         ("http_status", "The site answered with an error instead of a page."), ("too_large", "The page is too large."), ("timeout", "The page took too long."))


def _why(code: "int | None", said: str) -> str:
    log.info("blood browser ended with %s: %s", code, (said or "").strip()[-400:])
    low = (said or "").lower()
    for sign, words in _WHYS:
        if sign in low:
            return words
    return "The page took too long." if code == 5 else "The browser couldn't show that page."
