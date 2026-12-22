# Feature Spec: study-drawing-pipeline

**Created**: 2026-10-19
**Status**: draft
**Author**: Kakanur Aniketh Pani (with Claude)
**Epic**: primnox-study-v1 (2 of 3; depends on `anti-drift-harness`, used by `study-lesson-canvas`)

---

## Problem

Primnox explains things in text. When asked for a diagram, the model writes a mermaid fence (`knowledge/flowchart.py` turns it into a graph). That works for boxes and arrows but can't show an algorithm *happening*. Letting a local model draw directly, through SVG, canvas code or images, produces drawings that look right but are wrong: a rotation that breaks key order, arrows to things that don't exist, a figure that disagrees with the textbook. Running model-written JavaScript in the desktop app is also unsafe.

Computer science and algorithms is the first subject (user decision, 2026-10-19, backed by the cross-checked research in this session). CS has exact, computable behaviour, so the drawing can be guaranteed correct if code computes it.

## Goal

A CS topic, optionally grounded in pages of the user's material, becomes a narrated, stroke-by-stroke drawing whose every computed state is correct, on a local model.

Measured on a fixed set of 20 CS topic prompts (trees, sorting, searching, stacks and queues, graph traversal) run on Gemma 4 26B-A4B on the RX 9060 XT:

- **Valid plans:** ≥ 18 of 20 lessons produce a plan that passes the validator within `drawing.repair_rounds` repairs (default 1). The rest fall back cleanly, with no error shown to the user.
- **Correct drawings:** 100% of engine-driven states match the engine's own trace. This holds by construction and is checked in tests.
- **Honest sources:** 100% of citations resolve to real text on the cited page. Uncited claims are labelled as general knowledge.
- **Deterministic:** the same plan and style always produce the same SVG.
- **Responsive:** the first beat draws within a target set against a baseline measured in the plan phase.

## User stories

- **As a student**, I ask "show me how AVL rotations work". Primnox draws the tree, inserts keys step by step, circles the node that goes out of balance and rotates it, with captions that explain each move as it's drawn.
- **As a student with my own textbook in Primnox**, the lesson cites my pages, and its definitions match my book's conventions.
- **As a student who prefers another look**, I switch from whiteboard to clean diagram and the same lesson redraws instantly, without waiting for the model again.
- **As a student who wants it simpler**, I switch from Detailed to Beginner. The narration changes, and the steps and states stay identical.

## Requirements

### Must have

1. **Lesson plan schema.** A versioned JSON schema (`study/plan_schema.py`). A plan has a title, a concept list and ordered beats. Each beat may:
   - `draw` objects (by library shape or engine object);
   - run an `engine` operation (for example `avl.insert(10)`);
   - `connect`, `highlight` or `move` existing objects;
   - `say` narration (≤ `drawing.max_words_per_beat`);
   - cite `sources` (asset id, page, quoted span);
   - carry an optional `predict` question (choices plus the engine-computed answer).

   Gemma output is constrained with Ollama's `format` JSON schema.
2. **Generation in two passes**, the same pattern as the deck builder: an outline call (title, concepts, beat list), then one short call per beat. Each call uses a small dedicated prompt plus the harness brief from `anti-drift-harness`, never the chat system prompt.
3. **Validator (deterministic, `study/validate.py`).** It checks:
   - schema;
   - every shape exists in the library;
   - every engine op is legal, by a dry run on the engine;
   - references point only to drawn objects;
   - citations resolve, by text match within the cited page through the assets index;
   - narration length fits the beat;
   - every predict answer equals the engine's result;
   - the level glossary.

   Failures come back as exact repair messages ("beat 4: `avl.rotate_left(30)` is illegal: 30 has balance +2; did you mean `rotate_right`?"). After `drawing.repair_rounds`, it falls back (requirement 9).
4. **CS engines, V1** (`study/engines/`). Each is pure and deterministic, and outputs a step trace (state, changed parts, a human-readable event):
   - binary search tree and AVL (insert, delete, rotations, balance factors);
   - sorting: insertion, merge and quick sort, with comparisons and swaps;
   - binary search;
   - stack and queue;
   - graph BFS and DFS (visited set, frontier).

   Each engine is property-tested, for example AVL invariants after every operation and sort output equal to `sorted()`.
5. **Shape library, V1** (`study/shapes/`). Versioned. Adding a shape never needs a model change.
   - **CS primitives:** tree node, edge, array cell, index pointer, stack frame, queue slot, graph node, code block.
   - **Generic:** box, arrow, label, callout, highlight ring, source card.

   Each shape declares its anchors, its default size and what it can connect to.
6. **Layout (deterministic).**
   - Trees: in-order x, depth y. Arrays: linear. Graphs: layered, with a fixed seed. Free objects: a placement grid that avoids collisions.
   - Positions stay stable between beats, so objects glide to new places instead of jumping.
   - Nothing overlaps (tested).
7. **Renderer (React and SVG, `packages/ui`).**
   - **Two styles:** whiteboard (hand-drawn strokes, seeded jitter so it stays deterministic) and clean diagram.
   - **Stroke by stroke:** each beat's new strokes draw within its duration, and captions show in sync.
   - **Reduced motion:** `prefers-reduced-motion` shows each beat complete.
   - **Provenance:** every drawn object carries a provenance tag (`engine`, `library`, `source`), which the canvas can show ("Computed by the AVL engine").
8. **Timing.**
   - Beat duration comes from caption length, at `drawing.words_per_minute`.
   - When a local voice is installed (nice-to-have), its word timestamps replace the estimate. Nothing else changes.
