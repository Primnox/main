"""A pull request title and description drafted from the branch (tracker 9.8).

The PR form in the Changes drawer asked for a title and a description from
nothing, after the commits already said what the branch does. It now asks the
active model for both as soon as the form opens and puts them in as a draft.
It never opens the pull request: the person reads, edits, and presses Open.

- It describes what the branch adds over its base: the commits in base..HEAD
  and the diff base...HEAD. Uncommitted changes aren't in a pull request, so
  they aren't in the draft either.
- The base is the remote's default branch when git knows it, else main or
  master, whichever exists and isn't the branch itself.
- A model that is down, slow or says nothing leaves the form empty, with a
  reason, never an error.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from . import project
from .commit_message import MAX_DIFF_CHARS, clean

log = logging.getLogger(__name__)

MAX_COMMITS = 30
BODY_MAX = 4_000

SYSTEM = (
    "You write GitHub pull request titles and descriptions. Reply with a JSON object "
    "{\"title\": \"...\", \"body\": \"...\"}. The title says what the branch does in at most "
    "72 characters, in the imperative, with no full stop. The body is short Markdown: a "
    "sentence or two on what changes and why, then a bullet list of the main changes. "
    "Describe only what the commits and the diff show; invent no issue numbers, tests or "
    "screenshots."
)
SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
    "required": ["title", "body"],
}


def _exists(folder: Path, ref: str) -> bool:
    try:
        project._run_git(folder, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        return True
    except project.GitError:
        return False


def base_branch(folder: Path, current: str | None) -> str | None:
    """The branch a pull request from `current` would go into, or None."""
    try:
        head = project._run_git(folder, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD").strip()
    except project.GitError:
        head = ""
    candidates = [head] if head else []
    candidates += ["origin/main", "origin/master", "main", "master"]
    for ref in candidates:
        name = ref.split("/", 1)[1] if ref.startswith("origin/") else ref
        if name == current:
            continue
        if _exists(folder, ref):
            return ref
    return None


def _branch_story(folder: Path) -> tuple[str, str, list[str], str]:
    """(branch, base, commit messages, diff) or GitError saying why there is
    nothing to describe."""
    status = project.git_status(folder)
    if not status.get("repo"):
        raise project.GitError(status.get("reason") or "This folder isn't a git repository.")
    branch = status.get("branch")
    if not branch:
        raise project.GitError("Not on a branch, so there's no pull request to describe.")
    base = base_branch(folder, branch)
    if base is None:
        raise project.GitError(f"There's no main or master branch to compare {branch} with.")
    log_out = project._run_git(folder, "log", f"-n{MAX_COMMITS}", "--format=%s%n%b%x1e", f"{base}..HEAD")
    commits = [c.strip() for c in log_out.split("\x1e") if c.strip()]
    if not commits:
        raise project.GitError(f"{branch} has no commits that {base} doesn't have.")
    stat = project._run_git(folder, "diff", "--stat", f"{base}...HEAD")
    diff = project._run_git(folder, "diff", f"{base}...HEAD")
    if len(stat) + len(diff) > MAX_DIFF_CHARS:
        room = max(0, MAX_DIFF_CHARS - len(stat))
        diff = diff[:room] + "\n… (the rest of the diff isn't shown)\n"
    return branch, base, commits, stat + "\n" + diff


def draft(folder: Path, *, call: Callable | None = None, conversation_id: str | None = None) -> dict:
    """{"title", "body", "base"} or {"title": "", "body": "", "base", "reason"}.
    Raises GitError only when there is nothing to describe."""
    branch, base, commits, diff = _branch_story(folder)
    asked = (
        f"Branch {branch}, into {base}.\n\nCommits (newest first):\n"
        + "\n".join(f"- {c}" for c in commits)
        + "\n\nThe change:\n" + diff
    )
    try:
        if call is None:
            # The session's own model, as for commit messages.
            from ..models import oneshot
            call = oneshot.for_conversation(conversation_id)
        result = call([{"role": "system", "content": SYSTEM}, {"role": "user", "content": asked}],
                      SCHEMA, max_tokens=700, timeout_s=60.0)
        data = getattr(result, "data", None)
        if isinstance(data, dict):
            title = clean(data.get("title")).split("\n", 1)[0]
            body = data.get("body") if isinstance(data.get("body"), str) else ""
            body = body.strip()
            if len(body) > BODY_MAX:
                body = body[:BODY_MAX].rstrip() + "\n\n…"
            if title:
                return {"title": title, "body": body, "base": base}
        return {"title": "", "body": "", "base": base,
                "reason": getattr(result, "error", None) or "The model gave no title."}
    except Exception as exc:
        log.warning("drafting a pull request did not finish", exc_info=True)
        return {"title": "", "body": "", "base": base, "reason": f"Couldn't reach the model ({type(exc).__name__})."}
