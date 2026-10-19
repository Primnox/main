# Spec: Knowledge as OKF bundles

**Created**: 2026-09-23
**Status**: draft
**Author**: Aniketh Pani
**Epic**: none

> Adopts Google's Open Knowledge Format, v0.2 ([SPEC.md](https://github.com/GoogleCloudPlatform/open-knowledge-format/blob/main/SPEC.md), published June 2026). A bundle is a directory of markdown "concept" files, each with YAML frontmatter where `type` is the only required field, cross-linked with ordinary markdown links, plus optional `index.md` and `log.md` files. An agent reads a bundle by opening the index and following links, not by similarity search.

---

## Problem

Primnox can't reach much of what it already knows. A note the model wrote, a "workspace", is readable only through `read_workspace(workspace_id)`, and a later chat is never given that id. So last week's research note effectively doesn't exist for this week's question. The only structured project knowledge is the graphify corpus graph, which is a source-code parser. The code's own comments record that 0 of 33 document indexing jobs ever produced a node. And all of it lives inside `primnox.db`: it can't be read by another tool, kept in git, or brought in from a team.

## Goal

- **Findable:** the model sees a compact index of everything Primnox knows beyond the current chat: notes and projects, plus any bundles you imported. It opens a concept by path and follows its links, without the runtime guessing which chunks matter.
- **Portable:** the same knowledge exists as a conformant OKF bundle of plain markdown on disk, so you can open it in Obsidian, commit it to git, or give it to another agent. Bundles other people publish can be imported and used the same way.

Measured by:
- A note written in chat A is opened by the model in a new chat B, which was never given its id, and the answer quotes it. This is an end-to-end test with the echo provider plus a scripted tool call.
- Every file Primnox writes passes an OKF v0.2 conformance check (§11): parseable frontmatter with a non-empty `type` in every non-reserved `.md`.
- `test_retrieval_regression.py` and `test_document_retrieval.py` pass unchanged. That's the hybrid promise: attached-document search is untouched.
- With the vault on, no knowledge file is written to disk.

## Decisions (locked 2026-09-23)

1. **Hybrid.** Notes and projects become OKF bundles the model navigates. **Attached-document chunk search stays exactly as it is** (`assets/service.py::search_conversation`). OKF is for curated knowledge; retrieval is still right for large unstructured files.
2. **Memory's design is untouched.** Its provenance model is richer than OKF's (stated/observed/inferred, supersession, disputes, session facts outranking long-term memory, injected whole). At most OKF gets a read-only *view* of it (nice-to-have, below). Nothing about how memory is written, reconciled or injected changes.
3. **One-way in v1.** Primnox's database stays the source of truth and Primnox writes the bundles. Imported bundles are read-only. A file edited outside Primnox is detected and left alone (flagged, never silently overwritten), but not merged back. Two-way sync is v2.
4. **The model reads a bundle rendered from the database, not the disk.** The on-disk copy is a mirror for portability. So the model's view is always current, it works with the mirror off, and the vault's promise holds. *(Proposed here; confirm at review.)*
5. **The graphify code graph stays in v1.** Code questions keep today's corpus lookup. Exporting graphify's wiki output as an OKF bundle is a v2 candidate.

## User Stories

- As a Primnox user, when I ask about something an earlier chat worked out, the model opens the note it wrote then instead of redoing the work or saying it doesn't know.
- As a user with a project that isn't code, like a trip or a thesis, the model can navigate what's known about it: its chats and the notes they produced.
- As someone who keeps notes in Obsidian or git, I can open Primnox's knowledge as plain markdown and read, back up or share it.
- As a member of a team that publishes an OKF bundle (runbooks, API docs), I can import it and Primnox uses it like its own knowledge.

## Requirements

### Must have

**Bundles Primnox maintains**, rendered from the database:

```
knowledge/                      (APPDATA/knowledge — the on-disk mirror)
  index.md                      okf_version: "0.2"; one line per bundle
  notes/
    index.md                    every note: [title](/notes/<slug>.md) - description
    log.md                      creations / updates / deletions, newest first
    <slug>.md                   type: Note
  projects/
    index.md                    every project folder
    <project-slug>/
      index.md                  the project: its chats and the notes they produced
      <chat-slug>.md            type: Conversation
  imported/
    <bundle-name>/…             read-only copies of bundles you imported
```

