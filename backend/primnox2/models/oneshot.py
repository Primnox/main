"""One structured call to a model: a JSON object, or a reason there isn't one.

Chat streams; planning a lesson, grading an answer or judging a reply wants a
single JSON object back. This sends Ollama's native `/api/chat` the schema as
`format`, thinking off (Gemma 4's reasoning would otherwise spend the token
budget before any JSON appears), and the context size Primnox uses for chat.

Two things it does not trust. The `format` constraint narrows what the model
writes but is not proof: output is parsed, unwrapped from a code fence if the
model added one, and on failure the model is asked once to send valid JSON.
And by default it is local only: with no local model there is no call,
rather than a quiet hop to a cloud provider. Study opts out of that
(`complete_json_any`, the owner's call): a lesson is planned on whatever model
is active, and a cloud one is reached through the gateway like a chat reply,
so failover and the Privacy Mirror apply to it too. A local model still gets
the native Ollama call, with the schema enforced as `format`.

Errors come back as values (`JsonResult.error`), never as exceptions: a
caller deciding between "repair", "fall back" and "give up" needs to branch
on the outcome, not catch it.
"""
from __future__ import annotations

import http.client
import json
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import partial
from typing import Callable

from . import gateway, spend

log = logging.getLogger(__name__)
_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
REPAIR_PROMPT = ("Your last answer was not valid JSON for the requested shape. "
                 "Reply again with only the corrected JSON object, nothing else.")


# Nobody waits for work done ahead, so it starts once the model has had nothing
# to do for this long (a lesson's own calls have shorter gaps than that), and
# gives up on ever getting a turn after the other.
QUIET_S = 3.0
SPARE_MAX_S = 60 * 60.0
# Long enough for an outline written at four words a second, which the time
# somebody is willing to sit and wait for one is not.
SPARE_TIMEOUT_S = 15 * 60.0
_LOOK_S = 0.25


class GaveWay(Exception):
    """A call let go of the model because something else wanted it."""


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
    # Why nothing came back at all: "limit" (today's money is spent) or "error".
    # None when the model answered, even if the answer was no use.
    unanswered: str | None = None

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


def _others_want_it() -> bool:
    from . import local_slots
    now = local_slots.GATE.snapshot()
    return now["waiting"] > 0 or now["busy"] > 1        # one of the busy is the call that asks


