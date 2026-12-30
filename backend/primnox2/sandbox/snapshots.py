"""Before/after snapshots — execution becomes reversible.

Take a snapshot before the process runs and after it exits, diff the two, and
the user gets a git-style view of what actually changed, with accept and revert
as real options.

Content hashing rather than mtime: a script that rewrites a file with identical
bytes has not changed anything the user cares about, and filesystem timestamp
granularity is coarse enough that a fast execution can modify a file without
its mtime moving at all.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

# Files bigger than this are identified by (size, mtime) rather than content.
# Hashing a 500MB artifact on both sides of every execution would cost more
# than the execution itself.
_HASH_LIMIT_BYTES = 8 * 1024 * 1024

# Never diff the machinery. The script we wrote in is not a result, and the
# wrapper and capture files are plumbing the user never asked for.
from .appcontainer import PLUMBING as _AC_PLUMBING
from .workspace import SCRIPT_NAMES

# `primnox_docs.py` and `primnox_change.py` are copied in for the script to import. They are ours, not the
# user's — surfacing it as a produced file would attach a library to every
# document as though the model had written one.
_IGNORED = {*SCRIPT_NAMES.values(), "primnox_docs.py", "primnox_change.py"} | set(_AC_PLUMBING)

# Scratch the sandbox points TEMP, TMP and MPLCONFIGDIR at (appcontainer.py),
# and Python's bytecode cache. Measured 2026-11-22: every chart run listed
# matplotlib's temp/fontlist-v3.11.0.json beside the chart, as a file the user
# had been given.
# node_modules and pptx_skill are copied in by install_helpers: library and
# skill files the script reads, never something it produced.
_IGNORED_DIRS = {"temp", "__pycache__", "node_modules", "pptx_skill"}


def _fingerprint(path: Path) -> str:
    try:
        stat = path.stat()
    except OSError:
        return "unreadable"
    if stat.st_size > _HASH_LIMIT_BYTES:
        return f"big:{stat.st_size}:{int(stat.st_mtime)}"
    try:
        return "sha1:" + hashlib.sha1(path.read_bytes()).hexdigest()
    except OSError:
        return "unreadable"


def really_inside(path: Path, real_root: str) -> bool:
    """Whether `path` is a file of the run's own, and not a link to somewhere else.

    What a snapshot lists is read by the backend, outside the sandbox, and given to the chat. Code
    that can't open ~/.ssh/id_rsa could still leave a link to it called notes.txt, and got the file
    back as its own output (shown working, 2026-12-22). Resolved whole, so a linked folder counts."""
    real = os.path.realpath(path)
    return not path.is_symlink() and os.path.commonpath([real_root, real]) == real_root


def snapshot(root: Path) -> dict[str, str]:
    """Map every file under `root` to a content fingerprint."""
    out: dict[str, str] = {}
    if not root.exists():
        return out
    real_root = os.path.realpath(root)
    for p in root.rglob("*"):
        if not p.is_file() or p.name in _IGNORED:
            continue
        try:
            if not really_inside(p, real_root):
                continue
        except ValueError:          # another drive
            continue
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            continue
        parts = rel.split("/")
        if parts[0] in _IGNORED_DIRS or "__pycache__" in parts:
            continue
        out[rel] = _fingerprint(p)
    return out


def diff(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    """Git-style change summary between two snapshots."""
    b, a = set(before), set(after)
    return {
        "created": sorted(a - b),
        "modified": sorted(p for p in (a & b) if before[p] != after[p]),
        "deleted": sorted(b - a),
    }


def is_empty(d: dict[str, list[str]]) -> bool:
    return not (d["created"] or d["modified"] or d["deleted"])


def summarize(d: dict[str, list[str]]) -> str:
    if is_empty(d):
        return "no file changes"
    bits = []
    for label in ("created", "modified", "deleted"):
        if d[label]:
            bits.append(f"{len(d[label])} {label}")
    return ", ".join(bits)
