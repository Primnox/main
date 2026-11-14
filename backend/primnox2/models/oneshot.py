"""One structured call to the LOCAL model: a JSON object, or a reason there isn't one.

Chat streams; planning a lesson, grading an answer or judging a reply wants a
single JSON object back. This sends Ollama's native `/api/chat` the schema as
`format`, thinking off (Gemma 4's reasoning would otherwise spend the token
budget before any JSON appears), and the context size Primnox uses for chat.

Two things it does not trust. The `format` constraint narrows what the model
writes but is not proof: output is parsed, unwrapped from a code fence if the
model added one, and on failure the model is asked once to send valid JSON.
And it is local by default. These calls carry the learner's own material, so
with no local model there is no call, rather than a quiet hop to a cloud
provider. Study can use the active cloud model once the learner has said so
(Settings key "study.cloud_ok", turned on from the Study screen): a build
shipped without local models would otherwise have no way to write a lesson.
That consent is Study's alone; other callers stay local. Those cloud calls go
through the Privacy Mirror like a chat turn (_complete_in_cloud).

Errors come back as values (`JsonResult.error`), never as exceptions: a
caller deciding between "repair", "fall back" and "give up" needs to branch
on the outcome, not catch it.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from . import gateway

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
REPAIR_PROMPT = ("Your last answer was not valid JSON for the requested shape. "
                 "Reply again with only the corrected JSON object, nothing else.")


class HttpError(Exception):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status


@dataclass
class JsonResult:
    data: dict | None
    error: str | None
    raw: str
    attempts: int
    duration_ms: int
    model: str | None = None

    @property
    def ok(self) -> bool:
        return self.data is not None


def _http_post(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode("utf-8", "replace")) from e


def _parse(text: str) -> dict | None:
    text = (text or "").strip()
    candidates = [text]
    fenced = _FENCE.search(text)
    if fenced:
        candidates.insert(0, fenced.group(1).strip())
    brace = text.find("{")
    if brace > 0:
        candidates.append(text[brace:text.rfind("}") + 1])
    for c in candidates:
        try:
            value = json.loads(c)
        except (ValueError, TypeError):
            continue
        if isinstance(value, dict):
            return value
    return None


def _target(model: str | None, base_url: str | None) -> tuple[str, str] | str:
    """(root URL, model) for the call, or why there is no local model."""
    if not base_url:
        provider, active_model = gateway.active_provider()
        base_url = getattr(provider, "base_url", "") or ""
        model = model or active_model
        if not base_url:
            return "No local model is selected. Choose one in Settings › Models."
        # The provider knows what an address can't show: a gateway listening
        # on 127.0.0.1 (OmniRoute, LiteLLM) forwards to the cloud.
        on_device = getattr(provider, "is_local", None)
        if not (on_device if isinstance(on_device, bool) else gateway.is_local_url(base_url)):
            return ("Study lessons are planned on a local model, and the active model is "
                    "in the cloud. Let Study use it from the Study screen, or choose a "
                    "local model in Settings › Models.")
    elif not gateway.is_local_url(base_url):
        return "Study lessons are planned on a local model, and that address isn't on this PC."
    root = base_url.rstrip("/")
    root = root[:-3] if root.endswith("/v1") else root
    if not model:
        return "No local model is selected. Choose one in Settings › Models."
    return root, model


def study_cloud_allowed() -> bool:
    """Settings › "study.cloud_ok"; off unless the learner turned it on."""
    return (os.getenv("PRIMNOX2_STUDY_CLOUD") or "off").strip().lower() == "on"


def complete_json_for_study(messages: list[dict], schema: dict, **kw) -> JsonResult:
    """Study's calls: the local model, or the active cloud model once allowed.
    Local calls go through complete_json unchanged, so whatever stands in for
    it (a test's fake model) sees exactly what it always did."""
    if study_cloud_allowed():
        return complete_json(messages, schema, allow_cloud=True, **kw)
    return complete_json(messages, schema, **kw)


def complete_json(messages: list[dict], schema: dict, *, model: str | None = None,
                  base_url: str | None = None, max_tokens: int = 1024,
                  timeout_s: float = 180.0,
                  post: Callable[[str, dict, float], dict] | None = None,
                  allow_cloud: bool = False, provider=None) -> JsonResult:
    started = time.monotonic()
    if allow_cloud and not base_url:
        cloud = provider or _cloud_provider()
        if cloud is not None:
            return _complete_in_cloud(cloud, model, messages, schema, started)
    target = _target(model, base_url)
    if isinstance(target, str):
        return JsonResult(None, target, "", 0, 0, model)
    root, model = target
    post = post or _http_post
    from ..settings import tunables
    payload = {
        "model": model, "messages": list(messages), "stream": False, "think": False,
        "format": schema,
        "options": {"num_ctx": int(tunables.get("models.ollama_context")),
                    "num_predict": max_tokens, "temperature": 0},
    }
    raw = ""
    for attempt in (1, 2):
        try:
            reply = post(f"{root}/api/chat", payload, timeout_s)
        except HttpError as e:
            return JsonResult(None, f"The local model returned an error ({e.status}).", raw,
                              attempt, _ms(started), model)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return JsonResult(None, f"The local model didn't answer: {e}.", raw, attempt,
                              _ms(started), model)
        raw = ((reply or {}).get("message") or {}).get("content") or ""
        data = _parse(raw)
        if data is not None:
            return JsonResult(data, None, raw, attempt, _ms(started), model)
        payload = {**payload, "messages": list(messages) + [
            {"role": "assistant", "content": raw}, {"role": "user", "content": REPAIR_PROMPT}]}
    return JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.",
                      raw, 2, _ms(started), model)


