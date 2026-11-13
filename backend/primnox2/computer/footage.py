"""Real footage of Primnox using the computer (launch-video gap 3).

"Not simulated. Not a demonstration." The launch video's control sequence was
rendered, because nothing recorded the real thing. With Settings › "Record
the screen while Primnox controls it" on, the whole desktop is recorded for as
long as a window is under control (the glow and Primnox's pointer included,
since they are on screen), and the video is kept with the reply that did the
work, where it can be played or saved to the user's folders.

Off by default: it records everything on screen, not just the window handed
over. It stays on this computer, in the asset store, like any other file.

Encoded as it is captured (H.264 through PyAV, which faster-whisper already
brings), so a long session costs a file, not memory. Each frame is stamped
with the time it was taken, so a machine that captures slower than FPS plays
back at real speed rather than fast.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable

from PIL import Image

log = logging.getLogger(__name__)

FPS = 10
MAX_WIDTH = 1920
MAX_SECONDS = 600            # a session left running does not fill the disk
CRF = "23"


def enabled() -> bool:
    """Settings › "computer.record_footage"; off unless turned on."""
    return (os.getenv("PRIMNOX2_RECORD_FOOTAGE") or "off").strip().lower() == "on"


def _grab_screen() -> Callable[[], Image.Image]:
    """The whole virtual desktop, every monitor. mss is thread-bound on
    Windows, so it is opened in the thread that uses it."""
    import mss
    shooter = mss.mss()

    def grab() -> Image.Image:
        shot = shooter.grab(shooter.monitors[0])
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return grab


def _size(width: int, height: int) -> "tuple[int, int]":
    """At most MAX_WIDTH wide, and even, as H.264 in 4:2:0 needs."""
    if width > MAX_WIDTH:
        height = round(height * MAX_WIDTH / width)
        width = MAX_WIDTH
    return width - width % 2, height - height % 2


class Recorder:
    def __init__(self, path: Path, *, grab: "Callable[[], Callable[[], Image.Image]] | None" = None,
                 fps: int = FPS, max_seconds: float = MAX_SECONDS) -> None:
        self.path = Path(path)
        self._open_grab = grab or _grab_screen
        self.fps, self.max_seconds = fps, max_seconds
        self.frames = 0
        self.seconds = 0.0
        self.error: "str | None" = None
        self._stop = threading.Event()
        self._thread: "threading.Thread | None" = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="primnox-footage")
        self._thread.start()

    def stop(self) -> "dict | None":
        """Finish the file. None when nothing was recorded."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=15)
        if self.frames == 0 or not self.path.is_file():
            self.path.unlink(missing_ok=True)
            return None
        return {"path": str(self.path), "frames": self.frames, "seconds": round(self.seconds, 1)}

    def _run(self) -> None:
        import av
        from fractions import Fraction
        container = stream = None
        try:
            grab = self._open_grab()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            container = av.open(str(self.path), mode="w")
            started, last_pts = time.monotonic(), -1
            while not self._stop.is_set():
                elapsed = time.monotonic() - started
                if elapsed > self.max_seconds:
                    break
                image = grab()
                if stream is None:
                    codec = "libx264" if "libx264" in av.codecs_available else "mpeg4"
                    stream = container.add_stream(codec, rate=self.fps)
                    stream.width, stream.height = _size(*image.size)
                    stream.pix_fmt = "yuv420p"
                    stream.time_base = Fraction(1, self.fps)
                    if codec == "libx264":
                        stream.options = {"crf": CRF, "preset": "veryfast"}
                pts = round(elapsed * self.fps)
                if pts > last_pts:
                    if image.size != (stream.width, stream.height):
                        image = image.resize((stream.width, stream.height))
                    frame = av.VideoFrame.from_image(image)
                    frame.pts = pts
                    for packet in stream.encode(frame):
                        container.mux(packet)
                    self.frames += 1
                    self.seconds = elapsed
                    last_pts = pts
                self._stop.wait(max(0.0, (last_pts + 1) / self.fps - (time.monotonic() - started)))
        except Exception as exc:                          # a failed recording never fails the work
            self.error = str(exc)
            log.warning("screen recording stopped: %s", exc)
        finally:
            try:
                if stream is not None:
                    for packet in stream.encode(None):
                        container.mux(packet)
                if container is not None:
                    container.close()
            except Exception as exc:                      # pragma: no cover
                log.warning("screen recording could not be finished: %s", exc)


# ── One recording while anything is under control ──────────────────────────
_lock = threading.Lock()
_current: "dict | None" = None          # {"recorder", "conversation_id", "turn_id"}


def begin(conversation_id: str, turn_id: "str | None", *, recorder: "Recorder | None" = None) -> bool:
    """Start recording, if the setting is on and nothing is recording yet."""
    global _current
    if recorder is None and not enabled():
        return False
    with _lock:
        if _current is not None:
            return False
        if recorder is None:
            from .. import paths
            name = time.strftime("Primnox at work %Y-%m-%d %H.%M.%S.mp4")
            recorder = Recorder(paths.root() / "footage" / name)
        recorder.start()
        _current = {"recorder": recorder, "conversation_id": conversation_id, "turn_id": turn_id}
    return True


def finish() -> "dict | None":
    """Stop, keep the video as a file of the reply that started it, and tell
    the chat. Returns the asset, or None when nothing was recorded."""
    global _current
    with _lock:
        current, _current = _current, None
    if current is None:
        return None
    result = current["recorder"].stop()
    if result is None:
        return None
    from ..assets import service as assets
    from ..kernel.events import bus
    path = Path(result["path"])
    try:
        asset = assets.ingest_bytes(path.read_bytes(), path.name, source="tool_output",
                                    conversation_id=current["conversation_id"],
                                    turn_id=current["turn_id"])
    finally:
        path.unlink(missing_ok=True)
    bus.emit("computer.recording.saved",
             {"asset_id": asset["id"], "name": path.name, "seconds": result["seconds"]},
             conversation_id=current["conversation_id"], turn_id=current["turn_id"])
    return asset
