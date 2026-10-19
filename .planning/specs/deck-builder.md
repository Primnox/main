# Feature Spec: deck-builder

**Created**: 2026-09-23
**Status**: draft
**Author**: Kakanur Aniketh Pani (with Claude)
**Epic**: none

---

## Problem

Asking Primnox for a slide deck fails on small local models, and when it works the result is uneven.

- **It fails.** Today the model has to *write Python* (`primnox_docs.Deck` through `run_python`, per the `themed-documents` skill). The user's only real deck request, "make me a 3-slide PPTX deck…", ended *"Stopped: too many tool steps in one turn"* and needed a manual "try again". The repo's own notes put small-model success on the code path at 35–40% (`ppt_design/__init__.py`).
- **Nothing checks the result.** Overflow, overlap, colour drift and repeated layouts go unnoticed: `backend/tests/deck_audit.py` can measure all of them, but only in tests.
- **The wait is blind.** A deck takes many model calls, and the user watches a spinner with no sense of progress.

## Goal

A topic becomes a finished PPTX and a matching PDF **on the first try on a local 6–9B model**. The user watches the deck being built live, by an agent cursor that follows the real generation.

Success is measured on a fixed set of 10 topic prompts, run on `huihui_ai/qwen3.5-abliterated:9b` and on one 6B-class model:
- **Reliability (first priority):** ≥ 9 of 10 prompts give a complete deck with no retry from the user, on each model.
- **Quality:** ≥ 8 of 10 decks have zero *error*-level findings from the checker (warnings allowed).
- **Consistency:** every text box has identical coordinates in the PPTX and the PDF (both come from the same scene).
- **Responsiveness:** the first slide starts drawing within 15 s of sending on the 9B (RX 9060 XT). The baseline is measured in the plan phase, and this target is re-checked against it.

## User stories

- **As someone using Primnox on a local model**, I ask "make me a 10-slide deck on X". I watch a cursor lay out each slide as it's written, and I get a PPTX and a PDF that open cleanly, without asking twice.
- **As someone testing smaller models (about 6B)**, I get the same result, because the model only fills short, fixed-shape forms and never writes layout code.
- **As someone whose local model is busy with another question**, I'm told so straight away and offered a cloud model, instead of waiting in silence. Nothing goes to the cloud unless I say so.

## Requirements

### Must have

1. **A `build_deck` tool.** Arguments: `topic` (required), `slides` (default and maximum are tunables), `theme` (optional; accepts `doc_themes` names and aliases), `audience` (optional). A small model only has to make this one simple call. The `themed-documents` skill sends deck and slide requests here.
2. **Outline, then slide by slide** (decided, question 4):
   - One outline call returns slide titles, each with a layout from a fixed set.
   - Then one short call per slide fills in that layout's fields.
   - Each call uses a small dedicated prompt, **not** the chat system prompt or the ~4,800-token tool rules, so it stays far under Ollama's 4,096 default even without `fix/ollama-context`.
3. **Fixed layout set, about 11:** hero, section, bullets, two_column, compare, kpi, process, timeline, chart, quote, closing. Each has its own small form: the fields it needs and the limits on each.
4. **One scene, three outputs.** Layout engine: slide form + theme → *scene*, a list of positioned boxes in points on a 960×540 canvas, each with text or shape and style. The PPTX (python-pptx), the PDF (reportlab, fonts embedded) and the live preview (React) all draw that scene. No output does its own layout.
5. **Checks measured on the scene, in the running app** (the logic of `deck_audit.py`, moved into the app):
   - text overflow, measured with real font metrics (reportlab `stringWidth`) instead of `deck_audit`'s estimate;
   - overlapping boxes, too little contrast, too many bullets, font below the theme's minimum, and more than 3 slides in a row with the same layout.
6. **Fixing:** only failing slides go back to the model, with the exact finding ("the body text runs 38pt past its box; cut to 4 bullets of ≤ 12 words"). At most `decks.fix_rounds` rounds (default 1).
7. **Edge cases (decided, question 5):**
   - **Broken slide output:** repair what can be read, retry that slide at most `decks.slide_retries` times (default 2), then fall back to a title-and-bullets slide built from whatever the model produced. One bad slide never fails the deck.
   - **Still failing after a fix:** ship anyway and name the slides that still have problems, and what's wrong with each.
   - **Stop mid-build:** keep the finished slides and export them as a shorter PPTX and PDF automatically. The cursor stops, and nothing is left half-drawn.
   - **Too much content:** split onto a continuation slide rather than shrinking text below the theme minimum.
