"""The screen's edges glow while Primnox is in control.

The Microsoft Teams "Give control" picture, for an agent: the `cua.default`
cursor says WHERE Primnox is working, and this says THAT it is — on every
monitor, for as long as any window is under control, and gone the moment
control ends (.planning/specs/agent-presence.md).

Four strips per monitor, fading inward from the edge, in a periwinkle / indigo
/ cyan gradient that flows around the screen and breathes:

  working            flowing and breathing
  awaiting the user  steady — an approval card or a question is waiting
  mouse borrowed     brighter, with "Primnox is using your mouse · hold Esc
                     to stop" at the top of each screen
  ended              fades out, and the windows are destroyed

When Windows is set not to show animations, every state is steady.

The strips are the pointer's kind of window (`pointer.py` explains the three
styles that make it impossible for them to take a click or the focus), with no
title, so the window list the model reads never offers them.

The flow costs no drawing. Each strip's bitmap is drawn once, one gradient
period longer than the strip, and every frame UpdateLayeredWindow is told to
show it from a different offset; the breathing is the call's constant alpha.
"""
from __future__ import annotations

import ctypes
import logging
import math
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from typing import Callable

from PIL import Image, ImageChops, ImageDraw

from . import pointer
from .pointer import (AC_SRC_ALPHA, AC_SRC_OVER, BITMAPINFO, BITMAPINFOHEADER, BLENDFUNCTION,
                      HWND_TOPMOST, SW_HIDE, SW_SHOWNOACTIVATE, SWP_NOACTIVATE, SWP_NOMOVE,
                      SWP_NOSIZE, ULW_ALPHA, WNDCLASS, WNDPROC, WS_EX_LAYERED, WS_EX_NOACTIVATE,
                      WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_TRANSPARENT, WS_POPUP, gdi32,
                      kernel32, user32)

logger = logging.getLogger(__name__)

OFF, WORKING, WAITING, BORROWED = "off", "working", "waiting", "borrowed"

# The Primnox mark's periwinkle (brand ramp step 120), the indigo pointer.py
# paints with, and a cyan to lift it — in order around the screen.
PERIWINKLE = (0x8E, 0x95, 0xE1)
INDIGO = (0x63, 0x66, 0xF1)
CYAN = (0x5E, 0xD2, 0xEE)
STOPS = (PERIWINKLE, INDIGO, CYAN)

THICKNESS = 40                   # how far the glow reaches in from each edge
PERIOD = 1000                    # the gradient repeats about this often, in pixels
FLOW_PX_S = 70.0                 # how fast it travels round the screen
BREATH_S = 3.2                   # one breath
BREATH_LOW = 0.62                # the dimmest point of a breath, as a share of full
FADE_S = 0.35
FPS = 30
CHECK_S = 0.5                    # how often "is anything still under control?" is asked
TOPMOST_S = 2.0                  # the taskbar can rise above a topmost window when clicked

LABEL = "Primnox is using your mouse and keyboard · hold Esc to stop"
LABEL_INK = (0x0B, 0x0B, 0x0D)   # on the periwinkle: 7.06:1
LABEL_PX = 13
LABEL_TOP = 12

SPI_GETCLIENTAREAANIMATION = 0x1042


# ── What to show ────────────────────────────────────────────────────────────

def state_for(*, controlling: bool, waiting: bool, borrowed: bool) -> str:
    """Borrowing the mouse outranks waiting: a drawing under way is the thing
    the user most needs to know about."""
    if not controlling:
        return OFF
    if borrowed:
        return BORROWED
    if waiting:
        return WAITING
    return WORKING


@dataclass(frozen=True)
class Look:
    alpha: int                   # full strength, 0-255
    flowing: bool
    breathing: bool
    labelled: bool
    flow_speed: float = 1.0


def look_for(state: str, *, reduced_motion: bool) -> "Look | None":
    if state == OFF:
        return None
    if state == BORROWED:
        look = Look(alpha=255, flowing=True, breathing=False, labelled=True, flow_speed=2.0)
    elif state == WAITING:
        look = Look(alpha=165, flowing=False, breathing=False, labelled=False)
    else:
        look = Look(alpha=215, flowing=True, breathing=True, labelled=False)
    if reduced_motion:
        look = Look(alpha=look.alpha, flowing=False, breathing=False, labelled=look.labelled)
    return look


def level(look: Look, t: float) -> int:
    """The strength at time t: a slow breath, or steady."""
    if not look.breathing:
        return look.alpha
    breath = 0.5 - 0.5 * math.cos(2 * math.pi * t / BREATH_S)
    return round(look.alpha * (BREATH_LOW + (1 - BREATH_LOW) * breath))


