"""What is said in a stretch of sound, written down on this computer. The sound never leaves it.

whisper.cpp with the "base" model (MIT, 60 MB, ninety-odd languages), fetched the first time something is
listened to (hub.py). Measured 2026-12-29 on four cores without a graphics card: twenty seconds of speech in
2.3 seconds. On silence, noise and music it says just that, and makes up no words.

It runs as a program of its own: a processor too old for it would end the program it runs in, and that must
not be Primnox. The sound goes there in a file, which is gone once it has been read: the packaged app has no
console, and no way in or out but files (pyinstaller_entry.py)."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Callable

from . import hub

log = logging.getLogger("primnox2.models.hearing")

RATE = 16_000                   # samples a second, one channel, 16 bits: what the model takes
FLAG = "--hear"                 # the packaged app, asked to be this program
FETCH_S = 600

_lock = threading.Lock()
_getting: "Future | None" = None


class CantHear(RuntimeError):
    """Why nothing could be written down, as a sentence."""


def fetch_ahead() -> Future:
    """The model's file, on its way or here. Called as listening begins, so that it comes meanwhile."""
    global _getting
    with _lock:
        if _getting is None or _getting.done() and _getting.exception() is not None:
            _getting = Future()
            threading.Thread(target=_get, args=(_getting,), name="hearing-model", daemon=True).start()
        return _getting


def _get(into: Future) -> None:
    try:
        into.set_result(hub.file(hub.HEARING, hub.HEARING_FILE))
    except Exception as exc:                                    # noqa: BLE001 - said in `words`
        log.warning("the model that hears could not be fetched: %s: %s", type(exc).__name__, exc)
        into.set_exception(exc)


def _program() -> "list[str]":
    return [sys.executable, FLAG] if getattr(sys, "frozen", False) else [sys.executable, "-m", "primnox2.models.hearing"]


def words(sound: bytes, stopped: "Callable[[], bool]" = lambda: False) -> "list[tuple[float, float, str]]":
    """(from, to, what is said) of `sound`, in seconds. Raises CantHear."""
    getting, until = fetch_ahead(), time.monotonic() + FETCH_S
    while not getting.done():
        if stopped() or time.monotonic() > until:
            raise CantHear("The small model that hears is still being downloaded. Watch it again in a minute.")
        time.sleep(0.2)
    if getting.exception() is not None:
        raise CantHear("The small model that hears (60 MB, fetched once) couldn't be downloaded. Check the internet connection and watch it again.")

    from ..child_env import child_env
    with tempfile.TemporaryDirectory(prefix="primnox-hearing-", ignore_cleanup_errors=True) as at:
        heard, said = Path(at) / "sound", Path(at) / "words.json"
        heard.write_bytes(sound)
        # Below the rest: the person is using this computer meanwhile.
        quietly = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        program = subprocess.Popen([*_program(), str(heard), getting.result(), str(said)], cwd=Path(__file__).parents[2], env=child_env(),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=quietly)
        until = time.monotonic() + 60 + 3 * len(sound) / (2 * RATE)
        try:
            while program.poll() is None:
                if stopped() or time.monotonic() > until:
                    raise CantHear("Writing down what was said was stopped." if stopped() else "This computer took too long to write down what was said. Watch a shorter part.")
                time.sleep(0.05)
        finally:
            if program.poll() is None:
                program.kill()
                program.wait(5)
        try:
            found = json.loads(said.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            log.warning("the program that hears ended with %s and said nothing", program.returncode)
            raise CantHear("The small model that hears doesn't run on this computer, so what is said can't be written down.") from None
    return [(float(a), float(b), str(t)) for a, b, t in found]


def main(argv: "list[str]") -> None:
    """The program of its own: sound file, model, and where to write what was said."""
    import numpy as np
    from pywhispercpp.model import Model
    sound, model, to = argv
    heard = np.fromfile(sound, dtype=np.int16).astype(np.float32) / 32768
    # Half the processors: more made it no faster, and there is a browser playing beside it.
    listener = Model(model, n_threads=max(1, min(4, (os.cpu_count() or 2) // 2)), print_realtime=False, print_progress=False)
    # "auto": whichever language it is.
    said = [(s.t0 / 100, s.t1 / 100, s.text.strip()) for s in listener.transcribe(heard, language="auto")]
    Path(to).write_text(json.dumps([s for s in said if s[2] and s[2] != "[BLANK_AUDIO]"], ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
