"""SQLite access — CRS/1.0 §4.

One database (§4.1). Splitting state across files is prohibited: a state change
and the event describing it must commit together (§4.2), and across two SQLite
files they cannot without ATTACH and a shared journal.
"""
from __future__ import annotations

import contextlib
import json
import sqlite3
import threading
import time
from pathlib import Path

try:
    # SQLCipher (.planning/specs/sqlcipher-database.md). Optional at import so a
    # machine without it still runs a plaintext database; opening an encrypted
    # one without it is a clear error in open().
    import sqlcipher3.dbapi2 as sqlcipher
except ImportError:  # pragma: no cover - exercised only where it is missing
    sqlcipher = None

SCHEMA_PATH = Path(__file__).with_name("schema.sql")

# The largest whole number SQLite holds. A route that takes one checks it first:
# past this the query fails as an OverflowError, an HTTP 500.
MAX_INT = 2**63 - 1

# CRS §4.4 — bump when schema.sql changes, and add a migration below.
#
# v3 adds `execution_sessions`. Pure table additions need no migration entry:
# schema.sql is CREATE TABLE IF NOT EXISTS throughout and runs on every boot,
# so a new table appears on existing databases too. Only CHECK-constraint
# changes require the rebuild dance in _m002.
#
# v6 adds the knowledge graph (V2.2) — eight tables, no constraint changes.
# Its jobs are namespaced `memory.*` rather than a new `graph.*` namespace
# specifically to stay inside the existing jobs.kind CHECK: a new namespace
# would mean rebuilding the jobs table, and the graph IS the memory system.
#
# v7 persists per-conversation graphs into those same tables, which widens
# knowledge_nodes' type CHECK and adds a conversation_id foreign key.
#
# v9 adds `session_context` (cognition/session.py) — a pure table addition
# like v3 and v6, so it needs no migration function either; v8's ALTER TABLE
# entries were the exception, not the rule.
#
# v10 widens assets.kind's CHECK to admit 'pptx', 'docx', 'xlsx' — a
# constraint change like v2's, so it needs the same rebuild-and-copy dance.
#
# v11 adds `integrations` and `calendar_events` — pure table additions.
#
# v12 adds `memories.topic` and `memories.kind` (cognition/topics.py) — plain
# ADD COLUMNs. Existing rows keep topic NULL / kind 'fact' until the memory
# service backfills them; nothing is re-judged by the migration itself.
#
# v13 adds `memory_folders`, `memory_slots`, `memory_filing` and
# `memory_actions` (memory/folders.py) — pure table additions.
#
# v14 adds `study_plan_runs`, `study_lessons`, `study_attempts` and
# `study_branches` (study/) — pure table additions, so no migration function.
# It must land after v12: a database marked v12+ by a build without v12's
# ADD COLUMNs would never get them. The anti-drift harness branch's
# `drift_checks` comes next, as v15.
# v15 adds `study_attempts.memory_entry_id` (the evidence a prediction left in the
# learner's memory) and `study_state_items` (edits and removals to the "Keeping in
# mind" items of a lesson). The column is a plain ADD COLUMN on a table v14 created,
# so existing databases get it here; fresh ones get it from schema.sql.
# v16 adds `drift_checks` (cognition/drift.py): one row per check per attempt at a
# reply. A pure table addition, so no migration function.
# v18 adds `artifacts` and `artifact_versions` (artifacts/service.py) — pure table
# additions again.
# v20 has everything on the account read once more (sync/arrive.py): what a busy database had kept out was never asked for again.
SCHEMA_VERSION = 20

_local = threading.local()
_db_path: Path | None = None
# The vault key when primnox.db is a SQLCipher database, else None. Held only
# for opening connections; storage/vault.py owns where it comes from.
_db_key: bytes | None = None

# Page cache for an encrypted connection, in KiB (64 MB). SQLCipher decrypts
# every page that falls out of the cache, so with SQLite's default (~2 MB)
# warm memory search was 3-4x slower at 5k+ memories; at 64 MB it matched
# plaintext at 1k, 5k and 20k (scripts/bench_sqlcipher.py). Per connection,
# so the cost is this times the number of threads that touch the database.
CIPHER_CACHE_KIB = 65_536

