# Plan: study-drawing-pipeline

**Spec**: .planning/specs/study-drawing-pipeline.md
**Epic**: primnox-study-v1 (2 of 3)
**Created**: 2026-10-20
**Status**: draft. Building, with the user's go-ahead on 2026-10-20.

---

## Summary

The pipeline turns a CS topic into a narrated drawing whose computed states are always correct. Gemma writes a **plan** (beats: draw, engine op, highlight, say, sources, predict). Deterministic code checks it, lays it out and renders it. The model never writes drawing code.

**Built on main, not on the harness branch.** The harness is paused at its task 4. Two harness pieces the spec references are handled like this:
- **Brief:** generation calls take an optional `brief: str` argument. Until the harness's `build_brief` lands, callers pass a short brief built from the topic and level. When it lands, it plugs in with no change here.
- **`models/oneshot.complete_json`:** built **here** (harness plan task 7 is the same helper). When the branches merge, the harness reuses this one and its task 7 is dropped.

**Schema:** `study_plan_runs` is a pure table addition, v12 on this branch. The harness's `drift_checks` is also v12, so whichever branch merges second becomes v13 (a one-line bump, no migration function).

## Stack mapping

- **Backend:** a new package, `backend/primnox2/study/`.
  - Pure engines and the validator have no I/O.
  - Generation goes through `models/oneshot`.
  - Stats are written through `storage/db`.
- **Frontend renderer:** `packages/ui/src/study/`, previewed through the existing prototype gallery (`frontend/proto.html`) with a recorded plan fixture. The real screen comes with `study-lesson-canvas`.

## Components

| Component | Type | Purpose |
|---|---|---|
| Engine protocol and registry | Logic (pure) | `get(name)`. Each engine has `initial()`, `apply(state, op, args) -> Step` and `dry_run(ops)`, with JSON-safe snapshots (R4) |
| `avl` | Engine | BST and AVL: insert, delete, rotations, balance factors, step events |
| `sorting` | Engine | Insertion, merge and quick sort, with comparison and swap trace |
| `search` | Engine | Binary search: lo, mid and hi trace |
| `linear` | Engine | Stack and queue |
| `graph` | Engine | BFS and DFS: visited set, frontier, order |
| `plan_schema` | Logic | Versioned JSON schema and dataclass parse of a lesson plan (R1) |
| `shapes` | Logic | Versioned shape library: names, anchors, default sizes, what connects to what (R5) |
| `validate` | Logic (pure) | Every rule in R3, with exact repair messages |
| `layout` | Logic (pure) | Tree, array, graph and free layout. Stable across beats, no overlap (R6) |
| `oneshot.complete_json` | Model access | Schema-constrained JSON call via Ollama's native `/api/chat` (with `format`), repairs once |
| `generate` | Logic | Outline call, then one call per beat, each validated and repaired (R2, R3) |
| `fallback` | Logic | Valid beats, then text steps with a static diagram (R9) |
| `timing` | Logic (pure) | Beat durations from caption length (R8) |
| `service.build_plan()` | Orchestration | Generate → validate → repair → fallback → stats. Emits `lesson.plan_ready`, `lesson.beat`, `lesson.fallback` (API section of the spec) |
| `study_plan_runs` | Storage | Plan validity stats (R11) |
| `StudyStage` and shape renderers | UI | SVG renderer, whiteboard and clean styles, stroke-by-stroke drawing, captions, reduced motion (R7) |
| Prototype gallery entry | UI | Plays a recorded plan, so the renderer can be seen before the canvas exists |
| Topic suite | Script | 20 CS topics on real Gemma: validity, repairs, fallbacks, first-beat time |

## New files

| File | Location |
|---|---|
| `__init__.py`, `engines/{__init__,avl,sorting,search,linear,graph}.py` | `backend/primnox2/study/` |
| `plan_schema.py`, `shapes.py`, `validate.py`, `layout.py`, `timing.py`, `generate.py`, `fallback.py`, `service.py`, `prompts.py` | `backend/primnox2/study/` |
| `oneshot.py` | `backend/primnox2/models/` |
| `test_study_engines.py`, `test_study_validate.py`, `test_study_layout.py`, `test_study_generate.py`, `test_oneshot.py` | `backend/tests/` |
| `StudyStage.tsx`, `shapes.tsx`, `strokes.ts`, `types.ts`, `index.ts` | `packages/ui/src/study/` |
| `StudyStage.test.tsx` | `packages/ui/tests/` |
| `study-pipeline/` (preview and plan fixture) | `frontend/src/components/proto/` |
| `run.py`, `topics.json` | `scripts/study_suite/` |

## Files to change

