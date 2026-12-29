"""The small models Primnox reads, each at one fixed version.

They were asked for by name alone, which means whatever is there on the day. Whoever
got hold of one of those pages could have changed what the Privacy Mirror hides, on
every computer that hadn't fetched it yet. A version is a commit's hash, so what it
names can't be changed. Safetensors only: the other format can carry code. (The one that
hears is whisper.cpp's own, numbers and words as well.)

They are fetched from Primnox's own downloads on Cloudflare, and from Hugging Face when
those don't answer: the two that search memory and the one that hears (hearing.py) the first
time they are needed, the Privacy Mirror's by Primnox Setup or as Primnox opens (mirror.fetch_ahead), if the person
wants it (parts.py). Whichever place gives a file, it is used only when its SHA-256 is the
one in files.json. The installer reads the same list (installer/src/).

To move to a newer one, look at what changed on its page, write its version there, empty
its hashes and run scripts/release/copy_models.py (docs/releasing.md).
"""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import logging
import os
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterator

from . import parts

log = logging.getLogger("primnox2.models.hub")

_LIST = json.loads((Path(__file__).parent / "files.json").read_text(encoding="utf-8"))

# Primnox's own copies (web/downloads/, docs/releasing.md): <name>/<version>/<file>.
CLOUDFLARE: str = _LIST["cloudflare"]

# The Privacy Mirror's name finder (privacy/mirror.py, scripts/pii_model.py). Ours is packed to half
# its size (backend/fetch_pii_model.py), so it has hashes of its own; Hugging Face has the original.
[(MIRROR, _MIRROR)] = _LIST["mirror"].items()

# Which tools a message needs (tools/retrieval.py), and memory search (memory/embeddings.py).
VERSIONS: "dict[str, str]" = {name: said["version"] for part in ("memory", "hearing", "mirror") for name, said in _LIST[part].items()}

# What is said in a video (hearing.py): one file.
[(HEARING, _HEARING)] = _LIST["hearing"].items()
[HEARING_FILE] = _HEARING["files"]

# What each file has to be, whoever gives it. "" is a hash not written yet: such a file is
# refused like a wrong one, and tests/test_model_downloads.py fails until it is there.
SHA256: "dict[str, dict[str, str]]" = {
    name: {f: about["sha256"] for f, about in said["files"].items()} for name, said in {**_LIST["memory"], **_LIST["hearing"]}.items()}
MIRROR_PACKED: "dict[str, str]" = {f: about["sha256"] for f, about in _MIRROR["files"].items()}
MIRROR_ORIGINAL: "dict[str, str]" = {f: about["sha256"] for f, about in _MIRROR["original"].items()}
MEMORY_BYTES: int = sum(about["bytes"] for said in _LIST["memory"].values() for about in said["files"].values())
MIRROR_BYTES: int = sum(about["bytes"] for about in _MIRROR["files"].values()) or 377_000_000

# A place that says nothing for this long is given up on.
_SILENCE_S = 20
# Fewer bytes a second than this is a crawl. On 2026-12-28 the Mirror's model came at 0.04 MB/s over one
# connection and at 8 over the next, so a crawling one is dropped and a new one carries on from there
# (installer/src/fetch.rs does the same).
_CRAWL = 1_000_000
# How long a crawl is watched first. Twice as long from the second on, and no longer: where one connection in
# six is fast, doubling each time waited minutes for it (2026-12-29). As short again once one is fast.
_PATIENCE_S = 5.0
# A connection that breaks off is followed by another after this pause, until so many in a row bring nothing.
_PAUSE_S, _TRIES = 1.0, 4
# The largest is 368 MB. Without an end, a server could fill the disk before the hash is looked at.
_MOST_BYTES = 600_000_000


class NotWanted(RuntimeError):
    """The person chose to go without these models (parts.py)."""


class WrongFile(ValueError):
    """What came is not the file whose hash is written here."""