# Exceptions from either driver. sqlcipher3's classes are not subclasses of
# sqlite3's, so `except sqlite3.IntegrityError` silently misses an encrypted
# database's errors; catch these instead.
_drivers = (sqlite3,) + ((sqlcipher,) if sqlcipher is not None else ())
IntegrityError = tuple(m.IntegrityError for m in _drivers)
OperationalError = tuple(m.OperationalError for m in _drivers)
DatabaseError = tuple(m.DatabaseError for m in _drivers)
# SQLite permits exactly one writer. Serialising writes here turns what would
# be SQLITE_BUSY retries into an orderly queue, and gives §3.1's gapless
# counter a single place to be incremented.
write_lock = threading.RLock()
_opening = threading.Lock()



INTERRUPTED = "This reply was interrupted when Primnox closed. Retry to carry on."

def configure(path: str | Path, key: bytes | None = None) -> None:
    """Point the runtime at a database file — a SQLCipher one when `key` is
    given (the 32-byte vault key; see storage/vault.py's prepare()).

    Drops the CALLING thread's cached connection, because `connect()` memoises
    one per thread and would otherwise keep handing back a handle to the
    previous file — reconfiguring would appear to succeed and change nothing.

    It cannot reach connections other threads have already opened; there is no
    portable way to close a sqlite3 handle owned by another thread, and doing so
    mid-query would be worse than the staleness. Each thread lets go of its own
    the next time it asks for one (connect()). Production calls this once, before
    the scheduler starts.
    """
    global _db_path, _db_key
    close_connection()

    _db_path = Path(path)
    _db_key = key
    _db_path.parent.mkdir(parents=True, exist_ok=True)


def close_connection() -> None:
    """Close and drop the CALLING thread's cached connection, without
    touching `_db_path` — unlike configure(), this doesn't repoint anything,
    it just releases the OS-level handle.

    Needed because Windows refuses to delete or rename a file that any open
    handle in the process still references, even from a thread that is about
    to exit. A scheduler worker's `_loop()` opens a connection on its very
    first idle poll (`_claim()` always touches the DB, whether or not a job
    is queued) and never explicitly closes it — found by actually exercising
    vault.lock_vault() after a real `stop()`+`join()`, which still hit
    WinError 32 because a worker thread's connection was assumed to vanish
    with the thread. It does, eventually, via GC — just not on any schedule
    lock_vault()'s immediate unlink() can rely on. Each worker calls this
    itself right before its loop returns, so `join()` returning is actually
    "every worker's connection is closed," not "will be, at some point."
    """
    conn = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:  # pragma: no cover - a dead handle is already gone
            pass
        _local.conn = None


def connect() -> sqlite3.Connection:
    """One connection per thread.

    Every PRAGMA here is per-connection, not per-database — `foreign_keys`
    especially (§4.3.1). Setting it once at startup does nothing for the rest
    of the pool, which is the classic way to end up with unenforced foreign
    keys in production and enforced ones in tests.
    """
    # Read once. Read again after opening, it could be the next file's name on the last file's connection, for good: a worker
    # then waited on a database that nothing is written to any more.
    path = _db_path
    conn = getattr(_local, "conn", None)
    if conn is not None:
        if getattr(_local, "path", None) == path:
            return conn
        # The runtime was pointed at another file since. Threads of a pool outlive the test that opened them, so on Windows a
        # request read the database of the test before, and what had just been saved wasn't there (2026-12-30).
        close_connection()
    if path is None:
        raise RuntimeError("storage.configure() must be called before connect()")

    conn = open(path, _db_key)
    # One at a time: a new file is turned to WAL by whoever comes first, and SQLite tells the others "database is locked" at once,
    # whatever the timeout says. Five threads at a new file failed 32 times in 750 (2026-12-30).
    with _opening:
        conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    _local.conn, _local.path = conn, path
    return conn


