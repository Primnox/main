"""The GitHub user token pair, in the OS keyring.

Never in account.json, never in primnox.db, never in a response. One keyring
entry holds the whole pair as JSON so a half-written pair (new access token,
stale refresh token) cannot exist.

No keyring backend (a Linux box without Secret Service, or this backend after a
restart that lost keyring access) is survivable: the tokens are kept in memory
for this run and `persisted()` says so, so the UI can tell the user that backup
will stop at the next launch instead of silently losing it.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field

log = logging.getLogger("primnox2.account")

SERVICE = "primnox2-account"
USER = "github"


@dataclass(frozen=True)
class Tokens:
    access_token: str = field(repr=False)
    refresh_token: str | None = field(default=None, repr=False)
    # Epoch seconds. None when the App has token expiry switched off.
    access_expires_at: float | None = None
    refresh_expires_at: float | None = None


_memory: Tokens | None = None
_persisted = False
# The sign-in thread (a new pair), the backup thread (a refreshed pair) and
# request handlers all come through here; without the lock `_memory` and
# `_persisted` could end up describing two different pairs.
_lock = threading.RLock()


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:
        return None


def save(pair: Tokens) -> bool:
    """Store the pair. Returns whether it reached the keyring."""
    global _memory, _persisted
    with _lock:
        _memory = pair
        _persisted = False
        kr = _keyring()
        if kr is not None:
            try:
                kr.set_password(SERVICE, USER, json.dumps(asdict(pair)))
                _persisted = True
            except Exception as exc:
                log.warning("keyring refused the GitHub token (%s); keeping it for this run only",
                            type(exc).__name__)
        return _persisted


def load() -> Tokens | None:
    with _lock:
        if _memory is not None:
            return _memory
        kr = _keyring()
        if kr is None:
            return None
        try:
            raw = kr.get_password(SERVICE, USER)
        except Exception as exc:
            # Reads as "not signed in" to the caller, which is the safe answer —
            # but a locked or broken keyring must leave a trail, or the only
            # symptom is an unexplained "sign in again".
            log.warning("keyring refused to read the GitHub token (%s)", type(exc).__name__)
            return None
        if not raw:
            return None
        try:
            return Tokens(**json.loads(raw))
        except (ValueError, TypeError) as exc:
            log.warning("stored GitHub token is unreadable (%s); treating as signed out", type(exc).__name__)
            return None


def persisted() -> bool:
    with _lock:
        if _memory is not None:
            return _persisted
        return load() is not None


def clear() -> None:
    with _lock:
        forget_memory()
        kr = _keyring()
        if kr is None:
            return
        try:
            kr.delete_password(SERVICE, USER)
        except Exception:
            pass          # deleting one that was never stored is not an error


def forget_memory() -> None:
    global _memory, _persisted
    with _lock:
        _memory = None
        _persisted = False
