"""find_skill, install_skill, remove_skill: skills/finder.py, as tools.

Finding is free to do. Adding always asks, and the card shows the skill's whole
text and where it comes from, because once added the model follows it.
"""
from __future__ import annotations

from ..skills import finder
from .registry import LOW, MEDIUM, ToolContext, ToolSpec, register


def _find(args: dict, ctx: ToolContext) -> dict:
    query = (args.get("query") or "").strip()
    if not query:
        return {"status": "error", "summary": "say what the skill is for", "output": "Pass query: what the skill should help with."}
    found = finder.search(query)
    if not found["results"]:
        msg = "No skill in the known collections fits that"
        if found["skipped"]:
            msg += f" ({found['skipped']} close ones were written for another assistant's tools and would not work here)"
        if found["errors"]:
            msg += ". The collections could not be reached: " + "; ".join(found["errors"])[:300]
        msg += ". Do the task without one."
        return {"status": "success", "summary": "no fitting skill found", "output": msg}
    lines = [f"- {e['name']} ({e['source']}): {e['description'][:240]}\n  url: {e['url']}" for e in found["results"]]
    out = ("Skills that may fit. None is added yet. Tell the user which one you'd use and why, "
           "then call install_skill with its url; they will see its full text and decide.\n\n"
           + "\n".join(lines))
    return {"status": "success", "summary": f"{len(lines)} skill(s) found", "output": out}


def _describe(args: dict) -> str:
    try:
        p = finder.preview(args.get("url", ""))
    except ValueError as exc:
        return f"Primnox wanted to add a skill, but it can't: {exc}"
    extra = f" and {len(p['files'])} supporting text files" if p["files"] else ""
    return (f"Add the skill “{p['name']}” from {p['source']} on GitHub?\n\n{p['description'][:400]}\n\n"
            f"Primnox will follow these instructions when a task needs them. It saves the text below{extra}; "
            "no scripts are downloaded or run. You can remove it in Settings › Tools.")


def _preview(args: dict, ctx: ToolContext) -> str:
    try:
        return finder.preview(args.get("url", ""))["body"]
    except ValueError as exc:
        return str(exc)


def _precheck(args: dict, ctx: ToolContext) -> str | None:
    try:
        finder.preview(args.get("url", ""))
    except ValueError as exc:
        return str(exc)
    except Exception as exc:                                      # noqa: BLE001
        return f"the skill could not be downloaded ({exc})"
    return None


def _install(args: dict, ctx: ToolContext) -> dict:
    try:
        done = finder.install(args.get("url", ""))
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    out = (f"Added the skill {done['name']} from {done['source']}"
           + (f" with {done['files']} supporting files" if done["files"] else "")
           + f'. Read it now with <tool name="read_skill">{{"name": "{done["name"]}"}}</tool> and use it for the task.')
    return {"status": "success", "summary": f"added skill {done['name']}", "output": out}


def _remove(args: dict, ctx: ToolContext) -> dict:
    name = (args.get("name") or "").strip().lower()
    if finder.remove(name):
        return {"status": "success", "summary": f"removed skill {name}", "output": f"Removed the skill {name}."}
    msg = f"There is no downloaded skill called {name}. Primnox's own skills can't be removed."
    return {"status": "error", "summary": msg, "output": msg}


register(ToolSpec(
    name="find_skill",
    description=("Look for a skill Primnox doesn't have yet, in known public collections, when a task "
                 "would clearly go better with specialised instructions (a file format, a workflow). "
                 "Only skills that work with Primnox's tools are returned. Adds nothing: install_skill "
                 "does that, after the user agrees."),
    parameters={"query": {"type": "string", "required": True,
                          "description": "What the skill should help with, in a few words."}},
    danger=LOW,
    handler=_find,
))

_install_spec = ToolSpec(
    name="install_skill",
    description=("Add a skill that find_skill returned, by its url. The user sees its full text and "
                 "decides; only text is saved, never scripts."),
    parameters={"url": {"type": "string", "required": True, "description": "The url find_skill gave."}},
    danger=MEDIUM,
    always_ask=True,
    persistent=True,
    prompt=_describe,
    precheck=_precheck,
    handler=_install,
)
_install_spec.preview = _preview  # the card's code block: the instructions being added
register(_install_spec)

register(ToolSpec(
    name="remove_skill",
    description="Remove a skill the user downloaded, when they ask.",
    parameters={"name": {"type": "string", "required": True, "description": "The skill's name."}},
    danger=MEDIUM,
    handler=_remove,
))
