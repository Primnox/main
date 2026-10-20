# Memory set v3 (written as a blind set, now training data)

**Status, 2026-10-06: v3 is training data for the memory head, not a blind set.** It was
built and frozen as a held-out evaluation set (everything below), then — by decision —
given to the head to train on, before any scored run. Scores on v3 from a head trained on
it mean nothing; judge the head on sets it never trained on: v2, LongMemEval and Dialogue
NLI (`Memory-system/system_one/data/blind_external`), and LoCoMo.

`train/` holds v3 in the Memory-system training format (`system_one/data/train_*.json`):
majority-of-three labels, and every (old, new) pair the three labellers did not agree on
unanimously in `skip`, so it is trained neither way — 20 pairs in the short tier, 65 in
the long tier; dev has the writer's labels only. Built by `pipeline/to_train.py`;
`pipeline/kaggle/train_v3_kaggle.py` is the Kaggle job that trains a head with and
without v3 on the same recipe and seed and scores both on the external sets and blind v2.

## How it was built (as a blind set)

A third held-out set, and the first with a long tier. v2 (`../v2/test.json`) had been
scored several times on the memory-head branches, so it was no longer clean; v3 was
frozen before any scored run.

Written 2026-10-06. Every writer was an agent running in an empty folder with only a
written spec — never the memory code. Every label was then re-derived by two independent
auditors from a copy with all labels removed, and settled by majority of three.

## Splits

- `test.json` — **short tier.** 12 people, 298 statements, 110 updates (supersession
  pairs), 180 questions (90 + 90). About 25 statements over a year per person.
  Spec: `SPEC_short.md`.
- `test_long.json` — **long tier.** 24 people, 1513 statements, 622 updates, 755
  questions (305 current, 217 past, 114 multi, 119 absent). 59–66 statements over 18–30
  months per person, with 3–4 step chains, reversals, corrections, dose and schedule
  changes, updates to other people's facts, and twelve-plus traps each (temporary
  states, jokes, quoted advice not acted on, childhood memories, other people's facts).
  Spec: `SPEC_long.md`. Six continents, ages 19–82: a Kenyan dairy farmer, a Winnipeg
  trucker, a Manila ICU nurse, a Syrian electrician trainee in Hamburg, a Sapporo widower
  moving into assisted living, and so on.
- `dev.json` — 3 short people, writer's labels only (not audited). For runner debugging
  and reading misses.

`test.json` and `test_long.json` are FROZEN: see `FROZEN.sha256`.

## Who wrote and who checked

| Split | Writer (via the agy CLI) | Auditors |
|---|---|---|
| test, part A (6) | Gemini 3.1 Pro | Gemini 3.8 Flash · Claude Opus 4.6 (agy) |
| test, part B (6) | Gemini 3.8 Flash | Gemini 3.1 Pro · Claude Opus 4.6 (agy) |
| test_long, 12 people | Gemini 3.1 Pro | Gemini 3.8 Flash (medium) · Claude Opus 5.5 (Claude Code subagents) |
| test_long, 12 people | Gemini 3.8 Flash | Gemini 3.1 Pro · Claude Opus 5.5 (Claude Code subagents) |
| dev (3) | Gemini 3.8 Flash | — |

Each writer's output passed automatic checks before it was accepted (ids, dates, every
update pointing back in time, nothing replaced twice, `current` answers still true,
`past` answers true on their date, counts within the spec), with failures sent back to
the same writer to fix. A template check rejected any person whose update pattern
matched another's or who reused another's sentences or question wording with names
swapped.

## Label agreement (before the vote)

| | updates the auditor also found | answer sets identical |
|---|---|---|
| test A, Gemini 3.8 Flash | 48/54 | 79/90 |
| test A, Claude Opus 4.6 | 49/54 (+6 extra) | 84/90 |
| test B, Gemini 3.1 Pro | 56/56 (+1 extra) | 76/90 |
| test B, Claude Opus 4.6 | 53/56 | 79/90 |
| test_long, Claude Opus 5.5 | 601/630 (95%, +21 extra) | 699/756 (92%) |
| test_long, Gemini | 594/630 (94%, +17 extra) | 691/756 (91%) |

On the short tier every answer-set disagreement was one set containing the other —
how much supporting detail to include (a move and its balcony), not which fact is true.
Agreement is lower than v2's Sonnet-written set (111/112, 195/195); the vote is why.

## Adjudication: majority of three, mechanically

No label was decided by a person or by an agent that has seen this set's results.

- A supersession pair stands if two of the three (writer, auditor, auditor) list it.
- An answer set is, id by id, what two of the three include.
- Then a consistency pass drops any answer the voted updates make untrue on the date
  asked about (1 id, long tier).
- A non-`absent` question with no answer two of three agree on has no ground truth and
  is removed (1 question, long tier: `uku-tallinn-contractor` q9; its id is left as a
  gap so the audits still line up).

Changes from the writers' labels: short tier — 3 pairs dropped, 3 added, 14 answer
sets changed; long tier — 23 pairs dropped, 15 added, 40 answer sets changed. The
writers' original labels are in `parts/`, every auditor's in `audits/`.

## Blindness, and how it was checked

agy's `--sandbox` flag does not confine file access (tested: it read the repo's
README), so blindness was enforced by checking instead: every agy run's tool calls were
logged, and a person would have been dropped if its writer or any auditor touched a path
outside its own empty folder (other than agy's own transcript). None did. The Claude
Code auditors' transcripts were checked the same way: each opened only the brief, its
four label-free files and its four output files. `pipeline/` holds the scripts that did
all of this (paths in them are this machine's).

The orchestrating session never printed the sets' text, with one exception to be
honest about: while checking a writer's helper script it displayed the first 11
statements of `patrick-montreal-student` (test part B) and their labels. Nothing in the
memory code was changed in that session.

## Rejected candidates

ChatGPT (web) was tried as a third writer family. Two bulk files it produced were
code-generated templates and were rejected: one was a single person copied 50 times with
names swapped (identical update and question patterns; 1200/1300 statements identical
after masking names); the other, 24 "people" over ten years, reduced to 179 sentence
templates and 35 question templates, its most common question an unfilled placeholder
repeated 240 times. Two individually written GPT people were seen in full by the
orchestrating session and are not included.

## Rules

Same as v2: never read misses on a test split (`bench_memory_blind.py` refuses
`--misses` on any split starting "test", which covers `test_long`). A rule or code change
made after seeing these results spends the set; write a new one.

    python scripts/bench_memory_blind.py --data scripts/blind_memory/v3 --split dev --misses
    python scripts/bench_memory_blind.py --data scripts/blind_memory/v3 --split test --query oracle --json out.json
    python scripts/bench_memory_blind.py --data scripts/blind_memory/v3 --split test_long --query oracle --json out_long.json
