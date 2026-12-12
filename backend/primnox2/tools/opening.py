"""Opening something for the user to see: a web page, a folder, a document.

"search youtube for lofi hip hop", "open my screenshots folder" — the request
is for something on screen, in the app the user already uses for it. Before
this there was no way to do that directly. Measured on 2026-09-26 with
Ornith-1.5 9B: asked to search YouTube, it read the results page as text with
fetch_url, found nothing (the page builds its list in the browser), and told
the user YouTube blocks automated requests. Asked for the Screenshots folder,
it found the folder with list_folder, started a bare File Explorer, and had to
click its way to the folder.

The same bounds as the rest of Primnox's reach into the user's machine:

  A web address must be http or https; nothing else a browser would hand to
  another program (mailto:, file:, custom app protocols).

  A folder or document must be inside the six known folders, by the same rule
  and the same code as list_folder and change_files (tools/files.py).

  A document must not be something that runs: no programs, scripts,
  installers or shortcuts — "open" must never mean "execute".

  Asked every time, like launch_app: it puts something in front of the user
  and, for a web page, loads it in a browser that is signed in as them.
"""
from __future__ import annotations

import os
import pathlib
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from ..computer import targets
from . import files
from .registry import HIGH, ToolContext, ToolSpec, register

# Extensions Windows runs rather than shows. `.url` and `.lnk` point
# somewhere else, which is the same thing one step removed.
RUNS = frozenset({
    ".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
    ".msi", ".msp", ".msix", ".appx", ".appinstaller", ".scr", ".hta", ".cpl", ".reg", ".jar",
    ".py", ".pyw", ".lnk", ".url", ".appref-ms", ".application", ".gadget", ".inf", ".sys", ".dll",
    # More Windows types that run, point elsewhere, or mount something that does.
    ".pif", ".scf", ".msc", ".chm", ".ws", ".wsc", ".sct", ".vb", ".psc1", ".psd1", ".ps1xml",
    ".settingcontent-ms", ".library-ms", ".search-ms", ".searchconnector-ms", ".website", ".diagcab",
    ".xll", ".xbap", ".mst", ".mde", ".ade", ".adp", ".ins", ".isp", ".shb", ".shs",
    ".vhd", ".vhdx", ".iso", ".img", ".theme", ".themepack",
    # macOS and Linux.
    ".app", ".command", ".tool", ".pkg", ".mpkg", ".dmg", ".terminal", ".workflow", ".scpt",
    ".sh", ".bash", ".zsh", ".run", ".bin", ".desktop", ".appimage", ".deb", ".rpm", ".flatpakref",
})
# How long a folder window gets to appear before the result says it is coming.
WINDOW_WAIT_S = 6.0
POLL_S = 0.25


class Refused(ValueError):
    """Not something open_item will open."""


def _web(text: str) -> "str | None":
    parts = urlsplit(text)
    if parts.scheme.lower() in ("http", "https"):
        if not parts.netloc:
            raise Refused(f"{text!r} is not a complete web address.")
        return text
    if parts.scheme and len(parts.scheme) > 1:
        # "C:\..." parses as scheme "c"; anything longer is a protocol.
        raise Refused(f"Only http and https addresses can be opened, not {parts.scheme}: links.")
    return None


def resolve(text: str) -> "tuple[str, str, str]":
    """(kind, what to open, how the user reads it) for `text`."""
    wanted = (text or "").strip()
    if not wanted:
        raise Refused("Say what to open: a web address, or a folder or file in Documents, Desktop, "
                      "Downloads, Pictures, Music or Videos.")
    url = _web(wanted)
    if url:
        return "web", url, url
    try:
        path, _root = files.resolve(wanted)
    except files.Refused:
        raise Refused(f"{wanted!r} is outside the folders Primnox can open: Desktop, Documents, "
                      "Downloads, Pictures, Music and Videos.") from None
    shown = files.shown(path)
    if not path.exists():
        raise Refused(f"{shown} does not exist. list_folder shows what is there.")
    if path.is_dir():
        return "folder", str(path), shown
    # Windows drops trailing dots and spaces when it opens a name, so
    # "setup.exe." runs setup.exe; judge the name the way Windows will.
    if pathlib.PurePath(path.name.rstrip(". ")).suffix.lower() in RUNS:
        raise Refused(f"{shown} is a program or shortcut. open_item only opens pages, folders and "
                      "documents; starting programs is launch_app's job, and it asks first.")
    return "file", str(path), shown


def _folder_window(path: str, before: "set[int]") -> "targets.Target | None":
    name = Path(path).name.lower()
    deadline = time.time() + WINDOW_WAIT_S
    while time.time() < deadline:
        for window in targets.enumerate_windows():
            if (window.hwnd not in before and window.process.lower() == "explorer.exe"
                    and window.title.lower().startswith(name)):
                return window
        time.sleep(POLL_S)
    return None


def _open_item(args: dict, ctx: ToolContext) -> dict:
    try:
        kind, target, shown = resolve(args.get("target") or "")
    except Refused as exc:
        return {"status": "error", "summary": str(exc), "output": str(exc)}
    before = {w.hwnd for w in targets.enumerate_windows()} if kind == "folder" else set()
    try:
        os.startfile(target)
    except OSError as exc:
        return {"status": "error", "summary": f"{shown} could not be opened: {exc.strerror or exc}",
                "output": f"Windows could not open {shown}: {exc.strerror or exc}"}
    if kind == "web":
        return {"status": "success", "summary": f"opened {shown} in the default browser",
                "output": f"Opened {shown} in the user's default browser, in a new tab. The user can see "
                          "it now. To read or work in the page, find the browser with list_windows and "
                          "control it."}
    if kind == "folder":
        window = _folder_window(target, before)
        where = (f"\n{window.handle}  {window.label()}\n\nTo work in it, call control_window with that handle."
                 if window else "\nIts window has not appeared yet; list_windows will show it in a moment.")
        return {"status": "success", "summary": f"opened {shown} in File Explorer",
                "output": f"Opened {shown} in File Explorer.{where}"}
    return {"status": "success", "summary": f"opened {shown}",
            "output": f"Opened {shown} in the program Windows uses for it."}


def _describe(args: dict) -> str:
    try:
        kind, _, shown = resolve(args.get("target") or "")
    except Refused as exc:
        return f"Primnox asked to open {args.get('target')!r}. {exc} It will be refused either way."
    return {"web": f"Open {shown} in your browser? It opens as a new tab.",
            "folder": f"Open {shown} in File Explorer?",
            "file": f"Open {shown} in the program Windows uses for it?"}[kind]


def _available() -> bool:
    return sys.platform == "win32" and files.available()


register(ToolSpec(
    name="open_item",
    description=("Open something for the user to see: a web address in their browser (a search too — "
                 "e.g. https://www.youtube.com/results?search_query=lofi+hip+hop), or a folder or document "
                 "from Documents, Desktop, Downloads, Pictures, Music or Videos in its usual app. Use it when "
                 "the user wants to see or use the thing — fetch_url only reads a page's text for you."),
    parameters={"target": {
        "type": "string", "required": True,
        "description": "An http(s) address, or a path such as 'Pictures/Screenshots' or 'Documents/report.pdf'."}},
    danger=HIGH,
    always_ask=True,
    available=_available,
    prompt=_describe,
    handler=_open_item,
))