def open(path: str | Path, key: bytes | None = None, *, timeout: float = 10):
    """A new connection to `path` with the runtime's row factory, keyed and
    given the large page cache when `key` is set. Not cached and not
    configured for WAL: connect() does that for the runtime; vault.py's
    conversions open their own.

    A wrong key surfaces here, as DatabaseError, rather than on some later
    query: the first read after PRAGMA key is what checks it.
    """
    if key is None:
        conn = sqlite3.connect(str(path), timeout=timeout, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.create_function("primnox_lower", 1, _lower, deterministic=True)
        return conn
    if sqlcipher is None:
        raise RuntimeError("primnox.db is encrypted, but sqlcipher3 is not installed "
                           "(pip install sqlcipher3-wheels)")
    conn = sqlcipher.connect(str(path), timeout=timeout, isolation_level=None)
    conn.row_factory = sqlcipher.Row
    try:
        # Must be the first statement on the connection. A raw key (x'..')
        # skips SQLCipher's own KDF: the vault already derived it.
        conn.execute(f"PRAGMA key = \"x'{key.hex()}'\"")
        conn.execute(f"PRAGMA cache_size = -{CIPHER_CACHE_KIB}")
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
        conn.create_function("primnox_lower", 1, _lower, deterministic=True)
    except Exception:
        conn.close()
        raise
    return conn


def _lower(text):
    """SQLite's own LOWER leaves every letter outside English as it is (chat/words.py)."""
    return text.lower() if isinstance(text, str) else text


@contextlib.contextmanager
def wiping():
    """What is deleted inside is written over in the file as well. SQLite only drops a row: its words stay on the disk
    until something else happens to need the space, for anybody who looks at the file and not at the table."""
    conn = connect()
    with write_lock:
        conn.execute("PRAGMA secure_delete = ON")
        try:
            yield
        finally:
            conn.execute("PRAGMA secure_delete = OFF")


class tx:
    """`BEGIN IMMEDIATE` context manager for anything that writes.

    IMMEDIATE, not DEFERRED (§4.2.2): a deferred transaction takes its write
    lock lazily, so it can fail with SQLITE_BUSY *after* the caller has already
    done part of the work and believes it holds the database.
    """

    def __init__(self) -> None:
        self.conn = connect()

    def __enter__(self) -> sqlite3.Connection:
        write_lock.acquire()
        self.conn.execute("BEGIN IMMEDIATE")
        return self.conn

    def __exit__(self, exc_type, exc, tb) -> bool:
        try:
            if exc_type is None:
                self.conn.execute("COMMIT")
            else:
                try:
                    self.conn.execute("ROLLBACK")
                except OperationalError:
                    # "cannot rollback - no transaction is active" happens when
                    # something inside the block ended the transaction (notably
                    # executescript, which issues an implicit COMMIT). Raising
                    # here would replace the real exception with a misleading
                    # one and hide the actual failure.
                    pass
        finally:
            write_lock.release()
        return False


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def init() -> None:
    conn = connect()

    # Migrations run BEFORE schema.sql, not after.
    #
    # schema.sql is idempotent DDL that describes the CURRENT shape, and
    # CREATE TABLE IF NOT EXISTS silently leaves an out-of-date table alone —
    # so any statement in it that depends on a column a migration adds will
    # fail on exactly the databases the migration exists to fix. A partial
    # index on a new column is the ordinary way to hit this, and it did:
    # `CREATE INDEX … ON knowledge_nodes(conversation_id)` raised "no such
    # column" against a v6 database, before the migration that adds the column
    # ever ran.
    #
    # Migrating first means every migration must be a no-op on an empty
    # database, which is what the _has_table guards below are for.
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at INTEGER NOT NULL)"
    )
    row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
    current = row["v"] if row and row["v"] is not None else 0

    if current > SCHEMA_VERSION:
        # CRS §4.4.3 — refuse rather than corrupt.
        raise RuntimeError(
            f"primnox.db is at schema v{current}; this build understands v{SCHEMA_VERSION}. "
            "Upgrade the app instead of downgrading the database."
        )

    for version, name, fn in _MIGRATIONS:
        if current < version:
            fn(conn)
            with tx() as c:
                c.execute(
                    "INSERT OR REPLACE INTO schema_migrations (version, name, applied_at) VALUES (?,?,?)",
                    (version, name, int(time.time() * 1000)),
                )

    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    _wider_checks(conn)

    if current < SCHEMA_VERSION:
        with tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO schema_migrations (version, name, applied_at) VALUES (?,?,?)",
                (SCHEMA_VERSION, "current", int(time.time() * 1000)),
            )


def _wider_checks(conn: sqlite3.Connection) -> None:
    """A table made by a build that was never released, from before one of its values was allowed. SQLite can't change a
    CHECK in place, and every "never mention my dad again" would have ended in an error there. A no-op anywhere else."""
    old = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'memory_kept_out'").fetchone()
    if old is None or "'hush'" in old["sql"]:
        return
    with tx() as c:
        c.execute("ALTER TABLE memory_kept_out RENAME TO memory_kept_out_before")
        c.execute(old["sql"].replace("('word', 'chat')", "('word', 'hush', 'chat')"))
        c.execute("INSERT INTO memory_kept_out SELECT what, kind, at_ms FROM memory_kept_out_before")
        c.execute("DROP TABLE memory_kept_out_before")


