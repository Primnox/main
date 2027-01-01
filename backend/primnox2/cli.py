"""primnox — Primnox in a terminal.

A thin client over the running backend (http://127.0.0.1:4109): it creates
conversations and turns over HTTP and follows them on the same `/ws` event
stream the desktop app folds (frontend/src/lib/crs.ts). Nothing here thinks.
Memory, tools, the sandbox, skills, privacy checks and model routing all stay
in the backend, so a reply here is the reply the app would have given.

The shape is OpenClaw's terminal chat (header, footer, slash commands, `!`
shell lines, session pickers, `--message`, `--json` reports, `doctor`) mixed
with what fits from DeepSeek Harness (a headless one-shot whose stdout is only
the answer and whose exit code says how the turn ended, `/permission`
presets, `/export`, `/goal`, `@file` references).

Run `primnox --help` for usage. Exit codes: 0 the turn completed, 1 it failed
or a command errored, 2 bad usage, 3 the backend is not running, 130 the turn
was cancelled with Ctrl+C.
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import shlex
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from rich.console import Console
from rich.markup import escape as _escape
from rich.syntax import Syntax
from rich.table import Table
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect as ws_connect

from . import local_key
from .coding import safe_git
from .context.cards import Live, in_words
from .said_safely import clean

try:                                    # Windows: single-key prompts and paste detection.
    import msvcrt
except ImportError:                     # pragma: no cover - POSIX
    msvcrt = None

PORT = 4109


def escape(said: object) -> str:
    """For whatever isn't this program's own words: no markup in it, and nothing the terminal would obey (said_safely.py)."""
    return _escape(clean(said))


def home() -> Path:
    return Path(os.getenv("PRIMNOX2_HOME") or Path.home() / "Documents" / "Primnox2")


def _version() -> str:
    """The app's own: the build leaves it beside the program (primnox_backend.spec), the source has it in the window's package.json."""
    for at in (Path(getattr(sys, "_MEIPASS", "")) / "app-version.txt", Path(__file__).resolve().parents[2] / "frontend" / "package.json"):
        try:
            said = at.read_text(encoding="utf-8")
            return (json.loads(said)["version"] if at.suffix == ".json" else said).strip()
        except (OSError, ValueError, KeyError):
            continue
    return "?"


VERSION = _version()


def _default_url() -> str:
    """Where Primnox listens: 4109, or the free port it took because another program had that one (src-tauri/src/backend.rs)."""
    if said := os.getenv("PRIMNOX_URL"):
        return said
    try:
        port = int(json.loads((home() / local_key.FILE).read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        port = PORT
    return f"http://127.0.0.1:{port}"


DEFAULT_URL = _default_url()
# Admitted by app.py's _CLI_ORIGINS. /ws refuses an upgrade without an Origin.
CLI_ORIGIN = "primnox-cli://localhost"
REPO = Path(__file__).resolve().parents[2]
FINAL = {"completed", "failed", "cancelled"}
SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
# Ports the doctor probes, named after what normally listens there.
SERVICES = {4119: "The Codex bridge", 11434: "Ollama"}

EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_DOWN, EXIT_CANCELLED = 0, 1, 2, 3, 130


# What account/reply_stats.py adds to the day's totals: whoever is counted has read this first.
COUNTED = ("[dim]Nothing here is saved. Primnox counts that a reply came, from which model and how fast: no words, no name. "
           "PRIMNOX2_COUNT_INCOGNITO=off, or Settings > Privacy & Security, stops that.[/]")


class _ConsoleRead:
    """Make Ctrl+C reach a console read that is waiting for a key.

    Under a pseudo-console (Windows Terminal, the Claude terminal panel) a
    Ctrl+C does not end the ReadConsoleW that input() is blocked in, so
    Python's KeyboardInterrupt only surfaced when Enter was pressed, and it
    swallowed whatever had been typed meanwhile. Measured in this CLI: the
    "Ctrl+C again to exit" hint appeared only after the next line was entered.
    The fix is a console control handler that cancels the main thread's
    pending synchronous read, and only while the CLI is actually waiting for
    the keyboard, never during an HTTP call. Python's own handler still runs
    (this one returns FALSE) and raises the KeyboardInterrupt.
    """

    def __init__(self) -> None:
        self.waiting = False
        self._cb = None

    def install(self) -> None:
        if os.name != "nt" or self._cb is not None:
            return
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenThread.restype = wintypes.HANDLE
        thread = k32.OpenThread(0x0001, False, k32.GetCurrentThreadId())   # THREAD_TERMINATE
        if not thread:
            return

        def cancel_later() -> None:
            time.sleep(0.05)            # Python's handler sets its interrupt event first
            if self.waiting:
                k32.CancelSynchronousIo(wintypes.HANDLE(thread))

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
        def handler(ctrl_type):
            if ctrl_type == 0 and self.waiting:                            # CTRL_C_EVENT
                threading.Thread(target=cancel_later, daemon=True).start()
            return False

        self._cb = handler
        k32.SetConsoleCtrlHandler(handler, True)

    def __enter__(self) -> "_ConsoleRead":
        self.waiting = True
        return self

    def __exit__(self, *exc) -> None:
        self.waiting = False


console_read = _ConsoleRead()


# ── Terminal ─────────────────────────────────────────────────────────────────
class Term:
    """Two streams that may or may not be the same screen.

    In a one-shot run stdout carries only the answer, so `primnox "q" > a.txt`
    writes a clean file while status, prompts and file paths go to stderr.
    Interactive chat draws everything on stdout.
    """

    def __init__(self, *, color: bool, oneshot: bool) -> None:
        no_color = not color or bool(os.getenv("NO_COLOR"))
        self.out = Console(highlight=False, soft_wrap=True, no_color=no_color,
                           force_terminal=None if not no_color else False)
        self.err = Console(stderr=True, highlight=False, soft_wrap=True, no_color=no_color,
                           force_terminal=None if not no_color else False)
        self.ui = self.err if oneshot else self.out
        self.oneshot = oneshot
        self.json = False           # --json: stdout holds one document, so nothing streams to it
        self.tty_in = sys.stdin.isatty()
        self.same_screen = sys.stdout.isatty() and sys.stderr.isatty()
        self.col0 = True            # the screen's cursor sits at the start of a line
        self.out_col0 = True        # the same, for stdout alone (it may be a file)
        self.after_line = True      # the last thing drawn was a status line, not reply text
        self._spin_shown = False
        self._spin_i = 0

    # -- assistant text, streamed raw: markup in a reply must never be parsed
    def text(self, s: str) -> None:
        s = clean(s)
        if not s or self.json:
            return
        self.unspin()
        sys.stdout.write(s)
        sys.stdout.flush()
        self.out_col0 = s.endswith("\n")
        if s.strip():
            self.after_line = False
        if self.same_screen or not self.oneshot:
            self.col0 = self.out_col0

    def newline(self) -> None:
        if not self.col0:
            self.text("\n")

    def end_text(self) -> None:
        """End the answer with a newline on stdout, wherever stdout goes."""
        if not self.out_col0:
            self.text("\n")

    # -- status lines (markup allowed; callers escape model-supplied text)
    def line(self, markup: str = "") -> None:
        self.unspin()
        if self.ui is self.out or self.same_screen:
            self.newline()
        self.ui.print(markup)
        self.col0 = True
        self.after_line = True

    # -- the transient "⠋ thinking… 4s" line
    def spin(self, msg: str) -> None:
        stream = self.ui.file
        if not stream.isatty() or not self.col0:
            return
        self._spin_i = (self._spin_i + 1) % len(SPIN)
        width = max(10, shutil.get_terminal_size((80, 20)).columns - 1)
        frame = f"{SPIN[self._spin_i]} {msg}"[:width]
        color = "" if self.ui.no_color else "\x1b[2m"
        reset = "" if self.ui.no_color else "\x1b[0m"
        stream.write(f"\r{color}{frame}{reset}\x1b[K")
        stream.flush()
        self._spin_shown = True

    def unspin(self) -> None:
        if self._spin_shown:
            self.ui.file.write("\r\x1b[K")
            self.ui.file.flush()
            self._spin_shown = False

    # -- input
    def ask_key(self, prompt: str, keys: str) -> str:
        """One keypress from `keys`. Ctrl+C returns "\\x03"."""
        self.line(prompt)
        if msvcrt is not None and self.tty_in:
            try:
                while True:
                    with console_read:
                        ch = msvcrt.getwch()
                    if ch in ("\x00", "\xe0"):          # arrow/function key prefix
                        msvcrt.getwch()
                        continue
                    if ch == "\x03":
                        return ch
                    if ch.lower() in keys:
                        self.ui.print(f"  [dim]› {ch.lower()}[/]")
                        return ch.lower()
            except KeyboardInterrupt:
                return "\x03"
        while True:
            try:
                with console_read:
                    got = input("  › ").strip().lower()
            except (KeyboardInterrupt, EOFError):
                return "\x03"
            if got[:1] and got[:1] in keys:
                return got[:1]

    def ask_line(self, prompt: str) -> str | None:
        self.line(prompt)
        try:
            with console_read:
                return input("  › ")
        except (KeyboardInterrupt, EOFError):
            return None


# ── Backend ──────────────────────────────────────────────────────────────────
class Unreachable(Exception):
    pass


class BackendError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _local_key(port: int) -> str:
    return local_key.read(home(), port)


class Backend:
    def __init__(self, url: str) -> None:
        self.url = url.rstrip("/")
        # Only for this PC's own backend (local_key.py): a --url elsewhere is told nothing.
        at = urlparse(self.url)
        self.key = _local_key(at.port or 80) if at.hostname in ("127.0.0.1", "localhost", "::1") else ""
        self.http = httpx.Client(base_url=self.url, timeout=httpx.Timeout(30.0, connect=3.0),
                                 headers=local_key.headers(self.key))

    def again(self) -> None:
        """Primnox was opened anew, and has a key of its own each time."""
        at = urlparse(self.url)
        if at.hostname in ("127.0.0.1", "localhost", "::1") and (key := _local_key(at.port or 80)) and key != self.key:
            self.key = key
            self.http.headers.update(local_key.headers(key))

    def call(self, method: str, path: str, body: dict | None = None,
             params: dict | None = None, timeout: float | None = None) -> dict:
        try:
            r = self.http.request(method, path, json=body, params=params,
                                  timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT)
        except httpx.ReadTimeout as exc:
            raise BackendError(504, "Primnox is taking too long to answer. Try again in a moment.") from exc
        except httpx.TransportError as exc:             # not there, or gone in the middle of an answer
            raise Unreachable(str(exc)) from exc
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail") or r.text
            except ValueError:
                detail = r.text
            raise BackendError(r.status_code, str(detail))
        return r.json() if r.content else {}

    def get(self, path: str, **params) -> dict:
        return self.call("GET", path, params={k: v for k, v in params.items() if v is not None})

    def post(self, path: str, body: dict | None = None) -> dict:
        return self.call("POST", path, body or {})

    def patch(self, path: str, body: dict) -> dict:
        return self.call("PATCH", path, body)

    def delete(self, path: str) -> dict:
        return self.call("DELETE", path)

    def upload(self, path: Path) -> dict:
        with path.open("rb") as fh:
            try:
                r = self.http.post("/assets", files={"file": (path.name, fh)}, timeout=120)
            except httpx.TransportError as exc:
                raise Unreachable(str(exc)) from exc
        if r.status_code >= 400:
            raise BackendError(r.status_code, r.text)
        return r.json()

    def download(self, asset_id: str, dest: Path) -> None:
        with self.http.stream("GET", f"/assets/{asset_id}/download", timeout=120) as r:
            if r.status_code >= 400:
                raise BackendError(r.status_code, f"download failed ({r.status_code})")
            with dest.open("wb") as fh:
                for chunk in r.iter_bytes():
                    fh.write(chunk)

    @property
    def ws_url(self) -> str:
        u = urlparse(self.url)
        return f"{'wss' if u.scheme == 'https' else 'ws'}://{u.netloc}/ws"


def app_program() -> "Path | None":
    """The installed app: this program is in its primnox_backend folder."""
    if not getattr(sys, "frozen", False):
        return None
    folder = Path(sys.executable).resolve().parent.parent
    return next((p for name in ("primnox2.exe", "Primnox.exe") if (p := folder / name).is_file()), None)


def start_primnox(url: str, say=lambda _s: None, wait_s: float = 90.0) -> "Backend | None":
    """Open the app and wait until its engine answers. None if it doesn't, or if it can't be opened from here."""
    app = app_program()
    if app is None or urlparse(url).hostname not in ("127.0.0.1", "localhost"):
        return None
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0          # detached, and out of reach of this terminal's Ctrl+C
    subprocess.Popen([str(app)], cwd=app.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    until = time.monotonic() + wait_s
    while time.monotonic() < until:
        backend = Backend(url if os.getenv("PRIMNOX_URL") else _default_url())
        try:
            backend.get("/health")
            backend.get("/models")                  # with its key, which it writes down as it starts
            return backend
        except (Unreachable, BackendError, httpx.HTTPError):
            say(f"Primnox is starting… {int(wait_s - (until - time.monotonic()))} s")
            time.sleep(0.5)
    return None


def start_hint() -> str:
    if getattr(sys, "frozen", False):
        return "Open Primnox, or let this do it: primnox --start"
    py = REPO / "backend" / "venv" / "Scripts" / "python.exe"
    run = REPO / "backend" / "run.py"
    return (f"Start it by opening the Primnox desktop app, or from PowerShell:\n"
            f"  & \"{py}\" \"{run}\"")


# ── Event stream ─────────────────────────────────────────────────────────────
class EventStream:
    """/ws, folded the way frontend/src/lib/crs.ts::CrsSocket folds it: a
    `hello` with a cursor, dedupe by event_id, events held back until their
    sequence is next, and a reconnect that replays what was missed."""

    GAP_WAIT_S = 1.0        # a hole that never fills is released, not waited on for ever

    def __init__(self, backend: Backend, cursor: int) -> None:
        self.backend = backend
        self.cursor = cursor
        self.conversations: list[str] = []
        self.q: queue.Queue = queue.Queue()
        self.fatal: str | None = None
        self.connected = threading.Event()
        self.synced = threading.Event()
        self._ws = None
        self._stop = threading.Event()
        self._seen: set[str] = set()
        self._pending: dict[int, dict] = {}
        self._pending_since = 0.0
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._run, name="primnox-cli-ws", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def subscribe(self, conversation_ids: list[str]) -> None:
        self.conversations = list(conversation_ids)
        self.synced.clear()
        ws = self._ws
        if ws is not None:
            try:
                self._hello(ws)
            except Exception:
                pass                    # the reconnect sends it

    def wait_synced(self, timeout: float) -> bool:
        return self.synced.wait(timeout)

    def _hello(self, ws) -> None:
        ws.send(json.dumps({"type": "hello", "last_event_seen": self.cursor,
                            "conversations": self.conversations, "want_ambient": False}))

    def _run(self) -> None:
        retry = 0
        while not self._stop.is_set():
            try:
                with ws_connect(self.backend.ws_url, origin=CLI_ORIGIN, open_timeout=5,
                                subprotocols=local_key.protocols(self.backend.key),
                                max_size=None, close_timeout=1) as ws:
                    self._ws = ws
                    retry = 0
                    self.q.put({"kind": "_connected"})
                    self.connected.set()
                    self._hello(ws)
                    while not self._stop.is_set():
                        try:
                            raw = ws.recv(timeout=0.5)
                        except TimeoutError:
                            self._release_gaps()
                            continue
                        self._on_raw(raw)
            except InvalidStatus as exc:
                code = getattr(getattr(exc, "response", None), "status_code", 0)
                if code == 403:
                    self.fatal = ("This Primnox backend refuses the CLI's event stream: it predates "
                                  "the CLI. Restart Primnox so it picks up the update.")
                    self.q.put({"kind": "_fatal"})
                    return
            except (OSError, ConnectionClosed, TimeoutError):
                pass
            finally:
                self._ws = None
                self.connected.clear()
                self.synced.clear()
            if self._stop.is_set():
                return
            self.q.put({"kind": "_disconnected"})
            self._stop.wait(min(1.0 * 2 ** retry, 10.0))
            self.backend.again()
            retry += 1

    def _on_raw(self, raw) -> None:
        try:
            e = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return
        kind = e.get("kind")
        if kind == "sync.required":
            self.q.put(e)
            return
        if kind == "sync.complete":
            head = int((e.get("payload") or {}).get("head") or self.cursor)
            with self._lock:
                for seq in sorted(s for s in self._pending if s <= head):
                    self.q.put(self._pending.pop(seq))
                self.cursor = max(self.cursor, head)
                self._drain()
            self.synced.set()
            return
        eid = e.get("event_id")
        if eid:
            if eid in self._seen:
                return
            self._seen.add(eid)
            if len(self._seen) > 20000:
                self._seen = set(list(self._seen)[-10000:])
        seq = e.get("sequence")
        if seq is None:
            self.q.put(e)
            return
        with self._lock:
            if seq <= self.cursor:
                return
            if seq == self.cursor + 1:
                self.q.put(e)
                self.cursor = seq
                self._drain()
            else:
                if not self._pending:
                    self._pending_since = time.monotonic()
                self._pending[seq] = e

    def _drain(self) -> None:
        while self.cursor + 1 in self._pending:
            self.cursor += 1
            self.q.put(self._pending.pop(self.cursor))
        if not self._pending:
            self._pending_since = 0.0

    def _release_gaps(self) -> None:
        with self._lock:
            if self._pending and time.monotonic() - self._pending_since > self.GAP_WAIT_S:
                low = min(self._pending)
                self.cursor = low - 1
                self._drain()
                if self._pending:
                    self._pending_since = time.monotonic()


# ── Formatting helpers ───────────────────────────────────────────────────────
def short_id(cid: str) -> str:
    core = cid.split("_", 1)[-1]
    return core[:10]


def ago(ms: int | None) -> str:
    if not ms:
        return ""
    s = max(0, time.time() - ms / 1000)
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{int(s // n)}{unit} ago"
    return "just now"


def compact_num(n: int | float | None) -> str:
    n = int(n or 0)
    return f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def one_line(s, width: int = 70) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= width else s[: width - 1] + "…"


_ARG_KEYS = ("query", "q", "url", "path", "file", "filename", "title", "name", "app",
             "command", "description", "summary", "goal", "text", "prompt", "code")


def arg_summary(arguments) -> str:
    if not isinstance(arguments, dict):
        return one_line(arguments, 60) if arguments else ""
    for key in _ARG_KEYS:
        v = arguments.get(key)
        if isinstance(v, str) and v.strip():
            return one_line(v.strip().splitlines()[0], 60)
    for v in arguments.values():
        if isinstance(v, str) and v.strip():
            return one_line(v, 60)
    return ""


def is_scratch(name: str) -> bool:
    """A long tool result spilled to disk (tools/runtime.py
    _promote_large_output names it `<tool>-output.txt`): the model's scratch,
    not something the user asked for."""
    return re.fullmatch(r"[a-z0-9_]+-output\.txt", name) is not None


def save_name(dest_dir: Path, name: str, size: int | None) -> tuple[Path, bool]:
    """Where `name` goes in dest_dir: the existing copy if it is the same size,
    otherwise the first free `name (n).ext`. Returns (path, already_there)."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip() or "file"
    path = dest_dir / safe
    stem, suffix = path.stem, path.suffix
    n = 2
    while path.exists():
        if size is not None and path.stat().st_size == size:
            return path, True
        path = dest_dir / f"{stem} ({n}){suffix}"
        n += 1
    return path, False


