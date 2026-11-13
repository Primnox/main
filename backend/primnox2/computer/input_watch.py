"""Watching the user's own keyboard and mouse while Primnox is in control.

Two jobs, one low-level hook thread (spec: .planning/specs/agent-presence.md):

  Hold Esc for a second and Primnox lets go of every window — the "take back
  control" of Microsoft Teams' Give Control, for an agent. A short press is
  still just Esc for whatever app has focus.

  While Primnox uses the real mouse (draw, drag_at), the user's own mouse and
  keyboard are held back, so a hand on the mouse cannot scribble into the
  drawing. Measured on 2026-09-25: a freehand scribble ended up in a test sun
  because the mouse moved while a drag held the button down; stopping at the
  first movement (the first answer) cost the drawing instead. The user asked
  for their input to be blocked for those seconds.

  Outside those seconds, a person who reaches for their own mouse (a click,
  the wheel, a real movement; takeover.py says what counts) takes control
  back at once, as holding Esc does. So while a window is under control the
  mouse hook stays in, unless Settings turns "let go when I use the mouse"
  off; input over Primnox's own windows does not count.

Windows marks input a program sent (injected) apart from input a person made,
which is what lets Primnox's own strokes through a hold and keeps its own Esc
presses from counting. Held Esc is read before anything is held back, so it
always works. The keyboard hook runs only while a window is under control; the
mouse hook only while the mouse is in use, since a low-level mouse hook sees
every movement on the machine.

Nothing here can lock a person out: a hold ends by itself after MAX_HOLD_S,
checked inside the hook on every event; Windows drops a hook whose thread
stops answering, and every hook goes with the process; and Ctrl+Alt+Del
never reaches a hook at all.
"""
from __future__ import annotations

import ctypes
import os
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from typing import Callable

from . import glow, takeover

VK_ESCAPE = 0x1B
HOLD_S = 1.0

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
WM_QUIT = 0x0012
WM_APP = 0x8000
ARM_MOUSE, DISARM_MOUSE = WM_APP + 1, WM_APP + 2
LLKHF_INJECTED, LLMHF_INJECTED = 0x10, 0x01
GA_ROOT = 2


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


# The longest a hold can last, whatever asked for it: a drawing that takes
# longer finishes with the user's input back, rather than anyone being locked
# out of their own machine by a hold that was never let go.
MAX_HOLD_S = 60.0

# Button presses and their releases, as (down, up) message pairs.
BUTTONS = {0x0201: 0x0202, 0x0204: 0x0205, 0x0207: 0x0208, 0x020B: 0x020C}
RELEASES = {up: down for down, up in BUTTONS.items()}