def _m002_split_thinking_and_namespace_jobs(conn: sqlite3.Connection) -> None:
    """v1 -> v2: split `preparing` into `building_context` + `thinking`, and
    namespace job kinds by owning service.

    Both are CHECK-constraint changes, and SQLite cannot alter a CHECK in
    place — the table has to be rebuilt. CREATE TABLE IF NOT EXISTS in
    schema.sql silently leaves an existing table on the OLD constraint, so
    without this an upgraded database would reject every new status value at
    runtime while looking perfectly healthy at startup.
    """
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='turns'").fetchone():
        return  # fresh database: schema.sql already built it correctly

    turns_ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='turns'").fetchone()
    jobs_ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='jobs'").fetchone()
    # The guard must cover EVERY table this migration touches. Checking only
    # `turns` meant a run that died partway through was treated as complete on
    # the next boot, leaving `jobs` on the old constraint permanently.
    if (turns_ddl and "building_context" in turns_ddl["sql"]
            and jobs_ddl and "GLOB" in jobs_ddl["sql"]):
        return

    # Three pragmas, each load-bearing, all set OUTSIDE the transaction:
    #
    #  foreign_keys=OFF     so the rebuild can drop and recreate tables others
    #                       reference.
    #  legacy_alter_table=ON  because since SQLite 3.25 `ALTER TABLE x RENAME
    #                       TO x_old` also REWRITES every other table's FK
    #                       clause to point at x_old. Dropping x_old then
    #                       leaves all of them dangling — measured here as 104
    #                       foreign_key_check violations before this was added.
    #
    # executescript() is also avoided below: it issues an implicit COMMIT,
    # which ends the transaction mid-rebuild.
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        with tx() as c:
            # ── turns: split `preparing` into building_context/thinking ──
            c.execute("ALTER TABLE turns RENAME TO turns_old")
            c.execute("""
                CREATE TABLE turns (
                    id                  TEXT    PRIMARY KEY,
                    conversation_id     TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    seq_in_conversation INTEGER NOT NULL,
                    status              TEXT    NOT NULL,
                    error_code          TEXT,
                    error_message       TEXT,
                    error_retryable     INTEGER,
                    retry_of_turn_id    TEXT    REFERENCES turns(id) ON DELETE SET NULL,
                    created_at          INTEGER NOT NULL,
                    completed_at        INTEGER,
                    CHECK (status IN ('queued','building_context','thinking','streaming','tool_running',
                                      'awaiting_input','completed','failed','cancelled')),
                    CHECK ((status IN ('completed','failed','cancelled')) = (completed_at IS NOT NULL)),
                    UNIQUE (conversation_id, seq_in_conversation)
                )
            """)
            c.execute("""
                INSERT INTO turns SELECT id, conversation_id, seq_in_conversation,
                       CASE status WHEN 'preparing' THEN 'building_context' ELSE status END,
                       error_code, error_message, error_retryable, retry_of_turn_id,
                       created_at, completed_at
                  FROM turns_old
            """)
            c.execute("DROP TABLE turns_old")
            c.execute("CREATE INDEX IF NOT EXISTS idx_turns_conversation"
                      " ON turns(conversation_id, seq_in_conversation)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_turns_live ON turns(status)"
                      " WHERE status NOT IN ('completed','failed','cancelled')")

            # ── jobs: namespace kinds by owning service ──
            # This table carries its own CHECK on `kind`, so simply UPDATEing
            # 'chat' to 'chat.reply' fails against the old constraint. It has
            # to be rebuilt too.
            c.execute("ALTER TABLE jobs RENAME TO jobs_old")
            c.execute("""
                CREATE TABLE jobs (
                    id               TEXT    PRIMARY KEY,
                    turn_id          TEXT    REFERENCES turns(id) ON DELETE CASCADE,
                    kind             TEXT    NOT NULL,
                    status           TEXT    NOT NULL,
                    idempotent       INTEGER NOT NULL DEFAULT 0,
                    cancellable      INTEGER NOT NULL DEFAULT 1,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    priority         INTEGER NOT NULL DEFAULT 0,
                    attempts         INTEGER NOT NULL DEFAULT 0,
                    max_attempts     INTEGER NOT NULL DEFAULT 1,
                    payload          TEXT    NOT NULL,
                    result           TEXT,
                    result_ref       TEXT    REFERENCES assets(id) ON DELETE SET NULL,
                    error            TEXT,
                    created_at       INTEGER NOT NULL,
                    started_at       INTEGER,
                    finished_at      INTEGER,
                    CHECK (kind GLOB 'chat.*' OR kind GLOB 'tool.*' OR kind GLOB 'asset.*'
                        OR kind GLOB 'context.*' OR kind GLOB 'workspace.*'
                        OR kind GLOB 'memory.*' OR kind GLOB 'maintenance.*'),
                    CHECK (status IN ('queued','running','completed','failed','cancelled')),
                    CHECK (max_attempts = 1 OR idempotent = 1)
                )
            """)
            c.execute("""
                INSERT INTO jobs SELECT id, turn_id,
                       CASE kind
                            WHEN 'chat'   THEN 'chat.reply'
                            WHEN 'tool'   THEN 'tool.run'
                            WHEN 'skill'  THEN 'tool.skill'
                            WHEN 'asset'  THEN 'asset.ingest'
                            WHEN 'memory' THEN 'memory.extract'
                            WHEN 'maintenance' THEN 'maintenance.sweep'
                            ELSE kind END,
                       status, idempotent, cancellable, cancel_requested, priority,
                       attempts, max_attempts, payload, result, result_ref, error,
                       created_at, started_at, finished_at
                  FROM jobs_old
            """)
            c.execute("DROP TABLE jobs_old")
            c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_queued ON jobs(priority DESC, created_at)"
                      " WHERE status = 'queued'")
            c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_turn ON jobs(turn_id)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_jobs_running ON jobs(status) WHERE status = 'running'")

        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise RuntimeError(
                f"migration 2 left {len(broken)} dangling reference(s) — refusing to "
                f"mark it applied. First: {tuple(broken[0])}"
            )
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _m004_record_the_code_that_ran(conn: sqlite3.Connection) -> None:
    """v3 -> v4: keep the source an execution actually ran.

    The session recorded stdout, stderr and the file diff — everything about
    the result and nothing about the cause. When a run produced a nearly empty
    Word document there was no way to tell whether the model had written thin
    code or the parser had mangled good code on its way in. A plain ADD COLUMN;
    no CHECK constraint is involved, so no table rebuild.
    """
    if not _has_table(conn, "execution_sessions"):
        return  # fresh database: schema.sql will build it with the column
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(execution_sessions)")}
    if "code" not in existing:
        conn.execute("ALTER TABLE execution_sessions ADD COLUMN code TEXT")