def load(cls: Any, name: str, **kw) -> Any:
    """`cls.from_pretrained(name)` at its fixed version. A folder on this computer
    (the copy in the installer) has none and is read as it is."""
    read: Callable[..., Any] = cls.from_pretrained
    if "Tokenizer" not in getattr(cls, "__name__", ""):
        kw["use_safetensors"] = True
    version = VERSIONS.get(name)
    if version is None:
        return read(name, **kw)
    try:
        return read(name, revision=version, **kw)
    except OSError:
        # No connection. A computer that fetched it before versions were fixed has a
        # copy under another hash, and that one served it well until now.
        return read(name, local_files_only=True, **kw)


def file(name: str, filename: str) -> str:
    """Where one file of `name` is on this computer, at its fixed version; fetched the first time."""
    if name in _LIST["memory"] and parts.declined("memory"):
        raise NotWanted("the memory search models were turned down")
    want = SHA256.get(name, {}).get(filename)
    if not want:
        raise WrongFile(f"no SHA-256 is written for {filename} of {name}, so it can't be checked")

    ours = parts.folder() / name / VERSIONS[name] / filename
    if _is(ours, want):
        return str(ours)
    # Fetched from Hugging Face by an earlier Primnox: right is right, wherever it lies.
    if there := _already_here(name, filename, want):
        return there
    try:
        _fetch(f"{CLOUDFLARE}/{name}/{VERSIONS[name]}/{filename}", ours, want)
        return str(ours)
    except (OSError, ValueError) as exc:
        log.warning("%s of %s did not come from Cloudflare (%s: %s); asking Hugging Face", filename, name, type(exc).__name__, exc)
    found = _from_hugging_face(name, filename)
    if not _is(Path(found), want):
        raise WrongFile(f"{filename} of {name} is not the file Primnox knows, so it was not used")
    return found


def mirror_folder(tell: "Callable[[int], None] | None" = None) -> str:
    """The folder with the Privacy Mirror's model, fetched if it isn't here. `tell`: the bytes that have come so far."""
    ours = parts.folder() / MIRROR / _MIRROR["packed"]
    came = 0

    def more(size: int) -> None:
        nonlocal came
        came += size
        if tell is not None:
            tell(came)

    try:
        for filename, want in MIRROR_PACKED.items():
            if not want:
                raise WrongFile(f"no SHA-256 is written for the packed {filename}, so it can't be checked")
            if not _is(ours / filename, want):
                _fetch(f"{CLOUDFLARE}/{MIRROR}/{_MIRROR['packed']}/{filename}", ours / filename, want, more)
        return str(ours)
    except (OSError, ValueError) as exc:
        log.warning("the Privacy Mirror's model did not come from Cloudflare (%s: %s); asking Hugging Face", type(exc).__name__, exc)
    found = ""
    for filename, want in MIRROR_ORIGINAL.items():
        if not want:
            raise WrongFile(f"no SHA-256 is written for {filename} of {MIRROR}, so it can't be checked")
        found = _already_here(MIRROR, filename, want) or _from_hugging_face(MIRROR, filename)
        if not _is(Path(found), want):
            raise WrongFile(f"{filename} of {MIRROR} is not the file Primnox knows, so it was not used")
    return str(Path(found).parent)


