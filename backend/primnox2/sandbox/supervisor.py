"""Process supervision — the Sandbox Manager owns every process it launches.

The supervisor tracks stdout, stderr, wall time and the process tree, and kills
the whole tree when an execution runs past its timeout or is cancelled.

Three backends:

    appcontainer   Windows: real isolation — a distinct AppContainer SID,
                   deny-by-default filesystem, no network capability at all.
    bubblewrap     Linux: real isolation — namespaces, a fresh read-only root,
                   no network. What it enforces is measured in bubblewrap.py.
    unsandboxed    plain subprocess, NO isolation whatsoever.

The last is refused unless `PRIMNOX2_ALLOW_UNSANDBOXED=1` is set.

That refusal is the important line in this file. If isolation is unavailable,
the honest options are "don't run it" or "run it with the user's full
privileges", and quietly choosing the second while still calling the feature a
sandbox would be a security claim the code does not deliver. The execution
record stores which backend actually ran, so nothing downstream has to guess.
"""
from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..child_env import child_env
from . import appcontainer, bubblewrap
from .interpreter import python_executable
from .permissions import Manifest
from .workspace import SCRIPT_NAMES

# Keep at most this much of each stream in memory. The full text is on disk in
# the session's logs directory, and the manager promotes large output to an
# asset.
MAX_STREAM_CHARS = 2 * 1024 * 1024

KILL_GRACE_S = 5.0

APPCONTAINER, UNSANDBOXED = "appcontainer", "unsandboxed"
BUBBLEWRAP = bubblewrap.BACKEND

# How often a running execution's directory is measured against disk_mb.
DISK_POLL_S = 0.5

# The most read from a pipe at once. Without it a line is as long as the script makes it, and one
# that printed without a line break took the backend from 36 MB to 8 GB in eight seconds (2026-12-22).
MAX_LINE_CHARS = 64 * 1024

HUNG = ("stopped: no CPU use and no output for 60 s, so it was blocked, not "
         "working. Inside the sandbox it cannot see your processes, services "
         "or other apps; for windows and running programs use list_windows")
_DISK_EXCEEDED = "execution exceeded its declared disk limit of {mb}MB and was stopped"

_backend_cache: dict[str, str | None] = {}
# One provisioning at a time. The boot warm thread and the first caller that
# needs an answer used to both run the icacls walk at once, each one doubling
# the other's time. A second caller now waits for the first's answer.
_backend_lock = threading.Lock()

_UNKNOWN = object()


def cached_backend() -> str | None | object:
    """The cached answer without ever provisioning, or `UNKNOWN_BACKEND` while
    no answer exists yet. For screens that describe the sandbox: they must
    never be the request that sits through the icacls walk."""
    return _backend_cache.get("value", _UNKNOWN)


UNKNOWN_BACKEND = _UNKNOWN


@dataclass
class ExecResult:
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    backend: str = UNSANDBOXED
    timed_out: bool = False
    cancelled: bool = False
    error: str | None = None
    duration_ms: int = 0
    truncated: bool = False

    @property
    def success(self) -> bool:
        return (self.exit_code == 0 and not self.timed_out
                and not self.cancelled and not self.error)


def available_backend(refresh: bool = False) -> str | None:
    """Which backend would run right now, or None if execution must be refused.

    Provisioning is attempted once and the answer cached — it shells out to
    icacls over the interpreter tree, which is far too slow to repeat before
    every execution.
    """
    if not refresh and "value" in _backend_cache:
        return _backend_cache["value"]
    with _backend_lock:
        # Whoever held the lock may have just produced the answer.
        if not refresh and "value" in _backend_cache:
            return _backend_cache["value"]
        return _provision_backend()


def _provision_backend() -> str | None:
    value: str | None = None
    try:
        if os.name == "nt":
            # ensure_provisioned, not configured(): it also re-grants the
            # interpreter when its packages or its location changed.
            if appcontainer.ensure_provisioned():
                value = APPCONTAINER
        elif bubblewrap.available():
            value = BUBBLEWRAP
    except Exception:
        # A failure to establish isolation is never a reason to fall back to
        # running unisolated. That decision belongs to the env var alone.
        value = None
    if value is None and os.getenv("PRIMNOX2_ALLOW_UNSANDBOXED") == "1":
        value = UNSANDBOXED

    _backend_cache["value"] = value
    return value


