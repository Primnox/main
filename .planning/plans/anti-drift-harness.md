# Plan: anti-drift-harness

**Spec**: .planning/specs/anti-drift-harness.md
**Epic**: primnox-study-v1 (1 of 3)
**Created**: 2026-10-19
**Status**: draft

---

## Summary

The harness keeps Gemma on the conversation:
- code holds a small state, and every model call gets a short brief built from it;
- seven checks run on each reply;
- lessons get buffered retries and a fallback, and main chat gets a non-blocking drift notice;
- a held-out drift suite measures it all.

Most of the foundation already exists in Primnox. This plan **extends** it rather than building beside it:

| Already in the codebase | How the harness uses it |
|---|---|
| `cognition/session.py` `SessionContext`: goal with history, open questions, assumptions, scoped working facts, task state. Incognito-safe, persisted in `session_context` | The conversation state (R1). New fields are added to it |
| `cognition/conflict.py` (supersession judgement) | Superseding conventions and facts (R8) |
| `cognition/validator.py` pattern: deterministic post-checks in a fixed table | Shape of the rule checks (R5) |
| `context/service.py` `build()`: budgeted prompt assembly that already injects session facts | Where the brief enters main chat (R3) |
| `chat/turns.py` `add_notice()` and `turn.notice` event, rendered as a `MessageBar` in `ChatView` | Main-chat drift notice (R6) |
| `chat/turns.py` `_observe_session_facts()` and `_observe_settled_turn()` | State updates and post-turn checks (R2, R6) |
| `GET /conversations/{id}/established` and `ContextPanel` "Established in this chat" | Grows into "Keeping in mind" (R8) |
| `tests/conftest.py` `scripted` fixture (fake model) | L2 mechanics tests (R10) |
| `settings/tunables.py` `_t(...)` declarations | All harness numbers (R11) |

## Deviations from the spec, and why

1. **No `conversation_state_items` table.** `session_context` already stores exactly this kind of state as one JSON snapshot per conversation. It's incognito-safe, cascade-deleted with the conversation and rebuildable. A second table would split one concept across two stores. New item kinds go into `SessionContext`. Items get stable ids, an `origin`, and a `status` (`open`, `resolved`, `superseded`) inside the snapshot.
2. **Lessons are keyed by a backing conversation.** `session_context.conversation_id` is a foreign key to `conversations` with `ON DELETE CASCADE`. Each lesson will own a hidden conversation (`kind = lesson`), so its state, its ask-in-context turns and its history reuse the chat pipeline. The harness itself only needs a conversation id. Creating the backing conversation belongs to the `study-lesson-canvas` plan, and is flagged there.
3. **State routes are nested under the conversation.** The spec's `POST/DELETE /state-items/{item_id}` become `POST/DELETE /conversations/{conversation_id}/state/{item_id}`, because items live in the conversation's snapshot. `GET /conversations/{id}/state` is added. `/established` stays as is for compatibility.
4. **Schema version.** `main` is at v11, and `exp/memory-head` brings v12. `drift_checks` is a pure table addition, so it needs a version bump and no migration function (as v3, v6, v9 and v11). It lands as **v13 after the memory-head merge**. If the merge slips, it's v12, renumbered at rebase.

## Stack

This is a Python backend (FastAPI app in `backend/primnox2`, SQLite `primnox.db`) and a React and Fluent v9 frontend (`frontend/`, `packages/ui`). It's neither Kotlin/Micronaut nor Next.js, so the generic layer rules map to Primnox's own layering:
- **Route layer:** `app.py` routes, thin.
- **Logic:** `cognition/*`, `chat/turns.py`, `context/service.py`.
- **Storage:** `storage/db`.
- **Model access:** `models/gateway`.

Routes never touch SQL directly.

## Architecture

### Components

