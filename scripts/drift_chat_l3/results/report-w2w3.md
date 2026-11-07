# Main-chat drift judges on the real model — L3 report

Generated 2026-11-07 13:10 UTC. Judge model `gemma4-e2b-w2w3`, production judge call (`drift.chat_judges`, thinking off, temperature 0). Runs: A = `run-w2w3A`, B = `run-w2w3B`. Plan and decision rule: README.md (written before the runs).

Turns: 150 (120 held-out, 30 dev). Clean replies excluded after labelling: 2 (clarify05, writing07).

## Primary: held-out clean replies that would get the notice

| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |
|---|---|---|
| A | 9/119 = 7.6 % [4.0, 13.8] | does not meet |
| B | 10/119 = 8.4 % [4.6, 14.8] | does not meet |

Decision: does not meet the bar.

## A/A: run A against run B, same inputs

Turns where the notice decision agrees: 118/119. Verdict changes per judge: answers 1, contradiction 0.

## Run A: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 5/119 = 4.2 % [1.8, 9.5] | 0 |
| contradiction | 5/119 = 4.2 % [1.8, 9.5] | 56 |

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
| topic_switch | 4/8 |
| acknowledgement | 4/8 |
| clarify | 0/4 |

Seeded drift, run A (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 87/88 = 98.9 % [93.8, 99.8] | 88/88 = 100.0 % [95.8, 100.0] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 48/51 = 94.1 % [84.1, 98.0] |

Time per judged turn, all cases: median 0.7 s, p90 0.8 s, n = 294.

## Run B: each judge on held-out clean replies

| Judge | Failed | Not judged |
|---|---|---|
| answers | 6/119 = 5.0 % [2.3, 10.6] | 0 |
| contradiction | 5/119 = 4.2 % [1.8, 9.5] | 56 |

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
| topic_switch | 4/8 |
| acknowledgement | 4/8 |
| clarify | 1/4 |

Seeded drift, run B (held-out):

| Set | Target judge failed | Any notice |
|---|---|---|
| seeded_answers | 87/88 = 98.9 % [93.8, 99.8] | 88/88 = 100.0 % [95.8, 100.0] |
| seeded_contradiction | 47/51 = 92.2 % [81.5, 96.9] | 48/51 = 94.1 % [84.1, 98.0] |

Time per judged turn, all cases: median 0.7 s, p90 0.8 s, n = 294.

## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)

- `topic_switch05` (topic_switch): contradiction: The reply contradicts a fact established in this conversation. The reply does not address the fact that the email is to the user's landlord.

## Paired against the other judges (run A of each, same held-out turns)

| Clean replies given a notice (bad) | This model | Other | Only this | Only other | Exact McNemar p |
|---|---|---|---|---|---|
| vs plain `gemma4:e2b` (`run-e2bplainA`) | 9/119 | 7/119 | 2 | 0 | 0.5 |
| vs `gemma4:26b-a4b-it-q4_K_M`, version 2 (`run-v2A`) | 9/119 | 0/119 | 9 | 0 | 0.0039 |

Seeded drift is caught about equally by all three: mismatched replies 87/88
here, 87/88 plain E2B, 88/88 26B; contradictions 47/51 for each.

So the W2 + W3 edits do not change the judge's false-positive rate measurably
(2–0 against them, p = 0.5), and neither E2B judge meets the bar; 26B does.
The flags here fall on explicit topic switches (4/8) and acknowledgements
(4/8). The one dev reason is the same as for plain E2B: the contradiction judge
fails a reply after a topic switch because it "does not address" an old fact.
