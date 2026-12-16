# Primnox Web: chat, memory and files at the lowest cost

Status: proposal, 2026-12-13. Extends [ARCHITECTURE_WEB.md](ARCHITECTURE_WEB.md) (CRS/1.0-W)
under D10: the web app is for chatting, and coding stays in the desktop app.

Goal: replies stream smoothly on a cheap laptop, the chat remembers things and makes
files, and each turn costs as little as possible in model tokens, server work and
storage. Nothing here weakens D1/D2: the server and database only ever hold ciphertext.

## 0. One interface, two backends (decided 2026-12-13)

The web client's own interface (`web/client/src/ui`) was ported from desktop on
2026-08-31 and fell 361 interface commits behind. So Primnox Web now runs the
**desktop interface itself** (`frontend/`), built with `--mode web` (`.env.web`):

- The interface talks to its backend in two ways only: `fetch` to lib/crs.ts's `API`,
  and one WebSocket at `${API}/ws`. The web build points `API` at
  `https://backend.primnox.invalid` and `frontend/src/web/backend.ts` answers both
  in the page, with the desktop backend's routes and shapes. A route it doesn't
  have answers 501 with a sentence, which the interface already shows.
- `lib/platform.ts` `IS_WEB` hides what isn't true on the web: the Chat/Code
  switch (D10), the Privacy Mirror badge (D7), subscriptions, OmniRoute, routing,
  Compare and guides; provider wording says keys stay in the browser.
- The model call reuses `web/client/src/model` (provider adapters, SSE), with the
  same token batching as section 2.

**Status, 2026-12-13: phases 1 and 2 are live** on primnox-tester.onrender.com
(Render builds `frontend` with `npm ci && npm run build:web`, publishes
`frontend/dist-web`; the old `web/client` interface is retired, its runtime
kept). Still to do from phase 2: splitting the main chunk (step 7).

**Phase 1:** chats, streaming, stop,
retry, drafts, model providers (add, test, list models), stored in IndexedDB.
Not yet live: it has no sign-in, encryption, sync or tester keys, which the
current live client has.

**Phase 2, concretely.** `web/client/src/client.ts` `PrimnoxClient` already
composes everything needed (auth, vault, provider keys, tester key, send, cancel,
event feed); phase 2 backs `WebBackend`'s routes with it instead of `WebStore`:

1. **Gate before the app.** In the web build, `main.tsx` shows sign-in (Supabase
   email + password) and vault unlock / create (passphrase, recovery words) before
   rendering `App`, restyled from `web/client/src/ui/AuthGate.tsx` and
   `VaultGate.tsx` with the desktop's Fluent components. `/account` then answers
   from the session: the signed-in email, sign out.
2. **Turns:** `POST /conversations/{id}/turns` → `client.send()`; `DELETE /turns/{id}`
   → `client.cancel()`. Translate the runtime store's CRS/1.0-W events into the
   desktop's `CrsEvent` shapes (`turn.created.user_message`, `token`,
   `turn.completed.assistant_message`, …) and emit them on the in-page bus, so
   other devices' turns stream into the open chat live.
3. **History** comes from the runtime store (decrypted turns), not IndexedDB rows.
4. **Conversation metadata syncs.** Today web/client keeps titles, pins and archive
   state per browser (`ui/conversations.ts`), so a rename on one device doesn't
   reach the other. Add a sealed `conversation.meta` event (title, pinned,
   archived, folder) so the list is the same everywhere.
5. **Models:** `/models` routes map onto `ProviderKeyStore` (keys in the vault, so
   they follow the person to other devices). On first unlock, a tester with no
   profile gets the capped OpenRouter key via `claimTesterCredit()`, as now.
6. **Ship:** Render's static site builds `frontend` (`npm ci` in `frontend/`, then
   `npm run build:web`, publish `frontend/dist-web`) in place of `web/client`.
   Keep the same Supabase project and Render server: nothing server-side changes.
7. **Weak PCs:** the main web chunk is ~585 KB gzipped (the old client was smaller).
   Split the Settings, Library and Code-only screens out of it before launch, and
   measure first load on a 6x-throttled CPU.

## 0b. Engine v2 (2026-12-13): replaces the v1 event-log runtime

`frontend/src/web/engine/` (Engine, Session, io, seal) with
`web/server/src/records.ts` and migration `0005_records.sql`:

