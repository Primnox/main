"""primnox.db as a SQLCipher database (.planning/specs/sqlcipher-database.md).

Pure tests against temp files. The shared runtime's database is never
reconfigured here: worker threads hold cached connections to it, so the one
test that needs db.configure()/db.init() with a key runs in a subprocess.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

sqlcipher = pytest.importorskip("sqlcipher3.dbapi2")

from primnox2.account import snapshot  # noqa: E402
from primnox2.storage import db, vault  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
PLAIN_HEADER = b"SQLite format 3\x00"


@pytest.fixture(autouse=True)
def _isolated_keychain(monkeypatch):
    """A dict in place of the OS keychain — see test_vault.py."""
    store: dict[str, str] = {}

    class _FakeKeyring:
        @staticmethod
        def set_password(service, user, value):
            store[f"{service}:{user}"] = value

        @staticmethod
        def get_password(service, user):
            return store.get(f"{service}:{user}")

        @staticmethod
        def delete_password(service, user):
            store.pop(f"{service}:{user}", None)

    monkeypatch.setitem(sys.modules, "keyring", _FakeKeyring())
    yield store


def _header(path: Path) -> bytes:
    return path.read_bytes()[:16]


def _make_plain_db(path: Path, rows: int = 50, *, leave_in_wal: int = 0) -> sqlite3.Connection | None:
    """A small WAL-mode database. With leave_in_wal, that many extra rows are
    committed but never checkpointed, and the connection holding them is
    returned open so the WAL is not folded in on close."""
    conn = sqlite3.connect(path, isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE memories (id TEXT PRIMARY KEY, text TEXT NOT NULL,"
                 " n INTEGER CHECK (n >= 0))")
    conn.execute("CREATE INDEX idx_mem_text ON memories(text)")
    conn.executemany("INSERT INTO memories VALUES (?, ?, ?)",
                     [(f"m{i}", f"memory number {i}", i) for i in range(rows)])
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.execute("PRAGMA user_version = 17")
    if leave_in_wal:
        conn.execute("PRAGMA wal_autocheckpoint = 0")
        conn.executemany("INSERT INTO memories VALUES (?, ?, ?)",
                         [(f"w{i}", f"only in the wal {i}", i) for i in range(leave_in_wal)])
        return conn
    conn.close()
    return None


def _rows(path: Path, key: bytes | None) -> list[tuple]:
    conn = db.open(path, key)
    try:
        return [tuple(r) for r in conn.execute("SELECT id, text, n FROM memories ORDER BY id")]
    finally:
        conn.close()


def _enable(db_path: Path) -> tuple[str, bytes]:
    phrase = vault.setup_vault(db_path)
    return phrase, vault.derive_key(phrase)


# ── db: the keyed connection ─────────────────────────────────────────────────

def test_a_keyed_database_is_not_plaintext_on_disk(tmp_path):
    path = tmp_path / "primnox.db"
    key = os.urandom(32)
    conn = db.open(path, key)
    conn.execute("CREATE TABLE t (secret TEXT)")
    conn.execute("INSERT INTO t VALUES ('the user likes green tea')")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    raw = path.read_bytes()
    assert raw[:16] != PLAIN_HEADER
    assert b"green tea" not in raw
    assert vault.is_encrypted_db(path)


def test_a_keyed_connection_round_trips_and_uses_a_large_page_cache(tmp_path):
    path = tmp_path / "primnox.db"
    key = os.urandom(32)
    conn = db.open(path, key)
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t VALUES (42)")
    assert conn.execute("SELECT x FROM t").fetchone()["x"] == 42   # Row factory, as plaintext
    assert conn.execute("PRAGMA cache_size").fetchone()[0] == -db.CIPHER_CACHE_KIB
    conn.close()
    again = db.open(path, key)
    assert again.execute("SELECT x FROM t").fetchone()[0] == 42
    again.close()


def test_the_wrong_key_does_not_open_it(tmp_path):
    path = tmp_path / "primnox.db"
    conn = db.open(path, os.urandom(32))
    conn.execute("CREATE TABLE t (x)")
    conn.close()
    with pytest.raises(db.DatabaseError):
        db.open(path, os.urandom(32))


def test_integrity_errors_are_caught_whichever_driver_raised_them(tmp_path):
    for key in (None, os.urandom(32)):
        path = tmp_path / f"{'cipher' if key else 'plain'}.db"
        conn = db.open(path, key)
        conn.execute("CREATE TABLE t (n INTEGER CHECK (n >= 0))")
        with pytest.raises(db.IntegrityError):
            conn.execute("INSERT INTO t VALUES (-1)")
        conn.close()


def test_the_real_schema_initialises_on_a_keyed_database(tmp_path):
    """db.configure(key=)/db.init() in a fresh process: proves schema.sql and
    every migration run on SQLCipher's bundled SQLite, without touching the
    shared test runtime's database."""
    path = tmp_path / "primnox.db"
    code = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {str(BACKEND)!r})
        from primnox2.storage import db
        key = bytes.fromhex({os.urandom(32).hex()!r})
        db.configure({str(path)!r}, key=key)
        db.init()
        c = db.connect()
        c.execute("INSERT INTO memories (id, text, created_at, updated_at) VALUES ('m1', 'tea', 1, 1)")
        n = c.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        assert n > 20, n
        print("ok", n)
    """)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    assert out.returncode == 0, out.stderr[-2000:]
    assert out.stdout.startswith("ok")
    assert _header(path) != PLAIN_HEADER


# ── vault.state / is_enabled ─────────────────────────────────────────────────

def test_states_follow_the_files_on_disk(tmp_path):
    path = tmp_path / "primnox.db"
    assert vault.state(path) == vault.OFF
    _make_plain_db(path)
    assert vault.state(path) == vault.OFF and not vault.is_enabled(path)
    _phrase, key = _enable(path)
    assert vault.state(path) == vault.PENDING_ENCRYPT and vault.is_enabled(path)
    assert vault.prepare(path) == key
    assert vault.state(path) == vault.ENCRYPTED and vault.is_enabled(path)
    assert not vault.is_locked(path)
    vault.disable_vault(path)
    assert vault.state(path) == vault.PENDING_DECRYPT and not vault.is_enabled(path)
    assert vault.prepare(path) is None
    assert vault.state(path) == vault.OFF


# ── vault.prepare: plaintext → SQLCipher ─────────────────────────────────────

def test_prepare_encrypts_a_plaintext_database_including_rows_still_in_the_wal(tmp_path):
    # A hard kill: copy the files while the writer is still open, because
    # closing the last connection would checkpoint the WAL into the main file.
    live = tmp_path / "live"
    live.mkdir()
    holder = _make_plain_db(live / "primnox.db", rows=50, leave_in_wal=7)
    before = sorted(holder.execute("SELECT id, text, n FROM memories").fetchall())
    crashed = tmp_path / "crashed"
    crashed.mkdir()
    for f in live.iterdir():
        (crashed / f.name).write_bytes(f.read_bytes())
    holder.close()
    tmp_path = crashed
    path = crashed / "primnox.db"
    assert (crashed / "primnox.db-wal").stat().st_size > 0
    _phrase, key = _enable(path)
    assert vault.prepare(path) == key
    assert _header(path) != PLAIN_HEADER
    assert sorted(_rows(path, key)) == before
    assert len(before) == 57
    assert not vault.vault_path(path).exists()
    conn = db.open(path, key)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 17
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.close()
    leftovers = [p.name for p in tmp_path.iterdir() if p.name != "primnox.db"
                 and not p.name.startswith("primnox.db-")]
    assert leftovers == []


def test_prepare_encrypts_an_old_locked_vault_without_leaving_plaintext(tmp_path):
    path = tmp_path / "primnox.db"
    _make_plain_db(path, rows=30)
    expected = _rows(path, None)
    _phrase, key = _enable(path)
    vault.lock_vault(path)                       # today's clean shutdown
    assert not path.exists() and vault.is_locked(path)
    assert vault.prepare(path) == key
    assert _rows(path, key) == expected
    assert not vault.vault_path(path).exists()
    assert not any("legacy-plain" in p.name for p in tmp_path.iterdir())


def test_prepare_is_a_no_op_on_an_already_encrypted_database(tmp_path):
    path = tmp_path / "primnox.db"
    _make_plain_db(path)
    _phrase, key = _enable(path)
    vault.prepare(path)
    before = path.read_bytes()
    assert vault.prepare(path) == key
    assert path.read_bytes() == before


def test_prepare_refuses_without_the_key(tmp_path, _isolated_keychain):
    path = tmp_path / "primnox.db"
    _make_plain_db(path)
    _enable(path)
    vault.prepare(path)
    _isolated_keychain.clear()                   # a fresh machine, or a lost keychain entry
    with pytest.raises(PermissionError):
        vault.prepare(path)


def test_prepare_refuses_a_key_that_does_not_open_the_database(tmp_path, _isolated_keychain):
    path = tmp_path / "primnox.db"
    _make_plain_db(path)
    _enable(path)
    vault.prepare(path)
    vault._keychain_store(os.urandom(32))
    with pytest.raises(PermissionError):
        vault.prepare(path)


def test_a_failed_verification_leaves_the_source_untouched(tmp_path, monkeypatch):
    path = tmp_path / "primnox.db"
    _make_plain_db(path)
    _enable(path)
    before = path.read_bytes()
    monkeypatch.setattr(vault, "_verify", lambda *a, **k: False)
    assert vault.prepare(path) is None           # boots on plaintext, as before
    assert path.read_bytes() == before
    assert vault.state(path) == vault.PENDING_ENCRYPT
    assert [p.name for p in tmp_path.iterdir() if ".converting" in p.name or ".ready" in p.name] == []


def test_a_crash_between_moving_the_old_file_and_placing_the_new_one_is_finished(tmp_path, monkeypatch):
    path = tmp_path / "primnox.db"
    _make_plain_db(path, rows=20)
    expected = _rows(path, None)
    _phrase, key = _enable(path)

    real = vault._place_ready
    def crash(db_path, ready):
        # Moved aside, new one not yet in place: the moment the old design
        # would have decrypted a stale .vault over everything.
        db_path.rename(db_path.with_name(db_path.name + ".old"))
        raise KeyboardInterrupt("power cut")
    monkeypatch.setattr(vault, "_place_ready", crash)
    with pytest.raises(KeyboardInterrupt):
        vault.prepare(path)
    assert not path.exists()
    monkeypatch.setattr(vault, "_place_ready", real)

    assert vault.prepare(path) == key
    assert _rows(path, key) == expected
    assert not vault.vault_path(path).exists()
    assert not any(p.name.endswith((".old", ".ready")) for p in tmp_path.iterdir())


def test_half_written_conversions_are_swept_and_redone(tmp_path):
    path = tmp_path / "primnox.db"
    _make_plain_db(path, rows=10)
    expected = _rows(path, None)
    _phrase, key = _enable(path)
    (tmp_path / "primnox.db.converting").write_bytes(b"torn")
    (tmp_path / "primnox.db.legacy-plain").write_bytes(PLAIN_HEADER + b"secret")
    assert vault.prepare(path) == key
    assert _rows(path, key) == expected
    assert not (tmp_path / "primnox.db.converting").exists()
    assert not (tmp_path / "primnox.db.legacy-plain").exists()


# ── vault.prepare: SQLCipher → plaintext ─────────────────────────────────────

def test_turning_it_off_decrypts_at_next_start_and_forgets_the_key(tmp_path, _isolated_keychain):
    path = tmp_path / "primnox.db"
    _make_plain_db(path, rows=15)
    expected = _rows(path, None)
    _enable(path)
    key = vault.prepare(path)
    vault.disable_vault(path)
    # Nothing changes under the running app: still encrypted, key still held.
    assert _header(path) != PLAIN_HEADER
    assert vault.current_key() == key
    assert vault.prepare(path) is None
    assert _header(path) == PLAIN_HEADER
    assert _rows(path, None) == expected
    assert vault.current_key() is None and vault.get_stored_phrase() is None
    assert not vault.decrypt_marker(path).exists()


def test_turning_it_off_before_the_first_restart_behaves_as_today(tmp_path, _isolated_keychain):
    path = tmp_path / "primnox.db"
    _make_plain_db(path)
    _enable(path)
    vault.disable_vault(path)
    assert vault.state(path) == vault.OFF
    assert not vault.vault_path(path).exists()
    assert vault.current_key() is None


# ── backup snapshot of an encrypted database ─────────────────────────────────

def test_a_backup_of_an_encrypted_database_opens_with_only_the_12_words(tmp_path):
    # An app shutdown earlier in the session leaves the snapshot module closed
    # (test_account_snapshot.py does the same).
    snapshot.reopen()
    path = tmp_path / "primnox.db"
    _make_plain_db(path, rows=25)
    expected = _rows(path, None)
    phrase, _key = _enable(path)
    vault.prepare(path)
    snap = snapshot.take(path)
    # What scripts/decrypt_backup.py does, offline, with nothing but the words.
    plain = vault.open_sealed(snap.ciphertext, vault.derive_key(phrase))
    assert plain[:16] == PLAIN_HEADER
    out = tmp_path / "restored.db"
    out.write_bytes(plain)
    conn = sqlite3.connect(out)
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("SELECT id, text, n FROM memories ORDER BY id").fetchall() == expected
    conn.close()
    assert not any(p.name.startswith(".primnox-backup-") for p in tmp_path.iterdir())