# ── Following a turn ─────────────────────────────────────────────────────────
class TurnResult:
    def __init__(self, turn_id: str) -> None:
        self.turn_id = turn_id
        self.status = "running"
        self.text = ""
        self.error: dict | None = None
        self.usage: dict = {}
        self.asset_ids: list[str] = []
        self.files: list[Path] = []
        self.documents: list[dict] = []
        self.started = time.monotonic()
        self.elapsed = 0.0


class Follower:
    """Folds one turn's events into terminal output and answers its prompts."""

    WATCHDOG_S = 15.0

    def __init__(self, cli: "Cli", conversation_id: str, turn_id: str) -> None:
        self.cli = cli
        self.t = cli.term
        self.cid = conversation_id
        self.r = TurnResult(turn_id)
        self.streamed = ""
        self.thinking_open = False
        self.activity = "thinking"
        self.prompted: set[str] = set()
        self.stderr_tail: dict[str, list[str]] = {}
        self.held_ws = ""
        self.cards = Live()
        self.cancel_sent = False
        self.last_event = time.monotonic()

    def run(self) -> TurnResult:
        stream = self.cli.stream
        while self.r.status not in FINAL:
            try:
                e = stream.q.get(timeout=0.1)
            except queue.Empty:
                self._idle()
                continue
            except KeyboardInterrupt:
                if self._interrupt():
                    break
                continue
            try:
                self._event(e)
            except KeyboardInterrupt:
                if self._interrupt():
                    break
        self.t.unspin()
        self.r.elapsed = time.monotonic() - self.r.started
        self._finish_files()
        return self.r

    # -- Ctrl+C: first press stops the turn, a second stops waiting for it
    def _interrupt(self) -> bool:
        if self.cancel_sent:
            self.t.line("[dim]stopped waiting.[/]")
            self.r.status = "cancelled"
            return True
        self.cancel_sent = True
        self.t.line("[yellow]cancelling…[/] [dim](Ctrl+C again to stop waiting)[/]")
        try:
            self.cli.backend.delete(f"/turns/{self.r.turn_id}")
        except (Unreachable, BackendError) as exc:
            self.t.line(f"[red]could not cancel:[/] {escape(str(exc))}")
        return False

    def _idle(self) -> None:
        secs = int(time.monotonic() - self.r.started)
        self.t.spin(f"{self.activity}… {secs}s" + ("  [cancelling]" if self.cancel_sent else ""))
        if time.monotonic() - self.last_event > self.WATCHDOG_S:
            self.last_event = time.monotonic()
            self._reconcile()

    def _reconcile(self) -> None:
        """A state read, for when the stream has gone quiet: what the frontend
        does on `sync.required`. Catches a terminal turn or a pending prompt
        whose events never arrived."""
        try:
            hist = self.cli.backend.get(f"/conversations/{self.cid}/history")
        except (Unreachable, BackendError):
            return
        row = next((r for r in hist.get("turns") or [] if r.get("turn_id") == self.r.turn_id), None)
        if row is None:
            return
        status = row.get("status")
        if status == "awaiting_input" and row.get("permission"):
            # broker.pending_for_turn(): {id, action, detail, options}. A
            # question carries the model's own options; a permission carries
            # the broker's allow/deny vocabulary.
            p = row["permission"]
            ids = {o.get("id") for o in p.get("options") or []}
            is_permission = bool(ids) and ids <= {"allow_once", "allow_turn", "allow_always", "allow_site", "deny"}
            payload = {**p, "job_id": p.get("id")}
            if not is_permission:
                payload["question"] = p.get("action")
            self._event({"kind": "permission.request" if is_permission else "question.asked",
                         "turn_id": self.r.turn_id, "conversation_id": self.cid, "payload": payload})
        elif status in FINAL:
            text = ((row.get("assistant_message") or {}).get("text")) or ""
            if status == "completed":
                self._completed({"assistant_message": {"text": text}})
            elif status == "failed":
                self._failed(row.get("error") or {})
            else:
                self._cancelled({"partial_text": text})
            for a in row.get("assets") or []:
                if a.get("id") not in self.r.asset_ids:
                    self.r.asset_ids.append(a["id"])

    def _event(self, e: dict) -> None:
        kind = e.get("kind")
        if kind == "_fatal":
            self.t.line(f"[red]{escape(self.cli.stream.fatal or 'event stream refused')}[/]")
            self.r.status = "failed"
            self.r.error = {"code": "stream_refused", "message": self.cli.stream.fatal}
            return
        if kind == "_disconnected":
            self.activity = "reconnecting"
            return
        if kind == "sync.required":
            self._reconcile()
            return
        if e.get("conversation_id") != self.cid or e.get("turn_id") != self.r.turn_id:
            return
        self.last_event = time.monotonic()
        p = e.get("payload") or {}
        verbose = self.cli.verbose
        if kind == "token":
            self._close_thinking()
            text = p.get("text") or ""
            if not self.streamed and not self.t.oneshot:
                self.t.line("")              # a blank line between the prompt and the reply
            self.streamed += text
            self._show_text(text)
        elif kind == "thinking":
            if self.cli.show_thinking:
                if not self.thinking_open:
                    self.t.line("[dim italic]thinking ›[/]")
                    self.thinking_open = True
                self.t.unspin()
                self.t.ui.print(f"[dim italic]{escape(p.get('text') or '')}[/]", end="")
                self.t.col0 = (p.get("text") or "").endswith("\n")
            self.activity = "thinking"
        elif kind == "turn.status":
            st = p.get("status")
            self.activity = {"queued": "queued", "awaiting_input": "waiting for you",
                             "streaming": "writing"}.get(st, "thinking")
        elif kind == "turn.waiting":
            self.activity = f"waiting for the model · {p.get('ahead', 0)} ahead"
        elif kind == "turn.checking":
            done = p.get("percent")
            self.activity = "thinking" if done is None else f"checking for private details · {done}%"
        elif kind == "plan.proposed":
            plan = p.get("plan")
            if plan:
                self._close_thinking()
                self.t.line("[bold]plan[/]")
                for ln in str(plan).strip().splitlines():
                    self.t.line(f"  [dim]{escape(ln)}[/]")
        elif kind == "tool.call":
            self._close_thinking()
            name = p.get("name") or "tool"
            self.activity = f"running {name}"
            summary = arg_summary(p.get("arguments"))
            self.t.line(f"[cyan]•[/] [bold]{escape(name)}[/]" + (f"  [dim]{escape(summary)}[/]" if summary else ""))
            if verbose and p.get("arguments"):
                args = json.dumps(p["arguments"], indent=2, ensure_ascii=False)
                for ln in args.splitlines()[:40]:
                    self.t.line(f"    [dim]{escape(ln)}[/]")
        elif kind == "tool.result":
            status = p.get("status") or "done"
            summary = one_line(p.get("summary"), max(20, shutil.get_terminal_size((100, 20)).columns - 8))
            ok = status not in ("error", "failed", "denied", "blocked")
            mark = "[green]✓[/]" if ok else "[dim]–[/]" if p.get("code") == "ask_first" else "[red]✗[/]"
            if summary or not ok:
                self.t.line(f"  {mark} [dim]{escape(summary or status)}[/]")
            if verbose:
                for link in p.get("links") or []:
                    self.t.line(f"    [dim]{escape(str(link))}[/]")
            self.activity = "thinking"
        elif kind == "permission.request":
            self._permission(p)
        elif kind == "permission.resolved":
            self.activity = "thinking"
        elif kind == "question.asked":
            self._question(p)
        elif kind == "sandbox.created":
            self._close_thinking()
            runtime = p.get("runtime") or "code"
            self.activity = f"running {runtime}"
            if verbose:
                self.t.line(f"  [dim]sandbox · {escape(runtime)} · {escape(one_line(p.get('summary'), 60))}[/]")
        elif kind in ("sandbox.stdout", "sandbox.stderr"):
            line = str(p.get("line", "")).rstrip()
            if kind.endswith("stderr") and line:
                tail = self.stderr_tail.setdefault(p.get("execution_id") or "", [])
                tail.append(line)
                del tail[:-4]
            if verbose:
                style = "dim red" if kind.endswith("stderr") else "dim"
                self.t.line(f"    [{style}]{escape(line)}[/]")
        elif kind == "sandbox.snapshot":
            for a in p.get("artifacts") or []:
                if a.get("asset_id") and a["asset_id"] not in self.r.asset_ids:
                    self.r.asset_ids.append(a["asset_id"])
        elif kind == "sandbox.failed":
            # The run's own last words say why; "nonzero_exit" alone did not.
            tail = self.stderr_tail.get(p.get("execution_id") or "") or []
            if tail and not verbose:
                width = max(20, shutil.get_terminal_size((100, 20)).columns - 8)
                for ln in tail[-3:]:
                    self.t.line(f"    [dim red]{escape(one_line(ln, width))}[/]")
            elif not tail:
                why = p.get("error") or p.get("reason")
                self.t.line("  [red]✗[/] [dim]sandbox run failed" + (f" · {escape(one_line(why, 60))}" if why else "") + "[/]")
        elif kind == "asset.ready":
            if p.get("asset_id") and p["asset_id"] not in self.r.asset_ids:
                self.r.asset_ids.append(p["asset_id"])
        elif kind in ("workspace.created", "workspace.updated"):
            wid = p.get("workspace_id")
            known = next((d for d in self.r.documents if d["id"] == wid), None)
            if known is None:
                self.r.documents.append({"id": wid, "title": p.get("title") or wid,
                                         "version": p.get("version") or 1})
            else:
                known["version"] = p.get("version") or known["version"]
        elif kind == "computer.session.started":
            self._close_thinking()
            self.t.line(f"[magenta]•[/] [bold]controlling[/] [dim]{escape(p.get('label') or p.get('process') or 'a window')}[/]")
        elif kind == "computer.action":
            self.activity = one_line(p.get("description") or "using the computer", 50)
            if verbose and p.get("status") != "running":
                self.t.line(f"    [dim]{escape(one_line(p.get('description'), 80))} · {escape(str(p.get('status')))}[/]")
        elif kind == "computer.session.ended":
            self.t.line(f"  [dim]released the window ({escape(str(p.get('reason') or 'finished'))})[/]")
        elif kind in ("turn.notice", "drift.notice"):
            msg = p.get("message")
            if msg:
                self.t.line(f"[yellow]![/] [yellow]{escape(one_line(msg, 200))}[/]")
        elif kind == "privacy.scrub":
            if verbose and p.get("mapping"):
                self.t.line(f"  [dim]privacy: {len(p['mapping'])} detail(s) masked before leaving the machine[/]")
        elif kind == "turn.completed":
            self._completed(p)
        elif kind == "turn.failed":
            self._failed(p)
        elif kind == "turn.cancelled":
            self._cancelled(p)

    def _show_text(self, text: str) -> None:
        """Stream reply text, minus the whitespace a tool step leaves behind.

        A step whose tool block the runtime strips still streams the newlines
        around it: a reply opened with six blank lines, measured. Whitespace
        is held until real text follows it, dropped at the start of the reply
        or after a status line, and capped at one blank line elsewhere.
        """
        held = self.held_ws + self.cards.feed(text)
        if self.cards.making:
            self.activity = "making a card"
        if not held.strip():
            self.held_ws = held
            return
        body = held.rstrip()
        self.held_ws = held[len(body):]
        core = body.lstrip()
        lead = body[: len(body) - len(core)]
        if self.t.after_line:
            lead = ""
        elif lead.count("\n") > 2:
            lead = "\n\n"
        self.t.text(lead + core)

    def _close_thinking(self) -> None:
        if self.thinking_open:
            self.t.newline()
            self.thinking_open = False

    def _completed(self, p: dict) -> None:
        self._close_thinking()
        final = ((p.get("assistant_message") or {}).get("text")) or ""
        if self.streamed and final.startswith(self.streamed):
            self._show_text(final[len(self.streamed):])     # with what is held back: a blank line, half a card
            self.streamed = final
        self._show_held()
        if final and not self.streamed:
            if not self.t.oneshot:
                self.t.line("")
            self.t.text(in_words(final))
        elif final and final != self.streamed:
            if final.strip() not in self.streamed:
                # The runtime's final text is the record (crs.ts trusts it over
                # the stream). When the stream never contained it, show it.
                self.t.newline()
                self.t.line("")
                self.t.text(in_words(final))
        self.t.end_text()
        self.t.newline()
        self.r.text = final or self.streamed
        self.r.usage = p.get("usage") or {}
        self.r.status = "completed"

    def _show_held(self) -> None:
        if rest := self.cards.end():
            self._show_text(rest)

    def _failed(self, p: dict) -> None:
        self._close_thinking()
        self._show_held()
        self.t.newline()
        self.r.error = {"code": p.get("code"), "message": p.get("message"),
                        "retryable": bool(p.get("retryable"))}
        self.r.text = self.streamed
        hint = "  [dim](/retry to try again)[/]" if p.get("retryable") and not self.t.oneshot else ""
        self.t.line(f"[red]✗ {escape(str(p.get('message') or p.get('code') or 'the turn failed'))}[/]{hint}")
        self.r.status = "failed"

    def _cancelled(self, p: dict) -> None:
        self._close_thinking()
        self._show_held()
        self.t.newline()
        self.r.text = p.get("partial_text") or self.streamed
        self.t.line("[yellow]cancelled[/]")
        self.r.status = "cancelled"

    # -- prompts
    def _permission(self, p: dict) -> None:
        job = p.get("job_id")
        if p.get("auto"):
            if self.cli.verbose:
                self.t.line(f"  [dim]allowed without asking · {escape(one_line(p.get('action'), 80))}[/]")
            return
        if not job or job in self.prompted:
            return
        self.prompted.add(job)
        self._close_thinking()
        self.t.unspin()
        self.t.newline()
        ui = self.t.ui
        self.t.line(f"[bold yellow]?[/] [bold]Primnox wants to:[/] {escape(p.get('action') or 'do something')}")
        detail = (p.get("detail") or "").strip()
        if detail:
            for ln in detail.splitlines()[:12]:
                self.t.line(f"  [dim]{escape(ln)}[/]")
        code = p.get("code")
        if code:
            lines = code.splitlines()
            shown = "\n".join(lines[:40])
            lang = "python" if ("def " in code or "import " in code or "print(" in code) else "text"
            ui.print(Syntax(clean(shown), lang, theme="ansi_dark", line_numbers=False, word_wrap=True,
                            background_color="default", padding=(0, 2)))
            if len(lines) > 40:
                self.t.line(f"  [dim]… {len(lines) - 40} more lines[/]")
        ids = [o.get("id") for o in p.get("options") or []]
        keys = {"y": "allow_once", "n": "deny"}
        menu = "[bold green]y[/] allow once"
        if "allow_turn" in ids:
            keys["a"] = "allow_turn"
            menu += "   [bold cyan]a[/] always (this turn)"
        elif "allow_site" in ids:
            keys["a"] = "allow_site"
            menu += "   [bold cyan]a[/] always on this site (this session)"
        menu += "   [bold red]n[/] deny"

        if not self.t.tty_in:
            choice = "allow_once" if self.cli.assume_yes else "deny"
            why = "--yes" if self.cli.assume_yes else "no terminal to ask (pass --yes to allow)"
            self.t.line(f"  [dim]→ {choice} · {why}[/]")
        elif self.cli.assume_yes:
            choice = "allow_once"
            self.t.line("  [dim]→ allow_once · --yes[/]")
        else:
            key = self.t.ask_key(f"  {menu}", "".join(keys))
            if key == "\x03":
                choice = "deny"
                self.t.line("  [dim]→ denied[/]")
                self._answer(job, choice)
                self._interrupt()
                return
            choice = keys[key]
            label = {"allow_once": "allowed once", "allow_turn": "allowed for this turn", "allow_site": "allowed on this site",
                     "deny": "denied"}[choice]
            self.t.line(f"  [dim]→ {label}[/]")
        self._answer(job, choice)

    def _question(self, p: dict) -> None:
        job = p.get("job_id")
        if not job or job in self.prompted:
            return
        self.prompted.add(job)
        self._close_thinking()
        self.t.unspin()
        self.t.newline()
        opts = [o for o in p.get("options") or [] if isinstance(o, dict) and o.get("id")]
        self.t.line(f"[bold yellow]?[/] [bold]{escape(p.get('question') or 'Primnox has a question')}[/]")
        for i, o in enumerate(opts, 1):
            desc = o.get("description")
            self.t.line(f"  [bold]{i}.[/] {escape(str(o.get('label') or o['id']))}"
                        + (f"  [dim]{escape(one_line(desc, 70))}[/]" if desc else ""))
        self.t.line("  [dim]s. skip — don't pick[/]")
        if not self.t.tty_in:
            self.t.line("  [dim]→ skipped · no terminal to ask[/]")
            self._answer(job, "none")
            return
        while True:
            got = self.t.ask_line("  [dim]number[/]")
            if got is None:
                self._answer(job, "none")
                self._interrupt()
                return
            got = got.strip().lower()
            if got in ("s", "skip", ""):
                self.t.line("  [dim]→ skipped[/]")
                self._answer(job, "none")
                return
            if got.isdigit() and 1 <= int(got) <= len(opts):
                o = opts[int(got) - 1]
                self.t.line(f"  [dim]→ {escape(str(o.get('label') or o['id']))}[/]")
                self._answer(job, o["id"])
                return
            self.t.line(f"  [dim]pick 1–{len(opts)}, or s to skip[/]")

    def _answer(self, job: str, choice: str) -> None:
        try:
            self.cli.backend.post(f"/permissions/{job}", {"choice": choice})
        except (Unreachable, BackendError) as exc:
            self.t.line(f"[red]could not send the answer:[/] {escape(str(exc))}")
        self.activity = "thinking"
        self.last_event = time.monotonic()

    # -- files the turn produced, saved under their real names
    def _finish_files(self, from_history: bool = True) -> None:
        if from_history and self.r.status in FINAL:
            # `turn_assets` is the durable record; an asset.ready that raced
            # the end of the stream is still listed there.
            try:
                rows = self.cli.backend.get(f"/conversations/{self.cid}/history").get("turns") or []
                row = next((r for r in rows if r.get("turn_id") == self.r.turn_id), None)
                for a in (row or {}).get("assets") or []:
                    if a.get("id") and a["id"] not in self.r.asset_ids:
                        self.r.asset_ids.append(a["id"])
            except (Unreachable, BackendError):
                pass
        if not self.r.asset_ids and not self.r.documents:
            return
        dest = self.cli.save_dir
        saved: list[tuple[Path, str]] = []
        for aid in self.r.asset_ids:
            try:
                meta = self.cli.backend.get(f"/assets/{aid}")
            except (Unreachable, BackendError):
                continue
            name = meta.get("original_name") or meta.get("name") or aid
            if meta.get("source") == "tool_output" and is_scratch(name):
                continue
            try:
                dest.mkdir(parents=True, exist_ok=True)
                path, there = save_name(dest, name, meta.get("size") or meta.get("bytes"))
                if not there:
                    self.cli.backend.download(aid, path)
            except (OSError, Unreachable, BackendError) as exc:
                self.t.line(f"[red]could not save {escape(name)}:[/] {escape(str(exc))}")
                continue
            self.r.files.append(path)
            saved.append((path, meta.get("kind") or ""))
        if saved:
            self.t.line("")
            self.t.line("[bold]files[/]")
            for path, _kind in saved:
                self.t.line(f"  [link=file:///{path.as_posix()}]{escape(str(path))}[/link]")
        if self.r.documents:
            self.t.line("[bold]documents[/] [dim](open in Primnox)[/]")
            for d in self.r.documents:
                self.t.line(f"  {escape(str(d['title']))} [dim]v{d['version']} · {escape(str(d['id']))}[/]")


