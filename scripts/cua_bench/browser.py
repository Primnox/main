"""A browser for the benchmark that stays out of the way of the person at the desk.

The agent under test operates real browser windows through Primnox's own
Chromium route (`computer/chromium.py`, over the DevTools protocol), so the
fixture apps need real windows with the debugging port on. Three measured
facts shape how they are made:

  * A launched Chromium takes the foreground, and `--window-position` does not
    stop it — measured with Opera GX on this machine, both with
    SW_SHOWNOACTIVATE and SW_SHOWMINNOACTIVE. So the browser starts with
    `--no-startup-window` (measured: debugging port up in ~7s, no window, the
    foreground never moves), and each window the benchmark opens is minimised
    the moment it exists, which hands the foreground back.

  * Closing a page's target does not close its window in Opera: the window
    stays, showing a "GX Corner" tab. The first model run found twelve of
    those, took control of one and typed gmail.com into its address bar. So a
    finished variant's windows are closed by handle, not only by target.

  * The protocol does not need the window visible. A minimised window was
    read, clicked and its checkbox toggled over CDP with the page's own event
    log confirming each one, provided the renderer is told not to background
    itself.

  * A profile of its own, always. Whatever holds the debugging port can read
    every page in that browser, and a benchmark must never be that for
    someone's signed-in session.

One browser process per run; each app page is its own window, so "switch to
the Mail app" is a real change of window for the agent, as on a desktop.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import win32con
import win32gui
import win32process

from primnox2.computer import chromium, targets

CANDIDATES = [
    lambda: os.environ.get("CUA_BENCH_BROWSER"),
    lambda: str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Opera GX/opera.exe"),
    lambda: str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Opera/opera.exe"),
    lambda: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    lambda: "C:/Program Files/Google/Chrome/Application/chrome.exe",
]

FLAGS = [
    "--no-first-run", "--no-default-browser-check", "--disable-extensions",
    "--disable-sync", "--disable-features=Translate,OptimizationHints",
    # A minimised window is an occluded one; without these its timers and
    # renderer throttle, and a page that polls its world goes quiet.
    "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
    "--disable-background-timer-throttling",
    "--window-size=1280,860",
]


class BrowserUnavailable(RuntimeError):
    pass


def find_executable() -> str:
    for candidate in CANDIDATES:
        path = candidate()
        if path and Path(path).exists():
            return path
    raise BrowserUnavailable("No Chromium browser found. Set CUA_BENCH_BROWSER to one.")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _hwnds_with_title(fragment: str) -> list[int]:
    found: list[int] = []

    def visit(hwnd: int, _) -> None:
        if win32gui.IsWindowVisible(hwnd) and fragment in win32gui.GetWindowText(hwnd):
            found.append(hwnd)

    win32gui.EnumWindows(visit, None)
    return found


def park(hwnd: int) -> None:
    """Minimise without activating — the step that gives the foreground back."""
    if not win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)


class BenchBrowser:
    def __init__(self, executable: str | None = None) -> None:
        self.executable = executable or find_executable()
        self.port = _free_port()
        self.profile = tempfile.mkdtemp(prefix="cua-bench-profile-")
        self.process: subprocess.Popen | None = None
        self.windows: dict[str, dict] = {}

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self, timeout: float = 40.0) -> "BenchBrowser":
        self.process = subprocess.Popen(
            [self.executable, f"--remote-debugging-port={self.port}", f"--user-data-dir={self.profile}",
             "--no-startup-window", *FLAGS],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{self.endpoint}/json/version", timeout=1) as r:
                    self.ws = json.load(r)["webSocketDebuggerUrl"]
                return self
            except OSError:
                time.sleep(0.2)
        self.stop()
        raise BrowserUnavailable("The benchmark browser did not start with its debugging port.")

    def alive(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.endpoint}/json/version", timeout=2):
                return True
        except OSError:
            return False

    def _browser(self, method: str, params: dict | None = None) -> dict:
        with chromium.Page(self.ws) as page:
            return page.send(method, params or {})

    def open(self, url: str, title: str, timeout: float = 20.0, *, tab_of: "targets.Target | None" = None) -> targets.Target:
        """Open `url` in a new window and return it as a Primnox target, parked.

        With `tab_of`, the page opens as a background tab in that window
        instead, and the returned target is that window — whose title stays
        the active tab's, which is exactly what makes switching tabs a task.
        """
        if tab_of is not None:
            created = self._browser("Target.createTarget", {"url": url, "newWindow": False, "background": True})
            self.windows[created["targetId"]] = {"hwnd": tab_of.hwnd, "title": title, "handle": tab_of.handle}
            time.sleep(1.0)
            return tab_of
        created = self._browser("Target.createTarget", {"url": url, "newWindow": True})
        target_id = created["targetId"]
        deadline = time.time() + timeout
        while time.time() < deadline:
            hwnds = _hwnds_with_title(title)
            for hwnd in hwnds:
                park(hwnd)
            if hwnds:
                hwnd = hwnds[0]
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                target = targets.resolve(f"win_{hwnd}_{pid}")
                if chromium.endpoint_for(target):
                    self.windows[target_id] = {"hwnd": hwnd, "title": title, "handle": target.handle}
                    return target
            time.sleep(0.05)
        raise BrowserUnavailable(f"The window “{title}” never appeared.")

    def close_all(self) -> None:
        for target_id, window in list(self.windows.items()):
            try:
                self._browser("Target.closeTarget", {"targetId": target_id})
            except Exception:
                pass
            self.windows.pop(target_id, None)
        # Whatever is left in this browser — the GX Corner window a closed tab
        # leaves behind, a tab the agent opened itself — goes too, so the next
        # variant starts with only its own windows on the desktop.
        for hwnd in self._own_windows():
            try:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            except Exception:
                pass

    def _own_windows(self) -> list[int]:
        pids = self._pids()
        found: list[int] = []

        def visit(hwnd: int, _) -> None:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd):
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if pid in pids:
                    found.append(hwnd)

        win32gui.EnumWindows(visit, None)
        return found

    def _pids(self) -> set[int]:
        """The browser's own processes, found by the profile only it uses."""
        try:
            import subprocess as sp
            out = sp.run(["powershell", "-NoProfile", "-Command",
                          "Get-CimInstance Win32_Process -Filter \"Name like '%.exe'\" | "
                          f"Where-Object {{ $_.CommandLine -like '*{Path(self.profile).name}*' }} | "
                          "ForEach-Object { $_.ProcessId }"],
                         capture_output=True, text=True, timeout=20).stdout
            return {int(x) for x in out.split() if x.strip().isdigit()}
        except Exception:
            return set()

    def owns(self, handle: str) -> bool:
        return any(w["handle"] == handle for w in self.windows.values())

    def stop(self) -> None:
        self.close_all()
        # Terminating the launcher does not end Opera's browser process; asking
        # the browser to close does.
        try:
            self._browser("Browser.close")
        except Exception:
            pass
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        shutil.rmtree(self.profile, ignore_errors=True)