def travelled(look: Look, t: float) -> float:
    """How far the gradient has flowed round the screen by time t, in pixels."""
    return t * FLOW_PX_S * look.flow_speed if look.flowing else 0.0


def reduced_motion() -> bool:
    """Windows' "Show animations in Windows", which is the switch people use."""
    enabled = wintypes.BOOL(True)
    if not user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(enabled), 0):
        return False
    return not enabled.value


# ── Geometry ────────────────────────────────────────────────────────────────

def _smooth(a: float) -> float:
    return a * a * (3 - 2 * a)


def gradient(s: float, period: int) -> tuple[int, int, int]:
    """The colour at perimeter position s, repeating every `period` pixels."""
    at = (s % period) / period * len(STOPS)
    first = int(at) % len(STOPS)
    second = (first + 1) % len(STOPS)
    mix = _smooth(at - int(at))
    return tuple(round(STOPS[first][c] + (STOPS[second][c] - STOPS[first][c]) * mix)
                 for c in range(3))


@dataclass(frozen=True)
class Strip:
    """One edge of one monitor.

    Positions along the edge map onto one clockwise path round the monitor —
    along the top, down the right, back along the bottom, up the left — so
    the gradient flows round the corners unbroken: pixel i of the strip is at
    `base + direction * i` on that path.
    """
    edge: str                    # "top", "right", "bottom", "left"
    left: int
    top: int
    width: int
    height: int
    base: int
    direction: int
    period: int

    @property
    def length(self) -> int:
        return self.width if self.edge in ("top", "bottom") else self.height

    def offset(self, flowed: float) -> int:
        """Where in the bitmap to start showing, once the gradient has flowed
        `flowed` pixels clockwise: pixel i shows path position
        `base + direction * i - flowed`."""
        return round(-self.direction * flowed) % self.period

    def colour_at(self, i: int, flowed: float) -> tuple[int, int, int]:
        """The colour pixel i of the strip shows, the way the window shows it."""
        return gradient(self.base + self.direction * (i + self.offset(flowed)), self.period)


def strips(rect: tuple[int, int, int, int], thickness: int = THICKNESS) -> list[Strip]:
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    perimeter = 2 * (width + height)
    period = max(1, round(perimeter / max(1, round(perimeter / PERIOD))))
    return [
        Strip("top", left, top, width, thickness, 0, 1, period),
        Strip("right", right - thickness, top, thickness, height, width, 1, period),
        Strip("bottom", left, bottom - thickness, width, thickness, 2 * width + height - 1, -1, period),
        Strip("left", left, top, thickness, height, 2 * width + 2 * height - 1, -1, period),
    ]


def _fade(distance: int, thickness: int) -> int:
    """Strongest at the screen's edge, gone by `thickness` pixels in."""
    return round(255 * (1 - distance / thickness) ** 2.2)


def render(strip: Strip) -> Image.Image:
    """The strip's bitmap: one gradient period longer than the strip itself,
    so any flow offset still has a full strip of pixels to show."""
    thickness = strip.height if strip.edge in ("top", "bottom") else strip.width
    count = strip.length + strip.period
    colours = [gradient(strip.base + strip.direction * i, strip.period) for i in range(count)]
    alphas = [_fade(d, thickness) for d in range(thickness)]
    if strip.edge in ("bottom", "right"):
        alphas.reverse()                       # the screen's edge is the far side

    row = Image.new("RGB", (count, 1))
    row.putdata(colours)
    ramp = Image.new("L", (1, thickness))
    ramp.putdata(alphas)
    rgb = row.resize((count, thickness), Image.Resampling.NEAREST)
    alpha = ramp.resize((count, thickness), Image.Resampling.NEAREST)
    image = Image.merge("RGBA", (*rgb.split(), alpha))
    if strip.edge in ("left", "right"):
        image = image.transpose(Image.Transpose.TRANSPOSE)
    return image


