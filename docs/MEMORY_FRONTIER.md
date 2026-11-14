# Memory decisions on frontier models: results so far

Status: **partial**. Exploratory only. Nothing is wired into the app.

## What was run

The memory agent (`backend/primnox2/memory/agent.py`, folder/slot tool calls, code-checked, deterministic rules as fallback) was run through the cloud path on blind v2 (12 people, 309 statements, 112 updates, 171 answerable questions), `--query oracle --load chat`.

- Blind v2 has already been seen, so every number here is **exploratory**. No claim of beating a baseline is made. That needs a fresh blind set written from the spec by agents that never saw the code, independently audited and SHA-256 frozen before the first run. None exists yet.
- Models: `free/deepseek-v4-pro-0813` and `free/gpt-6-luna`, both through the APInex gateway (`https://api.apinex.bond/v1`, free plan, 15 rpm). The gateway injects a hidden ~355-token system prompt, so these are their own arm.
- Prompt version: the git commit of `agent.py` (no version string exists). Runs: 1 per model, single seed.
- Baseline in the comparison: `test_v2/final_oracle.json`, the rules and local-9B era. It is **not** the 500M head. The 500M numbers in the gate table come from the Memory-system repo, which is not attached to this session, so the model-versus-500M comparison is not made.
- No Claude arm: scripts here cannot call Claude (the session authenticates Anthropic hosts itself and no key can be stored), and APInex's Claude models are paid.

## Results

DeepSeek V4 Pro, all 12 scenarios, 0 failed saves:

| | Baseline | DeepSeek V4 Pro |
|---|---|---|
| Changes noticed (of 112) | 62 | 88 |
| Wrong retirements | 12 of 81 predicted | 11 of 104 predicted |
| Right fact first (171) | 59.1% [52–66] | 73.7% [67–80] |
| Right fact in top 3 | 71.9% [65–78] | 83.0% [77–88] |

Paired exact McNemar on right-fact-first: 33 only-model vs 8 only-baseline, p=0.0001. Current-fact questions p=0.0025; past p=0.34; multi p=0.06.

GPT-6 Luna, **8 of 12 scenarios** (0–4, 6–8; 0 failed saves). Scenarios 5, 9, 10 and 11 are contaminated (a gateway 502 on 5, then the APInex daily free-token cap, 402, on 9–11, so the agent fell back to the rules). Their files are kept in `contaminated/` and are not scored. Same 8 scenarios for all three arms (116 answerable questions, 75 changes):

| | Baseline | DeepSeek | Luna |
|---|---|---|---|
| Changes noticed (of 75) | 43 | 63 | 59 |
| Wrong retirements | 5 of 51 | 6 of 73 | 7 of 72 |
| Right fact first (116) | 60.3% [51–69] | 74.1% [65–81] | 74.1% [65–81] |
| Top 3 | 73.3% [65–80] | 81.9% [74–88] | 81.9% [74–88] |

McNemar, right-fact-first: baseline vs DeepSeek p=0.0037; baseline vs Luna p=0.0070; DeepSeek vs Luna p=1.0 (3 vs 3).

## Cost and latency per save

- DeepSeek V4 Pro: 308 saves, 3.35M tokens in, 75k out, 16.0 s per save, about 10.9k tokens in per save. $0 on the free plan.
- Luna: 202 saves, 2.38M in, 53k out, 17.3 s per save. $0.
- Latency includes the pacing (`PRIMNOX2_MEMORY_CLOUD_MIN_INTERVAL_S=4.2`, ~4 requests per save) needed for the 15 rpm limit; on a paid key it would be lower.

## Gates

| Gate | Switch | Result |
|---|---|---|
| Changes noticed, blind v2 (112) | ≥104 | **Missed**: 88 (DeepSeek). Luna is on track to miss too (59 of 75 on 8 scenarios). |
| Right fact first / top 3 | ≥88.9% / 97.7% | **Missed**: 73.7% / 83.0%. The baseline here is not the 500M head, so this is not a like-for-like check. |
| recall_memory time args (`--query model`) | 0/36 wrong | **Not run.** |
| Folder, who, kind | various | **Blocked**: need the Memory-system repo (`add_repo` was denied). |
| Asks when it should (31) | ≥18 | **Blocked**, same reason. |
| LongMemEval knowledge updates | ≥0.78 | **Blocked**, same reason. |

No gate is met, so **nothing is wired into the app behind a setting**. The decisions stay in code. The cloud path in `agent.py` (opt-in through `PRIMNOX2_MEMORY_AGENT_MODEL="omniroute:<model>"`, rate-limit backoff, token accounting, deterministic fallback) was already merged as infrastructure; it is off by default.

## What this does and does not show

- Both free frontier models clearly beat the old rules baseline on the questions (exploratory, paired p<0.01). Past-fact and multi-fact questions did not show a significant gain.
- Neither comes near the switch gates, which are calibrated to the 500M head. The accurate statement is "better than the old baseline, not shown to match the 500M head".
- The two providers are statistically indistinguishable on 8 scenarios. The sample is small and not a confirmatory test.

## Still open

1. Rerun Luna scenarios 5, 9, 10, 11 (APInex now asks for a daily check-in at https://apinex.bond/overview before free models work; this needs the owner).
2. `--query model` run for recall_memory time args.
3. A Claude arm.
4. Attach Memory-system to score the folder, who, kind, ask and LongMemEval gates and to compare with the 500M head.
5. A fresh blind set for any confirmatory claim.

Raw data: `scripts/blind_memory/results/test_v2_frontier/` (`deepseekv4pro.json`, `luna_NN.json`, `luna_8of12.json`, per-scenario logs).
