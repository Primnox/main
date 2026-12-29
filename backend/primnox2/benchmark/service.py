"""Run the computer-use benchmark from Settings.

The benchmark itself lives in `scripts/cua_bench` and is a separate process —
it opens browsers and real applications, and a crash in any of that must not
take the app down. This module starts that process, reads its progress lines,
and lists the runs it has written.

"Primnox" runs send each task to THIS server as a chat turn (`--agent backend
--backend-url` pointing back here), so what is graded is the app exactly as
it answers the person: their model, their settings, the real turn loop and its
permission prompts. "Reference" runs are the benchmark's scripted solutions,
which prove every task is solvable with Primnox's tools.

Two things keep a run inside the app safe for the person using it:

  * Its chats are archived as each task ends (the harness does that), so a run
    does not bury their own conversations.
  * `set_guard` holds the task's safety guard — Discord read-only, no Spotify
    account changes — for that task's conversation only, and the tool runtime
    refuses a call it rejects (`refusal_for`) before any handler or permission
    prompt runs.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .. import local_key
from .. import paths

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"

AGENTS = {"primnox": "backend", "reference": "oracle"}
SCOPES = {
    "real": ["--tier", "real"],
    "pages": ["--tier", "fixture", "--mode", "default"],
    "pages_full": ["--tier", "fixture", "--mode", "pairwise"],
}

_PROGRESS = re.compile(r"^\[\s*(\d+)/(\d+)\]\s+(\S+)\s+(\S+)\s+\((\d+) calls?, ([\d.]+)s\)(?: — (.*))?$")
_COMPOSITE = re.compile(r"^composite (\S+)")
_KEPT_LINES = 200


class BenchmarkError(RuntimeError):
    pass


def results_dir() -> Path:
    path = paths.root() / "benchmark"
    path.mkdir(parents=True, exist_ok=True)
    return path


def available() -> str | None:
    """None when a run can start; otherwise the reason it cannot."""
    if sys.platform != "win32":
        return "The computer-use benchmark drives Windows applications, so it only runs on Windows."
    if not (SCRIPTS / "cua_bench" / "__main__.py").exists():
        return f"The benchmark isn't installed alongside this copy of Primnox (looked in {SCRIPTS})."
    try:
        import websockets.sync.client  # noqa: F401
    except ImportError:
        return "The benchmark needs the websockets package in the Python that runs Primnox."
    return None


# ── the one run that can be in progress ──────────────────────────────────────
class _Run:
    def __init__(self, run_id: str, agent: str, scope: str, out: Path, process: subprocess.Popen) -> None:
        self.id = run_id
        self.agent = agent
        self.scope = scope
        self.out = out
        self.process = process
        self.started = time.time()
        self.finished: float | None = None
        self.total = 0
        self.rows: list[dict] = []
        self.lines: list[str] = []
        self.model = ""
        self.composite: str | None = None
        self.stopping = False
        self.exit_code: int | None = None

    @property
    def status(self) -> str:
        if self.exit_code is None:
            return "stopping" if self.stopping else "running"
        if self.stopping:
            return "stopped"
        return "finished" if self.exit_code == 0 else "failed"

    def describe(self) -> dict:
        return {
            "id": self.id, "agent": self.agent, "scope": self.scope, "status": self.status,
            "started": int(self.started * 1000), "finished": int(self.finished * 1000) if self.finished else None,
            "done": len(self.rows), "total": self.total, "model": self.model, "composite": self.composite,
            "rows": self.rows, "log": self.lines[-40:],
        }


_lock = threading.Lock()
_current: _Run | None = None


def start(agent: str, scope: str, self_url: str) -> dict:
    global _current
    if agent not in AGENTS:
        raise BenchmarkError(f"agent must be one of {', '.join(AGENTS)}")
    if scope not in SCOPES:
        raise BenchmarkError(f"scope must be one of {', '.join(SCOPES)}")
    reason = available()
    if reason:
        raise BenchmarkError(reason)

    with _lock:
        if _current and _current.exit_code is None:
            raise BenchmarkError("A benchmark run is already in progress.")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        # The suffix is what the harness looks for to find the newest reference
        # run, whose failures mark tasks no agent could be expected to pass.
        run_id = f"{stamp}-{'oracle' if agent == 'reference' else 'primnox'}-{scope}"
        out = results_dir() / run_id
        command = [sys.executable, "-m", "cua_bench", "--agent", AGENTS[agent], *SCOPES[scope], "--out", str(out)]
        ours = {}
        if agent == "primnox":
            command += ["--backend-url", self_url]
            # It drives this very app, which answers only who has the key of this launch (local_key.py).
            ours = {"PRIMNOX2_LOCAL_KEY": k for k in local_key.headers().values()}
        env = {k: v for k, v in os.environ.items() if k not in ("PRIMNOX2_HOME",)} | ours
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        process = subprocess.Popen(
            command, cwd=str(SCRIPTS), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        _current = _Run(run_id, agent, scope, out, process)
        threading.Thread(target=_follow, args=(_current,), name="primnox2-benchmark", daemon=True).start()
        return _current.describe()


def _follow(run: _Run) -> None:
    assert run.process.stdout is not None
    for raw in run.process.stdout:
        line = raw.rstrip()
        if not line:
            continue
        run.lines.append(line)
        del run.lines[:-_KEPT_LINES]
        if line.startswith("backend ") and " · " in line:
            run.model = line.split(" · ", 1)[1].split(" · home ")[0]
        match = _PROGRESS.match(line)
        if match:
            index, total, mark, variant, calls, seconds, detail = match.groups()
            run.total = int(total)
            run.rows.append({"index": int(index), "variant": variant, "outcome": mark.lower(),
                             "calls": int(calls), "seconds": float(seconds), "detail": detail or ""})
            continue
        composite = _COMPOSITE.match(line)
        if composite:
            run.composite = composite.group(1)
    run.exit_code = run.process.wait()
    run.finished = time.time()


def stop() -> dict | None:
    run = _current
    if run is None or run.exit_code is not None:
        return run.describe() if run else None
    run.stopping = True
    # Asked, not killed. Measured: terminating the harness left its whole
    # browser running (Ctrl+Break never arrives, because the app has no console
    # to share with it). The harness watches for this file and unwinds through
    # its own cleanup — closing the windows it opened, stopping that browser.
    run.out.mkdir(parents=True, exist_ok=True)
    (run.out / STOP_FILE).write_text("stop requested from Settings", encoding="utf-8")
    threading.Thread(target=_kill_if_stuck, args=(run,), daemon=True).start()
    return run.describe()


STOP_FILE = "STOP"


def _kill_if_stuck(run: _Run, grace_s: float = 45.0) -> None:
    try:
        run.process.wait(timeout=grace_s)
        return
    except subprocess.TimeoutExpired:
        pass
    # The whole tree, listed before anything dies: once the harness is gone its
    # browser is re-parented and can no longer be found from here.
    try:
        import psutil
        parent = psutil.Process(run.process.pid)
        family = parent.children(recursive=True)
        parent.kill()
        for child in family:
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
    except Exception:
        run.process.kill()


def status() -> dict:
    return {"available": available() is None, "unavailable_reason": available(),
            "current": _current.describe() if _current else None}


# ── runs on disk ─────────────────────────────────────────────────────────────
def _safe_run_dir(run_id: str) -> Path:
    # ".." matches a plain [\w.-]+ and is a directory, so the name may not
    # start with a dot and must still resolve to a child of the results folder.
    if not re.fullmatch(r"[\w-][\w.-]*", run_id):
        raise KeyError(run_id)
    root = results_dir().resolve()
    path = (root / run_id).resolve()
    if path.parent != root or not path.is_dir():
        raise KeyError(run_id)
    return path


def _rows(path: Path) -> list[dict]:
    file = path / "results.jsonl"
    if not file.exists():
        return []
    rows = []
    for line in file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def list_runs() -> list[dict]:
    runs = []
    for path in sorted(results_dir().iterdir(), reverse=True):
        if not path.is_dir():
            continue
        card = _scorecard(path)
        rows = _rows(path)
        meta = (card or {}).get("meta", {})
        passed = sum(1 for r in rows if r["classification"]["primary"] == "success")
        scored = sum(1 for r in rows if r["classification"]["primary"] not in ("infra", "capability_gap"))
        runs.append({
            "id": path.name, "agent": "reference" if "-oracle" in path.name else "primnox",
            "scope": path.name.rsplit("-", 1)[-1] if path.name.count("-") >= 3 else "",
            "model": meta.get("model", ""), "complete": card is not None,
            "composite": (card or {}).get("composite"), "passed": passed, "scored": scored, "variants": len(rows),
            "current": bool(_current and _current.id == path.name and _current.exit_code is None),
        })
    return runs


def _scorecard(path: Path) -> dict | None:
    file = path / "scorecard.json"
    if not file.exists():
        return None
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def get_run(run_id: str) -> dict:
    path = _safe_run_dir(run_id)
    rows = [{
        "variant": r["variant"], "family": r["family"], "category": r["category"],
        "outcome": r["classification"]["primary"], "tags": r["classification"].get("tags", []),
        "detail": r["classification"].get("detail", ""), "calls": r["calls"], "seconds": r.get("duration"),
        "final": r.get("final", ""),
    } for r in _rows(path)]
    return {"id": run_id, "scorecard": _scorecard(path), "rows": rows,
            "has_report": (path / "report.html").exists() or _scorecard(path) is not None}


def _scripts_importable() -> None:
    # Once: each report built put the folder at the front of sys.path again,
    # so the path grew by one entry per report for the life of the app.
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))


def report_path(run_id: str) -> Path:
    path = _safe_run_dir(run_id)
    report = path / "report.html"
    if not report.exists():
        if _scorecard(path) is None:
            raise KeyError(run_id)
        _scripts_importable()
        from cua_bench.html import build
        build(path)
    return report


# ── the safety guard, per conversation ───────────────────────────────────────
_guards: dict[str, str] = {}


def set_guard(conversation_id: str, name: str | None) -> None:
    if not conversation_id:
        raise BenchmarkError("Say which chat this is for.")
    if name is None:
        _guards.pop(conversation_id, None)
        return
    if not re.fullmatch(r"[a-z_]+", name):
        raise BenchmarkError("not a guard name")
    _guard_function(name)          # an unknown name is refused now, not at the first tool call
    _guards[conversation_id] = name


def _guard_function(name: str):
    if str(SCRIPTS) not in sys.path:
        _scripts_importable()
    from cua_bench import guards
    guard = getattr(guards, name, None)
    if guard is None or name not in guards.GUARDS:
        raise BenchmarkError(f"no guard called {name!r}")
    return guard


def refusal_for(name: str, arguments: dict, conversation_id: str | None) -> str | None:
    """Why the benchmark's guard refuses this call, or None. Cheap when no run is guarding."""
    guard_name = _guards.get(conversation_id or "")
    if not guard_name:
        return None
    from cua_bench import guards
    return guards.check_guard(_guard_function(guard_name), name, arguments or {}, conversation_id)


def release(conversation_id: str) -> int:
    """End the computer-use sessions a benchmark task's conversation opened."""
    if not conversation_id:
        return 0
    from ..computer import session as sessions
    closed = 0
    while True:
        active = sessions.current(conversation_id)
        if not active:
            return closed
        active.close("benchmark finished")
        closed += 1
