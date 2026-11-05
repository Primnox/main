# Primnox Core

A conversational engine built from scratch: **no neural network, no training,
no other model, no network.** Every behaviour is a written rule in this folder,
so it starts instantly, runs on any machine, and every answer can be traced
back to the line that produced it.

```
python -m primnox2.engine            # chat in a terminal (memory: ~/.primnox_core/memory.json)
python -m primnox2.engine --bench    # latency over a scripted 26-turn conversation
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
