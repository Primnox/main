"""Back up every checkout to its own GitHub repo without touching anyone's branch or files.

- A branch with commits on no remote is pushed under its own name.
- Uncommitted files go into a snapshot commit built in a throwaway index (the
  real index, HEAD and working tree are untouched), pushed as
  backup/2026-11-24/<checkout>. Virtualenvs, node_modules and files over 50 MB
  are left out: GitHub refuses files over 100 MB and venvs are rebuildable.
"""
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SURVEY = sys.argv[1]
TAG = "backup/2026-11-24"
BIG = 50 * 1024 * 1024
SKIP_ORIGINS = ("toeverything/",)          # not the user's repo: can't push
EXCLUDE = [":(exclude,glob)**/.venv*/**", ":(exclude,glob)**/venv/**", ":(exclude,glob)**/node_modules/**",
           ":(exclude,glob)**/__pycache__/**"]


def git(cwd, *args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=env)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args[:3])}: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout.strip()


def backup(row):
    path, name, out = Path(row["path"]), Path(row["path"]).name, []
    if any(s in row["origin"] for s in SKIP_ORIGINS) or not row["origin"]:
        return f"{name}: skipped (origin {row['origin'] or 'none'})"
    try:
        if row["unique_commits"]:
            git(path, "push", "-q", "origin", f"HEAD:refs/heads/{row['branch']}")
            out.append(f"pushed branch {row['branch']} ({row['unique_commits']} commits)")
        if row["dirty"] and row["path"].lower() != r"c:\project" or (row["path"].lower() == r"c:\project" and row["dirty"]):
            fd, idx = tempfile.mkstemp(prefix="bk-index-")
            os.close(fd)
            env = {**os.environ, "GIT_INDEX_FILE": idx}
            try:
                git(path, "read-tree", "HEAD", env=env)
                git(path, "add", "-A", "--", ".", *EXCLUDE, env=env)
                left_out = []
                for f in git(path, "diff", "--cached", "--name-only", "--diff-filter=AM", "HEAD", env=env).splitlines():
                    p = path / f
                    if p.is_file() and p.stat().st_size > BIG:
                        git(path, "rm", "-q", "--cached", "--", f, env=env)
                        left_out.append(f"{f} ({p.stat().st_size // 1048576} MB)")
                tree = git(path, "write-tree", env=env)
                if tree == git(path, "rev-parse", "HEAD^{tree}"):
                    out.append("nothing to snapshot after exclusions")
                else:
                    msg = (f"Backup of uncommitted work in {name} ({row['branch']}), 2026-11-24\n\n"
                           "Snapshot only: the checkout's own branch and files were not changed.\n"
                           + (("Left out (over 50 MB): " + ", ".join(left_out) + "\n") if left_out else ""))
                    sha = git(path, "commit-tree", tree, "-p", "HEAD", "-m", msg)
                    ref = f"{TAG}/{name}"
                    git(path, "push", "-q", "--force", "origin", f"{sha}:refs/heads/{ref}")
                    out.append(f"snapshot -> {ref} ({sha[:7]})" + (f"; left out {left_out}" if left_out else ""))
            finally:
                Path(idx).unlink(missing_ok=True)
        return f"{name} [{row['origin'].split('github.com')[-1].strip('/:')}]: " + ("; ".join(out) or "nothing to do")
    except Exception as exc:  # noqa: BLE001
        return f"{name}: FAILED {exc}"


rows = [r for r in json.load(open(SURVEY, encoding="utf-8")) if r["dirty"] or r["unique_commits"]]
with ThreadPoolExecutor(6) as pool:
    for line in pool.map(backup, rows):
        print(line, flush=True)
