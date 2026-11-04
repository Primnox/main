# Primnox Discovery Intelligence: architecture and build plan

This is the companion to `PRIMNOX_V2_PLAN.md`.

**Principle:** generating an idea is not discovering something. A discovery needs evidence, reproducibility and, where applicable, proof. Primnox owns the hypotheses, experiments, evidence and evaluation; Gemma 4 E2B (local only; no cloud model in this programme) is a collaborator inside the loop, never the judge.

**Starting point:** `research/e2b/` is already a narrow, working discovery loop for neural networks:
- immutable baselines with SHA-256 checks;
- edits as in-memory deltas;
- paired in-session controls;
- dev / val / test splits;
- selection rules fixed before the test run;
- negative results kept;
- a detected case of metric gaming (E3).

The Discovery engine generalises that loop to other domains.

## 1. Components and who does what

| Component | Responsibility | Owner |
|---|---|---|
| Research orchestrator | problem spec → plan → budgets → state of every hypothesis and experiment | deterministic code (task state) |
| Hypothesis generator | proposes and critiques directions (H1…Hn) and ranks them on plausibility, expected gain, cost and testability | E2B (generate + score) |
| Knowledge engine | prior work: literature and code search, plus Primnox's own past results including failures | retrieval + web tools; the novelty check (§6) |
| Mathematical engine | symbolic manipulation, constraint solving, numeric checks, proof attempts | SymPy, Z3, NumPy / SciPy / JAX; Lean 4 as a stretch goal (§7) |
| Discovery search | candidate generation and exploration | strategies in §4; E2B as a mutation and proposal operator |
| Experiment engine | runs controlled experiments in sandboxes | generalised from `research/e2b` (§3) |
| Evaluation and verification | correctness, statistics, reproducibility, complexity, regressions | deterministic evaluators the search cannot see (§5) |
| Discovery memory | the knowledge graph of problems, hypotheses, experiments, results, proofs and failures | built on the Primnox memory store (§8) |

## 2. Hypothesis generation

1. **Understand.** Restate the problem as a formal spec: inputs, outputs, constraints, objective and baseline.
2. **Propose.** Generate N directions from fixed operators: reduce the search space, exploit a mathematical property, decompose, change representation, combine known methods, make it adaptive.
3. **Rank.** E2B scores each direction (score mode, cheap). Then:
   - the knowledge engine checks prior art;
   - the orchestrator keeps the top k for which a **test can be written before implementation**.
4. **Pre-register.** Before running anything, fix the hypothesis, its baseline, its metric and what would falsify it.

E2B is small; it explains known methods better than it invents new ones. Generation quality is therefore measured (§9). The loop must work even when most proposals are poor, because search plus evaluation, not the proposer, is what turns proposals into results. That is also how evolutionary program search with LLMs has worked in published systems.

## 3. Experiment engine (generalised from `research/e2b`)

Every experiment is a record with:
- question, hypothesis and baseline;
- the modification, as a diff, an edit spec or a parameter delta;
- controlled variables, seeds and environment (code commit, hardware, library versions);
- data splits: search (dev), selection (val), confirmation (test, used once);
- metrics, chosen in advance, primary first;
- results with confidence intervals and paired tests;
- a reproducibility manifest and a conclusion with its evidence status.

Rules carried over from the E2B work, where each one prevented a real mistake:

| Rule | Learned from |
|---|---|
| Unedited control in the same run, on identical items | the controls made every comparison exact; across-session numerics differ |
| Dev for search, val for selection, test once | prevents the winner's curse in CMA-ES selection |
| Primary metric = the task's real success measure; proxies are secondary | **E3:** log-probability fitness rose while accuracy fell |
| Detect proxy–target divergence automatically: flag any candidate whose proxy improves while the primary metric falls | E3: of 89 candidates whose proxy improved, only 2 also improved accuracy |
| Report negative results with the same detail | E2, E3 and W1 shaped the plan as much as W2 did |
| Check the evaluator itself (scorer audits on raw outputs) | A-suite scorer artefacts ("'89", the F1 query) |
| Sandboxed execution with resource limits; originals immutable | weight copies in memory only; hash checks before and after |

## 4. Discovery search: several strategies, one Pareto frontier

