"""Declared tunables.

Every number in this system that someone might reasonably want to change lives
here, with a default, a range, and a sentence saying what moving it costs. The
alternative — a constant at the top of whichever module needed it — has three
failure modes this file exists to remove:

  It is invisible. Nobody knows `history_limit` is 100 until a 500-turn
  conversation loses the turn the user cited. Crucible found exactly that, and
  the fix was a number nobody had ever looked at.

  It cannot be changed without a rebuild. A user on a 200k-context model is
  held to limits chosen for a 32k one.

  It has no stated cost. A constant says what; it rarely says what happens if
  you double it, which is the only thing the person changing it wants to know.

WHAT IS NOT HERE. Genuine constants — the 8-point grid, EMU-per-point, Win32
error codes, the WCAG contrast floor. Those are facts or design decisions, not
knobs, and making them settable would invite someone to produce a deck that is
off-grid on purpose.

RESOLUTION ORDER. Environment variable, then stored setting, then default. The
environment wins because it is what an operator set deliberately for this
process; the stored value is what someone chose in the UI months ago.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass

from ..storage import db

now_ms = lambda: int(time.time() * 1000)


@dataclass(frozen=True)
class Tunable:
    key: str
    default: float | int
    kind: type
    minimum: float | int
    maximum: float | int
    summary: str
    cost: str            # what moving it actually costs

    @property
    def env(self) -> str:
        return "PRIMNOX2_" + self.key.replace(".", "_").upper()

    def clamp(self, value):
        return max(self.minimum, min(self.maximum, self.kind(value)))


def _t(*args, **kwargs) -> Tunable:
    return Tunable(*args, **kwargs)


REGISTRY: dict[str, Tunable] = {t.key: t for t in [
    # ── Context ──────────────────────────────────────────────────────────
    # Was 100: a critical Crucible finding (turns cited by number were lost).
    _t("context.history_turns", 2000, int, 10, 100_000,
       "Hard cap on turns fetched for history.",
       "A safety valve only — truncation should come from the token budget. "
       "Set it low and a long conversation silently loses the earlier turns "
       "you refer back to."),
    _t("context.compact_at", 0.8, float, 0.0, 1.0,
       "Summarise a conversation's older turns once a request fills this share of the window (0 off).",
       "After the reply, on a background thread, one call to the active model; from then on the summary "
       "is sent in place of the turns that no longer fit. Off, those turns are simply left out. Never "
       "for an incognito chat."),
    _t("context.chars_per_token", 3.5, float, 2.0, 8.0,
       "Characters per token, for budget estimation.",
       "Too high and prompts are rejected by the provider; too low and the "
       "window is under-used. Conservative beats accurate."),
    _t("context.output_reserve", 0.25, float, 0.05, 0.6,
       "Share of the window held back for the reply.",
       "Too small and long answers are cut off mid-sentence."),
    _t("context.asset_share", 0.2, float, 0.0, 0.9,
       "Max share of the remaining budget spent on raw asset text.",
       "Raw text is the fallback for documents the graph has not indexed. "
       "Raising it re-creates the problem the graph exists to solve."),
    _t("context.graph_share", 0.35, float, 0.0, 0.9,
       "Share of the remaining budget for knowledge-graph retrieval.",
       "This is the primary retrieval path. Zero disables it and returns the "
       "system to answering from history alone."),
    _t("context.graph_tokens_min", 400, int, 0, 20_000,
       "Floor for the graph block.", "Below ~200 a hit arrives without its citations."),
    _t("context.graph_tokens_max", 4000, int, 0, 100_000,
       "Ceiling for the graph block.", "Guards a 200k model from spending it all on graph."),
    _t("context.memory_tokens", 1500, int, 0, 20_000,
       "Budget for permanent memory.",
       "At 300 a store of ~20 facts already overflowed and older facts were "
       "clipped from the prompt while the Memory tab still listed them. "
       "Safety facts, such as an allergy, go first so a clip never drops them, "
       "but the budget should still hold everything an ordinary user keeps."),
    _t("context.live_tokens", 400, int, 0, 20_000,
       "Budget for the conversation's own graph.",
       "Too low and 'the option we picked earlier' stops resolving."),
    _t("context.session_tokens", 250, int, 0, 20_000,
       "Budget for session context (goal, open questions, working facts).",
       "Small by construction — a handful of short lines, not a document."),
    _t("context.documents_tokens", 600, int, 0, 20_000,
       "Budget for documents attached earlier in this conversation.",
       "Too low and 'what did the PDF say' stops resolving for anything but the current turn."),

    # ── Knowledge ────────────────────────────────────────────────────────
    _t("knowledge.query_tokens", 2000, int, 100, 50_000,
       "Default token budget for a graph query.",
       "Bounds the answer. The corpus side is unbounded, which is the point."),
    _t("knowledge.walk_depth", 2, int, 1, 6,
       "Hops from a seed node.",
       "Each hop multiplies results and latency; 3+ is a hairball on a large graph."),
    _t("knowledge.walk_limit", 60, int, 5, 5_000,
       "Max nodes returned by one walk.", "Directly bounds query cost."),
    _t("knowledge.seed_limit", 12, int, 1, 500,
       "Candidate seed nodes per query.", "More seeds, broader and slower answers."),
    _t("knowledge.view_node_limit", 400, int, 0, 200_000,
       "Nodes before the viewer switches to a community overview.",
       "0 means always render everything, which is a hairball above a few thousand."),

    # ── Conversation graph ───────────────────────────────────────────────
    _t("live.max_nodes", 400, int, 20, 20_000,
       "Working-set cap for a conversation's own graph.",
       "Unbounded turns a long chat into a slow memory leak. Decisions are "
       "never evicted regardless."),

    # ── Memory ───────────────────────────────────────────────────────────
    _t("chats.search_past", 1, int, 0, 1,
       "Let Primnox search your earlier chats when you refer back to them.",
       "On (1) by default. Off (0): the search tool declines and answers only "
       "from this chat and memory. Incognito chats are never searched either way."),
    _t("memory.sensitive", 0, int, 0, 1,
       "Let memory keep sensitive topics: health, religion, politics, orientation.",
       "Off (0) by default: Primnox does not save these on its own, and says so "
       "when it declines. On (1) it may. Things typed into the Memory screen are "
       "always kept, and card, bank and ID numbers are never kept either way."),
    _t("memory.paused", 0, int, 0, 1,
       "Pause memory: it is kept, but not used and not added to.",
       "While on (1), no memory reaches a prompt, nothing new is saved or learned from "
       "chats, and \"remember this\" is declined with a reason. Everything already "
       "remembered stays. Turn it off (0) and memory carries on from where it was."),
    _t("memory.duplicate_threshold", 0.85, float, 0.0, 1.0,
       "Word-overlap score above which two memories are one.",
       "Too low merges distinct facts ('Postgres' vs 'Postgres 16'); too high "
       "fills the store with restatements of one sentence."),
    _t("memory.max_chars", 240, int, 40, 2_000,
       "Longest a single memory may be.",
       "Memory is injected into every prompt whole, on the assumption that it "
       "is small. One pasted paragraph spends the entire budget and silently "
       "clips every other fact out of the prompt."),
    _t("memory.embeddings", 1, int, 0, 1,
       "Blend meaning-based matching into memory search. 1 is on.",
       "On, 'what pets do I have' finds 'My dog is called Biscuit'. The first "
       "search after startup answers by words alone while the encoder loads "
       "in the background (seconds of CPU, about 90 MB), and so does any search "
       "that would first have to embed a store of more than a few dozen "
       "memories: that is done on a thread. Every search after it pays one "
       "query encoding and a comparison with each memory, under 10 ms at a "
       "few hundred. Off, nothing changes."),
    _t("memory.search_encoder", 1, int, 0, 1,
       "Rank memory search with its own encoder (gte-small, about 130 MB) rather "
       "than the shared one. 1 is on. Needs memory.embeddings.",
       "The shared encoder scores a question about a category low against its "
       "members ('what creative hobbies do I do' / 'I knit'), so such questions came "
       "back empty; on the dev questions this took search from 35/45 to 42/45. Loads "
       "in the background on the first search; until then, and if it fails, search "
       "ranks as before. Each memory is encoded once per run of the app."),
    _t("memory.search_min_similarity", 0.80, float, 0.0, 1.0,
       "Similarity to a question that a memory needs to count as a meaning-based "
       "match, on the search encoder's own scale (it runs 0.7-0.9, not 0.2-0.6).",
       "Lower returns something for more questions about things never said; higher "
       "drops real answers. 0.80 kept 92% of dev answers and left a third of the "
       "never-said questions empty, as the shared encoder's 0.30 floor did."),
    _t("memory.embeddings_min_similarity", 0.30, float, 0.0, 1.0,
       "Cosine similarity a memory needs to count as a meaning-based match.",
       "Too low and every question returns something, including questions "
       "about things never said; too high and the synonym gap this exists to "
       "close reopens."),
    _t("memory.embeddings_supersede", 1, int, 0, 1,
       "Let meaning-based similarity flag a new memory as updating an old one. "
       "1 is on.",
       "Catches updates that share no words with what they replace ('Got a "
       "Pixel 9' after 'My phone is an iPhone 13'), when the new memory is "
       "also worded as a change, not a second one of something, and clearly "
       "closer to one memory than to any other. Costs one encoding on every "
       "write while the encoder is up; with the encoder down, writes are judged "
       "by words alone. Similarity cannot tell a replacement from an addition, "
       "so it can still retire a memory that is true."),
    _t("memory.embeddings_supersede_similarity", 0.30, float, 0.0, 1.0,
       "Cosine similarity at which a new memory, worded as a change, is taken "
       "to fill the same slot as an old one that shares no word with it.",
       "Lower finds more updates and retires more memories that were never "
       "replaced; higher is safer and misses updates phrased differently. A "
       "memory that does share a specific word with the new one needs only "
       "0.25."),  # cognition/conflict.py::ANCHORED_FLOOR
    _t("memory.actor_guard", 1, int, 0, 1,
       "A statement about someone else never updates one about you. 1 is on. "
       "Not an embeddings setting.",
       "Off, 'My brother works at Google' retires 'I work at Acme' and 'My "
       "sister lives in Madrid' retires 'I live in Leeds', because they fill "
       "the same slot. On, whose statement it is must match. Judged from the "
       "relatives named in the first words, so it can miss a third party "
       "introduced later in the sentence."),
    _t("memory.llm_verify", 0, int, 0, 1,
       "Have the local model, in the background, check updates the rules were "
       "unsure of. 1 is on.",
       "A save never waits for it and never needs it: the rule-based result is "
       "stored at once, and a retirement the model confirms is applied a few "
       "seconds later. It catches implicit updates and paraphrases the word and "
       "meaning rules cannot tie to one slot. On, every save with a plausible "
       "candidate costs the local model one or more short calls (each is also "
       "recorded in memory_verifications), which competes with chat for the GPU; "
       "with Ollama unreachable it does nothing. A wrong 'replaces' removes a true "
       "fact from the prompt, so the confidence bar below is what keeps it safe."),
    _t("memory.llm_verify_confidence", 0.95, float, 0.0, 1.0,
       "Probability the model must give 'replaces' (read from the tokens it chose "
       "between, not the number it states) before a memory is retired.",
       "Lower retires more of the real updates and more true facts with them; "
       "higher is safer and leaves more stale memories standing. On the dev "
       "sets every real update scored 0.98 or more, and 0.9 let a second wrong "
       "pair through."),
    _t("memory.llm_verify_similarity", 0.15, float, 0.0, 1.0,
       "Cosine similarity a standing memory needs to be put to the model at all.",
       "Lower asks about more pairs (more model calls per save, more updates "
       "found); higher skips pairs whose wording is too far apart for the encoder "
       "to see they share a slot."),
    _t("memory.llm_verify_candidates", 4, int, 1, 10,
       "Most memories one save is checked against.",
       "Each is a model call, most similar first, stopping at the first the model "
       "says is replaced. More finds updates the encoder ranked lower."),
    _t("memory.agent", 1, int, 0, 1,
       "Let the local Gemma 4 keep memory organised: file each saved memory in "
       "folders and a slot, and say which earlier memory it replaced, through tools. "
       "1 is on. Needs Ollama with the model pulled (PRIMNOX2_MEMORY_AGENT_MODEL, "
       "default gemma4:26b-a4b-it-q4_K_M); without it, nothing changes. Takes "
       "precedence over memory.head.",
       "A save is still stored and judged by the rules at once; seconds later, in the "
       "background, Gemma files it and retires what it replaced, which code allows only "
       "within the same slot. A few seconds of GPU per save (one to three short calls), "
       "shared with chat. With Ollama down it does nothing and saves go to the verifier."),
    _t("memory.agent_steps", 8, int, 1, 20,
       "Most model turns the memory agent may take for one save.",
       "Each turn is one call (a second or two warm). Most saves need two or three: "
       "file, replace, done. Fewer can cut a job off before it files the memory."),
    _t("memory.agent_related", 15, int, 1, 100,
       "Earlier memories the agent is shown with each save: the most similar, plus "
       "those filed in folders the new memory names.",
       "More shows it more to choose from and costs prompt reading (about 300 tokens a "
       "second); fewer can hide the memory a change replaced."),
    _t("memory.head", 0, int, 0, 1,
       "Let the local Gemma 4 have the last word on which older memories a new one "
       "replaced. 1 is on. Needs Ollama with the model pulled "
       "(PRIMNOX2_MEMORY_HEAD_MODEL, default gemma4:26b-a4b-it-q4_K_M, about 17 GB).",
       "A save is still stored and judged by the rules at once; in the background "
       "Gemma then retires what they missed and undoes retirements it does not back. "
       "Each comparison is one short Gemma call (seconds, against 47 ms for the trained "
       "head it replaced), about ten per save, and it shares the GPU with chat. "
       "With Ollama down or the model missing it does nothing and saves go to the "
       "verifier as before."),
    _t("memory.head_threshold", 0.5, float, 0.0, 1.0,
       "Probability of 'replaces', read from the tokens Gemma weighed, at which an "
       "older memory is retired.",
       "Fixed in advance at 0.5 and never tuned on a test set. Lower retires more "
       "real updates and more true facts; higher leaves more stale memories standing."),
    _t("memory.head_candidates", 15, int, 1, 100,
       "Most similar standing memories each save is compared with.",
       "Top 15 reached 80% of real replacements at 200 memories, top 50 93%; each "
       "is one Gemma call."),
    _t("memory.head_linked", 12, int, 0, 100,
       "Further memories compared because they share a named person or thing with "
       "the save, beyond the similarity cap.",
       "What catches one statement ending several ('we broke up' and 'weekend trips "
       "with Tom'). Zero compares by similarity alone."),
    _t("memory.head_supervise", 1, int, 0, 1,
       "Have Gemma look again, reasoning first, at pairs it is unsure of. 1 is on.",
       "The second look overrides the first only when it is at least "
       "memory.llm_verify_confidence sure. It costs half a minute or so a pair, so "
       "it is kept to the unsure band. Off, the first look decides alone. Safety "
       "facts are never retired on the first look alone either way."),
    _t("memory.head_unsure", 0.3, float, 0.0, 0.5,
       "How far from the threshold Gemma's probability may be and still count as "
       "unsure (0.3 means 0.2 to 0.8).",
       "Wider sends more pairs to the second look. Gemma's first-look probabilities "
       "sit near 0 or 1 for most pairs, so few land in the band."),

    # ── Assets ───────────────────────────────────────────────────────────
    _t("assets.chunk_chars", 1200, int, 200, 20_000,
       "Target retrieval chunk size.",
       "Smaller is more specific and more numerous; larger keeps a thought whole."),
    _t("assets.chunk_overlap", 150, int, 0, 5_000,
       "Overlap between chunks.",
       "Zero means a sentence spanning a boundary is retrievable from neither."),

    # ── Scheduler ────────────────────────────────────────────────────────
    _t("scheduler.asset_wait_s", 120, int, 5, 3_600,
       "How long a turn waits for an attached asset to finish ingesting.",
       "Too short and a large PDF fails a turn that would have succeeded."),
    _t("scheduler.flush_interval_s", 0.1, float, 0.01, 2.0,
       "Token batching interval for streaming.",
       "Lower feels smoother and costs more socket writes."),
    _t("scheduler.flush_tokens", 5, int, 1, 200,
       "Tokens batched per socket write.", "Higher is choppier but cheaper."),

    # ── Facts graph ──────────────────────────────────────────────────────
    _t("facts.min_mentions", 2, int, 1, 50,
       "Conversations that must mention something before it is a subject.",
       "At 1 every passing remark becomes a node and the canvas turns to "
       "confetti. Above 3 a thing discussed twice — which is most of them — "
       "never appears at all."),

    # ── Tools ────────────────────────────────────────────────────────────
    _t("models.temperature", 0.0, float, 0.0, 2.0,
       "Sampling temperature sent to OpenAI-compatible providers.",
       "Nothing was sent before, so the provider's own default applied — about "
       "0.8 on Ollama. A tool call is structured output: there is one correct "
       "token sequence, and temperature is an instruction to wander off it. "
       "Measured on qwen2.5:0.5b, 5 runs per cell across three desktop "
       "requests: the provider default picked the right tool 8 times in 15, "
       "0.0 managed 10, and 0.2 and 0.5 both managed 8. The effect is real but "
       "modest, and it is not the whole story — one of the three requests "
       "failed at every temperature tried, which is a prompting problem rather "
       "than a sampling one. Raise it if replies feel flat."),
    _t("models.auto_effort", 1, int, 0, 1,
       "Whether a hosted model thinks less about a plainly small request and more about a plainly big one, "
       "when the effort is on auto.",
       "The rules are in models/auto_effort.py: a rename or a typo gets low, a plan, a refactor or a long "
       "brief gets medium, and so does the rest of a Code request whose check has failed. Everything else "
       "is left to the model. 0 leaves everything to it."),
    _t("models.speed", 1, int, 0, 2,
       "How a Code session picks among the companies that run a model on OpenRouter: 0 leaves it to "
       "OpenRouter, 1 the quickest at about the usual price, 2 the quickest at any price.",
       "One model ran at 108 to 356 tokens a second from one conversation to the next when it was left to "
       "OpenRouter, and 160 to 370 at 1. At 2 it was 455 to 750, for about ten times the money, so watch "
       "today's limit."),
    _t("models.ollama_context", 32_768, int, 2_048, 262_144,
       "Context window, in tokens, Ollama loads a model with.",
       "Ollama's default is 4,096, and the desktop system prompt alone is "
       "4,318 — so a local model lost its tool instructions on every "
       "Computer Use turn and answered in prose. Larger costs memory while "
       "the model is loaded; a model's own maximum still caps it."),
    _t("models.ollama_parallel", 0, int, 0, 8,
       "Replies the local model works on at once (\"split KV\"): 0 auto, or 1-8.",
       "Each slot is its own KV cache on one shared copy of the weights, so it "
       "costs memory per slot, not another model. Ollama answers one at a time "
       "unless told otherwise (measured on 0.40.14), so a second chat waited "
       "behind the first without saying so. Applied when Primnox starts Ollama "
       "itself; auto measures how many still fit in VRAM. An Ollama started "
       "elsewhere keeps its own OLLAMA_NUM_PARALLEL."),
    _t("models.ollama_kv_cache", 0, int, 0, 2,
       "KV cache precision for an Ollama Primnox starts: 0 default (f16), 1 q8_0, 2 q4_0.",
       "1 halves the memory each slot's cache needs and 2 quarters it, so more "
       "slots fit. Costs a little accuracy on long contexts; needs flash "
       "attention, which Primnox turns on with it."),
    _t("models.ollama_keep_alive_minutes", 30, int, 0, 1_440,
       "Minutes Ollama keeps the model loaded after the last request.",
       "Ollama's own default is 5, so a reply after a short break first waited "
       "for the model to load again (seconds on a GPU, far longer on a CPU). "
       "Longer keeps the model's memory (VRAM or RAM) in use while idle; 0 "
       "unloads it after every reply."),
    _t("models.ollama_think", 0, int, 0, 2,
       "Thinking for a local model: 0 the model's own default, 1 off, 2 on.",
       "Gemma 4 thinks by default under Ollama, and every reply waits for it. "
       # research/e2b §21, on shelved/repo-comb-2026-12-05.
       "Measured on Gemma 4 E2B, 756 held-out questions at equal 4,096-token "
       "budgets: thinking off 78.6% at 7.7 s a question, on "
       "78.8% at 12.6 s. Off is the same accuracy, 1.6x faster. A model that "
       "cannot think ignores 1 and 2."),
    # 16 -> 30 on 2026-11-21: "add 779 and 546 with Calculator, then save the
    # answer" ran out at step 16 mid-number. A loop no longer needs this
    # ceiling to stop it: the result-hash repeat guard ends one at the 5th
    # identical read.
    _t("tools.max_steps", 500, int, 1, 500,
       "Tool calls the model may chain inside one turn.",
       "Each step is a full model round-trip. Too low and a multi-step task "
       "stops half-finished; too high and a model stuck in a loop spends the "
       "whole turn before answering. It was 8, which is fewer than a desktop "
       "task needs before anything goes wrong: find the window, control it, "
       "read it, act, read again to check. Measured on the computer-use "
       "benchmark, 8 ended 7 of 12 real-app tasks mid-way. It was 30 until 2026-12-22. A model going "
       "in circles is stopped well before, and today's limit bounds what a hosted one can spend."),
    _t("tools.code_max_steps", 500, int, 1, 500,
       "Tool calls the model may chain inside one turn of a Code session.",
       "Building something writes a file a step. With a chat's 30, DeepSeek Flash "
       "was stopped fourteen files into an app (2026-12-17); it was 150 until 2026-12-22, "
       "when a hard bug in a large project took 191. What keeps a long job "
       "in hand is the daily limit, the Stop button, and the check for a model "
       "repeating itself."),
    _t("tools.native_calls", 1, int, 0, 1,
       "Send the tools to a cloud model in the request, so it calls them in its own format (1), "
       "or only describe them in the prompt (0).",
       "Off, every call is written as text and read back: DeepSeek through OpenRouter then "
       "lost 7 replies in 20 to suppliers that lift its own call out and send nothing. On, "
       "the tool list is sent each step (cached with the rest of the prompt). Models on this "
       "computer always use the text form."),
    _t("tools.calls_per_reply", 8, int, 1, 20,
       "Tool calls the model may make in one reply, when each only reads.",
       "At 1 every read is its own round trip that re-sends the conversation: an 84-slide "
       "deck took 30 steps. Calls that change something still run one at a time."),
    _t("code.look", 1, int, 0, 1,
       "Whether Code takes pictures of a page it built, for the model to look at (1), or only reads its words (0).",
       "Without them a table row that had fallen apart was handed over as finished. The pictures are made by the Edge "
       "or Chrome on this computer, with none of your sign-ins, take about four seconds, and go to the model like the "
       "project's files do."),
    _t("tools.inline_output_chars", 2_000, int, 200, 200_000,
       "Characters of tool output shown to the model inline.",
       "The remainder is stored as an asset and referenced instead. Raising "
       "it puts a long log straight into the context window — what storing "
       "it separately is there to prevent."),  # CRS §6.2.4

    # ── Skills ───────────────────────────────────────────────────────────
    _t("skills.inline_budget_chars", 32_000, int, 1_000, 500_000,
       "Max characters of skill instructions inlined into one prompt.",
       "A large skill can otherwise consume most of a small model's window "
       "before it reads the question."),
    _t("skills.max_asset_chars", 60_000, int, 1_000, 1_000_000,
       "Max characters read from one asset a skill pulls in.",
       "Bounds a single file's share of the prompt. Too low and a skill's "
       "reference material arrives cut off mid-section."),

    # ── Providers ────────────────────────────────────────────────────────
    _t("models.discovery_timeout_s", 10.0, float, 0.5, 120.0,
       "Seconds to wait while asking a provider what models it offers.",
       "A cloud endpoint behind a CDN can take several seconds on a cold "
       "handshake, and a timeout is indistinguishable from the provider "
       "offering nothing. A local daemon that is not running refuses at once "
       "and never waits, so raising this costs local setups nothing."),

    # ── Routing & resilience (ported from OmniRoute) ─────────────────────
    _t("models.failover_attempts", 3, int, 1, 10,
       "How many providers one turn may try before it gives up.",
       "A latency budget, not a reliability dial: every extra attempt can cost "
       "a full connect timeout before the user sees a token. 1 disables "
       "failover entirely and restores single-provider behaviour."),
    _t("models.breaker_threshold", 2, int, 1, 10,
       "Consecutive failures before a provider is skipped without being called.",
       "1 trips on a single flake and can bench a working provider for the "
       "whole cooldown; high values pay that provider's timeout on every turn "
       "while it is down. Rejected credentials and exhausted quota ignore this "
       "and trip at 1 — neither is a flake."),
    _t("models.breaker_cooldown_s", 30.0, float, 1.0, 3600.0,
       "First cooldown after a provider trips. Doubles on each further trip.",
       "Short cooldowns notice a recovery quickly but keep paying the failure's "
       "timeout to find out. The doubling is what stops a genuinely dead "
       "endpoint from being probed every 30 seconds all day."),
    _t("models.breaker_cooldown_max_s", 900.0, float, 5.0, 86_400.0,
       "Ceiling on the doubled cooldown.",
       "Raise it and a provider that recovers may sit benched long after it is "
       "healthy; lower it and a dead one is retried more often. Restarting "
       "Primnox clears every breaker regardless."),

    # ── Study lessons: drawing pipeline (study/) ─────────────────────────
    _t("drawing.max_words_per_beat", 40, int, 10, 120,
       "Longest caption one lesson step may have.",
       "Long captions turn a drawing into a wall of text the learner reads "
       "instead of watching; short ones force the model to drop the reason a "
       "step happens."),
    _t("drawing.words_per_minute", 160, int, 80, 320,
       "Reading speed used to time each step when there is no voice.",
       "Too fast and steps change before the caption is read; too slow and a "
       "lesson drags. A local voice's own timing replaces this when installed."),
    _t("drawing.repair_rounds", 1, int, 0, 3,
       "Times a step that fails the checks is sent back to the model.",
       "Each round is another model call the learner waits for. After the last "
       "round the step keeps its plain, computed caption instead."),
    _t("drawing.max_objects", 40, int, 5, 200,
       "Most engine operations or items one lesson may draw.",
       "More makes long lessons the canvas has to shrink to fit; fewer cuts "
       "examples short. Sorting and trees get slow to follow past about 30."),
    _t("drawing.max_beats", 14, int, 2, 40,
       "Most steps a single lesson is split into.",
       "Every beat is a model call for its caption, so this bounds how long a "
       "lesson takes to prepare on a local model."),
    _t("drawing.max_array_shown", 40, int, 8, 400,
       "Array items drawn before the middle is shown as an ellipsis.",
       "Past this, cells get too small to read; the first and last items stay "
       "visible either way."),
    _t("drawing.call_timeout_s", 180.0, float, 10.0, 1800.0,
       "Seconds one lesson-planning model call may take.",
       "Gemma 4 on a 16 GB card partly runs on the CPU; a short timeout gives "
       "up on calls that would have finished, a long one holds a stuck lesson."),
    _t("drawing.source_pages", 3, int, 1, 8,
       "Pages of a course's material a lesson started in it is given to quote.",
       "Every planning call carries them, so more pages make each step slower "
       "to write on a local model; fewer leave a lesson little to cite."),
    _t("drawing.questions", 3, int, 0, 6,
       "Questions the model writes into a lesson Primnox can't compute, such as one on photosynthesis.",
       "Two more model calls when the lesson's steps are done: one writes them, one answers them blind so "
       "that a doubtful question is dropped. More make you think more often; zero leaves them out."),
    _t("drawing.ahead", 1, int, 0, 1,
       "Write a course's next lesson while you are on this one (1), or when you open it (0).",
       "Starts half way through a lesson, only on a model on this computer and only while nothing else needs "
       "it. It keeps the model, and so the fan, busy for some minutes; without it you wait those minutes "
       "at the start of each lesson."),
    _t("drawing.story_max_words", 70, int, 25, 160,
       "Longest scene when a lesson is told as a story.",
       "There is a scene for each step, all written in one call, so longer scenes make the whole "
       "story slower to arrive; very short ones lose why a thing happens."),
    # ── Review (study/review.py) ────────────────────────────────────────────
    _t("review.retention", 0.9, float, 0.7, 0.97,
       "Chance of remembering at which a lesson's question is asked again.",
       "Higher asks sooner and more often: 0.95 is about twice the questions of 0.9. Lower means "
       "fewer questions and more of them forgotten by the time they come."),
    _t("review.session", 20, int, 5, 100,
       "Most questions in one review.",
       "A question takes ten to thirty seconds. What doesn't fit is offered as another review "
       "straight after, so nothing is lost by keeping it short."),
    _t("review.new_per_day", 10, int, 1, 100,
       "Questions from finished lessons asked for the first time in one day.",
       "Each new question comes back several times in its first weeks, so many at once make heavy "
       "days later. When an exam is close, enough are added to ask every one before it."),
    _t("review.questions", 5, int, 1, 10,
       "Questions the model writes about a finished lesson that Primnox can't compute.",
       "One model call writes them all when the lesson is finished. More covers the lesson better "
       "and takes more days to learn."),
    # ── Anti-drift (cognition/drift.py) ─────────────────────────────────────
    _t("drift.retries", 1, int, 0, 3,
       "Repairs a reply gets after a check fails, before the tutor falls back to the board's facts.",
       "Each repair is one more local-model call and a second look at the answer. Zero means a reply "
       "that fails goes straight to the facts. Higher catches more drift and makes a bad question slower."),
    _t("drift.brief_tokens", 600, int, 200, 4000,
       "Size of the brief a lesson question is answered from, in tokens (about 3.5 characters each).",
       "The history of what happened and the facts on the board are cut to fit, oldest history first, "
       "and the facts for things the learner did not select. The goal, the step on screen, the question "
       "and the selected objects are never cut. Raising it lengthens every answer's prompt, which slows "
       "a small local model; lowering it can leave the model without the step it is asked about."),
    _t("drift.judge_timeout_s", 60.0, float, 5.0, 600.0,
       "How long one judge call (does the reply answer the question, does it contradict the board) may take.",
       "A judge that times out is recorded as not judged, and the reply is not failed for it. Raising it "
       "gives a slow local model time to judge; a judge that never answers means those checks never run."),
    _t("chat.smart_titles", 1, int, 0, 1,
       "Name a chat in a few words written by the model, after its first reply (0 off, 1 on).",
       "Until then, and when off or when the model fails, a chat is named from its first message. Adds one "
       "short call to the active model after one of a chat's first three replies, on a background thread; "
       "never before a reply, never over a name you chose, never for an incognito chat."),
    _t("drift.chat_checks", 0, int, 0, 1,
       "Check main-chat replies after each turn, and say when one may have drifted (0 off, 1 on).",
       "Adds one local-model call per judged check after every reply, on a background thread, and a notice "
       "with Retry focused when a reply fails. The judge is your local model. Measured on 119 good replies "
       "(scripts/drift_chat_l3): Gemma 4 26B-A4B flagged none (about 3.6 s per turn); Gemma 4 E2B, plain "
       "or edited, flagged 6 to 8 % of them, mostly after a change of topic or a plain thanks. Off by "
       "default for that reason; turn it on with a 26B-class model."),
    _t("drift.log_days", 30, int, 1, 365,
       "How many days of check results are kept for the diagnostics view.",
       "Older results are soft-deleted when a new one is written. Nothing leaves the PC."),
    _t("drawing.ask_max_words", 90, int, 20, 300,
       "Longest answer to a question asked about the drawing.",
       "Answers attach to a node on the board; long ones bury it and drift off "
       "the object asked about, short ones drop the reason."),

    # ── Backup (account/backup.py) ───────────────────────────────────────
    _t("backup.interval_hours", 24, int, 1, 720,
       "How often the encrypted backup is pushed to your GitHub repo, at most.",
       "Every push uploads the whole encrypted database — there are no deltas — "
       "so a short interval on a large database spends bandwidth all day. A "
       "push is also skipped when nothing changed since the last one."),
    _t("backup.retry_minutes", 30, int, 5, 1440,
       "How long a failed backup waits before trying again.",
       "Short retries hammer GitHub while you are offline; long ones leave a "
       "day's work unbacked-up after a brief outage."),
]}

_lock = threading.RLock()
_cache: dict[str, float | int] | None = None


def _stored() -> dict:
    global _cache
    with _lock:
        if _cache is not None:
            return _cache
        rows = {}
        try:
            for r in db.connect().execute(
                    "SELECT key, value FROM settings WHERE key LIKE 'tunable.%'"):
                try:
                    rows[r["key"][len("tunable."):]] = json.loads(r["value"])
                except Exception:
                    continue
        except Exception:
            # Before storage.configure(), or on a database that has not been
            # initialised yet. Defaults are still correct; the cache is left
            # unset so the next call retries rather than freezing the fallback.
            return {}
        _cache = rows
        return rows


def invalidate() -> None:
    global _cache
    with _lock:
        _cache = None


def get(key: str):
    """Resolve a tunable: environment, then stored, then default."""
    spec = REGISTRY.get(key)
    if spec is None:
        raise KeyError(f"unknown tunable {key!r}")

    raw = os.getenv(spec.env)
    if raw is not None and raw.strip():
        try:
            return spec.clamp(raw.strip())
        except (TypeError, ValueError):
            pass

    stored = _stored().get(key)
    if stored is not None:
        try:
            return spec.clamp(stored)
        except (TypeError, ValueError):
            pass
    return spec.default


def set_many(values: dict) -> dict:
    """Store tunables. Unknown keys and out-of-range values are reported back."""
    stored, rejected = {}, {}
    for key, value in values.items():
        spec = REGISTRY.get(key)
        if spec is None:
            rejected[key] = "unknown tunable"
            continue
        try:
            clamped = spec.clamp(value)
        except (TypeError, ValueError):
            rejected[key] = f"not a {spec.kind.__name__}"
            continue
        if clamped != spec.kind(value):
            rejected[key] = f"clamped to [{spec.minimum}, {spec.maximum}]"
        stored[key] = clamped

    if stored:
        ts = now_ms()
        with db.tx() as c:
            for key, value in stored.items():
                c.execute(
                    "INSERT INTO settings (key,value,updated_at) VALUES (?,?,?)"
                    " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
                    "                                updated_at=excluded.updated_at",
                    (f"tunable.{key}", json.dumps(value), ts),
                )
        invalidate()
    return {"stored": stored, "rejected": rejected}


def reset(key: str | None = None) -> int:
    with db.tx() as c:
        if key:
            cur = c.execute("DELETE FROM settings WHERE key=?", (f"tunable.{key}",))
        else:
            cur = c.execute("DELETE FROM settings WHERE key LIKE 'tunable.%'")
    invalidate()
    return cur.rowcount


def describe() -> list[dict]:
    """Every tunable, its current value, and where that value came from.

    Provenance is the useful column: "why is this 40" is answered by whether it
    came from an environment variable, the database, or the default.
    """
    stored = _stored()
    out = []
    for key, spec in sorted(REGISTRY.items()):
        env_value = os.getenv(spec.env)
        if env_value is not None and env_value.strip():
            source = "environment"
        elif key in stored:
            source = "saved"
        else:
            source = "default"
        out.append({
            "key": key, "value": get(key), "default": spec.default,
            "min": spec.minimum, "max": spec.maximum,
            "type": spec.kind.__name__, "source": source,
            "env": spec.env, "summary": spec.summary, "cost": spec.cost,
        })
    return out
