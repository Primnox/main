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
import sqlite3
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ..storage import vault

# Held while the live database is being read. Shutdown takes it before
# vault.lock_vault() deletes the plaintext — on Windows that delete fails
# outright if a snapshot still has the file open.
LOCK = threading.Lock()
# How long one backup step may wait on a locked database before giving up.
_BUSY_TIMEOUT_S = 30.0


class VaultUnavailable(Exception):
    """Encryption is off, or its key cannot be read. There is no plaintext
    backup, by design — so there is no snapshot either."""


@dataclass(frozen=True)
class Snapshot:
    ciphertext: bytes = field(repr=False)
    plaintext_sha256: str
    plaintext_bytes: int


def take(db_path: Path) -> Snapshot:
    key = vault.current_key()
    if key is None:
        raise VaultUnavailable("Encryption is off, so there is nothing safe to back up.")
    if not db_path.exists():
        raise VaultUnavailable("The database is locked; start Primnox fully before backing up.")

    temp = db_path.with_name(f".primnox-backup-{uuid.uuid4().hex}.db")
    try:
        with LOCK:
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
        return Snapshot(ciphertext=vault.seal(plain, key), plaintext_sha256=digest, plaintext_bytes=len(plain))
    finally:
        for leftover in (temp, temp.with_name(temp.name + "-journal")):
            if leftover.exists():
                vault.secure_delete(leftover)
