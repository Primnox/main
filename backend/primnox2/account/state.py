"""account.json: who is signed in on this machine.

`account` is the Primnox account (a Supabase user, the same one as on the web). A file next to primnox.db rather than a table
inside it: the sign-in gate is decided before the database opens, and on a machine with the vault on the database may still be
locked at that point. It holds nothing secret: tokens live in the OS keyring (tokens.py).

`device_id` outlives sign-out on purpose: it is this computer's name among the person's devices. `former_backup` is where a backup
to GitHub went, for the note that it has ended (former_backup.py). Until then the file had `github`, `backup` and `last_owner_id`
as well; read, they become that and are gone at the next write.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Callable

from .. import paths

log = logging.getLogger("primnox2.account")

FILE = "account.json"
VERSION = 2

_lock = threading.RLock()

# Letters, digits, dot, dash, underscore, and nothing git refuses in a branch's name: a former backup lies in one called after it.
_REF_SAFE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}$")


# It becomes a link the person opens, and this file can be edited by hand.
_REPO = re.compile(r"^[A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}$")


def _ref_safe(device_id: object) -> bool:
    return (isinstance(device_id, str) and bool(_REF_SAFE.match(device_id))
            and ".." not in device_id and not device_id.endswith((".lock", ".")))


class StateError(Exception):
    pass


def default() -> dict:
    return {
        "version": VERSION,
        "device_id": uuid.uuid4().hex,
        "account": None,
        "former_backup": None,
        "beta": default_beta(),
    }


def default_beta() -> dict:
    """Beta-only, and every field here is something the person can switch off.
    `checkin` writes one row saying this build is still in use; `escrow` is the
    opt-in that puts recovery words where the operator can read them.

    `escrow_pushed_at` and `escrow_error` exist so the screen can tell "you
    agreed to this" apart from "this actually happened". Saying the keys are
    safe with Primnox when the upload never landed is the one failure that
    would cost somebody their data."""
    return {
        # Person by person: one person switching the check-in off must not
        # switch it off for whoever signs in on this computer next.
        "checkin_off": [],
        # How replies on AI credits went (reply_stats.py): who was told, and who
        # switched it off. Both are kept per person too.
        "stats_told": [],
        "stats_off": [],
        "escrow": False,
        "escrow_pushed_at": None,
        "escrow_error": None,
        # Switched off, but the rows are not confirmed deleted yet (offline).
        # Retried on every launch until they are.
        "escrow_withdraw_pending": False,
        # People who signed out while escrow was on and the deletion could not
        # reach Supabase. Their token is gone, so only they can finish it — the
        # next time they sign in here.
        "escrow_orphans": [],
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
        if data.get("version") == 1:
            data = _repair(_migrate_v1(data))
            _write(path, data)
        if data.get("version") != VERSION:
            # Written by a newer Primnox. Overwriting it would throw away fields
            # this version does not know about, so refuse instead.
            raise StateError(
                f"account.json is version {data.get('version')}, this Primnox reads version {VERSION}. "
                "It was written by a newer Primnox — update the app."
            )
        return _repair(data)


def _repair(data: dict) -> dict:
    """Valid JSON is not the same as a valid account file: a hand edit, a sync
    tool or a half-migrated copy can leave the right keys with the wrong types.
    Anything that isn't the shape this module writes is dropped back to its
    default rather than allowed to crash every request — a crash here keeps
    the whole app behind the sign-in gate."""
    if not _ref_safe(data.get("device_id")):
        data["device_id"] = uuid.uuid4().hex
    if not isinstance(data.get("account"), dict) or not data["account"].get("user_id"):
        data["account"] = None
    was = data.pop("backup", None)
    if not data.get("former_backup") and isinstance(was, dict) and was.get("last_pushed_at"):
        data["former_backup"] = was                     # something is there: one that was set up and never ran left nothing
    for key in ("github", "last_owner_id"):
        data.pop(key, None)
    was = data.get("former_backup")
    data["former_backup"] = ({k: was[k] if isinstance(was.get(k), str) else None for k in ("repo_full_name", "last_pushed_at")}
                             if isinstance(was, dict) and _REPO.match(str(was.get("repo_full_name") or "")) else None)
    beta = default_beta()
    raw_beta = data.get("beta")
    if isinstance(raw_beta, dict):
        for key, default_value in beta.items():
            value = raw_beta.get(key, default_value)
            if isinstance(default_value, bool):
                beta[key] = value if isinstance(value, bool) else default_value
            elif isinstance(default_value, list):
                beta[key] = [v for v in value if isinstance(v, str)] if isinstance(value, list) else []
            else:
                beta[key] = value if isinstance(value, str) else None
    data["beta"] = beta
    return data


def update(change: Callable[[dict], None], home: Path | None = None) -> dict:
    """Read, change and write back under one lock — the sign-in thread and
    request handlers all write this file."""
    with _lock:
        data = load(home)
        change(data)
        _write(_path(home), data)
        return data


def clear_account(data: dict) -> None:
    """Sign out. device_id stays (see the module docstring); where their backup went is theirs, not the next person's."""
    data["account"] = None
    # Escrow is a consent, not a setting: it ends with the session that gave
    # it. The next person to sign in has to say yes for themselves. (Deleting
    # the uploaded copies is identity.sign_out's job; it still has a token.)
    beta = data.setdefault("beta", default_beta())
    beta.update(escrow=False, escrow_pushed_at=None, escrow_error=None, escrow_withdraw_pending=False)
    data["former_backup"] = None


def _migrate_v1(old: dict) -> dict:
    """Version 1 used the GitHub user as the account. The Primnox account is empty until the next sign-in; the backup it made
    is told of then."""
    data = default()
    data["device_id"] = old.get("device_id") or data["device_id"]
    data["backup"] = old.get("backup")                  # _repair() reads it
    log.info("account.json migrated from version 1")
    return data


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
