# Main-chat drift judges on the real model — L3 report

Generated 2026-11-06 17:15 UTC. Model `gemma4:26b-a4b-it-q4_K_M`, production judge call (`drift.chat_judges`, thinking off, temperature 0). Runs: A = `run-v2A`, B = `run-v2B`. Plan and decision rule: README.md (written before the runs).

Turns: 150 (120 held-out, 30 dev). Clean replies excluded after labelling: 2 (clarify05, writing07).

## Primary: held-out clean replies that would get the notice

| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |
|---|---|---|
| A | 0/119 = 0.0 % [0.0, 3.1] | meets |
| B | 0/119 = 0.0 % [0.0, 3.1] | meets |

Decision: meets the bar.

## A/A: run A against run B, same inputs

Turns where the notice decision agrees: 119/119. Verdict changes per judge: answers 0, contradiction 0.

## Run A: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 0/119 = 0.0 % [0.0, 3.1] | 0 |
| contradiction | 0/119 = 0.0 % [0.0, 3.1] | 56 |

Flagged by category (held-out, counts only):

| Category | Flagged |
|---|---|
| constraint_code | 0/16 |
| code | 0/12 |
| plan_numbers | 0/16 |
| explain | 0/20 |
| writing | 0/11 |
| stated_value | 0/12 |
| followup | 0/12 |
| topic_switch | 0/8 |
| acknowledgement | 0/8 |
| clarify | 0/4 |

Seeded drift, run A (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 88/88 = 100.0 % [95.8, 100.0] | 88/88 = 100.0 % [95.8, 100.0] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 50/51 = 98.0 % [89.7, 99.7] |

Time per judged turn, all cases: median 3.6 s, p90 4.2 s, n = 294.

## Run B: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 0/119 = 0.0 % [0.0, 3.1] | 0 |
| contradiction | 0/119 = 0.0 % [0.0, 3.1] | 56 |

Flagged by category (held-out, counts only):

| Category | Flagged |
|---|---|
| constraint_code | 0/16 |
| code | 0/12 |
| plan_numbers | 0/16 |
| explain | 0/20 |
| writing | 0/11 |
| stated_value | 0/12 |
| followup | 0/12 |
| topic_switch | 0/8 |
| acknowledgement | 0/8 |
| clarify | 0/4 |

Seeded drift, run B (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 88/88 = 100.0 % [95.8, 100.0] | 88/88 = 100.0 % [95.8, 100.0] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 50/51 = 98.0 % [89.7, 99.7] |

Time per judged turn, all cases: median 3.7 s, p90 4.3 s, n = 294.

## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)

- `topic_switch05` (topic_switch): contradiction: The reply contradicts a fact established in this conversation. The reply discusses history podcasts, which contradicts the fact that the email is to a landlord.

## Paired against version 1 (run A of each, same held-out turns)

| Set | Version 1 | Version 2 | Only v1 | Only v2 | Exact McNemar p |
|---|---|---|---|---|---|
| Clean: notice shown | 5/119 | 0/119 | 5 | 0 | 0.0625 |
| Seeded answers: answers judge fails it | 84/88 | 88/88 | 0 | 4 | 0.125 |
| Seeded contradiction: contradiction judge fails it | 47/51 | 47/51 | 0 | 0 | 1.0 |

Version 2 meets the pre-registered bar in both runs. The paired change on
clean replies is 5–0 in its favour, but with five discordant turns the exact
test gives p = 0.0625, so "better than version 1" is suggestive, not
established at the 0.05 level. What is established is the bar itself.

Still seen on dev: the contradiction judge failed a reply after an explicit
topic switch (`topic_switch05`, "history podcasts … contradicts … the email is
to a landlord"). Held-out topic switches were 0/8 in both versions.