# ── The client ───────────────────────────────────────────────────────────────
HELP = """\
[bold]Chat[/]
  /new [incognito]        start a fresh conversation
  /session [ref]          switch conversation (no ref: pick from a list)  · /sessions
  /history [n]            reprint the last n turns (default 6)
  /retry · /focus         ask the last message again · again, held to the question
  /btw <question>         a side question in a throwaway incognito chat
  /rename <title>         rename this conversation
  /abort · /stop          cancel the running turn
[bold]Model and display[/]
  /model [name|default]   model for this session's turns (no name: list)  · /models
  /think on|off           show the model's thinking as it streams
  /verbose on|off         tool arguments, sandbox output and auto-approvals
  /usage off|tokens|full|cost   footer detail · cost prints totals
[bold]Primnox[/]
  /status                 backend, model, sandbox and this chat's usage
  /permission [all|safe|off]  approval preset (global: the app uses it too)
  /goal                   what this chat is pursuing and has settled
  /memory [query]         what Primnox remembers about you
  /files                  every file this chat produced
  /search <query>         chats and documents by what they say
  /export [md|json] [path]  save this chat to a file
  /tools · /trace         tools · the last turn's replay trace (when tracing is on)
  /doctor                 check the backend and the model services it needs
  /clear · /help · /exit
[bold]Input[/]
  !command                run a shell command here (asks once per session)
  @path                   attach a file: @report.pdf or @"C:\\with space\\a.xlsx"
  line ending in \\        continue on the next line · \"\"\" starts/ends a block
  Ctrl+C                  cancel a running turn · clear the line · twice to exit
"""