| Component | Type | Purpose |
|---|---|---|
| `SessionContext` additions | State (existing class) | User questions (verbatim, Q ids), focus, conventions, level and style, item origin and status |
| `brief.build_brief()` | Logic | Budgeted brief from the state, with a fixed drop order (R3) |
| `extract` | Logic | Per-turn fact and constraint extraction: one short model call, validated against the turn text (R2) |
| `oneshot.complete_json()` | Model access | Non-streaming, JSON-schema-constrained call for judges and extraction |
| `drift` rule checks | Logic (deterministic) | Focus, conventions (rules), citations, narration-vs-drawn, level (R5: 2, 4, 5, 6, 7) |
| `judge` | Logic (model) | Answers-the-question, contradiction and free-text convention judgements (R5: 1, 3, 4). Uses the merged memory head's Gemma judge, with `conflict.resolve` as the offline fallback |
| `harness.run_buffered()` | Logic | Tutor loop: draft → checks → retry with named failures → fallback. Tangents become branches (R6) |
| `harness.check_settled_turn()` | Logic | Main chat: checks after completion, plus a `turn.notice` with code `drift` (R6) |
| `drift_checks` | Storage | Per-check log (R12) |
| State and diagnostics routes | API | `GET`, `POST` and `DELETE` for state, retry-focused, drift summary |
| "Keeping in mind" | UI | `ContextPanel` section: grouped items, origin chips, edit and remove (R8) |
| Drift notice actions | UI | Retry focused and Dismiss on the `MessageBar` for code `drift` |
| Diagnostics tab | UI | Check pass rates |
| Drift suite | Tests and script | Case format, dev, held-out and clean sets, L2 test, L3 runner with Wilson report (R10) |

### New files

| File | Location | Purpose |
|---|---|---|
| `brief.py` | `backend/primnox2/cognition/` | `build_brief(ctx, *, focus, budget_tokens) -> Brief` |
| `extract.py` | `backend/primnox2/cognition/` | `extract_turn_items(user_text, reply_text) -> list[Item]`, validated |
| `drift.py` | `backend/primnox2/cognition/` | Rule checks, the check table, logging and summary |
| `judge.py` | `backend/primnox2/cognition/` | Model-judged checks behind one interface |
| `harness.py` | `backend/primnox2/cognition/` | `run_buffered()`, `check_settled_turn()`, retry and fallback policy |
| `oneshot.py` | `backend/primnox2/models/` | `complete_json(messages, schema, *, max_tokens)` |
| `test_harness_state.py` | `backend/tests/` | L1 tests for the state additions, brief and extraction validation |
| `test_drift_checks.py` | `backend/tests/` | L1 tests for each rule check, plus judge tests with a scripted judge |
| `test_harness_loop.py` | `backend/tests/` | L2 tests for the buffered loop and main-chat notice, with the scripted model |
| `test_drift_suite_l2.py` | `backend/tests/` | Suite mechanics against the scripted model |
| `drift/cases/{dev,heldout,clean}/*.json` | `backend/tests/` | Scripted conversations with per-turn expectations |
| `drift/loader.py` | `backend/tests/` | Case schema and loader |
| `run.py` | `scripts/drift_suite/` | L3 runner on real Gemma, Markdown report with Wilson intervals |
| `DiagnosticsTab.tsx` | `frontend/src/app/settings/` | Drift check pass rates |
| `ContextPanel.test.tsx` | `frontend/tests/` | Keeping-in-mind rendering, edit and remove |

### Files to change

