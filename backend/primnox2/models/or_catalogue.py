"""What OpenRouter says each of its models can do: take pictures, take tools.

Primnox's own table (gateway._REGISTRY) guesses by family name, and guessed
wrong: on 2026-12-21 OpenRouter listed DeepSeek V4.1 Flash, the model the person
uses every day, as taking images, the table said it couldn't, and a real test
got "Hello, World!" back for a picture that said "ERROR 418 TEAPOT". OpenRouter's
public model list (no key needed) says per model; this reads it once a day.

Never in the way of a reply: the list is fetched in the background, and until
it has arrived (or when it can't be fetched) the answer is None, meaning "go by
the table".
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.request

log = logging.getLogger("primnox2.models")

URL = "https://openrouter.ai/api/v1/models"
MAX_AGE_S = 24 * 3600
FAILED_RETRY_S = 15 * 60
TIMEOUT_S = 10

_lock = threading.Lock()
_models: dict[str, dict] = {}
_fetched_at = 0.0
_failed_at = 0.0
_fetching = False


def _cache_file():
    from .. import paths
    try:
        return paths.root() / "cache" / "openrouter-models.json"
    except Exception:                                          # noqa: BLE001 - no data folder yet
        return None


def _absorb(data: list) -> dict[str, dict]:
    out = {}
    for m in data or []:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        arch = m.get("architecture") or {}
        window = m.get("context_length") or (m.get("top_provider") or {}).get("context_length")
        out[m["id"].lower()] = {
            "images": "image" in (arch.get("input_modalities") or []),
            "tools": "tools" in (m.get("supported_parameters") or []),
            "window": int(window) if isinstance(window, (int, float)) and window > 0 else None,
        }
    return out


def _load_disk() -> None:
    global _models, _fetched_at
    f = _cache_file()
    try:
        blob = json.loads(f.read_text(encoding="utf-8")) if f is not None and f.is_file() else None
    except (OSError, ValueError):
        blob = None
    if isinstance(blob, dict) and isinstance(blob.get("models"), dict):
        _models, _fetched_at = blob["models"], float(blob.get("at") or 0)


def _fetch() -> None:
    global _models, _fetched_at, _failed_at, _fetching
    try:
        from .gateway import USER_AGENT
        req = urllib.request.Request(URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:     # noqa: S310 - a fixed https URL
            models = _absorb(json.loads(resp.read()).get("data"))
        if not models:
            raise ValueError("empty model list")
        with _lock:
            _models, _fetched_at = models, time.time()
        f = _cache_file()
        if f is not None:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"at": _fetched_at, "models": models}), encoding="utf-8")
    except Exception as exc:                                    # noqa: BLE001 - the table still answers
        log.debug("OpenRouter's model list could not be read: %s", exc)
        _failed_at = time.time()
    finally:
        _fetching = False


def _ensure() -> None:
    global _fetching
    # Off in the test suite (conftest.py), which must not depend on the network.
    if os.environ.get("PRIMNOX2_OPENROUTER_CATALOGUE") == "0":
        return
    with _lock:
        if not _models:
            _load_disk()
        fresh = time.time() - _fetched_at < MAX_AGE_S
        if fresh or _fetching or time.time() - _failed_at < FAILED_RETRY_S:
            return
        _fetching = True
    threading.Thread(target=_fetch, name="primnox2-openrouter-models", daemon=True).start()


def _entry(model: str) -> "dict | None":
    _ensure()
    name = (model or "").lower()
    if name in _models:
        return _models[name]
    base = name.split(":")[0]           # "deepseek/x:free" is "deepseek/x" with another price
    return _models.get(base)


def takes_images(model: str) -> "bool | None":
    e = _entry(model)
    return None if e is None else bool(e["images"])


def window(model: str) -> "int | None":
    """The model's context window in tokens, as OpenRouter lists it.

    Measured 2026-12-21: Primnox ran DeepSeek V4.1 Flash at 64,000 tokens (its
    family table), and the model takes 1,048,576. The provider probe that should
    have caught it asked with the key and Anthropic-style headers, and OpenRouter
    answered with its Anthropic-format list, where the model has another name."""
    e = _entry(model)
    return e.get("window") if e else None


def takes_tools(model: str) -> "bool | None":
    e = _entry(model)
    return None if e is None else bool(e["tools"])