8. **Local model busy** (user request, 2026-09-23). A deck build keeps the local model busy for many calls in a row. If a new chat message arrives while every local model is already busy and no other local model is ready, then:
   - Primnox **says so at once**: *"Your local model is busy with another question (building your deck)."*
   - It offers **Wait**, or **Send this one to a cloud model**. Only cloud profiles that actually have a key are listed, and the send goes through the privacy scrubber like any cloud turn.
   - **Nothing ever goes to the cloud automatically.** The rule in `models/routing.py` that a local session never falls back to the cloud stays exactly as it is. The user's click is the consent.
9. **The live build, with an agent cursor:**
   - **Driven by real events.** Each finished slide's scene becomes a series of cursor actions: move to the box, drag it out, type the text, short pauses. The animation is the progress, so it can't finish early or keep going after an error.
   - **Feels human:** eased movement, slight overshoot, small random pauses.
   - **Never slows the build.** If slides arrive faster than they animate, the animation speeds up to catch up.
   - **Skip animation** jumps straight to the finished slides. With `prefers-reduced-motion`, there's no cursor and slides appear complete.
   - **Checks are visible too:** the cursor circles an overflowing box, then redraws the fixed slide.
   - **Looks like the Computer Use pointer:** same glyph shape, "Primnox" label and colour as `computer/pointer.py`'s `_render`, redrawn as SVG.
10. **Files:** the PPTX and PDF are stored as assets of the turn, so they appear as file cards and download through `GET /assets/{asset_id}/download`.
11. **Reopening works.** A reopened chat shows the finished deck without replaying the animation. If the build is still running, the finished slides appear at once and new ones animate.
12. **No hard-coded values.** Slide counts, retries, fix rounds and animation speeds are tunables in `settings/tunables.py` (the user asked for this earlier).

### Nice to have

- A screenshot check by a vision model when the active model is a cloud one.
- A theme picker on the deck card, re-rendering from the saved outline with no model calls.
- Speaker notes filled in by the slide calls.

### Out of scope (decided, question 3)

- **No document → deck and no revising an existing deck** ("change slide 3").
- **No standalone PDF reports.** In v1, "PDF" means the deck exported, one slide per page.
- **No images on slides** (no search, no generation). Layouts use shapes, icons or charts instead.
- **None of the 43 pasted datasets is downloaded, stored or trained on.** Only the ideas behind them feed the layout and checker rules.
- **No editing slides by hand in the app, and no transitions or animations inside the PPTX.**
- **No decks in incognito chats.** Incognito writes nothing to disk, and the deck record and files must be saved. v1 explains this instead of building.
- **The app-wide version of the busy-model notice** (any turn, not just during a deck build) gets its own small spec. v1 covers the deck build.
- **Removing the old code path.** `primnox_docs.Deck` through `run_python` stays for charts, reports and anything that asks for code. Only deck and slide requests move.

## Data model

The database is SQLite (`storage/db.py`), and the repo's conventions win over the Postgres/Kotlin rules in `.claude/rules/`: ids like `deck_<uuid7>`, INTEGER millisecond timestamps, and rows owned by a turn deleted with it.

```sql
CREATE TABLE decks (
    id              TEXT    PRIMARY KEY,                -- deck_<uuid7>
    turn_id         TEXT    NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    conversation_id TEXT    NOT NULL,
    topic           TEXT    NOT NULL,
    theme           TEXT    NOT NULL,
    status          TEXT    NOT NULL,                   -- outlining | building | checking | done | stopped | failed
    outline         TEXT,                               -- JSON: [{index, title, layout}]
    slides          TEXT,                               -- JSON: [{index, layout, fields, scene, findings, attempts}]
    problems        TEXT,                               -- JSON: findings still open at the end
    pptx_asset_id   TEXT    REFERENCES assets(id) ON DELETE SET NULL,
    pdf_asset_id    TEXT    REFERENCES assets(id) ON DELETE SET NULL,
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL
);
CREATE INDEX idx_decks_turn ON decks(turn_id);
```

- **Deletion:** deleting the turn deletes the deck (the same cascade `jobs` and `messages` use). There's no soft delete, matching every other turn-owned table.
- **New tunables:** `decks.default_slides` (8), `decks.max_slides` (20), `decks.slide_retries` (2), `decks.fix_rounds` (1), `decks.cursor_speed` (1.0), `decks.catchup_after` (2 slides queued).

## API changes

The repo's FastAPI convention (path parameters, as in `/assets/{asset_id}`) is followed. The Micronaut RPC rules don't apply to this Python backend.

