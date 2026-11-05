"""Primnox Core — a conversational engine built from scratch, with no training
and no other model inside it.

Every capability is hand-written and inspectable:

    text.py       normalising, tokenising, stemming
    nlu.py        intent scoring and entity extraction
    timeparse.py  "tomorrow at 5pm", "in 20 minutes"
    emotion.py    lexicon emotion detection with negation and intensity
    extract.py    durable facts out of first-person statements
    memory.py     structured long-term memory (profile, facts, projects, tasks, moods)
    context.py    follow-ups and pronouns, rebuilt from the visible conversation
    reasoning.py  exact arithmetic, opinions and decisions with stated reasons
    planner.py    day plans in time blocks, goals broken into steps
    creative.py   jokes, poems, stories, names, ideas, recommendations
    persona.py    Primnox's voice
    weights.py    weight-space programming: an intent network compiled, not trained
    intent_spec.py  the hand-written prototypes and synonyms it is compiled from
    spelling.py   typo repair, offered as a second reading and kept only if it helps
    assoc.py      associative memory — a modern Hopfield layer, written to, never trained
    evaluate.py   rules vs weights, measured on eval_set.py
    engine.py     PrimnoxCore — the orchestrator
    provider.py   the model-gateway adapter (PRIMNOX_PROVIDER=core)

Quick use:

    from primnox2.engine import PrimnoxCore, MemoryStore
    core = PrimnoxCore(MemoryStore("memory.json"))
    print(core.respond("I'm bored").text)
"""
from .engine import ENGINE_NAME, Action, PrimnoxCore, Reply, ToolResult
from .memory import MemoryStore

__all__ = ["ENGINE_NAME", "Action", "MemoryStore", "PrimnoxCore", "Reply", "ToolResult"]
