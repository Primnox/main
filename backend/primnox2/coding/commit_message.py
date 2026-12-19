"""A commit message drafted from the uncommitted diff.

Committing from the Changes drawer meant writing the message by hand, which is
the one step of the loop the person had to do from nothing. The drawer now
asks the active model for one as soon as there is something to commit, and
puts it in the box as a draft. It never commits: the person reads it, edits it
if they like, and presses Commit.

- It reads only the files being committed (the ticked ones, or all).
- It shows the model the repository's last few subjects, so the draft follows
  the house style ("Fix …", "feat: …", tense, length) instead of a generic one.
- A model that is down, slow or says nothing leaves the box empty, with a
  reason, never an error in the dialog.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Callable

from . import project

log = logging.getLogger(__name__)

MAX_DIFF_CHARS = 12_000     # enough to say what changed; a commit message needs no more
MAX_FILE_CHARS = 4_000      # one big file must not crowd out the rest
SUBJECT_MAX = 72
RECENT = 8

SYSTEM = (
    "You write git commit messages. Reply with a JSON object {\"message\": \"...\"}. "
    "The first line is a subject of at most 72 characters saying what the change does, "
    "in the imperative (\"Fix…\", \"Add…\"), with no full stop. If the change needs it, "
    "add a blank line and a short body saying why. Follow the style of the repository's "
    "recent subjects when there are any. Describe only what the diff shows."
)
SCHEMA = {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}

_FENCE = re.compile(r"^```[a-z]*\s*|\s*```$", re.I)


def clean(raw: object) -> str:
    if not isinstance(raw, str):
        return ""
    text = _FENCE.sub("", raw.strip()).strip()
    lines = text.splitlines()
    if not lines:
        return ""
    subject = re.sub(r"^(commit message|message|subject)\s*:\s*", "", lines[0].strip(), flags=re.I)
    subject = subject.strip(" \"'`").rstrip(".").strip()
    if len(subject) > SUBJECT_MAX:
        cut = subject[:SUBJECT_MAX]
        space = cut.rfind(" ")
        subject = (cut[:space] if space > SUBJECT_MAX // 2 else cut).rstrip(" ,;:-")
    body = "\n".join(l.rstrip() for l in lines[1:]).strip().strip("\"'`").strip()
    return f"{subject}\n\n{body}" if body else subject


def _diff(folder: Path, paths: list[str] | None) -> str:
    status = project.git_status(folder)
    if not status.get("repo"):
        raise project.GitError(status.get("reason") or "This folder isn't a git repository.")
    files = [f["path"] for f in status["files"]]
    if paths:
        wanted = {p.replace("\\", "/") for p in paths}
        files = [f for f in files if f in wanted]
    if not files:
        raise project.GitError("There's nothing to commit.")
    parts: list[str] = []
    used = 0
    for rel in files:
        try:
            d = project.git_diff(folder, rel)
        except project.PathError:
            continue
        if d.get("binary"):
            piece = f"Binary file changed: {rel}\n"
        elif d.get("too_large"):
            piece = f"Large file changed: {rel}\n"
        else:
            piece = d.get("diff") or f"Changed: {rel}\n"
            if len(piece) > MAX_FILE_CHARS:
                piece = piece[:MAX_FILE_CHARS] + f"\n… ({rel} continues)\n"
        if used + len(piece) > MAX_DIFF_CHARS:
            rest = len(files) - len(parts)
            parts.append(f"… and {rest} more changed file(s) not shown.\n")
            break
        parts.append(piece)
        used += len(piece)
    return "".join(parts)


def _recent_subjects(folder: Path) -> list[str]:
    try:
        out = project._run_git(folder, "log", f"-n{RECENT}", "--format=%s")
    except project.GitError:
        return []        # a repository with no commits yet
    return [l for l in out.splitlines() if l.strip()]


def draft(folder: Path, paths: list[str] | None, *, call: Callable | None = None,
          conversation_id: str | None = None) -> dict:
    """{"message": draft} or {"message": "", "reason": why}. Raises GitError
    only when there is nothing to draft for (no repo, nothing changed)."""
    diff = _diff(folder, paths)
    recent = _recent_subjects(folder)
    asked = (("Recent subjects in this repository:\n" + "\n".join(f"- {s}" for s in recent) + "\n\n")
             if recent else "") + "The change:\n" + diff
    try:
        if call is None:
            # The session's own model: the diff went to the active one, so a
            # session kept on a local model sent its code to the cloud.
            from ..models import oneshot
            call = oneshot.for_conversation(conversation_id)
        result = call([{"role": "system", "content": SYSTEM}, {"role": "user", "content": asked}],
                      SCHEMA, max_tokens=300, timeout_s=60.0)
        data = getattr(result, "data", None)
        message = clean(data.get("message")) if isinstance(data, dict) else ""
        if message:
            return {"message": message}
        return {"message": "", "reason": getattr(result, "error", None) or "The model gave no message."}
    except Exception as exc:
        log.warning("drafting a commit message did not finish", exc_info=True)
        return {"message": "", "reason": f"Couldn't reach the model ({type(exc).__name__})."}
