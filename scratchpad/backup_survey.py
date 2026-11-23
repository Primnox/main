"""Survey every checkout for work that exists only on this machine. Read-only."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SECRETISH = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|.*\.key|id_rsa.*|credentials.*|.*secret.*|.*token.*|settings\.local\.json|.*\.p12|.*\.pfx|keystore.*)$", re.I)
BIG = 50 * 1024 * 1024


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip()


def checkouts():
    out = []
    proj = Path(r"C:\project")
    for line in git(proj, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            out.append(Path(line[9:]))
    for p in [HOME / "code" / "primnox-main", HOME / "klattendance", HOME / "politics", HOME / "nimbus-source",
              *sorted(HOME.glob("nimbus-p*")), *sorted((HOME / "primnox_r10b").glob("*"))]:
        if (p / ".git").exists():
            out.append(p)
    return out


def survey(path):
    row = {"path": str(path), "branch": git(path, "rev-parse", "--abbrev-ref", "HEAD"),
           "origin": git(path, "remote", "get-url", "origin")}
    row["unique_commits"] = int(git(path, "rev-list", "--count", "HEAD", "--not", "--remotes") or 0) if row["branch"] not in ("", "HEAD") else None
    files, big, secret, total = [], [], [], 0
    for line in git(path, "status", "--porcelain", "-uall", "-z").split("\0"):
        if not line:
            continue
        status, name = line[:2], line[3:]
        files.append(f"{status} {name}")
        f = path / name
        if f.is_file():
            size = f.stat().st_size
            total += size
            if size > BIG:
                big.append(f"{name} ({size // 1048576} MB)")
        if SECRETISH.search(name.replace("\\", "/")):
            secret.append(name)
    row.update(dirty=len(files), dirty_mb=round(total / 1048576, 1), big=big, secretish=secret, sample=files[:40])
    return row


rows = [survey(p) for p in checkouts()]
json.dump(rows, open(sys.argv[1], "w", encoding="utf-8"), indent=1)
for r in rows:
    if r["dirty"] or r["unique_commits"]:
        print(f"{Path(r['path']).name:40} [{r['branch']}] commits-only-here={r['unique_commits']} dirty={r['dirty']} ({r['dirty_mb']} MB)"
              + (f" BIG={r['big']}" if r['big'] else "") + (f" SECRET?={r['secretish']}" if r['secretish'] else ""))
