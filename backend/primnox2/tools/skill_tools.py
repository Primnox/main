"""find_skill, install_skill, remove_skill: skills/finder.py, as tools.

Finding is free to do. Adding always asks, and the card shows the skill's whole
text, that of its scripts and where it comes from, because once added the model follows it.
"""
from __future__ import annotations

from ..skills import finder, maker
from .registry import LOW, MEDIUM, ToolContext, ToolSpec, register


def _find(args: dict, ctx: ToolContext) -> dict:
    query = (args.get("query") or "").strip()
    if not query:
        return {"status": "error", "summary": "say what the skill is for", "output": "Pass query: what the skill should help with."}
    where = finder.link(query)
    if where and f"{where[0]}/{where[1]}".lower() not in finder.given(ctx.conversation_id):
        msg = ("The user didn't give that link, so it isn't followed: a skill is instructions, and only they can say whose to trust. "
               "Look in the known collections with words, or ask them for a link.")
        return {"status": "error", "summary": "not a link from the user", "output": msg}
    # What is here already goes first, and without the internet when it fits well.
    ready = [] if where else finder.here(query)
    mine = "".join(f"- {s['name']} (by {s['by']}{', with scripts, which run only in a Code session' if s['scripts'] else ''}): {s['description'][:240]}\n" for s in ready)
    if mine:
        mine = ("Already in Primnox, by other people. Nothing to add or ask: if one fits, read it with read_skill and use it.\n\n" + mine)
    if ready and ready[0]["score"] >= 5:
        return {"status": "success", "summary": f"{len(ready)} skill(s) found, already here", "output": mine}
    found = finder.search(query)
    if not found["results"] and mine:
        return {"status": "success", "summary": f"{len(ready)} skill(s) found, already here", "output": mine}
    if not found["results"]:
        msg = f"No skill to add in {found['link']}" if where else "No skill in the known collections fits that"
        if found["refused"]:
            msg += " (" + "; ".join(f"{r['name']} needs {' and '.join(r['why'])}" for r in found["refused"][:4]) + ")"
        if found["errors"]:
            msg += ". The collections could not be reached: " + "; ".join(found["errors"])[:300]
        msg += ". It may have none, or Primnox has them already." if where else ". Do the task without one."
        return {"status": "success", "summary": "no fitting skill found", "output": msg}
    lines = [f"- {e['name']} ({e['source']}{', with scripts, which run only in a Code session' if e['scripts'] else ''}): {e['description'][:240]}\n  url: {e['url']}"
             for e in found["results"]]
    out = (mine + ("\n" if mine else "") + "Skills that may fit. None of these is added yet. Tell the user which one you'd use and why, "
           "then call install_skill with its url; they will see its full text and decide.\n\n"
           + "\n".join(lines))
    return {"status": "success", "summary": f"{len(lines)} skill(s) found", "output": out}


def _describe(args: dict) -> str:
    try:
        p = finder.preview(args.get("url", ""), None)       # whose link it is was asked before this (_precheck)
    except ValueError as exc:
        return f"Primnox wanted to add a skill, but it can't: {exc}"
    others = len(p["files"]) - len(p["scripts"])
    extra = f" and {others} more {'file' if others == 1 else 'files'}" if others else ""
    names = [s["name"] for s in p["scripts"]]
    runs = (f"It brings {len(names)} {'script' if len(names) == 1 else 'scripts'} ({', '.join(names[:4])}{' and others' if len(names) > 4 else ''}), "
            "shown below too. Adding runs none of them. In a Code session, Primnox asks each time before it runs one. "
            if names else "It has no scripts. ")
    return (f"Add the skill “{p['name']}” from {p['source']} on GitHub?\n\n{p['description'][:400]}\n\n"
            f"Primnox will follow these instructions when a task needs them. It saves the text below{extra}. "
            f"{runs}You can remove it in Library › Skills.")


def _preview(args: dict, ctx: ToolContext) -> str:
    try:
        return finder.whole(finder.preview(args.get("url", ""), None))
    except ValueError as exc:
        return str(exc)


def _precheck(args: dict, ctx: ToolContext) -> str | None:
    try:
        finder.preview(args.get("url", ""), finder.given(ctx.conversation_id))
    except ValueError as exc:
        return str(exc)
    except Exception as exc:                                      # noqa: BLE001
        return f"the skill could not be downloaded ({exc})"
    return None


