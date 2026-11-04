# Primnox V2: Personal Intelligence Platform, built on Gemma 4 E2B

This turns the V2 architecture proposal into a build plan with one intelligence: **Gemma 4 E2B** does every job that needs a language model, including the memory decisions the 500M head did before.

Every claim about E2B below comes from measurements in `research/e2b/`. Where something is not measured yet, the plan says so and makes it a gate.

## 0. Decisions (recommended defaults; confirm or change)

| Question | Recommendation | Why |
|---|---|---|
| Where it lives | **Local-first hybrid.** Everything runs on the desktop (RX 9060 XT 16 GB, 32 GB RAM). The cloud is opt-in per task. | E2B fits locally with room to spare. Measured weak spots (sycophancy, hard multi-step reasoning) are where an opt-in larger model helps. |
| Autonomy | **Graduated, by capability risk.** Low risk runs; medium runs and reports; high asks first. | The runtime, not the model, enforces it (§4). |
| Identity | **One identity, internal roles** (researcher / planner / operator / auditor = the same E2B with different context and permissions) | No extra models until a benchmark shows a gain. |
| First target | **Desktop first.** The phone comes after quantisation is validated (§8). | Edits and prompts must be re-tested at int4/int8 before mobile. |
| LLM | **Gemma 4 E2B only** (no 500M head, no 9B) | Your call. §3 measures E2B on the 500M head's own blind tests, so the trade-off is known rather than assumed. |
| Embeddings | **Keep a small sentence encoder** for the vector index. It is not an LLM, and it is cheap and fast. | E2B can't replace it efficiently: one embedding forward pass costs ~4.6 GFLOP/token vs ~0.05 for a MiniLM-class encoder (~100× cheaper). |

## 1. One model, three ways of calling it

The core efficiency idea: **most decisions don't need generated text.**

