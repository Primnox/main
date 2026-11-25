"""A real terminal for a Code session: PowerShell in a Windows pseudo-console
(pywinpty), streamed to the terminal pane over a websocket.

One terminal per session, kept running when the pane closes, so a dev server
started in it keeps serving and reopening the pane shows what it printed
(the last MAX_SCROLLBACK characters are replayed). It ends when the person
restarts it, when its shell exits, or when the backend stops.

This is the person's own terminal: nothing here asks for approval, because
the person is the one typing. Primnox does not read it; output reaches the
model only when the person sends it (the pane's "Send to Primnox").
"""
from __future__ import annotations

import asyncio
import atexit
import shutil
import threading
from pathlib import Path

MAX_SCROLLBACK = 200_000
READ_CHUNK = 4096


class Unavailable(RuntimeError):
    pass


class Terminal:
    def __init__(self, folder: Path, cols: int, rows: int) -> None:
        try:
            from winpty import PtyProcess  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - depends on the machine
            raise Unavailable("The terminal needs pywinpty (pip install pywinpty).") from exc
        shell = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        self.proc = PtyProcess.spawn([shell, "-NoLogo"], cwd=str(folder), dimensions=(rows, cols))
        self.folder = folder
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


_terms: dict[str, Terminal] = {}
_lock = threading.Lock()


def get(conversation_id: str, folder: Path, cols: int = 100, rows: int = 24, restart: bool = False) -> Terminal:
    with _lock:
        term = _terms.get(conversation_id)
        if term is not None and (restart or term.exited):
            term.kill()
            term = None
        if term is None:
            term = Terminal(folder, max(20, cols), max(5, rows))
            _terms[conversation_id] = term
        return term


def close(conversation_id: str) -> None:
    with _lock:
        term = _terms.pop(conversation_id, None)
    if term is not None:
        term.kill()


@atexit.register
def _close_all() -> None:  # pragma: no cover - process exit
    for cid in list(_terms):
        close(cid)
