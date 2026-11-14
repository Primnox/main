# Memory agent: Gemma organises and recalls memory through tools

Status: phase 1 being built on `exp/memory-gemma-judge` (2026-10-20). Not merged.

## Why

The pairwise judge (`memory/head.py` with Gemma) put the trained head's interface on a big model:
two remembered sentences at a time, about ten blind yes/no questions per save, no view of anything
else. On blind v2 it caught as many changes as the trained head (103/112 vs 105/112, p=0.80) but
retired 9 of 197 facts that were never replaced (head: 1; p=0.022). The user's decision
(2026-10-19/20): Gemma does the clerk's whole job (folders, slots, who a fact is about, what
changed), the way Claude Code keeps its own memory: an index it always sees, entries it opens
when needed, and tools to file, update and retire. The folder design comes from the research in
`scripts/memory_folders/` (SPEC_FOLDERS.md): one folder per person, pet, place, organisation,
thing or activity plus the speaker; every fact filed under one slot (`<folder>.<key>`, holding
ONE value or MANY).

## Rules that do not change

- A save is stored, and judged by the rules, at once. The agent runs afterwards in the
  background, one save at a time in the order they were made, and sees only what was said
  before (no timebleed).
- Nothing is ever hard-deleted. Every agent action is logged in `memory_actions` and can be
  undone. Retiring uses the existing `superseded_by`, so search, the prompt and the Memory page
  keep working unchanged.
- A safety fact (allergy, medication) is never retired without a reasoning second look that is
  at least `memory.llm_verify_confidence` sure.
- With Ollama down or the model missing, saves are judged by the rules and go to the verifier as
  before.

## Data (schema v13, table additions only)

| table | holds |
|---|---|
| `memory_folders` | id, name, type (person, pet, place, organisation, thing, activity, speaker), aliases (JSON), link ("my sister"), timestamps |
| `memory_slots` | (folder_id, key) → holds one or many |
| `memory_filing` | memory_id → folder_id, slot key, primary or not (a memory sits in every folder it touches, under each slot it sets) |
| `memory_actions` | ts, actor, op, memory_id, folder_id, detail (JSON), undone_at |

Note: the anti-drift plan expected `drift_checks` as v13; it becomes v14.

## Write path

1. `remember()` stores the memory and lets the rules judge it, as today.
2. With `memory.agent` on and the model reachable, a background job is queued (`memory/agent.py`).
3. The job shows Gemma, in one message:
   - the folder index: one line per folder with its slots;
   - the related standing memories, as of this save: the 15 most similar (MiniLM), plus those
     filed in folders whose name or alias the new memory uses, each with id, date and slot;
   - any retirement the rules already made for this save;
   - the new memory and its date.
4. Gemma answers with tool calls (native Ollama tools, reasoning off, up to `memory.agent_steps`
   turns). Code checks each call and answers it, so a refused call can be corrected:

| tool | what code checks |
|---|---|
| `new_folder(name, category, link, aliases)` | the category is known; never a second folder for the user (F1 is the user; their name goes on F1); an existing folder with the same name AND link is returned instead |
| `update_folder(folder, name?, add_aliases?, link?)` | the folder exists |
| `file_memory(memory?, folders, slot, holds, kind, move?)` | folders exist; the slot is `<folder>.<snake_case key>` (case and spaces are normalised); one memory may set up to 4 slots ("I'm Ingrid, 58, a nurse"); `move` keeps only this slot |
| `replace(old_id, reason)` | the old memory was shown, is earlier, and shares a slot with the new one (else it says so); the new one is filed first; safety facts need the second look |
| `open_folder(folder)` | returns that folder's earlier memories, dated, with ids |
| `search_memory(query)` | returns related earlier memories, dated, with ids |
| `done()` | the new memory is filed; asks once when a shown memory shares a ONE-value slot with it and nothing was said about it |

5. A replacement the quick rules guessed stands only if Gemma confirms it with `replace`;
   otherwise it is undone, as the trained head undid rule retirements it did not back. An agent
   that never filed the memory undoes nothing.
6. Retirements and restores go through `service.apply_head`, which re-checks everything first.

What the development set taught (dev split only, transcripts read there):
- Gemma made a second folder for the user ("Ingrid, link: speaker"): now refused, and the
  prompt says F1 is the user.
- A parameter named `type` was left out of every `new_folder` call: renamed `category`.
- Real messages set several things at once; one slot per memory made Gemma refile until its
  turns ran out: a memory now takes up to four slots.
- A new phone, car or manager was filed on the new thing's own folder, so it shared no slot with
  the old one: the prompt now says what someone has or uses is a slot of the owner (F1.car), and
  `done` asks once about an undecided shared one-value slot.

## Read path

- `recall_memory` returns each hit with its date and folder: `- 2026-03-01 [Me · commute] …`.
- With the agent on, the prompt's memory block is grouped by folder, newest first.

## Measuring

Developed on `scripts/blind_memory/dev.json` and `change.json` only. Then scored once on blind v2
with `scripts/bench_memory_blind.py --agent` (changes caught, wrong retirements, answers top-1),
against the pairwise Gemma judge and the trained head. Blind v2 has been seen for Gemma before,
so a claim of improvement still needs a fresh blind set. Also reported: seconds per save.

Measured before building (2026-10-20, Ollama 0.40.6, two slots): a warm three-step loop (file,
replace, done) took 4.7 s. Any other client loading Gemma with a different `num_ctx` makes
Ollama reload it on every switch (about 23 s each); the app always uses `models.ollama_context`.

## Cloud path (frontier models)

`PRIMNOX2_MEMORY_AGENT_MODEL="omniroute:<model id>"` runs the same loop on an OpenAI-compatible
gateway (`OMNIROUTE_HOST`, `OMNIROUTE_API_KEY`). It is off by default and falls back to the
deterministic rules and verifier when there is no key or network. Details added with the
frontier runs:

- 429s are retried with backoff (honouring `Retry-After`, up to six waits).
- `PRIMNOX2_MEMORY_CLOUD_MIN_INTERVAL_S` spaces requests for rate-limited plans (4.2 s fits 15 rpm;
  about four requests per save).
- `stats` carries `tokens_in` and `tokens_out` per run.
- A failed save stands the agent down for a while and the rules judge those updates, so a
  benchmark scenario with `judged.failed > 0` is contaminated and must be rerun.

Results on blind v2 (exploratory, no gate met, nothing wired in) are in `docs/MEMORY_FRONTIER.md`.

## Not in phase 1

Filing from raw user messages (saving still goes through `remember`), merging and splitting
folders, a folders view on the Memory page, and backfilling existing memories (an
`agent.backfill()` that files them in date order is the next step).