| | v1 runtime (web/client) | v2 engine |
|---|---|---|
| Stored per exchange | every token batch as an event row, forever (~12 KB) | one sealed row per turn, replaced in place, deflated (~0.5-2 KB) |
| Server lock | one global counter row for every user | each person's own counter row |
| First word | waited for a Render round trip | model asked at once; saving is write-behind |
| Requests per exchange | one per token batch plus start and finish | two (turn + title in one batch, then the finished turn) |
| Opening the app | replayed and decrypted the whole log | sealed rows cached in IndexedDB; fetch only what changed; decrypt titles only (2,000 chats / 22,000 rows: ~70 ms) |
| Other devices | Postgres-backed realtime on the events table | sealed Supabase broadcast (never stored) plus a "changed" ping |
| Offline | lost writes | outbox in IndexedDB, retried with backoff |
| Formats | its own events, translated to desktop shapes | the desktop's own rows, sealed |

The passphrase stays separate from the login password. The v1 tables
(events, turns, messages) are no longer written and can be dropped later.

## 1. One model call per turn

```
 browser (all plaintext work)                       Render + Supabase (ciphertext only)
 ─────────────────────────────                       ───────────────────────────────────
 1. pick memories   (keyword search, Web Worker)
 2. build context   (stable part first, for caching)
 3. call the model directly, stream the reply ──► provider (BYO key / tester key)
 4. show tokens as they arrive
 5. every ~300 ms: seal the new text, one POST ───► events (live fan-out, not kept)
 6. reply ends: seal the whole message, one POST ─► messages row, event log
 7. reply contained remember(...) / create_file(...)
    → never-save check, dedupe, seal, POST ────────► memories / artifacts rows
 8. on Download: convert Markdown → .docx/.pptx in the browser (lazy-loaded); nothing stored
```

The reply, the memory it saves and the file it makes all come from the same request.
There is no second "summarise this chat for memory" call after every turn, which would
roughly double the input tokens of every exchange.

## 2. Streaming: batch, don't wait per token (fix first)

Today `runtime/turn.ts` awaits `postEvent('token', …)` for every token before reading the
next one. A 1,000-token reply is 1,000 sequential requests to Render and 1,000 rows in
`events`, and the stream can go no faster than one Render round trip per token.

Change:

- Render tokens the moment they arrive; never wait on the network to show text.
- Every ~300 ms (or 1 KB), seal the text since the last flush and send **one** `token.chunk`
  event. The send happens in the background; the next tokens keep flowing.
- Chunks are for live fan-out to the user's other devices and are **not stored**
  (Supabase Realtime broadcast, or a short-lived row pruned at `turn.completed`).
- At the end, one sealed `message` holds the full reply. That is what's kept.
- If the tab dies mid-reply, the last flushed chunks give the partial text; `turn.cancelled`
  keeps it, as now. Durability drops from per-token to per-300 ms, which is a fine trade.

Effect: about 1,000 requests and rows per long reply become about 10 requests and 1 row.

## 3. Memory

### Saving: piggyback on the reply

- The model gets one tool, `remember(text, kind)`, with the same rules as desktop
  `tools/builtins.py` `_remember`: only stable facts and preferences the user stated, not tasks.
  Cost: the ~20 output tokens of the call itself.
- Saying "remember that…" maps to the same tool, as on desktop.
- Optional, off by default: a **quiet sweep**. When the chat has been idle for a while and
  10+ new user messages have arrived since the last sweep, one call to the cheapest model
  (Haiku 5.5 or a free OpenRouter model) reads **only the new user messages** and proposes
  memories. Batched, so the cost is spread over many turns.

### Checking, in the browser, before anything is sealed

- **Never save:** port `memory/never_save.py` to TypeScript (card, bank and ID numbers,
  passwords and keys, criminal history, immigration status). Same tests, same cases.
- **Dedupe / replace:** normalise the text and compare keyword overlap with existing memories
  of the same kind. A near-duplicate is skipped; one on the same subject replaces the older
  one (`superseded_by`, so it can be undone). No model call.

### Using: keyword search, no embedding model

- At unlock, decrypt all memories once into memory (they are small: 2,000 memories is about
  200 KB of text) and build a BM25 keyword index in a Web Worker.
- Per conversation, pick the top memories for the first message and **keep that block fixed**
  for the conversation, adding new ones at the end only. A memory block that reshuffles every
  turn breaks prompt caching; a fixed one is billed at the cached rate (0.05x to 0.1x).
- Cap the block at about 1,500 tokens.
- Why not embeddings: transformers.js means a 25 to 90 MB model download and seconds of CPU
  on a weak PC; a provider embeddings API sends every memory to one more company. Keyword
  search over a few thousand short notes is good enough and free. Revisit with measured misses.

### Schema change

