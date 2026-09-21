"""account.json — who is signed in on this machine, and where their backup goes.

A file next to primnox.db rather than a table inside it: the sign-in gate is
decided before the database opens, and on a machine with the vault on the
database may still be locked at that point. It holds nothing secret — tokens
live in the OS keyring (tokens.py).

`device_id` and `last_owner_id` outlive sign-out on purpose. The first names
this machine's backup branch, so it must stay stable; the second is how a
different GitHub account signing in on this machine is noticed before one
person's data is pushed into another person's repo.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from .. import paths

log = logging.getLogger("primnox2.account")

FILE = "account.json"
VERSION = 1

_lock = threading.RLock()


class StateError(Exception):
    pass


def default() -> dict:
    return {
        "version": VERSION,
        "device_id": uuid.uuid4().hex,
        "last_owner_id": None,
        "account": None,
        "backup": default_backup(),
    }


def default_backup() -> dict:
    return {
        "enabled": False,
        "needs_install": False,
        "owner_mismatch": False,
        "installation_id": None,
        "repo_full_name": None,
        "repo_id": None,
        "last_pushed_at": None,
        "last_attempt_at": None,
        "last_snapshot_sha256": None,
        "last_error": None,
    }


def _path(home: Path | None) -> Path:
    return (home or paths.root()) / FILE


def load(home: Path | None = None) -> dict:
    with _lock:
        path = _path(home)
        if not path.exists():
            data = default()
            _write(path, data)
            return data
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except ValueError as exc:
            # Unreadable is not the same as newer: nothing in it can be trusted,
            # so keep the bytes for a human to look at and start clean. The cost
            # is one extra sign-in; refusing would lock the user out of the app.
            aside = path.with_name(f"{FILE}.corrupt-{int(time.time())}")
            os.replace(path, aside)
            log.warning("account.json was unreadable (%s); moved to %s", exc, aside.name)
            data = default()
            _write(path, data)
            return data
        if data.get("version") != VERSION:
            # Written by a newer Primnox. Overwriting it would throw away fields
            # this version does not know about, so refuse instead.
            raise StateError(
                f"account.json is version {data.get('version')}, this Primnox reads version {VERSION}. "
                "It was written by a newer Primnox — update the app."
            )
        backup = default_backup()
        backup.update(data.get("backup") or {})
        data["backup"] = backup
        return data


def update(change: Callable[[dict], None], home: Path | None = None) -> dict:
    """Read, change and write back under one lock — the sign-in thread, the
    backup thread and request handlers all write this file."""
    with _lock:
        data = load(home)
        change(data)
        _write(_path(home), data)
        return data


def clear_account(data: dict) -> None:
    data["account"] = None
    data["backup"]["enabled"] = False
    data["backup"]["needs_install"] = False


def _write(path: Path, data: dict) -> None:
    tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        for attempt in range(_REPLACE_ATTEMPTS):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                # Windows: an indexer or antivirus scanner holding the file we
                # just wrote makes the swap fail for a moment. Every writer in
                # this process holds _lock, so this is only ever someone else.
                if attempt == _REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(_REPLACE_BACKOFF_S * (attempt + 1))
    finally:
        if tmp.exists():
            tmp.unlink()


_REPLACE_ATTEMPTS = 5
_REPLACE_BACKOFF_S = 0.05
