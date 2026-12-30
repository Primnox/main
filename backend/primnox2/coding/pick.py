"""The window a folder is chosen in.

Windows' own, asked for directly. Until 2026-12-28 it was tkinter's, in a second Python started with `sys.executable`:
in the installed app that is the app itself, so choosing a folder started another engine, read nothing back, and was
taken for Cancel. Nobody who had installed Primnox could open a folder in Code. (tkinter isn't in the build either.)
"""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
import time

from ..child_env import child_env

TITLE = "Choose a project folder for Primnox"
TIMEOUT_S = 600


class CouldNotAsk(RuntimeError):
    """The window didn't open. Not the same as Cancel, so it is said."""


def choose_folder() -> "str | None":
    """The folder chosen, or None when the person cancels. Waits for them, so never on the event loop."""
    return _windows() if sys.platform == "win32" else _tk()


# ── Windows ──────────────────────────────────────────────────────────────────
_CANCELLED = 0x800704C7
_PICK_FOLDERS, _REAL_FOLDERS, _MUST_EXIST = 0x20, 0x40, 0x800
# Where each call stands in the interfaces (shobjidl_core.h): IFileOpenDialog, then IShellItem.
_RELEASE, _SHOW, _SET_OPTIONS, _GET_OPTIONS, _SET_TITLE, _GET_RESULT = 2, 3, 9, 10, 17, 20
_DISPLAY_NAME, _AS_PATH = 5, 0x80058000


def _windows() -> "str | None":
    """Owned by the window that was just pressed: without an owner it opened behind the app that asked for it.

    When that window closes as this one opens, Windows closes this one too and calls it Cancel, or refuses to open it. So
    if the owner is gone and nobody can have pressed anything yet, it is asked again, of nobody (2026-12-28)."""
    owner, began = _in_front(), time.monotonic()
    try:
        chosen = _ask(owner)
    except CouldNotAsk:
        if not owner or _still_there(owner):
            raise
    else:
        if chosen or not owner or _still_there(owner) or time.monotonic() - began > 1:
            return chosen
    return _ask(None)


def _in_front() -> "int | None":
    import ctypes
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = ctypes.c_void_p
    return user.GetForegroundWindow()


def _still_there(window: int) -> bool:
    import ctypes
    user = ctypes.WinDLL("user32")
    user.IsWindow.argtypes = [ctypes.c_void_p]
    return bool(user.IsWindow(window))


# How long the thread of a window stays after it has closed.
_SETTLES_S = 20


def _ask(owner: "int | None") -> "str | None":
    """In a thread that outlives the window. Windows still looks through folders behind it when it has closed, and calls back to the
    thread that opened it: that one was gone, and the whole engine crashed with it (on a real Windows, 2026-12-30)."""
    answer: "queue.SimpleQueue" = queue.SimpleQueue()
    threading.Thread(target=_ask_and_stay, args=(owner, answer), name="folder window", daemon=True).start()
    got = answer.get()
    if isinstance(got, BaseException):
        raise got
    return got


def _ask_and_stay(owner: "int | None", answer: "queue.SimpleQueue") -> None:
    try:
        import ctypes
        ole = ctypes.WinDLL("ole32")
        # Its own apartment for this thread, closed again below: the window needs a single-threaded one.
        started = ole.CoInitializeEx(None, 0x2 | 0x4) & 0xFFFFFFFF
        got = _show(owner)
    except BaseException as exc:  # noqa: BLE001 - raised again where it was asked
        answer.put(exc)
        return
    answer.put(got)
    _listen(_SETTLES_S)
    if not started & 0x80000000:
        ole.CoUninitialize()


def _listen(seconds: float) -> None:
    """Answers what Windows sends to this thread."""
    import ctypes
    from ctypes import wintypes
    user, message = ctypes.WinDLL("user32"), wintypes.MSG()
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            user.TranslateMessage(ctypes.byref(message))
            user.DispatchMessageW(ctypes.byref(message))
        time.sleep(0.05)


def _show(owner: "int | None") -> "str | None":
    import ctypes
    from ctypes import HRESULT, POINTER, WINFUNCTYPE, byref, c_uint32, c_void_p, c_wchar_p

    class Guid(ctypes.Structure):
        _fields_ = [("a", c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

    def guid(text: str) -> Guid:
        made = Guid()
        ole.CLSIDFromString(c_wchar_p(text), byref(made))
        return made

    def call(thing: c_void_p, place: int, *types_and_values) -> int:
        """Method number `place` of a COM object. Returns its HRESULT, unsigned."""
        types, values = types_and_values[::2], types_and_values[1::2]
        table = ctypes.cast(thing, POINTER(POINTER(c_void_p))).contents
        return WINFUNCTYPE(ctypes.c_long, c_void_p, *types)(table[place])(thing, *values) & 0xFFFFFFFF

    def must(result: int) -> None:
        if result & 0x80000000:
            raise CouldNotAsk(f"Windows couldn't open the window for choosing a folder (0x{result:08X}).")

    ole = ctypes.WinDLL("ole32")
    ole.CoTaskMemFree.argtypes = [c_void_p]
    ole.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_uint32, c_void_p, c_void_p]
    ole.CoCreateInstance.restype = HRESULT

    dialog, item, path = c_void_p(), c_void_p(), c_void_p()
    try:
        try:
            ole.CoCreateInstance(byref(guid("{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}")), None, 1,
                                 byref(guid("{D57C7288-D4AD-4768-BE02-9D969532D960}")), byref(dialog))
        except OSError as exc:
            raise CouldNotAsk("Windows couldn't open the window for choosing a folder.") from exc
        options = c_uint32()
        must(call(dialog, _GET_OPTIONS, POINTER(c_uint32), byref(options)))
        must(call(dialog, _SET_OPTIONS, c_uint32, options.value | _PICK_FOLDERS | _REAL_FOLDERS | _MUST_EXIST))
        must(call(dialog, _SET_TITLE, c_wchar_p, TITLE))
        shown = call(dialog, _SHOW, c_void_p, owner)
        if shown == _CANCELLED:
            return None
        must(shown)
        must(call(dialog, _GET_RESULT, POINTER(c_void_p), byref(item)))
        must(call(item, _DISPLAY_NAME, c_uint32, _AS_PATH, POINTER(c_void_p), byref(path)))
        return ctypes.wstring_at(path)
    finally:
        if path:
            ole.CoTaskMemFree(path)
        for thing in (item, dialog):
            if thing:
                call(thing, _RELEASE)


# ── Linux and macOS, from the source ─────────────────────────────────────────
# In a process of its own: a toolkit wants a main thread, and this is a server's worker.
_TK = (
    "import sys, tkinter as tk\n"
    "from tkinter import filedialog\n"
    "root = tk.Tk(); root.withdraw(); root.attributes('-topmost', True)\n"
    "print(filedialog.askdirectory(title=sys.argv[1], mustexist=True) or '')\n"
)


def _tk() -> "str | None":
    from ..sandbox import interpreter
    try:
        done = subprocess.run([interpreter.python_executable(), "-I", "-c", _TK, TITLE], capture_output=True, text=True, timeout=TIMEOUT_S,
                              env=child_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return None
    except (OSError, interpreter.NoInterpreter) as exc:
        raise CouldNotAsk("Primnox couldn't open a window for choosing a folder.") from exc
    if done.returncode:
        raise CouldNotAsk("Primnox couldn't open a window for choosing a folder.")
    return done.stdout.strip() or None
