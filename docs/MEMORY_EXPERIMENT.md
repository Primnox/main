# Memory experiment: topics, slot-based supersession, time-aware recall

Started 2026-10-01 on branch `exp/memory-v3`. Every number here comes from
`scripts/bench_memory.py`. It does retrieval only, with no language model in the
loop, against a scratch database. Re-run it with:

    python scripts/bench_memory.py            # memory-100, import mode, + held-out
    python scripts/bench_memory.py --check    # exit 1 on regression vs the baseline

## Why

Primnox's permanent memory (`backend/primnox2/memory/service.py`) was fast, at
about 1 ms per search, but it was weak at the two jobs memory exists for:
recalling the right fact and knowing when a fact has changed.

## Results

SDL `memory-100` (seed 20260815). The held-out set is the hand-written
statements in the script, which were never used for tuning.

| | Before | After |
|---|---|---|
| Current-fact recall, top-1 (SDL L1) | 40% | **100%** |
| "What was it in month N", top-1 (SDL L4) | 0% | **100%** |
| Held-out recall, top-1 | 33% | **100%** |
| Stale memories retired by the *right* successor (SDL) | not measured ¹ | **10 of 10** |
| Stale memories retired (held-out) | 3 of 6 | **6 of 6** |
| Memories wrongly retired, `remember()` path (SDL) | 63 of 100 | **0** |
| Memories wrongly retired, `office-500` (400 memories) | not measured | **2 (0.5%)** |
| Bulk import supersession | none at all | **same rules as chat** |
| Search latency p95 | ~1 ms | ~1.5 ms (5 ms at 400 memories) |

¹ The old metric reported 10/10 here because it only asked *whether* each
stale memory was retired. In import mode, a mid-experiment dump showed one
"Devan switched to cortados." retiring eight unrelated memories through the
person's own name, and each of those counted as a catch. Supersession is now
scored by (old, successor) pair. The pre-change code was never re-run under
that stricter metric, so there's no "before" figure.

Unseen corpora (`memory-100` seed 7, `memory-10`, `office-500`) also score 100%
on recall. That suggests the topic lexicon isn't just fitting one seed, but the
SDL statements are still template-generated. The held-out set is the more
honest signal, and it's small (12 queries).

## What changed

- **`cognition/topics.py` (new).** Deterministic `topic` (the slot a statement
  fills: editor, residence, coffee…) and `kind` (`fact` or `event`). Some
  topics hold several values (projects, allergies) and never supersede each
  other. There is no model in the write path.
- **`cognition/conflict.py`.** Decisions are made on the slot when both sides
  name one. Events never retire anything. Different named subjects ("Nadia…"
  vs "Omar…") and different named scopes ("…for Fathom" vs "…for Ridge") are
  different facts. An attribute of a named thing ("the deadline for Atlas")
  is its own slot. The person's own name no longer counts as a shared word for
  the reversal rule. Callers that pass no topic behave exactly as before.
- **`memory/service.py`.**
  - `remember()` and `import_many()` both classify and resolve. An import
    resolves in timestamp order and dates each retirement by its successor's
    own time.
  - `search()` ranks by topic match, then question coverage (stems, question
    words removed), then recency, then specificity. Retired memories are
    excluded by default. `as_of` answers as of a date.
  - `backfill_topics()` classifies old rows and never re-judges them.
  - `recheck_conflicts()` is a dry run by default.
- **Schema v12.** Adds `memories.topic` and `memories.kind` as plain
  `ADD COLUMN`s.
- **`recall_memory` tool.** Takes `as_of` (`YYYY-MM` or `YYYY-MM-DD`).
  `forget_memory` still reaches retired versions.
- **API.** `GET /memories/recheck` returns proposals, `POST` applies them. The
  Memory tab's search keeps showing history.

## Decisions

- **Embeddings (plan phase 2b): built as two OFF-by-default arms on
  `exp/memory-embeddings`, not yet measured on blind data.** The dev corpora
  above have no headroom, so the numbers that exist are dev numbers on
  paraphrase questions written for the purpose. Search: `memory.embeddings`
  fuses cosine similarity with the topic matches by reciprocal rank.
  Supersession: `memory.embeddings_supersede` lets similarity pick which memory
  a change-worded statement replaces. Run the blind runner with
  `--embeddings search|supersede|both`. `memory.actor_guard` is separate and
  not an embeddings setting. The write path never needs the model: every arm
  falls back to the word rules when the encoder is not up.
- **Same-revision disagreements.** These are two claims about one attribute,
  such as "deployment target for Atlas Core is Postgres" and "…is a feature
  flag". The newer claim is treated as an update. The SDL calls them disputes.
  The remaining `office-500` false positives are all this case. Real dispute
  handling would set `memories.disputed`, which exists but nothing writes.
- **Existing user stores.** Topics are backfilled, but nothing that is already
  retired gets un-retired automatically. The re-check endpoint shows what the
  new rules would change before anything does.

## Lifecycle

Walking one fact through its life (`tests/test_memory_lifecycle.py`):

- **Forgetting a replacement undoes it.** `superseded_by` pointing at a
  forgotten row now counts as unset, or as whatever replaced the forgotten row.
  Before, "Porto" stayed retired for a "Lisbon" the user had forgotten and
  nothing answered "where do I live". Restoring Lisbon retires Porto again with
  no write: `live()` reports the effective successor, the column is untouched.
  Restoring a fact that something else replaced while it was forgotten
  retires it on the spot.
  *Decision for the user:* this reads "forget" as "undo", also when it was said
  to mean "I don't want to say where I live" (forget both, and nothing is left).
- **Editing re-files.** `update()` re-classifies topic/kind, applies the same
  gates as `remember()` (length, directives) and decides again what the edit
  replaces and what replaces it. A typo fix changes nothing.
- **Negations.** "I quit coffee" and "I don't have a car anymore" retire the old
  fact. The second did not: a sentence-final "." stayed on the token, so "car."
  never met "car". A negation that shares no word with what it ends ("I quit
  caffeine" vs "I drink coffee") still retires nothing. A search that finds only
  a retired fact is answered with what replaced it.
- **`as_of` is read in the device's time zone**, as the calendar is, then stored
  as UTC. An unreadable `as_of` raises instead of answering about now.
- **Writes are serialised.** Two facts stored at once could both retire the
  same old row and both stay live.
- The store was read 500 rows deep on `remember()` and 200 deep for the prompt,
  counting retired rows; both now see every live row.

## Known limits

- In `remember` mode every memory is stamped "now", so time questions are only
  answerable for chats after this change or for imported corpora. Run with
  `--mode remember` and L4 is 0% by construction.
- The topic lexicon is English and hand-written. An unnameable statement falls
  back to the old overlap rules.
- These are retrieval scores. End-to-end quality with a real model writing the
  query (plan phase 5) is not measured yet.
- The Memory tab has no UI for the re-check endpoint yet.
