"""What OpenRouter says each of its models can do: take pictures, take tools.

Primnox's own table (gateway._REGISTRY) guesses by family name, and guessed
wrong: on 2026-12-21 OpenRouter listed DeepSeek V4.1 Flash, the model the person
uses every day, as taking images, the table said it couldn't, and a real test
got "Hello, World!" back for a picture that said "ERROR 418 TEAPOT". OpenRouter's
public model list (no key needed) says per model; this reads it once a day.

Never in the way of a reply: the list is fetched in the background, and until
it has arrived (or when it can't be fetched) the answer is None, meaning "go by
the table". Only a message with a picture waits for it, a few seconds at most:
the first one after an install was answered without its screenshot (2027-01-01).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.request

log = logging.getLogger("primnox2.models")

URL = "https://openrouter.ai/api/v1/models"
_MODEL_NAME = re.compile(r"[a-z0-9][\w.-]*/[\w.:-]+")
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


def takes_images(model: str, wait_s: float = 0.0) -> "bool | None":
    e = _entry(model)
    ends = time.monotonic() + wait_s
    while e is None and _fetching and time.monotonic() < ends:
        time.sleep(0.05)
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


# ── What the companies running a model charge ────────────────────────────────
_prices: "dict[str, tuple[float, tuple[float, float] | None]]" = {}
_asking: "set[str]" = set()


def _absorb_prices(endpoints: list) -> "tuple[float, float] | None":
    """The middle price for reading and for writing, in dollars a million tokens, and a quarter more."""
    asks, writes = [], []
    for e in endpoints or []:
        p = e.get("pricing") if isinstance(e, dict) else None
        try:
            ask, write = float(p["prompt"]) * 1e6, float(p["completion"]) * 1e6
        except (TypeError, KeyError, ValueError):
            continue
        if ask > 0 and write > 0:
            asks.append(ask)
            writes.append(write)
    if len(asks) < 3:                       # nobody to choose between
        return None
    asks.sort()
    writes.sort()
    return round(asks[len(asks) // 2] * 1.25, 4), round(writes[len(writes) // 2] * 1.25, 4)


def _fetch_prices(model: str) -> None:
    try:
        from .gateway import USER_AGENT
        req = urllib.request.Request(f"{URL}/{model}/endpoints", headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:     # noqa: S310 - a fixed https host
            found = _absorb_prices((json.loads(resp.read()).get("data") or {}).get("endpoints"))
        _prices[model] = (time.time() + MAX_AGE_S, found)
    except Exception as exc:                                    # noqa: BLE001 - OpenRouter chooses, as before
        log.debug("what %s costs could not be read: %s", model, exc)
        _prices[model] = (time.time() + FAILED_RETRY_S, None)
    finally:
        _asking.discard(model)


def usual_price(model: str) -> "tuple[float, float] | None":
    """The most to pay for a quick company (suppliers.quick), or None: not known yet, or no choice. Read
    in the background and kept a day, so the first request of the day goes the ordinary way."""
    name = (model or "").lower().lstrip("~")
    if os.environ.get("PRIMNOX2_OPENROUTER_CATALOGUE") == "0" or not _MODEL_NAME.fullmatch(name):
        return None
    until, found = _prices.get(name, (0.0, None))
    if time.time() >= until:
        with _lock:
            if name in _asking:
                return found
            _asking.add(name)
        threading.Thread(target=_fetch_prices, args=(name,), name="primnox2-openrouter-prices", daemon=True).start()
    return found