def render_label(text: str = LABEL) -> Image.Image:
    s = pointer.SUPERSAMPLE
    font = pointer._font(LABEL_PX * s)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    padding, height = 14 * s, 30 * s
    width = int(probe.textlength(text, font=font)) + 2 * padding
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, width - 1, height - 1], radius=height // 2, fill=(*PERIWINKLE, 245))
    draw.text((width // 2, height // 2), text, font=font, fill=(*LABEL_INK, 255), anchor="mm")
    return (image.convert("RGBa")
            .resize((width // s, height // s), Image.Resampling.LANCZOS)
            .convert("RGBA"))


# ── Windows ─────────────────────────────────────────────────────────────────

CLASS_NAME = "PrimnoxGlow"
_class_proc = None


def _register_class(instance) -> None:
    global _class_proc
    if _class_proc is not None:
        return

    def proc(hwnd, message, wparam, lparam):
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)

    _class_proc = WNDPROC(proc)                  # kept alive; a collected wndproc crashes
    cls = WNDCLASS()
    cls.lpfnWndProc = _class_proc
    cls.hInstance = instance
    cls.lpszClassName = CLASS_NAME
    user32.RegisterClassW(ctypes.byref(cls))


class _Layer:
    """One layered window and the bitmap it shows, which may be larger than
    the window: `show` picks which part."""

    def __init__(self, image: Image.Image, left: int, top: int, width: int, height: int) -> None:
        self.left, self.top, self.width, self.height = left, top, width, height
        self.dc = self.bitmap = self.previous = None
        instance = kernel32.GetModuleHandleW(None)
        _register_class(instance)
        # No title: the window list the model reads skips untitled windows.
        self.hwnd = user32.CreateWindowExW(
            WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
            CLASS_NAME, "", WS_POPUP, left, top, width, height, None, None, instance, None)
        if not self.hwnd:
            raise OSError("could not create a glow window")
        self._load(image)

    def _load(self, image: Image.Image) -> None:
        # Premultiplied BGRA, bottom-up — see pointer._build_surface for why each.
        red, green, blue, alpha = image.split()
        premultiplied = Image.merge("RGBA", (ImageChops.multiply(red, alpha),
                                             ImageChops.multiply(green, alpha),
                                             ImageChops.multiply(blue, alpha), alpha))
        raw = premultiplied.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
        self.dc = gdi32.CreateCompatibleDC(None)
        info = BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        info.bmiHeader.biWidth, info.bmiHeader.biHeight = image.width, image.height
        info.bmiHeader.biPlanes, info.bmiHeader.biBitCount = 1, 32
        bits = ctypes.c_void_p()
        self.bitmap = gdi32.CreateDIBSection(self.dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        if not self.bitmap:
            raise OSError("could not allocate a glow bitmap")
        self.previous = gdi32.SelectObject(self.dc, self.bitmap)
        ctypes.memmove(bits, raw, len(raw))

    def show(self, alpha: int, source: tuple[int, int] = (0, 0)) -> None:
        if alpha <= 0:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            return
        user32.UpdateLayeredWindow(
            self.hwnd, None, ctypes.byref(wintypes.POINT(self.left, self.top)),
            ctypes.byref(wintypes.SIZE(self.width, self.height)), self.dc,
            ctypes.byref(wintypes.POINT(*source)), 0,
            ctypes.byref(BLENDFUNCTION(AC_SRC_OVER, 0, min(255, alpha), AC_SRC_ALPHA)), ULW_ALPHA)
        if not user32.IsWindowVisible(self.hwnd):
            user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)

    def raise_to_top(self) -> None:
        user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)

    def destroy(self) -> None:
        if self.dc:
            if self.previous:
                gdi32.SelectObject(self.dc, self.previous)
            if self.bitmap:
                gdi32.DeleteObject(self.bitmap)
            gdi32.DeleteDC(self.dc)
        self.dc = self.bitmap = self.previous = None
        if self.hwnd:
            user32.DestroyWindow(self.hwnd)
            self.hwnd = 0


def monitors() -> list[tuple[int, int, int, int]]:
    import win32api
    return [tuple(rect) for _, _, rect in win32api.EnumDisplayMonitors()]


class _Screens:
    """The strips and labels for every monitor, built on the glow's thread."""

    def __init__(self, rects: list[tuple[int, int, int, int]]) -> None:
        self.rects = rects
        self.edges: list[tuple[Strip, _Layer]] = []
        self.labels: list[_Layer] = []
        self._shown: "tuple | None" = None
        label = render_label()
        try:
            for rect in rects:
                for strip in strips(rect):
                    self.edges.append((strip, _Layer(render(strip), strip.left, strip.top,
                                                     strip.width, strip.height)))
                centre = (rect[0] + rect[2]) // 2
                self.labels.append(_Layer(label, centre - label.width // 2, rect[1] + LABEL_TOP,
                                          label.width, label.height))
        except Exception:
            self.destroy()
            raise

    def show(self, look: Look, strength: float, t: float) -> None:
        alpha = round(level(look, t) * strength)
        flowed = travelled(look, t)
        # A steady glow — every state, when Windows is asked for less motion —
        # would otherwise re-send the same five bitmaps ten times a second.
        frame = (alpha, round(flowed), look.labelled, strength)
        if frame == self._shown:
            return
        self._shown = frame
        for strip, layer in self.edges:
            offset = strip.offset(flowed)
            layer.show(alpha, (offset, 0) if strip.edge in ("top", "bottom") else (0, offset))
        for layer in self.labels:
            layer.show(round(255 * strength) if look.labelled else 0)

    def raise_to_top(self) -> None:
        for _, layer in self.edges:
            layer.raise_to_top()
        for layer in self.labels:
            layer.raise_to_top()

    def hwnds(self) -> list[int]:
        return [layer.hwnd for _, layer in self.edges] + [layer.hwnd for layer in self.labels]

    def destroy(self) -> None:
        for _, layer in self.edges:
            layer.destroy()
        for layer in self.labels:
            layer.destroy()
        self.edges, self.labels = [], []


# ── State, and the thread that shows it ─────────────────────────────────────

_lock = threading.Lock()
_controlling = False
_still_in_control: "Callable[[], bool] | None" = None
_waiting: set[str] = set()
_borrowed = 0
_thread: "threading.Thread | None" = None
_screens: "_Screens | None" = None
_subscribed = False
_failed = ""

_WAIT_STARTS = {"permission.request", "question.asked"}
_WAIT_ENDS = {"permission.resolved", "question.resolved"}


def current() -> str:
    with _lock:
        return state_for(controlling=_controlling, waiting=bool(_waiting), borrowed=_borrowed > 0)


def hold(still_in_control: Callable[[], bool]) -> None:
    """A window is under control. `still_in_control` is asked every half
    second, so a grant that runs out without anyone closing it still ends the
    glow."""
    global _controlling, _still_in_control
    _subscribe()
    with _lock:
        _controlling, _still_in_control = True, still_in_control
    _ensure_thread()


def release() -> None:
    """Nothing is under control any more."""
    global _controlling, _still_in_control
    with _lock:
        _controlling, _still_in_control = False, None
        _waiting.clear()


@contextmanager
def borrowing():
    """While a drawing holds the real mouse."""
    global _borrowed
    with _lock:
        _borrowed += 1
    try:
        yield
    finally:
        with _lock:
            _borrowed -= 1


def windows() -> list[int]:
    """The glow's windows on screen now, for tests."""
    screens = _screens
    return screens.hwnds() if screens is not None else []


def unavailable() -> str:
    return _failed


def _on_event(event: dict) -> None:
    kind = event.get("kind")
    if kind not in _WAIT_STARTS and kind not in _WAIT_ENDS:
        return
    job = (event.get("payload") or {}).get("job_id")
    if not job:
        return
    with _lock:
        if kind in _WAIT_STARTS:
            _waiting.add(job)
        else:
            _waiting.discard(job)


def _subscribe() -> None:
    global _subscribed
    with _lock:
        if _subscribed:
            return
        _subscribed = True
    from ..kernel.events import bus
    bus.subscribe(_on_event)


def _ensure_thread() -> None:
    global _thread
    with _lock:
        if _thread is not None or _failed:
            return
        _thread = threading.Thread(target=_run, daemon=True, name="primnox-glow")
        _thread.start()


def _run() -> None:
    global _thread, _screens, _failed
    start = time.monotonic()
    strength, state, look = 0.0, None, None
    reduced = False
    checked_at = raised_at = start
    screens: "_Screens | None" = None
    try:
        while True:
            message = wintypes.MSG()
            while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
            now = time.monotonic()

            if now - checked_at >= CHECK_S:
                checked_at = now
                with _lock:
                    check = _still_in_control
                if check is not None and not check():
                    release()

            latest = current()
            if latest != state:
                state = latest
                reduced = reduced_motion()
                if state != OFF:
                    look = look_for(state, reduced_motion=reduced)
                    rects = monitors()
                    if screens is None or screens.rects != rects:
                        if screens is not None:
                            screens.destroy()
                        screens = _screens = _Screens(rects)
                        screens.raise_to_top()

            target = 0.0 if state == OFF else 1.0
            step = 1.0 if reduced else (1 / FPS) / FADE_S
            strength = min(target, strength + step) if strength < target else max(target, strength - step)

            if state == OFF and strength == 0.0:
                with _lock:
                    if not _controlling:
                        _thread = None
                        break
                continue

            if now - raised_at >= TOPMOST_S:
                raised_at = now
                screens.raise_to_top()
            screens.show(look, strength, now - start)
            moving = look.flowing or look.breathing or strength != target
            time.sleep(1 / FPS if moving else 0.1)
    except Exception as exc:
        # The glow is a picture of the state, never a reason to lose it: a
        # machine that cannot draw it keeps working without, and says why.
        _failed = f"{type(exc).__name__}: {exc}"
        logger.warning("screen-edge glow stopped: %s", _failed, exc_info=True)
        with _lock:
            _thread = None
    finally:
        if screens is not None:
            screens.destroy()
        _screens = None