class Cli:
    def __init__(self, args: argparse.Namespace, term: Term) -> None:
        self.args = args
        self.term = term
        self.backend = Backend(args.url)
        self.stream: EventStream | None = None
        self.cid: str | None = None
        self.title = ""
        self.incognito = False
        self.model_override: str | None = args.model
        self.show_thinking = bool(args.thinking)
        self.verbose = bool(args.verbose)
        self.usage_mode = "tokens"
        self.assume_yes = bool(args.yes)
        self.save_dir = Path(args.save_dir or os.getenv("PRIMNOX_SAVE_DIR")
                             or (Path.home() / "Downloads" / "Primnox")).expanduser()
        self.shell_allowed: bool | None = None
        self.last_turn: str | None = None
        self.health: dict = {}
        self.model_label = ""
        self.session_usage = {"input": 0, "output": 0, "cost": 0.0}

    # -- connection
    def connect(self) -> None:
        self.health = self.backend.get("/health")
        self.model_label = self._active_model_label()
        self.stream = EventStream(self.backend, int(self.health.get("head") or 0))
        self.stream.start()

    def _active_model_label(self) -> str:
        m = self.health.get("model") or {}
        try:
            active = self.backend.get("/models").get("active")
        except (Unreachable, BackendError):
            active = None
        inner = m.get("model") or ""
        name = active or m.get("provider") or "model"
        return f"{name} · {inner}" if inner and inner not in name else name

    def close(self) -> None:
        if self.incognito and self.cid:
            try:
                self.backend.delete(f"/conversations/{self.cid}")
            except (Unreachable, BackendError):
                pass
        if self.stream:
            self.stream.close()

    # -- conversations
    def list_conversations(self) -> list[dict]:
        # Code sessions too: the desktop app lists them in its Code tab, and
        # here a conversation is a conversation.
        return self.backend.get("/conversations", include_code="true").get("conversations") or []

    def resolve(self, ref: str) -> dict:
        convs = self.list_conversations()
        ref_l = ref.lower().removeprefix("conv_")
        exact = [c for c in convs if c["id"].lower().removeprefix("conv_") == ref_l]
        if exact:
            return exact[0]
        if ref.isdigit() and 1 <= int(ref) <= len(convs):
            return convs[int(ref) - 1]
        hits = [c for c in convs if c["id"].lower().removeprefix("conv_").startswith(ref_l)]
        if not hits:
            hits = [c for c in convs if ref.lower() in (c.get("title") or "").lower()]
        if len(hits) == 1:
            return hits[0]
        if not hits:
            raise LookupError(f"no conversation matches {ref!r} (primnox --list shows them)")
        names = ", ".join(f"{short_id(c['id'])} {c.get('title')!r}" for c in hits[:6])
        raise LookupError(f"{ref!r} matches {len(hits)} conversations: {names} — use more of the id")

    def open(self, conv: dict) -> None:
        if self.incognito and self.cid and self.cid != conv["id"]:
            try:
                self.backend.delete(f"/conversations/{self.cid}")
            except (Unreachable, BackendError):
                pass
        self.cid = conv["id"]
        self.title = conv.get("title") or ""
        self.incognito = bool(conv.get("incognito"))
        self.last_turn = None
        if self.stream:
            self.stream.subscribe([self.cid])

    def new(self, incognito: bool = False) -> None:
        conv = self.backend.post("/conversations", {"title": "Incognito" if incognito else "New Chat",
                                                    "incognito": incognito})
        self.open({**conv, "incognito": incognito})
        if incognito:
            self.term.line(COUNTED)

    def ensure_conversation(self) -> None:
        if self.cid is None:
            self.new(self.args.incognito)

    # -- one turn
    def send(self, text: str) -> TurnResult | None:
        text, assets = self._attachments(text)
        if text is None:
            return None
        self.ensure_conversation()
        assert self.stream is not None
        self.stream.wait_synced(3.0)
        body: dict = {"text": text}
        if assets:
            body["asset_ids"] = assets
        if self.model_override:
            body["model_profile"] = self.model_override
        try:
            turn = self.backend.post(f"/conversations/{self.cid}/turns", body)
        except BackendError as exc:
            self.term.line(f"[red]✗ {escape(exc.detail)}[/]")
            return None
        return self.follow(turn["turn_id"])

    def follow(self, turn_id: str) -> TurnResult:
        assert self.cid is not None
        self.last_turn = turn_id
        result = Follower(self, self.cid, turn_id).run()
        self.session_usage["input"] += int(result.usage.get("input_tokens") or 0)
        self.session_usage["output"] += int(result.usage.get("output_tokens") or 0)
        self.session_usage["cost"] += float(result.usage.get("cost_usd") or 0.0)
        if self.title in ("", "New Chat"):
            try:
                conv = next((c for c in self.list_conversations() if c["id"] == self.cid), None)
                if conv:
                    self.title = conv.get("title") or self.title
            except (Unreachable, BackendError):
                pass
        return result

    def _attachments(self, text: str) -> tuple[str | None, list[str]]:
        """`@path` tokens that name a real file are uploaded and attached. An
        `@` that is not a file (an email address, a handle) stays in the text."""
        ids: list[str] = []
        pattern = re.compile(r'(?<!\S)@(?:"([^"]+)"|(\S+))')

        def take(m: re.Match) -> str:
            raw = m.group(1) or m.group(2)
            path = Path(raw.rstrip(".,;:!?)")).expanduser()
            if not path.is_file():
                return m.group(0)
            if self.args.incognito or self.incognito:
                raise ValueError("attachments aren't available in an incognito chat")
            asset = self.backend.upload(path)
            ids.append(asset["id"])
            self.term.line(f"[cyan]•[/] [bold]attached[/] [dim]{escape(path.name)}[/]")
            return path.name

        try:
            cleaned = pattern.sub(take, text)
        except ValueError as exc:
            self.term.line(f"[red]✗ {escape(str(exc))}[/]")
            return None, []
        except (BackendError, OSError) as exc:
            self.term.line(f"[red]✗ could not attach: {escape(str(exc))}[/]")
            return None, []
        return cleaned, ids

    # -- header / footer (OpenClaw: header names the connection and session,
    #    the footer carries model, session, tokens and toggles)
    def header(self) -> None:
        t = self.term
        session = (f"{escape(self.title or 'chat')} [dim]{short_id(self.cid)}[/]" if self.cid
                   else ("incognito chat" if self.args.incognito else "new chat"))
        sandbox = self.health.get("sandbox") or ("warming" if self.health.get("sandbox_warming") else "none")
        t.line(f"[bold #4c8dff]primnox[/] [dim]{VERSION}[/]  [dim]·[/]  {escape(self.backend.url)}  "
               f"[dim]·[/]  {escape(self.model_label)}  [dim]·[/]  {session}")
        t.line(f"[dim]sandbox {escape(str(sandbox))} · approvals {escape(self._approvals())} · "
               f"/help for commands · !cmd runs a shell command · Ctrl+C twice to exit[/]")

    def footer(self, r: TurnResult) -> None:
        if self.usage_mode == "off":
            return
        bits = [f"{escape(one_line(self.title or 'chat', 32))} {short_id(self.cid or '')}"]
        bits.append(escape(self.model_override or self.model_label))
        # Some routes (the Claude Code bridge) report no token counts; "↑0 ↓0" would claim a free reply.
        if (r.usage.get("input_tokens") or r.usage.get("output_tokens")) and self.usage_mode in ("tokens", "full", "cost"):
            bits.append(f"↑{compact_num(r.usage.get('input_tokens'))} ↓{compact_num(r.usage.get('output_tokens'))}")
        if self.usage_mode in ("full", "cost"):
            bits.append(f"session ↑{compact_num(self.session_usage['input'])} ↓{compact_num(self.session_usage['output'])}")
            if self.session_usage["cost"]:
                bits.append(f"${self.session_usage['cost']:.4f}")
            if r.usage.get("tool_calls"):
                bits.append(f"{r.usage['tool_calls']} tool calls")
        toggles = [n for n, on in (("think", self.show_thinking), ("verbose", self.verbose),
                                   ("incognito", self.incognito)) if on]
        if toggles:
            bits.append(" ".join(toggles))
        bits.append(f"{r.elapsed:.0f}s")
        self.term.line("[dim]─ " + " · ".join(bits) + "[/]")

    def _approvals(self) -> str:
        try:
            return str(self.backend.get("/settings").get("effective", {}).get("sandbox.auto_approve", "?"))
        except (Unreachable, BackendError):
            return "?"

    # -- history
    def print_history(self, limit: int) -> None:
        if not self.cid:
            self.term.line("[dim]nothing here yet[/]")
            return
        rows = self.backend.get(f"/conversations/{self.cid}/history").get("turns") or []
        if not rows:
            self.term.line("[dim]no messages yet[/]")
            return
        if len(rows) > limit:
            self.term.line(f"[dim]… {len(rows) - limit} earlier turn(s) · /history {len(rows)} shows all[/]")
        for row in rows[-limit:]:
            user = ((row.get("user_message") or {}).get("text")) or ""
            reply = ((row.get("assistant_message") or {}).get("text")) or ""
            self.term.line(f"[bold #4c8dff]›[/] [bold]{escape(user)}[/]")
            if reply:
                self.term.line("")
                self.term.text(in_words(reply).rstrip() + "\n")
            if row.get("status") == "failed" and row.get("error"):
                self.term.line(f"[red]✗ {escape(str(row['error'].get('message') or 'failed'))}[/]")
            elif row.get("status") not in FINAL:
                self.term.line(f"[dim]({escape(str(row.get('status')))})[/]")
            for a in row.get("assets") or []:
                if not is_scratch(str(a.get("name") or "")):
                    self.term.line(f"  [dim]file · {escape(str(a.get('name')))}[/]")
            self.term.line("")

    def active_turn(self) -> dict | None:
        if not self.cid:
            return None
        rows = self.backend.get(f"/conversations/{self.cid}/history").get("turns") or []
        for row in reversed(rows):
            if row.get("status") not in FINAL:
                return row
            break
        return None


