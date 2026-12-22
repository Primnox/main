"""Python libraries for the sandbox, installed once into a folder Primnox owns.

The installed app has no Python of its own: the sandbox runs the computer's
(interpreter.py). A plain python.org install has none of the libraries that
documents, charts, data and video are made with. Measured 2026-12-20 on the
packaged alpha.3: all 13 probed libraries missing, so a script doing
`from PIL import ImageFont` failed, and so would every PDF, Word file, chart
and video. Nothing told the model, so it kept trying.

They go into `%LOCALAPPDATA%\\Primnox2\\pylibs\\cp3XY` with `pip --target`,
never into the user's own Python: that install is theirs, and other programs
depend on what is in it. The folder is per Python version because wheels are.
The sandbox reads it (appcontainer grants it read-only with the interpreter)
and the wrapper adds it to `sys.path`.

Installing downloads from PyPI, so it only happens when the person asks, from
Settings.
"""
from __future__ import annotations

import functools
import os
import subprocess
import sys
import threading
from pathlib import Path

from ..child_env import child_env

# What the probes in capabilities.py look for, as pip names them.
PACKAGES = [
    "pillow", "numpy", "pandas", "matplotlib", "reportlab", "pypdf",
    "python-docx", "python-pptx", "openpyxl", "xlsxwriter",
    "imageio", "imageio-ffmpeg", "beautifulsoup4", "lxml",
]
# Measured 2026-12-20 for CPython 3.11 on Windows, unpacked: about 330 MB.
ABOUT_MB = 330

_state: dict = {"installing": False, "error": "", "log": ""}
_lock = threading.Lock()


@functools.lru_cache(maxsize=4)
def _tag(exe: str) -> str:
    """cp311 for the interpreter at `exe`, asked rather than assumed: the
    sandbox's Python is not the backend's when the backend is frozen."""
    if exe == sys.executable and not getattr(sys, "frozen", False):
        return f"cp{sys.version_info[0]}{sys.version_info[1]}"
    try:
        out = subprocess.run([exe, "-c", "import sys; print('cp%d%d' % sys.version_info[:2])"],
                             capture_output=True, text=True, timeout=20,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        tag = out.stdout.strip()
        return tag if out.returncode == 0 and tag.startswith("cp") else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def _base() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home())) / "Primnox2" / "pylibs"


def folder(exe: str | None = None) -> Path | None:
    """The libraries folder for the sandbox's Python, or None if unknown."""
    if exe is None:
        try:
            from .interpreter import python_executable
            exe = python_executable()
        except Exception:
            return None
    tag = _tag(exe)
    return _base() / tag if tag else None


def installed_folder() -> Path | None:
    """The folder, only if something has been installed in it."""
    d = folder()
    return d if d is not None and d.is_dir() and any(d.iterdir()) else None


def stamp() -> str:
    """When the folder last changed, for the caches keyed on installed packages."""
    d = installed_folder()
    try:
        return str(int(d.stat().st_mtime)) if d else ""
    except OSError:
        return ""


def preamble() -> str:
    """Lines for the sandbox's Python wrapper that make the folder importable.
    `site.addsitedir`, not a bare path: some of these packages need their .pth
    files read."""
    d = installed_folder()
    if d is None:
        return ""
    return f"try:\n    import site; site.addsitedir(r'{d}')\nexcept Exception:\n    pass\n"


def status() -> dict:
    with _lock:
        return {"installing": _state["installing"], "error": _state["error"],
                "folder": str(folder() or ""), "about_mb": ABOUT_MB}


def _install() -> None:
    from . import capabilities
    from .interpreter import NoInterpreter, python_executable
    error = ""
    log = ""
    try:
        exe = python_executable()
        target = folder(exe)
        if target is None:
            raise RuntimeError("Primnox couldn't tell which Python version the sandbox uses. "
                               "Reinstall Python from python.org, then try again.")
        target.mkdir(parents=True, exist_ok=True)
        out = subprocess.run(
            [exe, "-m", "pip", "install", "--target", str(target), "--upgrade",
             "--only-binary=:all:", "--disable-pip-version-check", "--no-input",
             "--no-warn-script-location", *PACKAGES],
            capture_output=True, text=True, timeout=1800, env=child_env(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        log = (out.stdout + out.stderr)[-4000:]
        if out.returncode != 0:
            if "No module named pip" in log:
                raise RuntimeError("The Python on this computer has no pip, so nothing could be "
                                   "installed. Reinstall Python from python.org with pip ticked, "
                                   "then try again.")
            raise RuntimeError("Installing the libraries failed. Check your internet connection "
                               "and try again.")
    except NoInterpreter as exc:
        error = str(exc)
    except subprocess.TimeoutExpired:
        error = "Installing took longer than 30 minutes and was stopped. Try again on a faster connection."
    except (OSError, RuntimeError) as exc:
        error = str(exc) if isinstance(exc, RuntimeError) else (
            "Primnox couldn't run Python to install the libraries. Restart Primnox and try again.")
    if not error:
        # pip moves files out of %TEMP%, and a moved file keeps its old DACL:
        # grant again so the container can read what was just installed.
        try:
            from . import appcontainer
            appcontainer.ensure_provisioned()
        except Exception:
            pass
        capabilities.forget()
    with _lock:
        _state.update(installing=False, error=error, log=log)


def install() -> dict:
    """Start installing in the background; one install at a time."""
    with _lock:
        if not _state["installing"]:
            _state.update(installing=True, error="", log="")
            threading.Thread(target=_install, name="primnox2-pylibs", daemon=True).start()
    return status()
