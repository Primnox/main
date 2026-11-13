"""Spoken replies: English text in, speech out, with Qwen3-TTS (Apache-2.0).

Replies are always in English (kernel/scheduler.py), which Qwen3-TTS speaks;
it has no Indian languages. The 0.6B CustomVoice model with a preset speaker
is the default (speaker "ryan", an English preset): no reference recording,
and the smallest size. PRIMNOX2_VOICE_TTS and PRIMNOX2_VOICE_SPEAKER pick others.

It runs in its own process and Python environment (tts_worker.py), made by
scripts/setup_voice.py: qwen-tts pins transformers 4.57.3, the backend is on
5.x, and they are not compatible in either direction (a decorator's call form
and config attributes changed). A crash or hang in the worker cannot take the
backend with it, and the model stays loaded between replies.

When the environment is not set up, `available()` is False and the app falls
back to the system's own voice (speechSynthesis in the webview).
"""
from __future__ import annotations

import base64
import itertools
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

MAX_CHARS = 1200        # a reply read aloud, not a document
WORKER_SCRIPT = Path(__file__).with_name("tts_worker.py")
READY_TIMEOUT_S = 900   # the first start downloads the model
SPEAK_TIMEOUT_S = 300


class TTSUnavailable(RuntimeError):
    pass


def environment_dir() -> Path:
    from .. import paths
    return Path(os.getenv("PRIMNOX2_TTS_ENV") or (paths.root() / "voice" / "tts-env"))


def python_path() -> Path:
    env = os.getenv("PRIMNOX2_TTS_PYTHON", "").strip()
    if env:
        return Path(env)
    d = environment_dir()
    return d / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def available() -> bool:
    return python_path().exists()


class _Worker:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.speakers: list[str] = []
        self.gpu: bool | None = None          # known once the worker has started
        self.lock = threading.Lock()
        self.ids = itertools.count(1)

    def _start(self) -> None:
        if not available():
            raise TTSUnavailable("Spoken replies aren't set up on this computer (run scripts/setup_voice.py).")
        self.proc = subprocess.Popen(
            [str(python_path()), str(WORKER_SCRIPT)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        ready = self._read(READY_TIMEOUT_S)
        if not ready.get("ready"):
            self.stop()
            raise TTSUnavailable("The speech model didn't start.")
        self.speakers = list(ready.get("speakers") or [])
        self.gpu = bool(ready.get("gpu"))

    def _read(self, timeout: float) -> dict:
        assert self.proc and self.proc.stdout
        box: dict = {}

        def read():
            # Skip anything that is not one of the worker's JSON lines.
            while True:
                line = self.proc.stdout.readline()
                if not line or line.lstrip().startswith("{"):
                    box["line"] = line
                    return

        t = threading.Thread(target=read, daemon=True)
        t.start()
        t.join(timeout)
        line = box.get("line")
        if not line:
            self.stop()
            raise TTSUnavailable("The speech model stopped answering." if t.is_alive() else
                                 "The speech model exited.")
        return json.loads(line)

    def speak(self, text: str, speaker: str | None) -> bytes:
        with self.lock:
            if self.proc is None or self.proc.poll() is not None:
                self._start()
            rid = next(self.ids)
            self.proc.stdin.write(json.dumps({"id": rid, "text": text, "speaker": speaker}) + "\n")
            self.proc.stdin.flush()
            reply = self._read(SPEAK_TIMEOUT_S)
        if not reply.get("ok"):
            raise TTSUnavailable(f"Speech failed: {reply.get('error')}")
        return base64.b64decode(reply["wav"])

    def stop(self) -> None:
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:                              # noqa: BLE001 - already gone
                pass
            self.proc = None


_worker = _Worker()


def _clean(text: str) -> str:
    """What should be heard: no markdown marks, code blocks or bare URLs."""
    text = re.sub(r"```.*?```", " (code omitted) ", text or "", flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " a link ", text)
    text = re.sub(r"[*_`#>|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


def speak(text: str) -> bytes:
    text = _clean(text)
    if not text:
        raise ValueError("Nothing to say.")
    return _worker.speak(text, os.getenv("PRIMNOX2_VOICE_SPEAKER") or None)


def status() -> dict:
    """Measured on a 4-core CPU: 6 s of speech took 33 s (and 52 s to load), so
    the app uses this voice by default only on a GPU, and says why otherwise."""
    return {"available": available(), "gpu": _worker.gpu, "model": os.getenv(
        "PRIMNOX2_VOICE_TTS", "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"), "speakers": _worker.speakers}


def shutdown() -> None:
    _worker.stop()
