"""An Ollama that Primnox starts itself, so it can choose the slot count.

Ollama fixes its parallel slots (`OLLAMA_NUM_PARALLEL`) when the server starts,
and it is 1 unless set. Primnox can only change that for a server it starts:
an Ollama that is already running (the Windows desktop app starts one at
login) is never stopped or restarted. For that one, set OLLAMA_NUM_PARALLEL
as a user environment variable and restart Ollama; local_slots reads the same
variable, so Primnox then sends that many requests at once.

When nothing is listening and `provider.ollama_autostart` is on (default),
Primnox starts `ollama serve` with:
  models.ollama_parallel     the slot count; 0 = auto (below);
  models.ollama_context      the context size every slot gets;
  models.ollama_kv_cache     0 Ollama's default (f16), 1 q8_0, 2 q4_0: a
                             half- or quarter-size KV cache per slot, so more
                             slots fit.

Auto is measured, not guessed: load the model with 1 slot and read Ollama's own
placement report (/api/ps: `size` against `size_vram`). If it all sits in
VRAM, add slots until it no longer does and keep the last count that fit. If
it does not fit even with 1, more slots only push more of it out of VRAM: 1
when it is still mostly on the GPU, 2 when it runs mostly on the CPU anyway
(the weights are shared, so a second reply need not wait for the first).
The answer is cached per model, context size and KV type.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
import urllib.request

from ..child_env import child_env

log = logging.getLogger("primnox2.ollama_server")

MAX_AUTO_SLOTS = 4
START_WAIT_S = 30.0
AUTO_CACHE_KEY = "models.ollama_parallel_auto"
KV_TYPES = {0: "", 1: "q8_0", 2: "q4_0"}

_lock = threading.Lock()
_proc: dict = {"p": None, "slots": None}


def host() -> str:
    from .gateway import OLLAMA_HOST
    return OLLAMA_HOST


def managed_slots() -> int | None:
    """Slots of the server Primnox started, while it is still running."""
    p = _proc["p"]
    return _proc["slots"] if p is not None and p.poll() is None else None


def is_running(base: str | None = None, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(f"{base or host()}/api/version", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _settings():
    from ..settings import tunables
    ctx = int(tunables.get("models.ollama_context"))
    kv = KV_TYPES.get(int(tunables.get("models.ollama_kv_cache")), "")
    return ctx, kv


def _start(slots: int) -> None:
    exe = shutil.which("ollama")
    if not exe:
        raise RuntimeError("ollama is not installed or not on PATH")
    ctx, kv = _settings()
    base = host()
    env = child_env(OLLAMA_HOST=base.split("://", 1)[-1], OLLAMA_NUM_PARALLEL=str(slots),
                    OLLAMA_CONTEXT_LENGTH=str(ctx))
    if kv:
        # Ollama quantises the KV cache only with flash attention on.
        env.update(OLLAMA_KV_CACHE_TYPE=kv, OLLAMA_FLASH_ATTENTION="1")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    _proc["p"] = subprocess.Popen([exe, "serve"], env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, **flags)
    _proc["slots"] = slots
    deadline = time.time() + START_WAIT_S
    while time.time() < deadline:
        if is_running(base):
            log.info("started Ollama at %s with %d parallel slot(s)", base, slots)
            return
        time.sleep(0.5)
    _stop()
    raise RuntimeError("Ollama did not start")


def _stop() -> None:
    p = _proc["p"]
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            p.kill()
    _proc.update(p=None, slots=None)


def placement(model: str) -> dict | None:
    """Load `model` without generating and return Ollama's report on where it sits."""
    base = host()
    ctx, _ = _settings()
    body = json.dumps({"model": model, "prompt": "", "stream": False,
                       "options": {"num_ctx": ctx}, "keep_alive": "5m"}).encode()
    req = urllib.request.Request(f"{base}/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            r.read()
        with urllib.request.urlopen(f"{base}/api/ps", timeout=30) as r:
            running = json.loads(r.read().decode()).get("models", [])
    except Exception as exc:
        log.warning("could not load %s to measure it: %s", model, exc)
        return None
    for m in running:
        if m.get("model") == model or m.get("name", "").split(":")[0] == model.split(":")[0]:
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            return {"size": size, "vram": vram, "on_gpu": vram / size if size else 0.0}
    return None


def decide(measure) -> tuple[int, dict]:
    """The auto rule, given `measure(slots) -> placement or None`."""
    report = {1: measure(1)}
    first = report[1]
    if first is None:
        return 1, report
    if first["on_gpu"] < 0.999:
        return (1 if first["on_gpu"] >= 0.5 else 2), report
    slots = 1
    for n in range(2, MAX_AUTO_SLOTS + 1):
        report[n] = measure(n)
        if report[n] is None or report[n]["on_gpu"] < 0.999:
            break
        slots = n
    return slots, report


def _cache_key(model: str) -> str:
    ctx, kv = _settings()
    return f"{model}@{ctx}/{kv or 'f16'}"


def _cached() -> dict:
    from ..storage import db
    row = db.connect().execute("SELECT value FROM settings WHERE key=?", (AUTO_CACHE_KEY,)).fetchone()
    try:
        return json.loads(row["value"]) if row else {}
    except Exception:
        return {}


def _remember(key: str, slots: int) -> None:
    from ..storage import db
    cache = {**_cached(), key: slots}
    with db.tx() as c:
        c.execute("INSERT INTO settings (key,value,updated_at) VALUES (?,?,?)"
                  " ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                  (AUTO_CACHE_KEY, json.dumps(cache), int(time.time() * 1000)))


def choose_slots(model: str) -> tuple[int, dict]:
    """Measure (or recall) how many slots fit. Restarts only Primnox's own server."""
    key = _cache_key(model)
    cached = _cached().get(key)
    if cached:
        return int(cached), {"cached": True}

    def measure(n: int):
        _stop()
        _start(n)
        return placement(model)

    slots, report = decide(measure)
    _stop()
    _remember(key, slots)
    log.info("auto parallel slots for %s: %d (%s)", key, slots, report)
    return slots, report


def ensure_running(model: str) -> dict:
    """Make sure an Ollama answers; start one with the chosen slots if Primnox may.
    Returns what happened, for the boot log and /models/ollama. Never raises."""
    from ..settings import service as settings_service, tunables
    with _lock:
        if managed_slots():
            return {"managed": True, "slots": managed_slots()}
        if is_running():
            return {"managed": False,
                    "note": "Ollama was already running, so Primnox did not choose its slots. To serve N "
                            "replies at once, set OLLAMA_NUM_PARALLEL=N (on Windows as a user environment "
                            "variable) and restart Ollama."}
        if settings_service.get("provider.ollama_autostart", "on") != "on":
            return {"managed": False, "note": "Ollama is not running and provider.ollama_autostart is off."}
        if not shutil.which("ollama"):
            return {"managed": False, "note": "Ollama is not installed or not on PATH."}
        try:
            chosen = int(tunables.get("models.ollama_parallel"))
            slots = chosen if chosen > 0 else choose_slots(model)[0]
            _start(slots)
            return {"managed": True, "slots": slots, "auto": chosen == 0}
        except Exception as exc:
            _stop()
            return {"managed": False, "note": f"could not start Ollama: {exc}"}


def shutdown() -> None:
    """Stop the Ollama Primnox started. Never one it did not start."""
    with _lock:
        _stop()
