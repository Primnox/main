# Primnox V2: build plan (frozen after cross-check)

This revision folds in the cross-check review. Companion documents:
- `PRIMNOX_DISCOVERY.md`: Discovery engine.
- `research/e2b/JARVIS_SPEC.md`: behaviour spec.
- `research/e2b/README.md`: all measurements.

## 0. Scopes (kept separate so V2's definition of done stays intact)

| Scope | Contents | Status |
|---|---|---|
| **V2 Core** | memory, world model, code intelligence, retrieval, E2B decisions, execution state, security, reliable actions | **building now** |
| **V2+ / JARVIS** | awareness, always-listening voice, continuous perception, proactive behaviour, background autonomy, cross-device, phone | after V2 Core gates pass (the original V2 documents exclude these from V2) |
| **Discovery** | research loop, experiments, maths, search, knowledge graph, gated self-improvement | parallel CPU-first track (`PRIMNOX_DISCOVERY.md`) |

## 1. Frozen decisions

| Decision | Final position |
|---|---|
| Reasoning / generative model | **Gemma 4 E2B only** |
| Other neural components | one small sentence encoder for retrieval, which is not a language model. Benchmarked against SQLite FTS5 / BM25, used only where it beats it. |
| Training | **none:** no fine-tuning, LoRA, gradient descent or optimiser |
| Weight-space programming | deterministic, closed-form parameter interventions on an isolated runtime copy, stored as reproducible recipes (§7) |
| Original weights | immutable, SHA-256 verified before and after every session |
| Source of truth | deterministic application code: task state, dates, permissions, execution results |
| Memory | E2B-assisted, evidence-backed, with abstention (§4) |
| Execution | capability-based. The model requests; Primnox decides. |
| Personality | **persona-lite**, rendered from verified results only (§6) |
| Research | E2B hypotheses plus deterministic tools (SymPy, Z3, Lean 4 checker, NumPy / SciPy / JAX) |
| Cloud | **excluded from the core programme.** A future external provider would be a separately labelled capability, never a hidden dependency. |
| Storage | SQLite for metadata, events, task state, audit, FTS5 and the vector index; large blobs on an encrypted filesystem with stable artifact IDs |
| Deployment | local-first, desktop first (RX 9060 XT 16 GB, 32 GB RAM) |
| Reference baselines | the 500M head, the 9B verifier and the rules are **comparison baselines in experiments only, never deployed** |
| Example data for edits | **synthetic, hand-written examples first.** Anonymised memory-repo examples are a later, separately measured variant. Personal memory data is never the default source. |

## 2. Evidence base: what each result does and does not show

| Result | Counts | Status |
|---|---|---|
| GSM8K step-by-step, 768 tokens | 87/96 = 0.906 | descriptive baseline |
| Long-context retrieval without injection | 100 % at 20 / 60 / 120 filler sentences (≤ 2.7k tokens); synthetic documents | descriptive; distribution-limited |
| **W2** (rank-1 edit, layer 34, β 0.5) | A1 tool use 14/29 = 0.48 [0.31–0.66] → 21/29 = 0.72 [0.54–0.85]; 7 gained / 0 lost; exact McNemar p = 0.0156; the other 6 behaviours identical | **confirmatory:** primary metric and selection rule fixed in advance, single test run. Templated items only; real-usage coverage is untested. |
| Neutral prompt vs persona | overall 0.72 → 0.92 (test); tool use 14/0 gained/lost; same direction on dev | **exploratory** (4 modes compared, no single pre-registered primary); replicated across two disjoint splits |
| Untrusted-data note | injection 11/15 → 15/15 (test), 12/15 → 15/15 (dev) | exploratory, replicated; needs broader adversarial testing |
| Objective restated (S2) | injected items 0.64 → 1.00 (13/0, p = 0.00024, dev) | exploratory; one split |
| E1 / E2 / E3 | null or harmful; E3 gamed its log-probability fitness | negative results, kept |
| **W3** (rank-1 edit, layer 33, β 4) | wrong claims corrected 7/46 → 20/46; 13 gained / 0 lost; exact McNemar p = 0.00024; true claims 46/46 → 43/46 (3 reflexive "nah"); A-suite 5 gained / 0 lost | **confirmatory** (pre-registered, single test run). Templated claims only; A7 free-form myths unchanged (4/6) |

**Statistics rules from now on:**
1. Every experiment pre-registers its primary metric, primary comparison, evaluation sample, statistical test and stopping rule.
2. Confirmatory and exploratory results are reported separately.
3. Effect sizes, counts and confidence intervals always appear alongside p-values.
4. Multiple comparisons within a family are Holm-corrected.

