"""The three small models Primnox reads, each at one fixed version.

They were asked for by name alone, which means whatever is there on the day. Whoever
got hold of one of those pages could have changed what the Privacy Mirror hides, on
every computer that hadn't fetched it yet. A version is a commit's hash, so what it
names can't be changed. Safetensors only: the other format can carry code.

The two that search memory are fetched the first time they are needed, from Primnox's
own downloads on Cloudflare, and from Hugging Face when those don't answer. Whichever
gives a file, it is used only when its SHA-256 is the one written here. The Privacy
Mirror's own comes inside the installer and is never fetched by an installed copy.

To move to a newer one, look at what changed on its page, write its hash here, empty
its SHA256 lines and run scripts/release/copy_models.py (docs/releasing.md).
"""
from __future__ import annotations

import hashlib
import logging
import os
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("primnox2.models.hub")

VERSIONS = {
    # The Privacy Mirror's name finder (privacy/mirror.py, scripts/pii_model.py).
    "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2": "9814d1113e03f72e8d383423188a51b43d5534c9",
    # Which tools a message needs (tools/retrieval.py).
    "sentence-transformers/all-MiniLM-L6-v2": "1110a243fdf4706b3f48f1d95db1a4f5529b4d41",
    # Memory search (memory/embeddings.py).
    "thenlper/gte-small": "17e1f347d17fe144873b1201da91788898c639cd",
}

# Primnox's own copies (web/downloads/, docs/releasing.md): <name>/<version>/<file>.
CLOUDFLARE = "https://downloads.primnox.workers.dev/models"

# What each file has to be, whoever gives it. "" is a hash not written yet: such a file is
# refused like a wrong one, and tests/test_model_downloads.py fails until it is there.
SHA256: "dict[str, dict[str, str]]" = {
    "sentence-transformers/all-MiniLM-L6-v2": {
        "config.json": "",
        "tokenizer.json": "",
        "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    },
    "thenlper/gte-small": {
        "config.json": "",
        "tokenizer.json": "",
        "model.safetensors": "9a1eb90bbac323ea08aa5629b624fe6ae75db121b904799c2266a1e2c2de22d2",
    },
}

# A place that says nothing for this long is given up on.
_SILENCE_S = 20
# The largest is 91 MB. Without an end, a server could fill the disk before the hash is looked at.
_MOST_BYTES = 200_000_000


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
    if name not in SHA256:
        return _from_hugging_face(name, filename)
    want = SHA256[name].get(filename)
    if not want:
        raise WrongFile(f"no SHA-256 is written for {filename} of {name}, so it can't be checked")

    ours = _folder() / name / VERSIONS[name] / filename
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


def _folder() -> Path:
    """Out of the data folder, which may be synced or backed up: these can always be fetched again."""
    if said := os.environ.get("PRIMNOX2_MODELS"):
        return Path(said)
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / ".cache") / "Primnox2" / "models"


def _is(path: Path, want: str) -> bool:
    """Whether the file there has this hash. Read each time it is loaded: 0.1 s for the largest."""
    try:
        with open(path, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest() == want
    except OSError:
        return False


def _fetch(url: str, to: Path, want: str) -> None:
    """`url` into `to`, which appears only once it is whole and right."""
    to.parent.mkdir(parents=True, exist_ok=True)
    handle, part = tempfile.mkstemp(dir=to.parent, suffix=".part")
    try:
        got, size = hashlib.sha256(), 0
        asked = urllib.request.Request(url, headers={"User-Agent": "Primnox"})
        with os.fdopen(handle, "wb") as out, urllib.request.urlopen(asked, timeout=_SILENCE_S) as said:
            while block := said.read(1 << 20):
                size += len(block)
                if size > _MOST_BYTES:
                    raise WrongFile("it is far larger than it should be")
                got.update(block)
                out.write(block)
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
    import json

    from tokenizers import Tokenizer
    with open(path, encoding="utf-8") as f:
        said = json.load(f)
    said["padding"] = None
    said["truncation"] = {"direction": "Right", "max_length": most, "strategy": "LongestFirst", "stride": 0} if most else None
    return Tokenizer.from_str(json.dumps(said, ensure_ascii=False))
