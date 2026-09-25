"""Watching the user's own keyboard and mouse while Primnox is in control.

Two jobs, one low-level hook thread (spec: .planning/specs/agent-presence.md):

  Hold Esc for a second and Primnox lets go of every window — the "take back
  control" of Microsoft Teams' Give Control, for an agent. A short press is
  still just Esc for whatever app has focus: the hook watches and never
  swallows a key.

  While a drawing borrows the real mouse, the user's own movement stops it.
  Measured on 2026-09-25: a freehand scribble ended up in a test sun because
  the mouse moved while the drag held the button down.

Windows marks input a program sent (injected) apart from input a person made,
which is what keeps Primnox's own Esc presses and drag strokes from counting.
The keyboard hook runs only while a window is under control; the mouse hook
only while a drawing is in progress, since a low-level mouse hook sees every
movement on the machine.
"""
from __future__ import annotations

import ctypes
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from typing import Callable

from . import glow

VK_ESCAPE = 0x1B
HOLD_S = 1.0

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
WM_QUIT = 0x0012
WM_APP = 0x8000
ARM_MOUSE, DISARM_MOUSE = WM_APP + 1, WM_APP + 2
LLKHF_INJECTED, LLMHF_INJECTED = 0x10, 0x01


class EscHold:
    """Fires once when a person has held Esc for `threshold_s`."""

    def __init__(self, threshold_s: float = HOLD_S) -> None:
        self.threshold_s = threshold_s
        self._since: "float | None" = None
        self._fired = False

    def feed(self, vk: int, *, down: bool, injected: bool, at: float) -> bool:
        if vk != VK_ESCAPE or injected:
            return False
        if not down:
            self._since, self._fired = None, False
            return False
        if self._since is None:
            self._since = at
        if not self._fired and at - self._since >= self.threshold_s:
            self._fired = True
            return True
        return False


class MouseGuard:
    """Tripped by the first mouse input a person makes while it is armed."""

    def __init__(self) -> None:
        self.tripped = False

    def feed(self, *, injected: bool) -> None:
        if not injected:
            self.tripped = True


class _KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


_HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)


class _Watcher(threading.Thread):
    def __init__(self, on_escape: Callable[[], None]) -> None:
        super().__init__(daemon=True, name="primnox-input-watch")
        self.on_escape = on_escape
        self.hold = EscHold()
        self.guard: "MouseGuard | None" = None
        self.thread_id = 0
        self.keyboard_hook = None
        self._mouse_hook = None
        self.ready = threading.Event()
        self._user32 = ctypes.windll.user32
        self._user32.SetWindowsHookExW.restype = ctypes.c_void_p
        self._user32.SetWindowsHookExW.argtypes = [ctypes.c_int, _HOOKPROC, wintypes.HINSTANCE,
                                                   wintypes.DWORD]
        self._user32.CallNextHookEx.restype = ctypes.c_ssize_t
        self._user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM,
                                                wintypes.LPARAM]
        self._user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
        # Kept on the instance: a callback ctypes has handed to Windows must not
        # be collected while the hook is installed.
        self._key_proc = _HOOKPROC(self._on_key)
        self._mouse_proc = _HOOKPROC(self._on_mouse)

    def _on_key(self, code: int, wparam: int, lparam: int) -> int:
        if code >= 0:
            info = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
            down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            if self.hold.feed(info.vkCode, down=down, injected=bool(info.flags & LLKHF_INJECTED),
                              at=time.monotonic()):
                threading.Thread(target=self.on_escape, daemon=True).start()
        return self._user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_mouse(self, code: int, wparam: int, lparam: int) -> int:
        if code >= 0 and self.guard is not None:
            info = ctypes.cast(lparam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
            self.guard.feed(injected=bool(info.flags & LLMHF_INJECTED))
        return self._user32.CallNextHookEx(None, code, wparam, lparam)

    def run(self) -> None:
        user32, kernel32 = self._user32, ctypes.windll.kernel32
        self.thread_id = kernel32.GetCurrentThreadId()
        self.keyboard_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._key_proc, None, 0)
        self.ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == ARM_MOUSE and not self._mouse_hook:
                self._mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc, None, 0)
            elif message.message == DISARM_MOUSE and self._mouse_hook:
                user32.UnhookWindowsHookEx(self._mouse_hook)
                self._mouse_hook = None
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
        if self._mouse_hook:
            user32.UnhookWindowsHookEx(self._mouse_hook)
        if self.keyboard_hook:
            user32.UnhookWindowsHookEx(self.keyboard_hook)
        self.keyboard_hook = None

    def post(self, message: int) -> None:
        if self.thread_id:
            self._user32.PostThreadMessageW(self.thread_id, message, 0, 0)


_lock = threading.Lock()
_watcher: "_Watcher | None" = None


def watch(on_escape: Callable[[], None]) -> None:
    """Start watching for a held Esc. Idempotent."""
    global _watcher
    with _lock:
        if _watcher is not None and _watcher.is_alive():
            _watcher.on_escape = on_escape
            return
        _watcher = _Watcher(on_escape)
        _watcher.start()
    _watcher.ready.wait(timeout=3.0)


def unwatch() -> None:
    """Stop watching: no window is under control."""
    global _watcher
    with _lock:
        watcher, _watcher = _watcher, None
    if watcher is not None:
        watcher.post(WM_QUIT)
        watcher.join(timeout=3.0)


def watching() -> bool:
    return _watcher is not None and _watcher.is_alive() and bool(_watcher.keyboard_hook)


@contextmanager
def mouse_guard():
    """While a drawing holds the real mouse: yields a MouseGuard the user's
    own movement trips. Without a running watcher it never trips. The screen's
    glow brightens and says so for as long as it is held."""
    guard = MouseGuard()
    watcher = _watcher
    with glow.borrowing():
        if watcher is None:
            yield guard
            return
        watcher.guard = guard
        watcher.post(ARM_MOUSE)
        try:
            yield guard
        finally:
            watcher.post(DISARM_MOUSE)
            watcher.guard = None
