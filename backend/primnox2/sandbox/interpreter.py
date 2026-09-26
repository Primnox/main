"""Which Python the sandbox runs code with.

From source, that is `sys.executable`. In the packaged app it is NOT:
PyInstaller makes `sys.executable` the frozen `primnox_backend.exe`, and
launching that with a script path starts a second backend instead of Python.
Inside the AppContainer it cannot even read its own archive, so every
`run_python` popped a modal "Could not load PyInstaller's embedded PKG
archive" dialog over the app and the turn waited on it.

So a frozen build looks for a real interpreter: one bundled beside the
backend first, then the machine's own. None found is reported as such rather
than papered over with the backend exe.
"""
from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path


class NoInterpreter(RuntimeError):
    pass


def _is_store_stub(path: str) -> bool:
    # %LOCALAPPDATA%\Microsoft\WindowsApps\python.exe opens the Store when
    # Python is not installed; it is not an interpreter.
    return "windowsapps" in path.lower()


def _resolve(candidate: str) -> str | None:
    """Ask the candidate for its real executable (resolves venvs and `py`)."""
    try:
        out = subprocess.run(
            [candidate, "-c", "import sys; print(sys.executable)"],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    path = out.stdout.strip()
    return path if out.returncode == 0 and path and Path(path).is_file() else None


@functools.lru_cache(maxsize=1)
def python_executable() -> str:
    if not getattr(sys, "frozen", False):
        return sys.executable

    override = os.environ.get("PRIMNOX_SANDBOX_PYTHON")
    if override and Path(override).is_file():
        return override

    bundled = Path(sys.executable).resolve().parent / "python" / "python.exe"
    if bundled.is_file():
        return str(bundled)

    for name in ("python", "python3", "py"):
        found = shutil.which(name)
        if not found or _is_store_stub(found):
            continue
        real = _resolve(found)
        if real and not _is_store_stub(real):
            return real

    raise NoInterpreter(
        "Running Python needs Python installed on this computer "
        "(python.org, 3.10 or newer). Install it, then restart Primnox."
    )