| Strategy | Best for |
|---|---|
| Evolutionary program search (LLM as the mutation operator, population with diversity niches) | algorithms and heuristics in code |
| Tree search over transformation sequences (MCTS / best-first) | symbolic rewrites, proof steps, compiler-style optimisations |
| Bayesian optimisation | low-dimensional continuous knobs (W-edit strength, layer, thresholds) |
| Neural-guided proposals (E2B scores which branch to expand) | pruning large spaces cheaply |

Objectives are kept **separate**: accuracy / correctness, performance, robustness, cost. They are not collapsed into one J. The search keeps a **Pareto frontier**; a single weighted score is only used to choose among frontier points for a stated use.

Hard constraints (correctness on hidden tests, no regression beyond a set limit) filter candidates before they reach the frontier.

## 5. Evaluation and verification

- **The evaluator is outside the search's reach.** Hidden test sets, adversarial and edge-case generators, and a fresh confirmation split.
- **Statistics:** paired tests, multiple-comparison correction, and a minimum detectable effect estimated beforehand.
- **Reproducibility:** each result re-run from its manifest on a second seed or machine before it is promoted. Your memory work found that identical recipes vary by several points across seeds.
- **Complexity:** empirical scaling curves (n vs time / memory), and asymptotic claims only when derived (§7).

**Evidence status** is stored on every result. These are distinct levels, not badges:
1. Proposed
2. Experimentally supported
3. Independently replicated
4. Formally verified
5. Externally validated / published

## 6. Novelty: precise wording only

Every result carries exactly one of these labels:

| Label | Meaning |
|---|---|
| **Newly generated** | Primnox produced the candidate (says nothing about prior existence) |
| **Unknown to the knowledge base** | no match among indexed sources and Primnox's own graph |
| **Experimentally new** | not previously tested in this experimental setup |
| **Potentially novel** | promising, and not found in the reviewed literature and code. The record states the sources, queries and date. |
| **Independently validated novelty** | only after broader external review |

Close matches downgrade a claim to "known" or "variant of X". An algorithm Primnox invents may already exist in an obscure paper, and the wording must allow for that.

## 7. Mathematical engine: what is realistic

- **SymPy and Z3 do the real work:** simplification, recurrences, closed-form guessing from sequences, SAT/SMT checks of invariants on bounded domains.
- **Numeric evidence** (millions of generated cases) is labelled *evidence*, not proof.
- **Lean 4 proofs are a stretch goal.** Small models rarely write correct Lean. Plan proof attempts as search (tactic tree search with the Lean checker as the verifier). Expect success only on small lemmas at first; hard proofs are reported as open (or handed to the user), not routed to another model.

## 8. Discovery knowledge graph

Node types: Problem, Hypothesis, Claim (mathematical), Algorithm, Implementation, Experiment, Result, Proof, Failure, Source.

Edge types:
- *tests* / *supports* / *refutes*
- *depends on* / *variant of* / *supersedes*
- *replicates*
- *formalises*

It lives in Primnox's SQLite store alongside the memory system. It reuses the memory system's ideas: provenance, timestamps, "retired, not deleted" for superseded results, and time-aware queries. Failed approaches stay searchable, with the reason they failed, so they are not re-tried blindly.

## 9. Self-improving discovery (gated)

The research strategy itself is a versioned artefact: prompts, operators, search hyperparameters and evaluator settings.

A proposed strategy change is an experiment like any other:
- run in a sandbox;
- evaluated on a **benchmark of past research tasks plus fresh held-out tasks**;
- compared with the current version;
- adopted only with explicit approval.

Baselines are immutable and every run is in the audit log. This guards against overfitting the strategy to its own benchmark, the same Goodhart risk E3 showed in miniature.

## 10. Model Discovery Lab = `research/e2b`, generalised

Weight-space analysis, attention and activation analysis, quantisation, inference optimisation and behavioural editing, with the existing tooling:
- validated forward pass;
- probes (FFN activations per region);
- edit hooks (temperature, recurrence, neuron and rank-1 edits);
- suites (S, A, BBH, GSM8K);
- Kaggle runner with integrity checks;
- paired statistics.

Causation discipline: an edit that changes a behaviour is reported as **an intervention with an effect**, not as the mechanism.
- W2 shows that a rank-1 write into layer 34 raises tool use.
- It does not show that layer 34 "is" the tool-use circuit.

Mechanism claims need ablation and patching evidence.

## 11. Roadmap with exit gates

