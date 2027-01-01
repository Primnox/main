"""Ephemeral execution directories.

Every execution gets its own directory, and the container is granted access
to THAT DIRECTORY ONLY — see `_grant()` below and `appcontainer.provision()`.
The isolation is an ACL the OS enforces, not a naming convention:

    sandbox/exec_<id>/
        primnox_main.py | primnox_main.js | primnox_main.cmd
        output/
        temp/
        logs/

Two lifetimes, from the architecture spec:

    ephemeral  one execution, destroyed or snapshotted afterwards
    project    reusable, so a later conversation continues in the same tree
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from .. import paths

# Not main.py: a person's own file of that name couldn't be read or changed, our script stood in its place.
SCRIPT_NAMES = {"python": "primnox_main.py", "node": "primnox_main.js", "shell": "primnox_main.cmd"}

# Subdirectories every execution gets, so generated code has somewhere
# conventional to put things and the snapshot diff stays readable.
_SUBDIRS = ("output", "temp", "logs")


def sandbox_root() -> Path:
    root = paths.root() / "sandbox"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _grant(d: Path) -> Path:
    """Give the container access to this directory alone.

    The shared roots carry traverse-only, non-inheritable ACEs, so a new
    directory under them starts with NO access for the container and has to
    be granted explicitly. That is what keeps one execution out of another's
    directory even though both run under the same AppContainer SID: a
    sibling simply has no ACE for it.

    Import is local because `appcontainer` imports `paths` and is
    Windows-specific; keeping it out of module scope leaves this module
    importable (and testable) anywhere.
    """
    try:
        from . import appcontainer
        appcontainer.grant_session_dir(d)
    except Exception:
        # A failed grant surfaces as the execution being unable to write its
        # own workspace, which supervisor reports honestly. It must never
        # take down directory creation itself.
        pass
    return d


def ephemeral(execution_id: str) -> Path:
    """A fresh directory for one execution."""
    d = sandbox_root() / execution_id
    for sub in _SUBDIRS:
        (d / sub).mkdir(parents=True, exist_ok=True)
    return _grant(d)


def project(workspace_id: str) -> Path:
    """A persistent directory that survives across executions and chats."""
    d = paths.workspaces_dir() / workspace_id
    for sub in _SUBDIRS:
        (d / sub).mkdir(parents=True, exist_ok=True)
    return _grant(d)


def resolve(execution_id: str, workspace_id: str | None) -> tuple[Path, bool]:
    """Return (directory, ephemeral?) for this execution."""
    if workspace_id:
        return project(workspace_id), False
    return ephemeral(execution_id), True


# Copied into every Python execution so generated code can import it with no
# install and no network. Named for what it is to the code that imports it,
# not for the file it comes from.
HELPER_NAME = "primnox_docs.py"
_HELPER_SOURCE = Path(__file__).with_name("doc_themes.py")
# Changes a Word file or a PDF where it stands (doc_changes.py). Only for a script that names it.
CHANGE_NAME = "primnox_change.py"
_CHANGE_SOURCE = Path(__file__).with_name("doc_changes.py")
# pptxgenjs and its dependencies, for the pptx skill. Vendored because the
# sandbox has no network to `npm install` them.
_NODE_MODULES = Path(__file__).with_name("node_vendor") / "node_modules"
# The pptx skill's scripts, reachable as `pptx_skill/scripts/...`.
SKILL_DIR_NAME = "pptx_skill"
_PPTX_SKILL = Path(__file__).parents[1] / "skills" / "pptx"


def install_helpers(directory: Path, runtime: str, code: str = "") -> None:
    """Put the themed document builders where generated code can reach them.

    The sandbox has no network, so a helper has to arrive as a file. The
    working directory is on `sys.path`, which makes `import primnox_docs` work
    without touching site-packages — and keeps the helper as ephemeral as the
    execution that used it.

    The Node library and the pptx skill's scripts are copied only when the
    script names them: 1.7 MB and 1.3 MB on every chart or calculation that
    never touches a deck would be waste.
    """
    try:
        if runtime == "python":
            write_own(directory, HELPER_NAME, _HELPER_SOURCE.read_bytes())
            if CHANGE_NAME[:-3] in code:
                write_own(directory, CHANGE_NAME, _CHANGE_SOURCE.read_bytes())
        if runtime == "node" and ("pptxgenjs" in code or SKILL_DIR_NAME in code):
            if not (directory / "node_modules" / "pptxgenjs" / "primnox.js").exists():
                shutil.copytree(_NODE_MODULES, directory / "node_modules", dirs_exist_ok=True)
        if SKILL_DIR_NAME in code and not (directory / SKILL_DIR_NAME).exists():
            shutil.copytree(_PPTX_SKILL, directory / SKILL_DIR_NAME,
                            ignore=shutil.ignore_patterns("__pycache__", "SKILL.md"))
    except OSError:
        # A missing helper costs the feature that needed it, never the execution.
        pass


def write_own(directory: Path, rel: str, data: bytes) -> Path:
    """Write a file of ours into a folder that sandboxed code has had to itself.

    That code can leave a link where we are about to write, and we are outside the
    sandbox: `logs/stdout.log` linked to ~/.bashrc had the script's own output written
    over it (shown working, 2026-12-22). So whatever stands in the way, a linked folder
    included, is taken out rather than followed, and the file is made new."""
    path = directory
    *folders, name = Path(rel).parts
    for part in folders:
        path = path / part
        if _leads_elsewhere(path) or (path.exists() and not path.is_dir()):
            _take_out(path)
        path.mkdir(exist_ok=True)
    path = path / name
    if os.path.lexists(path):
        _take_out(path)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o666)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return path


def _leads_elsewhere(path: Path) -> bool:
    """A symlink, or a Windows junction (Path.is_junction is Python 3.12's)."""
    here = os.path.join(os.path.realpath(path.parent), path.name)
    return os.path.lexists(path) and os.path.normcase(os.path.realpath(path)) != os.path.normcase(here)


def _take_out(path: Path) -> None:
    """Remove what stands at `path`, never what it points to."""
    if path.is_dir() and not _leads_elsewhere(path):
        shutil.rmtree(path)
    else:
        os.unlink(path)          # a junction too: Python removes the link, not the folder


def write_script(directory: Path, runtime: str, code: str) -> Path:
    name = SCRIPT_NAMES.get(runtime)
    if name is None:
        raise ValueError(f"no script name for runtime {runtime!r}")
    # Bytes keep the source exact; letting the platform rewrite line endings
    # inside a string literal would change the program.
    return write_own(directory, name, code.encode("utf-8"))


def write_siblings(directory: Path, files: dict[str, str]) -> list[str]:
    """The other files of a stored workspace, beside the script, under their own names.

    A workspace's run.js did `require('./deck.js')` and failed with "Cannot find
    module": only the script that was run reached the sandbox (2026-12-20, a deck
    built twice in a row). Names that would climb out of the folder, or land on
    the script itself or a helper already there, are left out."""
    written: list[str] = []
    root = directory.resolve()
    taken = set(SCRIPT_NAMES.values())
    for name, text in (files or {}).items():
        rel = str(name or "").replace("\\", "/").strip().lstrip("/")
        if not rel or rel in taken or not isinstance(text, str):
            continue
        target = (root / rel).resolve()
        if root not in target.parents or target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
        written.append(rel)
    return written


def carry_over(directory: Path, earlier: list[tuple[Path, dict]], budget: int) -> tuple[list[str], list[str]]:
    """Put what this answer's earlier runs made where this one can open it: (brought, left behind).

    Every run starts in a folder of its own. On 2026-12-21 a video's six parts were rendered in six
    runs, and the seventh, which was to join them, found none. `_bring_files` only copies a file
    whose whole name is in the code, and that code said `f"part_{i}.mp4"`.

    `earlier` is oldest first: (folder, the changes its run made). The newest version of a file is
    the one brought, and one a later run deleted is not. Copies, so no run can change another's
    files. Newest first until `budget` bytes, because what is brought counts towards this run's disk
    limit; the rest is named rather than quietly missing."""
    from .snapshots import really_inside

    newest: dict[str, Path] = {}
    for folder, changes in earlier:
        for rel in changes.get("deleted") or []:
            newest.pop(rel, None)
        for rel in (changes.get("created") or []) + (changes.get("modified") or []):
            if rel.split("/")[0] != "logs":
                newest.pop(rel, None)               # to the end: the order is that of the last change
                newest[rel] = folder
    brought: list[str] = []
    left: list[str] = []
    for rel, folder in reversed(newest.items()):
        source, target = folder / rel, directory / rel
        try:
            if not source.is_file() or target.exists() or not really_inside(source, os.path.realpath(folder)):
                continue
            size = source.stat().st_size
            if size > budget:
                left.append(rel)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            budget -= size
            brought.append(rel)
        except (OSError, ValueError):
            left.append(rel)
    return sorted(brought), sorted(left)


def destroy(directory: Path) -> bool:
    """Remove an ephemeral directory. Never raises — cleanup failing must not
    fail the execution that already produced a result."""
    try:
        shutil.rmtree(directory, ignore_errors=True)
        return not directory.exists()
    except OSError:
        return False


def disk_usage_bytes(directory: Path) -> int:
    total = 0
    for p in directory.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total
