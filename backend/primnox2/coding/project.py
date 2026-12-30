"""What the Code tab shows about a session's folder beyond the transcript:
its git state, a file's uncommitted diff, and opening it in another app.

All of it is read-only except opening the folder, and every path is held
inside the session's folder: a file is resolved (links included) and refused
unless it lands there.
"""
from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from ..child_env import child_env
from . import safe_git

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
    argv, env = safe_git.prepare(exe, folder, args, timeout=GIT_TIMEOUT_S, flags=_NO_WINDOW)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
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


def _inside(folder: Path, rel: str, also: "list[Path] | tuple" = ()) -> Path:
    """`also`: folders added to the session (dirs.py). Only looking at a file
    passes them; git and commits stay with the session's own folder."""
    target = (folder / rel).resolve()
    if not any(target == root or root in target.parents for root in (folder.resolve(), *also)):
        raise PathError(f"{rel} is outside this session's folder.")
    return target


def _name_of(folder: Path, target: Path) -> str:
    root = folder.resolve()
    return target.relative_to(root).as_posix() if target == root or root in target.parents else target.as_posix()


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
            return _with_hash({"path": rel, "diff": done.stdout, "binary": "Binary files" in done.stdout})
    except FileNotFoundError:
        raise PathError("Git isn't installed on this PC.")
    except subprocess.TimeoutExpired:
        raise PathError("Git took too long to answer.")
    if not target.is_file():
        return _with_hash({"path": rel, "diff": "", "binary": False})
    if target.stat().st_size > MAX_DIFF_BYTES:
        return _with_hash({"path": rel, "diff": "", "binary": False, "too_large": True})
    raw = target.read_bytes()
    if b"\0" in raw[:8000]:
        return _with_hash({"path": rel, "diff": "", "binary": True})
    lines = raw.decode("utf-8", "replace").splitlines(keepends=True)
    diff = "".join(difflib.unified_diff([], lines, "/dev/null", f"b/{rel}"))
    return _with_hash({"path": rel, "diff": diff, "binary": False, "untracked": True})


def _with_hash(result: dict) -> dict:
    """A fingerprint of the diff as shown, so a hunk is only ever rejected from
    the change the person was looking at (revert_hunk)."""
    import hashlib
    result["hash"] = hashlib.sha256(result["diff"].encode("utf-8", "replace")).hexdigest()[:20]
    return result


def _diff_bytes(folder: Path, rel: str) -> bytes:
    exe = _git_exe()
    if exe is None:
        raise PathError("Git isn't installed on this PC.")
    for args in (("diff", "HEAD", "--no-color", "--", rel), ("diff", "--cached", "--no-color", "--", rel)):
        argv, env = safe_git.prepare(exe, folder, args, timeout=GIT_TIMEOUT_S, flags=_NO_WINDOW)
        done = subprocess.run(argv, capture_output=True, timeout=GIT_TIMEOUT_S, env=env, creationflags=_NO_WINDOW)
        if done.returncode == 0:
            return done.stdout
    raise PathError("Git couldn't read the change.")


class StaleDiff(PathError):
    """The file changed after its diff was shown."""


