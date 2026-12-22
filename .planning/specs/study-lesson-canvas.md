# Feature Spec: study-lesson-canvas

**Created**: 2026-10-19
**Status**: draft
**Author**: Kakanur Aniketh Pani (with Claude)
**Epic**: primnox-study-v1 (3 of 3; depends on `anti-drift-harness` and `study-drawing-pipeline`)

---

## Problem

Learning a CS concept in Primnox today means reading a chat reply. Chat is linear and disposable:
- You can't point at part of an explanation and ask about it.
- A side question buries the main thread.
- Nothing checks whether you actually understood.
- Closing the chat loses the place you were at.

The research in this session found that passive explanations, and AI that hands out answers, don't produce learning. Prediction and active interaction do. Unguarded AI help cut exam scores by 17% in Bastani et al. (PNAS 2025).

## Goal

A student can learn one CS concept on a spatial canvas:
- the concept is drawn and narrated step by step (`study-drawing-pipeline`);
- the student can stop at any point, select anything and ask about it, staying on topic (`anti-drift-harness`);
- they predict before each key reveal;
- they can come back later to exactly where they left off.

Success, measured on the same 20 CS topics as the pipeline, on Gemma 4 26B-A4B (RX 9060 XT), plus the real-app ("Iron Man") test:

- **Lessons start reliably:** 20 of 20 topics open a lesson. Some may be fallback lessons, but none shows an error.
- **In-context answers stay on target:** questions asked about a selected object meet the harness targets (≥ 95% on focus, ≥ 95% answered).
- **Interaction is built in:** every lesson with an engine has at least one predict check per key decision. Each answer is stored as evidence in the learner memory.
- **Nothing is lost:** closing and reopening Primnox restores the same step, objects, positions, branches and notes, every time (L3 test).
- **The canvas stays smooth:** 60 fps pan and zoom with 50 objects on the dev PC. Load time is measured against a baseline in the plan phase.

## User stories

- **As a CS student**, I type "AVL rotations" or select pages 308–315 of my textbook, and a lesson opens on a canvas. The tree draws as the captions explain it.
- **As a student who's lost at step 4**, I click node 30, ask "why +2?", and get an answer attached to that node. Then I tap "Back to step 4".
- **As a student**, before the tree rotates I'm asked which rotation fixes it. My answer counts toward what Primnox knows I understand.
- **As a student with my own notes**, I drop a sticky note on the canvas and connect it to the tree. It's still there tomorrow.
- **As a student who learns better from code**, I switch the lesson to Code and see the rotation as Python, step-aligned with the drawing.

## Requirements

### Must have

1. **A Study entry in the rail.** A new `study` rail view. It opens a Study page listing lessons (recent first, with progress) and a **New lesson** action.
2. **Starting a lesson.**
   - **From a topic:** a typed CS topic, optionally scoped to a course name.
   - **From material:** pages of a document already in Primnox's Library (PDF, DOCX or PPTX through the existing asset extraction).
   - The pipeline grounds the lesson in those pages, and the source cards on the canvas show the real page text.