def _http_post_giving_way(url: str, payload: dict, timeout: float, *, wanted: Callable[[], bool]) -> dict:
    """_http_post that hangs up as soon as anything else is in line for the
    model, unless what it is for is wanted by then. Ollama stops working on an
    answer nobody is there to take."""
    at = urllib.parse.urlsplit(url)
    connection = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(
        at.hostname or "127.0.0.1", at.port, timeout=timeout)
    got: dict = {}

    def ask() -> None:
        try:
            connection.request("POST", at.path, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
            reply = connection.getresponse()
            got.update(status=reply.status, body=reply.read())
        except Exception as e:  # noqa: BLE001 - raised again below, on the thread that asked
            got["error"] = e

    asking = threading.Thread(target=ask, name="primnox2-spare-call", daemon=True)
    asking.start()
    try:
        while asking.is_alive():
            asking.join(_LOOK_S)
            if asking.is_alive() and _others_want_it() and not wanted():
                raise GaveWay()
    finally:
        if asking.is_alive() and connection.sock is not None:
            try:
                connection.sock.shutdown(socket.SHUT_RDWR)      # close() alone leaves the reader waiting
            except OSError:
                pass
            asking.join(5)
        connection.close()
    if "error" in got:
        e = got["error"]
        raise e if isinstance(e, OSError) else OSError(str(e) or type(e).__name__)
    if got["status"] >= 400:
        raise HttpError(got["status"], got["body"].decode("utf-8", "replace"))
    return json.loads(got["body"])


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


# Why there is no local model to call: a setting the person changes, not a
# model that failed. Callers say these as they are, without "check that
# Ollama is running" after them — which contradicted "choose a local model".
NO_LOCAL_MODEL = "No local model is selected. Choose one in Settings › Models."
CLOUD_IS_ACTIVE = ("Study lessons are planned on a local model, and the active model is "
                   "in the cloud. Choose a local model in Settings › Models.")
NOT_ON_THIS_PC = "Study lessons are planned on a local model, and that address isn't on this PC."
SETUP_ERRORS = frozenset({NO_LOCAL_MODEL, CLOUD_IS_ACTIVE, NOT_ON_THIS_PC})


def _target(model: str | None, base_url: str | None) -> tuple[str, str] | str:
    """(root URL, model) for the call, or why there is no local model."""
    if not base_url:
        provider, active_model = gateway.active_provider()
        base_url = getattr(provider, "base_url", "") or ""
        model = model or active_model
        if not base_url:
            return NO_LOCAL_MODEL
        # The provider knows what an address can't show: a gateway listening
        # on 127.0.0.1 (OmniRoute, LiteLLM) forwards to the cloud.
        on_device = getattr(provider, "is_local", None)
        if not (on_device if isinstance(on_device, bool) else gateway.is_local_url(base_url)):
            return CLOUD_IS_ACTIVE
    elif not gateway.is_local_url(base_url):
        return NOT_ON_THIS_PC
    root = base_url.rstrip("/")
    root = root[:-3] if root.endswith("/v1") else root
    if not model:
        return NO_LOCAL_MODEL
    return root, model


def active_is_local() -> bool:
    """Whether the active model runs on this PC (an Ollama-style local engine)."""
    return not isinstance(_target(None, None), str)


def complete_json_any(messages: list[dict], schema: dict, **kw) -> JsonResult:
    """complete_json on the active model wherever it runs: Study's calls."""
    return complete_json(messages, schema, allow_cloud=True, **kw)


def complete_json_spare(messages: list[dict], schema: dict, *, wanted: Callable[[], bool] = lambda: False,
                        gone: Callable[[], bool] = lambda: False, **kw) -> JsonResult:
    """complete_json for something nobody has asked for yet: on this computer's
    model or not at all, and only while nothing else needs it. It waits for a
    quiet moment, and if a chat, a question or anything else gets in line
    meanwhile it hangs up and starts over after them.

    Once `wanted` says somebody is waiting for it after all, it is a call like
    any other. `gone` ends it."""
    from . import local_slots
    started = time.monotonic()
    quiet_since: float | None = None
    while not gone():
        if wanted():
            return complete_json_any(messages, schema, **kw)
        now = time.monotonic()
        if now - started > SPARE_MAX_S:
            return JsonResult(None, "The model was busy with other things.", "", 0, _ms(started), None, "error")
        line = local_slots.GATE.snapshot()
        if line["busy"] or line["waiting"]:
            quiet_since = None
        elif quiet_since is None:
            quiet_since = now
        if quiet_since is None or now - quiet_since < QUIET_S:
            time.sleep(_LOOK_S)
            continue
        try:
            return complete_json(messages, schema, post=partial(_http_post_giving_way, wanted=wanted),
                                 **{**kw, "timeout_s": max(SPARE_TIMEOUT_S, kw.get("timeout_s", 0))})
        except GaveWay:
            quiet_since = None
    return JsonResult(None, "It is no longer wanted.", "", 0, _ms(started), None, "error")


def complete_json_for(profile: str | None, messages: list[dict], schema: dict, **kw) -> JsonResult:
    """complete_json on the model a conversation runs on, by the route its own
    replies take.

    For work done on a conversation's behalf (its summary). The active model
    was used before, whatever the chat ran on: a chat on a local model, with a
    cloud model active, had its older turns sent to the cloud to be summarised,
    breaking "local never falls back to cloud". A named profile now goes
    through gateway.stream_completion(override_profile=...), whose chain is the
    one that chat's replies use, so it reaches nothing they would not; an
    on-device one is asked directly, with the schema enforced.
    `profile` None, or one that no longer resolves, is the active model, as
    for a reply."""
    if not profile:
        return complete_json_any(messages, schema, **kw)
    from . import routing
    head = routing.head_candidate_for(profile)
    if head is None:
        return complete_json_any(messages, schema, **kw)
    base_url = getattr(head.provider, "base_url", "") or ""
    on_device = getattr(head.provider, "is_local", None)
    if base_url and (on_device if isinstance(on_device, bool) else gateway.is_local_url(base_url)):
        return complete_json(messages, schema, model=head.model, base_url=base_url, **kw)
    return _complete_json_cloud(messages, schema, time.monotonic(), profile=profile, model=head.model)


def for_conversation(conversation_id: str | None) -> Callable[..., JsonResult]:
    """complete_json_for, bound to the model this conversation's replies use:
    for anything a chat or a Code session asks a model on its own behalf."""
    from ..chat import turns
    return partial(complete_json_for, turns.model_profile_of(conversation_id))


def complete_json(messages: list[dict], schema: dict, *, model: str | None = None,
                  base_url: str | None = None, max_tokens: int = 1024,
                  timeout_s: float = 180.0,
                  post: Callable[[str, dict, float], dict] | None = None,
                  allow_cloud: bool = False) -> JsonResult:
    started = time.monotonic()
    target = _target(model, base_url)
    if allow_cloud and target == CLOUD_IS_ACTIVE:
        return _complete_json_cloud(messages, schema, started)
    if isinstance(target, str):
        return JsonResult(None, target, "", 0, 0, model, "error")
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
            from . import local_slots
            with local_slots.slot():
                reply = post(f"{root}/api/chat", payload, timeout_s)
        except HttpError as e:
            return JsonResult(None, f"The local model returned an error ({e.status}).", raw,
                              attempt, _ms(started), model, "error")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return JsonResult(None, f"The local model didn't answer: {e}.", raw, attempt,
                              _ms(started), model, "error")
        raw = ((reply or {}).get("message") or {}).get("content") or ""
        data = _parse(raw)
        if data is not None:
            return JsonResult(data, None, raw, attempt, _ms(started), model)
        payload = {**payload, "messages": list(messages) + [
            {"role": "assistant", "content": raw}, {"role": "user", "content": REPAIR_PROMPT}]}
    return JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.",
                      raw, 2, _ms(started), model)