| Phase | Deliverable | Exit gate |
|---|---|---|
| D0 | Discovery loop v0: spec → 3 hypotheses → candidates → sandboxed tests vs baseline → reproducible report | One end-to-end run on P1 with a report a reviewer can re-run |
| D1 | Experiment engine and evaluation as a library (generalised from `research/e2b`) | P1 and P3 both run through it unchanged |
| D2 | Multi-strategy search + Pareto frontier + proxy-divergence detector | Detects an E3-style gaming case automatically |
| D3 | Mathematical engine (SymPy / Z3 / numeric; Lean as a stretch goal) | P2: conjecture found and checked; proof attempted |
| D4 | Discovery knowledge graph + novelty search | Every P1–P3 result has a status and sources |
| D5 | Self-improving strategy loop (sandboxed, approval-gated) | A strategy change beats the current one on held-out research tasks |
| D6 | Cross-domain runs | A new problem type handled without code changes to the loop |

## 12. The three foundational projects

| Project | Concrete first problem | Baselines | Honest expectation |
|---|---|---|---|
| **P1 Algorithm discovery** | Bin packing under a fixed runtime and memory budget (spec in §13) | online: First Fit, Best Fit; offline: First Fit Decreasing, Best Fit Decreasing; exact solver on small instances; published LLM-evolved heuristics | Beating FF/BF online is plausible; beating the best published evolved heuristics with a 2B proposer is not expected at first. A null result is valid. |
| **P2 Mathematical discovery** | Closed forms and invariants for well-defined combinatorial sequences or recurrences (guess, check symbolically, verify numerically to large n, attempt a Lean proof) | known OEIS entries (novelty check) | Rediscovering known closed forms first; anything new must survive the novelty search |
| **P3 Neural discovery** | Continue E2B behavioural edits through the loop: hypothesis → edit → paired eval → status. Next targets: sycophancy, memory decisions (`PRIMNOX_V2_PLAN.md` §3) | unedited E2B, prompt-only fixes | W2-style targeted effects are realistic; general capability gains have not appeared in any experiment so far |

**Compute:** Kaggle gives ~30 GPU-h/week, at most 2 concurrent sessions, T4 ×2. The desktop RX 9060 XT runs local generation.
- P1 and P2 are cheap: CPU evaluation plus E2B generation.
- P3 needs GPU sessions.

## 13. D0 specification: bin-packing discovery (CPU-only, runs in parallel with M1)

**Question.** Can the loop discover a bin-packing heuristic that uses fewer bins than established baselines under a fixed per-instance runtime and memory budget?

**Two tracks, kept separate.** Decreasing-order methods need all items up front, so each track has its own baselines.
- **Online** (items arrive one at a time; a candidate is a scoring function over open bins). Baselines: First Fit, Best Fit.
- **Offline** (all items known; a candidate may reorder). Baselines: First Fit Decreasing, Best Fit Decreasing.
- Both tracks: an **exact solver** (OR-Tools CP-SAT or a branch-and-bound) on small instances, giving optimal bin counts to measure the gap.

**Instances.** Multiple distributions:
- uniform;
- Weibull;
- OR-Library-style triplets;
- "hard" near-capacity sizes.

Sizes range from small (n ≤ 30, optimum known) to large (n = 500–5,000). Splits: *search* (used by the loop), *selection*, and a **hidden holdout** generated with a different seed family. The holdout is never visible to the search, and is evaluated once.

**Independent validity checker,** written separately from the candidate code. A candidate is invalid, and is discarded whatever its score, unless:
- every item is assigned exactly once;
- no bin exceeds capacity;
- the bin count is recomputed by the checker.

**Metrics.**
- *Primary:* mean excess bins over the lower bound L₁ = ⌈Σ sizes / C⌉, and the gap to optimal on small instances.
- *Secondary:* wall-time and peak memory per instance (budget enforced, with a timeout counting as failure), plus robustness across distributions.
- Results are kept on a Pareto frontier.

**Sandbox.** Candidate code runs in a subprocess with CPU-time, memory and no-network limits, and an allow-list of imports.

**Pre-registration.** The primary metric, the comparison against the best baseline per track, a paired test across holdout instances, Holm correction across tracks, seeds and the stopping rule (a fixed number of generations) are all fixed before the first run.

**Deliverable.** A reproducible research report:
- the manifest (code commit, seeds, instance generators, budgets);
- the hypotheses tried;
- the Pareto frontier;
- holdout results with confidence intervals;
- failures;
- the evidence status and novelty label of every candidate.