# ── Slash commands ───────────────────────────────────────────────────────────
class Commands:
    def __init__(self, cli: Cli) -> None:
        self.cli = cli
        self.t = cli.term

    def run(self, line: str) -> bool:
        """Returns False when the REPL should exit."""
        name, _, rest = line[1:].partition(" ")
        name = name.lower()
        rest = rest.strip()
        handler = getattr(self, "c_" + name.replace("-", "_"), None) or self.ALIASES.get(name)
        if handler is None:
            self.t.line(f"[red]unknown command /{escape(name)}[/] [dim]· /help lists them[/]")
            return True
        if isinstance(handler, str):
            handler = getattr(self, handler)
        try:
            return handler(rest) is not False
        except (BackendError, LookupError) as exc:
            self.t.line(f"[red]✗ {escape(str(getattr(exc, 'detail', exc)))}[/]")
        return True

    ALIASES = {"quit": "c_exit", "q": "c_exit", "sessions": "c_session", "models": "c_model",
               "approvals": "c_permission", "elevated": "c_permission", "side": "c_btw",
               "stop": "c_abort", "h": "c_help", "?": "c_help", "doc": "c_doctor"}

    def c_help(self, _rest: str) -> None:
        self.t.ui.print(HELP)

    def c_exit(self, _rest: str) -> bool:
        return False

    def c_clear(self, _rest: str) -> None:
        self.t.ui.clear()
        self.cli.header()

    def c_new(self, rest: str) -> None:
        self.cli.new(incognito=rest.lower().startswith("incog"))
        label = "incognito chat — nothing is saved" if self.cli.incognito else "new chat"
        self.t.line(f"[dim]{label} · {short_id(self.cli.cid or '')}[/]")

    def c_session(self, rest: str) -> None:
        if not rest:
            convs = self.cli.list_conversations()[:15]
            if not convs:
                self.t.line("[dim]no conversations yet[/]")
                return
            print_conversations(self.t.ui, convs, current=self.cli.cid)
            pick = self.t.ask_line("[dim]number or id to open · Enter to stay[/]")
            if not pick or not pick.strip():
                return
            rest = pick.strip()
        conv = self.cli.resolve(rest)
        self.cli.open(conv)
        self.t.line(f"[dim]opened[/] {escape(conv.get('title') or '')} [dim]{short_id(conv['id'])}[/]")
        self.cli.print_history(self.cli.args.history_limit)

    def c_history(self, rest: str) -> None:
        self.cli.print_history(int(rest) if rest.isdigit() else 6)

    def c_model(self, rest: str) -> None:
        data = self.cli.backend.get("/models")
        names = [p["name"] for p in data.get("profiles") or []]
        if not rest:
            current = self.cli.model_override or data.get("active")
            for i, p in enumerate(data.get("profiles") or [], 1):
                mark = "[bold #4c8dff]●[/]" if p["name"] == current else " "
                state = "" if p.get("has_key") or p.get("kind") != "cloud" else " [dim](no key)[/]"
                self.t.line(f" {mark} [bold]{i:>2}.[/] {escape(p['name'])} [dim]{escape(str(p.get('model') or ''))}[/]{state}")
            pick = self.t.ask_line("[dim]number or name for this session · Enter to keep[/]")
            if not pick or not pick.strip():
                return
            rest = pick.strip()
        if rest.lower() in ("default", "reset", "clear"):
            self.cli.model_override = None
            self.t.line(f"[dim]model: the app's active model ({escape(data.get('active') or '?')})[/]")
            return
        if rest.isdigit() and 1 <= int(rest) <= len(names):
            rest = names[int(rest) - 1]
        match = next((n for n in names if n.lower() == rest.lower()), None) or \
            next((n for n in names if n.lower().startswith(rest.lower())), None)
        if match is None:
            self.t.line(f"[red]no model profile named {escape(rest)}[/] [dim]· /model lists them[/]")
            return
        self.cli.model_override = match
        self.t.line(f"[dim]model for this session: {escape(match)} · /model default to go back[/]")

    def c_think(self, rest: str) -> None:
        self.cli.show_thinking = _toggle(rest, self.cli.show_thinking)
        self.t.line(f"[dim]thinking {'shown' if self.cli.show_thinking else 'hidden'}[/]")

    def c_verbose(self, rest: str) -> None:
        self.cli.verbose = _toggle(rest, self.cli.verbose)
        self.t.line(f"[dim]verbose {'on' if self.cli.verbose else 'off'}[/]")

    def c_usage(self, rest: str) -> None:
        mode = rest.lower() or "cost"
        if mode in ("off", "tokens", "full"):
            self.cli.usage_mode = mode
            self.t.line(f"[dim]footer usage: {mode}[/]")
            return
        if mode == "cost":
            self.cli.usage_mode = "full"
            print_usage(self.t.ui, self.cli.backend, conversation_id=self.cli.cid)
            return
        self.t.line("[dim]/usage off|tokens|full|cost[/]")

    def c_status(self, _rest: str) -> None:
        print_status(self.t.ui, self.cli.backend, conversation_id=self.cli.cid,
                     override=self.cli.model_override)

    def c_permission(self, rest: str) -> None:
        settings = self.cli.backend.get("/settings")
        allowed = (settings.get("allowed") or {}).get("sandbox.auto_approve") or ["all", "safe", "off"]
        current = (settings.get("effective") or {}).get("sandbox.auto_approve")
        aliases = {"full": "all", "on": "safe", "ask": "off"}
        if not rest:
            self.t.line(f"approvals: [bold]{escape(str(current))}[/]")
            self.t.line("  [dim]all[/]   nothing prompts; every grant is still recorded")
            self.t.line("  [dim]safe[/]  sandboxed, offline, workspace-only work runs; shell and the rest ask")
            self.t.line("  [dim]off[/]   everything asks")
            self.t.line("[dim]/permission all|safe|off — global: the desktop app uses the same setting[/]")
            return
        value = aliases.get(rest.lower(), rest.lower())
        if value not in allowed:
            self.t.line(f"[red]approvals can be {', '.join(allowed)}[/]")
            return
        self.cli.backend.patch("/settings", {"settings": {"sandbox.auto_approve": value}})
        self.t.line(f"[dim]approvals: {escape(value)} (applies to Primnox everywhere, from the next message)[/]")

    def c_goal(self, _rest: str) -> None:
        if not self.cli.cid:
            self.t.line("[dim]no conversation yet[/]")
            return
        est = self.cli.backend.get(f"/conversations/{self.cli.cid}/established")
        goal = est.get("goal")
        self.t.line(f"[bold]goal[/] {escape(str(goal)) if goal else '[dim]none yet — it is read from what you ask for[/]'}")
        facts = est.get("facts") or []
        if facts:
            self.t.line("[bold]settled so far[/]")
            for f in facts[:20]:
                self.t.line(f"  • {escape(one_line(f.get('text'), 110))}")

    def c_memory(self, rest: str) -> None:
        data = self.cli.backend.get("/memories", q=rest or None)
        rows = data.get("memories") or []
        if not rows:
            self.t.line("[dim]nothing remembered" + (" matches that" if rest else " yet") + "[/]")
            return
        for m in rows[:30]:
            tag = m.get("category") or m.get("kind") or ""
            old = " [dim](retired)[/]" if m.get("superseded_by") else ""
            self.t.line(f"  • {escape(one_line(m.get('text'), 110))} [dim]{escape(tag)}[/]{old}")
        if len(rows) > 30:
            self.t.line(f"[dim]… {len(rows) - 30} more[/]")

    def c_files(self, _rest: str) -> None:
        if not self.cli.cid:
            self.t.line("[dim]no conversation yet[/]")
            return
        rows = self.cli.backend.get(f"/conversations/{self.cli.cid}/history").get("turns") or []
        assets = [a for r in rows for a in r.get("assets") or []]
        if not assets:
            self.t.line("[dim]this chat hasn't produced any files[/]")
            return
        f = Follower(self.cli, self.cli.cid, "files")
        f.r.asset_ids = [a["id"] for a in assets]
        f._finish_files(from_history=False)

    def c_search(self, rest: str) -> None:
        if not rest:
            self.t.line("[dim]/search <words>[/]")
            return
        data = self.cli.backend.get("/search", q=rest)
        convs = data.get("conversations") or []
        docs = data.get("documents") or []
        if convs:
            self.t.line("[bold]chats[/]")
            for c in convs[:10]:
                snippet = c.get("snippet") or ""
                self.t.line(f"  [dim]{short_id(c['id'])}[/] {escape(c.get('title') or '')}"
                            + (f"  [dim]{escape(one_line(snippet, 70))}[/]" if snippet else ""))
        if docs:
            self.t.line("[bold]documents[/]")
            for d in docs[:10]:
                self.t.line(f"  {escape(d.get('title') or '')}  [dim]{escape(one_line(d.get('snippet'), 70))}[/]")
        if not convs and not docs:
            self.t.line("[dim]nothing matches[/]")
        else:
            self.t.line("[dim]/session <id> opens a chat[/]")

    def c_export(self, rest: str) -> None:
        if not self.cli.cid:
            self.t.line("[dim]no conversation yet[/]")
            return
        parts = shlex.split(rest, posix=False) if rest else []
        fmt = "md"
        if parts and parts[0].lower() in ("md", "json", "markdown"):
            fmt = "json" if parts.pop(0).lower() == "json" else "md"
        target = Path(parts[0].strip('"')) if parts else None
        path = export_conversation(self.cli.backend, self.cli.cid, self.cli.title, fmt, target)
        self.t.line(f"[dim]saved[/] {escape(str(path))}")

    def c_rename(self, rest: str) -> None:
        if not self.cli.cid or not rest:
            self.t.line("[dim]/rename <title>[/]")
            return
        self.cli.backend.patch(f"/conversations/{self.cli.cid}", {"title": rest})
        self.cli.title = rest
        self.t.line(f"[dim]renamed to {escape(rest)}[/]")

    def c_retry(self, _rest: str, focused: bool = False) -> None:
        if not self.cli.last_turn:
            row = self._last_row()
            if row is None:
                self.t.line("[dim]nothing to retry[/]")
                return
            self.cli.last_turn = row["turn_id"]
        turn = self.cli.backend.post(f"/turns/{self.cli.last_turn}/{'retry-focused' if focused else 'retry'}")
        r = self.cli.follow(turn["turn_id"])
        self.cli.footer(r)

    def c_focus(self, rest: str) -> None:
        self.c_retry(rest, focused=True)

    def c_abort(self, _rest: str) -> None:
        row = self.cli.active_turn()
        if row is None:
            self.t.line("[dim]nothing is running[/]")
            return
        self.cli.backend.delete(f"/turns/{row['turn_id']}")
        self.t.line("[dim]cancelled the running turn[/]")

    def c_btw(self, rest: str) -> None:
        if not rest:
            self.t.line("[dim]/btw <question> — asked in a throwaway incognito chat; this chat is untouched[/]")
            return
        saved = (self.cli.cid, self.cli.title, self.cli.incognito, self.cli.last_turn)
        conv = self.cli.backend.post("/conversations", {"title": "Incognito", "incognito": True})
        self.cli.open({**conv, "incognito": True})
        self.t.line("[dim]side question · incognito, not added to this chat[/]")
        self.t.line(COUNTED)
        try:
            r = self.cli.send(rest)
            if r:
                self.cli.footer(r)
        finally:
            try:
                self.cli.backend.delete(f"/conversations/{conv['id']}")
            except (Unreachable, BackendError):
                pass
            self.cli.incognito = False
            cid, title, incog, last = saved
            if cid:
                self.cli.open({"id": cid, "title": title, "incognito": incog})
                self.cli.last_turn = last
            else:
                self.cli.cid = None

    def c_tools(self, _rest: str) -> None:
        print_tools(self.t.ui, self.cli.backend)

    def c_trace(self, _rest: str) -> None:
        turn = self.cli.last_turn or ((self._last_row() or {}).get("turn_id"))
        if not turn:
            self.t.line("[dim]no turn yet[/]")
            return
        trace = self.cli.backend.get(f"/turns/{turn}/trace")
        for step in (trace.get("timeline") or [])[:80]:
            self.t.line(f"  [dim]{escape(one_line(json.dumps(step, ensure_ascii=False), 140))}[/]")

    def c_doctor(self, _rest: str) -> None:
        run_doctor(self.t.ui, self.cli.backend)

    def _last_row(self) -> dict | None:
        if not self.cli.cid:
            return None
        rows = self.cli.backend.get(f"/conversations/{self.cli.cid}/history").get("turns") or []
        return rows[-1] if rows else None


def _toggle(rest: str, current: bool) -> bool:
    r = rest.lower()
    if r in ("on", "yes", "1", "true", "show"):
        return True
    if r in ("off", "no", "0", "false", "hide"):
        return False
    return not current


# ── Shared reports (REPL commands and subcommands) ──────────────────────────
def print_conversations(con: Console, convs: list[dict], current: str | None = None) -> None:
    table = Table(box=None, pad_edge=False, show_header=True, header_style="dim")
    table.add_column("#", justify="right", style="dim")
    table.add_column("id", style="dim")
    table.add_column("title")
    table.add_column("turns", justify="right", style="dim")
    table.add_column("updated", style="dim")
    for i, c in enumerate(convs, 1):
        mark = " [bold #4c8dff]●[/]" if c["id"] == current else ""
        pin = " [dim]📌[/]" if c.get("pinned_at") else ""
        table.add_row(str(i), short_id(c["id"]), escape(c.get("title") or "") + pin + mark,
                      str(c.get("turn_count") or 0), ago(c.get("updated_at")))
    con.print(table)


def print_usage(con: Console, backend: Backend, conversation_id: str | None = None,
                session: bool = False) -> None:
    data = backend.get("/usage", conversation_id=conversation_id, session=session or None)
    tot = data.get("totals") or {}
    scope = "this chat" if conversation_id else ("since the backend started" if session else "all time")
    cost = f"${tot.get('cost_usd', 0):.4f}" + ("" if tot.get("cost_known", True) else " (partly unknown)")
    con.print(f"[bold]usage[/] [dim]{scope}[/]  ↑{compact_num(tot.get('input'))} ↓{compact_num(tot.get('output'))} "
              f"tokens · cache read {compact_num(tot.get('cache_read'))} · {tot.get('replies', 0)} replies · "
              f"{tot.get('tool_calls', 0)} tool calls · {cost}")
    models = data.get("models") or []
    if models:
        table = Table(box=None, pad_edge=False, header_style="dim")
        for col in ("model", "in", "out", "replies", "cost"):
            table.add_column(col, justify="left" if col == "model" else "right")
        for m in models[:12]:
            table.add_row(escape(str(m.get("model") or m.get("name") or "?")), compact_num(m.get("input")),
                          compact_num(m.get("output")), str(m.get("replies", 0)),
                          f"${float(m.get('cost_usd') or 0):.4f}")
        con.print(table)


