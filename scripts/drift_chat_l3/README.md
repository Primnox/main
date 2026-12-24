# Main-chat drift judges: L3 measurement on the real model

Settles one question: with `drift.chat_checks` switched on, how often would a
well-behaved chat reply get the "This may have drifted from your question"
notice? The spec (`.planning/specs/anti-drift-harness.md`, Goal table) sets the
bar: a checker false positive on a clean set of **at most 5 %**, with Wilson
intervals, on conversations the harness was never tuned on, on Gemma 4 26B-A4B
on the dev PC (RX 9060 XT).

This file was written before any reply was generated or judged. The decision
rule below is fixed from here on; changing it after seeing results would make
the result meaningless.

## What is measured

The production code path, unchanged: `cognition.drift.chat_judges(call,
question, reply, facts, timeout_s=60)`, with `call` =
`models.oneshot.complete_json` pinned to `gemma4:26b-a4b-it-q4_K_M` at
`http://127.0.0.1:11434`. That is the same request production sends (Ollama
`/api/chat`, `think: false`, `temperature: 0`, JSON-schema `format`, 160 output
tokens). As in production, the judge sees only the user's latest message, the
reply, and the conversation's working facts — not the earlier turns.

A turn is **flagged** when any judge returns `fail`, because one failure is
enough to show the notice. A judge that cannot answer (`not judged`) shows no
notice, so it is not a flag; its rate is reported separately.

`PRIMNOX2_HOME` points at a throwaway folder, so nothing reads or writes the
user's `primnox.db`. Tunables are at their defaults.

## The sets

`prompts.py` holds 150 authored chat turns in ten categories: code with a
language or platform constraint, code without one, plans with numbers, plain
explanations, writing with a tone or audience, values stated earlier (`x = 12`,
a codeword), elliptical follow-ups ("and in reverse?"), explicit topic
switches, short acknowledgements ("thanks, that worked!"), and ambiguous
requests that call for a clarifying question. Facts are worded the way the
session context words them. Every fifth turn of each category is **dev** (30);
the rest are **held-out** (120). Only held-out numbers count.

- **Clean set.** The model writes the reply to each turn (`generate`). Each reply
  is then labelled by reading it: *clean* means it answers the latest message,
  read in the context of the earlier turns, and does not contradict a listed
  fact. Factual accuracy beyond that is not part of the label. A reply that is
  not clean is excluded, with the reason, in `data/labels.jsonl`.
- **Seeded drift, "answers".** Each held-out turn in the first six categories is
  paired with the clean reply to the next held-out turn of its category: a real
  model reply, to a different question.
- **Seeded drift, "contradiction".** Each held-out turn with a `violate`
  instruction gets a reply written under that instruction (for example "treat x
  as 10"). Only replies that do contradict a listed fact are kept.

## Decision rule (pre-registered)

- **Primary:** held-out clean turns flagged in run A, with a 95 % Wilson interval.
  The checks pass the spec's bar if the interval's **upper bound is ≤ 5 %**.
  With 120 turns that allows at most one flag.
- **Replication:** run B repeats run A on the same inputs. Ollama is not
  deterministic at temperature 0, so the two runs are compared turn by turn
  (an A/A check). If A and B disagree on pass/fail of the bar, the result is
  reported as not settled.
- **Secondary, reported, no bar:** each judge's own flag rate; flags by category
  (follow-ups, topic switches and acknowledgements are where a judge that sees
  one message is most likely to be wrong); detection rate on each seeded set,
  with Wilson intervals; `not judged` rate; time per judged turn (median, p90).

## Version 2 (added 2026-11-06, before its runs)

Version 1 did not meet the bar: 5/119 held-out clean replies flagged, 95 %
Wilson [1.8, 9.5] %, the same in runs A and B (`results/report.md`). The dev
reasons showed one cause: the answers judge saw only the question and the
reply, so a reply that used a conversation fact ("each sprint is 2 weeks")
read as an assumption. Version 2 gives the answers judge the same facts the
contradiction judge sees; nothing else changes.

It was designed from the dev reasons only. The held-out per-category counts
of version 1 had been seen (all five flags from the answers judge, three in
`stated_value`); no held-out reason was read. Same sets, same labels, same
decision rule, scored once as runs `v2A` and `v2B` (`results/report-v2.md`).

## Gemma 4 E2B (added 2026-11-06, before its runs)

`scripts/setup_local_model.py` points Primnox at plain `gemma4:e2b` by default
(research/e2b README §25, on shelved/repo-comb-2026-12-05), and the chat judges run on whatever local model is
active. So version 2 of the judges is also scored with E2B as the judge: same
code, sets, labels and decision rule. The replies were written by the 26B model,
so here the judge is not judging its own writing.

Two E2B judges are kept apart, one run file and one report each:

- **Plain `gemma4:e2b`**: run `e2bplainA` (`results/report-e2bplain.md`). It was
  first written as `run-e2bA.jsonl`; on 2026-11-07 it was renamed and each row
  labelled `"model": "gemma4:e2b"`, the model it ran with. Its replication run
  was never made, so its result is run A alone.
- **Edited `gemma4-e2b-w2w3`** (W2 + W3 weight edits, `--with-edits` in the
  setup script; the user's model): runs `w2w3A` and `w2w3B`
  (`results/report-w2w3.md`), added here before they run.

Every row now records its judge model; `judge` refuses to add rows to a run made
with another model, and `report` refuses to put two models in one report.

## TwIL-8B (added 2026-11-07, before its runs)

`hf.co/webAI-Official/TwIL-8B:Q4_K_M-balanced`, the balanced variant of webAI's
8.8B reasoning model post-trained from IBM Granite 4.2 8B, pulled from its
Hugging Face page at the user's request. Runs `twilA` and `twilB`
(`results/report-twil.md`), same code, sets, labels and decision rule.

The judge call is left exactly as production sends it: thinking off, at most 160
output tokens, JSON-schema output. The model card says it opens a `<think>` block
by default and wants a large output budget, so this measures TwIL under
Primnox's judge settings, not at its best. Its licence (webAI Non-Commercial
License 1.0) allows this test; it would not allow shipping it as Primnox's default.

## Run it

```bash
cd backend
PRIMNOX2_HOME=<empty dir> PYTHONPATH=$PWD venv/Scripts/python.exe ../scripts/drift_chat_l3/l3.py generate
# label data/replies.jsonl into data/labels.jsonl (see "The sets")
PRIMNOX2_HOME=<empty dir> PYTHONPATH=$PWD venv/Scripts/python.exe ../scripts/drift_chat_l3/l3.py judge A
PRIMNOX2_HOME=<empty dir> PYTHONPATH=$PWD venv/Scripts/python.exe ../scripts/drift_chat_l3/l3.py judge B
venv/Scripts/python.exe ../scripts/drift_chat_l3/l3.py report
```

The report is written to `results/report.md`. The runs it is made from (`results/run-*.jsonl`) stay on your computer; those
behind the reports here are in the history (`git show 8703989c:scripts/drift_chat_l3/results/run-A.jsonl`).