**Tool (model-facing):**
```json
{"name": "build_deck", "arguments": {"topic": "renewable energy for a school board", "slides": 8, "theme": "light"}}
```
The tool returns once the deck finishes or stops:
```json
{"status": "success", "summary": "8 slides, 1 still has a problem",
 "deck_id": "deck_01a0…", "files": {"pptx": "asset_…", "pdf": "asset_…"},
 "problems": [{"slide": 5, "check": "overflow", "detail": "body runs 12pt past its box"}]}
```

**HTTP:** `GET /decks/{deck_id}` returns the `decks` row as JSON (outline, slides with scenes and findings, status, file asset ids), for reopening a chat.

**Live events** (through the existing event bus: stored, so they replay on reopen; `snake_case` payloads):

| Event | Payload |
|---|---|
| `deck.started` | `{deck_id, topic, theme, slides_planned}` |
| `deck.outline` | `{deck_id, outline: [{index, title, layout}]}` |
| `deck.slide` | `{deck_id, index, layout, scene: [{id, kind, x, y, w, h, text?, style}]}` |
| `deck.check` | `{deck_id, index, findings: [{check, severity, box_id, detail}]}` |
| `deck.done` | `{deck_id, status, pptx_asset_id, pdf_asset_id, problems}` |
| `model.busy` | `{turn_id, busy_with: {turn_id, label}, cloud_options: [{profile, model}]}` (requirement 8) |

**Busy-model choice:** `POST /turns/{turn_id}/route` with body `{"choice": "wait"}` or `{"choice": "cloud", "profile": "Aerolink"}`.

## UI changes (frontend)

**New files, in `frontend/src/app/deck/`:**
- **`timeline.ts`:** pure function, scene → cursor actions (`move`, `drag`, `type`, `pause`, `circle`), with easing, overshoot, jitter and catch-up speed. Unit-tested without React.
- **`AgentCursor.tsx`:** SVG pointer plus "Primnox" label, matching `computer/pointer.py`. `aria-hidden`.
- **`DeckStage.tsx`:** a 16:9 stage that scales the scene's 960×540 boxes to its width and plays the timeline.
- **`DeckCard.tsx`:** the transcript card, built from Fluent v9 parts. It holds:
  - a status line, e.g. "Slide 3 of 8 · checking" (also announced via `AriaLiveAnnouncer`);
  - the stage, and a strip of slide thumbnails below it;
  - buttons: **Skip animation**, **Download PPTX**, **Download PDF**;
  - a problems list when checks remain.

**Changed files:**
- **`frontend/src/app/crs.ts`:**
  - new types: `DeckEvent`, `DeckScene`, `ModelBusy`;
  - new calls: `api.deck(id)` and `api.routeTurn(turnId, choice)`;
  - the socket handler passes `deck.*` and `model.busy` events through.
- **`frontend/src/app/views/ChatView.tsx`:** renders `DeckCard` for a turn with a deck, and a `MessageBar` for `model.busy` with **Wait** and **Use {profile}** buttons.
- **`packages/ui/.../types.ts`:** `Turn.deckId?`.

**Behaviour:**
- The card appears when `deck.started` arrives.
- Each slide animates when its `deck.slide` arrives.
- A thumbnail is clickable to show that slide.
- Downloads unlock on `deck.done`.
- Stop uses the existing turn Stop: the card shows "Stopped: 5 of 8 slides kept", and the downloads contain those slides.

## Edge cases

1. **Broken or incomplete slide output from the model.** Repair, retry that slide at most 2 times, then fall back to a title-and-bullets slide (requirement 7).
2. **Findings survive the fix round.** Ship, and list each open problem on the card and in the tool result.
3. **Stop mid-build.** The finished slides are exported and the stage stops cleanly.
4. **Too much content.** It goes onto a continuation slide, never text below the theme's minimum size.
5. **The model repeats one layout.** The checker flags a run of more than 3; the fix round asks for a different layout for the offending slide.
6. **Outline unusable after its retries.** The turn fails with a clear message ("the model couldn't plan this deck; try fewer slides or a larger model"). No empty files are made.
7. **Local model busy** (requirement 8). The user is told at once and offered Wait or a keyed cloud profile, and nothing is sent to the cloud without the click.
8. **The user switches chats mid-build.** The build carries on in the background. Coming back shows the finished slides at once and animates the rest.
9. **Model unreachable** (Ollama down). Provider errors surface as usual. If slides were already finished, they're exported as for Stop.
10. **Cloud model with privacy scrubbing on.** Slide calls go through the same gateway path as chat, so scrubbed names are restored before rendering. A placeholder like `[PERSON_1]` must never reach a slide.
11. **Missing fonts on another machine.** The layout uses the theme's Windows fonts (Bahnschrift, Segoe UI, Consolas). Where a font is missing, the checker measures with the font actually used, so its findings stay true.
12. **Incognito chat.** The tool refuses with an explanation (out of scope in v1).