## 3. E2B intelligence layer

| Mode | Use | What has to be measured before relying on it |
|---|---|---|
| **Score** (one forward pass, option probabilities) | memory relations, keep / skip, statement kind, folder, notify / silent, addressee | **Calibration is not free:** accuracy, reliability curves / ECE on held-out data, confidence vs correctness, abstention rate, sensitivity to paraphrasing. Thresholds are set on calibration data, never assumed. (E2B was measured to be confidently wrong at −10 to −20 nats.) |
| **Generate** | replies, native tool calls, plans, extraction | per-task suites (A-suite, extraction F1) |
| **Programmed variants** | the base model plus recipe-defined edits (W2, …), each a named variant in the model registry | the recipe's own evaluation (§7) |
| **Stable-prefix reuse** | immutable instructions → persona config → stable identity facts, as one reusable prefix | measured on the chosen backend: reuse rate, startup time, memory, invalidation |

Stable-prefix reuse, in detail:
- **Never** in the reused prefix: dynamic memory and task state. They are appended after it and stay independently updateable.
- Size for E2B specifically: 15 KV-owning layers × 1 KV head × (12 × 256 + 3 × 512) dims × K + V × 4 bytes = **36,864 B/token in f32** (half in bf16). This follows from E2B's KV sharing and is not a general Gemma 4 figure.
- In-process prefix reuse and reloading a cache across app restarts are different features. The second needs serialisation plus a model, tokenizer and backend version check, so it is measured separately.

## 4. Memory (Primnox/Memory-system, E2B in place of the 500M head)

**Write path,** for every message, independent of the chat reply:

1. **Extract** statements.
   - Store **both** the exact original text and a normalised interpretation, plus source location, entity, timestamp, confidence, and explicit-vs-inferred.
   - A rumour stays a rumour however cleanly it extracts.
2. **Classify kind:** fact / plan / quote / joke / rumour / correction. Also keep / skip. Directive-like text is rejected in code, as today.
3. **Resolve entity and scope:** who it is about, and which folder or project.
4. **Retrieve candidates as a union:**
   - semantic similarity;
   - exact entity match;
   - folder / project match;
   - temporal overlap;
   - lexical (FTS5) match;
   - known contradiction links.

   Then deduplicate and cap the final set.
5. **Decide the relation:** replaces / adds_detail / another_value / other_person / unrelated, **or UNCERTAIN**.
6. **Resolve:** UNCERTAIN keeps both statements in code, pending stronger evidence. Memory is never silently corrupted.
7. **Store or retire** with provenance. The decision log goes to `memory_verifications`.

**Read path:**
- the live-facts block, safety-critical facts first;
- `recall_memory` with `when` only for past questions;
- `when.py` does the calendar;
- retired facts answer history questions only.

**Gates.** Frozen blind sets, settings fixed on dev, scored once, totals only. Switch = match the 500M baseline; beat = outside its seed spread.

| Decision | 500M baseline | Switch | Beat |
|---|---|---|---|
| Changes noticed, blind v2 (112) | 98–105 (best 104, 0 mistaken) | ≥ 104 | ≥ 108 with **0** false retirements |
| Right fact first / top 3 (171 questions) | 86.5–88.9 % / 97.7 % | ≥ 88.9 % / 97.7 % | ≥ 92 % / 99 % |
| Which folder, blind / open | 66.7 % / 65.0–66.5 % | ≥ 67 % | ≥ 75 % |
| Who it is about | 82.3–83.2 % | ≥ 83 % | ≥ 90 % |
| Kind of statement (all-"fact" baseline 80.3 %) | 86.8–88.0 % | ≥ 88 % | ≥ 92 % |
| Asks when it should (31 cases) | 11 or 18 right | ≥ 18, ≤ 31 asks | ≥ 25, ≤ 31 asks |
| `recall_memory` time arguments | 1/36 wrong, 15/15 past dated | 0/36, 15/15 | same |
| LongMemEval knowledge updates | 0.75–0.78 (cloud 0.80) | ≥ 0.78 | ≥ 0.82 |

The 112-change test always reports these separately:
- detection recall;
- false retirements;
- wrong-successor updates;
- correct retirements;
- historical-retrieval correctness;
- UNCERTAIN rate and its eventual outcome.

**If a gate is missed** after prompts, context, think-on-hard-cases and targeted edits, that decision stays in **deterministic code**.