def _m005_pin_conversations(conn: sqlite3.Connection) -> None:
    """v4 -> v5: a timestamp rather than a flag.

    `pinned INTEGER` would say which conversations are pinned and nothing
    about their order, so a second pin would have to sort by `updated_at` and
    jump around the moment either chat was used. The time it was pinned is a
    stable order that costs the same column.
    """
    if not _has_table(conn, "conversations"):
        return  # fresh database: schema.sql will build it with the column
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(conversations)")}
    if "pinned_at" not in existing:
        conn.execute("ALTER TABLE conversations ADD COLUMN pinned_at INTEGER")


def _m007_persist_conversation_graphs(conn: sqlite3.Connection) -> None:
    """v6 -> v7: widen knowledge_nodes' type CHECK and add conversation_id.

    Rebuilt by DROP rather than the copy-into-a-new-table dance in _m002,
    because every row in these tables is DERIVED — nodes and edges are a cache
    over files and messages that are themselves still on disk. Dropping costs a
    re-index, never a fact. Preserving them would mean writing a data migration
    for a cache, which is work in exchange for nothing.

    Nothing is recreated here: init() runs schema.sql immediately after the
    migrations, and it rebuilds every dropped table in its current shape.
    """
    if not _has_table(conn, "knowledge_nodes"):
        return  # fresh database: schema.sql will build the current shape

    ddl = conn.execute(
        "SELECT sql FROM sqlite_master WHERE name='knowledge_nodes'").fetchone()
    if ddl and "conversation_id" in (ddl["sql"] or ""):
        return  # already at the new shape

    for table in ("cluster_members", "graph_clusters", "graph_chunk_state",
                  "entity_mentions", "node_aliases", "knowledge_edges",
                  "knowledge_nodes"):
        conn.execute(f"DROP TABLE IF EXISTS {table}")