def _cloud_provider():
    """The active provider when it is a real one off this machine, else None
    (a local provider takes the native route below; echo answers nothing)."""
    provider, _ = gateway.active_provider()
    if isinstance(provider, gateway.EchoProvider):
        return None
    on_device = getattr(provider, "is_local", None)
    if on_device if isinstance(on_device, bool) else gateway.is_local_url(getattr(provider, "base_url", "") or ""):
        return None
    return provider


def _complete_in_cloud(provider, model: str | None, messages: list[dict], schema: dict,
                       started: float) -> JsonResult:
    """The same contract over a chat provider's own stream. Cloud APIs differ
    in how (and whether) they constrain output to a schema, so the schema goes
    in the instructions and the reply is held to it the same way as locally:
    parsed, unwrapped, and repaired once.

    It leaves through the Privacy Mirror, as a chat turn does (the gateway's
    own scrub, so the setting and its fail-open behaviour are the same): the
    learner's words and pages go out with names, emails and the like as
    placeholders, and the parsed answer gets the originals back. The schema
    line and Study's instructions are Primnox's own text and go as written;
    the learner's brief is in the user message for that reason (prompts.py).
    The reply is parsed before it is restored: a restored value with a quote
    or a backslash in it would otherwise break the JSON around it."""
    model = model or getattr(provider, "model", None)
    sess, outbound = gateway._scrub_outbound(messages)
    shape = ("Reply with only a JSON object that matches this JSON Schema, with no "
             "other text:\n" + json.dumps(schema, separators=(",", ":")))
    ask = [{"role": "system", "content": shape}, *outbound]
    raw = ""
    for attempt in (1, 2):
        try:
            raw = "".join(provider.stream(ask, model=model))
        except Exception as e:  # a provider error is an outcome here, not a crash
            return JsonResult(None, f"The cloud model didn't answer: {e}.", _restore(sess, raw),
                              attempt, _ms(started), model)
        data = _parse(raw)
        if data is not None:
            return JsonResult(_restore(sess, data), None, _restore(sess, raw), attempt,
                              _ms(started), model)
        # The model is shown its own reply as it wrote it, placeholders and all.
        ask = [*ask, {"role": "assistant", "content": raw}, {"role": "user", "content": REPAIR_PROMPT}]
    return JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.",
                      _restore(sess, raw), 2, _ms(started), model)


def _restore(sess, value):
    """Put the originals back for the placeholders a scrub handed out, in a
    string or in every string inside parsed JSON (keys included)."""
    if sess is None:
        return value
    if isinstance(value, str):
        return sess.rehydrate(value)
    if isinstance(value, list):
        return [_restore(sess, v) for v in value]
    if isinstance(value, dict):
        return {_restore(sess, k): _restore(sess, v) for k, v in value.items()}
    return value


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
