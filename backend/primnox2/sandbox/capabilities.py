"""What the sandbox can actually do — probed inside it, not assumed.

A model that doesn't know `reportlab` is available says "I can't generate PDF
files directly" and hands back HTML instead. That is a capability gap caused
purely by missing information, and it is fixed by telling it.

Two rules carried over from V1's `runtime_capabilities`, both learned the hard
way:

  Probe INSIDE the sandbox. The host interpreter having a library proves
  nothing about the sandboxed one — different ACLs, different environment.

  Probe the module that actually breaks. `import PIL` succeeds even when
  Pillow's native extension cannot load; `import PIL._imaging` is the one that
  tells the truth.

The result is cached on disk because probing costs a full sandbox launch, and
the answer only changes when the environment does.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .. import paths

# module to import → the name a model would recognise
PROBES = {
    "reportlab": "reportlab (PDF generation)",
    "PIL._imaging": "Pillow (image processing)",
    "pypdf": "pypdf (read/merge PDFs)",
    "docx": "python-docx (Word documents)",
    "pptx": "python-pptx (PowerPoint)",
    "openpyxl": "openpyxl (Excel)",
    "xlsxwriter": "xlsxwriter (Excel writing)",
    "pandas": "pandas (dataframes)",
    "numpy": "numpy",
    "matplotlib": "matplotlib (charts)",
    "imageio_ffmpeg": "imageio + imageio-ffmpeg (MP4 video from frames)",
    "bs4": "beautifulsoup4 (HTML parsing)",
    "lxml": "lxml (XML)",
}

CACHE_TTL_S = 7 * 24 * 3600
_memo: dict | None = None


def _cache_path() -> Path:
    d = paths.root() / "sandbox"
    d.mkdir(parents=True, exist_ok=True)
    return d / ".capabilities.json"


def _build_probe() -> str:
    modules = json.dumps(sorted(PROBES))
    return (
        "import importlib, json\n"
        f"mods = {modules}\n"
        "out = {}\n"
        "for m in mods:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "        out[m] = True\n"
        "    except Exception:\n"
        "        out[m] = False\n"
        "print('CAPS:' + json.dumps(out))\n"
    )


def _packages_stamp() -> str:
    """When this interpreter's package folders last changed.

    A folder's mtime moves when an entry is added or removed, which is what pip
    does. Keyed on this along with the interpreter, an install shows up on the
    next launch instead of after the week-long TTL (relay run, 2026-11-20:
    pandas installed, and the cached probe still said it wasn't). A frozen
    build's sandbox interpreter is another install, so it is not stamped here."""
    import sys
    import sysconfig
    from . import pylibs
    # The libraries installed from Settings count for every build, frozen too.
    libs = pylibs.stamp()
    if getattr(sys, "frozen", False):
        return libs
    stamps = [libs] if libs else []
    for key in ("purelib", "platlib"):
        try:
            stamps.append(str(int(Path(sysconfig.get_paths()[key]).stat().st_mtime)))
        except (KeyError, OSError):
            continue
    return ",".join(dict.fromkeys(stamps))


def detect(force: bool = False) -> dict[str, bool]:
    """Return {module: available}. Cached in memory, then on disk."""
    global _memo
    if _memo is not None and not force:
        return _memo

    # Keyed on the interpreter as well as the age. The answer is a property of
    # one Python install, and the 2.0.0-alpha build probed with the frozen
    # backend exe (see interpreter.py): its all-False result would otherwise
    # outlive the fix by a week and keep telling the model nothing is there.
    try:
        from .interpreter import python_executable
        interpreter = python_executable()
    except Exception:
        interpreter = ""

    packages = _packages_stamp()
    cache = _cache_path()
    if not force and cache.is_file():
        try:
            blob = json.loads(cache.read_text(encoding="utf-8"))
            if (time.time() - blob.get("at", 0) < CACHE_TTL_S
                    and blob.get("interpreter") == interpreter
                    and blob.get("packages", "") == packages):
                _memo = blob["capabilities"]
                return _memo
        except (OSError, json.JSONDecodeError, KeyError):
            pass

    from . import manager, permissions

    result = manager.execute(
        code=_build_probe(), runtime="python",
        manifest=permissions.manifest_for("python", permissions.SAFE, timeout_s=120),
    )
    caps = {m: False for m in PROBES}
    probed = False
    for line in (result.get("stdout") or "").splitlines():
        if line.startswith("CAPS:"):
            try:
                caps.update(json.loads(line[5:]))
                probed = True
            except json.JSONDecodeError:
                pass
            break

    _memo = caps
    # Only a probe that RAN is an answer. One that never printed its line (the
    # sandbox could not start an interpreter) says nothing about the libraries,
    # and caching it as "none installed" for a week is what kept the model
    # declining to make PDFs and charts long after the sandbox came back.
    if probed:
        try:
            cache.write_text(json.dumps({"at": time.time(), "interpreter": interpreter,
                                         "packages": packages, "capabilities": caps}),
                             encoding="utf-8")
        except OSError:
            pass
    return caps


def available_names() -> list[str]:
    return [label for mod, label in PROBES.items() if detect().get(mod)]


def missing_names() -> list[str]:
    return [label for mod, label in PROBES.items() if not detect().get(mod)]


def forget() -> None:
    """Drop the cached answer, after an install, so the next turn probes again."""
    global _memo
    _memo = None
    try:
        _cache_path().unlink()
    except OSError:
        pass


# How long a turn waits for a first probe once the sandbox itself is ready.
PROBE_WAIT_S = 3.0
_probe: threading.Thread | None = None
_probe_lock = threading.Lock()


def _probe_in_background() -> threading.Thread:
    """Start the probe, or join the one already running."""
    global _probe
    with _probe_lock:
        if _probe is None or not _probe.is_alive():
            _probe = threading.Thread(target=_quiet_detect, name="primnox2-capabilities",
                                      daemon=True)
            _probe.start()
        return _probe


def _quiet_detect() -> None:
    try:
        detect()
    except Exception:
        pass        # the hint is simply missing, as describe() allows


def _answered() -> bool:
    """Whether detect() would answer from memory. The disk is read through the
    probe, which is quick when the answer is there."""
    return _memo is not None


def describe() -> str:
    """One line for the system prompt, or empty if nothing is known yet.

    Empty rather than a guess: telling a model a library exists when it does
    not produces a confident failure halfway through a workflow, which is worse
    than it choosing a different approach up front.

    A reply never waits for the sandbox to be set up. On a new install that is
    an icacls walk over the whole Python folder, and the first message anyone
    sent sat at "Gathering context" until it ended: over a minute, measured
    2026-12-16. The next reply has the line.
    """
    if not _answered():
        from . import supervisor
        probe = _probe_in_background()
        ready = supervisor.cached_backend() is not supervisor.UNKNOWN_BACKEND
        # Not ready: only long enough for an answer already on disk.
        probe.join(PROBE_WAIT_S if ready else 0.25)
        if not _answered():
            return ""
    names = available_names()
    missing = missing_names()
    lines = []
    if names:
        lines.append(
            "Libraries already installed in the sandbox — use them directly, and do "
            "not claim you cannot produce these formats:\n  " + ", ".join(names))
    if missing:
        # Measured 2026-12-20, packaged alpha.3 on a plain python.org install:
        # nothing was installed, the prompt said nothing, and the model wrote
        # `from PIL import ImageFont` and failed. Saying so lets it choose a way
        # that works (the deck kit is Node, a sheet is an artifact).
        lines.append(
            "NOT installed in the sandbox, so do not import them: " + ", ".join(missing) + ". "
            "Use the standard library, Node (pptxgenjs is there for decks), or an artifact "
            "instead (kind \"sheet\" for a table). If a request needs one of these, tell the user "
            "they can add them in Settings › General › Python libraries.")
    return "\n".join(lines)