- **Note concept** (`type: Note`) is one per workspace. Frontmatter: `title`, `description` (first sentence), `resource: primnox://workspace/<id>`, `tags` (kind, project), `generated: {by: primnox/<model>, at}`, `sources` (the conversation that produced it), `status`, plus the extension keys `primnox_workspace_id` and `primnox_version`. The body is the note's current content (a slide deck gets its outline). It links to its project and conversation.
- **Conversation concept** (`type: Conversation`) is one per non-incognito chat in a project folder. It holds the title, the dates and the opening request, and links to every note and file that chat produced. It contains no summary, which would need a model call, and no transcript.
- **Project index** is one per Projects-view folder, linking its conversations and notes.
- **Frontmatter follows OKF exactly**: `type` is always present, timestamps are ISO-8601 UTC, and actors use the `<producer>/<version>` convention. Unknown keys are preserved when reading.
- **Model access** has two new read-only tools, confined to the bundle root:
  - `okf_list(path="/")`: a directory's `index.md` if it has one, otherwise its concepts (title, type, description).
  - `okf_read(path)`: one concept's frontmatter summary, its body (clipped to budget), and its outgoing links resolved to paths, with broken ones marked.
- **Context**: a new retrieval source injects the root index and the notes index, clipped to `context.okf_tokens` (a tunable), with one line saying how to open concepts. It sits under a new router domain, `knowledge`, which is on by default, and passes the same relevance gate as the other sources.
- **Import**: pick a folder in Settings → Knowledge. Its files are uploaded with their relative paths into `knowledge/imported/<name>/`. Conformance is checked per §11. Non-conformant files are listed, not fatal. Imported bundles are read-only to the model.
- **On-disk mirror**: a setting, `knowledge.mirror`. It defaults on when the vault is off. **With the vault on, the mirror is off and can't be turned on**, and the screen says why: bundles are plaintext markdown. The model's view (decision 4) is unaffected.
- **Hand-edit detection**: Primnox records the SHA-256 of every file it writes. Before rewriting a file, it compares. If someone else changed it, Primnox leaves it alone, marks it `edited outside Primnox`, and lists it in Settings.
- **log.md** gets an entry per creation, update or deletion, dated per §9.
- **Incognito chats and their notes are never written**, to disk or to the rendered bundle.

### Nice to have

- **Memory view**, `knowledge/memory/`: read-only concepts rendered from memory, one per category. Trust maps onto OKF's fields: `stated` → `verified: {by: human:user}`, `inferred` → `generated` only, superseded facts → `status: deprecated`. Rendering only, with no change to the memory service.
- Settings → Knowledge → **Open folder**, which opens the mirror in the OS file manager.
- `okf_list` also accepts `type:` to filter concepts by type.

### Out of scope (v1)

- Two-way sync (edits made outside Primnox flowing back). That's v2.
- Any change to memory's storage, reconciliation or injection.
- Any change to attached-document chunk search, or its 161-case suite.
- Replacing the graphify code graph. That's v2: an OKF export of graphify's wiki.
- OKF §10 Attested Computations.
- Model-written summaries of chats or notes.
- The web client (`web/`).

## Data Model

SQLite, `storage/schema.sql`, following that file's conventions:

```sql
-- One row per file Primnox wrote to the mirror, so a later rewrite can tell
-- "still ours" from "someone edited it".
CREATE TABLE IF NOT EXISTS okf_files (
    path         TEXT PRIMARY KEY,          -- bundle-relative, e.g. notes/trip-plan.md
    sha256       TEXT NOT NULL,             -- of the bytes Primnox last wrote
    source_kind  TEXT NOT NULL,             -- note | conversation | project | index | log | memory
    source_id    TEXT,                      -- workspace / conversation / folder id
    written_at   INTEGER NOT NULL,          -- ms
    edited_outside INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS okf_imports (
    name         TEXT PRIMARY KEY,          -- directory name under knowledge/imported/
    imported_at  INTEGER NOT NULL,
    files        INTEGER NOT NULL,
    conformant   INTEGER NOT NULL,          -- files that passed §11
    okf_version  TEXT                       -- from its root index.md, if declared
);
```

Slugs come from titles, lower-case ASCII with dashes. They avoid Windows-reserved names (`con`, `nul`, `com1`…), are capped at 80 characters, and get a `-2`, `-3` suffix on a clash. A slug is stable once written: renaming a note changes its title, not its path, so links survive.

## API Changes

These follow the app's existing FastAPI style:

| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/knowledge/okf` | — | `{mirror: {on, path, locked_reason}, bundles: [{name, kind, concepts, conformant, read_only}], edited_outside: [path]}` |
| POST | `/knowledge/okf/import` | multipart: files with `relative_path` | `{name, files, conformant, problems: [{path, reason}]}` |
| POST | `/knowledge/okf/imported/{name}/delete` | — | the GET shape |
| POST | `/knowledge/okf/rebuild` | — | the GET shape (rewrites everything not edited outside) |
| POST | `/knowledge/okf/open` | — | `{ok}`, opening the mirror folder in the OS |
| PATCH | `/settings` | `{"knowledge.mirror": "on"\|"off"}` | refused with a reason while the vault is on |

Tools (`tools/builtins.py`, `danger=LOW`):

```
okf_list {"path": "/notes"}        → index text or concept list
okf_read {"path": "/notes/trip-plan.md"}
  → {type, title, description, trust, status, body, links: [{text, path, exists}]}
