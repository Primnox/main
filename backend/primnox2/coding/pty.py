"""A real terminal for a Code session: PowerShell in a Windows pseudo-console
(pywinpty), streamed to the terminal pane over a websocket.

Up to MAX_TABS terminals per session (tabs 1, 2, …), each kept running when
the pane closes, so a dev server
started in it keeps serving and reopening the pane shows what it printed
(the last MAX_SCROLLBACK characters are replayed). It ends when the person
restarts it, when its shell exits, or when the backend stops.

This is the person's own terminal: nothing here asks for approval, because
the person is the one typing. Primnox does not read it; output reaches the
model only when the person sends it (the pane's "Send to Primnox").

A tab can also open with Claude Code in it: the program its maker publishes, started without a flag or a setting of
Primnox's, in the person's own terminal, where they sign in to it themselves. That is how somebody with a Claude plan can
use it here. Sending Primnox's own requests through a plan is not allowed (settings/cli_connections.py).
"""
from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import threading
from pathlib import Path

from ..child_env import child_env

MAX_SCROLLBACK = 200_000
MAX_TABS = 6
READ_CHUNK = 4096


class Unavailable(RuntimeError):
    pass


def find_claude() -> "str | None":
    found = shutil.which("claude")
    if found:
        return found
    # Where its installer puts it, before a Primnox that was already open has it on PATH.
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    return str(local) if local.is_file() else None


# What a tab can open with, by name. A page asks for one in an address, so it is never a command.
PROGRAMS = {"claude": find_claude}


def _opening(program: str) -> list[str]:
    """What PowerShell is told, for a tab that opens with a program: it alone, and the tab ends with it."""
    exe = PROGRAMS[program]()
    if exe is None:
        raise Unavailable("Claude Code isn't installed on this computer. Install it from claude.com/claude-code, then try again.")
    return ["-Command", "& '" + exe.replace("'", "''") + "'"]


class Terminal:
    def __init__(self, folder: Path, cols: int, rows: int, program: "str | None" = None) -> None:
        try:
            from winpty import PtyProcess  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - depends on the machine
            raise Unavailable("The terminal needs pywinpty (pip install pywinpty).") from exc
        shell = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        self.proc = PtyProcess.spawn([shell, "-NoLogo", *(_opening(program) if program else [])], cwd=str(folder),
                                     dimensions=(rows, cols), env=child_env())
        self.folder, self.program = folder, program
        self.scrollback = ""
        self.exited = False
        self._lock = threading.Lock()
        self._listeners: list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        threading.Thread(target=self._pump, name="code-pty", daemon=True).start()

    def _pump(self) -> None:
        while True:
            try:
                data = self.proc.read(READ_CHUNK)
            except EOFError:
                break
            except Exception:  # pragma: no cover - the console went away
                break
            if not data:
                if not self.proc.isalive():
                    break
                continue
            self._emit(("output", data))
        self.exited = True
        self._emit(("exit", ""))

    def _emit(self, item: tuple[str, str]) -> None:
        with self._lock:
            if item[0] == "output":
                self.scrollback = (self.scrollback + item[1])[-MAX_SCROLLBACK:]
            listeners = list(self._listeners)
        for loop, queue in listeners:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, item)
            except RuntimeError:  # its loop closed
                pass

    def attach(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> str:
        """Start sending output to `queue`; returns what was printed so far."""
        with self._lock:
            self._listeners.append((loop, queue))
            return self.scrollback

    def detach(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._listeners = [(l, q) for l, q in self._listeners if q is not queue]

    def write(self, data: str) -> None:
        if not self.exited:
            self.proc.write(data)

    def resize(self, cols: int, rows: int) -> None:
        if not self.exited and cols > 0 and rows > 0:
            try:
                self.proc.setwinsize(rows, cols)
            except Exception:  # pragma: no cover
                pass

    def kill(self) -> None:
        try:
            if self.proc.isalive():
                self.proc.terminate(force=True)
        except Exception:  # pragma: no cover
            pass
        self.exited = True


_terms: dict[tuple[str, int], Terminal] = {}
_lock = threading.Lock()


class TabError(ValueError):
    pass


def check_tab(tab: object) -> int:
    """A tab number from a request: 1..MAX_TABS."""
    if isinstance(tab, bool) or not isinstance(tab, (int, str)):
        raise TabError("A terminal tab is a whole number.")
    try:
        n = int(tab)
    except ValueError:
        raise TabError("A terminal tab is a whole number.") from None
    if not 1 <= n <= MAX_TABS:
        raise TabError(f"A session has terminals 1 to {MAX_TABS}.")
    return n


def check_program(name: "str | None") -> "str | None":
    if name and name not in PROGRAMS:
        raise TabError("Primnox can't open that in a terminal.")
    return name or None


def get(conversation_id: str, folder: Path, cols: int = 100, rows: int = 24, restart: bool = False,
        tab: int = 1, program: "str | None" = None) -> Terminal:
    """The tab's terminal, made when there is none. `program` is for a new one; started again, a tab opens what it had."""
    tab, program = check_tab(tab), check_program(program)
    with _lock:
        term = _terms.get((conversation_id, tab))
        if term is not None and (restart or term.exited):
            program = program or term.program
            term.kill()
            term = None
        if term is None:
            term = Terminal(folder, max(20, cols), max(5, rows), program)
            _terms[(conversation_id, tab)] = term
        return term


def tabs(conversation_id: str) -> list[dict]:
    """The session's terminals that are running or have exited, by number."""
    with _lock:
        return [{"tab": t, "exited": term.exited, **({"program": term.program} if term.program else {})}
                for (cid, t), term in sorted(_terms.items(), key=lambda kv: kv[0][1]) if cid == conversation_id]


def close(conversation_id: str, tab: int | None = None) -> int:
    """Stop one terminal, or all of a session's when tab is None. Returns how many."""
    with _lock:
        keys = [k for k in _terms if k[0] == conversation_id and (tab is None or k[1] == tab)]
        gone = [_terms.pop(k) for k in keys]
    for term in gone:
        term.kill()
    return len(gone)


@atexit.register
def _close_all() -> None:  # pragma: no cover - process exit
    for cid in {k[0] for k in list(_terms)}:
        close(cid)
