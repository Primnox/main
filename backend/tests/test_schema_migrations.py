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


# The tasks table as v17 shipped it (agenda/tasks.py), before subtasks and the
# board's Doing column. The partial index on parent_id in schema.sql is exactly
# the kind of statement that fails if the migration does not run first.
V17_TASKS = """
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                                applied_at INTEGER NOT NULL);
CREATE TABLE tasks (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, notes TEXT, list_name TEXT,
    priority TEXT NOT NULL DEFAULT 'normal', due_at INTEGER,
    due_all_day INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open',
    completed_at INTEGER, origin_turn_id TEXT,
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, deleted_at INTEGER,
    CHECK (priority IN ('low','normal','high')), CHECK (status IN ('open','done')),
    CHECK (due_all_day IN (0,1)), CHECK ((status = 'done') = (completed_at IS NOT NULL)));
INSERT INTO schema_migrations VALUES (17, 'current', 1);
INSERT INTO tasks (id,title,created_at,updated_at) VALUES ('task_1','Kept',1,1);
"""


def test_v17_tasks_gain_subtasks_and_doing_and_keep_their_rows(at_version):
    at_version(V17_TASKS)
    db.init()
    columns = {r["name"] for r in db.connect().execute("PRAGMA table_info(tasks)")}
    assert {"parent_id", "started_at"} <= columns
    row = db.connect().execute("SELECT title, parent_id, started_at FROM tasks WHERE id='task_1'").fetchone()
    assert (row["title"], row["parent_id"], row["started_at"]) == ("Kept", None, None)


V18_REMINDERS = """
CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL,
                                applied_at INTEGER NOT NULL);
CREATE TABLE reminders (
    id TEXT PRIMARY KEY, text TEXT NOT NULL, fire_at INTEGER NOT NULL, anchor_at INTEGER NOT NULL,
    repeat TEXT, task_id TEXT, status TEXT NOT NULL DEFAULT 'pending', fired_at INTEGER, seen_at INTEGER,
    fire_count INTEGER NOT NULL DEFAULT 0, origin_turn_id TEXT,
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
INSERT INTO schema_migrations VALUES (18, 'current', 1);
INSERT INTO reminders (id,text,fire_at,anchor_at,created_at,updated_at) VALUES ('rem_1','Kept',1,1,1,1);
"""


def test_v18_reminders_gain_event_fields_and_links_appear(at_version):
    at_version(V18_REMINDERS)
    db.init()
    columns = {r["name"] for r in db.connect().execute("PRAGMA table_info(reminders)")}
    assert {"event_id", "before_min"} <= columns
    assert db.connect().execute("SELECT text FROM reminders WHERE id='rem_1'").fetchone()["text"] == "Kept"
    assert db.connect().execute("SELECT name FROM sqlite_master WHERE name='links'").fetchone() is not None
