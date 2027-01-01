-- ============================================================================
-- Primnox V2 — primnox.db
-- Conforms to CRS/1.0 (docs/CONVERSATION_RUNTIME_SPEC.md)
--
-- One database. Every state change and its event commit together (CRS §4.2),
-- which is only possible because they live here together (CRS §4.1).
-- ============================================================================

-- ── Connection setup ────────────────────────────────────────────────────────
-- CRS §4.3. foreign_keys is PER-CONNECTION in SQLite and must be set on every
-- connection the pool hands out, not once at startup.

PRAGMA journal_mode = WAL;
PRAGMA synchronous  = NORMAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;


-- ── Migrations ──────────────────────────────────────────────────────────────
-- CRS §4.4. Forward-only, idempotent. The runtime refuses to start against a
-- version it does not understand rather than corrupting it.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     INTEGER PRIMARY KEY,
    name        TEXT    NOT NULL,
    applied_at  INTEGER NOT NULL
);


-- ── Global event sequence ───────────────────────────────────────────────────
-- CRS §3.1. A single counter row, incremented inside the same transaction as
-- the event insert. NOT AUTOINCREMENT: a rolled-back AUTOINCREMENT burns its
-- value and leaves a permanent gap, which destroys the client's ability to
-- tell "nothing happened" from "I missed something".
--
-- This serializes event appends on one row. Costs nothing — WAL already
-- permits exactly one writer.

CREATE TABLE IF NOT EXISTS event_seq (
    id                INTEGER PRIMARY KEY CHECK (id = 1),
    value             INTEGER NOT NULL DEFAULT 0,
    min_retained_seq  INTEGER NOT NULL DEFAULT 0   -- CRS §3.7.2
);
INSERT OR IGNORE INTO event_seq (id, value, min_retained_seq) VALUES (1, 0, 0);


-- ── Conversations ───────────────────────────────────────────────────────────
-- Owns turns. Owns nothing else. Deleting one must not delete the workspaces
-- or assets it referenced (CRS §2.1).

CREATE TABLE IF NOT EXISTS folders (
    id          TEXT    PRIMARY KEY,
    name        TEXT    NOT NULL,
    created_at  INTEGER NOT NULL
);

-- What the user wants every chat in a project to follow. Its own table so that
-- adding it needed no change to `folders`.
CREATE TABLE IF NOT EXISTS folder_instructions (
    folder_id   TEXT    PRIMARY KEY REFERENCES folders(id) ON DELETE CASCADE,
    text        TEXT    NOT NULL,
    updated_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id          TEXT    PRIMARY KEY,          -- conv_<uuid7>
    title       TEXT    NOT NULL DEFAULT 'New Chat',
    folder_id   TEXT    REFERENCES folders(id) ON DELETE SET NULL,
    incognito   INTEGER NOT NULL DEFAULT 0,   -- immutable after creation
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    archived_at INTEGER,
    pinned_at   INTEGER                       -- when, not whether: pins keep their order
);

-- Chats started with memory off. A side table rather than a column so the
-- schema version does not move: a build that has never heard of it still opens
-- this database, and just ignores the table.
CREATE TABLE IF NOT EXISTS conversation_memory_off (
    conversation_id TEXT PRIMARY KEY
);

-- Who gave a chat its name (chat/titles.py): 'model' or 'person'; none, its first words or a name from before. And how many replies it had
-- when the model last looked at it. A side table for the same reason as above.
CREATE TABLE IF NOT EXISTS conversation_names (
    conversation_id TEXT    PRIMARY KEY,
    given_by        TEXT    NOT NULL,
    looked_at       INTEGER NOT NULL DEFAULT 0
);

-- A chat's tile on the desk, designed by the model (chat/tiles.py): JSON of a
-- few short strings. A side table for the same reason as above.
CREATE TABLE IF NOT EXISTS conversation_tiles (
    conversation_id TEXT    PRIMARY KEY,
    tile            TEXT    NOT NULL,
    made_at         INTEGER NOT NULL
);

-- Projects whose chats leave memory alone, both ways. Same reason as above for
-- being a side table.
CREATE TABLE IF NOT EXISTS folder_memory_off (
    folder_id TEXT PRIMARY KEY
);

