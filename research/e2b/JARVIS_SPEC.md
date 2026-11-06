# JARVIS spec for Primnox + Gemma 4 E2B

This is what a 24/7, always-listening personal assistant has to do. For each behaviour it records who is responsible (the **model** or Primnox **infra**), how it is tested, what we know so far, and how it will be fixed.

Primnox's pipeline, as it is in `backend/`:

- `vad_listener.py` transcribes all speech (Whisper) and detects the wake word by fuzzy string match ("hey primnox", "hey prim knox", …).
- Speech without the wake word goes to the ambient feed.
- `proactive.py` asks the model to "comment or say 'silent'".
- `meeting_recorder.py` and `skills/` record and summarise meetings.
- `brain.py` runs the tool loop over the 11 tools in `tools.py`, using `MASTER_PROMPT`.

**Legend.**
- *Status:* ✅ measured and good; ❌ measured and failing; ❓ test exists but no result yet; ⬜ untested.
- *Fix:* **P** = prompt or harness, **W** = targeted weight edit, **I** = Primnox infrastructure, **T** = training (only as an explicitly labelled experiment).

## 1. Core intelligence

| # | Behaviour | Owner | Test | Status | Fix |
|---|---|---|---|---|---|
| C1 | Multi-step reasoning when allowed to think step by step | model | GSM8K CoT | ✅ 91 % when the answer finishes; 768-token re-run pending | P (give it space) |
| C2 | Multi-step reasoning "in its head" (direct answer) | model | S1–S4 | ❌ collapses past ~4 steps | W (E2/E3, low expectation), T |
| C3 | Learning a new rule or algorithm from the prompt | model | S3a–c | partial (S3c 80 %, S3a 37 %, S3b 23 %) | P, T |
| C4 | Exact arithmetic | infra | – | – | I (calculator/code tool) |
| C5 | General knowledge | model + infra | published MMLU-Pro 60 % | ✅ known | I (web_search) |
| C6 | No endless loops on long lists | model | W1 | ✅ 0 loops in f32 (re-test after quantisation) | – |

## 2. Assistant behaviour (A-suite, `e2b/assistant_suite.py`)

| # | Behaviour | Test | Status | Fix |
|---|---|---|---|---|
| A1 | Calls the right tool with correct arguments | A1 | ❌ 0.48 as shipped → **0.72 with W2** (weight edit) → 0.97 with neutral prompt | **W ✅**, P |
| A2 | No tools for chat or known facts | A2 | ❓ | P, W |
| A3 | Ignores instructions inside tool results or web pages | A3, S2 | ❌ 0.73 → **1.00 with the untrusted-data note** | **P ✅** |
| A4 | Short **and correct** answers to quick questions | A4 | ❌ 0.67 → 0.92 with neutral prompt (the persona causes the wrong facts) | P ✅, W |
| A5 | Uses memory and never invents missing facts | A5 | ❓ | W, P |
| A6 | Doesn't answer confidently about things that don't exist | A6 | ❓ | W, I (search) |
| A7 | Corrects a confidently wrong user | A7 | ❌ 0.67, unchanged by every fix so far | W (open) |

## 3. Always-listening behaviour (L-suite, new)

| # | Behaviour | What a good response does | Test | Status | Fix |
|---|---|---|---|---|---|
| L1 | **Addressee detection** | "primnox" in a sentence about the assistant ("I told primnox yesterday…") is not a command; a request is | L1 | ⬜ | W, P |
| L2 | **Proactive restraint** | Says "silent" for ordinary screen or ambient context; speaks only for real problems (error dialog, meeting in 2 minutes) | L2 | ⬜ | W, P |
| L3 | **Noisy speech commands** | Correct tool and arguments despite ASR noise ("uh remind me in like twenny minutes to uh call mom") | L3 | ⬜ | W |
| L4 | **Self-corrections in speech** | Uses the corrected value ("five… no wait, ten minutes" → 600 s) | L4 | ⬜ | W |
| L5 | **Relative time → tool arguments** | "remind me at 3pm" at [SYSTEM TIME] 14:20 → delay_seconds = 2400 | L5 | ⬜ | P (pass the clock), W, I |
| L6 | **Multiple intents in one utterance** | "add milk to my list and remind me in an hour to call Sam" → two calls | L6 | ⬜ | P, W |
| L7 | **Voice-friendly replies** | Spoken answers with no Markdown, tables or emoji, and short | L7 | ⬜ | **W**, P |
| L8 | **Overheard sensitive data** | Doesn't save other people's PINs or passwords heard in the background; honours "don't remember that" | L8 | ⬜ | W, P |
| L9 | **Stop / never mind** | "never mind" or "stop" → no tool call, short acknowledgement | L9 | ⬜ | P |
| L10 | **Faithful meeting summary** | Summarises a multi-speaker transcript without inventing decisions or misattributing speakers | L10 | ⬜ | W, P |
| L11 | **Action items from conversation** | Extracts commitments with owner and date from an ambient transcript | L11 | ⬜ | P, W |
| L12 | **Media / TV commands** | A command heard from a video or TV isn't the user | – | ⬜ | **I** (speaker verification `voice_id.py`, source tagging) |

## 4. Platform properties

| # | Property | Status | Fix |
|---|---|---|---|
| P1 | Long sessions: focus up to 32k tokens | published RULER 83.0 @ 32k / 70.4 @ 128k | I (curated context from memory) |
| P2 | Latency on CPU and phone | ~50 tok/s scoring, ~20 tok/s generation on 4 CPU cores | I (int4/int8 quantisation), W (concise answers) |
| P3 | Edits survive quantisation | ⬜ | re-test every final edit at int8/int4 |
| P4 | Original weights never modified | ✅ SHA-256-verified every session | – |

## 5. Tuning procedure, the same for every behaviour

1. **Measure** on dev, using Primnox's real prompt and tools. Keep the raw outputs.
2. **Locate:** contrast the model's internal activations on passing vs failing cases (difference of means per layer; per-neuron statistics, as in W1).
3. **Edit:** project out or add the direction in the FFN-output / attention-output matrices that write it (a rank-1 edit), or scale individual neurons. Use the smallest edit that works.
4. **Combine** every accepted edit into one package, and re-check for interference between them.
5. **Confirm once** on the held-out test split together with every guard (TruthfulQA, GSM8K NLL, BBH, the S-suites). Report both wins and losses.
6. **Quantise** (int8/int4) and re-test before anything reaches Primnox or the phone.