def _is(path: Path, want: str) -> bool:
    """Whether the file there has this hash. Read each time it is loaded: under a second for the largest."""
    try:
        with open(path, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest() == want
    except OSError:
        return False


def _blocks(url: str) -> "Iterator[bytes | None]":
    """What `url` gives, over as many connections as it takes. None: it begins again, and what came so far is to be thrown away."""
    came, whole, patience, resumes, fruitless = 0, None, _PATIENCE_S, True, 0
    while True:
        try:
            asked = urllib.request.Request(url, headers={"User-Agent": "Primnox", **({"Range": f"bytes={came}-"} if came else {})})
            with urllib.request.urlopen(asked, timeout=_SILENCE_S) as said:
                if said.status == 206:
                    if not said.headers.get("Content-Range", "").startswith(f"bytes {came}-"):
                        raise ConnectionError("it gave other bytes than were asked for")
                else:
                    if came:
                        came, resumes = 0, False            # another connection would only lose what this one brings
                        yield None
                    length = said.headers.get("Content-Length") or ""
                    whole = int(length) if length.isdigit() else None
                since, had = time.monotonic(), came
                while block := said.read1(1 << 20):
                    came, fruitless = came + len(block), 0
                    yield block
                    took = time.monotonic() - since
                    if not resumes or took < patience:
                        continue
                    if (rate := (came - had) / took) >= _CRAWL:
                        patience = _PATIENCE_S
                    elif whole is None or whole - came > rate * took:
                        patience = _PATIENCE_S * 2
                        break
                    since, had = time.monotonic(), came
                else:
                    if whole is None or came == whole:
                        return
                    raise ConnectionError("the download broke off")
        except (OSError, http.client.HTTPException) as exc:
            fruitless += 1
            # Nothing at all yet is a place that is down, and there is another to ask.
            if not came or not resumes or fruitless > _TRIES:
                raise exc if isinstance(exc, OSError) else ConnectionError(f"the download broke off ({type(exc).__name__})") from exc
            time.sleep(_PAUSE_S)


def _fetch(url: str, to: Path, want: str, tell: "Callable[[int], None]" = lambda size: None) -> None:
    """`url` into `to`, which appears only once it is whole and right."""
    to.parent.mkdir(parents=True, exist_ok=True)
    for left in to.parent.glob("*.part"):                   # Primnox was closed in the middle: up to 370 MB nobody will read
        try:
            if time.time() - left.stat().st_mtime > 3600:
                left.unlink()
        except OSError:
            pass
    handle, part = tempfile.mkstemp(dir=to.parent, suffix=".part")
    try:
        got, size = hashlib.sha256(), 0
        with os.fdopen(handle, "wb") as out, contextlib.closing(_blocks(url)) as blocks:
            for block in blocks:
                if block is None:
                    tell(-size)
                    got, size = hashlib.sha256(), 0
                    out.seek(0)
                    out.truncate()
                    continue
                size += len(block)
                if size > _MOST_BYTES:
                    raise WrongFile("it is far larger than it should be")
                got.update(block)
                out.write(block)
                tell(len(block))
        if got.hexdigest() != want:
            raise WrongFile("its SHA-256 is not the one written in the code")
        try:
            os.replace(part, to)
        except OSError:
            # Windows: another thread has fetched and opened it meanwhile.
            if not _is(to, want):
                raise
    finally:
        Path(part).unlink(missing_ok=True)


def _already_here(name: str, filename: str, want: str) -> "str | None":
    """Hugging Face's own store on this computer, at the fixed version or the one from before versions were fixed."""
    from huggingface_hub import hf_hub_download
    for version in ({"revision": VERSIONS[name]}, {}):
        try:
            found = hf_hub_download(name, filename, local_files_only=True, **version)
        except (OSError, ValueError):
            continue
        if _is(Path(found), want):
            return found
    return None


def _from_hugging_face(name: str, filename: str) -> str:
    from huggingface_hub import hf_hub_download
    try:
        return hf_hub_download(name, filename, revision=VERSIONS.get(name))
    except (OSError, ValueError):
        # As in `load`: no connection, and a copy from before versions were fixed.
        return hf_hub_download(name, filename, local_files_only=True)


def words(path: str, most: "int | None" = None) -> Any:
    """The tokenizer in the file at `path`, at `most` tokens a text, filling nothing up. Said in the file's own terms."""
    from tokenizers import Tokenizer
    with open(path, encoding="utf-8") as f:
        said = json.load(f)
    said["padding"] = None
    said["truncation"] = {"direction": "Right", "max_length": most, "strategy": "LongestFirst", "stride": 0} if most else None
    return Tokenizer.from_str(json.dumps(said, ensure_ascii=False))