## Testing criteria

### Happy path

- **Layouts:** for each of the ~11 layouts, a valid form gives a scene where every box sits inside the 960×540 canvas and no two boxes overlap. There's one test per layout.
- **Same geometry in both files:** the PPTX shapes' positions read back equal to the scene boxes, and so do the PDF text origins (read back with `pdfplumber` or `pypdf`).
- **Pipeline, with a scripted model:** outline then 8 slides give the events `deck.started → deck.outline → 8× deck.slide/deck.check → deck.done`, in order. Both files become turn assets, and `GET /decks/{id}` returns the same data.
- **Tool result:** `build_deck` returns `deck_id`, both asset ids and `problems: []` for a clean deck.
- **Frontend (Vitest):**
  - `timeline.ts` turns a scene into move/drag/type actions in box order;
  - `DeckCard` shows progress, unlocks downloads on `deck.done`, and Skip jumps to the final state;
  - reduced motion renders slides with no cursor.
- **Live eval** (a marked test, not in the default run): the 10 fixed topics on the 9B and a 6B model meet the Goal's numbers. Results go into the plan.
- **Browser pane:** the card driven by the scripted backend shows the cursor building slides. Screenshot kept as evidence.

### Edge cases

- **Malformed slide output:** bad JSON, a missing field and a wrong layout name are each repaired or retried, with the fallback slide after 2 failures. The deck still completes.
- **Checker:**
  - a seeded overflow, overlap, low-contrast colour and a run of 4 identical layouts are each found, with the right box id;
  - after one fix round the leftovers appear in `problems`.
- **Stop:** cancelling after slide 3 of 8 gives files with exactly 3 slides, `status=stopped`, and no half-drawn slide on the stage.
- **Too much content:** 15 bullets become a continuation slide, and no text is below the theme minimum.
- **Busy model:**
  - with a local turn in progress, a second message emits `model.busy` listing only keyed cloud profiles;
  - `choice: wait` queues it;
  - `choice: cloud` routes that one turn to the cloud with scrubbing;
  - with no click, no cloud request is ever made (checked against a fake provider).
- **Reopening mid-build:** the finished slides render without animation and later slides animate.
- **Scrubbing:** a cloud-scripted reply containing `[PERSON_1]` renders the real name, and the placeholder never appears in a scene.
- **Incognito:** the tool refuses, and nothing is written to `decks` or `assets`.

## Dependencies

- **Python:** `python-pptx` and `reportlab` (both already used by `doc_themes.py`). The PDF read-back tests need `pdfplumber` or `pypdf`.
- **Existing Primnox code:**
  - `doc_themes.py` supplies themes, `surfaces()`, `contrast_ratio`, `_fit_size`, `leading` and `snap`, and the fonts;
  - `deck_audit.py`'s checks move into the app;
  - `ppt_design/` is folded in or removed (it's a half-built version of this idea);
  - the `render_slide_json` tool is replaced by `build_deck`.
- **Existing infrastructure:** the event bus (stored, so it replays), the assets service and downloads, turn cancel, the gateway with scrubbing, and the routing trust boundary.
- **The busy-model notice** needs the gateway to know when a local provider has a call in flight. Today it doesn't track that. The plan phase adds it.
- **`fix/ollama-context`** (unmerged) matters for the chat turn that calls `build_deck` on a local model. The slide calls themselves are short by design.
- **Frontend:** Fluent UI v9, the `AriaLiveAnnouncer` already in `PrimnoxFluentProvider`, and Vitest.
- **Work goes on a new branch off `feature/primnox-new-ui`, in a worktree.**

## Decisions

| # | Decision | Source |
|---|---|---|
| 1 | Solve all three problems, reliability first | Question 1 |
| 2 | v1 story is topic → deck on a local 9B, also tested on about 6B | Question 2 |
| 3 | Out: doc→deck and revising, standalone PDF reports, images, the 43 datasets | Question 3 |
| 4 | Outline first, then one short call per slide | Question 4 |
| 5 | Edge-case behaviour for broken output, failed fixes, Stop and overflow | Question 5 |
| 6 | Tell the user a local model is busy and offer a cloud model; never switch automatically | User, mid-spec |