| File | Change | Why |
|---|---|---|
| `backend/primnox2/settings/tunables.py` | `drawing.*`: `max_words_per_beat`, `words_per_minute`, `repair_rounds`, `slide_retries`, `max_objects`, `max_array_shown`, `call_timeout_s` | R12 |
| `backend/primnox2/storage/schema.sql`, `storage/db.py` | `study_plan_runs` table, v12 | R11 |
| `packages/ui/src/index.ts` | Export the study components | Renderer reuse |
| `frontend/src/proto-gallery.tsx` | Register the preview | Seeing it before the canvas exists |

## Tasks

Each task is one commit group, touches at most 3 files, and traces to a spec requirement.

### Phase 1: Engines (R4)
| # | Task | Files | Test |
|---|---|---|---|
| 1 | Engine protocol, `Step` and registry. Errors are values (`EngineError` with a message naming the legal alternative), never exceptions to the caller | `study/__init__.py`, `study/engines/__init__.py`, `tests/test_study_engines.py` | Unknown engine or op gives a clean error |
| 2 | `avl` engine. Property tests: after every op the BST order holds, \|balance\| ≤ 1 and the height matches. Rotation steps are traced (LL, RR, LR, RL). Duplicate insert is an error naming the existing key | `study/engines/avl.py`, `tests/test_study_engines.py` | Random sequences of 200 ops |
| 3 | `sorting` (insertion, merge, quick) and `search` (binary). Property tests: output equals `sorted()` and the trace counts match. Binary search finds or reports missing correctly | `study/engines/sorting.py`, `study/engines/search.py`, `tests/test_study_engines.py` | Random arrays, edge cases (empty, duplicates) |
| 4 | `linear` (stack, queue) and `graph` (BFS, DFS). Properties: pop order, BFS levels non-decreasing, DFS visits each node once | `study/engines/linear.py`, `study/engines/graph.py`, `tests/test_study_engines.py` | Random graphs, disconnected graphs |

### Phase 2: Schema, shapes, validator (R1, R3, R5)
| # | Task | Files | Test |
|---|---|---|---|
| 5 | `plan_schema`: the JSON schema (used as the Ollama `format`) plus `parse(data) -> Plan`, versioned `SCHEMA_VERSION = 1` | `study/plan_schema.py`, `tests/test_study_validate.py` | Valid and invalid fixtures |
| 6 | `shapes` library, V1: the CS primitives and generic shapes, with anchors and sizes. Engine objects map to shapes | `study/shapes.py`, `tests/test_study_validate.py` | Every engine object type has a shape |
| 7 | `validate(plan, *, page_text) -> list[Finding]`. Rules:<br>• schema<br>• known shapes<br>• engine ops legal (dry run)<br>• references only to drawn objects<br>• citations resolve (text present on the page)<br>• narration length<br>• predict answer equals the engine result<br>• level glossary<br>Each finding has a repair message | `study/validate.py`, `tests/test_study_validate.py` | One crafted bad plan per rule, each with its expected message |

### Phase 3: Layout and timing (R6, R8)
| # | Task | Files | Test |
|---|---|---|---|
| 8 | `layout`:<br>• trees: in-order x, depth y<br>• arrays: linear, windowed past `max_array_shown`<br>• graphs: layered, fixed seed<br>• free objects: collision-avoiding grid<br>Positions stay stable across beats | `study/layout.py`, `tests/test_study_layout.py` | No overlaps. Same input gives the same output. Stable ids keep their place unless the structure moves them |
| 9 | `timing`: beat duration from words at `words_per_minute`, with minimum and maximum. Accepts external word timings (future voice) | `study/timing.py`, `tests/test_study_layout.py` | Durations scale with words. Supplied timings override |

### Phase 4: Model access, generation, fallback, stats (R2, R9, R11, R12)
| # | Task | Files | Test |
|---|---|---|---|
| 10 | `drawing.*` tunables, and the `study_plan_runs` table at v12 | `settings/tunables.py`, `storage/schema.sql`, `storage/db.py` | Tunable defaults resolve. Migration from v11 |
| 11 | `oneshot.complete_json(messages, schema, *, model, max_tokens, timeout)`:<br>• uses Ollama's native `/api/chat` with `format`, `think: false` and the num_ctx from `models.ollama_context`<br>• strips fences<br>• repairs once by asking for valid JSON | `models/oneshot.py`, `tests/test_oneshot.py` | Stubbed HTTP: valid, fenced, malformed then repaired, malformed twice gives an error value |
| 12 | `prompts` and `generate`:<br>• the outline prompt returns title, concepts, beat skeleton and engine choice<br>• the per-beat prompt fills one beat with a brief<br>• each beat is validated and repaired with the exact findings, up to `drawing.repair_rounds`<br>• beats stream through an `on_beat` callback | `study/prompts.py`, `study/generate.py`, `tests/test_study_generate.py` | Scripted model: a valid plan, then one repair, then a beat that fails twice gets dropped |
| 13 | `fallback` and `service.build_plan()`:<br>• orchestration and bus events<br>• stats row per run<br>• a topic without an engine uses library shapes only<br>• stopping keeps finished beats (partial) | `study/fallback.py`, `study/service.py`, `tests/test_study_generate.py` | No error event on fallback. Stats are written. A no-engine topic plans |

