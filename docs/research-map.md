# Primnox as an execution platform: the research map, with what is done and what is to do

2026-12-21. The ideas from the "Primnox Execution Intelligence" research notes, area by area, checked
against the code. Each line is **Done** (with where), **Partly** (what is missing), **To do** (and roughly
when), or **Not for Primnox** (and why). The short list of concrete inference gaps is in
`docs/inference-audit.md`; this is the wider map.

The principle the notes end on is the one to keep: the part that decides how work gets done should be
mostly deterministic, measured and policy-driven, using small models only where a prediction really
helps. Models suggest; the runtime decides what is allowed.

## The shape

| Layer | In Primnox today |
|---|---|
| Intent and interaction | Chat, Code, workspace, Web, remote control, CLI (`frontend/`, `web/`, `primnox2/cli.py`) |
| Intelligence (plan, route) | Plan mode, skills, routing of fallbacks (`models/routing.py`) |
| Inference | `models/gateway.py`, one adapter per wire format; providers swap freely |
| Agent runtime | The turn loop (`kernel/scheduler.py`), Code helpers, `/batch`, `/race`, goals |
| Knowledge | Memory, document retrieval, code graph (`memory/`, `assets/`, `knowledge/`) |
| Tool runtime | Registry with danger levels and approvals, sandbox (`tools/`, `sandbox/`) |
| Resource and reliability | Health and circuit breakers, spend limit, events log, usage (`models/health.py`, `models/spend.py`, `chat/usage.py`) |

Providers are already interchangeable: nothing outside `models/` knows which one answers.

## 1. Model inference (prefill and decode)

| Idea | Status |
|---|---|
| Prefix caching | **Done** for hosted models (provider-aware, 2026-12-21) and local ones (Ollama/llama.cpp reuse the prefix) |
| Continuous batching, PagedAttention, KV quantization and offloading, FlashAttention, speculative decoding, multi-token prediction, early exit, layer skipping | **Not for Primnox** on hosted models: the provider runs the engine. **To do, later** only if Primnox serves its own models on the GPU (vLLM or llama.cpp settings: KV quantization and speculative decoding are switches there) |
| Retrieval instead of regeneration | **Partly**: edits are find-and-replace, not rewrites; whole-file rewrites still happen when a model chooses them |

## 2. Agent execution and orchestration

| Idea | Status |
|---|---|
| Independent work in parallel | **Done**: reads together in one step; helpers in a thread pool (`coding/agents.py`); `/batch` sessions in their own worktrees |
| Checkpointing | **Done** for files (Code rewind, `coding/checkpoints.py`); **To do**: resume an interrupted turn where it stopped |
| Priority scheduling | **Partly**: jobs have a priority column; interactive turns aren't yet preferred over background jobs explicitly |
| Execution DAGs, work stealing, dynamic team size | **To do** (phase 2): helpers are independent today; a plan with dependencies between them comes first |
| Agent suspension while waiting | **Partly**: a turn waiting on the person parks in `awaiting_input`; a turn waiting on a model holds its worker thread |
| Event-driven, not polling | **Done** in the UI (event stream); the engine's workers poll the job queue |

## 3. Compiler ideas

| Idea | Status |
|---|---|
| Static checks on tool calls | **Done**: every call is validated against its parameters before it runs, with a sentence back on a mistake |
| Effect system | **Partly**: each tool declares a danger level, `always_ask` for irreversible actions, sandbox manifests for code. **To do**: name the effects (reads files, writes files, network, sends something) and let rules match on them |
| An intermediate representation for plans | **To do** (phase 3): `<plan>` blocks and the Code task list exist as text, not as a structure the runtime executes |
| Constant folding (no model for what code can compute) | **Partly**: maths and data go to the sandbox, not the model |
| Incremental work | **Partly**: the code graph updates by file; the repo map is rebuilt |

## 4. Storage

| Idea | Status |
|---|---|
| Durable state, event log | **Done**: SQLite, every event in `events`, turns replayable |
| Content-addressed storage | **Done** for uploads and generated files (stored by sha256, duplicates kept once, `assets/service.py`) |
| Vector index | **Done** (memory embeddings, `memory/embeddings.py`) |
| Full-text index | **Decided against** (2026-12-22): reading all of 40,000 messages takes 20 to 60 ms (130 to 200 encrypted); an FTS5 trigram index is a fifth more database and about 1 ms on every write. What was missing was matching each word, which search does now (`chat/words.py`) |
| Graph | **Done** (`knowledge/graph.py`) |
| Memory as a hierarchy (active, hot, episodic, cold) | **Partly**: working set, memory, past chats and the library exist; promotion and demotion between them don't |

## 5. Learning from outcomes

| Idea | Status |
|---|---|
| Outcome data | **Partly**: each turn keeps its model, steps, tokens, cost, failures; "did the tests pass" and "did the person correct it" aren't recorded as outcomes yet |
| Contextual bandits, learned routing, meta-routing | **To do** (phase 4), after the outcome data. Mind selection bias: a model given only easy work looks better than it is |
| Preference learning | **Partly**: memory keeps preferences the person states |

## 6. Operating-system ideas