9. **Fallback.** A plan that still fails validation degrades to a simpler lesson: the valid beats, then the rest as text steps with a static diagram (through the existing flowchart and graph engine where it applies). The user never sees an error or a half-drawn beat.
10. **Style and depth reuse the plan.**
    - A style switch is a pure re-render.
    - A depth switch (Beginner or Detailed in V1) regenerates only the `say` text, through the harness. Engine ops and objects stay identical.
11. **Local stats.** Plan validity, repair rounds and fallbacks are logged for the test suite and Diagnostics.
12. **Tunables.** All limits live in `settings/tunables.py`: words per beat, words per minute, repair rounds, maximum objects, maximum array length shown.

### Nice to have

- **Local voice narration:** Kokoro-82M (Apache-2.0, CPU-friendly) with word timestamps. Maths symbols are rewritten to spoken form first.
- A comic style.
- **Simulate:** built without a physics engine: the lesson's own engines run on the learner's inputs, and twelve closed-form or stepped models in `frontend/src/app/views/study/models/`. The first idea was physics templates on a permissive engine (Matter.js or Rapier, MIT and Apache-2.0). Not PhET, which went non-commercial in March 2026.

### Out of scope

- Model-written SVG, canvas code or JavaScript, ever.
- Image generation and video export.
- Engines for non-CS subjects.
- 3D.
- Running learner-written code (that's a later Lab spec).

## Data model

The plan and render state live on the lesson (`study-lesson-canvas` owns `study_lessons`). This spec adds only a stats table in `primnox.db`:

`study_plan_runs`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | `new_id` |
| lesson_id | TEXT | |
| schema_version | INTEGER | |
| model | TEXT | |
| beats | INTEGER | |
| repair_rounds | INTEGER | |
| fell_back | INTEGER | 0 or 1 |
| failures_json | TEXT | validator messages |
| duration_ms | INTEGER | |
| created_at, updated_at, deleted_at | INTEGER | same type and unit as `storage/schema.sql` |

## API changes

The pipeline is internal: `study-lesson-canvas` calls it, and it streams beats over the existing socket. Event shapes (snake_case):

```json
{"type": "lesson.beat", "lesson_id": "ls_7c1", "index": 3,
 "beat": {"engine": "avl.insert(10)", "draw": [{"id": "n10", "shape": "tree_node", "label": "10"}],
          "highlight": ["n30"], "say": "30 is out of balance. Its left side is two levels taller.",
          "sources": [{"asset_id": "as_41", "page": 312, "span": [880, 965]}],
          "provenance": {"n30": "engine", "n10": "engine"}},
 "state": {"tree": {"v": 20, "l": {"v": 10}, "r": {"v": 30}}}}
```

Other events: `lesson.plan_ready`, `lesson.fallback` (carries the reason) and `lesson.error`, which is only for unexpected crashes and is shown as a retry.

## UI changes

The renderer components (`StudyStage`, `Stroke`, `ShapeRenderer`) go in `packages/ui`. They're used by the lesson canvas. The reference is the design board's "How it draws" and "Lesson canvas" artboards. There are no standalone screens.

## Edge cases

1. **Broken JSON from the model.** Repair what can be read, then retry that beat once. After that it falls back, and one bad beat never fails the lesson.
2. **Illegal engine op** (inserting a duplicate key, rotating the wrong way). The validator names the legal alternative, and repair gets one round.
3. **A citation that isn't on the page.** It's dropped and the claim is relabelled general, or the beat is repaired. A fake page is never shown.
4. **Narration names something not drawn.** Repair. If that fails, the reference is removed from the caption.
5. **A topic with no engine** (for example "what is a hash function"). The lesson uses library shapes and the flowchart engine only. Validation still applies, and there are simply no engine ops.
6. **Too much to draw** (an array of 1,000 items, a graph of 200 nodes). It shows a windowed view with an ellipsis, capped by tunables, and the narration says so.
7. **Gemma busy or slow.** Generation streams beat by beat, so a lesson can start before it's complete. The deck builder's "local model busy" flow applies.
8. **Stopping mid-generation.** Finished beats stay playable, and the lesson is marked partial and can be resumed.

## Testing criteria

**Happy path**
- "AVL rotations" produces a plan that validates. Every engine state matches `AvlEngine` trace, and it renders in both styles.
- A style switch produces identical object positions and new strokes only.
- A depth switch keeps engine ops identical and changes only `say` text.

**Edge cases**
- Crafted bad plans each produce the expected validator message: unknown shape, illegal op, a fake citation, an undrawn reference, an over-long caption and a wrong predict answer.
- A forced repair failure falls back, with no error event.
- A 1,000-item array renders windowed.

**Suite**
- L0: plan schema contracts.
- L1: engine property tests, validator units, layout with no overlaps, and render determinism (same plan → same SVG snapshot).
- L2: pipeline against a scripted model (repair, fallback, streaming).
- L3: the 20-topic suite on Gemma 4 26B-A4B, reporting validity, repairs, fallbacks and first-beat latency.

## Dependencies

- `anti-drift-harness`: briefs for every call, and the narration and citation checks.
- Gemma 4 26B-A4B via Ollama's native `/api/chat` with `format` JSON schema. The Q4 build is about 18 GB against 16 GB of VRAM, so expect partial CPU offload. Real speed is measured in the plan phase.
- `assets/service.py` (page text, `search_conversation`) for citation resolution.
- `knowledge/flowchart.py` and the graph viewer for the static-diagram fallback.
- Fluent v9 theme (`packages/ui/src/lib/fluent-theme.ts`) for colours in both render styles.