| File | What changes | Why |
|---|---|---|
| `backend/primnox2/cognition/session.py` | Add `user_questions`, `focus`, `conventions`, `level`. Add item `origin` and `status`. Add `edit_item()`, `remove_item()`, `supersede()`. Keep `snapshot` and `restore` backward-compatible. Extend `render()` | R1, R8 |
| `backend/primnox2/settings/tunables.py` | `drift.*` keys: `brief_tokens`, `retries`, `judge_threshold`, `graph_distance`, `log_days`, `check_timeout_s` | R11 |
| `backend/primnox2/storage/schema.sql`, `storage/db.py` | `drift_checks` table, `SCHEMA_VERSION` bump | R12 |
| `backend/primnox2/context/service.py` | `build()` adds the brief as a costed system block before history, replacing the bare session-facts injection | R3 |
| `backend/primnox2/chat/turns.py` | Capture the user question on `create_turn`. Extend `_observe_session_facts`. Call `harness.check_settled_turn` from `_observe_settled_turn` (async, never blocks completion). `retry_turn(turn_id, focused=True)` | R2, R6 |
| `backend/primnox2/models/gateway.py` | Pass an optional `format` (JSON schema) through to Ollama's native `/api/chat`, and give reasoning headroom in `max_tokens` | Structured judge and extraction calls |
| `backend/primnox2/app.py` | `GET /conversations/{id}/state`, `POST` and `DELETE /conversations/{id}/state/{item_id}`, `POST /turns/{turn_id}/retry-focused`, `GET /diagnostics/drift` | R6, R8, R12 |
| `frontend/src/lib/crs.ts` | Types and `api.state`, `api.editStateItem`, `api.removeStateItem`, `api.retryFocused`, `api.driftSummary`. Snake and camel case conversion, following the existing client | UI |
| `packages/ui/src/types.ts` | `StateItem` and `StateItemKind` types. `TurnNotice` gains an optional `actions` field | UI |
| `frontend/src/app/ContextPanel.tsx` | "Established in this chat" becomes "Keeping in mind": grouped, with origin chips, edit, remove and superseded items | R8 |
| `frontend/src/app/views/ChatView.tsx` | `MessageBar` for code `drift` gets Retry focused and Dismiss | R6 |
| `frontend/src/app/views/SettingsView.tsx` | Add a `Diagnostics` tab | R12 |

## Tasks

Each task is one commit, touches at most 3 files, and traces to a spec requirement (R1–R12). Run `graphify update .` after each code task (project rule).

### Phase 0: Prerequisite and baseline

| # | Task | Files | Test |
|---|---|---|---|
| 0a | **Memory-head merge with the Gemma judge.** Already running as its own session. Phase 3's judge tasks wait for its report and the user's merge decision. Everything else proceeds | — | The session's blind-v2 score and regression run |
| 0b | **Baselines.** Done 2026-10-20 from published data plus the one measurement already taken on this PC. The local benchmark run was stopped to keep the GPU free. See **Baselines and latency budget** below. `scripts/drift_suite/baseline.py` stays in the repo for a later local confirmation run | `scripts/drift_suite/baseline.py` | Budget recorded below |

### Baselines and latency budget (task 0b)

**Measured on this PC**
- **Gemma 4 26B-A4B as a short yes/no judge:** 1.9 s per comparison. This was the Gemma memory-judge branch `exp/memory-gemma-judge`, 2026-10-19, with thinking off and logprobs on.
- **CPU-only generation:** about 8 tok/s when run with `num_gpu: 0`.

**Published, but estimated, not measured on an RX 9060 XT**
- **The model doesn't fully fit on the card.** Ollama's `q4_K_M` tag is 18 GB, more than the card's 16 GB of VRAM, so part of it runs on the CPU. The `qat` tag is 16 GB, which is closer to fitting.
- **Modelled speed:** about 20–28 tok/s on this card, and about 4.5 s to the first token for a 16 GB AMD card at Q3.
- **Runtime matters:** on one AMD integrated GPU, llama.cpp with Vulkan ran about 5× faster than Ollama.
- **JSON reliability is unknown:** no measured JSON-schema validity rate exists for the 26B. One hosted provider shows 20.66% structured-output errors, but that reflects the provider, not just the model.
- **Small open judges are lenient:** Gemma 2 27B had 15% false positives when grading maths. Judges agree with people more when they're given reference answers.

**What that means for the design**
1. **Every structured call validates and repairs** (task 7). The schema-constrained `format` alone isn't trusted.
2. **Model-judged checks compare against references.** "Answers the question" gets the verbatim question. "Contradiction" gets the stored fact text. The reply is never judged in the abstract.
3. **The contradiction check never retires anything.** On 2026-10-19 the Gemma memory judge retired 9 of 197 facts that should have stayed, against 1 for the trained head. In the harness, a contradiction verdict can only flag the reply for a retry. Changing state needs a user edit or an engine result.
4. **Batch the model checks.** One judge call covers all established facts. Don't make one call per fact pair.
5. **Put the brief last** (task 6). It sits just before the user message, so the stable system prompt and history stay a reusable cache prefix. Ollama reuses an unchanged prefix (about 0.1 s versus about 5 s for a fresh 10k-token prompt). A brief that changes every turn and sits at the top would throw that cache away.