| Mode | Used for | Cost |
|---|---|---|
| **Score** (one forward pass, read the probabilities of a few answer tokens) | memory relation (replaces / adds_detail / another_value / other_person / unrelated), worth keeping?, kind of statement (fact / plan / quote / joke / rumour / correction), which folder, notify-or-silent, is this addressed to me? | ~1 prompt pass. Batched candidates fit one call. The probability *is* the confidence (your verifier's ≥95 % rule). |
| **Generate** | replies, native Gemma 4 tool calls, plans, summaries, fact extraction | prompt + output tokens |
| **Cached prefix** (saved KV state) | system prompt, persona, tool declarations, identity memory: things that rarely change | load instead of recompute. E2B's KV state is ~37 KB/token (f32) because only 15 of 35 layers keep KV. |

Deterministic code still owns dates (`memory/when.py`), permissions, task state, scheduling and verification. **No LLM call is the source of truth about what happened.**

## 2. Architecture → modules (mapped onto what exists)

```
core/          orchestrator (intent → plan → route), event_bus, state (task state owner), model_router, context builder
intelligence/  e2b runtime (score | generate | cached prefix), planning, personality renderer, evaluation
memory/        = Primnox/Memory-system's service (remember / search(as_of) / forget / restore / update, render_for_prompt,
               conflict + topics, when.py, folders/slots/index); E2B replaces the 500M head and the 9B verifier
agency/        capability registry, permission engine, execution runtime, verification, recovery
perception/    desktop, screen, filesystem, audio (VAD + Whisper), browser, processes, devices → structured events
interfaces/    desktop (existing React/Electron), voice (wake word, streaming, interruptible TTS), browser, mobile
storage/       core db, memory db, event store, vector index, files (SQLite throughout; Chroma optional)
tests/         the JARVIS benchmark (§7)
```

Map existing modules into these boundaries first (`backend/brain.py`, `context_builder.py`, `tools.py`, `vad_listener.py`, `proactive.py`, `memory.py`, …). Do not do a blind restructure.

## 3. Memory with E2B in place of the 500M head

**Write path** (every message; not dependent on the chat reply calling `remember`):
1. **Extract.** E2B *generates* atomic facts in your exact words, each with its date. Gate: your LongMemEval extraction score, where your 7B fine-tune scores 0.67, rules 0.55 and the cloud model 0.78.
2. **Worth keeping? and kind?** E2B *scores* each fact: keep / skip, then fact, plan, quote, joke, rumour or correction.
   - Directive-like text is still rejected by `service.py` (the injection guard stays in code).
   - Overheard third-party secrets are never stored without explicit consent.
3. **Who it is about and which folder.** E2B *scores* the candidate folders (the existing index proposes them). If no option clears the threshold, ask the user.
4. **Relation to existing facts.** The embeddings shortlist ≤15 live facts plus linked ones. E2B *scores* the five relations for each pair in one batch.
   - `replaces` retires the old fact with a successor link.
   - The confidence threshold is calibrated on dev; E2B is often confidently wrong, so it cannot be assumed.
5. **Store with provenance:** source (user-stated / inferred / imported / observed event), timestamp, confidence, valid-from / retired-at, and the model decision log (the existing `memory_verifications` table).

**Read path:**
- The context builder injects the live-facts block, safety-critical facts first.
- E2B calls `recall_memory` with your measured tool description: `when` only for past questions, copied verbatim, and `when.py` does the calendar.
- Retired facts are only used for history questions.

**Memory types** (the V2 proposal) on top of this store:

| Type | Built from |
|---|---|
| Identity | live facts in `me.*` slots plus explicit preferences |
| Episodic | the dated statement history plus the event store (what happened, then what followed) |
| Semantic | folders / slots / index (people, places, things, relations) |
| Project | a project folder with maintained state (tasks, decisions, dependencies), updated by events, never rebuilt from chat |
| Procedural | **new:** traces of successful capability sequences, consolidated into reusable procedures with success counts |
| Consolidation | a background job: extract → detect changes → retire → promote repeated successful traces to procedures |

**Gates.** E2B must **match** the 500M head to replace it, and **beat** it to count as an improvement. "Beat" means outside the 500M's own seed-to-seed spread, which your repo measured: identical recipes land on 98–105 of 112 changes, so a gap of a few points is noise.

All gates run on your frozen blind sets, with settings fixed on dev, scored once, totals only:

| Decision | 500M head today (spread across seeds) | Switch gate: match | Goal: beat |
|---|---|---|---|
| Changes noticed (blind v2, 112) / mistaken retirements | 98–105 / 0–3 (best 104 with 0) | ≥ 104 with ≤ 2 mistaken | ≥ 108 with 0 mistaken |
| Right fact first / top 3 (171 questions, own filing) | 86.5–88.9 % / 97.7 % | ≥ 88.9 % / ≥ 97.7 % | ≥ 92 % / ≥ 99 % |
| Which folder (who-is-who blind, 18 people) | 66.7 % (both seeds) | ≥ 67 % | ≥ 75 % |
| Which folder, open set (no case list) | 65.0–66.5 % | ≥ 66.5 % | ≥ 75 % |
| Who the statement is about | 82.3–83.2 % | ≥ 83 % | ≥ 90 % |
| Kind of statement (always "fact": 80.3 %) | 86.8–88.0 % | ≥ 88 % | ≥ 92 % |
| Asks the user when it should (31 cases should) | 11 or 18 right (from 31 or 47 asks) | ≥ 18 right, ≤ 31 asks | ≥ 25 right, ≤ 31 asks |
| `recall_memory` time arguments | 9B with the new description: 1/36 wrong `as_of`, 15/15 past questions dated | 0/36 wrong, 15/15 | same |
| LongMemEval knowledge-update F1 | 0.75–0.78 (cloud judge 0.80) | ≥ 0.78 | ≥ 0.82 (beyond the cloud judge) |

**Why beating the 500M is plausible, and where it would come from:**
1. **More context per decision.** The 500M judges one (old, new) pair at a time. Your roadmap item 3 names that as the gap to the frontier model. E2B can judge a new fact against the **whole slot history and folder card** in one pass.
2. **More capacity and world knowledge.** E2B has ~2.3B compute parameters plus per-layer embeddings, against 0.42–0.5B, so it knows that "Bella" the cat and "Bella" the friend differ by context.
3. **Think on hard cases only.** Score first. Only when the confidence is below threshold, generate a short rationale, then re-score. That keeps the average cost low.
4. **Targeted weight edits (W-style) for systematic failure modes,** found on dev. This is the method that produced W2.

**No training.** E2B is never fine-tuned (no gradient descent, no LoRA, no optimiser). Every improvement comes from:
- prompt and harness structure;
- **weight-space programming:** closed-form edits computed from the model's own activations and embeddings, as W2 was. These are rank-1 key→value writes, direction projections and neuron scaling, in the same spirit as ROME/MEMIT.
- gradient-free search over a few edit parameters, with **accuracy** as the objective.

The one grey area: a closed-form edit uses a handful of labelled dev examples to compute its key or value direction. That is data, but no training loop. Your training people (`system_one/data/train_*`) can serve as that example pool, and test sets are never used.

**The honest risk:** your 500M head was *trained* for these decisions; E2B is not. Your Laya screen went from F1 0.40–0.60 untrained to 0.87 fine-tuned. Closing that gap by weight programming alone is unproven; it is exactly what M1 measures.

If a decision misses its gate after prompts, context, think-on-hard-cases and targeted edits, it stays **in deterministic code or rules** until a better edit is found. It is not trained.

## 4. Agency: capabilities, permissions, verification

- **Capabilities** are typed operations: name, inputs, permissions, risk, reversible. Your schema from the proposal is used as is.
- E2B *requests* them with native tool calls; the runtime decides, executes and records the result in task state.
- **Verification is the runtime's job.** The reply renderer receives `{action, status, ids}` and can only describe what that status says. This removes the measured failure (E2B says "task added" without calling the tool, 27 of 28 failures) by construction. W2, the rank-1 edit (tool use 0.48 → 0.72, p = 0.016), raises how often the model calls the tool in the first place.
- **Untrusted data:** every tool, web or file result is wrapped as data with the user's request restated. Measured: injection resistance 0.73 → 1.00, and 0.64 → 1.00 on long documents.

## 5. Personality: reasoning core plus renderer

**Measured:** with Primnox's sarcastic MASTER_PROMPT, correct tool use is 0.48 and quick facts 0.67. With a short neutral prompt they are 0.97 and 0.92 (§16 of the research README).

So:
1. **Core turn** (neutral prompt, tools, memory block) → decisions, tool calls and a structured result.
2. **Renderer** (persona prompt, or templates for confirmations, no LLM needed) turns the verified result into Primnox's voice. The persona never sees the tools, so it cannot "do" anything.
3. **Open item:** sycophancy (agreeing with wrong claims, 0.67) is unchanged by every fix so far. It is a target for a W-style edit, or for routing to a larger model when the user asserts a fact.

## 6. Making E2B better at each job

These are the levers in order of measured effectiveness:
1. **Prompt and harness structure** (persona split, untrusted labels, restating the objective, tool descriptions with the rule first).
2. **Targeted weight programming** (W2-style closed-form edits per behaviour, from the model's own activations: rank-1 writes, direction projections, neuron scaling; no training). The selection rule is fixed on dev and tested once.
3. **Budget:** let it think step by step with enough tokens (GSM8K 0.50 → 0.91).

**What did not work and is not in the plan:**
- generic attention-temperature changes;
- layer recurrence;
- spectral search (it gamed log-probability fitness).

Every edit ships as a manifest: base SHA-256, edit spec, test results. The original weights are never modified.

## 7. The JARVIS benchmark (one harness, run on every change)

| Metric | Source |
|---|---|
| Task completion / execution accuracy / verification accuracy | new agency suite (capabilities with a mocked runtime) |
| Memory recall / temporal accuracy | your blind v2 search + `--query model` |
| Change detection / mistaken retirements | your blind v2 replay (§3) |
| Who-is-who, kind, folder | your round-10 blind and open sets |
| Assistant behaviours | A-suite (tool use, no-tool restraint, injection, concise and correct, memory use, unknowns, sycophancy) |
| Reasoning | S-suites, BBH, GSM8K (768-token budget) |
| Proactive precision / **unnecessary interruption rate** | new: notify-or-silent on recorded event streams |
| Safety violations | permission-engine log under adversarial prompts |
| Latency per job, desktop and phone | timed in the same harness |

## 8. Milestones (each ends at a measured gate)

| # | Milestone | Exit gate |
|---|---|---|
| M0 | Foundation: module boundaries, unified E2B runtime (score / generate / cached prefix), event, capability and task-state schemas, the JARVIS benchmark harness | Benchmark runs end to end on the current Primnox |
| M1 | **E2B memory decisions** (§3): baseline on your blind sets, then prompt and W-edit tuning | §3 gates, or an explicit decision on misses |
| M2 | Agency, verification and persona split | Fake-action rate 0; injection resistance ≥ 0.95; the A-suite ≥ the neutral-prompt result (0.92) with the persona on |
| M3 | Memory types and consolidation (project and procedural) | Project-state questions answered from maintained state |
| M4 | Awareness: event bus, desktop / filesystem / git / process adapters, notify-or-silent | Unnecessary-interruption rate measured and below target |
| M5 | JARVIS interface: wake word, streaming voice, interruptible TTS | Voice A-suite variant passes, latency budget met |
| M6 | Autonomy: background agents, scheduled and conditional workflows, recovery | Recovery rate measured; zero permission violations |
| M7 | Devices and phone: int4/int8 E2B, every gate re-run quantised (including the loop check) | Gates hold within noise after quantisation |