def _with_instruction(messages: list[dict], instruction: str) -> list[dict]:
    """The messages with `instruction` added to the system prompt."""
    out = [dict(m) for m in messages]
    if out and out[0].get("role") == "system" and isinstance(out[0].get("content"), str):
        out[0]["content"] = f"{out[0]['content']}\n\n{instruction}"
        return out
    return [{"role": "system", "content": instruction}, *out]


def _complete_json_cloud(messages: list[dict], schema: dict, started: float, *,
                         profile: str | None = None, model: str | None = None) -> JsonResult:
    """The active cloud model, through the gateway (failover, health, Privacy Mirror).

    A cloud API has no `format` to hold it to the schema, so the schema goes in
    the prompt; the reply is parsed and repaired exactly as Ollama's is.
    """
    if model is None:
        _, model = gateway.active_provider()
    msgs = _with_instruction(messages, (
        "Reply with only one JSON object that matches this JSON Schema: no prose before "
        "or after it, no code fence.\n" + json.dumps(schema, separators=(",", ":"))))
    raw = ""
    for attempt in (1, 2):
        try:
            raw = "".join(gateway.stream_completion(msgs, override_profile=profile) if profile
                          else gateway.stream_completion(msgs))
        except spend.LimitReached as e:      # already a sentence that says what to do
            return JsonResult(None, str(e), raw, attempt, _ms(started), model, "limit")
        except Exception as e:  # noqa: BLE001 — errors are values here, as for Ollama
            log.warning("a structured call failed: %s", e)
            from ..kernel.scheduler import _classify        # the words the chat uses for the same failure
            return JsonResult(None, _classify(e)[1], raw, attempt, _ms(started), model, "error")
        data = _parse(raw)
        if data is not None:
            return JsonResult(data, None, raw, attempt, _ms(started), model)
        # A blank reply has nothing to correct, and some suppliers refuse an empty
        # assistant message: the same question is simply asked again.
        if raw.strip():
            msgs = msgs + [{"role": "assistant", "content": raw},
                           {"role": "user", "content": REPAIR_PROMPT}]
    if not raw.strip():
        return JsonResult(None, "The model sent back an empty reply, twice.", raw, 2, _ms(started), model, "error")
    return JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.",
                      raw, 2, _ms(started), model)


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
