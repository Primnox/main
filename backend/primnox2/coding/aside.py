"""A question on the side, and what fills the model's window.

ask() is Claude Code's /btw: the model reads the session as it stands and answers one
question. Nothing is written to the conversation, so the work is not steered by it, and
no tools are offered, so nothing can change because of it.

breakdown() is /context: how many tokens each part of the next request takes.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

MAX_QUESTION = 4000
MAX_ANSWER = 12_000
RECAP = ("In one or two short sentences: what is this session working on, what is done, and what is next? "
         "No preamble.")


def ask(conversation_id: str, question: str, *, stream: Callable[..., Iterable[str]] | None = None) -> str:
    from ..context import service as context
    from ..models import gateway
    question = (question or "").strip()
    if not question:
        raise ValueError("Type a question first.")
    if len(question) > MAX_QUESTION:
        raise ValueError(f"Keep the question under {MAX_QUESTION:,} characters.")
    bundle = context.build(conversation_id, question, extra_system=(
        "This is a side question about the session below. Answer it briefly from what is there. You have no "
        "tools here and nothing you say is kept in the session, so never say you will do something. If the "
        "answer isn't in the session, say so."))
    answer = "".join((stream or gateway.stream_completion)(list(bundle.messages), usage={})).strip()
    if not answer:
        raise RuntimeError("The model sent no answer. Try again in a moment.")
    return answer[:MAX_ANSWER]


def breakdown(conversation_id: str, folder: Path) -> dict:
    """Each part of the next request, in tokens, largest budget line last."""
    from ..context import service as context
    from ..tools import runtime
    from . import sessions, tools as code_tools
    cost = context.estimate_tokens
    prompt = runtime.system_prompt(conversation_id=conversation_id, user_text="")
    project = code_tools.prompt_block(folder, sessions.mode_for(conversation_id), conversation_id)
    found = code_tools.project_instructions(folder)
    own = cost(found[1]) if found else 0
    bundle = context.build(conversation_id, "", extra_system=prompt)
    system = sum(cost(m.get("content") or "") for m in bundle.messages if m.get("role") == "system")
    talk = sum(cost(m.get("content") or "") for m in bundle.messages if m.get("role") != "system")
    tools_cost = max(0, cost(prompt) - cost(project))
    session = max(0, cost(project) - own)
    parts = [
        {"name": "Tools and how to use them", "tokens": tools_cost},
        {"name": "Code session rules", "tokens": session},
        {"name": f"Project instructions ({found[0]})" if found else "Project instructions", "tokens": own},
        {"name": "Memory, files and the basics", "tokens": max(0, system - tools_cost - session - own)},
        {"name": "Conversation", "tokens": talk},
    ]
    used = sum(p["tokens"] for p in parts)
    return {"parts": parts, "used": used, "budget": bundle.budget, "free": max(0, bundle.budget - used),
            "dropped_turns": bundle.dropped_turns, "summarized_turns": bundle.summarized_turns}
