"""Asking git about a folder without running what the folder says to run.

A repository's own `.git/config` can name programs, and git runs them while only looking: a
`core.fsmonitor` command on every status, a filter's `clean` when a file changed, an external diff
or textconv, `log.showSignature`'s gpg, and a remote's own upload-pack when an object is missing.
`git clone` never brings a config along, but a zip, a shared folder or a USB stick does, and Code
asks for the git status as soon as a session opens. Measured 2026-12-22: opening such a folder in
Plan mode, where nothing may run, ran its command.

So a command that only reads (`READS`) gets those switched off. One the person asked for that
changes something (commit, push, switch) keeps the repository's hooks and filters, as it would in
a terminal: a pre-commit hook is meant to run, and leaving out an encrypting filter would commit
what it was there to hide. fsmonitor is off for both, as it is only ever a speed-up.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from ..child_env import child_env

READS = {"status", "diff", "log", "show", "ls-files", "rev-parse", "rev-list", "symbolic-ref", "for-each-ref", "merge-base"}

_ALWAYS = ("-c", "core.quotepath=false", "-c", "core.fsmonitor=false")
_READING = ("-c", f"core.hooksPath={os.devnull}", "-c", "log.showSignature=false", "-c", "safe.bareRepository=explicit")

_FILTER = re.compile(r"^(filter\..+)\.(?:clean|smudge|process|required)$", re.I | re.S)
# The two filters people really have in a repository's own config. Without git-crypt's, every
# encrypted file would show as changed. Plain words only: nothing here reaches a second command.
_KNOWN = re.compile(r'"?git-(?:lfs|crypt)"?(?: [\w%=-]+)*', re.A)


def _folders_own(exe: str, folder: Path, env: dict, timeout: float, flags: int) -> dict[str, str]:
    """Config that came with the folder (included files too), not the person's or the system's."""
    def ask(*args: str) -> list[str] | None:
        done = subprocess.run([exe, *_ALWAYS, *_READING, "-C", str(folder), "config", *args], capture_output=True, text=True,
                              encoding="utf-8", errors="surrogateescape", timeout=timeout, env=env, creationflags=flags)
        return done.stdout.split("\0")[:-1] if done.returncode == 0 else None

    parts = ask("--list", "--show-scope", "--includes", "-z")
    if parts is None:                               # git before 2.26 has no --show-scope
        rows = ask("--local", "--list", "--includes", "-z") or []
    else:
        rows = [entry for scope, entry in zip(parts[::2], parts[1::2]) if scope in ("local", "worktree")]
    return dict(r.partition("\n")[::2] for r in rows)


def prepare(exe: str, folder: Path, args: tuple[str, ...], *, timeout: float, flags: int = 0) -> tuple[list[str], dict[str, str]]:
    """(the command line, the environment) to run `git <args>` in `folder` with."""
    env = child_env(GIT_TERMINAL_PROMPT="0")
    verb, rest = args[0], args[1:]
    if verb not in READS:
        return [exe, *_ALWAYS, "-C", str(folder), *args], env

    # No transport at all: reading must not fetch a missing object from a remote the folder names.
    env |= {"GIT_OPTIONAL_LOCKS": "0", "GIT_ALLOW_PROTOCOL": "none", "GIT_NO_LAZY_FETCH": "1"}
    extra: list[str] = []
    if verb in ("diff", "log", "show"):
        extra += ["--no-ext-diff", "--no-textconv"]
    if verb in ("status", "diff"):
        # A submodule is a repository of its own, with a config of its own; whether its files
        # changed is not looked into, only whether it is at another commit.
        extra.append("--ignore-submodules=dirty")
        own = _folders_own(exe, folder, env, timeout, flags)
        filters = {m[1] for key, value in own.items() if (m := _FILTER.match(key))
                   and not key.lower().endswith(".required") and not _KNOWN.fullmatch(value)}
        # By environment, not `-c name=value`: a filter called "a=b" would be read as another name.
        off = [(f"{name}.{part}", value) for name in sorted(filters)
               for part, value in (("clean", ""), ("smudge", ""), ("process", ""), ("required", "false"))]
        env["GIT_CONFIG_COUNT"] = str(len(off))
        for i, (key, value) in enumerate(off):
            env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"] = key, value
    # rev-parse runs nothing, and is how `primnox review` finds the hooks folder: told there are no
    # hooks, it answered /dev/null and the review hook could not be installed.
    reading = () if verb == "rev-parse" else _READING
    return [exe, *_ALWAYS, *reading, "-C", str(folder), verb, *extra, *rest], env
