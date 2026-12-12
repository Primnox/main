"""Installed programs: finding them, and starting one.

Everything else in this package works on windows that are already open, so
"open Paint" had no answer. Measured on 2026-09-18: the agent tried `start
mspaint`, `where mspaint` and `start ms-paint:` in the sandboxed shell, all
exit 1, and then asked to take control of the user's Claude window instead.

The Cua Driver already ships both halves, and they are used as they are:
`list_apps` merges Start-menu shortcuts with the packaged-app catalogue, and
`launch_app` starts one with SW_SHOWNOACTIVATE, so it opens without taking the
user's focus. Packaged apps go by AUMID, because on Windows 11 the Notepad,
Paint and Calculator in System32 are stubs that exit immediately.

Two limits are deliberate:

  Only programs the system lists as installed, by the name it lists them
  under. Never a path or a command line from the model: that would make this
  a way to run any executable on the machine, with arguments.

  Never an uninstaller. Start-menu shortcuts include them — "Uninstall
  Node.js" is `msiexec /x {…}` here — and the name a model asks for is the
  only thing standing between "start Node.js" and removing it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import cua_driver, targets

# How long a launched program gets to show a window before the result says it
# has started but its window is not up yet.
WINDOW_WAIT_S = 8.0
POLL_S = 0.25


@dataclass(frozen=True)
class App:
    name: str
    kind: str            # "desktop" (an .exe) or "uwp" (a packaged app)
    running: bool
    launch_path: str


class NotFound(LookupError):
    """No installed program by that name, or more than one."""


class Refused(PermissionError):
    """A program Primnox will not start."""


def is_uninstaller(name: str, launch_path: str) -> bool:
    lowered_name, lowered_path = name.lower(), launch_path.lower()
    return (lowered_name.startswith("uninstall") or " uninstall" in lowered_name
            # unins000.exe, uninstall.exe, uninst.exe, uninstaller.exe, and
            # "setup.exe /uninstall": the path says it even when the name does not.
            or "uninst" in lowered_path.replace("\\", "/").rsplit("/", 1)[-1]
            or "/uninstall" in lowered_path or "--uninstall" in lowered_path
            or ("msiexec" in lowered_path and "/x" in lowered_path))


def installed() -> list[App]:
    """Every program that can be started, uninstallers left out."""
    rows = cua_driver.call("list_apps").get("apps") or []
    found = []
    for row in rows:
        name, path = (row.get("name") or "").strip(), row.get("launch_path") or ""
        # A running process with no launcher behind it cannot be started again
        # by name, so it is not a program in the sense this module offers.
        if not name or not path or is_uninstaller(name, path):
            continue
        found.append(App(name=name, kind=row.get("kind") or "desktop",
                         running=bool(row.get("running")), launch_path=path))
    return sorted(found, key=lambda app: app.name.lower())


def find(query: str) -> list[App]:
    words = query.lower().split()
    return [app for app in installed() if all(word in app.name.lower() for word in words)]


def resolve(name: str) -> App:
    """The one installed program `name` means: an exact name, or else the only
    program whose name contains it."""
    wanted = name.strip()
    rows = cua_driver.call("list_apps").get("apps") or []
    for row in rows:
        if ((row.get("name") or "").strip().lower() == wanted.lower()
                and is_uninstaller(row.get("name") or "", row.get("launch_path") or "")):
            raise Refused(
                f"{row['name']!r} is an uninstaller. Primnox does not start "
                "uninstallers; if the user wants that program removed, they "
                "should do it themselves from Settings > Apps.")
    exact = [app for app in installed() if app.name.lower() == wanted.lower()]
    if exact:
        return exact[0]
    matches = find(wanted)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise NotFound(f"No installed program is called {wanted!r}. Call list_apps "
                       "with part of its name to see what is installed.")
    names = ", ".join(repr(app.name) for app in matches[:10])
    raise NotFound(f"{wanted!r} could mean {names}. Call launch_app again with "
                   "the exact name.")


def _registered_aumids() -> "dict[str, list[str]]":
    """Package family -> the app ids Windows registered for it, from the
    Start menu's own list (shell:AppsFolder, what Get-StartApps reads)."""
    import pythoncom
    import win32com.client

    started = False
    try:
        pythoncom.CoInitialize()
        started = True
    except pythoncom.com_error:
        pass                      # this thread already has COM, in another model
    try:
        folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
        found: "dict[str, list[str]]" = {}
        for item in folder.Items():
            path = item.Path or ""
            if "!" in path:
                found.setdefault(path.split("!", 1)[0], []).append(path)
        return found
    finally:
        if started:
            pythoncom.CoUninitialize()


def packaged_aumid(guessed: str) -> str:
    """The AUMID to start a packaged app by.

    The Cua Driver lists every packaged app as `{family}!App`, and "App" is
    only a common application id, not the id: measured on 2026-09-26, all 88
    packaged apps on this machine came back ending "!App", and Spotify's is
    "!Spotify" (Arc's "!Arc", Claude's "!Claude"). Launching Spotify failed
    with 0x80270254 and the model gave up on playing music. Windows' own list
    has the real one."""
    family = guessed.split("!", 1)[0]
    try:
        registered = _registered_aumids().get(family) or []
    except Exception:                                   # noqa: BLE001 — keep the driver's guess
        return guessed
    if not registered or guessed in registered:
        return guessed
    return registered[0]


def launch(app: App) -> list[targets.Target]:
    """Start `app` and return its windows, once they are up."""
    if app.kind == "uwp" and "\\" in app.launch_path:
        # shell:appsFolder\{PackageFamilyName}!{AppId}: the part after the
        # backslash is the AUMID, which gets the packaged process's real pid.
        answer = cua_driver.call("launch_app", aumid=packaged_aumid(app.launch_path.rsplit("\\", 1)[1]))
    else:
        answer = cua_driver.call("launch_app", launch_path=app.launch_path)

    pid = answer.get("pid")
    hwnds = {w.get("window_id") for w in answer.get("windows") or []}
    deadline = time.time() + WINDOW_WAIT_S
    while True:
        windows = [w for w in targets.enumerate_windows()
                   if w.hwnd in hwnds or (pid and w.pid == pid)]
        if windows or time.time() >= deadline:
            return windows
        time.sleep(POLL_S)