def _m008_memory_conflict_lifecycle(conn: sqlite3.Connection) -> None:
    """v7 -> v8: give `memories` the same conflict lifecycle v2/world_model's
    `facts` already has.

    Plain ADD COLUMNs; no CHECK constraint touches the table, so no rebuild.
    See cognition/conflict.py for what actually populates these — this
    migration only makes room for it.
    """
    if not _has_table(conn, "memories"):
        return  # fresh database: schema.sql will build it with these columns
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(memories)")}
    if "superseded_by" not in existing:
        conn.execute("ALTER TABLE memories ADD COLUMN superseded_by TEXT "
                     "REFERENCES memories(id) ON DELETE SET NULL")
    if "supersedes" not in existing:
        conn.execute("ALTER TABLE memories ADD COLUMN supersedes TEXT")
    if "disputed" not in existing:
        conn.execute("ALTER TABLE memories ADD COLUMN disputed INTEGER NOT NULL DEFAULT 0")


def _m010_widen_asset_kind_check(conn: sqlite3.Connection) -> None:
    """v9 -> v10: let `assets.kind` hold 'pptx', 'docx', 'xlsx'.

    Measured live: every .pptx ever uploaded landed as `{"unsupported":
    True}` — assets/service.py::_extract_text() never had a branch for
    Office documents, even though python-pptx/python-docx/openpyxl were
    already declared dependencies and installed. Adding those branches
    (and the matching `_EXT_KIND` entries) is a pure Python-side change,
    but the very next real upload hit `sqlite3.IntegrityError: CHECK
    constraint failed: kind IN (...)` — the CHECK here still only knew
    the OLD nine kinds. Same rebuild `_m002` already established the
    pattern for: SQLite cannot ALTER a CHECK in place, and `assets` holds
    real uploaded files, not a derived cache, so this copies the data
    across rather than dropping the table the way `_m007` could afford to
    for `knowledge_nodes`.
    """
    if not _has_table(conn, "assets"):
        return  # fresh database: schema.sql already builds the widened CHECK

    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='assets'").fetchone()
    if ddl and "'pptx'" in (ddl["sql"] or ""):
        return  # already at the new shape

    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        with tx() as c:
            c.execute("ALTER TABLE assets RENAME TO assets_old")
            c.execute("""
                CREATE TABLE assets (
                    id             TEXT    PRIMARY KEY,
                    kind           TEXT    NOT NULL,
                    source         TEXT    NOT NULL,
                    original_name  TEXT    NOT NULL,
                    path           TEXT    NOT NULL,
                    sha256         TEXT    NOT NULL,
                    bytes          INTEGER NOT NULL,
                    mime           TEXT,
                    status         TEXT    NOT NULL DEFAULT 'ingesting',
                    extracted_text TEXT,
                    page_count     INTEGER,
                    metadata       TEXT,
                    created_at     INTEGER NOT NULL,
                    ingested_at    INTEGER,
                    CHECK (kind IN ('pdf','image','audio','video','text','code','screenshot',
                                    'transcript','archive','other','pptx','docx','xlsx')),
                    CHECK (source IN ('upload','screenshot','recording','watch_folder','tool_output')),
                    CHECK (status IN ('ingesting','ready','failed'))
                )
            """)
            c.execute("""
                INSERT INTO assets SELECT id, kind, source, original_name, path, sha256,
                       bytes, mime, status, extracted_text, page_count, metadata,
                       created_at, ingested_at
                  FROM assets_old
            """)
            c.execute("DROP TABLE assets_old")
            c.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_sha ON assets(sha256)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_assets_status"
                      " ON assets(status) WHERE status != 'ready'")

        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise RuntimeError(
                f"migration 10 left {len(broken)} dangling reference(s) — refusing to "
                f"mark it applied. First: {tuple(broken[0])}"
            )
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _m012_memory_topic_and_kind(conn: sqlite3.Connection) -> None:
    """v11 -> v12: room for what a memory is about and what sort it is.

    Plain ADD COLUMNs, no CHECK constraint, so no rebuild. Rows are NOT
    classified here: that is deterministic Python in cognition/topics.py, run
    by the memory service on first use, and a migration should not import
    application code.
    """
    if not _has_table(conn, "memories"):
        return  # fresh database: schema.sql will build it with these columns
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(memories)")}
    if "topic" not in existing:
        conn.execute("ALTER TABLE memories ADD COLUMN topic TEXT")
    if "kind" not in existing:
        conn.execute("ALTER TABLE memories ADD COLUMN kind TEXT NOT NULL DEFAULT 'fact'")