## 5. Agency

- **Capabilities** are typed operations: inputs, permissions, risk, reversible. The model requests one; the runtime checks permission, executes, verifies and records the result in durable task state.
- **Risk is set by impact and reversibility,** not by operation type:
  - read a file: low;
  - edit a project file: medium (reversible through versioning);
  - delete data or send an external message: high (confirmation required).
- **Untrusted content:** every tool, web or file result is wrapped as data with the user's request restated (measured 0.73 → 1.00).
- The partial-failure, crash-recovery, permission and untrusted-content cases in the IRL specification become **regression tests**. Those documents are needed in the repo for M0.

## 6. Personality: persona-lite with verified rendering

1. **Neutral core turn:** interpret the request, request capabilities, produce a structured result.
2. **Runtime:** permission → execute → verify.
3. **Render:** E2B turns the *verified* outcome into Primnox's voice.

The persona-lite profile:
- casual, humorous when appropriate, lightly sarcastic when the situation allows;
- never overconfident;
- never bends a fact to fit the persona;
- never claims an action that has no verified success.

The renderer step is **only used when it pays.** Plain informational replies may skip it. Its latency and reliability cost is benchmarked before it becomes mandatory.

## 7. Weight-space programming: recipes and audit

Every edit is a recipe, never a saved modified checkpoint:

```
recipe: name, base model SHA-256 (per array, from the manifest), exact tensor names, original shapes and dtypes,
        algorithm (e.g. rank1_kv_write), parameters (layer, beta, k/u vectors or how to recompute them),
        example set used (synthetic, versioned), resulting tensor SHA-256s, evaluation report ID
```

**Session audit:**
- originals hashed before and after the session;
- after applying a recipe, every tensor is compared with the original, and the run **fails** if any tensor outside the recipe's list differs;
- the result hashes are logged.

Methods (no training):
- rank-1 key → value writes;
- direction projection or removal;
- neuron scaling;
- gradient-free search over a few recipe parameters, with **accuracy** as the objective. E3 showed log-probability fitness can be gamed.

## 8. Risks

| Risk | Mitigation |
|---|---|
| E2B memory decisions underperform | gates; deterministic fallback |
| Weight edits cause hidden regressions | tensor-level audit; full regression suites on every recipe |
| Miscalibrated confidence | held-out calibration; abstention (UNCERTAIN) |
| Memory write path too expensive | measure cost per message; batch candidates in one score pass |
| Search games metrics | hidden evaluators; independent validity checks; proxy-divergence alarm |
| Persona compromises truth | verified-result-only rendering |
| Model crash mid-task | durable execution state; recovery tests |
| Malicious inputs (research or tools) | sandboxing, restricted network, resource limits |
| SQLite load | separate indexes, WAL mode, retention, measured query latency |
| GPU scarcity (Kaggle 30 h/week, 2 sessions) | CPU-first discovery; bounded GPU experiments |
| Small, templated test sets | grow sets per behaviour; report CIs; label coverage limits |

## 9. Milestones and order

| Order | Milestone | Depends on | Exit gate |
|---|---|---|---|
| 1 | **M0** foundation: map existing Primnox to this architecture, a shared **experiment runner** (IDs, immutable configs, baseline refs, dataset versions, seeds, budgets, logs, metrics, manifests), regression harness, recipe store with audit | – | implementation map + baseline report; the runner runs one existing E2B suite end to end |
| 2 | **M1** E2B memory decisions | M0 | §4 gates, or a documented fallback per decision |
| 2′ | **M2** reliable actions + persona-lite | M0 (overlaps M1) | 0 fake actions; injection ≥ 0.95 on a broader adversarial set; A-suite ≥ 0.92 with persona-lite |
| 2″ | **D0** discovery loop on bin packing | M0's runner | `PRIMNOX_DISCOVERY.md` §11 |
| 3 | **M3** memory types + consolidation | M1 | project questions answered from maintained state |
| 4 | D1–D3 experiment library, search, maths | D0 | Discovery gates |
| 5 | **V2+:** M4 awareness → M5 voice → M6 autonomy → M7 phone | V2 Core | gates in the earlier draft, re-baselined then |
| 6 | D4–D6 knowledge graph, self-improvement, cross-domain | D1–D3 | Discovery gates |

**M1 and D0 are allowed to fail.**
- If E2B misses the memory gates, deterministic decisions remain.
- If D0 finds no improvement over established heuristics, that is a valid, reported result.
