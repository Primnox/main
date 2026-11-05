"""Understanding context — what this message means given the ones before it.

Rebuilt from the visible conversation every turn rather than held in a
session object, so it survives an app restart and can never disagree with
the transcript the user is looking at. The engine's own follow-up questions
use fixed wording (MARKERS), which is how a bare "yes" or "my thesis" is
recognised as the answer to the question just asked.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import nlu
from .text import content_words

# What the engine asks, verbatim, and what an answer to it fills.
MARKERS = {
    "project": "What are you working on at the moment?",
    "name": "What should I call you?",
    "reminder_time": "When should I remind you?",
    "tasks": "What's on your plate today?",
    "interests": "What are you into?",
    "confirm_plan": "Want me to break it into steps?",
    "confirm_search": "Want me to look it up?",
    "next_step": "What's the next step on it?",
    "confirm_task": "Want me to add that to your tasks?",
}

_TOPIC_INTENTS = frozenset({"chat", "opinion", "mood", "knowledge", "plan_goal", "decide", "search",
                            "creative_poem", "creative_story", "creative_names", "creative_ideas",
                            "recommend", "bored", "remember"})


@dataclass
class Context:
    history: list[tuple[str, str]] = field(default_factory=list)
    last_user: str = ""
    last_assistant: str = ""
    prev: nlu.Parse | None = None          # the previous user message, parsed
    awaiting: str | None = None
    topic: str = ""
    topic_text: str = ""

    @property
    def turn_index(self) -> int:
        return sum(1 for role, _ in self.history if role == "user")

    def previous_parses(self, now: datetime, limit: int = 6) -> list[nlu.Parse]:
        users = [t for r, t in self.history if r == "user"][-limit:]
        return [nlu.parse_cached(t, now) for t in reversed(users)]

    def assistant_said(self, needle: str) -> bool:
        return needle.lower() in self.last_assistant.lower()


def from_history(history: list[tuple[str, str]], now: datetime) -> Context:
    ctx = Context(history=list(history))
    for role, text in reversed(history):
        if role == "assistant" and not ctx.last_assistant:
            ctx.last_assistant = text
        if role == "user" and not ctx.last_user:
            ctx.last_user = text
        if ctx.last_user and ctx.last_assistant:
            break
    if ctx.last_user:
        ctx.prev = nlu.parse_cached(ctx.last_user, now)
    tail = ctx.last_assistant.rstrip()[-240:]
    for slot, marker in MARKERS.items():
        if marker in tail:
            ctx.awaiting = slot
            break
    for role, text in reversed(history[-8:]):
        if role != "user":
            continue
        p = nlu.parse_cached(text, now)
        words = content_words(text)
        if p.intent in _TOPIC_INTENTS and words:
            ctx.topic = " ".join(words[:6])
            ctx.topic_text = text
            break
    return ctx