### Phase 5: Renderer (R7, R10)
| # | Task | Files | Test |
|---|---|---|---|
| 14 | Study types and `strokes`. Whiteboard jitter uses a seeded RNG (deterministic). Path drawing goes stroke by stroke through stroke-dashoffset | `packages/ui/src/study/types.ts`, `packages/ui/src/study/strokes.ts`, `packages/ui/tests/StudyStage.test.tsx` | The same seed gives the same path |
| 15 | `StudyStage` and shape renderers:<br>• plays beats with timing and captions<br>• previous, play and next<br>• engine objects glide between positions<br>• provenance chip ("Computed by the AVL engine")<br>• whiteboard and clean styles<br>• `prefers-reduced-motion` shows each beat complete | `packages/ui/src/study/StudyStage.tsx`, `packages/ui/src/study/shapes.tsx`, `packages/ui/src/index.ts` | Vitest: renders beats, a style switch keeps positions, reduced motion shows final strokes, same plan gives the same SVG |
| 16 | Prototype gallery preview with a recorded AVL plan fixture (generated by the real engines, not hand-made) | `frontend/src/components/proto/study-pipeline/*`, `frontend/src/proto-gallery.tsx` | `tsc` and the vite build pass. Checked in the browser pane |

### Phase 6: Suite and review
| # | Task | Files | Test |
|---|---|---|---|
| 17 | Topic suite: 20 CS topics. Runs `build_plan` on real Gemma (on demand) and reports validity, repairs, fallbacks and first-beat time as Markdown | `scripts/study_suite/run.py`, `scripts/study_suite/topics.json` | A dry run with the scripted model gives a well-formed report |

## Parallel and sequential

| Parallel group | Tasks | Why |
|---|---|---|
| A | 2, 3, 4 (after 1) | Separate engine files |
| B | 5, 6, 8, 9, 10, 11 | Independent modules |
| C | 14 (any time) | Frontend only |

| Sequential | Depends on | Why |
|---|---|---|
| 7 | 1–6 | The validator dry-runs engines against the schema and shapes |
| 12 | 7, 11 | Generation validates with `complete_json` output |
| 13 | 12, 10 | Orchestration, stats table |
| 15 | 14, 8 | Renderer needs strokes and layout output shape |
| 16 | 15, 2 | Fixture comes from the real AVL engine |
| 17 | 13 | Needs the whole backend path |

## Testing plan (spec mapping)

| Spec criterion | Test | Task |
|---|---|---|
| Every AVL state matches the engine trace | Property tests plus fixture replay | 2, 16 |
| Plan validates and renders in both styles | `test_study_generate`, `StudyStage.test` | 12, 15 |
| A style switch gives identical positions and new strokes only | `StudyStage.test::style_switch_keeps_positions` | 15 |
| A depth switch keeps engine ops identical | `test_study_generate::depth_switch_keeps_ops` | 12 |
| Crafted bad plans give the expected messages (unknown shape, illegal op, fake citation, undrawn reference, long caption, wrong predict answer) | `test_study_validate` | 7 |
| Forced repair failure falls back with no error event | `test_study_generate::fallback_no_error` | 13 |
| A 1,000-item array renders windowed | `test_study_layout::windowed_array` | 8 |
| Same plan gives the same SVG | `StudyStage.test::deterministic` | 15 |
| Broken JSON: repaired or retried | `test_oneshot` | 11 |
| Stopping mid-generation keeps finished beats | `test_study_generate::partial` | 13 |
| 20-topic validity ≥ 18/20 and citations 100% | Topic suite report (real Gemma) | 17 |

## Gate 2

- [x] Follows existing patterns: pure modules with tests, tunables registry, pure-addition schema bump, bus events, `packages/ui` components, proto gallery.
- [x] Layers: service → generate, validate and engines → storage and oneshot. No I/O in engines, validator or layout.
- [x] All new and changed files are listed, with tasks of 3 files or fewer.
- [x] Dependencies and parallel work are marked.
- [x] Data layer (stats table and migration), logic (engines, validator, layout, generation), integration (`build_plan` with the scripted model) and UI (renderer) tests are planned. Spec edge cases 1–8 are mapped above or in the task tests.
