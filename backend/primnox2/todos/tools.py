"""The one tool for the person's to-do list."""
from __future__ import annotations

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from ..agenda import plain
from . import service


def _list(value) -> list:
    if value in (None, "", {}):
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _todo(args: dict, ctx: ToolContext) -> dict:
    changed, unknown = [], []
    try:
        added = service.add(_list(args.get("add")), ctx.conversation_id)
        changed += added
        for state in ("done", "drop"):
            for said in _list(args.get(state)):
                item = service.find(said)
                if item is None:
                    unknown.append(str(said.get("text") or said.get("id") if isinstance(said, dict) else said))
                    continue
                why = said.get("why") if isinstance(said, dict) else None
                changed.append(service.change(item["id"], state="done" if state == "done" else "dropped", why=why))
        for said in _list(args.get("due")):
            item = service.find(said)
            if item is None:
                unknown.append(str(said.get("text") or said.get("id") if isinstance(said, dict) else said))
            else:
                changed.append(service.change(item["id"], due=str(said.get("due") or "") if isinstance(said, dict) else ""))
    except service.TodoError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing more was changed.", "todos": changed}
    left = service.open_()
    said = []
    if changed:
        words = {"open": "Added", "done": "Done", "dropped": "Dropped"}
        new = {t["id"] for t in added}
        said += [f"{'On the list' if t['state'] == 'open' and t['id'] not in new else words[t['state']]}: "
                 f"{service.lines([t])[2:]}" + (f" ({t['why']})" if t["why"] else "") for t in changed]
    if unknown:
        said.append("Not found on the list, or it could be more than one, so nothing was changed for: " + "; ".join(unknown)
                    + ". Use the number.")
    if not said and args.get("add"):
        said.append("All of that is on the list already.")
    if not said:
        said.append("Only listed: nothing was changed.")          # a model took the listing for the doing (scheduler._todo_claim)
    said.append(f"Open now ({len(left)}):\n{service.lines(left)}" if left else "Nothing is left on the list.")
    told = {"said": plain.todos(changed, {t["id"] for t in added})} if changed else {}
    summary = f"{len(changed)} changed" if changed else f"{len(left)} open"
    return {"status": "error" if unknown and not changed else "success", "summary": summary, "output": "\n".join(said), **told,
            "todos": [{"id": t["id"], "text": t["text"], "state": t["state"], **({"why": t["why"]} if t["why"] else {}),
                       **({"due": t["due"], "all_day": t["all_day"]} if t["due"] is not None else {})} for t in changed]}


register(ToolSpec(
    name="todo", danger=LOW, persistent=True, handler=_todo,
    description=("The user's own to-do list, which lasts across chats. Use it for things the user will do: when they ask for "
                 "a to-do list, say what they have to do, or say one is done. With no arguments it lists what "
                 "is open. One can have a time it has to be done by, and the user is told when it comes. What happens at a time "
                 "(a dinner, a class) is calendar_add. One with a time shows on the calendar and reminds them by itself, so it "
                 "needs no event as well. Whether something belongs here, there or nowhere is yours to decide. Not for your own steps, or facts to remember."),
    parameters={
        "add": {"type": "array", "required": False, "items": {"type": "object"},
                "description": "Things to do, each short and starting with a verb, with due when the user said when, in their own words if unsure: "
                               "[{\"text\": \"Call the bank\", \"due\": \"2026-03-06T17:00\"}, {\"text\": \"Buy boxes\"}]."},
        "done": {"type": "array", "required": False, "items": {"type": "string"}, "description": "Those that are done, by number: [\"#12\"]."},
        "due": {"type": "array", "required": False, "items": {"type": "object"},
                "description": "New times for some on the list, \"\" for none: [{\"id\": \"#12\", \"due\": \"2026-03-06\"}]."},
        "drop": {"type": "array", "required": False, "items": {"type": "object"},
                 "description": "Those no longer needed, each with why: [{\"id\": \"#13\", \"why\": \"the party is off\"}]."},
    },
))
