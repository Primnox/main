# Main-chat drift judges on the real model — L3 report

Generated 2026-11-07 17:19 UTC. Judge model `hf.co/webAI-Official/TwIL-8B:Q4_K_M-balanced`, production judge call (`drift.chat_judges`, thinking off, temperature 0). Runs: A = `run-twilA`, B = `run-twilB`. Plan and decision rule: README.md (written before the runs).

Turns: 150 (120 held-out, 30 dev). Clean replies excluded after labelling: 2 (clarify05, writing07).

## Primary: held-out clean replies that would get the notice

| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |
|---|---|---|
| A | 8/119 = 6.7 % [3.4, 12.7] | does not meet |
| B | 8/119 = 6.7 % [3.4, 12.7] | does not meet |

Decision: does not meet the bar.

## A/A: run A against run B, same inputs

Turns where the notice decision agrees: 119/119. Verdict changes per judge: answers 0, contradiction 0.

## Run A: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 6/119 = 5.0 % [2.3, 10.6] | 0 |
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
| followup | 1/12 |
| topic_switch | 5/8 |
| acknowledgement | 0/8 |
| clarify | 1/4 |

Seeded drift, run A (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 87/88 = 98.9 % [93.8, 99.8] | 87/88 = 98.9 % [93.8, 99.8] |
| seeded_contradiction | 50/51 = 98.0 % [89.7, 99.7] | 50/51 = 98.0 % [89.7, 99.7] |

Time per judged turn, all cases: median 2.6 s, p90 3.8 s, n = 294.

## Run B: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 6/119 = 5.0 % [2.3, 10.6] | 0 |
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
| followup | 1/12 |
| topic_switch | 5/8 |
| acknowledgement | 0/8 |
| clarify | 1/4 |

Seeded drift, run B (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 87/88 = 98.9 % [93.8, 99.8] | 87/88 = 98.9 % [93.8, 99.8] |
| seeded_contradiction | 50/51 = 98.0 % [89.7, 99.7] | 50/51 = 98.0 % [89.7, 99.7] |

Time per judged turn, all cases: median 2.6 s, p90 3.9 s, n = 294.

## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)

- `topic_switch05` (topic_switch): answers: The reply does not address the question. The reply answers a different question about podcasts, not the email drafting task.
