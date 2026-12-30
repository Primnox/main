"""Execution sessions — the Sandbox Manager's public surface.

One call, `execute()`, drives the whole lifecycle:

    validate manifest → create session → snapshot → run → snapshot → diff
    → persist → emit → clean up

Every stage emits an event on the same bus chat uses, so the frontend renders
execution the way it already renders tokens. There is no separate execution
channel and no special-case client logic (CRS §12.5).

A Turn may own several execution sessions — Python, then shell, then another
Python — which is why the session is its own object rather than a field on the
job. The job says what to do; the session records what happened.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import sys
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Callable

from ..ids import new_id
from ..kernel.events import bus
from ..storage import db
from . import permissions, snapshots, supervisor, workspace

EXEC = "exec"

# Kept inline in the database and the event payload. Anything larger is
# written to the session's logs directory and referenced instead (CRS §6.2.4:
# events are not a blob store).
INLINE_OUTPUT_CHARS = 8000

now_ms = lambda: int(time.time() * 1000)

# Enough to hold any plausible generated script without letting a runaway
# payload bloat the row.
MAX_RECORDED_CODE = 100_000


def _clip(text: str) -> tuple[str, bool]:
    if len(text) <= INLINE_OUTPUT_CHARS:
        return text, False
    return text[:INLINE_OUTPUT_CHARS] + "\n… output truncated …", True


class ExecutionSession:
    """One run. Addressable, cancellable, and durable across a crash."""

    def __init__(self, *, runtime: str, manifest: permissions.Manifest,
                 job_id: str | None = None, turn_id: str | None = None,
                 conversation_id: str | None = None, code: str = "") -> None:
        self.id = new_id(EXEC)
        self.runtime = runtime
        # Kept so a surprising result can be traced back to its cause. Without
        # it a run that produced a nearly empty document could not be blamed on
        # the model or on the parser — there was nothing to look at.
        self.code = code
        self.manifest = manifest
        self.job_id = job_id
        self.turn_id = turn_id
        self.conversation_id = conversation_id
        self.directory: Path | None = None
        self.ephemeral = True

    # ── events ───────────────────────────────────────────────────────────
    def emit(self, kind: str, payload: dict) -> None:
        """Conversation scope when the session belongs to one, ambient
        otherwise — a watch-folder ingest has no conversation to name."""
        payload = {"execution_id": self.id, **payload}
        if self.conversation_id:
            bus.emit(kind, payload, conversation_id=self.conversation_id, turn_id=self.turn_id)
        else:
            bus.emit(kind, payload, scope="ambient")

    # ── persistence ──────────────────────────────────────────────────────
    def _insert(self) -> None:
        with db.tx() as c:
            c.execute(
                "INSERT INTO execution_sessions"
                " (id,job_id,turn_id,workspace_id,runtime,manifest,status,session_dir,code,created_at)"
                " VALUES (?,?,?,?,?,?, 'created', ?,?,?)",
                (self.id, self.job_id, self.turn_id, self.manifest.workspace_id,
                 self.runtime, json.dumps(self.manifest.to_dict()),
                 str(self.directory) if self.directory else None,
                 (self.code or "")[:MAX_RECORDED_CODE], now_ms()),
            )

    def _update(self, **fields) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        with db.tx() as c:
            c.execute(f"UPDATE execution_sessions SET {cols} WHERE id=?",
                      (*fields.values(), self.id))


def execute(
    *,
    code: str,
    runtime: str = "python",
    manifest: permissions.Manifest | None = None,
    job_id: str | None = None,
    turn_id: str | None = None,
    conversation_id: str | None = None,
    should_cancel: Callable[[], bool] | None = None,
    keep_workspace: bool = False,
    siblings: dict[str, str] | None = None,
) -> dict:
    """Run code under the Sandbox Manager and return a structured result.

    `should_cancel` is polled while the process runs (CRS §9.2). Cancellation
    kills the process tree; whatever it wrote to disk before dying is still
    snapshotted, because a stopped execution is not a reason to throw away
    what it produced.
    """
    manifest = manifest or permissions.manifest_for(runtime)
    session = ExecutionSession(
        runtime=runtime, manifest=manifest, code=code,
        job_id=job_id, turn_id=turn_id, conversation_id=conversation_id,
    )

    # The Kernel validates the manifest before anything launches.
    errors = permissions.validate(manifest)
    if errors:
        session.directory = None
        session._insert()
        session._update(status="failed", error="; ".join(errors), finished_at=now_ms())
        session.emit("sandbox.failed", {"reason": "invalid_manifest", "errors": errors})
        return _result(session, ok=False, error="; ".join(errors), code="invalid_manifest")

    directory, ephemeral = workspace.resolve(session.id, manifest.workspace_id)
    session.directory, session.ephemeral = directory, ephemeral
    session._insert()

    try:
        # The neighbours count too: run.js that only requires deck.js still needs
        # what deck.js names (pptxgenjs, the skill's scripts).
        workspace.install_helpers(directory, runtime, "\n".join([code, *(siblings or {}).values()]))
        workspace.write_script(directory, runtime, code)
        # Before the snapshot, so they don't come back as files the run made.
        workspace.write_siblings(directory, siblings or {})
    except (OSError, ValueError) as exc:
        session._update(status="failed", error=str(exc), finished_at=now_ms())
        session.emit("sandbox.failed", {"reason": "workspace_unavailable", "message": str(exc)})
        return _result(session, ok=False, error=str(exc), code="workspace_unavailable")

    session.emit("sandbox.created", {
        "runtime": runtime,
        "manifest": manifest.to_dict(),
        "summary": manifest.describe(),
        "ephemeral": ephemeral,
    })

    carried, left_behind = _from_earlier_runs(session, directory)
    brought = _bring_files(session, directory, code, carried)
    before = snapshots.snapshot(directory)
    session._update(status="running", started_at=now_ms())
    session.emit("sandbox.progress", {"phase": "running"})

    result = supervisor.run(
        directory, runtime, manifest,
        on_stdout=lambda line: session.emit("sandbox.stdout", {"line": line}),
        on_stderr=lambda line: session.emit("sandbox.stderr", {"line": line}),
        should_cancel=should_cancel,
    )

    # Snapshot even on failure: a script that crashed halfway still changed
    # files, and hiding that is how a "failed" execution silently leaves a
    # half-written tree behind.
    after = snapshots.snapshot(directory)
    changes = snapshots.diff(before, after)

    # Files an execution produced become assets, so the user can actually open
    # them. Without this the only way to reach a generated PDF is to be told a
    # filesystem path and go digging — which is the same as not producing it.
    artifacts = _register_artifacts(session, directory, changes, brought)
    session.emit("sandbox.snapshot", {
        "changes": changes,
        "summary": snapshots.summarize(changes),
        "artifacts": artifacts,
    })

    _write_logs(directory, result)
    stdout, out_clipped = _clip(result.stdout)
    stderr, err_clipped = _clip(result.stderr)

    status = _status_for(result)
    session._update(
        status=status, backend=result.backend, exit_code=result.exit_code,
        stdout=stdout, stderr=stderr, snapshot=json.dumps(changes),
        error=result.error, finished_at=now_ms(),
    )

    payload = {
        "status": status, "exit_code": result.exit_code, "backend": result.backend,
        "duration_ms": result.duration_ms, "changes": changes,
        "stdout": stdout, "stderr": stderr,
        "truncated": out_clipped or err_clipped or result.truncated,
    }
    if status == "completed":
        session.emit("sandbox.completed", payload)
    else:
        session.emit("sandbox.failed", {**payload, "reason": _reason_for(result)})

    # An ephemeral directory that produced nothing is destroyed. One that did
    # is kept, so "accept or revert" has something to act on.
    destroyed = False
    if ephemeral and not keep_workspace and snapshots.is_empty(changes):
        destroyed = workspace.destroy(directory)
        if destroyed:
            session._update(status="destroyed" if status == "completed" else status)
            session.emit("sandbox.destroyed", {"reason": "no_changes"})

    return _result(
        session, ok=(status == "completed"), stdout=stdout, stderr=stderr,
        exit_code=result.exit_code, changes=changes, backend=result.backend,
        duration_ms=result.duration_ms, error=result.error,
        code=None if status == "completed" else _reason_for(result),
        destroyed=destroyed, carried=carried, left_behind=left_behind, brought=brought,
    )


def _status_for(r: supervisor.ExecResult) -> str:
    if r.cancelled:
        return "cancelled"
    if r.success:
        return "completed"
    return "failed"


def _reason_for(r: supervisor.ExecResult) -> str:
    if r.cancelled:
        return "cancelled_by_user"
    if r.timed_out:
        return "timeout"
    if r.error:
        # Distinct from launch_failed on purpose: the execution launched and
        # ran, it simply wrote past what its manifest declared. Reporting that
        # as "launch_failed" tells the model to retry a launch that worked.
        if "disk limit" in r.error:
            return "disk_limit_exceeded"
        if r.error == supervisor.HUNG:
            return "hung"
        return "sandbox_unavailable" if "isolation backend" in r.error else "launch_failed"
    return "nonzero_exit"


# Files larger than this stay on disk and are referenced by path only. Copying
# a multi-gigabyte artifact into the content-addressed store would cost more
# than it buys.
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


def _from_earlier_runs(session: "ExecutionSession", directory: Path) -> tuple[list[str], list[str]]:
    """The files this answer's earlier runs made, copied in (workspace.carry_over)."""
    if not session.turn_id or not session.ephemeral:
        return [], []           # a stored workspace keeps its own files already
    rows = db.connect().execute(
        "SELECT session_dir, snapshot FROM execution_sessions WHERE turn_id=? AND id<>?"
        "   AND workspace_id IS NULL AND session_dir IS NOT NULL AND snapshot IS NOT NULL"
        " ORDER BY created_at, rowid", (session.turn_id, session.id)).fetchall()
    earlier = [(Path(r["session_dir"]), json.loads(r["snapshot"])) for r in rows]
    # Half the run's disk limit: the other half is for what it makes from them.
    return workspace.carry_over(directory, earlier, int(session.manifest.disk_mb) * 1024 * 1024 // 2)


ORIGINAL = "original"        # the folder a file is in as it was before this turn (_bring_files)
# A script that looks round for the file instead of naming it. Asked to change plan.pdf, a model first listed the folder,
# found nothing, told the person "the sandbox search found no copy of it" and built the PDF again from its text (2026-12-30).
_LOOKS_ROUND = re.compile(r"\b(?:listdir|scandir|os\.walk|glob|iterdir|rglob|readdir(?:Sync)?)\b")


def _bring_files(session: "ExecutionSession", directory: Path, code: str, carried: list[str] = ()) -> dict[str, str]:
    """Put the chat's files that the code names where it can open them, newest version of each.

    An execution starts in an empty folder, so "change the second slide" could only be done by
    making the deck again. Copied, never linked: the stored file can't be changed from in there.
    Returns each name and the asset it came from. As `original/<name>` a script gets the file as it was before this
    turn: what an earlier run of the turn spoiled is what its next run finds (_from_earlier_runs).
    """
    from ..assets import versions  # local: avoids an import cycle

    out: dict[str, str] = {}
    try:
        files = versions.chat_files(session.conversation_id)
    except Exception:
        return out
    # Changed again, a carried file is a new version of the one in the chat, not a second one.
    out.update({Path(rel).name: files[Path(rel).name]["id"] for rel in carried if Path(rel).name in files})
    looks_round = session.ephemeral and _LOOKS_ROUND.search(code) is not None
    said = _unescaped(code)
    asks_first = _ORIGINAL.search(said) is not None
    room = MAX_ARTIFACT_BYTES           # for files that only might be meant, the newest first
    for name, asset in reversed(files.items()):
        # The stored name may be anything an upload was called; only a plain one is used.
        if Path(name).name != name:
            continue
        named = _named_in(said, name)
        if named and asks_first:
            try:
                first = versions.chat_files(session.conversation_id, before_turn=session.turn_id).get(name) or asset
                (directory / ORIGINAL).mkdir(exist_ok=True)
                shutil.copyfile(first["path"], directory / ORIGINAL / name)
                out[name] = asset["id"]
            except OSError:
                pass
        here = named or name
        if (directory / here).exists() and (here not in carried or _whole(here, (directory / here).read_bytes())):
            continue            # what an earlier run of this answer made of it, unless that run was stopped in the middle
        if not named:
            # Theirs only. What Primnox made in an earlier answer is there for a script that names it, not for any that looks.
            # Nor a copy.py, which Python would take for its own.
            if (not looks_round or not asset["given"] or (asset.get("bytes") or 0) > room
                    or (name.endswith(".py") and Path(name).stem in sys.stdlib_module_names)):
                continue
            room -= asset.get("bytes") or 0
        try:
            if (asset.get("bytes") or 0) <= MAX_ARTIFACT_BYTES:
                shutil.copyfile(asset["path"], directory / here)
                out[name] = asset["id"]
        except OSError:
            continue        # the code says what it couldn't open
    return out


_ORIGINAL = re.compile(rf"""["'/\\]{ORIGINAL}["'/\\]""")


def _unescaped(code: str) -> str:
    """Code with the letters its strings stand for: 'Anna\\'s plan.docx' and '\\u00dcbersicht.pdf' name a file too."""
    code = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), code)
    return re.sub(r"\\(['\"])", r"\1", code)