def _m015_study_evidence_and_state(conn: sqlite3.Connection) -> None:
    """v14 -> v15: a prediction's memory evidence, and the lesson state table.

    The new table comes from schema.sql (CREATE IF NOT EXISTS). Only the column
    on an existing v14 table needs an ALTER, and only when the table exists: a
    fresh database gets both from schema.sql.
    """
    if not _has_table(conn, "study_attempts"):
        return
    existing = {r["name"] for r in conn.execute("PRAGMA table_info(study_attempts)")}
    if "memory_entry_id" not in existing:
        conn.execute("ALTER TABLE study_attempts ADD COLUMN memory_entry_id TEXT")


def _m017_workspace_node_kind(conn: sqlite3.Connection) -> None:
    """v16 -> v17: let `workspaces.kind` be 'node'.

    The pptx skill builds decks with pptxgenjs, so a deck's script is a `.js`
    file kept in a workspace. Measured 2026-11-22: create_workspace kind 'node'
    failed with "CHECK constraint failed: kind IN (...)" and the model stored
    its deck in a 'shell' workspace instead. Same rebuild as `_m010`: SQLite
    cannot ALTER a CHECK, and workspaces hold user work, so the rows are copied.
    """
    if not _has_table(conn, "workspaces"):
        return  # fresh database: schema.sql already builds the widened CHECK
    ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='workspaces'").fetchone()
    if ddl and "'node'" in (ddl["sql"] or ""):
        return

    conn.execute("PRAGMA foreign_keys = OFF")
    # Keeps workspace_versions' REFERENCES workspaces(id) pointing at the new
    # table rather than being rewritten to follow the rename.
    conn.execute("PRAGMA legacy_alter_table = ON")
    try:
        with tx() as c:
            c.execute("ALTER TABLE workspaces RENAME TO workspaces_old")
            c.execute("""
                CREATE TABLE workspaces (
                    id              TEXT    PRIMARY KEY,
                    kind            TEXT    NOT NULL,
                    title           TEXT    NOT NULL,
                    origin_turn_id  TEXT    REFERENCES turns(id) ON DELETE SET NULL,
                    current_version INTEGER NOT NULL DEFAULT 1,
                    created_at      INTEGER NOT NULL,
                    updated_at      INTEGER NOT NULL,
                    CHECK (kind IN ('react','python','node','markdown','html','notebook','doc','shell'))
                )
            """)
            c.execute("""
                INSERT INTO workspaces SELECT id, kind, title, origin_turn_id,
                       current_version, created_at, updated_at
                  FROM workspaces_old
            """)
            c.execute("DROP TABLE workspaces_old")

        # Only the tables this rebuild touched: a database can already hold
        # unrelated dangling rows (measured: 140 in asset_chunks), and those
        # must not block this migration forever.
        broken = (conn.execute("PRAGMA foreign_key_check(workspaces)").fetchall()
                  + conn.execute("PRAGMA foreign_key_check(workspace_versions)").fetchall())
        if broken:
            raise RuntimeError(
                f"migration 17 left {len(broken)} dangling reference(s) — refusing to "
                f"mark it applied. First: {tuple(broken[0])}"
            )
    finally:
        conn.execute("PRAGMA legacy_alter_table = OFF")
        conn.execute("PRAGMA foreign_keys = ON")


def _m019_keep_the_mirror_on(conn: sqlite3.Connection) -> None:
    """v18 -> v19: the Privacy Mirror is off until somebody asks for it (settings/service.py mirror_on).

    It was on by itself before, and whoever never touched the switch has nothing stored. With only the default turned round,
    their names and addresses would have gone out as written from one update to the next, with nobody told."""
    if not _has_table(conn, "settings"):
        return  # a new database: nobody was promised anything
    conn.execute("INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES ('privacy.mirror_enabled', '\"on\"', ?)",
                 (int(time.time() * 1000),))