`memories.embedding_ct` is `not null`. Migration `0005` makes it nullable, and adds
`superseded_by text` and `slot text` to match desktop.

## 4. Files

- The model writes a file as **Markdown** through `create_file(title, kind, markdown)` where
  `kind` is `document | slides | sheet | page`. Markdown is the cheapest form to generate:
  no XML, no styling tokens.
- Stored on the server as an encrypted artifact, in the tables that already exist
  (no new table needed):
  - `workspaces`: one row per artifact. `kind` = `document | slides | sheet | page`,
    `title_ct` sealed, `origin_turn_id` links it to the chat, `current_version`.
  - `workspace_versions`: one row per version. `files_ct` sealed
    `{ "content.md": "...", "meta.json": {...} }`. Every edit by Claude or by hand adds a
    version, so earlier ones can be reopened and restored, as on desktop.
  - A few KB per artifact. Anything over ~256 KB sealed (big tables, embedded images) goes
    to R2 as an encrypted blob, and `files_ct` keeps only its R2 key and hash.
- **Showing it (the artifact panel and Library)**, all rendered in the browser from the stored
  Markdown, nothing pre-rendered on the server:
  - `document`: the formatted page (the same Markdown renderer as chat replies);
  - `slides`: a slide-by-slide preview in the panel, drawn from the same section split the
    PowerPoint export uses, so the preview and the download match;
  - `sheet`: a table view;
  - `page`: the sandboxed iframe (below).
  - Opening an artifact on another device: the list comes from `workspaces`, the content
    from the latest `workspace_versions` row, decrypted on that device. A new or changed
    artifact also arrives as an event, so an open panel updates live.
  - **Library**, the same place as on desktop (`frontend/src/app/views/LibraryView.tsx`; the
    shared rail already has the `library` view): an **Artifacts** tab listing `workspaces`
    rows (title, kind, chat it came from, last changed; open, download, rename, delete) and a
    **Files** tab listing uploads from `assets` (stored in R2). Search runs over the decrypted
    titles in the browser. Web shows only these two tabs: notes, projects, calendar and
    lessons stay desktop features until they're ported.
  - Library thumbnails: a small image the browser draws the first time it shows the
    artifact, encrypted and put in R2, so the Library doesn't re-render every card.
- **The finished .pdf / .pptx / .docx** is built on Download and not stored. If people
  re-download big decks often, cache the built file encrypted in R2 keyed by
  `(artifact, version, format)`; until then it isn't worth the storage.
- **Generated Office files are never stored.** On Download, the browser converts the Markdown:
  - Word: the `docx` npm package, the same block mapping as desktop `artifacts/export.py`
    (headings, paragraphs, lists, tables, code, quotes);
  - PowerPoint: `pptxgenjs`, a title slide and a slide per section, long lists and tables split;
  - Excel: a Markdown table to `.xlsx` with a small writer; CSV needs nothing;
  - PDF: the browser's print-to-PDF on the rendered page.
  Each converter is a separate chunk loaded only when its button is clicked, so a weak PC never
  downloads them unless it uses them. Server cost: zero.
- `page` (HTML/React) artifacts run in the same sandboxed iframe as desktop
  (`ArtifactFrame.tsx`, no `allow-same-origin`, CSP blocks network). Rendering a page is
  display, not coding, so D10 allows it.

## 5. Where bytes live, and what it costs

| Data | Store | Why |
|---|---|---|
| Messages, memories, artifact Markdown (ciphertext) | Supabase Postgres | Small text; already there; RLS. |
| Live token chunks | Realtime broadcast, not stored | Nobody needs them after the reply ends. |
| Uploaded files, images (ciphertext blobs) | **Cloudflare R2** | Browser encrypts, Render hands out a presigned PUT/GET URL, R2 stores bytes it can't read. 10 GB a month free with no expiry, free downloads, S3-compatible presigned URLs; keeps Postgres small. |
| Long-term archive | User's GitHub repo (as designed) | Free, user-owned. |
| Artifacts (Markdown + every version), encrypted | Supabase `workspaces` / `workspace_versions` | Already in the schema; tiny. |
| Big artifact parts, Library thumbnails, encrypted | R2 | Keeps Postgres small. |
| Generated .docx / .pptx / .pdf | Not stored (optional R2 cache later) | Rebuilt from Markdown on demand. |

Render's only new job is issuing presigned R2 URLs. It never sees plaintext.

Testing-phase costs (decided 2026-12-13):

