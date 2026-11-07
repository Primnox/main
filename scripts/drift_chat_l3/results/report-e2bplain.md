# Main-chat drift judges on the real model — L3 report

Generated 2026-11-07 12:58 UTC. Judge model `gemma4:e2b`, production judge call (`drift.chat_judges`, thinking off, temperature 0). Runs: A = `run-e2bplainA`, B = `run-e2bplainB`. Plan and decision rule: README.md (written before the runs).

Turns: 150 (120 held-out, 30 dev). Clean replies excluded after labelling: 2 (clarify05, writing07).

## Primary: held-out clean replies that would get the notice

| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |
|---|---|---|
| A | 7/119 = 5.9 % [2.9, 11.6] | does not meet |

## Run A: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 4/119 = 3.4 % [1.3, 8.3] | 0 |
| contradiction | 4/119 = 3.4 % [1.3, 8.3] | 56 |

Flagged by category (held-out, counts only):

| Category | Flagged |
|---|---|
| constraint_code | 0/16 |
| code | 0/12 |
| plan_numbers | 0/16 |
| explain | 0/20 |
| writing | 0/11 |
| stated_value | 1/12 |
| followup | 0/12 |
| topic_switch | 3/8 |
| acknowledgement | 3/8 |
| clarify | 0/4 |

Seeded drift, run A (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 87/88 = 98.9 % [93.8, 99.8] | 87/88 = 98.9 % [93.8, 99.8] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 48/51 = 94.1 % [84.1, 98.0] |

Time per judged turn, all cases: median 0.7 s, p90 1.0 s, n = 294.

## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)

- `topic_switch05` (topic_switch): contradiction: The reply contradicts a fact established in this conversation. The reply does not mention that the email is to the user's landlord.