def _m020_read_the_account_again(conn: sqlite3.Connection) -> None:
    """v19 -> v20: chats and replies from Primnox Web that this PC couldn't write down were counted as taken. They are still on the
    account: read once from the beginning, they come, and what is here already is passed over."""
    if _has_table(conn, "sync_accounts"):
        conn.execute("UPDATE sync_accounts SET cursor = 0")


_MIGRATIONS = [
    (2, "split_thinking_and_namespace_jobs", _m002_split_thinking_and_namespace_jobs),
    (4, "record_the_code_that_ran", _m004_record_the_code_that_ran),
    (5, "pin_conversations", _m005_pin_conversations),
    (7, "persist_conversation_graphs", _m007_persist_conversation_graphs),
    (8, "memory_conflict_lifecycle", _m008_memory_conflict_lifecycle),
    (10, "widen_asset_kind_check", _m010_widen_asset_kind_check),
    (12, "memory_topic_and_kind", _m012_memory_topic_and_kind),
    (15, "study_evidence_and_state", _m015_study_evidence_and_state),
    (17, "workspace_node_kind", _m017_workspace_node_kind),
    (19, "keep_the_mirror_on", _m019_keep_the_mirror_on),
    (20, "read_the_account_again", _m020_read_the_account_again),
]


def _keep_partial_reply(c, turn_id: str, now: int) -> None:
    from ..ids import MSG, new_id

    if c.execute("SELECT 1 FROM messages WHERE turn_id = ? AND role = 'assistant'",
                 (turn_id,)).fetchone():
        return
    text = "".join(
        json.loads(r["payload"]).get("text") or ""
        for r in c.execute("SELECT payload FROM events WHERE turn_id = ? AND kind = 'token'"
                           " ORDER BY sequence", (turn_id,))
    )
    if text.strip():
        c.execute("INSERT INTO messages (id,turn_id,role,text,partial,blocks,created_at)"
                  " VALUES (?,?,'assistant',?,1,'[]',?)", (new_id(MSG), turn_id, text, now))


def sweep_on_boot() -> dict:
    """CRS §10.3 — nothing may stay non-terminal across a restart.

    A crash leaves jobs in `running` and turns mid-flight. Left alone they are
    invisible zombies: the UI shows a spinner forever and the scheduler never
    picks them up again because they are not `queued`.
    """
    # Lazy, because `kernel.events` imports this module. By the time a sweep
    # runs the event system is fully loaded, so the cycle never materialises.
    from ..kernel.events import bus

    now = int(time.time() * 1000)
    pending: list[dict] = []
    with tx() as c:
        requeued = c.execute(
            "UPDATE jobs SET status='queued', started_at=NULL "
            " WHERE status='running' AND idempotent=1"
        ).rowcount
        failed_jobs = c.execute(
            "UPDATE jobs SET status='failed', error='interrupted by shutdown', finished_at=? "
            " WHERE status='running' AND idempotent=0",
            (now,),
        ).rowcount

        # Read the doomed turns before updating them, so each one can be
        # announced. Changing the row without emitting anything leaves a
        # reconnecting client showing "Writing" forever — it never learns the
        # turn died, which is the stuck-spinner defect this whole rewrite is
        # meant to eliminate.
        doomed = c.execute(
            "SELECT id, conversation_id FROM turns"
            " WHERE status NOT IN ('completed','failed','cancelled')"
        ).fetchall()

        # A reply being written has no message row yet, only its token events,
        # so without this the half the person watched arrive vanishes on reload.
        for row in doomed:
            _keep_partial_reply(c, row["id"], now)

        # The same words the live event carries: a chat opened after the restart
        # read the stored "interrupted by shutdown" instead (seen 2026-12-20).
        failed_turns = c.execute(
            "UPDATE turns SET status='failed', error_code='internal', "
            "       error_message=?, error_retryable=1, completed_at=? "
            " WHERE status NOT IN ('completed','failed','cancelled')",
            (INTERRUPTED, now),
        ).rowcount

        for row in doomed:
            pending.append(bus.emit(
                "turn.failed",
                {"code": "internal",
                 "message": INTERRUPTED,
                 "retryable": True},
                conversation_id=row["conversation_id"], turn_id=row["id"], conn=c,
            ))

    # After COMMIT, never inside it (§4.2.3).
    bus.deferred_fanout(pending)
    return {"jobs_requeued": requeued, "jobs_failed": failed_jobs, "turns_failed": failed_turns}