def print_status(con: Console, backend: Backend, conversation_id: str | None = None,
                 override: str | None = None) -> dict:
    h = backend.get("/health")
    m = h.get("model") or {}
    try:
        active = backend.get("/models").get("active")
    except BackendError:
        active = None
    approvals = backend.get("/settings").get("effective", {}).get("sandbox.auto_approve")
    sandbox = h.get("sandbox") or ("warming up" if h.get("sandbox_warming") else "unavailable")
    con.print(f"[bold]backend[/]   {escape(backend.url)} [green]ok[/] [dim]{escape(str(h.get('crs')))} · head {h.get('head')}[/]")
    con.print(f"[bold]model[/]     {escape(str(override or active or m.get('provider')))} "
              f"[dim]{escape(str(m.get('model') or ''))} · {escape(str(m.get('base_url') or ''))}[/]"
              + (" [dim](session override)[/]" if override else ""))
    con.print(f"[bold]sandbox[/]   {escape(str(sandbox))} [dim]· node {'yes' if h.get('node') else 'no'} · "
              f"{len(h.get('tools') or [])} tools[/]")
    con.print(f"[bold]approvals[/] {escape(str(approvals))}")
    print_usage(con, backend, conversation_id=conversation_id)
    return h


def print_tools(con: Console, backend: Backend) -> None:
    tools = backend.get("/tools").get("tools") or []
    table = Table(box=None, pad_edge=False, header_style="dim")
    table.add_column("tool")
    table.add_column("group", style="dim")
    table.add_column("risk", style="dim")
    table.add_column("", style="dim")
    for tl in sorted(tools, key=lambda x: (str(x.get("group")), x["name"])):
        table.add_row(escape(tl["name"]), escape(str(tl.get("group") or "")), escape(str(tl.get("risk") or "")),
                      "" if tl.get("available", True) else "unavailable")
    con.print(table)


def export_conversation(backend: Backend, cid: str, title: str, fmt: str,
                        target: Path | None) -> Path:
    hist = backend.get(f"/conversations/{cid}/history")
    rows = hist.get("turns") or []
    slug = re.sub(r"[^A-Za-z0-9]+", "-", title or "chat").strip("-").lower()[:40] or "chat"
    stamp = time.strftime("%Y%m%d-%H%M")
    path = (target or Path.cwd() / f"primnox-{slug}-{stamp}.{fmt}").expanduser().resolve()
    if path.is_dir():
        path = path / f"primnox-{slug}-{stamp}.{fmt}"
    if fmt == "json":
        path.write_text(json.dumps({"conversation_id": cid, "title": title, "turns": rows},
                                   indent=2, ensure_ascii=False), encoding="utf-8")
        return path
    out = [f"# {title or 'Primnox chat'}", "", f"_{cid} · exported {time.strftime('%Y-%m-%d %H:%M')}_", ""]
    for r in rows:
        user = ((r.get("user_message") or {}).get("text")) or ""
        reply = ((r.get("assistant_message") or {}).get("text")) or ""
        out += ["## You", "", user, ""]
        if reply:
            out += ["## Primnox", "", in_words(reply), ""]
        if r.get("status") == "failed" and r.get("error"):
            out += [f"> failed: {r['error'].get('message')}", ""]
        for a in r.get("assets") or []:
            out.append(f"- file: {a.get('name')}")
        if r.get("assets"):
            out.append("")
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.6):
            return True
    except OSError:
        return False


def run_doctor(con: Console, backend: Backend) -> int:
    """OpenClaw's `doctor`: every link the CLI's replies depend on, each with
    the fix when it is broken."""
    problems = 0

    def ok(label: str, note: str = "") -> None:
        con.print(f"[green]✓[/] {label}" + (f" [dim]{escape(note)}[/]" if note else ""))

    def bad(label: str, fix: str) -> None:
        nonlocal problems
        problems += 1
        con.print(f"[red]✗[/] {label}")
        for ln in fix.splitlines():
            con.print(f"    [dim]{escape(ln)}[/]")

    try:
        h = backend.get("/health")
    except Unreachable:
        bad(f"backend at {backend.url}", "not running.\n" + start_hint())
        return 1
    ok(f"backend at {backend.url}", f"{h.get('crs')} · head {h.get('head')}")

    try:
        with ws_connect(backend.ws_url, origin=CLI_ORIGIN, open_timeout=4, close_timeout=1,
                        subprotocols=local_key.protocols(backend.key)) as ws:
            ws.send(json.dumps({"type": "hello", "last_event_seen": int(h.get("head") or 0),
                                "conversations": [], "want_ambient": False}))
            got = json.loads(ws.recv(timeout=4))
            if got.get("kind") != "sync.complete":
                raise RuntimeError(f"unexpected {got.get('kind')}")
        ok("event stream (/ws)")
    except InvalidStatus:
        bad("event stream (/ws)", "refused: this backend predates the CLI. Restart Primnox to load the update.")
    except Exception as exc:                                    # noqa: BLE001 - report, don't crash
        bad("event stream (/ws)", f"{type(exc).__name__}: {exc}")

    m = h.get("model") or {}
    base = m.get("base_url") or ""
    try:
        active = backend.get("/models").get("active")
    except BackendError:
        active = None
    port = urlparse(base).port if base else None
    host = urlparse(base).hostname if base else None
    from .refused_plans import plan_refused
    if why := plan_refused(base):
        bad(f"model {active or m.get('provider')}", why + "\nSwitch with: primnox models set <name>")
    elif port and host in ("127.0.0.1", "localhost"):
        if _port_open(port):
            ok(f"model {active or m.get('provider')}", f"{m.get('model')} at {base}")
        else:
            svc = SERVICES.get(port, "the model server")
            fix = f"{svc} is not listening on {port}."
            if port == 4119:
                fix += (f"\nStart it from PowerShell:\n  & \"{REPO / 'backend' / 'venv' / 'Scripts' / 'python.exe'}\" "
                        f"\"{REPO / 'backend' / 'cli_bridge.py'}\"")
            elif port == 11434:
                fix += "\nStart Ollama (ollama serve), or pick another model with: primnox models set <name>"
            bad(f"model {active or m.get('provider')}", fix + "\nor switch model: primnox models")
    else:
        ok(f"model {active or m.get('provider')}", f"{m.get('model')} · {base or 'remote'}")

    for p, name in SERVICES.items():
        if p != port:
            con.print(f"[dim]·[/] {name} [dim]({p}) {'listening' if _port_open(p) else 'not running'}[/]")

    if h.get("sandbox_warming"):
        ok("sandbox", "still preparing (first run takes about a minute)")
    elif h.get("sandbox"):
        ok("sandbox", str(h["sandbox"]))
    else:
        bad("sandbox", "no sandbox backend is available, so code and file tools cannot run.")
    if h.get("node"):
        ok("node on PATH", "JavaScript tools and decks can run")
    else:
        bad("node on PATH", "JavaScript tools (decks) need Node.js on PATH.")
    approvals = backend.get("/settings").get("effective", {}).get("sandbox.auto_approve")
    con.print(f"[dim]·[/] approvals [bold]{escape(str(approvals))}[/] [dim](primnox chat → /permission to change)[/]")
    con.print("[green]all good[/]" if not problems else f"[red]{problems} problem(s)[/]")
    return 0 if not problems else 1


# ── Input ────────────────────────────────────────────────────────────────────
def read_message(term: Term) -> str:
    """One message. Raises KeyboardInterrupt / EOFError like input().

    A paste with newlines arrives as several lines in the console buffer;
    reading them all now keeps one paste one message instead of several sends.
    `\\` at the end of a line continues it, and \"\"\" opens a block.
    """
    prompt_mark = "\x1b[1;38;2;76;141;255m›\x1b[0m " if not term.out.no_color else "› "
    sys.stdout.write("\n" + prompt_mark)
    sys.stdout.flush()
    term.col0 = True

    def read() -> str:
        with console_read:
            return input()

    first = read()
    lines = [first]
    if first.strip() == '"""':
        lines = []
        while True:
            sys.stdout.write("\x1b[2m…\x1b[0m " if not term.out.no_color else "… ")
            sys.stdout.flush()
            ln = read()
            if ln.strip() == '"""':
                break
            lines.append(ln)
        return "\n".join(lines)
    while lines[-1].endswith("\\"):
        lines[-1] = lines[-1][:-1]
        sys.stdout.write("\x1b[2m…\x1b[0m " if not term.out.no_color else "… ")
        sys.stdout.flush()
        lines.append(read())
    if msvcrt is not None and term.tty_in:
        time.sleep(0.03)
        while msvcrt.kbhit():
            lines.append(read())
            time.sleep(0.03)
    return "\n".join(lines)


def shell_argv(command: str) -> list[str]:
    if os.name == "nt":
        shell = shutil.which("pwsh") or shutil.which("powershell") or "powershell"
        return [shell, "-NoProfile", "-NonInteractive", "-Command", command]
    return [os.environ.get("SHELL", "/bin/sh"), "-c", command]


def run_shell(cli: Cli, command: str) -> None:
    """OpenClaw's `!` line: a fresh, non-interactive shell in this directory,
    allowed once per session."""
    t = cli.term
    if cli.shell_allowed is None:
        key = t.ask_key("[bold yellow]?[/] run local shell commands from this chat? "
                        "[bold green]y[/] yes for this session  [bold red]n[/] no", "yn")
        cli.shell_allowed = key == "y"
    if not cli.shell_allowed:
        t.line("[dim]shell commands are off for this session[/]")
        return
    env = {**os.environ, "PRIMNOX_SHELL": "cli-local"}
    argv = shell_argv(command)
    t.line(f"[dim]$ {escape(command)}[/]")
    try:
        code = subprocess.run(argv, env=env, cwd=os.getcwd()).returncode
    except KeyboardInterrupt:
        t.line("[dim]interrupted[/]")
        return
    except OSError as exc:
        t.line(f"[red]✗ {escape(str(exc))}[/]")
        return
    t.col0 = True
    if code:
        t.line(f"[dim]exit {code}[/]")


def repl(cli: Cli) -> int:
    t = cli.term
    cmds = Commands(cli)
    cli.header()
    if cli.cid:
        cli.print_history(cli.args.history_limit)
        row = cli.active_turn()
        if row:
            t.line("[dim]the last turn is still running — following it[/]")
            cli.footer(cli.follow(row["turn_id"]))
    if cli.args.message:
        r = cli.send(cli.args.message)
        if r:
            cli.footer(r)
    armed_exit = 0.0
    while True:
        try:
            line = read_message(t)
        except KeyboardInterrupt:
            if time.monotonic() - armed_exit < 2.0:
                sys.stdout.write("\n")
                return EXIT_OK
            armed_exit = time.monotonic()
            sys.stdout.write("\n")
            t.line("[dim]cleared · Ctrl+C again to exit[/]")
            continue
        except EOFError:
            sys.stdout.write("\n")
            return EXIT_OK
        armed_exit = 0.0
        stripped = line.strip()
        if not stripped:
            continue
        if "\n" not in line and stripped.startswith("/") and len(stripped) > 1:
            if not cmds.run(stripped):
                return EXIT_OK
            continue
        if line.startswith("!") and len(stripped) > 1:
            run_shell(cli, stripped[1:].strip())
            continue
        r = cli.send(line)
        if r:
            cli.footer(r)


def oneshot(cli: Cli, text: str) -> int:
    r = cli.send(text)
    if cli.args.json:
        payload = {"ok": bool(r and r.status == "completed"), "conversation_id": cli.cid,
                   "turn_id": r.turn_id if r else None, "status": r.status if r else "not_sent",
                   "text": r.text if r else "", "files": [str(p) for p in (r.files if r else [])],
                   "documents": r.documents if r else [], "usage": r.usage if r else {},
                   "error": r.error if r else {"type": "cli_error", "message": "the message was not sent"}}
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    if r is None:
        return EXIT_FAIL
    return {"completed": EXIT_OK, "cancelled": EXIT_CANCELLED}.get(r.status, EXIT_FAIL)


