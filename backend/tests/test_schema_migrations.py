"""Schema migrations (CRS §4.4).

These build databases at older shapes on disk and run the real `db.init()`
against them. They deliberately do not use the session runtime fixture: the
whole point is the transition, which a database already at the current version
cannot exercise.
"""
from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import pytest

from primnox2.storage import db

# A v6 database: knowledge tables at the pre-conversation-graph shape. The
# columns here are only those v6 actually had — adding one would make the test
# assert against a database that never existed.
V6 = """
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                                applied_at INTEGER NOT NULL);
CREATE TABLE knowledge_nodes (
    id TEXT PRIMARY KEY, label TEXT NOT NULL, key TEXT NOT NULL, type TEXT NOT NULL,
    scope TEXT NOT NULL, salience REAL NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
    CHECK (type IN ('file','module','section','class','function','rationale',
                    'entity','concept')),
    UNIQUE (scope, key));
CREATE TABLE knowledge_edges (
    id TEXT PRIMARY KEY, source_id TEXT NOT NULL, target_id TEXT NOT NULL,
    relation TEXT NOT NULL, context TEXT NOT NULL DEFAULT '',
    confidence TEXT NOT NULL, weight REAL NOT NULL DEFAULT 1.0,
    created_at INTEGER NOT NULL);
INSERT INTO schema_migrations VALUES (6, 'current', 1);
INSERT INTO knowledge_nodes VALUES ('n1','stale()','stale','function','repo',0,1,1);
"""


@pytest.fixture
def at_version(tmp_path, monkeypatch):
    """Build a database at an older shape and point the module at it.

    The connection cache is thread-local and keyed to the configured path, so
    the previous path's connection is dropped explicitly — otherwise this test
    would read the session database and pass without touching the migration.
    """
    def _build(ddl: str | None) -> Path:
        path = tmp_path / "primnox.db"
        if ddl:
            conn = sqlite3.connect(path)
            conn.executescript(ddl)
            conn.commit()
            conn.close()
        db.configure(path)
        return path

    original = getattr(db, "_db_path", None)
    yield _build
    if original is not None:
        db.configure(original)


def test_a_fresh_database_lands_on_the_current_version(at_version):
    at_version(None)
    db.init()
    row = db.connect().execute("SELECT MAX(version) v FROM schema_migrations").fetchone()
    assert row["v"] == db.SCHEMA_VERSION


def test_init_is_idempotent(at_version):
    at_version(None)
    db.init()
    db.init()   # must not raise
    row = db.connect().execute("SELECT MAX(version) v FROM schema_migrations").fetchone()
    assert row["v"] == db.SCHEMA_VERSION


def test_v6_upgrades_without_raising_on_a_new_column(at_version):
    """Regression: schema.sql used to run BEFORE migrations.

    `CREATE INDEX … ON knowledge_nodes(conversation_id)` then executed against a
    v6 table that had no such column, so init() raised "no such column" on
    exactly the databases the migration existed to repair. Fresh databases were
    fine, which is what made it invisible until an upgrade was tried.
    """
    at_version(V6)
    db.init()   # the bug was an exception here

    ddl = db.connect().execute(
        "SELECT sql FROM sqlite_master WHERE name='knowledge_nodes'").fetchone()["sql"]
    assert "conversation_id" in ddl
    assert "'decision'" in ddl, "the widened type CHECK did not survive"


def test_v6_upgrade_discards_the_derived_graph(at_version):
    """The knowledge tables are a cache over files and messages still on disk,
    so a shape change drops them rather than migrating them."""
    at_version(V6)
    db.init()
    assert db.connect().execute(
        "SELECT COUNT(*) c FROM knowledge_nodes").fetchone()["c"] == 0


def test_a_conversation_graph_cascades_with_its_conversation(at_version):
    at_version(V6)
    db.init()
    conn = db.connect()
    conn.execute("INSERT INTO conversations (id,title,created_at,updated_at)"
                 " VALUES ('c1','t',1,1)")
    conn.execute("INSERT INTO knowledge_nodes"
                 " (id,label,key,type,scope,conversation_id,salience,created_at,updated_at)"
                 " VALUES ('n2','we chose X','d1','decision','conv:c1','c1',1,1,1)")
    conn.commit()

    conn.execute("DELETE FROM conversations WHERE id='c1'")
    conn.commit()
    assert conn.execute("SELECT COUNT(*) c FROM knowledge_nodes").fetchone()["c"] == 0, \
        "a conversation's graph outlived the conversation"