CREATE INDEX IF NOT EXISTS idx_conversations_updated
    ON conversations(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_folder
    ON conversations(folder_id) WHERE folder_id IS NOT NULL;


-- ── Turns ───────────────────────────────────────────────────────────────────
-- The abstraction V1 lacks entirely. One user message, one response, every
-- job that response required.

CREATE TABLE IF NOT EXISTS turns (
    id                  TEXT    PRIMARY KEY,   -- turn_<uuid7>
    conversation_id     TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    seq_in_conversation INTEGER NOT NULL,
    status              TEXT    NOT NULL,
    error_code          TEXT,
    error_message       TEXT,
    error_retryable     INTEGER,
    retry_of_turn_id    TEXT    REFERENCES turns(id) ON DELETE SET NULL,
    created_at          INTEGER NOT NULL,
    completed_at        INTEGER,

    -- CRS §5.1. `building_context` and `thinking` are deliberately distinct
    -- from `streaming`: "assembling the prompt", "waiting for the first token"
    -- and "tokens arriving" are three different things to a user, and
    -- collapsing them is how V1 ended up unable to say anything more useful
    -- than a global spinner. `awaiting_input` is required by the permission
    -- flow, which otherwise has no state to park in.
    CHECK (status IN ('queued','building_context','thinking','streaming','tool_running',
                      'awaiting_input','completed','failed','cancelled')),
    -- CRS §5.2.3: terminal turns carry a completion time; live ones do not
    CHECK ((status IN ('completed','failed','cancelled')) = (completed_at IS NOT NULL)),
    UNIQUE (conversation_id, seq_in_conversation)
);

CREATE INDEX IF NOT EXISTS idx_turns_conversation
    ON turns(conversation_id, seq_in_conversation);
-- Boot sweep (CRS §10.3.2) reads exactly this.
CREATE INDEX IF NOT EXISTS idx_turns_live
    ON turns(status) WHERE status NOT IN ('completed','failed','cancelled');


-- ── Messages ────────────────────────────────────────────────────────────────
-- `text` is what the user sees. `model_text` is what was actually sent to the
-- model (extracted file contents, injected context). V1 conflated these and
-- the file-chip display bug came out of it.

CREATE TABLE IF NOT EXISTS messages (
    id          TEXT    PRIMARY KEY,           -- msg_<uuid7>
    turn_id     TEXT    NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    role        TEXT    NOT NULL CHECK (role IN ('user','assistant','system')),
    text        TEXT    NOT NULL,
    model_text  TEXT,
    partial     INTEGER NOT NULL DEFAULT 0,    -- CRS §9.3: cancelled turns keep their text
    blocks      TEXT,                          -- JSON: tool_call / tool_result / cards
    usage       TEXT,                          -- JSON: tokens, model, duration
    created_at  INTEGER NOT NULL,

    -- CRS §2.2: at most one assistant message per turn
    UNIQUE (turn_id, role)
);

CREATE INDEX IF NOT EXISTS idx_messages_turn ON messages(turn_id);

-- What the person said while a turn ran, besides the message it began with: their answer to a question that was
-- asked on a card, or a note sent while it worked (question NULL). Read with their message: chat/told.py.
CREATE TABLE IF NOT EXISTS turn_said (
    turn_id     TEXT    NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    n           INTEGER NOT NULL,
    question    TEXT,
    text        TEXT    NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (turn_id, n)
);
CREATE INDEX IF NOT EXISTS idx_turns_retry ON turns(retry_of_turn_id) WHERE retry_of_turn_id IS NOT NULL;

-- ── Assets ──────────────────────────────────────────────────────────────────
-- Content-addressed. Ingestion is a job, not inline work in an HTTP handler.
-- Defined before jobs and turn_assets because both reference it.

CREATE TABLE IF NOT EXISTS assets (
    id             TEXT    PRIMARY KEY,        -- asset_<uuid7>
    kind           TEXT    NOT NULL,
    source         TEXT    NOT NULL,
    original_name  TEXT    NOT NULL,
    path           TEXT    NOT NULL,           -- appdata/assets/<sha256[0:2]>/<sha256>
    sha256         TEXT    NOT NULL,
    bytes          INTEGER NOT NULL,
    mime           TEXT,
    status         TEXT    NOT NULL DEFAULT 'ingesting',
    extracted_text TEXT,
    page_count     INTEGER,
    metadata       TEXT,                       -- JSON: ocr_required, truncated, …
    created_at     INTEGER NOT NULL,
    ingested_at    INTEGER,

    CHECK (kind IN ('pdf','image','audio','video','text','code','screenshot',
                    'transcript','archive','other','pptx','docx','xlsx')),
    CHECK (source IN ('upload','screenshot','recording','watch_folder','tool_output')),
    CHECK (status IN ('ingesting','ready','failed'))
);

-- CRS §2.6: identical bytes deduplicate to one asset.
CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_sha ON assets(sha256);
CREATE INDEX IF NOT EXISTS idx_assets_status
    ON assets(status) WHERE status != 'ready';

CREATE TABLE IF NOT EXISTS asset_chunks (
    id          TEXT    PRIMARY KEY,
    asset_id    TEXT    NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    ordinal     INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    page        INTEGER,
    metadata    TEXT,
    UNIQUE (asset_id, ordinal)
);

CREATE TABLE IF NOT EXISTS asset_embeddings (
    chunk_id    TEXT    PRIMARY KEY REFERENCES asset_chunks(id) ON DELETE CASCADE,
    model       TEXT    NOT NULL,
    dim         INTEGER NOT NULL,
    vector      BLOB    NOT NULL,
    created_at  INTEGER NOT NULL
);

-- Asset lineage. A workspace gets version history and revert; an asset got
-- neither, so "regenerate that deck" silently replaced the old one with no way
-- back. This closes that asymmetry.
--
-- It stores no bytes, unlike workspace_files, and does not need to: assets are
-- content-addressed and deduplicated by sha256, so a regenerated deck is
-- already a distinct row at its own path. Superseding is therefore a matter of
-- recording the order, not of copying anything.
--
-- asset_id is deliberately NOT unique. Reverting appends a new version that
-- points back at an existing asset — history is append-only, the same rule
-- workspace_versions follows, so "undo that" is itself undoable.
CREATE TABLE IF NOT EXISTS asset_versions (
    lineage_id         TEXT    NOT NULL,
    version            INTEGER NOT NULL,
    asset_id           TEXT    NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    summary            TEXT,
    created_by_turn_id TEXT    REFERENCES turns(id) ON DELETE SET NULL,
    created_at         INTEGER NOT NULL,
    PRIMARY KEY (lineage_id, version)
);

-- Asset → lineage. Not unique: an asset appears twice in its lineage once it
-- has been reverted to.
CREATE INDEX IF NOT EXISTS idx_asset_versions_asset ON asset_versions(asset_id);
CREATE INDEX IF NOT EXISTS idx_asset_versions_turn ON asset_versions(created_by_turn_id);

-- Turn ↔ asset references. A turn references assets; it does not own them.
CREATE TABLE IF NOT EXISTS turn_assets (
    turn_id   TEXT NOT NULL REFERENCES turns(id)   ON DELETE CASCADE,
    asset_id  TEXT NOT NULL REFERENCES assets(id)  ON DELETE CASCADE,
    PRIMARY KEY (turn_id, asset_id)
);


-- ── Jobs ────────────────────────────────────────────────────────────────────
-- turn_id NULL = ambient or maintenance work (CRS §2.2).

CREATE TABLE IF NOT EXISTS jobs (
    id               TEXT    PRIMARY KEY,      -- job_<uuid7>
    turn_id          TEXT    REFERENCES turns(id) ON DELETE CASCADE,
    kind             TEXT    NOT NULL,
    status           TEXT    NOT NULL,
    idempotent       INTEGER NOT NULL DEFAULT 0,
    cancellable      INTEGER NOT NULL DEFAULT 1,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    priority         INTEGER NOT NULL DEFAULT 0,
    attempts         INTEGER NOT NULL DEFAULT 0,
    max_attempts     INTEGER NOT NULL DEFAULT 1,
    payload          TEXT    NOT NULL,         -- JSON
    result           TEXT,                     -- JSON
    result_ref       TEXT    REFERENCES assets(id) ON DELETE SET NULL,  -- CRS §6.2.4
    error            TEXT,
    created_at       INTEGER NOT NULL,
    started_at       INTEGER,
    finished_at      INTEGER,

    -- Namespaced by owning service (chat.reply, tool.python, asset.ocr…), so a
    -- new job kind is a registration inside a service rather than a schema
    -- migration — while still making an unnamespaced kind impossible.
    CHECK (kind GLOB 'chat.*' OR kind GLOB 'tool.*' OR kind GLOB 'asset.*'
        OR kind GLOB 'context.*' OR kind GLOB 'workspace.*'
        OR kind GLOB 'memory.*' OR kind GLOB 'maintenance.*'),
    CHECK (status IN ('queued','running','completed','failed','cancelled')),
    -- CRS §6.2.3: automatic retry is only legal for idempotent jobs
    CHECK (max_attempts = 1 OR idempotent = 1)
);

-- The scheduler's hot path.
CREATE INDEX IF NOT EXISTS idx_jobs_queued
    ON jobs(priority DESC, created_at) WHERE status = 'queued';
CREATE INDEX IF NOT EXISTS idx_jobs_turn      ON jobs(turn_id);
-- Boot sweep (CRS §10.3.1).
CREATE INDEX IF NOT EXISTS idx_jobs_running   ON jobs(status) WHERE status = 'running';


-- ── Events ──────────────────────────────────────────────────────────────────
-- Append-only. Committed before delivery (CRS §3.4). Recovery mechanism, NOT
-- the history — history is reconstructable from the tables above with no
-- reference to this one (CRS §3.3).
--
-- Ambient events are never written here (CRS §11.1.2).

CREATE TABLE IF NOT EXISTS events (
    sequence        INTEGER PRIMARY KEY,       -- global, gapless, from event_seq
    event_id        TEXT    NOT NULL UNIQUE,   -- evt_<uuid7>
    ts              INTEGER NOT NULL,          -- informational only (CRS §13.3.2)
    scope           TEXT    NOT NULL,
    conversation_id TEXT    REFERENCES conversations(id) ON DELETE CASCADE,
    turn_id         TEXT    REFERENCES turns(id)         ON DELETE CASCADE,
    kind            TEXT    NOT NULL,
    payload         TEXT    NOT NULL,          -- JSON

    CHECK (scope IN ('conversation','ambient','system')),
    -- CRS §3.2: conversation-scoped events must name their conversation
    CHECK ((scope = 'conversation') = (conversation_id IS NOT NULL))
);

-- The reconnect query (CRS §8.1/§8.2): everything after the cursor, filtered
-- to the conversations this client has open.
CREATE INDEX IF NOT EXISTS idx_events_replay
    ON events(sequence, conversation_id);
-- Deleting a chat takes its events with it, and SQLite looks for them by this column: without an index
-- each delete read the whole log (80 ms at 800,000 events, 2 ms with it). The other foreign keys that
-- a deleted chat or turn is looked up by are indexed for the same reason, beside their tables.
CREATE INDEX IF NOT EXISTS idx_events_conversation ON events(conversation_id);
CREATE INDEX IF NOT EXISTS idx_events_turn
    ON events(turn_id) WHERE turn_id IS NOT NULL;


-- ── Workspaces ──────────────────────────────────────────────────────────────
-- Generated artifacts stop living inside message text. Versioned, because
-- "only modify line 742" and "undo that" are what break V1 today.
--
-- ON DELETE SET NULL on origin_turn_id, not CASCADE: a workspace must survive
-- the deletion of the conversation that produced it (CRS §2.5).

CREATE TABLE IF NOT EXISTS workspaces (
    id              TEXT    PRIMARY KEY,       -- ws_<uuid7>
    kind            TEXT    NOT NULL,
    title           TEXT    NOT NULL,
    origin_turn_id  TEXT    REFERENCES turns(id) ON DELETE SET NULL,
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL,

    CHECK (kind IN ('react','python','node','markdown','html','notebook','doc','shell'))
);

CREATE TABLE IF NOT EXISTS workspace_versions (
    workspace_id       TEXT    NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    version            INTEGER NOT NULL,
    created_by_turn_id TEXT    REFERENCES turns(id) ON DELETE SET NULL,
    summary            TEXT,
    created_at         INTEGER NOT NULL,
    PRIMARY KEY (workspace_id, version)
);

CREATE TABLE IF NOT EXISTS workspace_files (
    workspace_id TEXT    NOT NULL,
    version      INTEGER NOT NULL,
    path         TEXT    NOT NULL,
    content      TEXT    NOT NULL,
    PRIMARY KEY (workspace_id, version, path),
    FOREIGN KEY (workspace_id, version)
        REFERENCES workspace_versions(workspace_id, version) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS turn_workspaces (
    turn_id      TEXT NOT NULL REFERENCES turns(id)      ON DELETE CASCADE,
    workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    PRIMARY KEY (turn_id, workspace_id)
);


-- ── Execution sessions ──────────────────────────────────────────────────────
-- The Sandbox Manager is a KERNEL service, not a helper under the tool
-- service: tools do not execute code, they request execution. Every run is an
-- object for the same reason a Turn is — a subprocess that isn't addressable
-- cannot be cancelled, attributed, or shown to the user afterwards.
--
-- workspace_id is ON DELETE SET NULL: an execution's logs and snapshot stay
-- meaningful after the workspace it touched is gone.

CREATE TABLE IF NOT EXISTS execution_sessions (
    id           TEXT    PRIMARY KEY,          -- exec_<uuid7>
    job_id       TEXT    REFERENCES jobs(id)       ON DELETE CASCADE,
    turn_id      TEXT    REFERENCES turns(id)      ON DELETE CASCADE,
    workspace_id TEXT    REFERENCES workspaces(id) ON DELETE SET NULL,
    runtime      TEXT    NOT NULL,
    manifest     TEXT    NOT NULL,             -- JSON permission manifest
    status       TEXT    NOT NULL,
    backend      TEXT,                         -- appcontainer | windows
    exit_code    INTEGER,
    stdout       TEXT,
    stderr       TEXT,
    snapshot     TEXT,                         -- JSON: created/modified/deleted
    session_dir  TEXT,
    code         TEXT,                         -- the source that actually ran
    error        TEXT,
    created_at   INTEGER NOT NULL,
    started_at   INTEGER,
    finished_at  INTEGER,

    CHECK (runtime IN ('python','node','shell')),
    CHECK (status IN ('created','running','completed','failed','cancelled','destroyed'))
);

CREATE INDEX IF NOT EXISTS idx_exec_job  ON execution_sessions(job_id);
CREATE INDEX IF NOT EXISTS idx_exec_turn ON execution_sessions(turn_id);
-- Boot sweep: a session left running is a process that outlived its runtime.
CREATE INDEX IF NOT EXISTS idx_exec_live
    ON execution_sessions(status) WHERE status IN ('created','running');


-- ── Knowledge graph ─────────────────────────────────────────────────────────
-- V2.2. The graph is built BEFORE the user asks, incrementally, and the model
-- queries it rather than generating it. That inversion is the whole point: a
-- 1.5B model can use a rich graph it could never have built.
--
-- V1 had a graph too (server.py /api/graph) but it was a picture, not an index:
-- recomputed from scratch on every request, never persisted, edges untyped, and
-- read by nothing but a <canvas>. The chat model never once saw it. What makes
-- this one different is the retrieval path, not the node/edge shape.
--
-- `scope` is the resolution namespace: an asset id, a workspace id, or '*' for
-- global. It is a plain NOT NULL string rather than a nullable asset_id because
-- SQLite treats NULLs as distinct in a UNIQUE index, so a nullable column would
-- let every global entity insert a duplicate of itself forever.

-- `key` is Graphify's own node id — a stable slug derived from path + symbol
-- (`primnox2_assets_service_ingest_bytes`). It is NOT re-normalised here: by
-- the time a node reaches this table Graphify's resolver chain has already
-- decided what is the same symbol, and a second normalisation pass on top of a
-- resolved identity can only merge things that were deliberately kept apart.
-- Reusing it also makes re-import an idempotent upsert rather than a diff.
--
-- source_file / source_location are first-class columns, not metadata JSON:
-- they are the citation, which is the entire reason a graph hit is useful.

CREATE TABLE IF NOT EXISTS knowledge_nodes (
    id              TEXT    PRIMARY KEY,       -- node_<uuid7>
    label           TEXT    NOT NULL,          -- display form: `ingest_bytes()`
    key             TEXT    NOT NULL,          -- Graphify node id
    type            TEXT    NOT NULL,
    file_type       TEXT,                      -- code | rationale | document
    source_file     TEXT,
    source_location TEXT,                      -- 'L58'
    scope           TEXT    NOT NULL,          -- 'conv:<id>' | 'ws:<id>' | 'asset:<id>' | '*'
    asset_id        TEXT    REFERENCES assets(id)        ON DELETE CASCADE,
    workspace_id    TEXT    REFERENCES workspaces(id)    ON DELETE CASCADE,
    -- A conversation's own graph. Set for scope='conv:<id>' so the graph is
    -- deleted by the same foreign key that deletes the conversation: a chat and
    -- what was derived from it must not be able to outlive each other.
    conversation_id TEXT    REFERENCES conversations(id) ON DELETE CASCADE,
    parent_id       TEXT    REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    salience        REAL    NOT NULL DEFAULT 0,   -- conversation graphs: mention count
    metadata        TEXT,                      -- JSON
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL,

    CHECK (type IN ('file','module','section','class','function',
                    'rationale','entity','concept',
                    -- conversation-graph kinds
                    'decision','tool','asset')),
    UNIQUE (scope, key)
);

CREATE INDEX IF NOT EXISTS idx_knodes_conv
    ON knowledge_nodes(conversation_id) WHERE conversation_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_knodes_scope  ON knowledge_nodes(scope, type);
CREATE INDEX IF NOT EXISTS idx_knodes_key    ON knowledge_nodes(key);
CREATE INDEX IF NOT EXISTS idx_knodes_asset  ON knowledge_nodes(asset_id) WHERE asset_id IS NOT NULL;

-- `confidence` is a tier, not a float, and the vocabulary is Graphify's own
-- (ARCHITECTURE.md "Confidence labels") so mirroring its output is lossless:
--   EXTRACTED — explicitly stated in the source: an import, a direct call.
--   INFERRED  — a reasonable deduction: call-graph second pass, co-occurrence.
--   AMBIGUOUS — uncertain; surfaced for human review rather than trusted.
-- A tier is also what makes eviction possible. Without a floor to discard
-- against, the graph only ever grows.

-- `context` is the relation SITE kind — call, import, decorator, parameter_type,
-- return_type, generic_arg. Graphify's query surface filters on it, so it is a
-- column rather than metadata: "who calls X" and "who type-hints X" are
-- different questions over the same pair of nodes.
--
-- source_file/source_location here are the site of the RELATION, not of either
-- endpoint's definition — so "who calls ingest_bytes" cites the call line, not
-- the caller's def line.

CREATE TABLE IF NOT EXISTS knowledge_edges (
    id               TEXT    PRIMARY KEY,      -- edge_<uuid7>
    source_id        TEXT    NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    target_id        TEXT    NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    relation         TEXT    NOT NULL,         -- calls | contains | imports | rationale_for | …
    -- NOT NULL with an empty-string default, never nullable: `context` is part
    -- of the uniqueness key below, and SQLite treats NULLs as DISTINCT in a
    -- UNIQUE index — a nullable column would let the same contextless edge
    -- insert without limit, which is exactly the duplicate this key prevents.
    context          TEXT    NOT NULL DEFAULT '',
    confidence       TEXT    NOT NULL,
    confidence_score REAL,
    weight           REAL    NOT NULL DEFAULT 1.0,
    source_file      TEXT,
    source_location  TEXT,
    chunk_id         TEXT    REFERENCES asset_chunks(id) ON DELETE SET NULL,
    created_at       INTEGER NOT NULL,

    CHECK (confidence IN ('EXTRACTED','INFERRED','AMBIGUOUS')),
    -- A node that calls itself carries no retrieval value — the neighbour walk
    -- already has the node. Recursive functions are the common source; the
    -- importer drops these rather than letting one crash a whole build.
    CHECK (source_id != target_id),
    UNIQUE (source_id, target_id, relation, context)
);

CREATE INDEX IF NOT EXISTS idx_kedges_source ON knowledge_edges(source_id);
CREATE INDEX IF NOT EXISTS idx_kedges_target ON knowledge_edges(target_id);

-- How a graph hit becomes prose. A query walks nodes, then follows mentions
-- back to the chunks that produced them — the model receives paragraphs with
-- citations, never an adjacency list.
CREATE TABLE IF NOT EXISTS entity_mentions (
    node_id   TEXT    NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    chunk_id  TEXT    NOT NULL REFERENCES asset_chunks(id)    ON DELETE CASCADE,
    count     INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (node_id, chunk_id)
);

CREATE INDEX IF NOT EXISTS idx_mentions_chunk ON entity_mentions(chunk_id);

-- Entity resolution. `PaymentGateway`, `payment gateway` and `the gateway` are
-- one concept; without this they are three disconnected subgraphs, which is
-- worse than noise because it is confidently fragmented.
CREATE TABLE IF NOT EXISTS node_aliases (
    alias_key TEXT NOT NULL,
    scope     TEXT NOT NULL,
    node_id   TEXT NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    PRIMARY KEY (scope, alias_key)
);

CREATE TABLE IF NOT EXISTS graph_clusters (
    id         TEXT    PRIMARY KEY,            -- clus_<uuid7>
    label      TEXT    NOT NULL,
    scope      TEXT    NOT NULL,
    size       INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS cluster_members (
    cluster_id TEXT NOT NULL REFERENCES graph_clusters(id)  ON DELETE CASCADE,
    node_id    TEXT NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
    PRIMARY KEY (cluster_id, node_id)
);

-- Incremental rebuild. Editing one file must not re-extract the other 599
-- chunks. The hash says whether a chunk's text actually changed; the bitmask
-- says which passes have already run over it.
CREATE TABLE IF NOT EXISTS graph_chunk_state (
    chunk_id   TEXT    PRIMARY KEY REFERENCES asset_chunks(id) ON DELETE CASCADE,
    text_hash  TEXT    NOT NULL,
    pass_mask  INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL
);


-- ── Memory ──────────────────────────────────────────────────────────────────
-- Carried over from V1 largely unchanged; re-homed into primnox.db so a
-- memory write and its event commit together.

CREATE TABLE IF NOT EXISTS memories (
    id              TEXT    PRIMARY KEY,
    text            TEXT    NOT NULL,
    category        TEXT,
    provenance      TEXT,                      -- inferred_chat | explicit | imported
    conversation_id TEXT    REFERENCES conversations(id) ON DELETE SET NULL,
    turn_id         TEXT    REFERENCES turns(id)         ON DELETE SET NULL,
    embedding       BLOB,
    -- Conflict lifecycle (cognition/conflict.py). Mirrors v2/world_model's
    -- proven fields for the same reason it exists there: two memories this
    -- similar are usually the same evolving fact, not two facts, and
    -- rendering both to the model at once is how "prefers Python" and
    -- "switched to Rust" reach the same prompt with no indication either one
    -- is stale.
    superseded_by   TEXT    REFERENCES memories(id) ON DELETE SET NULL,
    supersedes      TEXT,                      -- JSON array of memory ids this one replaced
    disputed        INTEGER NOT NULL DEFAULT 0,
    -- What the statement is ABOUT and whether it is a standing fact or a dated
    -- event (cognition/topics.py). topic NULL = never classified (the memory
    -- service backfills it), '' = classified, no nameable slot — conflict.py
    -- then falls back to its original overlap rules for that memory.
    topic           TEXT,
    kind            TEXT    NOT NULL DEFAULT 'fact',
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL,
    deleted_at      INTEGER
);

CREATE INDEX IF NOT EXISTS idx_memories_turn ON memories(turn_id) WHERE turn_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_memories_conversation ON memories(conversation_id) WHERE conversation_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_memories_live
    ON memories(created_at DESC) WHERE deleted_at IS NULL;

-- backfill_topics() asks "is anything unclassified?" before every search and
-- write. Empty in a steady state, so the answer costs nothing; without it the
-- answer was a scan of the whole table each time.
CREATE INDEX IF NOT EXISTS idx_memories_unclassified
    ON memories(id) WHERE topic IS NULL;

-- The memory service reads every forgotten row's successor link to decide what
-- stands in for a retired fact (memory/service.py::_successor), on each scan.
-- Few rows, so as a covering partial index that read never touches the table.
CREATE INDEX IF NOT EXISTS idx_memories_forgotten
    ON memories(id, superseded_by) WHERE deleted_at IS NOT NULL;

-- Every question the local model was asked about whether one memory replaces
-- another (memory/verifier.py), with its answer. Kept to train a small local
-- decision model; never sent anywhere. In primnox.db rather than a file beside it
-- so the vault encrypts it with everything else it holds about the user. The texts
-- are copied, as a forgotten memory's row is: no FK, nothing here follows a delete.
CREATE TABLE IF NOT EXISTS memory_verifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    model       TEXT    NOT NULL,
    new_id      TEXT    NOT NULL,
    old_id      TEXT    NOT NULL,
    new_text    TEXT    NOT NULL,
    old_text    TEXT    NOT NULL,
    similarity  REAL,
    relation    TEXT    NOT NULL,
    confidence  REAL    NOT NULL,
    applied     INTEGER NOT NULL DEFAULT 0,
    ms          INTEGER
);


-- ── Memory folders (memory/folders.py, memory/agent.py) ────────────────────
-- How the memory agent organises `memories`: one folder per person, pet,
-- place, organisation, thing or activity, plus the speaker; every memory filed
-- in each folder it is about, under one slot ("<folder id>.<key>"). Derived
-- from the memories and always rebuildable: a memory with no filing is still
-- a memory, found by search as before.
CREATE TABLE IF NOT EXISTS memory_folders (
    id          TEXT    PRIMARY KEY,               -- F1, F2, ...: short, because the agent reads them
    name        TEXT    NOT NULL,
    type        TEXT    NOT NULL,                  -- speaker | person | pet | place | organisation | thing | activity
    aliases     TEXT    NOT NULL DEFAULT '[]',     -- JSON array: "my sister", "sis"
    link        TEXT    NOT NULL DEFAULT '',       -- how it relates to the user: "my sister"
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);

CREATE TABLE IF NOT EXISTS memory_slots (
    folder_id   TEXT    NOT NULL REFERENCES memory_folders(id) ON DELETE CASCADE,
    key         TEXT    NOT NULL,                  -- lives_in, employer, hobby, events, ...
    holds       TEXT    NOT NULL DEFAULT 'one',    -- one value at a time, or many
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (folder_id, key)
);

CREATE TABLE IF NOT EXISTS memory_filing (
    memory_id   TEXT    NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    folder_id   TEXT    NOT NULL REFERENCES memory_folders(id) ON DELETE CASCADE,
    slot        TEXT    NOT NULL,                  -- "<folder id>.<key>": a memory may set several
    kind        TEXT    NOT NULL DEFAULT 'fact',   -- fact | event | plan | preference | other
    is_primary  INTEGER NOT NULL DEFAULT 0,        -- the slot's own folder
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (memory_id, folder_id, slot)
);
CREATE INDEX IF NOT EXISTS idx_memory_filing_folder ON memory_filing(folder_id);
CREATE INDEX IF NOT EXISTS idx_memory_filing_slot ON memory_filing(slot);

-- Every change the agent (or a person) makes to folders, filing or retirement,
-- with what it was before, so any of it can be undone.
CREATE TABLE IF NOT EXISTS memory_actions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          INTEGER NOT NULL,
    actor       TEXT    NOT NULL,                  -- agent | user | code
    op          TEXT    NOT NULL,                  -- new_folder | update_folder | file | replace | keep
    memory_id   TEXT,
    folder_id   TEXT,
    detail      TEXT,                              -- JSON
    undone_at   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_memory_actions_memory ON memory_actions(memory_id);

-- ── Session Context ─────────────────────────────────────────────────────────
-- cognition/session.py. One conversation's temporary cognitive workspace —
-- goal, open questions, assumptions, working facts, task state — distinct
-- from both `memories` (durable, cross-conversation, explicit) and
-- `knowledge_nodes` (entities/decisions harvested from THIS chat's text).
-- Session context is the layer above that text: not "what was said" but
-- "what the assistant currently believes it is doing", and it is small
-- enough that one JSON blob per conversation is the whole table — there is
-- no per-item querying need the way there is for graph nodes.
--
-- Same DERIVED-and-SCOPED contract knowledge_nodes documents for the
-- conversation graph: cascade-deleted with the conversation, rebuildable
-- from nothing (an empty session context is just "nothing established
-- yet", not a broken one), and never reached by anything outside this
-- conversation. Promotion to `memories` is an explicit call
-- (SessionContext.promote()) — never automatic — for the same reason
-- knowledge_nodes' own docstring gives: a wrong inference made in passing
-- must not become a permanent fact about the user on its own.
CREATE TABLE IF NOT EXISTS session_context (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    state           TEXT    NOT NULL,          -- JSON: SessionContext.snapshot()
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL
);


-- ── Drafts ──────────────────────────────────────────────────────────────────
-- Unsent text in a chat or Code session's composer, so it survives a restart
-- (chat/drafts.py). Kept here, in the encrypted database, not in the
-- webview's localStorage, which is plain text on disk. Never for incognito
-- chats, which have no row in conversations; gone with its conversation.

-- Thumbs up or down on a reply (tracker 1.10, chat/feedback.py). Kept on
-- this machine only: it shows beside each model in Usage, so a person can see
-- which model serves them better. Goes with its turn.
CREATE TABLE IF NOT EXISTS turn_feedback (
    turn_id    TEXT    PRIMARY KEY REFERENCES turns(id) ON DELETE CASCADE,
    rating     INTEGER NOT NULL CHECK (rating IN (-1, 1)),
    reason     TEXT,
    created_at INTEGER NOT NULL
);

-- What a person wrote in the margin of a reply (chat/margin.py): where in the
-- reply's words, and the note. A side table, so an older build still opens the
-- database. Goes with its turn.
CREATE TABLE IF NOT EXISTS margin_notes (
    id         TEXT    PRIMARY KEY,
    turn_id    TEXT    NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    place      INTEGER NOT NULL,
    size       INTEGER NOT NULL,
    length     INTEGER NOT NULL,
    text       TEXT    NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS margin_notes_turn ON margin_notes(turn_id);

-- The running summary of a long conversation's older turns (tracker 9.12,
-- context/compaction.py): sent to the model in place of turns that no longer
-- fit. One per conversation; thrown away when a turn it covers changes
-- (fingerprint). Never for incognito chats.
CREATE TABLE IF NOT EXISTS conversation_summaries (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    first_seq       INTEGER NOT NULL,
    through_seq     INTEGER NOT NULL,
    text            TEXT    NOT NULL,
    fingerprint     TEXT    NOT NULL,
    turns           INTEGER NOT NULL,
    created_at      INTEGER NOT NULL
);

-- What the Privacy Mirror knows of a message, so it isn't read again after a
-- restart (privacy/kept.py). `of` is a hash of the text it is about: a message
-- that changed is read anew. Places and labels only, never the words.
CREATE TABLE IF NOT EXISTS message_reads (
    message_id  TEXT    PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
    of          TEXT    NOT NULL,
    by          TEXT    NOT NULL,   -- 'host', or the rules it was read with
    finds       TEXT    NOT NULL    -- JSON: [[start, end, label], …]
);

CREATE TABLE IF NOT EXISTS drafts (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    text            TEXT    NOT NULL,
    updated_at      INTEGER NOT NULL
);


-- ── Settings ────────────────────────────────────────────────────────────────
-- Secrets do NOT live here. They stay in keyring / the vault.

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,                  -- JSON
    updated_at INTEGER NOT NULL
);


-- ============================================================================
-- Reference queries
-- ============================================================================

-- Reconnect replay (CRS §8.1). :convs is the client's open conversation list.
--
--   SELECT sequence, event_id, ts, scope, conversation_id, turn_id, kind, payload
--     FROM events
--    WHERE sequence > :last_event_seen
--      AND (scope = 'system' OR conversation_id IN (:convs))
--    ORDER BY sequence
--    LIMIT 5000;
--
-- Then: SELECT value FROM event_seq WHERE id = 1;  → sync.complete { head }.
-- The client sets its cursor to head, not to the last row returned — filtered
-- events are not missing, their effects are in the state tables (CRS §3.3.4).

-- Turn completion (CRS §4.2). One transaction, or neither half happens.
--
--   BEGIN IMMEDIATE;
--     UPDATE event_seq SET value = value + 1 WHERE id = 1;
--     UPDATE turns SET status='completed', completed_at=:now WHERE id=:turn;
--     INSERT INTO messages (...) VALUES (...);
--     INSERT INTO events (sequence, event_id, ts, scope, conversation_id,
--                         turn_id, kind, payload)
--     VALUES ((SELECT value FROM event_seq WHERE id=1), :evt, :now,
--             'conversation', :conv, :turn, 'turn.completed', :payload);
--   COMMIT;
--   -- sockets are written AFTER commit, never inside the transaction

-- Boot sweep (CRS §10.3). No turn may stay non-terminal across a restart.
--
--   UPDATE jobs SET status='queued', started_at=NULL
--    WHERE status='running' AND idempotent=1;
--   UPDATE jobs SET status='failed', error='interrupted by shutdown',
--                   finished_at=:now
--    WHERE status='running' AND idempotent=0;
--   UPDATE turns SET status='failed', error_code='internal',
--                    error_message='interrupted by shutdown', completed_at=:now
--    WHERE status NOT IN ('completed','failed','cancelled');


-- ─────────────────────────────────────────────────────────────────────────────
-- v11 — connected services (integrations/store.py).
--
-- A row means a service is connected, and as whom. The credential itself is
-- never here: tokens and refresh tokens live in the OS keyring, the same place
-- model keys do, so a copied primnox.db carries no way into anyone's GitHub or
-- Gmail. `config` holds only what is safe to read back to a screen.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS integrations (
    id           TEXT PRIMARY KEY,
    account      TEXT,
    config       TEXT    NOT NULL DEFAULT '{}',   -- JSON, never a secret
    status       TEXT    NOT NULL DEFAULT 'connected',
    error        TEXT,
    connected_at INTEGER NOT NULL,
    updated_at   INTEGER NOT NULL,
    CHECK (status IN ('connected','error'))
);

-- v11 — Primnox's own calendar (agenda/service.py). Times are UTC epoch ms;
-- an all-day event spans local midnight to local midnight of its last day.
CREATE TABLE IF NOT EXISTS calendar_events (
    id             TEXT    PRIMARY KEY,
    title          TEXT    NOT NULL,
    starts_at      INTEGER NOT NULL,
    ends_at        INTEGER NOT NULL,
    all_day        INTEGER NOT NULL DEFAULT 0,
    location       TEXT,
    notes          TEXT,
    origin_turn_id TEXT,                          -- no FK: informational only
    created_at     INTEGER NOT NULL,
    updated_at     INTEGER NOT NULL,
    CHECK (all_day IN (0,1)),
    CHECK (ends_at >= starts_at)
);
CREATE INDEX IF NOT EXISTS idx_calendar_events_start ON calendar_events(starts_at);

-- v12 — one row per lesson plan the study pipeline builds (study/service.py).
-- It records how planning went (beats, repairs, fallbacks, time), never the
-- lesson's content: the plan itself lives with the lesson. Feeds the topic
-- suite's numbers and Settings › Diagnostics. `lesson_id` has no FK because a
-- plan can be built before (or without) a lesson row, as the suite does.
CREATE TABLE IF NOT EXISTS study_plan_runs (
    id             TEXT    PRIMARY KEY,
    lesson_id      TEXT,
    topic          TEXT    NOT NULL,
    schema_version INTEGER NOT NULL,
    model          TEXT,
    engine         TEXT,
    beats          INTEGER NOT NULL DEFAULT 0,
    repair_rounds  INTEGER NOT NULL DEFAULT 0,
    fallback_beats INTEGER NOT NULL DEFAULT 0,
    outcome        TEXT    NOT NULL,              -- ok | fallback | failed | partial
    failures       TEXT    NOT NULL DEFAULT '[]', -- JSON: validator messages that survived repair
    duration_ms    INTEGER NOT NULL DEFAULT 0,
    created_at     INTEGER NOT NULL,
    updated_at     INTEGER NOT NULL,
    deleted_at     INTEGER,
    CHECK (outcome IN ('ok','fallback','failed','partial'))
);
CREATE INDEX IF NOT EXISTS idx_study_plan_runs_created ON study_plan_runs(created_at)
    WHERE deleted_at IS NULL;

-- Study lessons (study-lesson-canvas spec). A lesson is stored as the renderer
-- plays it: `lesson_json` holds the plan's beats with their frames and timing,
-- written beat by beat while Gemma narrates so a reopened or polled lesson
-- shows what has arrived. Pure additions within v12, which this branch owns.
CREATE TABLE IF NOT EXISTS study_lessons (
    id            TEXT    PRIMARY KEY,
    title         TEXT    NOT NULL,
    topic         TEXT    NOT NULL,
    depth         TEXT    NOT NULL DEFAULT 'beginner' CHECK (depth IN ('beginner', 'detailed')),
    style         TEXT    NOT NULL DEFAULT 'whiteboard' CHECK (style IN ('whiteboard', 'clean')),
    status        TEXT    NOT NULL DEFAULT 'generating'
                  CHECK (status IN ('generating', 'ready', 'partial', 'fallback', 'failed')),
    current_step  INTEGER NOT NULL DEFAULT 0,
    lesson_json   TEXT,
    reason        TEXT,
    created_at    INTEGER NOT NULL,
    updated_at    INTEGER NOT NULL,
    deleted_at    INTEGER
);
CREATE INDEX IF NOT EXISTS idx_study_lessons_updated ON study_lessons(updated_at)
    WHERE deleted_at IS NULL;

-- A prediction the learner answered. `correct` is checked against the stored
-- plan, which the engine computed; the model never grades.
CREATE TABLE IF NOT EXISTS study_attempts (
    id          TEXT    PRIMARY KEY,
    lesson_id   TEXT    NOT NULL,
    step        INTEGER NOT NULL,
    question    TEXT    NOT NULL,
    choice      INTEGER NOT NULL,
    correct     INTEGER NOT NULL CHECK (correct IN (0, 1)),
    memory_entry_id TEXT,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_study_attempts_lesson ON study_attempts(lesson_id)
    WHERE deleted_at IS NULL;

-- A question asked about the drawing and its answer, attached to the objects
-- it is about. `checked` is 0 when the model's answers failed the checks and
-- the learner was shown the board's own facts instead.
CREATE TABLE IF NOT EXISTS study_branches (
    id            TEXT    PRIMARY KEY,
    lesson_id     TEXT    NOT NULL,
    step          INTEGER NOT NULL,
    question      TEXT    NOT NULL,
    selected_json TEXT    NOT NULL DEFAULT '[]',
    answer        TEXT    NOT NULL,
    refers_json   TEXT    NOT NULL DEFAULT '[]',
    on_topic      INTEGER NOT NULL DEFAULT 1 CHECK (on_topic IN (0, 1)),
    checked       INTEGER NOT NULL DEFAULT 1 CHECK (checked IN (0, 1)),
    created_at    INTEGER NOT NULL,
    updated_at    INTEGER NOT NULL,
    deleted_at    INTEGER
);
CREATE INDEX IF NOT EXISTS idx_study_branches_lesson ON study_branches(lesson_id)
    WHERE deleted_at IS NULL;

-- Things the learner puts on a lesson's canvas: sticky notes for now
-- (study-lesson-canvas spec). Positions are canvas units; `data_json` holds
-- the note's text. Pure addition within v14, which nothing has shipped.
CREATE TABLE IF NOT EXISTS study_canvas_objects (
    id          TEXT    PRIMARY KEY,
    lesson_id   TEXT    NOT NULL,
    kind        TEXT    NOT NULL CHECK (kind IN ('note')),
    x           REAL    NOT NULL,
    y           REAL    NOT NULL,
    w           REAL    NOT NULL,
    h           REAL    NOT NULL,
    data_json   TEXT    NOT NULL DEFAULT '{}',
    created_by  TEXT    NOT NULL DEFAULT 'user' CHECK (created_by IN ('user', 'plan')),
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_study_canvas_objects_lesson ON study_canvas_objects(lesson_id)
    WHERE deleted_at IS NULL;

-- Study courses: a name, a code, a subject and an exam date, with the lessons
-- in them (study/courses.py). A lesson's course is a row in the link table,
-- not a column on study_lessons, so these are pure additions: created here on
-- start, with no version bump and nothing to migrate.
CREATE TABLE IF NOT EXISTS study_courses (
    id          TEXT    PRIMARY KEY,
    name        TEXT    NOT NULL,
    code        TEXT    NOT NULL DEFAULT '',
    subject     TEXT    NOT NULL DEFAULT 'other',
    exam_at     INTEGER,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);
CREATE TABLE IF NOT EXISTS study_course_lessons (
    lesson_id   TEXT    PRIMARY KEY,
    course_id   TEXT    NOT NULL,
    created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_study_course_lessons_course ON study_course_lessons(course_id);
-- A course's material: Library documents its lessons quote (study/material.py).
CREATE TABLE IF NOT EXISTS study_course_sources (
    course_id   TEXT    NOT NULL,
    asset_id    TEXT    NOT NULL,
    created_at  INTEGER NOT NULL,
    PRIMARY KEY (course_id, asset_id)
);
CREATE INDEX IF NOT EXISTS idx_study_course_sources_asset ON study_course_sources(asset_id);
-- Those documents read page by page, since a citation is checked against one
-- page and the Library keeps none. Assets are content-addressed, so this
-- never goes stale.
CREATE TABLE IF NOT EXISTS study_source_pages (
    asset_id    TEXT    NOT NULL,
    page        INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    PRIMARY KEY (asset_id, page)
);

-- "Keeping in mind" for a lesson. The items are derived from the lesson when
-- they are read (goal, focus, questions, engine facts, level); this table keeps
-- only what the learner changed: a removal, or the wording they replaced it
-- with. `item_key` is the derived item's stable key within its lesson.
CREATE TABLE IF NOT EXISTS study_state_items (
    id          TEXT    PRIMARY KEY,
    lesson_id   TEXT    NOT NULL,
    item_key    TEXT    NOT NULL,
    status      TEXT    NOT NULL CHECK (status IN ('removed', 'edited')),
    text        TEXT,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_study_state_items_lesson ON study_state_items(lesson_id)
    WHERE deleted_at IS NULL;

-- What each anti-drift check found on each attempt at a reply (cognition/drift.py).
-- `passed` is NULL when the check could not run (the local model did not answer):
-- the record says what was not checked, rather than counting it as a pass.
-- `check_name` rather than `check`, which is a keyword in SQL.
CREATE TABLE IF NOT EXISTS drift_checks (
    id          TEXT    PRIMARY KEY,
    scope_kind  TEXT    NOT NULL CHECK (scope_kind IN ('lesson', 'conversation')),
    scope_id    TEXT    NOT NULL,
    turn_id     TEXT,
    attempt     INTEGER NOT NULL DEFAULT 0,
    check_name  TEXT    NOT NULL,
    passed      INTEGER CHECK (passed IN (0, 1)),
    detail      TEXT,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL,
    deleted_at  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_drift_checks_scope ON drift_checks(scope_kind, scope_id)
    WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_drift_checks_created ON drift_checks(created_at)
    WHERE deleted_at IS NULL;


-- A Code session: a conversation bound to a project folder on this machine
-- (primnox2/coding). The folder is what the code_* tools are confined to, and
-- the conversation row is everything else, so a code session is an ordinary
-- conversation in every other respect: turns, events, memory, usage.
CREATE TABLE IF NOT EXISTS code_sessions (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    folder          TEXT    NOT NULL,
    created_at      INTEGER NOT NULL
);

-- How a Code session works (coding/sessions.py): its mode — 'ask' (edits are
-- approved first), 'edits' (edits apply straight away) or 'plan' (read only:
-- look, then propose a plan). Its own table rather than a column on
-- code_sessions so existing databases get it from this file, with no
-- migration; a session with no row is in 'ask'.
CREATE TABLE IF NOT EXISTS code_session_settings (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    mode            TEXT    NOT NULL DEFAULT 'ask',
    updated_at      INTEGER NOT NULL
);

-- How hard a Code session's model thinks (tracker 9.16, coding/sessions.py):
-- 'auto' (the model's and Settings' own default), 'low', 'medium' or 'high'.
-- Its own table for the same reason as code_session_settings: no migration;
-- a session with no row is 'auto'.
CREATE TABLE IF NOT EXISTS code_session_effort (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    effort          TEXT    NOT NULL DEFAULT 'auto',
    updated_at      INTEGER NOT NULL
);

-- Who does the work in a Code session, when it isn't Primnox itself (coding/engines.py): 'antigravity' or 'claude', run as itself
-- with its own tools and the person's own sign-in. `session` is its name for the conversation, so that it can go on after
-- a restart. Its own table for the same reason as code_session_settings: no migration; no row means Primnox.
CREATE TABLE IF NOT EXISTS code_session_engine (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    engine          TEXT    NOT NULL,
    session         TEXT,
    model           TEXT,
    thinking        TEXT,
    updated_at      INTEGER NOT NULL
);

-- Commands a Code session may run without asking (coding/sessions.py): the
-- person chose "Always allow" on one. A rule is the command's first words; it
-- matches that command with other arguments, never one chained to another.
CREATE TABLE IF NOT EXISTS code_command_rules (
    conversation_id TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    prefix          TEXT    NOT NULL,
    created_at      INTEGER NOT NULL,
    PRIMARY KEY (conversation_id, prefix)
);

-- Folders a Code session may work in besides its own (coding/dirs.py, /add-dir).
CREATE TABLE IF NOT EXISTS code_session_dirs (
    conversation_id TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    folder          TEXT    NOT NULL,
    created_at      INTEGER NOT NULL,
    PRIMARY KEY (conversation_id, folder)
);

-- What a file held before each edit Primnox made (coding/checkpoints.py), so
-- a session can be rewound: `before` is NULL for a file the edit created.
CREATE TABLE IF NOT EXISTS code_checkpoints (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    turn_id         TEXT,
    path            TEXT    NOT NULL,
    before          BLOB,
    after           BLOB    NOT NULL,
    created_at      INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_code_checkpoints_conv ON code_checkpoints(conversation_id, id);

-- How Study offers have gone in one chat (study/chat_offers.py). `pending_turn`
-- is the turn whose "Open as a lesson" is still unanswered; the next offer made
-- while it is still unanswered counts it as turned down. After three in a row
-- the chat stops offering. A pure table addition, like code_sessions.
CREATE TABLE IF NOT EXISTS study_chat_offers (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    declines        INTEGER NOT NULL DEFAULT 0,
    pending_turn    TEXT,
    updated_at      INTEGER NOT NULL
);

-- Artifacts (artifacts/service.py): a standalone thing a chat produced that the
-- user opens beside it — a page, a document, a diagram, a file. Unlike a
-- workspace (one or more files, kept after its chat is gone) an artifact
-- belongs to ONE conversation: deleting the chat deletes its artifacts.
-- Every change is a new immutable version holding the whole content, so
-- "restore version 2" appends a copy rather than moving a pointer. A pure
-- table addition, like study_chat_offers.
CREATE TABLE IF NOT EXISTS artifacts (
    id              TEXT    PRIMARY KEY,       -- art_<uuid7>
    conversation_id TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    title           TEXT    NOT NULL,
    kind            TEXT    NOT NULL,
    language        TEXT,                      -- for kind 'code'
    current_version INTEGER NOT NULL DEFAULT 1,
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL,

    CHECK (kind IN ('html','markdown','svg','mermaid','code'))
);
CREATE INDEX IF NOT EXISTS idx_artifacts_conv ON artifacts(conversation_id, updated_at);

CREATE TABLE IF NOT EXISTS artifact_versions (
    artifact_id        TEXT    NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
    version            INTEGER NOT NULL,
    content            TEXT    NOT NULL,
    summary            TEXT,
    created_by_turn_id TEXT    REFERENCES turns(id) ON DELETE SET NULL,
    created_at         INTEGER NOT NULL,
    PRIMARY KEY (artifact_id, version)
);

-- Artifacts the person keeps in the sidebar. A table of its own, not a column: the
-- schema version stays where it is, so an older build still opens this database.
CREATE TABLE IF NOT EXISTS artifact_pins (
    artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
    pinned_at   INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_artifact_versions_turn
    ON artifact_versions(created_by_turn_id) WHERE created_by_turn_id IS NOT NULL;

-- How the person likes to be answered (memory/likes.py): short or thorough, casual or polite, and five
-- more, one row each. `counts` is what was asked for how often; never the words themselves.
CREATE TABLE IF NOT EXISTS memory_likes (
    trait      TEXT    PRIMARY KEY,
    side       TEXT,                           -- NULL: no wish either way
    settled    INTEGER NOT NULL DEFAULT 0,     -- 1: only a wish or a click changes it now
    why        TEXT    NOT NULL DEFAULT '',    -- chosen | said | asked | habit
    counts     TEXT    NOT NULL DEFAULT '{}',
    changed_ms INTEGER NOT NULL DEFAULT 0
);

-- What is going on in the person's life lately (memory/lately.py): a few lines that fade, and how far each
-- chat has been read for them. They go with the chat they came from.
CREATE TABLE IF NOT EXISTS memory_lately (
    id              TEXT    PRIMARY KEY,       -- ltl_<uuid7>
    conversation_id TEXT    REFERENCES conversations(id) ON DELETE CASCADE,
    text            TEXT    NOT NULL,
    when_day        TEXT,                      -- YYYY-MM-DD, for something with a day
    tender          INTEGER NOT NULL DEFAULT 0,
    said_ms         INTEGER NOT NULL,
    until_ms        INTEGER NOT NULL
);
-- What was asked to be forgotten or not kept (memory/kept_out.py): names, and chats. Not brought up from old chats.
CREATE TABLE IF NOT EXISTS memory_kept_out (
    what  TEXT    PRIMARY KEY,                 -- a name in small letters, or a conversation id
    kind  TEXT    NOT NULL CHECK (kind IN ('word', 'hush', 'chat')),    -- forgotten; never to be mentioned; a chat
    at_ms INTEGER NOT NULL
);
-- What was forgotten and is erased by now (memory/erasing.py): marks of its words, made with a secret, so that the same
-- thing is not brought up from an old chat. Nobody can read the words from them.
CREATE TABLE IF NOT EXISTS memory_erased (
    marks TEXT    NOT NULL,                    -- JSON array
    at_ms INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS memory_lately_read (
    conversation_id TEXT    PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
    through_seq     INTEGER NOT NULL
);


-- When an event of Primnox's calendar comes again, and when to say so (agenda/rules.py). A table of its own,
-- not columns, for the same reason as artifact_pins: an older build still opens this database.
CREATE TABLE IF NOT EXISTS calendar_rules (
    event_id       TEXT PRIMARY KEY REFERENCES calendar_events(id) ON DELETE CASCADE,
    remind_minutes INTEGER,                       -- before the start; -1 never; NULL the usual
    alert_at       INTEGER,                       -- when to speak next; NULL nothing to say
    alert_for      INTEGER,                       -- the start of the occurrence it is about
    repeat         TEXT,                          -- daily, weekly, ...; NULL it happens once
    repeat_until   INTEGER,                       -- no occurrence starts at or after this
    skips          TEXT NOT NULL DEFAULT '[]'     -- days ("2026-12-30") taken out of the series
);
CREATE INDEX IF NOT EXISTS idx_calendar_rules_alert ON calendar_rules(alert_at) WHERE alert_at IS NOT NULL;

-- What Primnox does by itself when an event of its calendar comes (agenda/doing.py).
CREATE TABLE IF NOT EXISTS calendar_asks (
    event_id        TEXT PRIMARY KEY REFERENCES calendar_events(id) ON DELETE CASCADE,
    prompt          TEXT    NOT NULL,
    conversation_id TEXT,                         -- no FK: a deleted chat is replaced at the next run
    done_for        INTEGER NOT NULL,             -- the last start that was acted on
    turn_id         TEXT,                         -- its request, and whether the person was told how it went
    told            TEXT
);

-- Calendars kept elsewhere, by their link (agenda/links.py). The link itself is a key and lives in the keyring;
-- `host` is null for one read once from a file.
CREATE TABLE IF NOT EXISTS calendar_links (
    id         TEXT    PRIMARY KEY,
    name       TEXT    NOT NULL,
    host       TEXT,
    body       TEXT    NOT NULL,
    fetched_at INTEGER NOT NULL,
    error      TEXT,
    created_at INTEGER NOT NULL
);

-- What the person has to do (todos/service.py). One leaves the list as done or as dropped, never by being forgotten.
CREATE TABLE IF NOT EXISTS todos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,   -- a number a model can say back
    text            TEXT    NOT NULL,
    state           TEXT    NOT NULL DEFAULT 'open',
    why             TEXT,
    conversation_id TEXT,                                -- where it came from; no FK: it outlives the chat
    created_at      INTEGER NOT NULL,
    changed_at      INTEGER NOT NULL,
    CHECK (state IN ('open','done','dropped'))
);
CREATE INDEX IF NOT EXISTS idx_todos_state ON todos(state, changed_at);

-- When one has to be done by, for those that say. A table of its own, as calendar_rules is: the schema version stays
-- where it is, and an older build still opens this and shows the list without its times.
CREATE TABLE IF NOT EXISTS todo_times (
    todo_id  INTEGER PRIMARY KEY REFERENCES todos(id) ON DELETE CASCADE,
    due_at   INTEGER NOT NULL,                           -- the midnight it begins with, for one due on a day
    all_day  INTEGER NOT NULL DEFAULT 0,
    alert_at INTEGER                                     -- when to say so; NULL it was said, or was late already
);
CREATE INDEX IF NOT EXISTS idx_todo_times_alert ON todo_times(alert_at) WHERE alert_at IS NOT NULL;

-- The same chats and memory on Primnox Web (sync/). No word of anything is in these: ids, times, and a hash made with the
-- account's key, so that what was forgotten or deleted needs no clearing out here (memory/erasing.py).
CREATE TABLE IF NOT EXISTS sync_accounts (
    user_id  TEXT    PRIMARY KEY,
    live     INTEGER NOT NULL DEFAULT 0,          -- the one that is synced now: 1 for at most one
    key_name TEXT    NOT NULL,                    -- which key it was sealed with; another one is another store
    cursor   INTEGER NOT NULL DEFAULT 0,          -- the server's count up to which we have everything
    marks    TEXT    NOT NULL DEFAULT '{}',       -- how far the web read each chat for memory: ids and numbers
    again    INTEGER NOT NULL DEFAULT 0           -- something was passed over (memory paused): read all once more
);
CREATE TABLE IF NOT EXISTS sync_records (
    user_id         TEXT    NOT NULL,
    id              TEXT    NOT NULL,             -- conv_…, turn_…, set_mem_…, set_folder_…, set_art_…
    conversation_id TEXT,
    ts              INTEGER NOT NULL,             -- the account's time of it
    says            TEXT    NOT NULL,             -- a keyed hash of what it said when both sides agreed
    how             TEXT    NOT NULL,             -- sent | gone | stays | large | refused | waits (for its chat, which isn't here)
    theirs          INTEGER NOT NULL DEFAULT 0,   -- 1: written in a browser, or on another PC
    PRIMARY KEY (user_id, id)
);
CREATE INDEX IF NOT EXISTS idx_sync_records_chat ON sync_records(user_id, conversation_id) WHERE conversation_id IS NOT NULL;
-- What changed here and hasn't been looked at. A log and not a flag, so that a change made while the last one is being sent
-- is a line of its own. Written by the triggers below, whoever makes the change, and only while an account is synced.
CREATE TABLE IF NOT EXISTS sync_log (
    n  INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT    NOT NULL,
    at INTEGER NOT NULL
);

CREATE TRIGGER IF NOT EXISTS sync_conv_new AFTER INSERT ON conversations WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_conv_changed AFTER UPDATE OF title, folder_id, archived_at, pinned_at ON conversations WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_conv_gone AFTER DELETE ON conversations WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (OLD.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_conv_off AFTER INSERT ON conversation_memory_off WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.conversation_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_conv_on AFTER DELETE ON conversation_memory_off WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (OLD.conversation_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;

CREATE TRIGGER IF NOT EXISTS sync_folder_new AFTER INSERT ON folders WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_folder_changed AFTER UPDATE ON folders WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_folder_gone AFTER DELETE ON folders WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || OLD.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_folder_told AFTER INSERT ON folder_instructions WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.folder_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_folder_untold AFTER DELETE ON folder_instructions WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || OLD.folder_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
-- A project's memory switch is that of the chats in it as well.
CREATE TRIGGER IF NOT EXISTS sync_folder_off AFTER INSERT ON folder_memory_off WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) SELECT c.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER) FROM conversations c WHERE c.folder_id = NEW.folder_id
      UNION ALL SELECT 'set_' || NEW.folder_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER); END;
CREATE TRIGGER IF NOT EXISTS sync_folder_on AFTER DELETE ON folder_memory_off WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) SELECT c.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER) FROM conversations c WHERE c.folder_id = OLD.folder_id
      UNION ALL SELECT 'set_' || OLD.folder_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER); END;

CREATE TRIGGER IF NOT EXISTS sync_turn_new AFTER INSERT ON turns WHEN NEW.completed_at IS NOT NULL AND EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_turn_ended AFTER UPDATE ON turns WHEN NEW.completed_at IS NOT NULL AND EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_turn_gone AFTER DELETE ON turns WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (OLD.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_message_new AFTER INSERT ON messages WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_message_changed AFTER UPDATE OF text, blocks ON messages WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_said_new AFTER INSERT ON turn_said WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_rated AFTER INSERT ON turn_feedback WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_rated_other AFTER UPDATE ON turn_feedback WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_unrated AFTER DELETE ON turn_feedback WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (OLD.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_noted AFTER INSERT ON margin_notes WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_noted_other AFTER UPDATE ON margin_notes WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (NEW.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_unnoted AFTER DELETE ON margin_notes WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES (OLD.turn_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;

CREATE TRIGGER IF NOT EXISTS sync_memory_new AFTER INSERT ON memories WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_memory_changed AFTER UPDATE OF text, superseded_by, deleted_at ON memories WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_memory_gone AFTER DELETE ON memories WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || OLD.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;

CREATE TRIGGER IF NOT EXISTS sync_artifact_new AFTER INSERT ON artifacts WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_artifact_changed AFTER UPDATE ON artifacts WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_artifact_gone AFTER DELETE ON artifacts WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || OLD.id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_artifact_written AFTER UPDATE ON artifact_versions WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.artifact_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_artifact_pinned AFTER INSERT ON artifact_pins WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || NEW.artifact_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
CREATE TRIGGER IF NOT EXISTS sync_artifact_unpinned AFTER DELETE ON artifact_pins WHEN EXISTS (SELECT 1 FROM sync_accounts WHERE live = 1)
BEGIN INSERT INTO sync_log (id, at) VALUES ('set_' || OLD.artifact_id, CAST((julianday('now') - 2440587.5) * 86400000 AS INTEGER)); END;
-- Files attached to a message on Primnox Web: names, not bytes. A table of its own, as they are no files of this PC.
CREATE TABLE IF NOT EXISTS sync_files (
    turn_id TEXT PRIMARY KEY REFERENCES turns(id) ON DELETE CASCADE,
    files   TEXT NOT NULL                          -- JSON: [{id, name, kind}]
);

-- What goes with a node when it goes. Without these every node taken out read each of the three tables from end to end: a project of
-- 20,000 of them took 51 seconds, and nothing else could be written meanwhile (measured 2026-12-31).
CREATE INDEX IF NOT EXISTS idx_knodes_parent ON knowledge_nodes(parent_id);
CREATE INDEX IF NOT EXISTS idx_kaliases_node ON node_aliases(node_id);
CREATE INDEX IF NOT EXISTS idx_kmembers_node ON cluster_members(node_id);

-- What opens a chat this person shared by a link (account/shares.py): the key is in the link and here, and never goes to Primnox's server.
CREATE TABLE IF NOT EXISTS share_keys (
    id              TEXT PRIMARY KEY,           -- the link's number
    conversation_id TEXT NOT NULL,
    key             TEXT NOT NULL,
    what            TEXT NOT NULL DEFAULT 'all' CHECK (what IN ('all', 'last')),
    created_at      INTEGER NOT NULL
);