3. **Canvas objects:**
   - an engine object (tree, array, graph, stack or queue, driven by the plan's engine ops);
   - source cards (quoted page text, with an "Open page" link to the asset preview);
   - concept cards (builds on, leads to, from the plan's concept list);
   - prediction cards and branch cards;
   - the user's sticky notes;
   - connectors.
4. **Canvas interactions.** Pan, zoom, select, move, multi-select, connect, add a note, delete your own objects. Also a minimap, zoom controls, undo and redo, and keyboard shortcuts with full keyboard navigation between objects. Engine objects and source cards can be moved but not edited.
5. **Step controls.**
   - Previous, play or pause, next, and a step scrubber.
   - Play advances beats at their timing, and pauses automatically at a prediction.
   - **Try your own value:** inserting a key the learner types into the engine object, for engines that support it (BST/AVL insert, binary search target). The new steps come straight from the engine, with captions from the harness.
6. **Ask in context.**
   - An ask bar always shows what's selected (chips you can remove).
   - Questions go through the harness with focus = selected objects and step.
   - The answer appears as a branch card connected to the object, with its citations.
   - Tangents the harness flags become collapsed branch cards. After a branch, the bar offers "Back to step N".
7. **Prediction checks.**
   - At engine decision points, the plan's `predict` question shows before the reveal. Next stays locked until the learner answers or chooses Skip.
   - The answer is checked against the engine result, not by the model.
   - The attempt is stored, and an evidence entry is written to the learner memory (merged memory head). Only predictions and graded answers count toward mastery, never watching.
8. **Formats, V1:**
   - **Visual** (default).
   - **Text:** the same plan as prose with the static figures.
   - **Code:** Python for the engine's operation, line-aligned with the current step, read-only.

   Story and Simulate were out of scope for V1. Both exist now: `study/story.py`, `study/simulate.py` and `frontend/src/app/views/study/models/`.
9. **Depth and style switches.** Beginner or Detailed, and whiteboard or clean diagram, through the pipeline's reuse rules. The learner's own notes and object positions are kept.
10. **Persistence.**
    - Lessons, plans, canvas objects (positions included), branches, notes, current step and attempts are saved in `primnox.db`.
    - Autosave happens after every change, debounced.
    - Reopening restores everything. A lesson that was still generating resumes.
11. **Lesson side panel.** Lesson path (steps, done or current), "Keeping in mind" (from the harness) and the lesson's sources.
12. **Primnox's Fluent v9 look.**
    - Fluent components and the Primnox theme (`fluent-theme.ts`).
    - The design board's "Lesson canvas" artboard is the reference.
    - Reduced motion, 4.5:1 text contrast, and targets of at least 44 px for touch.
13. **Tunables.** Autosave delay, maximum objects, the minimum time a prediction must stay up, and canvas limits.

### Nice to have

- Local voice narration (from the pipeline's nice-to-have), with play, pause and speed.
- Linking lessons into a course map (later spec).
- Exporting a lesson as a Markdown study note with its figures as SVG.

### Out of scope

- Importing a whole semester and building the course graph (next epic item).
- Course atlas, practice and exams, flashcards and spaced repetition, the code lab that runs code.
- Subjects other than CS.
- Primnox Web.
- Collaboration.
- Story and Simulate formats (added since).

## Data model

Stored in `primnox.db` (SQLite, `storage/db`, `ids.new_id`). The generic Postgres/Exposed rules don't apply to this Python backend. Every table has id, created and updated timestamps, and soft delete.

`study_lessons`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | |
| title | TEXT | |
| topic | TEXT | as typed |
| source_asset_id | TEXT | nullable |
| source_pages | TEXT | for example `308-315`, nullable |
| depth | TEXT | `beginner`, `detailed` |
| style | TEXT | `whiteboard`, `clean` |
| format | TEXT | `visual`, `text`, `code` |
| status | TEXT | `generating`, `ready`, `partial`, `fallback` |
| current_step | INTEGER | |
| plan_json | TEXT | validated plan (pipeline schema) |
| created_at, updated_at, deleted_at | INTEGER | same type and unit as `storage/schema.sql` |

`study_canvas_objects`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | |
| lesson_id | TEXT | |
| kind | TEXT | `engine`, `source`, `concept`, `predict`, `branch`, `note`, `connector` |
| ref | TEXT | plan object id or branch id |
| x, y, w, h | REAL | canvas units |
| data_json | TEXT | note text, branch Q and A, connector ends |
| created_by | TEXT | `plan` or `user` |
| created_at, updated_at, deleted_at | INTEGER | same type and unit as `storage/schema.sql` |

`study_attempts`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | |
| lesson_id | TEXT | |
| step | INTEGER | |
| concept | TEXT | |
| question | TEXT | |
| choice | TEXT | |
| correct | INTEGER | from the engine result |
| memory_entry_id | TEXT | evidence written to the learner memory |
| created_at, updated_at, deleted_at | INTEGER | same type and unit as `storage/schema.sql` |

Indexes: `study_canvas_objects(lesson_id)` and `study_attempts(lesson_id)`, both where `deleted_at IS NULL`.

## API changes

These follow `app.py`'s REST style (FastAPI, path parameters, snake_case JSON).

- `POST /lessons` creates a lesson. Body:
  ```json
  {"topic": "AVL rotations", "source_asset_id": "as_41", "source_pages": "308-315", "depth": "beginner", "style": "whiteboard"}
  ```
  Returns `{"lesson_id": "ls_7c1", "status": "generating"}`, and beats stream as `lesson.beat` socket events.
- `GET /lessons` lists lessons (title, status, progress, updated_at).
- `GET /lessons/{lesson_id}` returns the full lesson (plan, objects, attempts, current step).
- `POST /lessons/{lesson_id}/step` sets the current step. Body: `{"step": 4}`.
- `POST /lessons/{lesson_id}/objects` upserts canvas objects, batched. Body: `{"objects": [{"id": "co_1", "kind": "note", "x": 1206, "y": 92, "data": {"text": "Rotation changes who's on top"}}]}`.
- `DELETE /lessons/{lesson_id}/objects/{object_id}` soft-deletes one of the user's own objects.
- `POST /lessons/{lesson_id}/ask` asks in context. Body: `{"question": "why +2?", "selected": ["n30"], "step": 4}`. The answer streams as `lesson.branch`.
- `POST /lessons/{lesson_id}/predict` records an answer. Body: `{"step": 4, "choice": 0}`. Returns `{"correct": true, "explanation": "...", "memory_entry_id": "me_3a"}`.
- `POST /lessons/{lesson_id}/insert` tries the learner's own value. Body: `{"value": 25}`. New beats stream.
- `POST /lessons/{lesson_id}/settings` changes depth, style or format. Body: `{"depth": "detailed"}`.
- `DELETE /lessons/{lesson_id}` soft-deletes a lesson.

## Frontend changes

**Files**
- `packages/ui`:
  - add `study` to `RailView` and the rail item in `FluentRail`;
  - new components `StudyCanvas`, `CanvasObject`, `AskBar`, `PredictCard`, `BranchCard`, `LessonPath`, `Minimap`;
  - renderer components from the pipeline spec.
- `frontend/src/app/views/StudyView.tsx` (new): the lesson list and the canvas.
- `frontend/src/app/data/useLesson.ts` (new): fetches the lesson, folds `lesson.*` socket events, and handles debounced autosave.
- `frontend/src/app/App.tsx`: route the `study` rail view to `StudyView`.
- API client: new lesson methods. Requests are converted to snake_case and responses to camelCase, following the existing client's pattern.

**TypeScript types (new)**
```ts
type LessonStatus = 'generating' | 'ready' | 'partial' | 'fallback'
interface Lesson { id: string; title: string; topic: string; status: LessonStatus; currentStep: number;
  depth: 'beginner' | 'detailed'; style: 'whiteboard' | 'clean'; format: 'visual' | 'text' | 'code';
  plan: LessonPlan; objects: CanvasObject[]; attempts: Attempt[] }
interface CanvasObject { id: string; kind: 'engine' | 'source' | 'concept' | 'predict' | 'branch' | 'note' | 'connector';
  ref?: string; x: number; y: number; w: number; h: number; data: Record<string, unknown>; createdBy: 'plan' | 'user' }
```

**Behaviour**
- **Selection:** clicking an object adds it to the ask bar. Esc clears the selection.
- **Asking:** Enter sends, and a branch card appears next to the selected object.
- **Predicting:** Next is disabled until a choice is made or Skip is pressed. The result shows inline.
- **Saving:** moves and notes autosave after a debounce. A failed save keeps the local state and retries, with a quiet status in the title bar.
- **Empty and loading states:** the lesson list has a designed empty state ("Start with a topic or a few pages"). While generating, finished beats are playable and a "drawing step N…" indicator shows.
- **Errors:** the backend error message is shown (`response.data.error.message`), never Axios's generic text.

## Edge cases

1. **A topic outside CS, or too vague.** Primnox makes a text-and-diagram lesson with no engine and says V1 animates only CS topics. It never refuses silently.
2. **Selected pages with no extractable text** (scanned). Primnox says so and offers the topic-only lesson. Image text recognition is a later spec.
3. **The app closes mid-generation.** It reopens as `partial`, the finished beats play, and **Resume** continues generating.
4. **Moved objects, then a depth or style switch.** User positions and notes are kept, and only narration and strokes change.
5. **A very long lesson or many branches.** Branch cards collapse beyond a tunable, and the minimap and zoom-to-fit keep it navigable.
6. **The learner skips every prediction.** That's allowed. No mastery evidence is written, and the lesson says the concept is still unchecked.
7. **Gemma busy.** The "local model busy" flow applies. Playback of beats already generated keeps working.
8. **A narrow window.** The side panel collapses to a drawer and the ask bar stays docked, with no horizontal page scroll.
9. **Incognito mode.** Lessons aren't available in incognito in V1 (they need persistence), and the Study page says so.

## Testing criteria

**Happy path**
- Creating "AVL rotations" streams beats. The tree draws, the prediction at the first rotation locks Next, and a correct answer writes one attempt and one memory entry.
- Selecting node 30 and asking "why +2?" creates a branch card attached to n30 with a citation. "Back to step 4" returns to step 4.
- Adding a note and moving the tree, then reopening the app, restores the same positions and the note.

**Edge cases**
- A non-CS topic gives a no-engine lesson with a notice.
- A scanned PDF page range gives the message and the topic-only offer.
- Killing the backend mid-generation then reopening shows `partial` with **Resume**.
- A depth switch keeps the learner's note positions.
- 50 objects pan at 60 fps (performance test).

**Suite**
- L1: lesson state reducer, autosave debounce, prediction locking.
- L2: lesson API with a scripted model (create, ask, predict, insert, reopen).
- L3: the 20-topic lesson suite on real Gemma.
- Vitest: canvas selection, keyboard navigation, AskBar chips, PredictCard.
- Real-app check in the Primnox desktop build, using the browser-pane traps already recorded.

## Dependencies

- `anti-drift-harness`: ask-in-context, branches, "Keeping in mind", back to the thread.
- `study-drawing-pipeline`: plans, engines, layout and rendering.
- **`exp/memory-head` merged, with Gemma as judge**, for learner-memory evidence (user decision). It's a separate task with a database backup first.
- Assets and Library (`assets/service.py`) for source pages and previews.
- Fluent v9 shell (`FluentRail`, `App.tsx`) and `fluent-theme.ts`.
- Design reference: the Primnox Study Board, claude.ai/artifact/PJyMJf66MQhfhdwDF5XPGP (Lesson canvas, How it draws, How it stays on track).