```

## UI Changes

### Frontend Changes

- **Files:** `frontend/src/app/settings/KnowledgeTab.tsx` (new), `frontend/src/app/views/SettingsView.tsx` (adds the tab), `frontend/src/lib/crs.ts` (API methods and types).
- **Types:**
  ```ts
  type OkfBundle = { name: string; kind: 'notes' | 'projects' | 'memory' | 'imported'; concepts: number; conformant: number; read_only: boolean };
  type OkfState = { mirror: { on: boolean; path: string; locked_reason: string | null }; bundles: OkfBundle[]; edited_outside: string[] };
  ```
- **API client:** `okfState()`, `okfImport(files: File[])`, `okfDeleteImport(name)`, `okfRebuild()`, `okfOpenFolder()`.
- **Settings → Knowledge:**
  - One card per bundle: its name and kind, the concept count, and "N of M files are OKF" for imports.
  - A mirror switch that is disabled with the vault's reason when locked.
  - A list of files edited outside Primnox.
  - Import (a folder picker using `webkitdirectory`), Rebuild, and Open folder.
  - Every state is designed: loading, empty ("Nothing yet — notes the model writes appear here"), error, an import with problems, and the locked mirror.
- **In chat:** `okf_read` / `okf_list` show as ordinary tool rows. There's no new chat UI.

## Edge Cases

1. **A file edited outside Primnox.** It's never overwritten. It's flagged, and Rebuild skips it and says so.
2. **Path traversal.** `okf_read("../../primnox.db")`, an absolute Windows path, a `file:` URL, or a symlink out of the root are all refused. Paths are resolved and checked against the bundle root, not string-matched.
3. **A non-conformant import** (no frontmatter, empty `type`, bad YAML). It's imported, and the bad files are listed and skipped as concepts, per §11's "consumers MUST NOT reject".
4. **Broken links**, inside a bundle or to another bundle. They're tolerated and reported as `exists: false`, never an error.
5. **A huge concept** (a 2 MB note). `okf_read` clips it to budget and says it did. The index lists concepts, never bodies.
6. **Many notes** (1,000+). The notes index is grouped by project and month and clipped to `context.okf_tokens`, with a line telling the model to use `okf_list` for the rest.
7. **The vault is turned on while the mirror is on.** The mirror is removed securely (`vault.secure_delete`) and the setting locks. When the vault is turned off, the mirror stays off until switched on.
8. **Incognito.** Nothing from an incognito chat appears in any bundle, rendered or mirrored.
9. **Title clashes, and Windows-reserved or over-long names.** They get stable, safe slugs (see Data Model).
10. **Delete** a note, chat or folder. The concept is removed, the indexes are updated, and a log entry is written. A file that was edited outside Primnox is flagged, not deleted.
11. **Concurrent writes** (two notes saved at once). Files are written atomically (temp file, then `os.replace`) and `index.md` is rebuilt under one lock.
12. **An unknown `type`, or extra frontmatter keys, in an import.** Accepted and preserved.
13. **An import named like an existing one.** The two are kept apart (`name-2`), never merged over.

## Testing Criteria

**Happy path**
- Creating a workspace in chat A yields a note concept whose frontmatter is exactly as specified. The notes index and log list it, and a conformance check passes.
- **The end-to-end goal:** chat B is never given A's workspace id. With a scripted `okf_list` then `okf_read`, the reply quotes the note (echo provider).
- The project folder index links its chats, and each chat concept links the notes it produced.
- An imported conformant bundle is listed, and `okf_read` works across it.
- The context for a turn includes the knowledge index within `context.okf_tokens`, and the gate trace records it.

**Edge cases**
- A hand-edited file survives a rewrite and a rebuild, and appears in `edited_outside`.
- Each traversal attempt is refused.
- A non-conformant import yields `problems` and imports the rest.
- A broken link gives `exists: false`.
- Vault on means zero files under `APPDATA/knowledge`, the mirror setting refused, and the model's `okf_read` still working.
- Incognito content never appears.
- Reserved-name and clash slugs.
- Atomic writes under concurrent updates.

**Regression**
- `test_retrieval_regression.py`, `test_document_retrieval.py` and the memory suites pass unchanged.

## Dependencies

- **PyYAML**: already in the venv (6.0.3), but **must be added to `backend/requirements.txt`**, since the frozen build installs from it.
- The OKF v0.2 spec (§5 frontmatter, §6 links, §8 index, §9 log, §11 conformance).
- Existing services: `workspaces/service.py`, folders in `chat/turns.py`, `memory/service.py` (the view only), `storage/vault.py` (`is_enabled`, `secure_delete`), `cognition/router.py` and `relevance.py`, `settings/tunables.py`, and the tool registry.

## Open Questions

- Decision 4, rendering from the database, is proposed rather than chosen by you. It's what keeps the vault's promise with the mirror off. Confirm at review.
