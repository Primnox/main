"""How many tokens a model really takes, asked of the provider.

The registry in gateway.py guesses from the model's name, and an unknown name
gets 32k. Most providers say the real number if asked:

* OpenRouter, OmniRoute, LiteLLM, vLLM, LM Studio and most OpenAI-compatible
  gateways list it on GET /models, under one of several names
  (context_length, context_window, max_model_len, max_input_tokens, ...).
* Ollama says it in POST /api/show, as "<architecture>.context_length".
* Any provider says it when a prompt is too long ("maximum context length is
  128000 tokens"), so a refusal teaches the right number for the next turn.

A lookup never waits on the network: the first one starts a background ask and
returns None, and the guess stands until the answer arrives (usually before
the next turn). Answers are kept for the life of the process.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import urllib.request

log = logging.getLogger("primnox2.models.context_probe")

TIMEOUT_S = 6.0
# Below this a reported number is noise (an output limit, a typo); above it, a
# claim no model makes yet.
_MIN, _MAX = 1024, 20_000_000

# (base_url, model) -> (tokens, source); tokens None means "asked, not said".
_known: dict[tuple[str, str], tuple[int | None, str]] = {}
_asking: dict[tuple[str, str], threading.Event] = {}
_lock = threading.Lock()

# Field names gateways use for the input window, most specific first.
_FIELDS = ("context_length", "context_window", "max_context_length", "max_model_len",
           "max_input_tokens", "input_token_limit", "inputTokenLimit", "max_context",
           "context_size", "n_ctx", "max_seq_len")


def _num(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if _MIN <= n <= _MAX else None


def window_in_row(row: dict) -> int | None:
    """The input window a /models row states, if it states one."""
    if not isinstance(row, dict):
        return None
    for f in _FIELDS:
        if (n := _num(row.get(f))) is not None:
            return n
    # OpenRouter: top_provider.context_length; others nest it under limits/meta.
    for nest in ("top_provider", "limits", "limit", "meta", "metadata", "capabilities", "architecture"):
        inner = row.get(nest)
        if isinstance(inner, dict):
            for f in _FIELDS + ("context", "input"):
                if (n := _num(inner.get(f))) is not None:
                    return n
    return None


def _same_model(row_id: str, model: str) -> bool:
    a, b = (row_id or "").lower(), (model or "").lower()
    return bool(a) and (a == b or a.split("/")[-1] == b.split("/")[-1])


def window_in_listing(body, model: str) -> int | None:
    rows = (body.get("data") or body.get("models") or []) if isinstance(body, dict) else body
    if isinstance(body, dict) and not rows and (body.get("id") or body.get("name")):
        rows = [body]  # GET /models/{id}
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and _same_model(row.get("id") or row.get("name") or "", model):
            return window_in_row(row)
    return None


def window_in_ollama_show(body) -> int | None:
    info = (body or {}).get("model_info") or {}
    for k, v in info.items():
        if k.endswith(".context_length") and (n := _num(v)) is not None:
            return n
    return None


# "maximum context length is 128000 tokens", "context window of 200000",
# "prompt is too long: 210000 tokens > 200000 maximum", "exceeds the limit of 32768"
_ERROR_PATTERNS = (
    re.compile(r"maximum context length is (\d[\d,]*)", re.I),
    re.compile(r"context (?:window|length|size)(?: limit)?(?: of| is|:)? (\d[\d,]*)", re.I),
    re.compile(r"tokens? > (\d[\d,]*) maximum", re.I),
    re.compile(r"(?:limit|maximum) of (\d[\d,]*) tokens", re.I),
    re.compile(r"max(?:imum)?_?(?:model_len|context_length|input_tokens)\D{0,10}(\d[\d,]*)", re.I),
)


def window_in_error(message: str) -> int | None:
    for pat in _ERROR_PATTERNS:
        if m := pat.search(message or ""):
            if (n := _num(m.group(1).replace(",", ""))) is not None:
                return n
    return None


def _get(url: str, headers: dict, data: bytes | None = None):
    req = urllib.request.Request(url, headers=headers, data=data)
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _ask(provider, model: str) -> tuple[int | None, str]:
    from ..settings.connections import _candidate_urls, _headers

    base = (getattr(provider, "base_url", "") or "").rstrip("/")
    headers = _headers(getattr(provider, "api_key", "") or "", base)
    if getattr(provider, "is_ollama", False):
        root = re.sub(r"/v1$", "", base)
        try:
            n = window_in_ollama_show(_get(f"{root}/api/show", headers, json.dumps({"model": model}).encode()))
            if n:
                return n, "ollama"
        except Exception as exc:                                  # noqa: BLE001
            log.debug("ollama show %s: %s", model, exc)
    for url in _candidate_urls(base):
        for target in (f"{url}/{model}", url):
            try:
                n = window_in_listing(_get(target, headers), model)
            except Exception as exc:                              # noqa: BLE001
                log.debug("models %s: %s", target, exc)
                continue
            if n:
                return n, "provider"
    return None, "unknown"


def _run(key, provider, model) -> None:
    try:
        tokens, source = _ask(provider, model)
    except Exception:                                             # noqa: BLE001
        tokens, source = None, "unknown"
    with _lock:
        # A number learnt from a refusal in the meantime is the more certain one.
        if _known.get(key, (None, ""))[1] != "error":
            _known[key] = (tokens, source)
        done = _asking.pop(key, None)
    if done:
        done.set()
    if tokens:
        log.info("context window for %s: %d tokens (%s)", model, tokens, source)


def detected(provider, model: str, wait: bool = False) -> tuple[int, str] | None:
    """(tokens, source) the provider gave for this model, or None while not known.

    The first call starts the ask in the background (or runs it, with wait)."""
    base = getattr(provider, "base_url", "") or ""
    if not base or base.startswith("local://") or not model:
        return None
    key = (base, model)
    with _lock:
        if key in _known:
            tokens, source = _known[key]
            return (tokens, source) if tokens else None
        done = _asking.get(key)
        start = done is None
        if start:
            done = _asking[key] = threading.Event()
    if start and not wait:
        threading.Thread(target=_run, args=(key, provider, model), daemon=True,
                         name="context-probe").start()
    elif start:
        _run(key, provider, model)
    if wait:
        done.wait(TIMEOUT_S * 5)
        with _lock:
            tokens, source = _known.get(key, (None, ""))
        return (tokens, source) if tokens else None
    return None


def learn_from_error(provider, model: str, message: str) -> int | None:
    """Keep the window a "prompt too long" refusal names, for the next turn."""
    n = window_in_error(message)
    base = getattr(provider, "base_url", "") or ""
    if n and base and model:
        with _lock:
            _known[(base, model)] = (n, "error")
        log.info("context window for %s learnt from a refusal: %d tokens", model, n)
    return n


def forget() -> None:
    with _lock:
        _known.clear()
        _asking.clear()