# ── Subcommands ──────────────────────────────────────────────────────────────
def cmd_sessions(args: argparse.Namespace, backend: Backend, con: Console) -> int:
    cli = Cli(args, Term(color=not args.no_color, oneshot=False))
    action = args.action or "list"
    if action == "list":
        convs = cli.list_conversations()[: args.limit]
        if args.json:
            print(json.dumps(convs, indent=2, ensure_ascii=False))
        elif convs:
            print_conversations(con, convs)
        else:
            con.print("[dim]no conversations yet[/]")
        return EXIT_OK
    if action == "search":
        if not args.ref:
            con.print("[red]primnox sessions search <words>[/]")
            return EXIT_USAGE
        data = backend.get("/search", q=" ".join(args.ref))
        if args.json:
            print(json.dumps(data, indent=2, ensure_ascii=False))
            return EXIT_OK
        for c in data.get("conversations") or []:
            con.print(f"[dim]{short_id(c['id'])}[/] {escape(c.get('title') or '')}  "
                      f"[dim]{escape(one_line(c.get('snippet'), 70))}[/]")
        for d in data.get("documents") or []:
            con.print(f"[dim]doc[/] {escape(d.get('title') or '')}  [dim]{escape(one_line(d.get('snippet'), 70))}[/]")
        return EXIT_OK
    if not args.ref:
        con.print(f"[red]primnox sessions {action} <id>[/]")
        return EXIT_USAGE
    try:
        conv = cli.resolve(args.ref[0])
    except LookupError as exc:
        con.print(f"[red]{escape(str(exc))}[/]")
        return EXIT_FAIL
    if action == "show":
        cli.cid, cli.title = conv["id"], conv.get("title") or ""
        if args.json:
            print(json.dumps(backend.get(f"/conversations/{conv['id']}/history"), indent=2, ensure_ascii=False))
        else:
            con.print(f"[bold]{escape(cli.title)}[/] [dim]{conv['id']}[/]")
            cli.print_history(args.history_limit)
        return EXIT_OK
    if action == "export":
        fmt = "json" if args.json else (args.format or "md")
        path = export_conversation(backend, conv["id"], conv.get("title") or "", fmt,
                                   Path(args.output) if args.output else None)
        con.print(str(path))
        return EXIT_OK
    if action == "archive":
        backend.patch(f"/conversations/{conv['id']}", {"archived": True})
        con.print(f"[dim]archived[/] {escape(conv.get('title') or '')}")
        return EXIT_OK
    if action == "delete":
        if not args.yes:
            if not sys.stdin.isatty():
                con.print("[red]deleting is permanent: pass --yes to confirm[/]")
                return EXIT_USAGE
            con.print(f"Delete {escape(conv.get('title') or '')!s} ({conv.get('turn_count')} turns) permanently? "
                      f"Files it produced are kept. [y/N] ", end="")
            if input().strip().lower() != "y":
                con.print("[dim]kept[/]")
                return EXIT_OK
        backend.delete(f"/conversations/{conv['id']}")
        con.print(f"[dim]deleted[/] {escape(conv.get('title') or '')}")
        return EXIT_OK
    con.print(f"[red]unknown action {escape(action)}[/]")
    return EXIT_USAGE


def cmd_models(args: argparse.Namespace, backend: Backend, con: Console) -> int:
    data = backend.get("/models")
    if args.action == "set":
        if not args.name:
            con.print("[red]primnox models set <name>[/]")
            return EXIT_USAGE
        names = [p["name"] for p in data.get("profiles") or []]
        name = " ".join(args.name)
        match = next((n for n in names if n.lower() == name.lower()), None)
        if match is None:
            con.print(f"[red]no model profile named {escape(name)}[/] [dim]· primnox models lists them[/]")
            return EXIT_FAIL
        backend.post(f"/models/{match}/activate")
        con.print(f"[dim]active model:[/] {escape(match)} [dim](the desktop app uses it too)[/]")
        return EXIT_OK
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return EXIT_OK
    for p in data.get("profiles") or []:
        mark = "[bold #4c8dff]●[/]" if p["name"] == data.get("active") else " "
        key = "" if p.get("has_key") or p.get("kind") != "cloud" else " [dim](no key)[/]"
        con.print(f" {mark} {escape(p['name'])} [dim]{escape(str(p.get('model') or ''))} · "
                  f"{escape(str(p.get('kind') or ''))}[/]{key}")
    con.print("[dim]primnox models set <name> changes the active model · /model <name> in chat for one session[/]")
    return EXIT_OK


def cmd_memory(args: argparse.Namespace, backend: Backend, con: Console) -> int:
    q = " ".join(args.query) if args.query else None
    data = backend.get("/memories", q=q)
    if args.json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return EXIT_OK
    rows = data.get("memories") or []
    for m in rows[: args.limit]:
        old = " [dim](retired)[/]" if m.get("superseded_by") else ""
        con.print(f"• {escape(one_line(m.get('text'), 120))} [dim]{escape(m.get('category') or '')}[/]{old}")
    if not rows:
        con.print("[dim]nothing remembered" + (" matches that" if q else " yet") + "[/]")
    return EXIT_OK


COMMANDS = {"chat", "tui", "terminal", "ask", "code", "review", "status", "doctor", "sessions", "models",
            "usage", "memory", "tools", "help", "version"}


