# Primnox Core

A conversational engine built from scratch: **no neural network, no training,
no other model, no network.** Every behaviour is a written rule in this folder,
so it starts instantly, runs on any machine, and every answer can be traced
back to the line that produced it.

```
python -m primnox2.engine            # chat in a terminal (memory: ~/.primnox_core/memory.json)
python -m primnox2.engine --bench    # latency over a scripted 26-turn conversation
python -m primnox2.engine --eval     # rules vs the weight-space network, measured
python run_core.py                   # the full Primnox backend with Core as the model
```

In the app: **Settings › Advanced › Use Primnox Core** (sets `PRIMNOX_PROVIDER=core`).

## What it does

| Capability | How, without a model |
|---|---|
| Natural conversation | Weighted intent patterns (`nlu.py`), a consistent voice (`persona.py`), varied phrasing seeded per message |
| Long-term memory | Structured store (`memory.py`): profile, likes/dislikes, attributes, goals, projects with progress notes, tasks, mood history. Contradictions replace old facts. Saved silently |
| Understanding context | Rebuilt from the visible transcript each turn (`context.py`): pending questions, "another one", "what do you think?" about the last thing said |
| Reasoning & decisions | Exact arithmetic on a whitelisted AST; opinion rules plus the user's own goals and preferences; X-or-Y decisions with a stated reason (`reasoning.py`) |
| Personalisation | Suggestions from what you're into, food picks that respect diet and allergies, "keep it short" and "no jokes" remembered |
| Planning | Day plans in time blocks around calendar events and fixed-time reminders, urgent first, a quick win first when you're tired. Goals broken into steps from templates (`planner.py`) |
| Tool use | Emits `<tool name="…">` calls (calendar_add, calendar_events, web_search, remember) when Primnox offers them, then finishes the reply from the result |
| Emotional awareness | Lexicon scoring with negation and intensity (`emotion.py`), and it adapts: gentler wording when you're down, a rough pattern noticed over the week |
| Proactive | Overdue reminders, things due soon, projects gone quiet, a run of rough days |
| Creative | Jokes, short poems and haiku, story starters, name ideas, brainstorms, recommendations (`creative.py`) |

## Weight-space programming

Two parts of the engine are neural networks whose weights are **written by
formula, never trained** — no loss, no gradients, no iteration, no data
beyond the text in this folder.

**Intent network** (`weights.py`, compiled from `intent_spec.py`). Two layers:
`h = W1·x` (one unit per hand-written prototype phrase, cosine similarity),
then a max-pool per intent. `W1` rows are each prototype's features — stemmed
words, character trigrams (typo tolerance), word pairs, synonym groups and
sentence form — weighted by IDF over the prototypes and normalised. 242
prototypes × ~1,200 features, sparse; `as_dense()` exports it as numpy
matrices. The rules still run first; the network is asked only when they are
unsure, and it is fenced in by hand-written constraints: it must match on
content (not just sentence shape), an intent's required words must be present
(a question about your memory mentions you), and a plain statement can only
be rerouted to the few intents statements express (bored, bye, thanks…).

**Spelling** (`spelling.py`) is a classic edit-distance corrector, not
weights. Its fix is a second reading, kept only when it is understood better
than the original — so "I'm taking a plane" never becomes a plan.

**Associative memory** (`assoc.py`). A modern Hopfield layer: storing a fact
appends its vector as a row of `X`; recall is `softmax(β·X·q)` — attention.
Memories are encoded with their words, trigrams and hand-written topics
(`lexicon.TOPICS`), so "what's my pet called?" finds "my dog's name is Rex",
and "continue the climate thing" picks the thesis over the latest project.
Writes are incremental: about 3 ms at the 2,000-memory cap.

### Measured (`--eval`)

| Set | Rules | Rules + weights |
|---|---|---|
| Held-out 2 — scored once, the number to quote | 29/45 (64%) | **39/45 (87%)** |
| … typos | 2/12 | 11/12 |
| … new phrasings | 9/13 | 12/13 |
| … plain statements that must not be rerouted | 18/20 | 16/20 |
| Memory recall — scored once | word overlap 4/15 | **associative 11/15** |

The trade-off is in the third row: the network understands far more, and
misreads about one plain statement in ten ("the movie was boring" as *you*
being bored). The dev set (105/105) was used while building and is not a
fair measure; held-out 1 informed two fixes and is no longer neutral either.
Add new held-out items rather than tuning against the existing ones.

## Honest limits

It understands what its rules cover, and that is wide for daily-assistant
work, but it is **not** a large language model:

- It has no world knowledge beyond the small catalogues here. For "what is X?"
  it says it doesn't know, or uses web search when Primnox has it switched on,
  and reports the snippets as snippets.
- It cannot write open-ended prose, essays or code, and it will not follow a
  sentence structure it has no pattern for. Unmatched messages get an honest
  follow-up question, not a guess dressed up as an answer.
- Its memory is its own file (`primnox_core_memory.json` in the data folder).
  Explicit "remember that …" requests are also mirrored into Primnox's Memory
  tab; inferred facts are not.

## Extending it

- New phrasing for an intent: add a pattern to `RULES` in `nlu.py`.
- New interest area or activity: add to `INTERESTS` in `lexicon.py`.
- New opinion: add a line to `OPINION_RULES` in `lexicon.py`.
- New skill: add a `_h_<intent>` method to `PrimnoxCore` in `engine.py`.

Tests: `tests/test_engine_core.py` (engine) and `tests/test_engine_provider.py`
(through the gateway and the real turn loop).