class InputHold:
    """The user's own mouse and keyboard, held back while Primnox uses the
    real mouse.

    Presses, movement and the wheel are held back. A release is held back only
    when its press was: a key or button that was already down when the hold
    began must still come up, or it stays down in the app after the hold.
    """

    def __init__(self, seconds: float, *, now: float) -> None:
        self.until = now + min(seconds, MAX_HOLD_S)
        self.released = False            # the user held Esc: control is theirs again
        self.held_back = 0
        self._keys: set[int] = set()
        self._buttons: set[int] = set()

    def active(self, *, injected: bool, at: float) -> bool:
        return not injected and not self.released and at < self.until

    def swallows_key(self, vk: int, *, down: bool, injected: bool, at: float) -> bool:
        if not self.active(injected=injected, at=at):
            return False
        if down:
            self._keys.add(vk)
        elif vk in self._keys:
            self._keys.discard(vk)
        else:
            return False
        self.held_back += 1
        return True

    def swallows_mouse(self, message: int, *, injected: bool, at: float) -> bool:
        if not self.active(injected=injected, at=at):
            return False
        if message in BUTTONS:
            self._buttons.add(message)
        elif message in RELEASES:
            if RELEASES[message] not in self._buttons:
                return False
            self._buttons.discard(RELEASES[message])
        self.held_back += 1
        return True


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
    def __init__(self, on_escape: Callable[[], None],
                 on_takeover: "Callable[[], None] | None" = None) -> None:
        super().__init__(daemon=True, name="primnox-input-watch")
        self.on_escape = on_escape
        self.on_takeover = on_takeover
        self.takeover = takeover.Takeover()
        # The mouse hook stays in for the whole session only when there is a
        # takeover to watch for; otherwise only while input is held.
        self.keep_mouse = on_takeover is not None and takeover.enabled()
        # This process (the backend, and the glow it draws) and its parent
        # (the app's window): input over these is the user using Primnox.
        self._own_pids = {os.getpid(), os.getppid()}
        self.hold = EscHold()
        self.input_hold: "InputHold | None" = None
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
        self._user32.WindowFromPoint.argtypes = [wintypes.POINT]
        self._user32.WindowFromPoint.restype = wintypes.HWND
        self._user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        self._user32.GetAncestor.restype = wintypes.HWND
        # Kept on the instance: a callback ctypes has handed to Windows must not
        # be collected while the hook is installed.
        self._key_proc = _HOOKPROC(self._on_key)
        self._mouse_proc = _HOOKPROC(self._on_mouse)

    def _on_key(self, code: int, wparam: int, lparam: int) -> int:
        if code >= 0:
            info = ctypes.cast(lparam, ctypes.POINTER(_KBDLLHOOKSTRUCT)).contents
            down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            injected, now = bool(info.flags & LLKHF_INJECTED), time.monotonic()
            held = self.input_hold
            # Esc first, so holding it works through a hold, and ends it.
            if self.hold.feed(info.vkCode, down=down, injected=injected, at=now):
                if held is not None:
                    held.released = True
                threading.Thread(target=self.on_escape, daemon=True).start()
            if held is not None and held.swallows_key(info.vkCode, down=down, injected=injected, at=now):
                return 1
        return self._user32.CallNextHookEx(None, code, wparam, lparam)

    def _on_mouse(self, code: int, wparam: int, lparam: int) -> int:
        held = self.input_hold
        if code >= 0:
            info = ctypes.cast(lparam, ctypes.POINTER(_MSLLHOOKSTRUCT)).contents
            injected, now = bool(info.flags & LLMHF_INJECTED), time.monotonic()
            if held is not None:
                # Movement while held is not a takeover: it was held back.
                self.takeover.reset()
                if held.swallows_mouse(wparam, injected=injected, at=now):
                    return 1
            elif (self.on_takeover is not None
                  and self.takeover.feed(wparam, info.pt.x, info.pt.y, injected=injected, at=now)):
                if self._over_own_window(info.pt):
                    self.takeover.reset()
                else:
                    threading.Thread(target=self.on_takeover, daemon=True).start()
        return self._user32.CallNextHookEx(None, code, wparam, lparam)

    def _over_own_window(self, point: wintypes.POINT) -> bool:
        """Whether the pointer is over one of Primnox's own windows. Asked only
        when a takeover fires, never per movement, to keep the hook cheap."""
        try:
            root = self._user32.GetAncestor(self._user32.WindowFromPoint(point), GA_ROOT)
            pid = wintypes.DWORD()
            self._user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
            return pid.value in self._own_pids
        except Exception:                                # pragma: no cover
            return False

    def run(self) -> None:
        user32, kernel32 = self._user32, ctypes.windll.kernel32
        self.thread_id = kernel32.GetCurrentThreadId()
        self.keyboard_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._key_proc, None, 0)
        if self.keep_mouse:
            self._mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc, None, 0)
        self.ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == ARM_MOUSE and not self._mouse_hook:
                self._mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._mouse_proc, None, 0)
            elif message.message == DISARM_MOUSE and self._mouse_hook and not self.keep_mouse:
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


def watch(on_escape: Callable[[], None], on_takeover: "Callable[[], None] | None" = None) -> None:
    """Start watching for a held Esc, and for the user taking the mouse back
    when `on_takeover` is given. Idempotent; a window handed over again starts
    the takeover watch afresh."""
    global _watcher
    with _lock:
        if _watcher is not None and _watcher.is_alive():
            _watcher.on_escape = on_escape
            _watcher.on_takeover = on_takeover
            _watcher.takeover.reset()
            return
        _watcher = _Watcher(on_escape, on_takeover)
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
def holding_input(seconds: float = MAX_HOLD_S):
    """While Primnox uses the real mouse: the user's own mouse and keyboard
    are held back for at most `seconds` (and never past MAX_HOLD_S). Yields
    the InputHold, whose `released` says the user held Esc; None when no
    window is under control, since then nothing watches. The screen's glow
    brightens and says so for as long as it lasts."""
    with glow.borrowing():
        watcher = _watcher
        if watcher is None:
            yield None
            return
        held = InputHold(seconds, now=time.monotonic())
        watcher.input_hold = held
        watcher.post(ARM_MOUSE)
        try:
            yield held
        finally:
            watcher.input_hold = None
            watcher.post(DISARM_MOUSE)
