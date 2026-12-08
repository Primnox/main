"""A project's own check: the command that says whether a change broke it.

Aider lints and tests after every edit and fixes what broke; Claude Code does
the same with a hook. Here the person sets one command per project folder
(the folder menu: "Check after changes"), such as `npm run lint` or
`python -m pytest -q`. When a Code turn has changed files and the model is
about to finish, the scheduler runs it (kernel/scheduler.py); if it fails, the
model gets the output and fixes it, at most twice, before it must say plainly
what still fails.

Kept in the app's own data, by folder, so nothing is written into the project.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from .. import paths

MAX_AUTO = 3          # checks per turn: two to fix, the third to report
_lock = threading.Lock()


def _file() -> Path:
    return paths.root() / "code_checks.json"


def _key(folder: Path | str) -> str:
    return str(Path(folder).resolve()).lower()


def _load() -> dict:
    try:
        return json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(folder: Path | str | None) -> str | None:
    if folder is None:
        return None
    return (_load().get(_key(folder)) or {}).get("command") or None


def set_command(folder: Path | str, command: str | None) -> str | None:
    command = " ".join((command or "").split("\n")[0].split()) or None
    if command and len(command) > 300:
        raise ValueError("That command is too long for a check.")
    with _lock:
        data = _load()
        if command:
            data[_key(folder)] = {"command": command}
        else:
            data.pop(_key(folder), None)
        _file().parent.mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps(data, indent=1), encoding="utf-8")
    return command


def suggestions(folder: Path | str) -> list[str]:
    """Commands this project already has for checking itself, best first."""
    root = Path(folder)
    out: list[str] = []
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            scripts = (json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {})
        except (OSError, ValueError):
            scripts = {}
        runner = ("pnpm" if (root / "pnpm-lock.yaml").exists()
                  else "yarn" if (root / "yarn.lock").exists()
                  else "bun run" if (root / "bun.lockb").exists() or (root / "bun.lock").exists()
                  else "npm run")
        for name in ("typecheck", "lint", "check", "test"):
            if name in scripts:
                out.append("npm test" if (runner, name) == ("npm run", "test") else f"{runner} {name}")
    py = root / "pyproject.toml"
    py_text = py.read_text(encoding="utf-8", errors="replace") if py.is_file() else ""
    if "[tool.ruff" in py_text or (root / "ruff.toml").exists():
        out.append("ruff check .")
    if "[tool.mypy" in py_text or (root / "mypy.ini").exists():
        out.append("mypy .")
    if "pytest" in py_text or (root / "pytest.ini").exists() or (root / "tests").is_dir() and any(
            (root / "tests").glob("test_*.py")):
        out.append("python -m pytest -q")
    if (root / "Cargo.toml").exists():
        out += ["cargo check", "cargo test"]
    if (root / "go.mod").exists():
        out += ["go vet ./...", "go test ./..."]
    seen: set[str] = set()
    return [c for c in out if not (c in seen or seen.add(c))]