def revert_hunk(folder: Path, rel: str, index: int, seen: str) -> dict:
    """Put one hunk of a file's uncommitted change back as it is in the last
    commit (tracker 9.4). Everything else in the file stays. Refused, with
    nothing changed, for a file that changed since `seen` was shown, a new
    file (rejecting it would delete it), or a hunk that isn't there."""
    import tempfile
    current = git_diff(folder, rel)
    rel = current["path"]
    if current.get("untracked") or "\nnew file mode" in current["diff"] or current["diff"].startswith("--- /dev/null"):
        raise PathError("This is a new file, so rejecting it would delete it. "
                        "Use Undo file changes to remove it.")
    if current["hash"] != seen:
        raise StaleDiff("This file changed since it was shown. Look at it again before rejecting a part.")
    if current.get("binary") or not current["diff"]:
        raise PathError("There is no change here to reject.")
    # The patch is cut from git's bytes, not the text shown: read as text,
    # "\r\n" became "\n" and a file with Windows line endings (most, on
    # Windows) refused every patch.
    raw = _diff_bytes(folder, rel)
    lines = raw.splitlines(keepends=True)
    starts = [i for i, l in enumerate(lines) if l.startswith(b"@@")]
    if not isinstance(index, int) or index < 0 or index >= len(starts):
        raise PathError("That part of the change isn't there any more. Look at the file again.")
    header = lines[:starts[0]]
    end = starts[index + 1] if index + 1 < len(starts) else len(lines)
    patch = b"".join(header + lines[starts[index]:end])
    # Written beside nothing of the person's: a temp file outside the folder.
    with tempfile.NamedTemporaryFile("wb", suffix=".patch", delete=False) as f:
        f.write(patch)
        patch_path = f.name
    try:
        done = _git(folder, "apply", "-R", "--whitespace=nowarn", patch_path)
    except FileNotFoundError:
        raise PathError("Git isn't installed on this PC.")
    except subprocess.TimeoutExpired:
        raise PathError("Git took too long to answer.")
    finally:
        try:
            os.unlink(patch_path)
        except OSError:
            pass
    if done.returncode != 0:
        raise PathError("Git couldn't put that part back: " + (done.stderr or done.stdout).strip()[:300])
    return git_diff(folder, rel)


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
        subprocess.Popen([exe, str(folder)], creationflags=_NO_WINDOW, env=child_env(),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    raise PathError(f"Can't open the folder in {target!r}.")


# ── Files: quick open, @-mentions and the preview ───────────────────────────
MAX_INDEX = 20_000
MAX_PREVIEW_BYTES = 400_000


# Walking a large repository takes most of a second, and quick open asks on
# every keystroke. The folder's file list is kept this long, so typing filters
# it in memory. A file Primnox makes, or a command of its might have, drops the list
# (files_changed); one made elsewhere is looked for again when nothing fits.
INDEX_TTL_S = 15.0
LOOK_AGAIN_S = 1.0
_index: dict[str, tuple[float, list[str], bool]] = {}


def files_changed(at: Path) -> None:
    """Forget the lists of the folders `at` is in. "No file name has theme in it", said Find a file, right after
    theme.js was written: the list was a few seconds old."""
    at = at.resolve()
    for key in list(_index):
        if at == Path(key) or Path(key) in at.parents:
            _index.pop(key, None)


def _files_of(root: Path, keep_s: float = INDEX_TTL_S) -> tuple[list[str], bool]:
    key = str(root)
    hit = _index.get(key)
    if hit and time.monotonic() - hit[0] < keep_s:
        return hit[1], hit[2]
    from .tools import SKIP_DIRS
    rels: list[str] = []
    truncated = False
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in filenames:
            if len(rels) >= MAX_INDEX:
                truncated = True
                break
            rels.append((Path(dirpath) / name).relative_to(root).as_posix())
        if truncated:
            break
    if len(_index) > 32:
        _index.clear()
    _index[key] = (time.monotonic(), rels, truncated)
    return rels, truncated


def list_files(folder: Path, query: str = "", limit: int = 50, also: "list[Path] | tuple" = ()) -> dict:
    """Files of the folder whose path matches `query` (in order, not
    necessarily together: "cvw" finds CodeView.tsx), best first.

    The same folders the code tools skip are skipped here, so what can be
    mentioned is what Primnox would read."""
    q = query.strip().lower().replace("\\", "/")
    for keep_s in (INDEX_TTL_S, LOOK_AGAIN_S):
        rels, truncated = _files_of(folder.resolve(), keep_s)
        for extra in also:                          # named by their full path, as the tools name them
            more, cut = _files_of(extra, keep_s)
            rels, truncated = rels + [f"{extra.as_posix()}/{r}" for r in more], truncated or cut
        found: list[tuple[float, str]] = []
        for rel in rels:
            low = rel.lower()
            score = _match(q, low, low.rsplit("/", 1)[-1]) if q else -rel.count("/")
            if score is not None:
                found.append((score, rel))
        if found:
            break
    found.sort(key=lambda t: (-t[0], len(t[1]), t[1]))
    return {"files": [r for _, r in found[:limit]], "truncated": truncated}


def _match(q: str, rel: str, name: str) -> float | None:
    """A score when every character of q appears in order in rel, else None.
    A hit in the file name, at a word start, or in one run scores higher."""
    if q in name:
        return 100 - name.index(q) + (20 if name.startswith(q) else 0)
    if q in rel:
        return 60 - rel.index(q) / 10
    i = 0
    score = 0.0
    last = -2
    for ch in q:
        j = rel.find(ch, i)
        if j < 0:
            return None
        score += 2 if j == last + 1 else (1.5 if j == 0 or rel[j - 1] in "/._-" else 0.5)
        last, i = j, j + 1
    return score


def read_file(folder: Path, rel: str, also: "list[Path] | tuple" = ()) -> dict:
    target = _inside(folder, rel, also)
    rel = _name_of(folder, target)
    if not target.is_file():
        raise PathError(f"{rel} is not a file.")
    size = target.stat().st_size
    if size > MAX_PREVIEW_BYTES:
        return {"path": rel, "text": "", "binary": False, "too_large": True, "size": size}
    raw = target.read_bytes()
    if b"\0" in raw[:8000]:
        return {"path": rel, "text": "", "binary": True, "size": size}
    return {"path": rel, "text": raw.decode("utf-8", "replace"), "binary": False, "size": size}


# ── Git actions the person starts (commit, push, branches, PR) ──────────────
PUSH_TIMEOUT_S = 120


class GitError(RuntimeError):
    pass


def init_repo(folder: Path) -> dict:
    """Make the folder a git repository, so its changes can be seen, committed and
    put back. The Changes pane's Uncommitted tab said "This folder isn't a git
    repository." and offered nothing to do about it."""
    if git_status(folder).get("repo"):
        raise GitError("This folder is already a git repository.")
    _run_git(folder, "init")
    return git_status(folder)


def _run_git(folder: Path, *args: str, timeout: int = GIT_TIMEOUT_S) -> str:
    exe = _git_exe()
    if exe is None:
        raise GitError("Git isn't installed on this PC.")
    try:
        argv, env = safe_git.prepare(exe, folder, args, timeout=timeout, flags=_NO_WINDOW)
        done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise GitError(f"git {args[0]} took too long to answer.")
    if done.returncode != 0:
        msg = (done.stderr or done.stdout or f"git {args[0]} failed").strip()
        raise GitError(msg.splitlines()[-1] if len(msg) > 400 else msg)
    return (done.stdout or "") + (done.stderr or "")


def commit(folder: Path, message: str, paths: list[str] | None = None) -> dict:
    """Stage `paths` (every change when None) and commit them."""
    message = (message or "").strip()
    if not message:
        raise GitError("Write a commit message first.")
    if paths:
        rels = [_inside(folder, p).relative_to(folder.resolve()).as_posix() for p in paths]
        _run_git(folder, "add", "-A", "--", *rels)
        out = _run_git(folder, "commit", "-m", message, "--", *rels)
    else:
        _run_git(folder, "add", "-A")
        out = _run_git(folder, "commit", "-m", message)
    sha = _run_git(folder, "rev-parse", "--short", "HEAD").strip()
    return {"ok": True, "sha": sha, "output": out.strip()}


def push(folder: Path) -> dict:
    """Push the current branch, setting its upstream the first time."""
    branch = _run_git(folder, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if branch == "HEAD":
        raise GitError("There's no branch checked out to push.")
    remotes = _run_git(folder, "remote").split()
    if not remotes:
        raise GitError("This repository has no remote to push to yet. Add one with "
                       "git remote add origin <url> (the terminal can run it).")
    remote = "origin" if "origin" in remotes else remotes[0]
    try:
        _run_git(folder, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
        out = _run_git(folder, "push", timeout=PUSH_TIMEOUT_S)
    except GitError as exc:
        if "no upstream" not in str(exc).lower() and "@{u}" not in str(exc):
            raise
        out = _run_git(folder, "push", "-u", remote, branch, timeout=PUSH_TIMEOUT_S)
    return {"ok": True, "branch": branch, "output": out.strip()}


def branches(folder: Path) -> dict:
    out = _run_git(folder, "for-each-ref", "--sort=-committerdate",
                   "--format=%(refname:short)\t%(HEAD)", "refs/heads")
    rows = [ln.split("\t") for ln in out.splitlines() if ln.strip()]
    return {"branches": [r[0] for r in rows],
            "current": next((r[0] for r in rows if len(r) > 1 and r[1] == "*"), None)}


def commits(folder: Path, limit: int = 30) -> dict:
    """The newest commits on the current branch, for "Review a commit"."""
    limit = max(1, min(int(limit), 100))
    try:
        out = _run_git(folder, "log", f"-{limit}", "--format=%H%x1f%h%x1f%s%x1f%an%x1f%cr")
    except GitError:
        return {"commits": []}  # a repository with no commits yet
    rows = [ln.split("\x1f") for ln in out.splitlines() if ln.strip()]
    return {"commits": [{"sha": r[0], "short": r[1], "subject": r[2], "author": r[3], "when": r[4]}
                        for r in rows if len(r) == 5]}


_BRANCH_OK = re.compile(r"^(?!-)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]{1,120}(?<![./])$")


NEW_PROJECTS = Path.home() / "Primnox projects"


def new_project(name: str = "") -> Path:
    """An empty folder for "Start something new", made a git repository when git
    is installed so the session's changes can be seen and put back. Under
    ~/Primnox projects, named from `name` or the time, never reusing a folder."""
    # Only what a file name can't hold goes: keeping English letters alone called a project asked for in
    # Hindi "Untitled". Windows also keeps a few names for itself, whatever follows the dot.
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]+', "", (name or "").strip())[:60].strip(" .-")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", slug):
        slug = f"Project {slug}"
    slug = slug or time.strftime("Untitled %Y-%m-%d %H%M")
    target, n = NEW_PROJECTS / slug, 2
    while target.exists():
        target = NEW_PROJECTS / f"{slug} {n}"
        n += 1
    target.mkdir(parents=True)
    try:
        _run_git(target, "init")
    except GitError:
        pass          # no git: still a folder to work in, without changes to show
    return target


def folder_branches(folder: str) -> dict:
    """Branches of a folder before any session exists, for the start screen.
    A folder that isn't a repository, or a PC without git, has none."""
    path = Path(folder or "")
    try:
        there = bool(folder) and path.is_dir()
    except (OSError, ValueError):       # a name too long for the disk, or one with a NUL in it
        there = False
    if not there:
        return {"branches": [], "current": None, "repo": False}
    try:
        return {**branches(path), "repo": True}
    except GitError:
        return {"branches": [], "current": None, "repo": False}


def checkout(folder: Path, branch: str, create: bool = False) -> dict:
    branch = (branch or "").strip()
    if not _BRANCH_OK.match(branch):
        raise GitError(f"{branch!r} isn't a usable branch name.")
    _run_git(folder, *(["switch", "-c", branch] if create else ["switch", branch]))
    return {"ok": True, "branch": branch}


def _gh_exe() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for root in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        for sub in ("GitHub CLI/gh.exe", "Programs/GitHub CLI/gh.exe"):
            if root and (Path(root) / sub).is_file():
                return str(Path(root) / sub)
    return None


def create_pr(folder: Path, title: str, body: str = "", draft: bool = False) -> dict:
    """Open a pull request for the current branch with the GitHub CLI."""
    exe = _gh_exe()
    if exe is None:
        raise GitError("The GitHub CLI (gh) isn't installed, so Primnox can't open a pull request.")
    title = (title or "").strip()
    if not title:
        raise GitError("Give the pull request a title.")
    args = [exe, "pr", "create", "--title", title, "--body", body or ""]
    if draft:
        args.append("--draft")
    try:
        done = subprocess.run(args, cwd=str(folder), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=PUSH_TIMEOUT_S, creationflags=_NO_WINDOW,
                              env=child_env(GH_PROMPT_DISABLED="1"))
    except subprocess.TimeoutExpired:
        raise GitError("gh took too long to answer.")
    if done.returncode != 0:
        raise GitError((done.stderr or done.stdout or "gh pr create failed").strip())
    url = next((w for w in (done.stdout or "").split() if w.startswith("https://")), "")
    return {"ok": True, "url": url, "output": (done.stdout or "").strip()}


def tools() -> dict:
    return {"gh": _gh_exe() is not None, "git": _git_exe() is not None}


# ── A worktree for a session of its own ─────────────────────────────────────
def add_worktree(folder: Path, name: str, from_branch: str | None = None) -> Path:
    """A new branch checked out in its own folder beside the work, so a
    session can change files without touching what is checked out now.

    Made under <repo>/.primnox/worktrees/<name>, and that folder is kept out
    of git status by the repository's own info/exclude, not its .gitignore."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or "").strip()).strip("-.").lower()[:48]
    if not slug:
        slug = time.strftime("session-%Y%m%d-%H%M%S")
    top = Path(_run_git(folder, "rev-parse", "--show-toplevel").strip())
    base = top / ".primnox" / "worktrees"
    target = base / slug
    # A deleted worktree folder leaves its branch behind, so a name is free only
    # when both are: checking the folder alone failed with git's "a branch named
    # 'primnox/…' already exists" for the second session of the same name.
    taken = set(_run_git(top, "branch", "--list", "primnox/*", "--format=%(refname:short)").split())
    n = 2
    while target.exists() or f"primnox/{target.name}" in taken:
        target = base / f"{slug}-{n}"
        n += 1
    branch = f"primnox/{target.name}"
    try:
        _run_git(top, "rev-parse", "--verify", "--quiet", "HEAD")
    except GitError:
        # A repository with no commits has no HEAD to branch from; git said only
        # "invalid reference: HEAD".
        raise GitError("This repository has no commits yet, so there is nothing to start a worktree from. "
                       "Commit once, or turn off \u201cUse a new worktree\u201d.")
    # From the branch chosen on the start screen, or from what is checked out.
    start = (from_branch or "").strip() or "HEAD"
    if start != "HEAD" and not _BRANCH_OK.match(start):
        raise GitError("That isn't a branch name git can use. Pick one from the list.")
    _run_git(top, "worktree", "add", "-b", branch, str(target), start, timeout=60)
    try:
        exclude = Path(_run_git(top, "rev-parse", "--git-path", "info/exclude").strip())
        if not exclude.is_absolute():
            exclude = top / exclude
        lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.is_file() else []
        if "/.primnox/" not in lines:
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a", encoding="utf-8") as f:
                f.write("\n/.primnox/\n")
    except (OSError, GitError):
        pass
    return target


def _worktrees(folder: Path) -> list[dict]:
    """`git worktree list --porcelain`, as rows: path, branch (short), and
    whether it is the main one (always the first)."""
    out = _run_git(folder, "worktree", "list", "--porcelain")
    rows: list[dict] = []
    cur: dict = {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                rows.append(cur)
            cur = {}
            continue
        key, _, value = line.partition(" ")
        if key == "worktree":
            cur = {"path": value, "branch": None, "main": not rows}
        elif key == "branch":
            cur["branch"] = value.removeprefix("refs/heads/")
    return rows


def _same(a: str | Path, b: str | Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def worktree_info(folder: Path) -> dict | None:
    """For a session working in a worktree Primnox made: its branch, the main
    folder and the branch checked out there, and how far each has moved.
    None for any other folder."""
    try:
        rows = _worktrees(folder)
        top = _run_git(folder, "rev-parse", "--show-toplevel").strip()
    except GitError:
        return None
    me = next((r for r in rows if _same(r["path"], top)), None)
    if me is None or me["main"] or not (me.get("branch") or "").startswith("primnox/"):
        return None
    main = rows[0]
    info = {"branch": me["branch"], "folder": me["path"], "main_folder": main["path"],
            "main_branch": main.get("branch"), "ahead": 0, "behind": 0,
            "dirty": bool(_run_git(folder, "status", "--porcelain").strip())}
    if main.get("branch"):
        counts = _run_git(folder, "rev-list", "--left-right", "--count",
                          f"{main['branch']}...{me['branch']}").split()
        if len(counts) == 2:
            info["behind"], info["ahead"] = int(counts[0]), int(counts[1])
    return info


def merge_worktree(folder: Path) -> dict:
    """Bring a worktree session's commits into the branch checked out in the
    main folder. Nothing is left half-done: with uncommitted changes on either
    side it refuses, and on a conflict it backs the merge out and names the
    files, so the person (or the session) can resolve them on the branch."""
    info = worktree_info(folder)
    if info is None:
        raise GitError("This session isn't working in a worktree Primnox made.")
    if info["dirty"]:
        raise GitError("This worktree has changes that aren't committed yet. Commit them first.")
    if not info["main_branch"]:
        raise GitError("The main folder has no branch checked out to merge into.")
    if info["ahead"] == 0:
        return {"ok": True, "merged": False, "output": "Nothing to merge: the worktree has no new commits.",
                **info}
    main = Path(info["main_folder"])
    if _run_git(main, "status", "--porcelain", "--untracked-files=no").strip():
        raise GitError(f"The main folder ({main}) has uncommitted changes. Commit or stash them first, "
                       "so the merge can't mix with them.")
    try:
        out = _run_git(main, "merge", "--no-ff", "--no-edit", info["branch"], timeout=120)
    except GitError as exc:
        conflicts = [ln for ln in _git(main, "diff", "--name-only", "--diff-filter=U").stdout.splitlines()
                     if ln.strip()]
        _git(main, "merge", "--abort")
        if conflicts:
            raise GitError("The merge conflicts in " + ", ".join(conflicts[:20])
                           + f". Nothing was changed. Merge {info['main_branch']} into this worktree, "
                           "resolve them here, commit, then merge back.") from exc
        raise
    return {"ok": True, "merged": True, "output": out.strip(), **worktree_info(folder)}


def remove_worktree(folder: Path, delete_branch: bool = False, force: bool = False) -> dict:
    """Remove a worktree Primnox made (and its branch, when asked). Refuses
    to throw away uncommitted work, or unmerged commits when deleting the
    branch, unless `force`."""
    info = worktree_info(folder)
    if info is None:
        raise GitError("This session isn't working in a worktree Primnox made.")
    if info["dirty"] and not force:
        raise GitError("This worktree has uncommitted changes. Commit them, or remove it anyway.")
    if delete_branch and info["ahead"] and not force:
        raise GitError(f"{info['branch']} has {info['ahead']} commit(s) that aren't merged. Merge them "
                       "first, keep the branch, or remove it anyway.")
    main = Path(info["main_folder"])
    _run_git(main, "worktree", "remove", *(["--force"] if force else []), info["folder"], timeout=60)
    if delete_branch:
        _run_git(main, "branch", "-D" if force else "-d", info["branch"])
    return {"ok": True, "removed": info["folder"], "branch_deleted": delete_branch, "main_folder": str(main)}


# ── The terminal: a command the person runs themselves ──────────────────────
TERMINAL_TIMEOUT_S = 120
MAX_TERMINAL_CHARS = 60_000


def powershell() -> str:
    """The shell of a Code session. On Windows it is always there; elsewhere the person and the model got
    "[Errno 2] No such file or directory: 'powershell'"."""
    found = shutil.which("pwsh") or shutil.which("powershell")
    if found is None:
        raise PathError("Commands in Code run in PowerShell, which isn't on this computer. Install PowerShell 7 from "
                        "github.com/PowerShell/PowerShell, then try again.")
    return found


def run_command(folder: Path, command: str) -> dict:
    """Run one PowerShell command in the folder for the person, who typed it.

    Not the model's code_run: nothing asks, because the person is the one
    asking. Output is cut at the end, and a command that outlives the timeout
    is stopped (with what it printed so far)."""
    command = (command or "").strip()
    if not command:
        raise PathError("Type a command first.")
    if not folder.is_dir():
        raise PathError(f"{folder} no longer exists.")
    shell = powershell()
    started = time.time()
    proc = subprocess.Popen([shell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", command],
                            cwd=str(folder), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW, env=child_env())
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=TERMINAL_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                           creationflags=_NO_WINDOW, timeout=15)
        except subprocess.TimeoutExpired:
            pass
        # Bounded too: a process started detached escapes /T, keeps the output
        # pipe open, and an unbounded communicate() then waited on it forever,
        # holding the request and its worker thread.
        try:
            out, _ = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            out = b""
    text = (out or b"").decode("utf-8", "replace").replace("\r\n", "\n")
    cut = len(text) > MAX_TERMINAL_CHARS
    if cut:
        text = "… (earlier output cut)\n" + text[-MAX_TERMINAL_CHARS:]
    return {"exit_code": proc.returncode, "output": text, "secs": round(time.time() - started, 1),
            "timed_out": timed_out}


def open_file(folder: Path, rel: str, line: int | None = None, also: "list[Path] | tuple" = ()) -> None:
    """Open one file of the folder in VS Code, at `line` when given; with no
    VS Code, in the file's default app."""
    target = _inside(folder, rel, also)
    if not target.is_file():
        raise PathError(f"{rel} is not a file.")
    exe = _vscode()
    if exe is None:
        os.startfile(str(target))  # type: ignore[attr-defined]  # Windows
        return
    where = f"{target}:{max(1, int(line))}" if line else str(target)
    # The folder first, so the file opens in that project's window.
    subprocess.Popen([exe, str(folder), "--goto", where], creationflags=_NO_WINDOW, env=child_env(),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