def _same_name(a: str, b: str) -> bool:
    return unicodedata.normalize("NFC", a).casefold() == unicodedata.normalize("NFC", b).casefold()


def _named_in(code: str, name: str) -> str:
    """How the code spells the file, or "": in other capitals, which are the same to Windows, or with an umlaut in two signs, as a Mac
    writes it. The file is put there under that spelling."""
    for way in (name, unicodedata.normalize("NFC", name), unicodedata.normalize("NFD", name)):
        if way in code:
            return way
        if (found := re.search(re.escape(way), code, re.IGNORECASE)):
            return found[0]
    return ""


def _whole(name: str, data: bytes) -> bool:
    """Whether a document can be opened at all. A run that was stopped while it saved left 500 bytes of a Word file, which became the
    newest version: "try again" then had nothing to start from (2026-12-30)."""
    end = Path(name).suffix.lower()
    if end in (".docx", ".docm", ".xlsx", ".xlsm", ".pptx", ".pptm"):
        return zipfile.is_zipfile(io.BytesIO(data))
    return b"%%EOF" in data[-2048:] if end == ".pdf" else bool(data)


def _register_artifacts(session: "ExecutionSession", directory: Path,
                        changes: dict, brought: dict[str, str] | None = None) -> list[dict]:
    """Turn files this execution wrote into openable assets."""
    from ..assets import service as assets  # local: avoids an import cycle

    out: list[dict] = []
    for rel in (changes.get("created", []) + changes.get("modified", [])):
        path = directory / rel
        try:
            if not path.is_file() or path.stat().st_size > MAX_ARTIFACT_BYTES:
                continue
            data = path.read_bytes()
        except OSError:
            continue
        name = next((n for n in brought or {} if _same_name(n, path.name)), path.name)
        if (brought or {}).get(name) and not _whole(name, data):
            continue
        try:
            asset = assets.ingest_bytes(
                data, name, source="tool_output",
                conversation_id=session.conversation_id, turn_id=session.turn_id,
            )
        except Exception:
            # A failed registration must never fail an execution that already
            # produced the file.
            continue
        was = (brought or {}).get(name)
        if was:
            # The same file, changed: a new version of it, so the old one can be had back.
            try:
                from ..assets import versions
                versions.supersede(was, asset["id"], summary="Changed by Primnox", turn_id=session.turn_id)
            except Exception:
                pass
        out.append({"asset_id": asset["id"], "name": name,
                    "path": rel, "bytes": len(data)})
    return out


