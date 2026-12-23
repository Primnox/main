"""The one tool for the person's to-do list."""
from __future__ import annotations

from ..tools.registry import LOW, ToolContext, ToolSpec, register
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
    except service.TodoError as exc:
        return {"status": "error", "summary": str(exc), "output": f"{exc} Nothing more was changed.", "todos": changed}
    left = service.open_()
    said = []
    if changed:
        words = {"open": "Added", "done": "Done", "dropped": "Dropped"}
        said += [f"{words[t['state']]}: #{t['id']} {t['text']}" + (f" ({t['why']})" if t["why"] else "") for t in changed]
    if unknown:
        said.append("Not found on the list, or it could be more than one, so nothing was changed for: " + "; ".join(unknown)
                    + ". Use the number.")
    if not said and args.get("add"):
        said.append("All of that is on the list already.")
    said.append(f"Open now ({len(left)}):\n{service.lines(left)}" if left else "Nothing is left on the list.")
    summary = f"{len(changed)} changed" if changed else f"{len(left)} open"
    return {"status": "error" if unknown and not changed else "success", "summary": summary, "output": "\n".join(said),
            "todos": [{"id": t["id"], "text": t["text"], "state": t["state"], **({"why": t["why"]} if t["why"] else {})} for t in changed]}


register(ToolSpec(
    name="todo", danger=LOW, persistent=True, handler=_todo,
    description=("The user's own to-do list, which lasts across chats. Use it for things the user will do: when they ask for "
                 "a to-do list, give you something to remember to do, or say one is done. With no arguments it lists what "
                 "is open. Not for your own steps, facts to remember, or things with a time (calendar_add)."),
    parameters={
        "add": {"type": "array", "required": False, "items": {"type": "string"},
                "description": "Things to do, each short and starting with a verb: [\"Call the bank\", \"Buy boxes\"]."},
        "done": {"type": "array", "required": False, "items": {"type": "string"}, "description": "Those that are done, by number: [\"#12\"]."},
        "drop": {"type": "array", "required": False, "items": {"type": "object"},
                 "description": "Those no longer needed, each with why: [{\"id\": \"#13\", \"why\": \"the party is off\"}]."},
    },
))