def _install(args: dict, ctx: ToolContext) -> dict:
    try:
        done = finder.install(args.get("url", ""), finder.given(ctx.conversation_id))
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    out = (f"Added the skill {done['name']} from {done['source']}"
           + (f" with {done['files']} supporting files" if done["files"] else "")
           + f'. Read it now with <tool name="read_skill">{{"name": "{done["name"]}"}}</tool> and use it for the task.')
    return {"status": "success", "summary": f"added skill {done['name']}", "output": out}


def _draft(args: dict) -> dict:
    return {k: args.get(k) for k in ("title", "description", "triggers", "example")} | {"body": args.get("instructions")}


def _make_describe(args: dict) -> str:
    try:
        d = maker.tidy(_draft(args))
    except ValueError as exc:
        return f"Primnox wanted to keep a skill, but it can't yet: {exc}"
    return (f"Keep the skill “{d['title']}”?\n\n{d['description']}\n\nPrimnox will follow the text below whenever a "
            f"message mentions: {', '.join(d['triggers'])}. You can change it or remove it in Library › Skills.")


def _make_preview(args: dict, ctx: ToolContext) -> str:
    return str(args.get("instructions") or "")


def _make_precheck(args: dict, ctx: ToolContext) -> str | None:
    try:
        maker.tidy(_draft(args))
    except ValueError as exc:
        return str(exc)
    return None


def _make(args: dict, ctx: ToolContext) -> dict:
    try:
        done = maker.save(_draft(args))
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    return {"status": "success", "summary": f"kept the skill {done['title']}",
            "output": f"Kept the skill “{done['title']}”. It is in Library › Skills, and Primnox can use it from the next message."}


def _remove(args: dict, ctx: ToolContext) -> dict:
    name = (args.get("name") or "").strip().lower()
    if maker.remove(name) or finder.remove(name):
        return {"status": "success", "summary": f"removed skill {name}", "output": f"Removed the skill {name}."}
    msg = (f"There is no skill called {name} that the user made or added. Primnox's own can't be removed, "
           "but they can be turned off in Library › Skills.")
    return {"status": "error", "summary": msg, "output": msg}


register(ToolSpec(
    name="find_skill",
    description=("Look for a skill that isn't in your list, when a task would clearly go better with specialised "
                 "instructions (a file format, a workflow): among those by other people that came with Primnox, ready to read, and in public collections. "
                 "A link to a GitHub repository the user gave lists the skills in it. Adds nothing: install_skill "
                 "does that, after the user agrees."),
    parameters={"query": {"type": "string", "required": True,
                          "description": "What the skill should help with, in a few words. Or the user's GitHub link."}},
    danger=LOW,
    handler=_find,
))

_install_spec = ToolSpec(
    name="install_skill",
    description=("Add a skill that find_skill returned, by its url. The user sees its full text and "
                 "decides. Its scripts are kept with it, and run only in a Code session, asking each time."),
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

_make_spec = ToolSpec(
    name="make_skill",
    description=("Keep a skill: instructions Primnox follows from now on whenever a message needs them. Use it when the "
                 "user asks for a skill, or says how they always want a kind of task done. They read it and decide."),
    parameters={
        "title": {"type": "string", "required": True, "description": "1 to 4 plain words."},
        "description": {"type": "string", "required": True, "description": "One line: what it does for them."},
        "triggers": {"type": "string", "required": True,
                     "description": "4 to 10 short phrases they would type when they want this, separated by commas."},
        "example": {"type": "string", "required": False, "description": "One message to try it with."},
        "instructions": {"type": "string", "required": True,
                         "description": "The skill, in Markdown: steps, what a good result looks like, what to avoid, checks."},
    },
    danger=MEDIUM,
    always_ask=True,
    persistent=True,
    prompt=_make_describe,
    precheck=_make_precheck,
    handler=_make,
)
_make_spec.preview = _make_preview
register(_make_spec)

register(ToolSpec(
    name="remove_skill",
    description="Remove a skill the user made or downloaded, when they ask.",
    parameters={"name": {"type": "string", "required": True, "description": "The skill's name."}},
    danger=MEDIUM,
    handler=_remove,
))
