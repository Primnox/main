# How Primnox spends tokens: an audit

2026-12-21. Every idea from the "inference efficiency" lists checked against the code, not against
memory of what was built. **Has it** names where; **Gap** is what is missing. The goal is a smarter
inference layer on top of the memory architecture, not a replacement for it.

## How a request's context is built today

| Part | How | Where |
|---|---|---|
| Fixed preamble (rules, tools, skills index) | First, identical every step, so it caches | `context/service.py`, `tools/runtime.py` |
| What was looked up for this question (memory, document chunks, code graph) | Retrieved per question, after the preamble | `context/service.py`, `memory/`, `knowledge/` |
| History | Recent turns whole, older ones as a running summary at 80% of the window | `context/compaction.py` |
| Tool results | Decided once, when appended: whole, or a short observation with a `res_` handle the model can read back (`read_result`, by lines or `find`) | `tools/observations.py` (the ledger), `kernel/scheduler.py` |
| Big outputs | Stored as an asset, a handle in the conversation | `tools/builtins.py` `_store_output` |

So, of the question asked: **hybrid**. Recent messages plus a summary plus semantic retrieval, and
tool results kept in the conversation but compacted at append time and stored outside it.

## Context

| Idea | Has it | Gap |
|---|---|---|
| Prompt caching, provider-aware | Yes, since 2026-12-21: markers for Anthropic, Claude/Gemini/Qwen via OpenRouter; DeepSeek/OpenAI/Grok automatic; `session_id` stickiness; append-only conversation | — |
| Compaction keeping task state | Running summary of older turns | The summary is prose; it doesn't keep a fixed list of decisions, files changed, errors, open work |
| Tool-output garbage collection | Compacted at append time, never rewritten later (rewriting would break the cache) | An old test run stays as its observation for the whole turn; Anthropic-style "clear tool results" past a size isn't done |
| Context deduplication | The same read returns a stub when unchanged (`_UNCHANGED_STUB`), repeats are refused | Two different reads of overlapping file ranges aren't merged |
| Incremental project context | Code has a repo map and a code graph, read on demand | No "changed since last turn" manifest |
| Agent-specific context | Code helpers get their own short prompt and only their task (`coding/agents.py`) | Plain chat has no planner/worker split |
| Right window size | Fixed 2026-12-21: OpenRouter's list says 1,048,576 for DeepSeek V4.1 Flash; Primnox had used 64,000 and summarised 16x too early | Other providers still rely on the probe or the table |

## Execution

| Idea | Has it | Gap |
|---|---|---|
| Independent reads together | Since 2026-12-21, up to 8 per step | They run one after another inside the step, not in parallel threads |
| Parallel agents | Code helpers run at once (thread pool); `/batch` splits a change into parallel sessions with their own worktrees | No dependency graph between helpers |
| Checkpointing | Code rewind and file checkpoints; turns resume after a restart is reported, not continued | Resuming an interrupted turn where it stopped |
| Request deduplication / idempotency | `client_message_id` on a new message; repeated identical calls refused | — |
| Early exit | Step limits, loop detection, "repeating" stop, wrap-up answer from what was found | — |

## Routing and reliability

| Idea | Has it | Gap |
|---|---|---|
| Fallback chain, circuit breakers, health | `models/routing.py` (OmniRoute's scoring), `models/health.py`; local never falls back to cloud | — |
| Suppliers that misbehave | OpenRouter suppliers that send blank replies are skipped (`models/suppliers.py`) | — |
| Budget | Daily spend limit checked before every paid request (`models/spend.py`) | No reservation before starting several helpers |
| Adaptive reasoning | Effort per session and "think hard" words | **No automatic effort by task difficulty** |
| Cost/complexity routing and escalation | Helpers can use a cheaper model (`helper_model`) | **No escalation to a stronger model on a measurable failure** (tests still failing, a check failing twice) |
| Capability-aware routing | Since 2026-12-21, pictures and tools from OpenRouter's list | Routing doesn't yet pick a model because it can see or take tools |
| Speculative decoding | Not possible on hosted models; only with a local engine | — |

## Observability

| Metric | Has it |
|---|---|
| Input, output, cache read, cache write, cost per turn | Yes (cache counted for every provider since 2026-12-21) |
| Per helper agent | Yes, since 2026-12-21 |
| Retry and failover tokens | Counted in the turn's totals, not shown apart |
| Tool-schema tokens | Not shown apart |
| Cost per task (across turns) | Per chat in Usage; not per goal |

## Next, in order

1. Escalation on measurable failure: a Code turn whose project check fails twice offers (or, by setting, makes) the same turn on a stronger model.
2. Automatic effort: low for short edits and questions, higher for plans and many-file changes, from signals already there (mode, files touched, message length).
3. Compaction that keeps a fixed task state (goal, decisions, files changed, errors, open work) beside the prose summary.
4. Retry and tool-schema tokens shown apart in Usage.
5. Reads in a step run in parallel threads.

## The research-level ideas, sorted

| Idea | For Primnox |
|---|---|
| Speculative decoding, Medusa, EAGLE, LayerSkip, multi-token prediction, prompt-lookup decoding | Only with an inference engine Primnox runs itself. Hosted models through OpenRouter don't expose them. Ollama and llama.cpp already reuse a prompt prefix on this PC. |
| vLLM PagedAttention, SGLang RadixAttention, disaggregated serving | Serving many users on own GPUs. Not this app; maybe the Web server one day. |
| Grammar-constrained output | Tool calls are now native (structured). OpenRouter offers `response_format`/structured outputs for DeepSeek, Claude, GPT and Gemini: worth using where Primnox asks for JSON (memory extraction, titles, cards). |
| Execution speculation (two approaches, keep the better) | Has it: Code's `/race`. Costs double, so only on request. |
| Execution DAG, work stealing | `/batch` splits work into independent sessions; a real dependency graph between helpers is a later step. |
| Outcome-based routing, difficulty prediction | Worth doing with data Primnox already keeps (per-model failures, steps, cost per turn); a small classifier is unnecessary at first: start with rules (mode, files touched, message length). |
| Cross-model verification | Useful for risky steps (deleting, publishing); costs a second call. Later. |
| Priority queues, circuit breakers, request de-duplication | Has them: job priority, `models/health.py`, `client_message_id`. |
| Warm connections | Each model call opens a new HTTPS connection (urllib). A pooled client would save a handshake per step, roughly 100 to 300 ms. Small, worth doing. |
| Backpressure, distributed locks, adaptive batching | One user, one PC: not needed. |

The wider map, all sixteen areas with done and to do: `docs/research-map.md`.
