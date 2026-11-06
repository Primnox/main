# backend/ollama_manager.py
"""Parallel sessions for local models ("split KV"): one copy of the weights, several KV caches.

Ollama keeps one copy of a model's weights and gives every parallel slot its own KV cache (its working
memory), so the same model can serve 3-4 conversations at once: chat, memory extraction, research and
proactive checks no longer queue behind each other. The slot count is fixed when the Ollama server starts
(OLLAMA_NUM_PARALLEL), so Primnox can only apply it to a server it starts itself.

settings:
  ollama_parallel        "auto" (default) or 1-8
  ollama_manage_server   True: if no Ollama is running at ollama_base_url, Primnox starts one with the
                         chosen slots, context size and KV-cache type. An Ollama that is already running
                         (e.g. the desktop app) is never stopped or restarted.
  ollama_kv_cache_type   "" (Ollama default, f16) or "q8_0" / "q4_0": halves / quarters the KV memory per slot

"auto" is measured, not guessed: load the model with 1 slot and read Ollama's own placement report
(/api/ps: size vs size_vram); if it fits entirely in VRAM, add slots until it no longer does and keep the
last count that fit. The result is cached per model, context size and KV type in settings["ollama_parallel_auto"].
"""
import os
import shutil
import subprocess
import time

import requests

from logger import get_logger

log = get_logger("ollama_manager")

MAX_AUTO_SLOTS = 4
_PROC = {"p": None, "slots": None}


def _base(settings):
    return settings.get("ollama_base_url", "http://localhost:11434").rstrip("/")


def is_running(base_url, timeout=2):
    try:
        return requests.get(f"{base_url}/api/version", timeout=timeout).status_code == 200
    except requests.exceptions.RequestException:
        return False


def _start(settings, slots):
    """Start `ollama serve` with `slots` parallel slots. Only called when nothing is listening."""
    exe = shutil.which("ollama")
    if not exe:
        raise RuntimeError("ollama is not installed or not on PATH")
    base = _base(settings)
    host = base.split("://", 1)[-1]
    env = dict(os.environ, OLLAMA_HOST=host, OLLAMA_NUM_PARALLEL=str(slots),
               OLLAMA_CONTEXT_LENGTH=str(int(settings.get("ollama_num_ctx", 16384))))
    if settings.get("ollama_kv_cache_type"):
        env.update(OLLAMA_KV_CACHE_TYPE=settings["ollama_kv_cache_type"], OLLAMA_FLASH_ATTENTION="1")
    flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    _PROC["p"] = subprocess.Popen([exe, "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
    _PROC["slots"] = slots
    for _ in range(60):
        if is_running(base):
            log.info(f"started Ollama at {base} with {slots} parallel slot(s)")
            return
        time.sleep(0.5)
    raise RuntimeError("Ollama did not start")


def _stop():
    p = _PROC["p"]
    if p and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=15)
        except subprocess.TimeoutExpired:
            p.kill()
    _PROC.update(p=None, slots=None)


def placement(settings, model):
    """Load `model` (no generation) and return Ollama's report: total size, bytes in VRAM, share on GPU."""
    base = _base(settings)
    requests.post(f"{base}/api/generate", json={"model": model, "prompt": "", "keep_alive": "10m"}, timeout=600)
    for m in requests.get(f"{base}/api/ps", timeout=30).json().get("models", []):
        if m.get("name", "").split(":")[0] == model.split(":")[0] or m.get("model") == model:
            size, vram = m.get("size", 0), m.get("size_vram", 0)
            return {"size": size, "vram": vram, "on_gpu": vram / size if size else 0.0}
    return None


def choose_slots(settings, model):
    """Largest slot count (<= MAX_AUTO_SLOTS) at which the whole model still sits in VRAM. Needs a managed server.
    Starts at 1 slot: if the model does not fully fit even then, more slots would only push more of it out of
    VRAM, so 1 slot when it is mostly on the GPU and 2 when it is mostly on the CPU (shared weights still help);
    otherwise step up until it stops fitting and keep the last count that fit."""
    key = f"{model}@{int(settings.get('ollama_num_ctx', 16384))}/{settings.get('ollama_kv_cache_type') or 'f16'}"
    cached = (settings.get("ollama_parallel_auto") or {}).get(key)
    if not cached:
        try:
            from settings_manager import load_settings
            cached = (load_settings().get("ollama_parallel_auto") or {}).get(key)
        except Exception:
            cached = None
    if cached:
        return int(cached), {"cached": True}
    report = {}
    _stop()
    _start(settings, 1)
    pl = report[1] = placement(settings, model)
    if pl is None:                                  # model missing or not loadable: stay safe
        slots = 1
    elif pl["on_gpu"] < 0.999:                      # spills even with one slot
        slots = 1 if pl["on_gpu"] >= 0.5 else 2
    else:
        slots = 1
        for n in range(2, MAX_AUTO_SLOTS + 1):
            _stop()
            _start(settings, n)
            pl = report[n] = placement(settings, model)
            if pl is None or pl["on_gpu"] < 0.999:
                break
            slots = n
    _stop()
    try:
        from settings_manager import load_settings, save_settings
        s = load_settings()
        s.setdefault("ollama_parallel_auto", {})[key] = slots
        save_settings(s)
    except Exception as e:  # caching is a convenience only
        log.warning(f"could not cache the slot choice: {e}")
    log.info(f"auto parallel slots for {key}: {slots} ({report})")
    return slots, report


def ensure_server(settings):
    """Make sure an Ollama server is reachable; start one with the chosen slots if Primnox may manage it.
    Returns a short status dict for logs and the settings UI."""
    base = _base(settings)
    if is_running(base):
        if _PROC["p"] is not None:
            return {"managed": True, "slots": _PROC["slots"]}
        return {"managed": False, "slots": None,
                "note": "Ollama was already running, so Primnox did not change its parallel slots. To use N slots, "
                        "start Ollama with OLLAMA_NUM_PARALLEL=N (Windows: set it as a user environment variable "
                        "and restart the Ollama app)."}
    if not settings.get("ollama_manage_server", True):
        return {"managed": False, "slots": None, "note": "Ollama is not running and ollama_manage_server is off."}
    want = settings.get("ollama_parallel", "auto")
    model = settings.get("ollama_model", "gemma4:e2b")
    if str(want).lower() == "auto":
        slots, _ = choose_slots(settings, model)
    else:
        slots = max(1, min(8, int(want)))
    _start(settings, slots)
    return {"managed": True, "slots": slots}


def shutdown():
    """Stop the Ollama server Primnox started (never one it did not start)."""
    _stop()


def warm_up(settings, system_prompt, tools):
    """Load the model and pre-read the unchanging start of every request (system prompt + tool list), so the
    user's first message neither waits for the model to load nor for ~1,700 prompt tokens to be read."""
    base = _base(settings)
    body = {"model": settings.get("ollama_model", "gemma4:e2b"), "stream": False,
            "think": bool(settings.get("ollama_think", False)), "keep_alive": settings.get("ollama_keep_alive", "30m"),
            "options": {"num_ctx": int(settings.get("ollama_num_ctx", 16384)), "num_predict": 1},
            "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": "hi"}], "tools": tools}
    try:
        r = requests.post(f"{base}/api/chat", json=body, timeout=600)
        log.info(f"local model warmed up ({r.status_code})")
        return r.status_code == 200
    except requests.exceptions.RequestException as e:
        log.warning(f"warm-up failed: {e}")
        return False
