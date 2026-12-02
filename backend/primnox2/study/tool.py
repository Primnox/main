"""`start_lesson`: the chat model decides when a conversation becomes a Study lesson.

The tool is always on offer and the model chooses: there is no keyword list
behind it. What the tool does is small. It puts the notice on the turn
(study/chat_offers.py), and the app, which already opens Study on that notice,
makes the lesson. Rules that are promises rather than judgement (nothing in an
incognito chat or a Code session, no more offers after three turned down) are
enforced there, and a refusal comes back to the model as the tool's result so it
simply answers in the chat.
"""
from __future__ import annotations

from collections import OrderedDict

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import chat_offers

# One lesson per reply. A model that calls the tool twice in a turn (it happens
# when a result is slow to come back) would otherwise put two notices on it.
_DONE: "OrderedDict[str, str]" = OrderedDict()
_DONE_MAX = 256

DESCRIPTION = (
    "Open a visual, step-by-step Study lesson for the person. Use it when they want to "
    "learn or understand something and watching it drawn step by step would teach it "
    "better than text: how an algorithm or data structure works, how a system or process "
    "flows, a worked maths example. mode \"open\" when they asked to be taught or for a "
    "lesson; mode \"offer\" when a lesson would help but they didn't ask, which puts an "
    "\"Open as a lesson\" button under your answer. Don't use it for quick facts or "
    "definitions, how-to instructions, debugging, writing tasks, anything about the "
    "current screen or code, or when a few lines answer the question. Call it first, "
    "before your reply, at most once.")


def _start_lesson(args: dict, ctx: ToolContext) -> dict:
    mode = str(args.get("mode") or "open").strip().lower()
    if mode not in ("open", "offer"):
        return {"status": "error", "summary": "mode must be open or offer",
                "output": 'mode is "open" (they asked for a lesson) or "offer" (a button under your answer).'}
    if ctx.turn_id and ctx.turn_id in _DONE:
        return {"status": "error", "summary": "a lesson is already on this reply",
                "output": f"A lesson on “{_DONE[ctx.turn_id]}” is already attached to this reply. "
                          "Don't start another; answer the person."}
    try:
        fn = chat_offers.open_lesson if mode == "open" else chat_offers.offer_lesson
        topic = fn(ctx.conversation_id, ctx.turn_id, args.get("topic"))
    except chat_offers.Refused as exc:
        return {"status": "error", "summary": "no lesson here", "output": str(exc)}
    if ctx.turn_id:
        _DONE[ctx.turn_id] = topic
        while len(_DONE) > _DONE_MAX:
            _DONE.popitem(last=False)
    if mode == "open":
        output = (f"A lesson on “{topic}” is opening in Study beside this chat. Don't teach it in "
                  "text: say in a sentence or two what it will walk through, and that they can "
                  "keep asking you here.")
    else:
        output = ("An \"Open as a lesson\" button now sits under your reply. Answer the question "
                  "properly here in the chat, and don't mention the button.")
    return {"status": "success", "summary": f"{mode}: {topic}", "output": output}


register(ToolSpec(
    name="start_lesson",
    description=DESCRIPTION,
    parameters={
        "topic": {"type": "string", "required": True,
                  "description": 'What the lesson is about, in a few words: "AVL rotations", '
                                 'not a sentence.'},
        "mode": {"type": "string", "required": False,
                 "description": '"open" (default) or "offer".'},
    },
    # Nothing to run and nothing left on disk: it adds a notice to this turn.
    danger=LOW,
    handler=_start_lesson,
))
