"""The backup snapshot: consistent (WAL included), sealed with the vault key,
and leaving no plaintext copy behind."""
from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.account import snapshot  # noqa: E402
from primnox2.settings import tunables  # noqa: E402
from primnox2.storage import vault  # noqa: E402

KEY = bytes(range(32))


@pytest.fixture(autouse=True)
def _not_shutting_down():
    """backup.stop() (a shutdown, in this process or an earlier test) shuts the
    snapshot door; every test here starts with it open."""
    snapshot.reopen()
    yield
    snapshot.reopen()


@pytest.fixture
def live_db(tmp_path):
    """A WAL-mode database with committed rows still sitting in -wal, held open
    the way the running app holds it."""
    path = tmp_path / "primnox.db"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA wal_autocheckpoint = 0")        # keep new pages in -wal
    conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    conn.commit()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.executemany("INSERT INTO notes (body) VALUES (?)", [(f"note {i}",) for i in range(50)])
    conn.commit()
    yield path, conn
    conn.close()


def _open(plain: bytes, tmp_path: Path) -> sqlite3.Connection:
    out = tmp_path / "restored.db"
    out.write_bytes(plain)
    return sqlite3.connect(out)


def test_rows_that_only_exist_in_the_wal_are_in_the_snapshot(live_db, tmp_path, monkeypatch):
    path, _conn = live_db
    assert (tmp_path / "primnox.db-wal").stat().st_size > 0
    # The trap this module exists to avoid: the main file alone lacks them.
    raw = _open(path.read_bytes(), tmp_path)
    assert raw.execute("SELECT count(*) FROM notes").fetchone()[0] == 0
    raw.close()

    monkeypatch.setattr(vault, "current_key", lambda: KEY)
    snap = snapshot.take(path)
    plain = vault.open_sealed(snap.ciphertext, KEY)
    restored = _open(plain, tmp_path)
    assert restored.execute("SELECT count(*) FROM notes").fetchone()[0] == 50
    assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    restored.close()
    assert snap.plaintext_sha256 == hashlib.sha256(plain).hexdigest()


def test_no_plaintext_copy_is_left_behind(live_db, tmp_path, monkeypatch):
    path, _conn = live_db
    monkeypatch.setattr(vault, "current_key", lambda: KEY)
    snapshot.take(path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["primnox.db", "primnox.db-shm", "primnox.db-wal"]


def test_no_plaintext_copy_is_left_behind_when_sealing_fails(live_db, tmp_path, monkeypatch):
    path, _conn = live_db
    monkeypatch.setattr(vault, "current_key", lambda: KEY)

    def boom(*_a):
        raise RuntimeError("seal failed")

    monkeypatch.setattr(vault, "seal", boom)
    with pytest.raises(RuntimeError):
        snapshot.take(path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["primnox.db", "primnox.db-shm", "primnox.db-wal"]


def test_no_vault_key_means_no_snapshot(live_db, monkeypatch):
    path, _conn = live_db
    monkeypatch.setattr(vault, "current_key", lambda: None)
    with pytest.raises(snapshot.VaultUnavailable):
        snapshot.take(path)


def test_same_data_same_digest(live_db, monkeypatch):
    path, _conn = live_db
    monkeypatch.setattr(vault, "current_key", lambda: KEY)
    a, b = snapshot.take(path), snapshot.take(path)
    assert a.plaintext_sha256 == b.plaintext_sha256
    assert a.ciphertext != b.ciphertext              # fresh nonce every time


def test_seal_is_the_vault_format():
    blob = vault.seal(b"hello", KEY)
    assert blob[:4] == vault.MAGIC
    assert vault.open_sealed(blob, KEY) == b"hello"


def test_backup_tunables_are_declared_and_clamped():
    spec = tunables.REGISTRY["backup.interval_hours"]
    assert spec.default == 24 and spec.clamp(0) == 1 and spec.clamp(10_000) == 720
    assert tunables.REGISTRY["backup.retry_minutes"].clamp(1) == 5