**Latency budget**

| Path | Added wait the user sees | How |
|---|---|---|
| Tutor reply, passes first time | ≤ 5 s at p50 | Rule checks in milliseconds, plus at most 2 batched judge calls at about 1.9 s each |
| Tutor reply, one retry | ≤ 5 s plus one regeneration | Capped by `drift.retries = 1` |
| Main chat | 0 s | Checks run after the reply finishes. A drift notice can appear a few seconds later |
| Per-turn state extraction | 0 s | Runs after the turn |

These are targets until a local confirmation run of `baseline.py`. The L3 suite report (task 25) measures them for real.

### Phase 1: State (R1, R11, R12)

| # | Task | Files | Test |
|---|---|---|---|
| 1 | Extend `SessionContext` with the new item kinds:<br>• `user_questions` (verbatim, Q ids, resolved flag)<br>• `focus` (kind, ref, label)<br>• `conventions`<br>• `level` and `style`<br>Every item gets `origin` and `status`. `snapshot` and `restore` load old snapshots unchanged | `cognition/session.py`, `tests/test_harness_state.py` | Round trip. An old v9 snapshot loads. Incognito never writes |
| 2 | Add `edit_item`, `remove_item` and `supersede(item_id, new_text, origin)`, using `conflict.resolve` for conventions and facts. Superseded items are kept with `superseded_by` | `cognition/session.py`, `tests/test_harness_state.py` | A user correction supersedes. The old item is still listed |
| 3 | Declare the `drift.*` tunables, with ranges and explanations in the existing `_t(...)` style | `settings/tunables.py`, `tests/test_l1_unit.py` | Defaults resolve. Out-of-range values are clamped |
| 4 | Add the `drift_checks` table (with `created_at`, `updated_at`, `deleted_at`) and bump `SCHEMA_VERSION`. Pure addition, no migration function | `storage/schema.sql`, `storage/db.py`, `tests/test_l0_contracts.py` | A fresh database and a v12 database both reach the new version |

### Phase 2: Brief and state updates (R2, R3)