def build_parsers() -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default=DEFAULT_URL, help=f"backend URL (default {DEFAULT_URL}, env PRIMNOX_URL)")
    common.add_argument("--json", action="store_true", help="print one JSON document on stdout")
    common.add_argument("--no-color", action="store_true", help="no ANSI colour (NO_COLOR is honoured too)")
    common.add_argument("--start", action="store_true", help="open Primnox first if it isn't running")
    common.add_argument("-y", "--yes", action="store_true",
                        help="answer permission prompts 'allow once' (and confirm deletes) without asking")

    chat = argparse.ArgumentParser(add_help=False)
    chat.add_argument("-c", "--continue", dest="cont", action="store_true", help="resume the latest conversation")
    chat.add_argument("-s", "--session", metavar="REF", help="open a conversation by id, id prefix, list number or title")
    chat.add_argument("-l", "--list", action="store_true", help="list recent conversations and exit")
    chat.add_argument("-m", "--message", metavar="TEXT", help="send TEXT first, then stay in the chat")
    chat.add_argument("--model", metavar="PROFILE", help="model profile for these turns (see: primnox models)")
    chat.add_argument("--incognito", action="store_true", help="a chat that saves nothing")
    chat.add_argument("--plain", action="store_true", help="line by line instead of the whole screen (or PRIMNOX_PLAIN=1)")
    chat.add_argument("--thinking", action="store_true", help="show the model's thinking")
    chat.add_argument("-v", "--verbose", action="store_true", help="tool arguments, sandbox output, auto-approvals")
    chat.add_argument("--history-limit", type=int, default=6, metavar="N", help="turns shown when resuming (default 6)")
    chat.add_argument("--save-dir", metavar="DIR", help="where produced files are saved (default ~/Downloads/Primnox)")

    main = argparse.ArgumentParser(
        prog="primnox", parents=[common, chat],
        description="Primnox in a terminal: the same assistant, memory, tools and sandbox as the desktop app.",
        epilog=("commands: chat (default) · ask · code · review · status · doctor · sessions [list|show|search|export|archive|delete] · "
                "models [set NAME] · usage · memory [QUERY] · tools\n"
                "examples:\n"
                "  primnox                                  chat in a new conversation\n"
                "  primnox \"make me a 7 slide deck about volcanoes\"   one message, streamed, then exit\n"
                "  primnox -c                               resume the latest conversation\n"
                "  Get-Content notes.txt | primnox \"summarise this\"\n"
                "exit codes: 0 completed · 1 failed · 2 usage · 3 backend not running · 130 cancelled"),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    main.add_argument("words", nargs="*", help="a message: sent once, streamed, then exit")
    main.add_argument("-V", "--version", action="version", version=f"primnox {VERSION}")

    subs: dict[str, argparse.ArgumentParser] = {}
    p = argparse.ArgumentParser(prog="primnox sessions", parents=[common])
    p.add_argument("action", nargs="?", choices=["list", "show", "search", "export", "archive", "delete"])
    p.add_argument("ref", nargs="*")
    p.add_argument("-n", "--limit", type=int, default=20)
    p.add_argument("--format", choices=["md", "json"])
    p.add_argument("-o", "--output")
    p.add_argument("--history-limit", type=int, default=50)
    p.add_argument("--model", default=None, help=argparse.SUPPRESS)
    p.add_argument("--incognito", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--thinking", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--verbose", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--save-dir", help=argparse.SUPPRESS)
    p.add_argument("--message", help=argparse.SUPPRESS)
    subs["sessions"] = p
    p = argparse.ArgumentParser(prog="primnox models", parents=[common])
    p.add_argument("action", nargs="?", choices=["list", "set"], default="list")
    p.add_argument("name", nargs="*")
    subs["models"] = p
    p = argparse.ArgumentParser(prog="primnox memory", parents=[common])
    p.add_argument("query", nargs="*")
    p.add_argument("-n", "--limit", type=int, default=40)
    subs["memory"] = p
    p = argparse.ArgumentParser(prog="primnox usage", parents=[common])
    p.add_argument("--session", action="store_true", help="since the backend started")
    subs["usage"] = p
    for name in ("status", "doctor", "tools"):
        subs[name] = argparse.ArgumentParser(prog=f"primnox {name}", parents=[common])
    for name in ("chat", "tui", "terminal"):
        subs[name] = argparse.ArgumentParser(prog=f"primnox {name}", parents=[common, chat])
    p = argparse.ArgumentParser(prog="primnox ask", parents=[common, chat])
    p.add_argument("words", nargs="+")
    subs["ask"] = p
    p = argparse.ArgumentParser(
        prog="primnox code", parents=[common, chat],
        description="A Code session in a project folder: interactive, or one prompt and exit (headless).",
        epilog=("examples:\n"
                "  primnox code \"fix the failing test\" --mode edits -y      headless, edits and commands allowed\n"
                "  primnox code -d C:\\src\\app --mode plan \"how is auth done?\"\n"
                "  primnox code -c \"now add a test for it\"                   continue the folder's latest session\n"
                "  primnox code \"run the tests, fix what fails\" --every 15m --until \"ALL PASS\" --times 8\n"
                "approvals: with no terminal to ask, edits and commands are refused unless -y (--yes) is given;\n"
                "the project's own permission rules and hooks apply either way.\n"
                "exit codes: 0 completed · 1 failed · 2 usage · 3 backend not running · 130 cancelled"),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("words", nargs="*")
    p.add_argument("-d", "--dir", metavar="FOLDER", help="the project folder (default: the current folder)")
    p.add_argument("--mode", choices=["ask", "edits", "auto", "plan"], default=None,
                   help="ask (default): approve every edit · edits: edits apply · auto: edits and ordinary commands run · plan: read only")
    p.add_argument("--every", metavar="INTERVAL", help="repeat the prompt, e.g. 10m, until --until or --times")
    p.add_argument("--until", metavar="TEXT", help="with --every: stop once a reply contains TEXT")
    p.add_argument("--times", type=int, metavar="N", help="with --every: at most N runs")
    subs["code"] = p
    p = argparse.ArgumentParser(
        prog="primnox review", parents=[common, chat],
        description="Review a change for bugs before it lands. Exits 0 when the review passes, 1 when it "
                    "finds something that should block the commit.",
        epilog=("examples:\n"
                "  primnox review                       the staged changes (what git commit would take)\n"
                "  primnox review --base main           this branch against main\n"
                "  primnox review --install-hook        run it before every git commit in this repository\n"
                "skip it once with: git commit --no-verify"),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-d", "--dir", metavar="FOLDER", help="the repository (default: the current folder)")
    p.add_argument("--base", metavar="BRANCH", help="review the branch against BRANCH instead of the staged changes")
    p.add_argument("--install-hook", action="store_true", help="add `primnox review` to .git/hooks/pre-commit")
    subs["review"] = p
    return main, subs


MAX_REVIEW_DIFF = 60_000
REVIEW_PASS = re.compile(r"^\s*VERDICT:\s*PASS\b", re.I | re.M)
REVIEW_BLOCK = re.compile(r"^\s*VERDICT:\s*BLOCK\b", re.I | re.M)
HOOK_MARK = "# primnox review"


def _git_out(folder: str, *args: str) -> str:
    # Callers handle LookupError. Without git installed this raised
    # FileNotFoundError past them, and with no timeout a git waiting on a lock
    # or a credential held the review hook (and the commit behind it) forever.
    try:
        # Only ever reads, so nothing the folder's own git config names gets to run.
        argv, env = safe_git.prepare("git", folder, args, timeout=60)
        done = subprocess.run(argv, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=60, env=env)
    except FileNotFoundError:
        raise LookupError("Git isn't installed on this PC.")
    except subprocess.TimeoutExpired:
        raise LookupError(f"git {args[0] if args else ''} took too long to answer.")
    if done.returncode != 0:
        raise LookupError((done.stderr or "git failed").strip().splitlines()[-1])
    return done.stdout


def review_prompt(diff: str, what: str) -> str:
    cut = ""
    if len(diff) > MAX_REVIEW_DIFF:
        diff, cut = diff[:MAX_REVIEW_DIFF], "\n… (the diff was cut here; read the files for the rest)"
    return (f"Review {what} for bugs before they land. The diff:\n\n```diff\n{diff}{cut}\n```\n\n"
            "Read the surrounding code where you need to. Report only real problems: bugs, missed cases, "
            "anything that would break or leak a secret; most serious first, with file:line. Do not change "
            "anything. End with one last line, exactly `VERDICT: PASS` if nothing should stop this commit, "
            "or `VERDICT: BLOCK` if something should.")


def install_review_hook(folder: str) -> str:
    """Add `primnox review` to the repository's pre-commit hook (kept if one is there)."""
    hooks_dir = Path(_git_out(folder, "rev-parse", "--git-path", "hooks").strip())
    if not hooks_dir.is_absolute():
        hooks_dir = Path(folder) / hooks_dir
    hooks_dir.mkdir(parents=True, exist_ok=True)
    hook = hooks_dir / "pre-commit"
    old = hook.read_text(encoding="utf-8") if hook.is_file() else "#!/bin/sh\n"
    if HOOK_MARK in old:
        return str(hook)
    line = (f"{HOOK_MARK}: blocks a commit its review says should not land (git commit --no-verify skips it)\n"
            "primnox review || exit 1\n")
    hook.write_text(old.rstrip("\n") + "\n" + line, encoding="utf-8")
    try:
        hook.chmod(0o755)
    except OSError:
        pass
    return str(hook)


def cmd_review(cli: "Cli", backend: "Backend", args: argparse.Namespace, con: Console) -> int:
    folder = str(Path(args.dir or os.getcwd()).expanduser().resolve())
    top = _git_out(folder, "rev-parse", "--show-toplevel").strip()
    if args.install_hook:
        path = install_review_hook(top)
        con.print(f"[green]✓[/] {escape(path)} runs `primnox review` before every commit")
        return EXIT_OK
    if args.base:
        diff = _git_out(top, "diff", f"{args.base}...HEAD")
        what = f"this branch's changes against {args.base}"
    else:
        diff = _git_out(top, "diff", "--cached")
        what = "the staged changes"
    if not diff.strip():
        if args.json:
            print(json.dumps({"ok": True, "verdict": "pass", "text": "Nothing to review."}))
        else:
            con.print("[dim]nothing to review[/]")
        return EXIT_OK
    args.mode, args.cont, args.session = "plan", False, None
    conv = _code_session(cli, backend, argparse.Namespace(**{**vars(args), "dir": top}))
    cli.connect()
    try:
        cli.open(conv)
        r = cli.send(review_prompt(diff, what))
    finally:
        cli.close()
    if r is None or r.status != "completed":
        if args.json:
            print(json.dumps({"ok": False, "verdict": None, "status": r.status if r else "not_sent"}))
        return EXIT_FAIL
    verdict = "block" if REVIEW_BLOCK.search(r.text or "") else ("pass" if REVIEW_PASS.search(r.text or "") else None)
    if args.json:
        print(json.dumps({"ok": verdict == "pass", "verdict": verdict, "text": r.text,
                          "conversation_id": conv["id"]}, ensure_ascii=False))
    elif verdict is None:
        con.print("[yellow]the review gave no verdict; treating it as blocking[/]")
    return EXIT_OK if verdict == "pass" else EXIT_FAIL


def _code_session(cli: "Cli", backend: "Backend", args: argparse.Namespace) -> dict:
    """The Code session `primnox code` works in: the folder's latest one with
    --continue, a named one with --session, else a new one."""
    folder = str(Path(args.dir or os.getcwd()).expanduser().resolve())
    listed = backend.get("/code/sessions").get("sessions") or []
    if args.session:
        ref = args.session.strip()
        hit = [s for s in listed if s["id"] == ref or s["id"].startswith(ref)
               or (s.get("title") or "").lower() == ref.lower()]
        if not hit:
            raise LookupError(f"no Code session matches {ref!r}")
        conv = hit[0]
    elif args.cont:
        mine = [s for s in listed if _same_folder(s.get("folder"), folder)]
        conv = mine[0] if mine else backend.post("/code/sessions", {"folder": folder, "mode": args.mode or "ask"})
    else:
        conv = backend.post("/code/sessions", {"folder": folder, "mode": args.mode or "ask"})
    if args.mode and conv.get("mode") != args.mode:
        backend.patch(f"/code/sessions/{conv['id']}", {"mode": args.mode})
    return conv


def _same_folder(a: str | None, b: str) -> bool:
    if not a:
        return False
    norm = (lambda p: os.path.normcase(os.path.normpath(p)))
    return norm(a) == norm(b)


def _parse_every(text: str) -> int:
    m = re.findall(r"(\d+)\s*([smhd])", (text or "").lower())
    secs = sum(int(n) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[u] for n, u in m)
    if not m or secs < 1:
        raise LookupError(f"couldn't read --every {text!r}: use e.g. 30s, 10m, 1h30m")
    return secs


def code_loop(cli: "Cli", text: str, every: int, until: str | None, times: int | None) -> int:
    """--every: send the prompt, wait, again, until a reply says `until` or
    `times` runs are done. Exits with the last run's code."""
    n = 0
    code = EXIT_OK
    while True:
        n += 1
        if not cli.args.json:
            cli.term.err.print(f"[dim]run {n}{f' of {times}' if times else ''}[/]")
        r = cli.send(text)
        if r is None:
            return EXIT_FAIL
        code = {"completed": EXIT_OK, "cancelled": EXIT_CANCELLED}.get(r.status, EXIT_FAIL)
        if cli.args.json:
            print(json.dumps({"run": n, "ok": r.status == "completed", "status": r.status,
                              "turn_id": r.turn_id, "text": r.text}, ensure_ascii=False))
        if code == EXIT_CANCELLED:
            return code
        if until and until.lower() in (r.text or "").lower():
            return code
        if times and n >= times:
            return code
        time.sleep(every)


def _first_word(argv: list[str]) -> int | None:
    """Index of the first token that is not an option (or an option's value)."""
    takes_value = {"--url", "-s", "--session", "-m", "--message", "--model", "--history-limit", "--save-dir",
                   "-d", "--dir", "--mode", "--every", "--until", "--times", "--base"}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--":
            return None
        if tok.startswith("-"):
            if tok in takes_value:
                i += 1
            i += 1
            continue
        return i
    return None


def _stdin_has_input() -> bool:
    """A pipe or a redirected file, not a terminal and not NUL. Reading a
    character device that is not a console would block or return nothing."""
    if sys.stdin is None or sys.stdin.isatty():
        return False
    try:
        mode = os.fstat(sys.stdin.fileno()).st_mode
    except (OSError, ValueError):
        return False
    import stat
    return stat.S_ISFIFO(mode) or stat.S_ISREG(mode)


def _whole_screen(args: argparse.Namespace, term: "Term"):
    """The full-screen client, where there is a screen for it: not for --plain, --json, a pipe or a terminal that can't move its cursor."""
    if not os.getenv("PRIMNOX_SCREEN_CHECK") and (
            args.plain or args.json or args.list or os.getenv("PRIMNOX_PLAIN") or os.getenv("TERM") == "dumb"
            or not term.tty_in or not sys.stdout.isatty()):
        return None
    try:
        from .tui import app as _there, run      # noqa: F401 - a source checkout may not have its toolkit yet
    except ImportError as exc:
        term.line(f"[dim]line by line, because {escape(exc.name or 'a part')} isn't installed (pip install -r backend/requirements.txt)[/]")
        return None
    if words := os.getenv("PRIMNOX_SCREEN_CHECK"):
        from .tui import check
        return lambda cli, **_kw: check(cli, words)
    return run


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["--on-path"]:                   # the installer's own question (on_path.py)
        from . import on_path
        return on_path.main(argv[1:])
    console_read.install()
    # Before anything prints, --help included: a redirected stream on Windows
    # defaults to the ANSI code page and turns every "·" into "?".
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser, subs = build_parsers()
    idx = _first_word(argv)
    command = argv[idx] if idx is not None and argv[idx] in COMMANDS else None
    if command in ("help",):
        parser.print_help()
        return EXIT_OK
    if command == "version":
        print(f"primnox {VERSION}")
        return EXIT_OK
    if command:
        args = subs[command].parse_args(argv[:idx] + argv[idx + 1:])
    else:
        args = parser.parse_args(argv)
    for name, default in (("cont", False), ("session", None), ("list", False), ("message", None),
                          ("model", None), ("incognito", False), ("thinking", False), ("verbose", False),
                          ("history_limit", 6), ("save_dir", None), ("words", [])):
        if not hasattr(args, name):
            setattr(args, name, default)

    for name, default in (("dir", None), ("mode", None), ("every", None), ("until", None), ("times", None),
                          ("base", None), ("install_hook", False), ("plain", False)):
        if not hasattr(args, name):
            setattr(args, name, default)
    words = " ".join(args.words) if command in (None, "ask", "code") else ""
    piped = ""
    if command in (None, "ask", "code") and _stdin_has_input():
        piped = sys.stdin.read()
        # The prompts that follow need a keyboard, and this stdin was a pipe.
        try:
            sys.stdin = open("CONIN$" if os.name == "nt" else "/dev/tty", encoding="utf-8")
        except OSError:
            pass
    text = "\n\n".join(s for s in (words.strip(), piped.strip()) if s)
    one = command == "ask" or (command in (None, "code") and bool(text) and not args.list)
    term = Term(color=not args.no_color, oneshot=one or args.json)
    term.json = bool(args.json)
    con = term.err if (one or args.json) else term.out
    backend = Backend(args.url)
    if command != "doctor" and app_program() and (args.start or (term.tty_in and sys.stdout.isatty() and not args.json)):
        try:
            backend.get("/health")
        except Unreachable:
            if not args.start and term.ask_key("Primnox isn't open. Open it now? [bold green]y[/] yes  [bold red]n[/] no", "yn") != "y":
                return EXIT_DOWN
            started = start_primnox(args.url, term.spin)
            term.unspin()
            if started is None:
                con.print("[red]✗ Primnox was opened, but its engine doesn't answer.[/] [dim]Look at its window: it says what is wrong.[/]")
                return EXIT_DOWN
            backend, args.url = started, started.url
        except BackendError:
            pass
    whole = _whole_screen(args, term) if not one else None

    try:
        if command == "status":
            if args.json:
                h = backend.get("/health")
                print(json.dumps({"ok": True, "health": h, "models": backend.get("/models").get("active"),
                                  "usage": backend.get("/usage").get("totals")}, indent=2))
                return EXIT_OK
            print_status(term.out, backend)
            return EXIT_OK
        if command == "doctor":
            return run_doctor(term.out, backend)
        if command == "sessions":
            return cmd_sessions(args, backend, term.out)
        if command == "models":
            return cmd_models(args, backend, term.out)
        if command == "memory":
            return cmd_memory(args, backend, term.out)
        if command == "usage":
            if args.json:
                print(json.dumps(backend.get("/usage", session=args.session or None), indent=2))
                return EXIT_OK
            print_usage(term.out, backend, session=args.session)
            return EXIT_OK
        if command == "tools":
            if args.json:
                print(json.dumps(backend.get("/tools"), indent=2))
                return EXIT_OK
            print_tools(term.out, backend)
            return EXIT_OK

        cli = Cli(args, term)
        if args.list:
            convs = cli.list_conversations()[:20]
            if args.json:
                print(json.dumps(convs, indent=2, ensure_ascii=False))
            elif convs:
                print_conversations(term.out, convs)
            else:
                term.out.print("[dim]no conversations yet[/]")
            return EXIT_OK

        if command == "review":
            return cmd_review(Cli(args, term), backend, args, con)
        if command == "code":
            if (args.until or args.times) and not args.every:
                con.print("[red]--until and --times go with --every[/]")
                return EXIT_USAGE
            every = _parse_every(args.every) if args.every else None
            conv = _code_session(cli, backend, args)
            cli.connect()
            try:
                cli.open(conv)
                if whole:
                    return whole(cli, code=conv, first=args.message or "")
                if not args.json:
                    con.print(f"[dim]Code session in {escape(conv.get('folder') or '')} · "
                              f"{escape(args.mode or conv.get('mode') or 'ask')} mode[/]")
                if text:
                    if every:
                        return code_loop(cli, text, every, args.until, args.times)
                    return oneshot(cli, text)
                if not term.tty_in:
                    con.print("[red]pass a prompt to run headless; the interactive session needs a terminal[/]")
                    return EXIT_USAGE
                return repl(cli)
            finally:
                cli.close()

        cli.connect()
        try:
            if args.session:
                cli.open(cli.resolve(args.session))
            elif args.cont:
                convs = [c for c in cli.list_conversations() if not c.get("incognito")]
                if convs:
                    cli.open(convs[0])
                elif not one:
                    term.line("[dim]no conversation to continue — starting a new one[/]")
            if whole:
                return whole(cli, first=args.message or "")
            if one:
                if not text:
                    con.print("[red]nothing to send[/]")
                    return EXIT_USAGE
                return oneshot(cli, text)
            if not term.tty_in:
                con.print("[red]interactive chat needs a terminal; pass a message to send one[/]")
                return EXIT_USAGE
            return repl(cli)
        finally:
            cli.close()
    except Unreachable:
        msg = f"Primnox isn't running at {args.url}."
        if args.json:
            print(json.dumps({"ok": False, "error": {"type": "backend_down", "message": msg}}))
        con.print(f"[red]✗ {escape(msg)}[/]\n{escape(start_hint())}")
        return EXIT_DOWN
    except BackendError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": {"type": "cli_error", "message": exc.detail}}))
        con.print(f"[red]✗ {escape(exc.detail)}[/]")
        return EXIT_FAIL
    except LookupError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": {"type": "cli_error", "message": str(exc)}}))
        con.print(f"[red]✗ {escape(str(exc))}[/]")
        return EXIT_FAIL
    except KeyboardInterrupt:
        return EXIT_CANCELLED
    except BrokenPipeError:
        # `primnox … | Select-Object -First 5`: whoever was reading has enough. Python would complain once more as it closes stdout.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
