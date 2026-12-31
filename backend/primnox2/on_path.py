"""`primnox` in any terminal: its folder on the person's own PATH, put there by the installer and taken away by the uninstaller.

    primnox --on-path add | remove           (frontend/src-tauri/windows/hooks.nsh)

Not done by the installer itself: NSIS cuts a string off at a fixed length, and a long PATH written back by it is a PATH that has lost
its end. Nor with Python's or PowerShell's plain way, which writes %USERPROFILE% back as what it stands for today. The value is read as it
is written and goes back as the kind it was.

Somebody who takes it out again keeps it out: the next update sees that it was put there once, and leaves it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_OURS, _MARK = r"Software\Primnox", "OnPath"


def folder() -> str:
    return str(Path(sys.executable).resolve().parent)


def _same(a: str, b: str) -> bool:
    def norm(p: str) -> str:
        return os.path.expandvars(p.strip().strip('"')).replace("/", "\\").rstrip("\\").lower()
    return norm(a) == norm(b)


def _tell_windows() -> None:
    """A terminal opened from now on has it; without this only after signing in again."""
    try:
        import ctypes
        from ctypes import wintypes
        # A user32 of its own: `ctypes.windll` is everybody's, and another library had told it that this takes numbers only.
        send = ctypes.WinDLL("user32").SendMessageTimeoutW
        send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR, wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
        send(0xFFFF, 0x001A, 0, "Environment", 0x0002, 3000, None)
    except (AttributeError, ImportError, OSError):
        pass


def change(what: str, where: "str | None" = None, reg=None) -> bool:
    """True if the PATH is another one now."""
    if reg is None:
        import winreg as reg
    where = where or folder()
    with reg.CreateKey(reg.HKEY_CURRENT_USER, "Environment") as env, reg.CreateKey(reg.HKEY_CURRENT_USER, _OURS) as ours:
        try:
            path, kind = reg.QueryValueEx(env, "Path")
        except FileNotFoundError:
            path, kind = "", reg.REG_EXPAND_SZ
        if not isinstance(path, str) or kind not in (reg.REG_SZ, reg.REG_EXPAND_SZ):
            return False                                    # not a PATH as Windows writes one: hands off
        try:
            before = reg.QueryValueEx(ours, _MARK)[0]
        except FileNotFoundError:
            before = ""
        parts = [p for p in path.split(";") if p.strip()]
        there = any(_same(p, where) for p in parts)
        if what == "remove":
            left = [p for p in parts if not _same(p, where)]
            if there:
                reg.SetValueEx(env, "Path", 0, kind, ";".join(left))
            if before:
                reg.DeleteValue(ours, _MARK)
            changed = there
        else:
            # Moved to another folder: the old one goes. There before and gone since: the person took it out.
            stale = bool(before) and not _same(before, where) and any(_same(p, before) for p in parts)
            if there or (before and not stale and not any(_same(p, before) for p in parts)):
                changed = False
            else:
                reg.SetValueEx(env, "Path", 0, kind, ";".join([p for p in parts if not (stale and _same(p, before))] + [where]))
                changed = True
            if not before or stale:
                reg.SetValueEx(ours, _MARK, 0, reg.REG_SZ, where)
    if changed:
        _tell_windows()
    return changed


def main(argv: list[str]) -> int:
    if os.name != "nt" or argv[:1] not in (["add"], ["remove"]):
        return 2
    try:
        change(argv[0])
    except OSError as exc:
        print(f"The PATH could not be changed: {exc.strerror}", file=sys.stderr)
        return 1
    return 0