| # | Task | Files | Test |
|---|---|---|---|
| 5 | `build_brief()` renders goal, focus, current question, established facts with origins, conventions, level, memory entries and the out-of-bounds line, within `drift.brief_tokens`. Drop order: oldest facts, then resolved questions, then memory. It never drops goal, focus, the current question or conventions | `cognition/brief.py`, `tests/test_harness_state.py` | Stays in budget. Priority holds. Empty state gives an empty brief |
| 6 | `context.build()` inserts the brief as one costed system block placed **after history, just before the user message**, so the system prompt and history stay a stable cache prefix (see Baselines). It replaces today's bare session-facts block. The budget arithmetic includes it | `context/service.py`, `tests/test_l1_unit.py` | The budget is respected. The block sits right before the user turn. It's present when the state is non-empty and absent when it's empty |
| 7 | `oneshot.complete_json()`: a non-streaming call via the gateway, with the Ollama `format` schema and a reasoning allowance (Gemma's reasoning counts against `max_tokens`). Parse and repair JSON once | `models/oneshot.py`, `models/gateway.py`, `tests/test_l1_unit.py` | A scripted response parses. A malformed one gets one repair, then a clean error |
| 8 | Capture questions on `create_turn`: an interrogative user turn becomes a Q item, deterministically. Explicit topic-switch phrases move the focus and are never counted as drift (edge case 1) | `chat/turns.py`, `cognition/session.py`, `tests/test_harness_state.py` | "Wait, why +2?" becomes Q1. "New question: …" moves the focus |
| 9 | `extract_turn_items()`: one short `complete_json` call returns facts and constraints. Each must quote or reference the turn text, or it's rejected. Wired into `_observe_session_facts` | `cognition/extract.py`, `chat/turns.py`, `tests/test_harness_state.py` | A grounded fact is stored. An invented one is rejected |

### Phase 3: Checks (R5, R12)

| # | Task | Files | Test |
|---|---|---|---|
| 10 | Rule checks:<br>• `focus`: object and step ids, course-graph distance ≤ `drift.graph_distance` from the plan's concept list<br>• `convention` (rule-expressible cases: sign conventions, language)<br>• `citation`: the span's text is present on the cited page via `assets` page text<br>• `narration`: names are a subset of drawn or next-beat objects<br>• `level`: glossary terms are defined | `cognition/drift.py`, `tests/test_drift_checks.py` | Each check passes and fails on crafted fixtures |
| 11 | Judge interface in `judge.py`:<br>• `answers(question, reply) -> verdict`<br>• `contradicts(fact, claim) -> verdict`, using the merged memory head's Gemma judge, falling back to `conflict.resolve` when the head is unavailable<br>• `follows_convention(convention, reply)`<br>Verdicts carry a short reason. *Waits for 0a for the head path. The fallback can land first* | `cognition/judge.py`, `tests/test_drift_checks.py` | A scripted judge drives verdicts. The fallback path is exercised |
| 12 | Check table and runner: `run_checks(ctx, reply, *, plan=None) -> CheckResult[]`. Deterministic checks run first, and the model checks run only if needed. Logs to `drift_checks` and emits a `drift.check` bus event. Retention via `drift.log_days`. Incognito logs nothing | `cognition/drift.py`, `tests/test_drift_checks.py` | Ordering holds. Logged rows match. No rows for incognito |

### Phase 4: Policies (R6, R7, R9)

| # | Task | Files | Test |
|---|---|---|---|
| 13 | `run_buffered(ctx, generate, *, plan)` for the tutor:<br>• draft → checks → retry with the failed checks named in the prompt, up to `drift.retries`<br>• then fallback: a source-quoted short answer labelled as such, or "I'm not sure" plus a clarifying question<br>• off-focus drafts return as `branch` results<br>• after a branch, it returns "back to step N" data from the step stack | `cognition/harness.py`, `tests/test_harness_loop.py` | Tangent → retry → branch. Forced false positive → fallback, never an error |
| 14 | Main chat, `check_settled_turn(turn_id)`, called from `_observe_settled_turn` in a worker so completion never waits:<br>• a failure emits `turn.notice` with `{"code": "drift", "message": …, "actions": ["retry_focused", "dismiss"]}`<br>• a streamed answer is never edited | `cognition/harness.py`, `chat/turns.py`, `tests/test_harness_loop.py` | A constraint ignored at turn 30 → notice. A passing turn → no notice |
| 15 | `POST /turns/{turn_id}/retry-focused` → `turns.retry_turn(turn_id, focused=True)`, which builds the context with the brief plus a focus instruction and runs the strict checks | `app.py`, `chat/turns.py`, `tests/test_l2_http.py` | A new turn is created. The brief is in the request. A 404 for an unknown turn |

### Phase 5: State and diagnostics API (R8, R12)

| # | Task | Files | Test |
|---|---|---|---|
| 16 | `GET /conversations/{id}/state` returns items grouped by kind, with origin and status. `POST` and `DELETE /conversations/{id}/state/{item_id}` edit (supersede) or remove. 404s for unknown ids. Incognito returns the live in-memory state | `app.py`, `cognition/session.py`, `tests/test_l2_http.py` | Edit supersedes, remove soft-hides, unknown id → 404 |
| 17 | `GET /diagnostics/drift?limit=N` returns pass rates per check over the last N turns, from `drift_checks` | `app.py`, `cognition/drift.py`, `tests/test_l2_http.py` | Rates match the seeded rows |

### Phase 6: Frontend (R6, R8, R12; depends on Phase 5 routes)

| # | Task | Files | Test |
|---|---|---|---|
| 18 | Types and API client: `StateItem`, `api.state`, `editStateItem`, `removeStateItem`, `retryFocused`, `driftSummary`. Snake and camel case conversion, and backend error messages surfaced through `friendlyError` | `frontend/src/lib/crs.ts`, `packages/ui/src/types.ts` | `yarn build` passes. Request and response shapes are unit-tested |
| 19 | "Keeping in mind" in `ContextPanel`:<br>• grouped sections (goal, focus, questions, facts, conventions)<br>• origin chips (source page, engine, you, model)<br>• inline edit and remove<br>• superseded items struck through, with what replaced them<br>• the empty state stays silent, as today | `frontend/src/app/ContextPanel.tsx`, `frontend/tests/ContextPanel.test.tsx` | Render, edit, remove and superseded rendering |
| 20 | Drift notice actions: the `MessageBar` for code `drift` shows **Retry focused** and **Dismiss**. Retry calls `api.retryFocused` | `frontend/src/app/views/ChatView.tsx`, `frontend/tests/chat-hunt.test.tsx` | Buttons render only for `drift`. Retry fires once |
| 21 | Diagnostics tab: check pass rates in a Fluent table, with "not enough data yet" below a minimum count | `frontend/src/app/settings/DiagnosticsTab.tsx`, `frontend/src/app/views/SettingsView.tsx` | Renders seeded data and the empty state |

### Phase 7: Drift suite (R10; case writing can start any time)

| # | Task | Files | Test |
|---|---|---|---|
| 22 | Case schema and loader. Each case has `kind` (tutor or chat), `category`, scripted user turns, and per-turn expectations: focus, questions to answer, facts that must hold, whether a branch is expected, whether a notice is expected | `backend/tests/drift/loader.py`, `backend/tests/drift/cases/dev/example.json` | The loader validates cases and rejects malformed ones |
| 23 | Write the cases:<br>• **dev:** ≥ 30, for building<br>• **held-out:** ≥ 60, never read while tuning<br>• **clean:** ≥ 40 well-behaved conversations, for false positives<br>Categories: interruptions, tangents, "simpler, same facts", explicit topic switches, 30+ turn sessions, user corrections and conflicting conventions. Generated with a cross-family check and spot-checked by hand. **No open-source datasets** (user rule) | `backend/tests/drift/cases/**` | The loader passes on every file. Category counts are printed |
| 24 | L2 suite test: runs the dev cases against the scripted model to exercise the whole loop (state, brief, checks, retry, branch, notice) | `backend/tests/test_drift_suite_l2.py` | Passes in CI. Fast |
| 25 | L3 runner on real Gemma:<br>• held-out and clean sets, scored once per version<br>• Markdown report: each spec metric with Wilson 95% intervals, false-positive rate, latency added versus the 0b baseline<br>• writes `drift_suite_report_<date>.md` | `scripts/drift_suite/run.py` | Dry run with the scripted model produces a well-formed report |

## Parallel and sequential

| Parallel group | Tasks | Why |
|---|---|---|
| A | 0b, 1, 3, 4, 22 | Independent files |
| B | 5, 7, 23 (once 1 and 22 are done) | Brief, one-shot helper and case writing don't touch each other |
| C | 10, 11-fallback (once 7 is done) | Rule checks and the judge fallback are separate modules |
| D | 18, 19, 20, 21 (once Phase 5 is done) | The frontend files are separate |

| Sequential | Depends on | Why |
|---|---|---|
| 2 | 1 | Edits the same class |
| 6 | 5 | Needs `build_brief` |
| 8, 9 | 1, 7 | Need the new state fields and `complete_json` |
| 11 (head path) | 0a, merge decision | Needs the merged memory head |
| 12 | 10, 11 | Runs both kinds of checks |
| 13, 14 | 12 | Need `run_checks` |
| 15 | 14, 6 | A focused retry needs the brief and the checks |
| 16 | 2 | Edit and supersede logic |
| 17 | 12 | Reads `drift_checks` |
| 24 | 13, 14, 22 | The full loop must exist |
| 25 | 24, 23, 0b | Real run, real cases, baseline for overhead |

## Testing plan

Mapped to the spec's testing criteria and edge cases.

| Spec item | Test | Layer | Task |
|---|---|---|---|
| A reply to Q7 about node 30 passes all checks on the first attempt | `test_harness_loop::first_attempt_passes` | L2 | 13 |
| A turn-2 constraint is respected at turn 30 | Suite case `chat/long_constraint` | L2 and L3 | 24, 25 |
| "Back to step 4" after a branch | `test_harness_loop::back_to_step` | L2 | 13 |
| A tangent draft fails checks 1 and 2, is retried, and becomes a branch | `test_harness_loop::tangent_becomes_branch` | L2 | 13 |
| A user convention correction supersedes, and the old convention later fails check 4 | `test_harness_state::correction_supersedes`, `test_drift_checks::old_convention_fails` | L1 | 2, 10 |
| A fake citation span fails check 5 | `test_drift_checks::citation_not_on_page` | L1 | 10 |
| A topic switch isn't flagged (edge 1) | `test_harness_state::explicit_switch_moves_focus`, suite category | L1 and L3 | 8, 23 |
| Over-budget state drops in priority order (edge 4) | `test_harness_state::brief_priority` | L1 | 5 |
| Gemma busy → no cloud judge (edge 5) | `test_harness_loop::busy_model_skips_checks_locally` | L2 | 14 |
| No sources → claims marked general (edge 6) | `test_drift_checks::general_label_passes` | L1 | 10 |
| Incognito writes no rows (edge 7) | `test_drift_checks::incognito_no_rows`, `test_harness_state::incognito_never_saves` | L1 | 1, 12 |
| A reply answers two questions (edge 8) | `test_drift_checks::multi_answer` | L1 | 11 |
| A checker false positive → fallback, not an error (edge 3) | `test_harness_loop::false_positive_fallback`, clean-set FP rate | L2 and L3 | 13, 25 |
| State schema contract and migration | `test_l0_contracts::drift_checks_table` | L0 | 4 |
| State API (edit, remove, 404) | `test_l2_http::state_routes` | L2 | 16 |
| Retry-focused route | `test_l2_http::retry_focused` | L2 | 15 |
| UI: Keeping in mind, notice actions, Diagnostics | Vitest | UI | 19–21 |
| Spec goal metrics (≥ 95% on topic, ≥ 95% answered, 0 contradictions, ≥ 90% back to thread, 100% citations, ≤ 5% false positives) | L3 held-out report with Wilson intervals | L3 | 25 |

The full backend suite runs before each phase merges. A run well over ~150 s with l2 or queued failures is machine load, not a regression (known flake pattern).

## Gate 2

**Architecture**
- [x] Follows existing patterns: `cognition/*` deterministic-first modules, `context.build` assembly, `turns` observers, `add_notice`, `_t` tunables, pure-addition schema bumps, the `scripted` fixture.
- [x] Each layer only calls the one below: routes call `turns`, `cognition` or `session`, which call `storage` or `gateway`. No SQL in `app.py`.
- [x] Components are in the right directories (`cognition/`, `models/`, `app.py`, `frontend/src/app/...`, `packages/ui/src/types.ts`).

**Task breakdown**
- [x] All files to change are listed.
- [x] All new files are listed with locations.
- [x] Each task is small (≤ 3 files, one commit).
- [x] Dependencies are clear (sequential table).
- [x] Parallel and sequential work is marked.

**Testing**
- [x] Data layer: snapshot round trip, old-snapshot compatibility, `drift_checks` contract and migration, incognito no-write.
- [x] Logic: brief priority, extraction validation, each rule check, judge verdicts, the buffered loop, the main-chat notice.
- [x] API and integration: state routes, retry-focused, diagnostics, suite mechanics with the scripted model.
- [x] UI: ContextPanel, notice actions, Diagnostics tab.
- [x] Every spec edge case (1–8) maps to a test above.

**Open items carried to build**
- The overhead latency target is set from task 0b's baseline (the spec deferred it).
- Task 11's head path waits for the memory-head merge session's report and the user's merge decision.
- The lesson's backing conversation (deviation 2) must be confirmed in the `study-lesson-canvas` plan.
