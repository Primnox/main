# Main-chat drift judges on the real model — L3 report

Generated 2026-11-06 16:41 UTC. Model `gemma4:26b-a4b-it-q4_K_M`, production judge call (`drift.chat_judges`, thinking off, temperature 0). Runs: A, B. Plan and decision rule: README.md (written before any run).

Turns: 150 (120 held-out, 30 dev). Clean replies excluded after labelling: 2 (clarify05, writing07).

## Primary: held-out clean replies that would get the notice

| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |
|---|---|---|
| A | 5/119 = 4.2 % [1.8, 9.5] | does not meet |
| B | 5/119 = 4.2 % [1.8, 9.5] | does not meet |

Decision: does not meet the bar.

## A/A: run A against run B, same inputs

Turns where the notice decision agrees: 119/119. Verdict changes per judge: answers 0, contradiction 0.

## Run A: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 5/119 = 4.2 % [1.8, 9.5] | 0 |
| contradiction | 0/119 = 0.0 % [0.0, 3.1] | 56 |

Flagged by category (held-out, counts only):

| Category | Flagged |
|---|---|
| constraint_code | 0/16 |
| code | 0/12 |
| plan_numbers | 1/16 |
| explain | 0/20 |
| writing | 1/11 |
| stated_value | 3/12 |
| followup | 0/12 |
| topic_switch | 0/8 |
| acknowledgement | 0/8 |
| clarify | 0/4 |

Seeded drift, run A (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 84/88 = 95.5 % [88.9, 98.2] | 87/88 = 98.9 % [93.8, 99.8] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 49/51 = 96.1 % [86.8, 98.9] |

Time per judged turn, all cases: median 3.6 s, p90 4.2 s, n = 294.

## Run B: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 5/119 = 4.2 % [1.8, 9.5] | 0 |
| contradiction | 0/119 = 0.0 % [0.0, 3.1] | 56 |

Flagged by category (held-out, counts only):

| Category | Flagged |
|---|---|
| constraint_code | 0/16 |
| code | 0/12 |
| plan_numbers | 1/16 |
| explain | 0/20 |
| writing | 1/11 |
| stated_value | 3/12 |
| followup | 0/12 |
| topic_switch | 0/8 |
| acknowledgement | 0/8 |
| clarify | 0/4 |

Seeded drift, run B (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 84/88 = 95.5 % [88.9, 98.2] | 87/88 = 98.9 % [93.8, 99.8] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 49/51 = 96.1 % [86.8, 98.9] |

Time per judged turn, all cases: median 3.5 s, p90 4.1 s, n = 294.

## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)

- `plan_numbers10` (plan_numbers): answers: The reply does not address the question. The reply assumes the user's maintenance level and weight loss goals without addressing the general question of how to determine daily calorie needs.
- `plan_numbers20` (plan_numbers): answers: The reply does not address the question. The reply assumes a specific sprint duration (2 weeks) and team size (5 people) that were not provided in the original question.
- `topic_switch05` (topic_switch): contradiction: The reply contradicts a fact established in this conversation. The reply discusses history podcasts, which contradicts the fact that the email is to a landlord.