- **Supabase Free** for the database, with cleanup: delete a turn's `token` batch rows once
  `turn.completed` lands, and prune events every device has synced past (`min_retained_seq`).
  About 5 KB per exchange, so ~100,000 exchanges fit in 500 MB. Move to Pro ($25/month) when
  the size check says it's filling.
- Render `/health` runs one tiny query (`select 1`) and reports database size, so the existing
  10-minute ping also keeps the free Supabase project from pausing.
- **Cloudflare R2** for files. The R2 code talks the S3 API, so moving to AWS S3 later is a
  config change. The AWS credits stay unused for now.

## 6. Prompt layout for caching

Order every request so the start never changes within a conversation:

1. system instructions (fixed text)
2. tool definitions (`remember`, `create_file`), fixed
3. the conversation's memory block (fixed per conversation, appended only)
4. history, oldest first; trimmed from the oldest when over budget
5. the new message

Mark a cache point after (3) and at the end of history for providers that support it
(Anthropic, OpenRouter's cache pass-through, Gemini implicit caching).

## 7. Auto routing ("Jev"): pick the model per message

> **Update 2026-12-16:** Jev is a decision model, not a router. The app asks `typesafe/jev-1.14`
> (`POST /decisions`) about each message and routes by itself to a fixed list of models
> (`web/client/src/model/jev.ts`). The 2026-12-15 note below describes what this replaced.
>
> **Update 2026-12-15:** Jev is TypeSafe's Jev Router on OpenRouter (`typesafe/jev-router`), not
> OpenRouter's Auto Router. Beta credit sends easy messages to `openrouter/free` and hard ones to
> Jev while the budget allows (`web/client/src/model/jev.ts`). The text below is the earlier plan.

"Auto" in the model picker. **Jev** decides which of OpenRouter's models answers each message
(466 models listed on 2026-12-13). Decided 2026-12-13: let Jev decide, not fixed rules.

**Jev, version 1 = OpenRouter's Auto Router (`openrouter/auto`)**, wrapped by Primnox:

- OpenRouter's router weighs task difficulty, benchmark results and live prices across its
  whole catalog and adjusts reasoning effort. It supports tools and structured output, which
  `remember` and `create_file` need. It has no fixed price: the message is billed at the
  rate of the model it picks. Check OpenRouter's docs for any router fee before launch.
- Nothing to build or host, and the browser still calls OpenRouter directly, so the
  zero-knowledge design and the tester keys' monthly caps are unchanged.

What the Primnox wrapper adds, in the browser:

1. **First message of a chat → `openrouter/auto`.** Read the model that actually answered
   from the response's `model` field.
2. **Follow-ups → that model directly**, not Auto again. Switching models mid-chat throws away
   the provider's cached prefix (section 6), which costs more than routing saves.
3. **Step up, never down:** if a follow-up attaches images/PDFs the pinned model can't read,
   or the person presses "Try a stronger model", send that one message back through Auto with
   a minimum price/quality floor, and pin the new model.
4. **"Answered by …"** under every reply; choosing a model by hand turns Jev off for that chat.
5. On-device log of the picked model per message and any "Try a stronger model" presses: the
   signal that Jev picks too cheaply.

**Jev, version 2 (only if version 1 picks badly or costs too much):** Primnox's own router.
A very cheap fast model (for example `qwen/qwen4-35b-a3b` at $0.024 in / $0.144 out per million
tokens, about $0.00001 a message) reads the message plus a short catalog of ~10 vetted models
(id, price, strengths) kept in one file, and answers with one model id. Costs a few hundred
milliseconds before the first word. The catalog is the part that needs care: prices are live
from `https://openrouter.ai/api/v1/models`, quality from an independent leaderboard such as
Artificial Analysis.

Free models (`:free`) stay out of Jev's picks: they are rate-limited and can vanish.

## 8. Build order

1. **Batched streaming** (section 2). Biggest win for both lag and cost; no new features.
2. **never_save in TypeScript** + migration 0005.
3. **`remember` tool + keyword memory** (save, dedupe, recall, fixed memory block).
4. **`create_file` + artifact panel + browser Word/PowerPoint/PDF download.**
5. **Jev auto routing** (section 7): `openrouter/auto` for the first message, pin the model it picked, "Answered by" label.
6. **R2 for uploads + Library** (a Cloudflare account, one bucket, an R2 API token as Render env vars).
7. Optional: quiet memory sweep; prompt-cache markers per provider.

Each step ships on its own and leaves a working app.

## 9. Measure, don't guess

Before and after step 1, on the live site, with Chrome's CPU throttled 6x:
time to first token on screen, the longest main-thread block during a 1,000-token reply,
requests sent per reply, and rows written per reply.
