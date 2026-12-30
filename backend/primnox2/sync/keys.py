"""The data key of the person's store on the web, in the keychain of the operating system.

As account/tokens.py keeps the session: never in primnox.db, a file or an answer. Without a keychain it is held until Primnox
closes, and somebody with a passphrase of their own is asked for it again.
"""
from __future__ import annotations

import base64
import logging
import threading

log = logging.getLogger("primnox2.sync")

SERVICE = "primnox2-sync"

_lock = threading.RLock()
_held: "dict[str, bytes]" = {}


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:                               # noqa: BLE001
        return None


def save(user_id: str, key: bytes) -> None:
    with _lock:
        if load(user_id) == key:
            return
        _held[user_id] = key
        kr = _keyring()
        if kr is not None:
            try:
                kr.set_password(SERVICE, user_id, base64.b64encode(key).decode("ascii"))
            except Exception as exc:                # noqa: BLE001
                log.warning("the keychain refused the sync key (%s); it is kept until Primnox closes", type(exc).__name__)


def load(user_id: str) -> "bytes | None":
    with _lock:
        if user_id in _held:
            return _held[user_id]
        kr = _keyring()
        if kr is None:
            return None
        try:
            key = base64.b64decode(kr.get_password(SERVICE, user_id) or "")
        except Exception as exc:                    # noqa: BLE001
            log.warning("the keychain refused to read the sync key (%s)", type(exc).__name__)
            return None
        if len(key) != 32:
            return None
        _held[user_id] = key
        return key


def forget(user_id: str) -> None:
    with _lock:
        _held.pop(user_id, None)
        kr = _keyring()
        if kr is not None:
            from ..settings.models import forget_secret
            forget_secret(kr, SERVICE, user_id)
