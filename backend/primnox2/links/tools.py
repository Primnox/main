"""Tools for linking items: the model can say "this task is for that meeting"."""
from __future__ import annotations

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import service


def _line(item: dict) -> str:
    detail = f" · {item['detail']}" if item.get("detail") else ""
    how = {"made_in": " · the chat it was made in", "made_here": " · made in this chat", "reminder": " · its reminder",
           "about": " · what it is about", "step": " · a step", "part_of": " · the task it is a step of"}.get(item.get("how"), "")
    return f"- [{item['id']}] {item['kind']}: {item['title']}{detail}{how}"


def _link(args: dict, ctx: ToolContext) -> dict:
    try:
        both = service.link(args.get("first_id"), args.get("second_id"), origin="model")
    except service.LinkError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing was linked."}
    return {"status": "success", "summary": f"linked {both['a']['title']} and {both['b']['title']}",
            "output": "Linked:\n" + _line(both["a"]) + "\n" + _line(both["b"])}


register(ToolSpec(
    name="link_items", danger=LOW, persistent=True, handler=_link,
    description="Link two items so each shows the other: a task, a calendar event, a reminder, a note, or a chat "
                "(by id: task_…, cal_…, rem_…, ws_…, conv_…). E.g. a task to the meeting it is for.",
    parameters={
        "first_id": {"type": "string", "required": True},
        "second_id": {"type": "string", "required": True},
    },
))


def _linked(args: dict, ctx: ToolContext) -> dict:
    try:
        found = service.linked(str(args.get("item_id") or ""))
    except service.LinkError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    return {"status": "success", "summary": f"{len(found)} linked",
            "output": "\n".join(_line(i) for i in found) or "Nothing is linked to it."}


register(ToolSpec(
    name="linked_items", danger=LOW, handler=_linked,
    description="What is connected to an item: linked tasks, events, reminders, notes, the chat it was made in.",
    parameters={"item_id": {"type": "string", "required": True}},
))