# A v9 database: `assets` at the pre-Office-documents shape — the CHECK only
# knows the original nine kinds, no 'pptx'/'docx'/'xlsx'.
V9_ASSETS = """
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                                applied_at INTEGER NOT NULL);
CREATE TABLE assets (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, source TEXT NOT NULL,
    original_name TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL,
    bytes INTEGER NOT NULL, mime TEXT, status TEXT NOT NULL DEFAULT 'ingesting',
    extracted_text TEXT, page_count INTEGER, metadata TEXT,
    created_at INTEGER NOT NULL, ingested_at INTEGER,
    CHECK (kind IN ('pdf','image','audio','video','text','code','screenshot',
                    'transcript','archive','other')),
    CHECK (source IN ('upload','screenshot','recording','watch_folder','tool_output')),
    CHECK (status IN ('ingesting','ready','failed'))
);
INSERT INTO schema_migrations VALUES (9, 'current', 1);
INSERT INTO assets VALUES ('asset_1','pdf','upload','report.pdf','/x/y','deadbeef',
                           100,'application/pdf','ready','existing text',1,'{}',1,1);
"""


def test_v9_upgrades_the_asset_kind_check_without_raising(at_version):
    """Regression: adding 'pptx'/'docx'/'xlsx' to _EXT_KIND on the Python side
    with no matching migration meant the very next real upload hit
    `sqlite3.IntegrityError: CHECK constraint failed: kind IN (...)` — a
    v9 database (the shape every real install already had) still only knew
    the original nine kinds."""
    at_version(V9_ASSETS)
    db.init()   # the bug was an exception on the first real .pptx upload

    ddl = db.connect().execute(
        "SELECT sql FROM sqlite_master WHERE name='assets'").fetchone()["sql"]
    assert "'pptx'" in ddl and "'docx'" in ddl and "'xlsx'" in ddl


def test_v9_upgrade_preserves_existing_assets(at_version):
    """Unlike the derived knowledge-graph tables, `assets` holds real
    uploaded files — the rebuild this migration does must carry every
    row across, not drop and let it be silently gone."""
    at_version(V9_ASSETS)
    db.init()

    row = db.connect().execute("SELECT * FROM assets WHERE id='asset_1'").fetchone()
    assert row is not None, "an existing asset did not survive the migration"
    assert row["extracted_text"] == "existing text"
    assert row["sha256"] == "deadbeef"


def test_a_newer_database_is_refused_rather_than_corrupted(at_version):
    """CRS §4.4.3 — refuse rather than corrupt."""
    at_version(V6)
    with db.tx() as c:
        c.execute("INSERT OR REPLACE INTO schema_migrations VALUES (?,?,?)",
                  (db.SCHEMA_VERSION + 5, "from the future", 1))

    with pytest.raises(RuntimeError, match="Upgrade the app"):
        db.init()


# A v11 database, as far as the anti-drift harness is concerned: the version
# row says 11 and `drift_checks` does not exist yet. Every other v11 table is a
# CREATE TABLE IF NOT EXISTS in schema.sql and appears on init either way.
V11 = """
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                                applied_at INTEGER NOT NULL);
INSERT INTO schema_migrations VALUES (11, 'current', 1);
"""

DRIFT_COLUMNS = {"id", "conversation_id", "turn_id", "attempt", "check_name",
                 "outcome", "detail", "created_at", "updated_at", "deleted_at"}


def test_v11_upgrades_and_gains_the_drift_checks_table(at_version):
    """A pure table addition: no migration function, just the version bump and
    schema.sql's CREATE TABLE IF NOT EXISTS on the next boot."""
    at_version(V11)
    db.init()

    cols = {r["name"] for r in db.connect().execute("PRAGMA table_info(drift_checks)")}
    assert DRIFT_COLUMNS <= cols
    row = db.connect().execute("SELECT MAX(version) v FROM schema_migrations").fetchone()
    assert row["v"] == db.SCHEMA_VERSION


def _conversation(conn, cid="conv_drift"):
    conn.execute(
        "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?,?,?,?)",
        (cid, "drift test", 1, 1))
    return cid


def test_a_drift_check_row_goes_with_its_conversation(at_version):
    """Deleting a chat deletes what was checked in it, the same rule
    session_context follows: nothing about a deleted conversation lingers."""
    at_version(None)
    db.init()
    with db.tx() as c:
        cid = _conversation(c)
        c.execute(
            "INSERT INTO drift_checks (id, conversation_id, turn_id, attempt, check_name,"
            " outcome, detail, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ("dc_1", cid, "turn_1", 0, "answers", "pass", None, 1, 1))
        c.execute("DELETE FROM conversations WHERE id=?", (cid,))
    n = db.connect().execute("SELECT COUNT(*) n FROM drift_checks").fetchone()["n"]
    assert n == 0


def test_a_drift_check_outcome_outside_the_three_is_refused(at_version):
    at_version(None)
    db.init()
    with pytest.raises(sqlite3.IntegrityError):
        with db.tx() as c:
            cid = _conversation(c, "conv_drift_2")
            c.execute(
                "INSERT INTO drift_checks (id, conversation_id, attempt, check_name,"
                " outcome, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                ("dc_2", cid, 0, "answers", "maybe", 1, 1))
