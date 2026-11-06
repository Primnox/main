# Feature Spec: anti-drift-harness

**Created**: 2026-10-19
**Status**: draft
**Author**: Kakanur Aniketh Pani (with Claude)
**Epic**: primnox-study-v1 (1 of 3; the other two depend on this one)

---

## Problem

Local models lose the thread of a conversation. They answer a nearby question instead of the one asked, contradict something they said three turns earlier, switch conventions halfway (left-minus-right becomes right-minus-left), and wander into tangents nobody asked for. Gemma 4 26B-A4B, the model Primnox will lean on, scores 44.1% on a 128K-token multi-round recall test (Google's model card), so stuffing the whole history into the prompt doesn't fix it.

In a lesson this breaks trust immediately: a tutor that drifts while drawing teaches the wrong thing with confidence. In normal Primnox chat it wastes turns and makes long sessions unreliable.

## Goal

Replies stay on the conversation, measured on a held-out drift test suite run on Gemma 4 26B-A4B on the dev PC (RX 9060 XT):

| Measure | Target |
|---|---|
| Reply is about the open question or the current focus | ≥ 95% |
| Reply actually answers what was asked | ≥ 95% |
| Reply contradicts an established fact or convention | 0 |
| Returns to the lesson step after a branch (tutor) | ≥ 90% |
| Citations point to a real page span | 100% |
| Checker blocks a reply that was fine (false positive, on a clean set) | ≤ 5% |

Results are reported with Wilson intervals, scored once per version, on conversations the harness was never tuned on. The time the harness adds per turn is measured in the plan phase. A target is set against that baseline before build.

## User stories

- **As a student in a lesson**, I ask "wait, why +2 and not −2?" mid-explanation. The tutor answers exactly that, about the node I selected, using my textbook's convention, then offers to take me back to the step I was on.
- **As a student who wanders off**, I ask about red-black trees while learning AVL rotations. Primnox answers in a branch I can open or close, without derailing the lesson.
- **As someone in a long Primnox chat**, I set a constraint early ("use Python, not JavaScript"). Thirty turns later the answers still respect it. If one slips, Primnox tells me and offers a focused retry.
- **As a privacy-minded user**, I can see what Primnox is keeping in mind for this conversation, edit it, or remove items. In an incognito chat nothing is kept.

## Requirements

### Must have

1. **Conversation state, kept by code.** Each conversation or lesson has a small structured state, updated after every turn. The model never maintains it alone.
   - **Goal:** what the user is trying to do, in their words.
   - **Focus:** the lesson step and selected object, or the main-chat topic.
   - **Open questions:** verbatim, each with an id (Q1, Q2, …).
   - **Established facts:** each with its origin (a source span, an engine result, or the user's statement).
   - **Conventions and constraints:** notation, sign conventions, language choice, "explain like I'm new", and so on.
   - **Level and style:** for lessons.
   - **Relevant memory entries:** from the learner memory.
   - **Out-of-bounds rule:** in lessons, no new concept more than one step away on the course graph unless asked.
2. **State updates.**
   - **Deterministic first:** question ids, focus from UI selection, lesson step and engine results are set by code.
   - **Model-extracted:** new facts and constraints come from one short Gemma call per turn. They're validated (a fact must quote or reference the turn text) before they're stored.
3. **Brief builder.** Every model call in a lesson gets a compact brief rebuilt from the state, instead of the full history.
   - Main chat gets the same brief prepended to its recent-turns window.
   - The token budget is a tunable (default about 600).
   - When the state is over budget, it drops in this order: oldest facts, then resolved questions, then memory entries. Goal, focus, the current question and conventions are never dropped.
4. **Reply contract (tutor).** Tutor replies are structured. Each declares:
   - `answers` (a question id);
   - `about` (an object id or step);
   - `builds_on` (fact ids);
   - `claims`, each with a source reference or marked `general`.

   Main chat keeps free text. Its checks work from the text plus the state.
5. **Seven reply checks.** Deterministic checks run first, and a model judges only where rules can't decide.
   1. Answers the open question it claims to answer. *Model judge on a short pair: question and reply summary.*
   2. Is about the current focus, or is a declared branch. *Rule: object and step ids. Course graph distance for concepts.*
   3. Doesn't contradict established facts. *Short pair judgments with Gemma, using the contradiction and supersession approach from the merged memory head.*
   4. Keeps conventions and constraints. *Rules where expressible (sign conventions, language), otherwise a model judge.*
   5. Every claim cites a span that resolves, or is marked general knowledge. *Rule: text match within the cited page.*
   6. Narration names only objects that are drawn or about to be drawn. *Rule, tutor only, against the lesson plan.*
   7. Stays at the chosen level, with new terms explained. *Rule: level glossary.*
6. **Failure policy.**
   - **Tutor (buffered, so you never see a failed draft):** retry with the failed checks named. At most `drift.retries` retries (default 1).
     - If it still fails, give a short answer quoted from the user's sources and labelled as such. If there's no source either, say "I'm not sure" and ask a clarifying question.
     - A tangent is never inserted into the lesson. It becomes a branch card.
   - **Main chat (streams):**
     - **Prevent first:** the brief goes into the prompt.
     - **Then detect:** checks run when the turn finishes. A failure adds a non-blocking notice ("This may have drifted from your question") with **Retry focused**.
     - A streamed answer is never rewritten silently.
7. **Back to the thread.** Lessons keep a step stack. After a branch answer, the tutor offers "Back to step N" with what that step was about.
8. **User-visible state.**
   - A "Keeping in mind" panel lists goal, focus, open questions, facts and conventions, each with its origin.
   - The user can edit or remove any item. A user correction ("actually, use right minus left") replaces the old convention through supersession, and the old one stays visible as replaced.
9. **Incognito.** Incognito conversations keep state in memory only, never persisted, matching `chat/turns.py` `is_incognito` behaviour.
10. **Drift test suite.**
    - **Scripted conversations, tutor and main chat:** interruptions mid-explanation, tangents, "explain it simpler" (facts must survive), explicit topic switches (must *not* count as drift), 30+ turn sessions, user corrections and conflicting conventions.
    - **Expectations per turn:** focus, question answered, facts that must hold, branch or no branch.
    - **Splits:** dev and held-out. Never tune on, train on or read misses from held-out.
    - **Runs:** an L2 run against a scripted model checks the mechanics in CI. An L3 run on real Gemma is on demand, with a Markdown report and Wilson intervals.
    - **Clean set:** a set of well-behaved conversations measures the false-positive rate.
11. **Tunables.** Budget, retries, judge thresholds and course-graph distance all live in `settings/tunables.py`. No hard-coded values.
12. **Logging.** Each check result per turn is stored locally (pass, fail, detail), feeding the suite's numbers and a Settings › Diagnostics view. Nothing leaves the PC.

### Nice to have

- A per-conversation "strict mode" toggle that applies tutor-style buffered checks to main chat (slower, no streaming).
- Showing which check failed in the main-chat notice ("ignored your 'use Python' constraint").

### Out of scope

- Cloud models as judges.
- Training a dedicated drift classifier (revisit if the model judge is too slow or too noisy).
- Multi-user or shared conversations.
- Fixing drift inside tool-call loops of Computer Use (separate runtime).

## Data model

Primnox stores everything in `primnox.db` (SQLite, `storage/db`, ids from `ids.new_id`). The generic Postgres/Exposed rules in `.claude/rules/database` don't apply to this Python backend. Columns follow the same spirit: id, created/updated timestamps, soft delete.

`conversation_state_items`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | `new_id` |
| scope_kind | TEXT | `conversation` or `lesson` |
| scope_id | TEXT | conversation id or lesson id |
| kind | TEXT | `goal`, `focus`, `question`, `fact`, `convention`, `level` |
| ref | TEXT | Q7, F2 and so on, unique within scope |
| value_json | TEXT | the item |
| origin | TEXT | `user`, `source:<asset>:<page>:<span>`, `engine:<op>`, `model` |
| status | TEXT | `open`, `resolved`, `superseded` |
| superseded_by | TEXT | nullable |
| created_at, updated_at, deleted_at | INTEGER | same type and unit as `storage/schema.sql` |

`drift_checks`

| Column | Type | Notes |
|---|---|---|
| id | TEXT | |
| scope_kind, scope_id | TEXT | |
| turn_id | TEXT | |
| attempt | INTEGER | 0 = first draft |
| check | TEXT | `answers`, `focus`, `contradiction`, `convention`, `citation`, `narration`, `level` |
| passed | INTEGER | 0 or 1 |
| detail | TEXT | |
| created_at, updated_at, deleted_at | INTEGER | append-only in practice. Rows older than `drift.log_days` are soft-deleted, then pruned. |

Indexes go on `(scope_kind, scope_id)` where `deleted_at IS NULL`.

## API changes

These follow `app.py`'s existing REST style: FastAPI, path parameters, snake_case JSON.

- `GET /conversations/{conversation_id}/state` returns the "Keeping in mind" items.
- `GET /lessons/{lesson_id}/state` returns the same for a lesson.
- `POST /state-items/{item_id}` edits an item. Body: `{"value": …}`. A user edit supersedes the old item.
- `DELETE /state-items/{item_id}` soft-deletes an item.
- `POST /turns/{turn_id}/retry-focused` regenerates a main-chat turn with the brief and strict checks.

Example response:

```json
{
  "items": [
    {"id": "si_9f2", "kind": "question", "ref": "Q7", "value": {"text": "Wait, why +2 and not -2?"}, "origin": "user", "status": "open"},
    {"id": "si_9f0", "kind": "convention", "ref": "C1", "value": {"text": "Balance = left height minus right height"}, "origin": "source:as_41:309:1180-1242", "status": "open"}
  ]
}
```

Socket events: `drift.check` (per check result, for Diagnostics) and `drift.notice` (main-chat drift notice on a turn).

## UI changes

These go on Primnox's Fluent v9 shell. The reference is the design board's "How it stays on track" artboard (claude.ai/artifact/PJyMJf66MQhfhdwDF5XPGP).

- **Keeping in mind panel:** in the chat context panel and the lesson's side panel. It groups items by kind, shows each item's origin chip, and offers edit and remove. Replaced items appear struck through, with what replaced them.
- **Drift notice:** an inline note under a main-chat turn, with **Retry focused** and **Dismiss**.
- **Branch cards in lessons:** see `study-lesson-canvas`.
- **Settings › Diagnostics:** check pass rates for the last N turns.

## Edge cases

1. **The user deliberately changes topic.** This isn't drift. An explicit switch ("new question:", "different topic", a new conversation title, a new lesson) moves the focus, and nothing is flagged. If it's unclear whether the user switched, the reply is allowed and the focus updates.
2. **The user corrects a fact or convention.** The old item is superseded, not deleted. Later replies are checked against the new one.
3. **The checker is wrong (false positive).** After `drift.retries`, the fallback answer still answers from sources. Every false positive found in review is added to the clean set, and the false-positive rate is a tracked target.
4. **The state exceeds the brief budget.** It drops items in the stated priority. Goal, focus, the current question and conventions are never dropped.
5. **Gemma is busy or slow.** Checks are short calls. If the local model is busy, the existing "local model busy" flow applies, and checks never go to a cloud model.
6. **No sources for the topic.** Claims are marked `general`. The citation check passes only if they're labelled, and the UI shows "not from your material".
7. **Incognito.** The state lives in memory for the session only. Nothing is written to `conversation_state_items` or `drift_checks`.
8. **A reply answers two open questions.** `answers` may list several ids, and each is checked.

## Testing criteria

**Happy path**
- A tutor reply to Q7 about node 30 passes all seven checks and is shown on the first attempt.
- A main-chat constraint set in turn 2 is respected in turn 30 of a scripted session.
- After a branch answer, "Back to step 4" appears and returns to the right step.

**Edge cases**
- A crafted tangent draft (red-black trees) fails checks 1 and 2, is retried, and becomes a branch card.
- A user convention correction supersedes the old item, and a later reply using the old convention fails check 4.
- A citation to a page span that doesn't contain the quoted text fails check 5.
- A topic switch is not flagged.
- An incognito session writes no rows.
- A forced checker false positive ends in a source-quoted fallback, not an error.

**Suite**
- L0: state schema contracts.
- L1: brief builder budget and priority, and each rule check with fixtures.
- L2: harness loop against a scripted model (retry, fallback, branch, notice).
- L3: held-out drift suite on Gemma 4 26B-A4B, with a report.
- The clean set measures false positives.

## Dependencies

- **`exp/memory-head` merged into main, with Gemma 4 as its judge in place of the Laya head** (user decision, 2026-10-19).
  - This is a separate task, done before build.
  - Back up `~/Documents/Primnox2/primnox.db` first, because schema v12 is one-way.
  - Re-score Gemma-as-judge once on blind v2, since the head's 74.9% doesn't carry over.
- Gemma 4 26B-A4B via Ollama's native `/api/chat` (`models/routing.py`, `models.ollama_context`). JSON-schema-constrained output (`format`).
- `chat/turns.py` and `tools/runtime.py` (system prompt assembly) for main chat.
- `study-drawing-pipeline` (lesson plans) and `study-lesson-canvas` (branches, focus) use this harness.
- Course graph distance needs the lesson's concept neighbourhood. In V1 this comes from the lesson plan's concept list (full course graph later).