def run(
    directory: Path,
    runtime: str,
    manifest: Manifest,
    *,
    on_stdout: Callable[[str], None] | None = None,
    on_stderr: Callable[[str], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> ExecResult:
    """Execute the script already written into `directory`."""
    backend = available_backend()
    if backend is None:
        return ExecResult(
            backend=UNSANDBOXED,
            error=(
                "No isolation backend is available. "
                + ("AppContainer could not be provisioned"
                   if os.name == "nt" else
                   "bubblewrap (bwrap) is missing or cannot create a sandbox here")
                + ", and running model-generated code without isolation "
                "is refused. Set PRIMNOX2_ALLOW_UNSANDBOXED=1 only on a machine "
                "you are willing to run untrusted code on."
            ),
        )
    if backend == APPCONTAINER:
        return _run_appcontainer(directory, runtime, manifest, on_stdout, on_stderr,
                                 should_cancel)
    if backend == BUBBLEWRAP:
        return _run_bubblewrap(directory, runtime, manifest, on_stdout, on_stderr,
                               should_cancel)
    return _run_plain(directory, runtime, manifest, on_stdout, on_stderr, should_cancel)


def _run_appcontainer(directory, runtime, manifest, on_stdout, on_stderr,
                      should_cancel=None) -> ExecResult:
    """Isolated execution.

    Output arrives at the end rather than line by line: the AppContainer path
    cannot attach std handles (doing so makes the process die with
    STATUS_DLL_INIT_FAILED), so the child redirects its own streams to capture
    files which are read after exit. The stdout/stderr events still fire —
    fewer of them, later. Isolation is worth that.
    """
    started = time.time()
    code = (directory / SCRIPT_NAMES[runtime]).read_text(encoding="utf-8")
    try:
        raw = appcontainer.run(directory, runtime, code,
                               timeout_s=manifest.timeout_s, memory_mb=manifest.memory_mb,
                               disk_mb=manifest.disk_mb, cpu_cores=manifest.cpu_cores,
                               should_cancel=should_cancel)
    except appcontainer.SandboxUnavailable as exc:
        return ExecResult(backend=APPCONTAINER, error=str(exc),
                          duration_ms=int((time.time() - started) * 1000))
    except Exception as exc:
        return ExecResult(backend=APPCONTAINER, error=f"{type(exc).__name__}: {exc}",
                          duration_ms=int((time.time() - started) * 1000))

    stdout = (raw.get("stdout") or "")[:MAX_STREAM_CHARS]
    stderr = (raw.get("stderr") or "")[:MAX_STREAM_CHARS]
    for line in stdout.splitlines():
        if on_stdout:
            on_stdout(line)
    for line in stderr.splitlines():
        if on_stderr:
            on_stderr(line)

    return ExecResult(
        exit_code=raw.get("exit_code"), stdout=stdout, stderr=stderr,
        backend=APPCONTAINER, timed_out=bool(raw.get("timed_out")),
        cancelled=bool(raw.get("cancelled")),
        error=("execution exceeded its declared disk limit of "
               f"{manifest.disk_mb}MB and was stopped"
               if raw.get("disk_exceeded") else
               HUNG if raw.get("hung") else None),
        duration_ms=raw.get("duration_ms", int((time.time() - started) * 1000)),
    )


def _reader(stream, sink: list[str], on_line, budget: list[int]) -> None:
    """Drain one pipe on its own thread, forwarding lines as they arrive."""
    try:
        for raw in iter(lambda: stream.readline(MAX_LINE_CHARS), ""):
            if budget[0] <= 0:
                continue        # still read, or the script would stop on a full pipe; kept and shown no more
            sink.append(raw)
            budget[0] -= len(raw)
            if on_line is not None:
                try:
                    on_line(raw.rstrip("\r\n"))
                except Exception:
                    # A failing subscriber must never kill the drain thread —
                    # that would block the process on a full pipe buffer.
                    pass
    except (ValueError, OSError):
        pass
    finally:
        try:
            stream.close()
        except Exception:
            pass


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the process and everything it spawned.

    Python spawning Node spawning something else has to die as one unit;
    `proc.kill()` alone would orphan the descendants.
    """
    if proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=KILL_GRACE_S,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            pass
    else:
        # Every POSIX launch starts its own session (_supervise), so its process
        # group is the execution's and never the backend's own.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=KILL_GRACE_S)
    except Exception:
        pass


def _command(runtime: str, directory: Path) -> list[str]:
    script = directory / SCRIPT_NAMES[runtime]
    if runtime == "python":
        return [python_executable(), "-E", "-s", "-u", str(script)]
    if runtime == "node":
        return ["node", "--preserve-symlinks", "--preserve-symlinks-main", str(script)]
    return ["cmd.exe", "/c", str(script)] if os.name == "nt" else ["/bin/sh", str(script)]


def _run_plain(directory, runtime, manifest, on_stdout, on_stderr, should_cancel) -> ExecResult:
    """Unisolated execution. Only reachable with PRIMNOX2_ALLOW_UNSANDBOXED=1.

    Enforces wall-clock timeout and cancellation. It cannot enforce the
    manifest's memory, disk or filesystem policy — there is no Job Object and
    no security boundary here, which is exactly why it is gated.
    """
    return _supervise(_command(runtime, directory), directory, manifest, backend=UNSANDBOXED,
                      label=runtime, on_stdout=on_stdout, on_stderr=on_stderr,
                      should_cancel=should_cancel)


def _run_bubblewrap(directory, runtime, manifest, on_stdout, on_stderr,
                    should_cancel=None) -> ExecResult:
    """Isolated execution on Linux. Unlike AppContainer, the std handles can be
    attached, so output streams line by line as it is printed."""
    try:
        cmd, env = bubblewrap.command(directory, runtime, manifest)
    except bubblewrap.Unavailable as exc:
        return ExecResult(backend=BUBBLEWRAP, error=str(exc))
    return _supervise(cmd, directory, manifest, backend=BUBBLEWRAP, label=runtime, env=env,
                      on_stdout=on_stdout, on_stderr=on_stderr, should_cancel=should_cancel,
                      watch_disk=True, watch_idle=True)


def _dir_bytes(directory: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(directory):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def _tree_cpu_ticks(root: int) -> int:
    """CPU used so far by `root`, everything it started, and what those have finished with."""
    parents: dict[int, int] = {}
    ticks: dict[int, int] = {}
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat", encoding="ascii", errors="replace") as fh:
                # The name comes first, in brackets, and may hold anything, spaces and brackets too.
                fields = fh.read().rpartition(")")[2].split()
        except OSError:
            continue
        pid = int(entry.name)
        parents[pid] = int(fields[1])
        ticks[pid] = sum(int(f) for f in fields[11:15])      # utime stime cutime cstime
    total = 0
    for pid in ticks:
        at, seen = pid, set()
        while at and at != root and at not in seen:
            seen.add(at)
            at = parents.get(at, 0)
        total += ticks[pid] if at == root else 0
    return total


def _supervise(cmd: list[str], directory: Path, manifest: Manifest, *, backend: str, label: str,
               env: dict | None = None, on_stdout=None, on_stderr=None, should_cancel=None,
               watch_disk: bool = False, watch_idle: bool = False) -> ExecResult:
    """Launch, stream both pipes, and stop on timeout, cancel, disk overrun or a hang."""
    started = time.time()
    try:
        proc = subprocess.Popen(
            # None means the caller built none (_run_plain): then everything but Primnox's own keys.
            cmd, cwd=str(directory), env=child_env() if env is None else env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            **({} if os.name == "nt" else {"start_new_session": True}),
        )
    except (OSError, FileNotFoundError) as exc:
        return ExecResult(backend=backend, error=f"could not start {label}: {exc}",
                          duration_ms=int((time.time() - started) * 1000))

    out_buf: list[str] = []
    err_buf: list[str] = []
    budget_out, budget_err = [MAX_STREAM_CHARS], [MAX_STREAM_CHARS]
    threads = [
        threading.Thread(target=_reader, args=(proc.stdout, out_buf, on_stdout, budget_out), daemon=True),
        threading.Thread(target=_reader, args=(proc.stderr, err_buf, on_stderr, budget_err), daemon=True),
    ]
    for t in threads:
        t.start()

    deadline = started + manifest.timeout_s
    disk_limit = int(manifest.disk_mb) * 1024 * 1024 if watch_disk and manifest.disk_mb else None
    next_disk_check = started + DISK_POLL_S
    timed_out = cancelled = disk_exceeded = hung = False
    # The hang watchdog the Windows sandbox has (appcontainer.run), with its limit.
    last_activity, last_sample, next_idle_check = started, None, started + 1.0
    while True:
        if proc.poll() is not None:
            break
        if time.time() > deadline:
            timed_out = True
            _kill_tree(proc)
            break
        if disk_limit and time.time() >= next_disk_check:
            next_disk_check = time.time() + DISK_POLL_S
            if _dir_bytes(directory) > disk_limit:
                disk_exceeded = True
                _kill_tree(proc)
                break
        if watch_idle and time.time() >= next_idle_check:
            next_idle_check = time.time() + 1.0
            sample = (_tree_cpu_ticks(proc.pid), budget_out[0], budget_err[0])
            if sample != last_sample:
                last_sample, last_activity = sample, time.time()
            elif time.time() - last_activity >= appcontainer.IDLE_HANG_S:
                hung = True
                _kill_tree(proc)
                break
        # CRS §9.2 — a cancellation checkpoint on the poll loop, so stop takes
        # effect while the process is still running.
        if should_cancel is not None and should_cancel():
            cancelled = True
            _kill_tree(proc)
            break
        time.sleep(0.05)

    for t in threads:
        t.join(timeout=KILL_GRACE_S)

    # A burst that finished between polls is caught here, after the fact —
    # the run fails rather than being presented as a success.
    if disk_limit and not disk_exceeded and _dir_bytes(directory) > disk_limit:
        disk_exceeded = True

    return ExecResult(
        exit_code=proc.returncode, stdout="".join(out_buf), stderr="".join(err_buf),
        backend=backend, timed_out=timed_out, cancelled=cancelled,
        error=_DISK_EXCEEDED.format(mb=manifest.disk_mb) if disk_exceeded else HUNG if hung else None,
        duration_ms=int((time.time() - started) * 1000),
        truncated=budget_out[0] <= 0 or budget_err[0] <= 0,
    )
