"""Run one job: model-written Python in a fresh folder, files back out.

The runner holds no secrets and has no network route, so the worst a job can
do is waste its own time. What it must not do is leave anything behind for the
next job on a warm Lambda: every run gets its own folder and process group,
and both are destroyed before the result is returned.

Nothing here logs code, output text or file contents.
"""

from __future__ import annotations

import base64
import mimetypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Limits:
    run_seconds: int = 60
    max_code_bytes: int = 100_000
    max_input_files: int = 5
    max_input_bytes: int = 3_000_000
    max_output_bytes: int = 4_000_000
    max_file_write_bytes: int = 50_000_000
    max_stream_chars: int = 20_000
    preview_seconds: int = 60
    max_previews: int = 3


OFFICE_EXTS = {".pptx", ".docx", ".xlsx", ".ppt", ".doc", ".xls", ".odp", ".odt", ".ods"}

EXTRA_MIME = {
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".csv": "text/csv",
    ".md": "text/markdown",
    ".svg": "image/svg+xml",
}


class JobError(Exception):
    """A request the runner refuses; `code` is stable for the client."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def mime_for(name: str) -> str:
    ext = Path(name).suffix.lower()
    return EXTRA_MIME.get(ext) or mimetypes.guess_type(name)[0] or "application/octet-stream"


def safe_name(name: str) -> str:
    """A bare file name: no folders, no dot-files, nothing that escapes."""
    base = str(name).strip()
    if not base or "/" in base or "\\" in base or base.startswith(".") or "\x00" in base:
        raise JobError("bad_input", "Input file names must be plain names.")
    return base[:120]


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit // 2] + "\n… [cut] …\n" + text[-limit // 2 :]


def _preexec(limits: Limits):
    """POSIX only: cap file size and CPU, so a runaway job dies by itself."""
    if os.name != "posix":
        return None

    def apply() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_FSIZE, (limits.max_file_write_bytes,) * 2)
        cpu = limits.run_seconds + 5
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))

    return apply


def _kill_group(proc: subprocess.Popen) -> None:
    """Kill the job and anything it started (background processes included)."""
    if os.name == "posix":
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    else:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    try:
        proc.kill()
    except ProcessLookupError:
        pass


def find_soffice() -> str | None:
    for cand in (os.environ.get("SOFFICE_PATH"), "soffice", "libreoffice", "/opt/libreoffice/program/soffice"):
        if cand and (shutil.which(cand) or Path(cand).is_file()):
            return shutil.which(cand) or cand
    return None


def make_preview(src: Path, work: Path, limits: Limits) -> bytes | None:
    """Office file → PDF with LibreOffice. None when unavailable or it fails."""
    soffice = find_soffice()
    if not soffice:
        return None
    out = work / "preview"
    out.mkdir(exist_ok=True)
    profile = work / "lo-profile"
    try:
        subprocess.run(
            [
                soffice,
                f"-env:UserInstallation=file://{profile.as_posix()}",
                "--headless",
                "--norestore",
                "--convert-to",
                "pdf",
                "--outdir",
                str(out),
                str(src),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=limits.preview_seconds,
            env={**os.environ, "HOME": str(work)},
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None
    pdf = out / (src.stem + ".pdf")
    return pdf.read_bytes() if pdf.is_file() else None


def run_job(
    code: str,
    files: list[dict] | None = None,
    limits: Limits = Limits(),
    python: str = sys.executable,
    previewer=make_preview,
) -> dict:
    if not isinstance(code, str) or not code.strip():
        raise JobError("bad_input", "There is no code to run.")
    if len(code.encode("utf-8")) > limits.max_code_bytes:
        raise JobError("too_large", "The code is too long to run.")
    files = files or []
    if len(files) > limits.max_input_files:
        raise JobError("too_large", f"At most {limits.max_input_files} input files.")

    decoded: list[tuple[str, bytes]] = []
    total = 0
    for f in files:
        name = safe_name(f.get("name", ""))
        try:
            data = base64.b64decode(f.get("b64", ""), validate=True)
        except Exception as exc:  # noqa: BLE001 — any decode failure is bad input
            raise JobError("bad_input", f"Input file {name} is not valid base64.") from exc
        total += len(data)
        decoded.append((name, data))
    if total > limits.max_input_bytes:
        raise JobError("too_large", "The input files are too large.")

    root = Path(tempfile.gettempdir())
    work = root / f"job-{uuid.uuid4().hex}"
    started = time.monotonic()
    try:
        (work / "inputs").mkdir(parents=True)
        (work / "outputs").mkdir()
        for name, data in decoded:
            (work / "inputs" / name).write_bytes(data)
        script = work / "main.py"
        script.write_text(code, encoding="utf-8")

        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(work),
            "TMPDIR": str(work),
            "MPLBACKEND": "Agg",
            "MPLCONFIGDIR": str(work / ".mpl"),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "INPUT_DIR": str(work / "inputs"),
            "OUTPUT_DIR": str(work / "outputs"),
        }
        if os.name == "nt":  # Windows needs these to start Python at all
            for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
                if k in os.environ:
                    env[k] = os.environ[k]

        proc = subprocess.Popen(
            [python, "-I", str(script)],
            cwd=str(work),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
            creationflags=(subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0),
            preexec_fn=_preexec(limits),
        )
        timed_out = False
        try:
            out, err = proc.communicate(timeout=limits.run_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_group(proc)
            out, err = proc.communicate()
        finally:
            _kill_group(proc)

        results = []
        size = 0
        previews = 0
        for path in sorted((work / "outputs").rglob("*")):
            if not path.is_file():
                continue
            data = path.read_bytes()
            rel = path.relative_to(work / "outputs").as_posix()
            entry = {"name": rel, "mime": mime_for(rel), "bytes": len(data), "data": data}
            size += len(data)
            if path.suffix.lower() in OFFICE_EXTS and previews < limits.max_previews:
                previews += 1
                pdf = previewer(path, work, limits)
                if pdf:
                    entry["preview"] = pdf
                    size += len(pdf)
            results.append(entry)
        if size > limits.max_output_bytes:
            raise JobError(
                "output_too_large",
                f"The files made come to {size // 1000} KB; the limit is {limits.max_output_bytes // 1000} KB.",
            )

        return {
            "ok": proc.returncode == 0 and not timed_out,
            "exit_code": proc.returncode,
            "timed_out": timed_out,
            "duration_ms": int((time.monotonic() - started) * 1000),
            "stdout": _clip(out.decode("utf-8", "replace"), limits.max_stream_chars),
            "stderr": _clip(err.decode("utf-8", "replace"), limits.max_stream_chars),
            "files": [
                {
                    "name": r["name"],
                    "mime": r["mime"],
                    "bytes": r["bytes"],
                    "b64": base64.b64encode(r["data"]).decode("ascii"),
                    **(
                        {"preview": {"mime": "application/pdf", "b64": base64.b64encode(r["preview"]).decode("ascii")}}
                        if "preview" in r
                        else {}
                    ),
                }
                for r in results
            ],
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