| Idea | Status |
|---|---|
| Process isolation | **Done**: AppContainer or bubblewrap sandbox; Code runs in its folder with approvals |
| System calls = controlled tool calls | **Done**: tools go through one gate (`tools/runtime.py execute`) |
| Quotas | **Partly**: daily spend limit, step limits, helpers capped at three; **To do**: a budget per task reserved before helpers start |
| The model never raises its own limits | **Done**: limits are enforced by the runtime, approvals by the person |
| Priority inheritance, cognitive scheduling | **To do** with the DAG work |

## 7. Networking

| Idea | Status |
|---|---|
| Streaming, adaptive timeouts, circuit breakers, retry classification | **Done** (`models/gateway.py`, `models/health.py`, `models/failures.py`) |
| Connection pooling, keep-alive | **Done** (2026-12-22): `models/keep_alive.py` keeps one per provider between steps |
| Latency-aware routing | **Partly**: health scores include latency for fallbacks; the chosen model is always tried first |

## 8. Distributed computing

| Idea | Status |
|---|---|
| Actor-style agents, message queues, event sourcing, tracing | **Partly**: helpers are isolated workers with their own messages; the event log is the trace. Enough for one PC |
| Consensus, gossip, consistent hashing, Kubernetes | **Not for Primnox** now: one user, one machine. Remote control and the Web server are two machines, linked by an encrypted relay |

## 9. Security and reliability

| Idea | Status |
|---|---|
| Sandboxed tools, least privilege, secrets in the keychain, approvals for irreversible actions, network refused in the sandbox | **Done** |
| Per-agent permissions | **Done** for Code helpers (read-only unless the agent acts) |
| Idempotent retries, watchdogs, graceful degradation | **Done** |
| Fault-injection tests | **Done** (`tests/test_l4_chaos.py`) |
| Transactional tool execution | **Partly**: file edits checkpointed; external actions can't be undone and are asked first |

## 10. Vision and video

| Idea | Status |
|---|---|
| Pictures to models that see | **Done** 2026-12-21 |
| Visual QA of what Primnox makes | **Partly**: pages, SVGs and decks are checked before the reply (`artifacts/review.py`); videos aren't looked at |
| Screen differencing for desktop control | **To do**: desktop control reads the accessibility tree; changed-region checks would save reads |
| Temporal sampling, perceptual similarity, sync checks for video | **To do** with the video skills (`skills/make-video`, `skills/motion-graphics`): a frame-sampling QA pass before saving |

## 11. Information theory

| Idea | Status |
|---|---|
| Task-specific evidence instead of whole documents | **Partly**: retrieval picks chunks per question; long files are read in pages; **To do**: an evidence pack per helper |
| Semantic deduplication | **To do**: memories are de-duplicated by meaning, context isn't |

## 12. Human interaction

| Idea | Status |
|---|---|
| Undo, visual diffs, approvals, task list, steering mid-task, an execution timeline | **Done** (Code changes pane, rewind, step rows, tasks, steering) |
| Preference learning to stop asking | **Partly** (`/fewer-permission-prompts`, memory) |
| Count corrections as a cost | **To do** with the outcome data |

## 13. Measurement

| Idea | Status |
|---|---|
| Tokens, cache reads and writes, cost, per helper | **Done** |
| Cost per verified outcome, first-attempt success, retry and escalation ratios | **To do**: needs outcomes recorded (5) |
| A fixed task set run against real models | **To do**, next: the scripts from 2026-12-21 (deck, CSV, long deck, picture, PDF, data, app, memory, web, Code fix) made into a repeatable set, run with the person's yes |

## 14. Optimisation maths

| Idea | Status |
|---|---|
| Budget allocation by importance, knapsack, assignment | **To do** (phase 4): the spend limit is one number today |
| Bandits for model choice | With learned routing (5) |

## 15. Video production

| Idea | Status |
|---|---|
| Code-drawn video, saved as MP4 | **Done** (make-video, motion-graphics skills) |
| Scene graph, per-scene rendering and caching, render QA | **To do** if video becomes a product of its own |

## 16. Newer model architectures

| Idea | Status |
|---|---|
| Test-time compute by difficulty | **Partly**: effort per session and "think hard"; **To do**: automatic effort |
| Small predictive models, distillation | **To do** (phase 4), only once outcome data exists to train and check them |
| Mixture of experts and depths, state-space models, architecture search | **Not for Primnox**: properties of the model, not of the app |

## Order

1. **Now (done 2026-12-21):** provider-aware caching, cache and cost accounting, native tool calls,
   reads together, pictures, the right window per model.
2. **Next:** a repeatable real-model task set; escalation to a stronger model on a measurable failure;
   automatic effort. (Connection pooling and search by words: done 2026-12-22.)
3. **Then:** outcomes recorded per turn (tests passed, corrections), cost per verified outcome;
   a task state kept beside the compaction summary; effects named on tools.
4. **Later:** plans as a structure the runtime executes (DAG), budgets per task, learned routing,
   small predictive models.
5. **Only with own serving:** the inference-engine techniques in 1.

The open items from this and the research map, in order: `docs/todo.md`.