def _write_logs(directory: Path, r: supervisor.ExecResult) -> None:
    """Full streams to disk, so truncation in the event payload never loses them."""
    try:
        for name, text in (("stdout.log", r.stdout), ("stderr.log", r.stderr)):
            if text:
                workspace.write_own(directory, f"logs/{name}", text.encode("utf-8", errors="replace"))
    except OSError:
        # Losing the log file must not fail an execution that already ran.
        pass


def _result(session: ExecutionSession, *, ok: bool, **extra) -> dict:
    return {
        "execution_id": session.id,
        "ok": ok,
        "runtime": session.runtime,
        "workspace": str(session.directory) if session.directory else None,
        **extra,
    }


# ── recovery ─────────────────────────────────────────────────────────────────
def sweep_on_boot() -> int:
    """A session still marked running is a process that outlived the runtime.

    Its OS process is gone with the old interpreter, so the row is the only
    thing left to correct (CRS §10.3).
    """
    with db.tx() as c:
        return c.execute(
            "UPDATE execution_sessions SET status='failed',"
            "       error='interrupted by shutdown', finished_at=?"
            " WHERE status IN ('created','running')",
            (now_ms(),),
        ).rowcount


def get(execution_id: str) -> dict | None:
    row = db.connect().execute(
        "SELECT * FROM execution_sessions WHERE id=?", (execution_id,)
    ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["manifest"] = json.loads(d["manifest"]) if d["manifest"] else {}
    d["snapshot"] = json.loads(d["snapshot"]) if d["snapshot"] else None
    return d


def for_turn(turn_id: str) -> list[dict]:
    rows = db.connect().execute(
        "SELECT id, runtime, status, exit_code, backend, created_at, finished_at"
        "  FROM execution_sessions WHERE turn_id=? ORDER BY created_at",
        (turn_id,),
    )
    return [dict(r) for r in rows]
