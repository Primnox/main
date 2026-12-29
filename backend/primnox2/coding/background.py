"""Commands Code leaves running: dev servers, watchers, long builds.

code_run with background=true starts one here and returns after a few seconds
with what it printed so far, instead of holding the turn until it ends or
times out (a dev server never ends). The model reads newer output with
code_output and stops it with code_stop; the person sees each one above the
composer, with its address and a Stop button (routes.py: /background).

Jobs belong to a session and live as long as the app: closing Primnox stops
them all (atexit), and so does deleting the session.
"""
from __future__ import annotations

import os
import atexit
import re
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

MAX_JOBS = 4             # per session; a fifth has to stop one first
TAIL_LINES = 2000        # kept per job
READ_LINES = 200         # handed to the model per code_output call
FIRST_WAIT_S = 4.0       # how long code_run waits for a background start to settle

# The first local address a server prints ("Local: http://localhost:5173/").
_URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\])(?::\d+)?[^\s'\"<>)\]]*")
# Colour codes, which servers print even into a pipe.
_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def kill_tree(proc: subprocess.Popen) -> None:
    """Stop a process and its children (a dev server forks its own)."""
    below: list = []
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        # Listed before the shell goes: a child of a process that ended is nobody's child. There is no
        # taskkill here, so a stopped test run went on by itself (2026-12-22).
        import psutil
        try:
            below = psutil.Process(proc.pid).children(recursive=True)
        except psutil.Error:
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass
    for child in below:
        try:
            child.kill()
        except Exception:                                   # noqa: BLE001 - already gone
            pass


@dataclass
class Job:
    id: str
    conversation_id: str
    command: str
    description: str
    proc: subprocess.Popen
    started: float = field(default_factory=time.time)
    tail: deque = field(default_factory=lambda: deque(maxlen=TAIL_LINES))
    total: int = 0          # lines printed so far
    seen: int = 0           # lines the model has been given
    url: str = ""
    stopped: bool = False   # stopped by someone, not exited by itself
    ended: float | None = None
    reader: threading.Thread | None = None

    def lines_since(self, n: int) -> list[str]:
        """Lines numbered n.. that are still in the tail."""
        first = self.total - len(self.tail)
        return list(self.tail)[max(0, n - first):]

    def info(self) -> dict:
        code = self.proc.poll()
        return {
            "id": self.id,
            "command": self.command,
            "description": self.description,
            "url": self.url,
            "started": self.started,
            "running": code is None,
            "exit_code": code,
            "stopped": self.stopped,
            "ended": self.ended,
            "last": [l for l in list(self.tail)[-6:]],
        }


_lock = threading.Lock()
_jobs: dict[str, dict[str, Job]] = {}
_counter = [0]


def _pump(job: Job) -> None:
    out = job.proc.stdout
    assert out is not None
    for raw in iter(out.readline, b""):
        line = _ANSI.sub("", raw.decode("utf-8", errors="replace").rstrip("\r\n"))
        with _lock:
            job.tail.append(line)
            job.total += 1
            if not job.url and (m := _URL.search(line)):
                job.url = m.group(0).rstrip(".,/") + "/"
                job.url = job.url.replace("0.0.0.0", "localhost")
    job.proc.wait()
    job.ended = time.time()


def running(conversation_id: str) -> list[Job]:
    with _lock:
        return [j for j in _jobs.get(conversation_id, {}).values() if j.proc.poll() is None]


def start(conversation_id: str, cwd: Path, argv: list[str], command: str, description: str = "",
          env: dict | None = None, creationflags: int = 0) -> Job:
    if len(running(conversation_id)) >= MAX_JOBS:
        names = ", ".join(f"{j.id} ({j.command[:40]})" for j in running(conversation_id))
        raise RuntimeError(f"{MAX_JOBS} commands are already running in the background: {names}. "
                           "Stop one with code_stop first.")
    proc = subprocess.Popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, env=env, creationflags=creationflags)
    with _lock:
        _counter[0] += 1
        job = Job(id=f"bg{_counter[0]}", conversation_id=conversation_id, command=command,
                  description=description.strip().rstrip("."), proc=proc)
        _jobs.setdefault(conversation_id, {})[job.id] = job
    job.reader = threading.Thread(target=_pump, args=(job,), name=f"code-bg-{job.id}", daemon=True)
    job.reader.start()
    return job


def settle(job: Job, wait: float = FIRST_WAIT_S) -> None:
    """Wait until it exits, prints an address, or `wait` seconds pass."""
    until = time.monotonic() + wait
    while time.monotonic() < until and job.proc.poll() is None and not job.url:
        time.sleep(0.1)
    if job.proc.poll() is not None and job.reader:
        job.reader.join(timeout=2)


def get(conversation_id: str, job_id: str) -> Job | None:
    with _lock:
        return _jobs.get(conversation_id, {}).get(job_id.strip())


def jobs(conversation_id: str) -> list[dict]:
    """Every job of the session, newest first; finished ones stay listed until dismissed."""
    with _lock:
        mine = list(_jobs.get(conversation_id, {}).values())
    return [j.info() for j in sorted(mine, key=lambda j: j.started, reverse=True)]


def read(job: Job, wait: float = 0.0) -> tuple[list[str], int]:
    """The lines the model hasn't seen (at most READ_LINES, the newest), and how many were skipped."""
    until = time.monotonic() + max(0.0, min(wait, 30.0))
    while time.monotonic() < until and job.total == job.seen and job.proc.poll() is None:
        time.sleep(0.2)
    with _lock:
        new = job.lines_since(job.seen)
        job.seen = job.total
    skipped = max(0, len(new) - READ_LINES)
    return new[-READ_LINES:], skipped


def stop(conversation_id: str, job_id: str) -> Job | None:
    job = get(conversation_id, job_id)
    if job is None:
        return None
    if job.proc.poll() is None:
        job.stopped = True
        kill_tree(job.proc)
        try:
            job.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
    return job


def dismiss(conversation_id: str, job_id: str) -> bool:
    """Forget a job, stopping it first if it still runs."""
    job = stop(conversation_id, job_id)
    if job is None:
        return False
    with _lock:
        _jobs.get(conversation_id, {}).pop(job.id, None)
    return True


def stop_all(conversation_id: str | None = None) -> None:
    with _lock:
        targets = [j for cid, js in _jobs.items() if conversation_id in (None, cid) for j in js.values()]
    for j in targets:
        if j.proc.poll() is None:
            j.stopped = True
            kill_tree(j.proc)
    if conversation_id is not None:
        with _lock:
            _jobs.pop(conversation_id, None)


atexit.register(stop_all)
