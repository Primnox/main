"""What the Code tab shows about a session's folder beyond the transcript:
its git state, a file's uncommitted diff, and opening it in another app.

All of it is read-only except opening the folder, and every path is held
inside the session's folder: a file is resolved (links included) and refused
unless it lands there.
"""
from __future__ import annotations

import difflib
import os
import shutil
import subprocess
from pathlib import Path

GIT_TIMEOUT_S = 15
MAX_FILES = 500
# An untracked file's "diff" is its whole text; past this it is described,
# not shown.
MAX_DIFF_BYTES = 400_000

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_STATUS = {
    "M": "modified", "A": "added", "D": "deleted", "R": "renamed",
    "C": "copied", "T": "modified", "U": "conflict",
}


def _git_exe() -> str | None:
    """git on PATH, else the copy GitHub Desktop ships (the only git on many
    Windows machines), else Git for Windows' usual place."""
    found = shutil.which("git")
    if found:
        return found
    desktop = Path(os.environ.get("LOCALAPPDATA", "")) / "GitHubDesktop"
    for exe in sorted(desktop.glob("app-*/resources/app/git/cmd/git.exe"), reverse=True):
        return str(exe)
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if root and (Path(root) / "Git" / "cmd" / "git.exe").is_file():
            return str(Path(root) / "Git" / "cmd" / "git.exe")
    return None


def _git(folder: Path, *args: str) -> subprocess.CompletedProcess:
    exe = _git_exe()
    if exe is None:
        raise FileNotFoundError("git")
    # Optional locks off: a status that refreshes the index would otherwise
    # take index.lock and fail a commit the person runs at the same moment.
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run([exe, "-c", "core.quotepath=false", "-C", str(folder), *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=GIT_TIMEOUT_S, env=env, creationflags=_NO_WINDOW)


def _label(xy: str) -> str:
    if xy == "??":
        return "untracked"
    if "U" in xy or xy in ("AA", "DD"):
        return "conflict"
    for ch in (xy[0], xy[1]):
        if ch in _STATUS:
            return _STATUS[ch]
    return "modified"


def _branch(head: str) -> tuple[str | None, int, int]:
    """'## main...origin/main [ahead 1, behind 2]' -> ('main', 1, 2)."""
    text = head[3:] if head.startswith("## ") else head
    ahead = behind = 0
    if "[" in text:
        text, _, extra = text.partition(" [")
        for part in extra.rstrip("]").split(","):
            word, _, n = part.strip().partition(" ")
            if n.isdigit():
                ahead = int(n) if word == "ahead" else ahead
                behind = int(n) if word == "behind" else behind
    if text.startswith("No commits yet on "):
        return text[len("No commits yet on "):], 0, 0
    if text.startswith("HEAD (no branch)"):
        return None, 0, 0
    return text.split("...")[0] or None, ahead, behind


def git_status(folder: Path) -> dict:
    """Branch, ahead/behind and the uncommitted files, or why there are none."""
    try:
        done = _git(folder, "status", "--porcelain=v1", "-b", "-z", "--untracked-files=normal")
    except FileNotFoundError:
        return {"repo": False, "reason": "Git isn't installed on this PC."}
    except subprocess.TimeoutExpired:
        return {"repo": False, "reason": "Git took too long to answer."}
    if done.returncode != 0:
        if "not a git repository" in (done.stderr or "").lower():
            return {"repo": False, "reason": "This folder isn't a git repository."}
        return {"repo": False, "reason": (done.stderr or "git status failed").strip().splitlines()[-1]}
    parts = done.stdout.split("\0")
    branch, ahead, behind = _branch(parts[0]) if parts and parts[0].startswith("##") else (None, 0, 0)
    files: list[dict] = []
    i = 1
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        xy, path = entry[:2], entry[3:]
        if xy[0] in "RC":
            i += 1  # -z puts a rename's old path in the next field
        files.append({"path": path.replace("\\", "/"), "status": _label(xy), "code": xy})
    return {"repo": True, "branch": branch, "ahead": ahead, "behind": behind,
            "files": files[:MAX_FILES], "truncated": len(files) > MAX_FILES}


class PathError(ValueError):
    pass


def _inside(folder: Path, rel: str) -> Path:
    target = (folder / rel).resolve()
    root = folder.resolve()
    if target != root and root not in target.parents:
        raise PathError(f"{rel} is outside this session's folder.")
    return target


def git_diff(folder: Path, rel: str) -> dict:
    """One file's uncommitted change as a unified diff.

    Tracked files diff against HEAD (staged and unstaged together, which is
    what "uncommitted" means to the person). A new, untracked file has no
    HEAD side, so its diff is its whole text, added."""
    target = _inside(folder, rel)
    rel = target.relative_to(folder.resolve()).as_posix()
    try:
        tracked = _git(folder, "ls-files", "--error-unmatch", "--", rel).returncode == 0
        if tracked:
            done = _git(folder, "diff", "HEAD", "--no-color", "--", rel)
            if done.returncode != 0:  # no commits yet: everything is staged
                done = _git(folder, "diff", "--cached", "--no-color", "--", rel)
            return {"path": rel, "diff": done.stdout, "binary": "Binary files" in done.stdout}
    except FileNotFoundError:
        raise PathError("Git isn't installed on this PC.")
    except subprocess.TimeoutExpired:
        raise PathError("Git took too long to answer.")
    if not target.is_file():
        return {"path": rel, "diff": "", "binary": False}
    if target.stat().st_size > MAX_DIFF_BYTES:
        return {"path": rel, "diff": "", "binary": False, "too_large": True}
    raw = target.read_bytes()
    if b"\0" in raw[:8000]:
        return {"path": rel, "diff": "", "binary": True}
    lines = raw.decode("utf-8", "replace").splitlines(keepends=True)
    diff = "".join(difflib.unified_diff([], lines, "/dev/null", f"b/{rel}"))
    return {"path": rel, "diff": diff, "binary": False}


def _vscode() -> str | None:
    """VS Code's own executable, never the code.cmd wrapper: a .cmd runs
    through cmd.exe, which would read a folder named "a & b" as two commands."""
    on_path = shutil.which("code")
    candidates = [Path(on_path).parent.parent / "Code.exe"] if on_path else []
    for root in (os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ.get("ProgramFiles", "")):
        if root:
            candidates.append(Path(root) / "Microsoft VS Code" / "Code.exe")
    return next((str(c) for c in candidates if c.is_file()), None)


def editors() -> dict:
    return {"vscode": _vscode() is not None}


def open_folder(folder: Path, target: str) -> None:
    if not folder.is_dir():
        raise PathError(f"{folder} no longer exists.")
    if target == "explorer":
        os.startfile(str(folder))  # type: ignore[attr-defined]  # Windows
        return
    if target == "vscode":
        exe = _vscode()
        if exe is None:
            raise PathError("VS Code isn't installed on this PC.")
        subprocess.Popen([exe, str(folder)], creationflags=_NO_WINDOW,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    raise PathError(f"Can't open the folder in {target!r}.")
