"""A consistent, encrypted snapshot of primnox.db for the GitHub backup.

primnox.db runs in WAL mode (storage/db.py), so committed transactions can sit
in primnox.db-wal for a long time before a checkpoint folds them into the main
file. Reading the main file's bytes — what vault.sync_vault() does — would
silently drop them, or copy pages mid-checkpoint. SQLite's online backup API
reads through the WAL and yields one point-in-time copy, which is the only
thing worth encrypting and shipping.

The plaintext copy exists only for as long as it takes to read it back, and is
overwritten before it is unlinked, on success and on failure alike.
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ..storage import vault

log = logging.getLogger("primnox2.account")

# Held while the live database is being read. Shutdown takes it before
# vault.lock_vault() deletes the plaintext — on Windows that delete fails
# outright if a snapshot still has the file open.
LOCK = threading.Lock()
# How long one backup step may wait on a locked database before giving up.
_BUSY_TIMEOUT_S = 30.0


class VaultUnavailable(Exception):
    """Encryption is off, or its key cannot be read. There is no plaintext
    backup, by design — so there is no snapshot either."""


class DatabaseUnavailable(Exception):
    """The database isn't readable right now — mid-shutdown, or locked. Unlike
    VaultUnavailable this says nothing about the user's settings, so backup
    stays on and tries again."""


# Set while the app is shutting down: the vault is about to delete the
# plaintext database, and a snapshot must not be reading it then.
_closed = False


def close() -> None:
    """Called before the vault locks. Returns once no snapshot is in flight."""
    global _closed
    with LOCK:
        _closed = True


def reopen() -> None:
    global _closed
    with LOCK:
        _closed = False


@dataclass(frozen=True)
class Snapshot:
    ciphertext: bytes = field(repr=False)
    plaintext_sha256: str
    plaintext_bytes: int
    # Which key sealed it, without being the key: new words under unchanged
    # data still have to be pushed, or the repo only opens with the old ones.
    key_id: str = ""


def key_id(key: bytes) -> str:
    return hashlib.sha256(b"primnox-backup-key-id:" + key).hexdigest()[:16]


def take(db_path: Path) -> Snapshot:
    key = vault.current_key()
    if key is None:
        raise VaultUnavailable("Encryption is off, so there is nothing safe to back up.")
    temp = db_path.with_name(f".primnox-backup-{uuid.uuid4().hex}.db")
    try:
        with LOCK:
            if _closed:
                raise DatabaseUnavailable("Primnox is shutting down.")
            if not db_path.exists():
                raise DatabaseUnavailable("The database isn't open right now. Backup will try again.")
            if vault.is_encrypted_db(db_path):
                # SQLCipher: the online backup API cannot copy between an
                # encrypted and a plaintext database, so export instead —
                # same point-in-time copy, read inside one transaction.
                vault.export_plaintext(db_path, key, temp, timeout=_BUSY_TIMEOUT_S)
            else:
                src = sqlite3.connect(str(db_path), timeout=_BUSY_TIMEOUT_S)
                try:
                    dst = sqlite3.connect(str(temp))
                    try:
                        src.backup(dst)
                    finally:
                        dst.close()
                finally:
                    src.close()
        plain = temp.read_bytes()
        digest = hashlib.sha256(plain).hexdigest()
        return Snapshot(ciphertext=vault.seal(plain, key), plaintext_sha256=digest,
                        plaintext_bytes=len(plain), key_id=key_id(key))
    finally:
        for leftover in (temp, temp.with_name(temp.name + "-journal"),
                         temp.with_name(temp.name + "-wal"), temp.with_name(temp.name + "-shm")):
            if leftover.exists():
                vault.secure_delete(leftover)


def cleanup_stale(home: Path) -> int:
    """A snapshot interrupted by a crash or a power cut leaves a plaintext copy
    of the whole database behind. Nothing else ever removes it, so the vault's
    promise quietly stops being true. Swept at every startup."""
    removed = 0
    for leftover in home.glob(".primnox-backup-*.db*"):
        vault.secure_delete(leftover)
        removed += 1
    if removed:
        log.warning("removed %d unencrypted snapshot(s) left by an interrupted backup", removed)
    return removed
