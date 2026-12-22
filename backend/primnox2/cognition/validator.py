"""The Validator — a deterministic, post-execution check on what a tool
call's own report does not say.

`tools/runtime.py::execute()` already validates ARGUMENTS before a handler
runs (`spec.validate(arguments)`) and negotiates PERMISSION before anything
happens. Neither checks the thing that actually went wrong once, measured:
`create_workspace` reported `"status": "success"` — correctly, the write
genuinely succeeded — and the model read that as "the deck exists" and told
the user so. A workspace stores text. Nothing had run and no PDF, PPTX or
image existed anywhere. The tool was not lying; "success" just meant a
narrower thing than the model (and the user reading its reply) assumed it
meant.

`tools/builtins.py::_saved_not_run()` fixed this — for exactly one call
site: `create_workspace`. `update_workspace` writes the same kind of files
through the same kind of "the write succeeded" status and had no such note,
so a model told to "fix the script that makes the PDF" could re-save it,
see `"status": "success"` again, and repeat the exact original mistake on
the very next turn. That gap — one good idea applied at one of its two call
sites — is what this module generalizes: one place a tool's OWN success can
be checked against what it actually claims, registered per tool name rather
than hand-rolled inside each handler that happens to need it.

Deliberately a fixed table of deterministic checks, not a model call. The
question "does this result actually mean what it appears to mean" is
exactly the kind of judgement `cognition/__init__.py` argues belongs in
code precisely because a small model already gets it wrong — asking the
SAME model to grade its own tool's output would not add a check, it would
add a second chance to make the identical mistake.
"""
from __future__ import annotations

import json
from typing import Callable

_DELIVERABLE_EXTENSIONS = (".pdf", ".pptx", ".docx", ".xlsx", ".png", ".jpg", ".zip")


def _parse_files(files) -> dict | None:
    if isinstance(files, str):
        try:
            files = json.loads(files)
        except (TypeError, ValueError):
            return None
    return files if isinstance(files, dict) and files else None


def _files_saved_not_run(files: dict, workspace_id: str = "") -> str:
    """The note `create_workspace` always carried — moved here so
    `update_workspace` can carry the same one instead of none at all.

    A script is run where it is, and the call is written out with its id. It said
    "run it with run_python" for every file until 2026-12-22, which a deck.js cannot
    be, and models then called run_workspace_script without the id."""
    scripts = [p for p in files if p.lower().endswith((".py", ".js"))]
    how = "run it with run_python."
    if workspace_id and scripts:
        which = f'"{scripts[0]}"' if len(scripts) == 1 else f"<the one to start: {', '.join(scripts)}>"
        how = (f'run it: <tool name="run_workspace_script">{{"workspace_id": "{workspace_id}", '
               f'"file": {which}}}</tool>')
    note = ("The files are stored. NOTHING WAS EXECUTED — a workspace holds "
            f"text. If this code was meant to produce something, {how}")
    binaries = [p for p in files if p.lower().endswith(_DELIVERABLE_EXTENSIONS)]
    if binaries:
        note += (f" Note that {', '.join(binaries)} cannot be produced this way "
                 "at all: a workspace stores text, so a file saved under that "
                 "name is not a real document.")
    return note


def _check_workspace_write(arguments: dict, result: dict) -> list[str]:
    if result.get("status") != "success":
        return []
    files = _parse_files(arguments.get("files"))
    if not files:
        return []
    return [_files_saved_not_run(files, str(result.get("workspace_id") or ""))]


# One entry per tool that needs a check beyond its own status/summary/output.
# A tool absent from this table is not unvalidated by policy — it simply has
# no known gap between what it reports and what actually happened yet. Add
# an entry the same way `create_workspace`'s gap was found: from a measured
# case where the model believed something its tool's own report did not
# actually establish.
VALIDATORS: dict[str, Callable[[dict, dict], list[str]]] = {
    "create_workspace": _check_workspace_write,
    "update_workspace": _check_workspace_write,
}


def validate(name: str, arguments: dict, result: dict) -> list[str]:
    """Notes to append to a tool's own output, or an empty list.

    Never raises. A validator that cannot run must cost the call nothing —
    the same guarantee every retrieval source behind `cognition/relevance.py`
    already keeps for the same reason: this is an enhancement layered on a
    result that already exists, not a gate the result has to pass to be
    returned. A broken check must not turn a working tool call into a
    failed one.
    """
    check = VALIDATORS.get(name)
    if check is None:
        return []
    try:
        return [note for note in check(arguments, result) if note]
    except Exception:
        return []
