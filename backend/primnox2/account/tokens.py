"""Credentials, in the OS keyring: the session of the Primnox account (who you are).

There was a second slot, for the repository a backup to GitHub wrote to. It is only ever cleared now (former_backup.py).

Never in account.json, never in primnox.db, never in a response. Each slot is
one keyring entry holding the whole pair as JSON, so a half-written pair (new
access token, stale refresh token) cannot exist.

No keyring backend (a Linux box without Secret Service, or this backend after a
restart that lost keyring access) is survivable: the pair is kept in memory
for this run and `persisted()` says so, so the UI can tell the user it will not
survive a restart instead of silently losing it.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field

log = logging.getLogger("primnox2.account")

SERVICE = "primnox2-account"
GITHUB = "github"
SUPABASE = "supabase"


@dataclass(frozen=True)
class Tokens:
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)
    # Epoch seconds. None when the issuer has expiry switched off.
    access_expires_at: float | None = None
    refresh_expires_at: float | None = None


_memory: dict[str, Tokens] = {}
_persisted: dict[str, bool] = {}
# The sign-in threads and request handlers all come through
# here; without the lock a slot's pair and its persisted flag could end up
# describing two different pairs.
_lock = threading.RLock()


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:
        return None


def save(pair: Tokens, slot: str = SUPABASE) -> bool:
    """Store the pair. Returns whether it reached the keyring."""
    with _lock:
        _memory[slot] = pair
        _persisted[slot] = False
        kr = _keyring()
        if kr is not None:
            try:
                kr.set_password(SERVICE, slot, json.dumps(asdict(pair)))
                _persisted[slot] = True
            except Exception as exc:
                log.warning("keyring refused the %s token (%s); keeping it for this run only",
                            slot, type(exc).__name__)
        return _persisted[slot]


def replace_if_present(pair: Tokens, slot: str = SUPABASE) -> bool:
    """Save `pair` only while the slot still holds something.

    A token refresh spends seconds on the network. If Disconnect or sign-out
    cleared the slot meanwhile, saving the answer would quietly bring back a
    credential the person just removed — and the next escrow push would copy
    it. Checked and written under one lock, so a clear can't land between."""
    with _lock:
        if load(slot) is None:
            return False
        save(pair, slot)
        return True


def load(slot: str = SUPABASE) -> Tokens | None:
    with _lock:
        if slot in _memory:
            return _memory[slot]
        kr = _keyring()
        if kr is None:
            return None
        try:
            raw = kr.get_password(SERVICE, slot)
        except Exception as exc:
            # Reads as "not signed in" to the caller, which is the safe answer —
            # but a locked or broken keyring must leave a trail, or the only
            # symptom is an unexplained "sign in again".
            log.warning("keyring refused to read the %s token (%s)", slot, type(exc).__name__)
            return None
        if not raw:
            return None
        try:
            return Tokens(**json.loads(raw))
        except (ValueError, TypeError) as exc:
            log.warning("stored %s token is unreadable (%s); treating as signed out", slot, type(exc).__name__)
            return None


def persisted(slot: str = SUPABASE) -> bool:
    with _lock:
        if slot in _memory:
            return _persisted.get(slot, False)
        return load(slot) is not None


def clear(slot: str = SUPABASE) -> None:
    with _lock:
        _memory.pop(slot, None)
        _persisted.pop(slot, None)
        kr = _keyring()
        if kr is None:
            return
        from ..settings.models import forget_secret
        forget_secret(kr, SERVICE, slot)


def forget_memory() -> None:
    with _lock:
        _memory.clear()
        _persisted.clear()
