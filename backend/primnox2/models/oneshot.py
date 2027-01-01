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
import urllib.request
from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlsplit

from . import gateway

log = logging.getLogger(__name__)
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
    # Why nothing came back at all: "error", or "later": a reply was wanted meanwhile,
    # and this can be asked again.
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


class SteppedAside(Exception):
    """Somebody wrote: their reply goes first."""


# What nobody waits for may take its time on a slow PC. A summary needed three minutes on four cores without a graphics
# card, was cut off after two, and so a long chat with a local model never had one (2026-12-24).
BACKGROUND_S = 900.0


def _post_and_step_aside(url: str, payload: dict, timeout: float) -> dict:
    """_http_post for work in the background: given up as soon as a reply waits for the model. With one slot, the next
    message stood behind a summary or the reading of a chat for as long as that took. Ollama, llama.cpp and LM Studio stop
    writing when the connection closes."""
    from . import local_slots
    at = urlsplit(url)
    conn = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(at.hostname or "127.0.0.1", at.port, timeout=timeout)
    got: dict = {}
    done = threading.Event()

    def ask() -> None:
        try:
            conn.request("POST", at.path, json.dumps(payload).encode("utf-8"), {"Content-Type": "application/json"})
            reply = conn.getresponse()
            got["status"], got["body"] = reply.status, reply.read()
        except Exception as e:                      # noqa: BLE001 - told to the one who asked, below
            got["error"] = e
        finally:
            done.set()

    threading.Thread(target=ask, name="primnox2-background-ask", daemon=True).start()
    try:
        while not done.wait(0.25):
            if local_slots.GATE.person_waits():
                if conn.sock is not None:
                    try:
                        conn.sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                raise SteppedAside()
    finally:
        conn.close()
    if (error := got.get("error")) is not None:
        raise error if isinstance(error, OSError) else OSError(str(error))
    if got["status"] >= 400:
        raise HttpError(got["status"], got["body"].decode("utf-8", "replace"))
    return json.loads(got["body"])


def _parse(text: str, schema: dict | None = None) -> dict | None:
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
            # Not strict: a line break inside a string, written as one, is as clear as "\\n".
            value = json.loads(c, strict=False)
        except (ValueError, TypeError, RecursionError):      # brackets nested thousands deep
            continue
        if isinstance(value, dict):
            return value
    return _one_string(text, schema or {})


def _one_string(text: str, schema: dict) -> dict | None:
    """{"summary": "tap "Sync this iPhone" and…"}: the quotes inside aren't marked as such, so it is no JSON, and
    where all that was asked for is one text there is only one thing it can mean. A summary of eighty messages was
    thrown away for a quoted button, twice in a row (2026-12-23)."""
    names = list(schema.get("properties") or {})
    if len(names) != 1 or schema["properties"][names[0]].get("type") != "string":
        return None
    m = re.search(r'\{\s*"%s"\s*:\s*"(.*)"\s*\}' % re.escape(names[0]), text, re.S)
    said = m.group(1) if m else _up_to_a_full_stop(text, names[0])
    if not said or not said.strip():
        return None
    inner = re.sub(r'(?<!\\)"', r'\"', said)
    try:
        return {names[0]: json.loads(f'"{inner}"', strict=False)}
    except ValueError:                                       # a lone backslash, as in C:\Users
        return {names[0]: said.replace("\\n", "\n").replace('\\"', '"')}


def _up_to_a_full_stop(text: str, name: str) -> str | None:
    """A long text that ran into the limit has no end quote. It is good up to its last full sentence: thrown away, a small
    model on a slow PC wrote the whole summary again, two and a half minutes more."""
    cut = re.search(r'\{\s*"%s"\s*:\s*"(.{200,})\Z' % re.escape(name), text, re.S)
    if cut is None:
        return None
    said = cut.group(1)
    end = max(said.rfind(mark) for mark in (". ", ".\\n", "\\n", ".\n", "\n", "! ", "? ", "। ", "。"))
    return said[:end + 1].rstrip("\\") if end > len(said) // 2 else None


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
        # on 127.0.0.1 (LiteLLM, say) forwards to the cloud.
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


def stays_here(conversation_id: str) -> bool:
    """A chat that was held with a model on this PC, and the one that would read it now is in the cloud. Nobody asked
    for that: a talk with a local model yesterday, a cloud model chosen since, and at the next start the cloud one read
    it for memory (2026-12-24). Goes on as soon as the chat does, with whichever model the person takes for it."""
    from ..chat import turns
    from . import routing
    if not turns.ran_here(conversation_id):
        return False
    profile = turns.model_profile_of(conversation_id)
    head = routing.head_candidate_for(profile) if profile else None
    provider = head.provider if head is not None else gateway.active_provider()[0]
    return not getattr(provider, "is_local", False)


def for_conversation(conversation_id: str | None) -> Callable[..., JsonResult]:
    """complete_json_for, bound to the model this conversation's replies use:
    for anything a chat or a Code session asks a model on its own behalf."""
    from functools import partial

    from ..chat import turns
    return partial(complete_json_for, turns.model_profile_of(conversation_id))


def on_this_pc(conversation_id: str | None) -> bool:
    """Whether the model this conversation's replies use runs here, and so does one thing at a time."""
    from ..chat import turns
    from . import routing
    profile = turns.model_profile_of(conversation_id)
    head = routing.head_candidate_for(profile) if profile else None
    provider = head.provider if head is not None else gateway.active_provider()[0]
    return bool(getattr(provider, "is_local", False)) or gateway.is_local_url(getattr(provider, "base_url", "") or "")


def words_for_conversation(conversation_id: str, system: str, asked: str, *, max_tokens: int) -> str | None:
    """A few words from the model this conversation's replies use, asked in the background. None: there was no answer.

    Not as JSON from one in the cloud: the schema and its instructions are longer than the answer. One on this PC is held to a schema,
    without which a small one explains itself."""
    from ..chat import turns
    if stays_here(conversation_id):
        return None                                 # held with a model on this PC: not shown to one in the cloud
    messages = [{"role": "system", "content": system}, {"role": "user", "content": asked}]
    if on_this_pc(conversation_id):
        got = for_conversation(conversation_id)(messages, {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
                                                max_tokens=max_tokens, timeout_s=60.0, background=True)
        said = (got.data or {}).get("name")
        return said if isinstance(said, str) else None
    profile = turns.model_profile_of(conversation_id)
    try:
        return "".join(gateway.stream_completion(messages, override_profile=profile) if profile else gateway.stream_completion(messages)).strip() or None
    except Exception as e:                          # noqa: BLE001 — said by the reply, if it is the same trouble
        log.info("a short question went unanswered: %s", e)
        return None


def complete_json(messages: list[dict], schema: dict, *, model: str | None = None,
                  base_url: str | None = None, max_tokens: int = 1024,
                  timeout_s: float = 180.0,
                  post: Callable[[str, dict, float], dict] | None = None,
                  allow_cloud: bool = False, background: bool = False) -> JsonResult:
    """`background`: nobody waits for this one. On this PC it gets longer, and gives way to a reply."""
    started = time.monotonic()
    target = _target(model, base_url)
    if allow_cloud and target == CLOUD_IS_ACTIVE:
        return _complete_json_cloud(messages, schema, started)
    if isinstance(target, str):
        return JsonResult(None, target, "", 0, 0, model)
    root, model = target
    if background:
        post, timeout_s = post or _post_and_step_aside, max(timeout_s, BACKGROUND_S)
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
                reply = _ask_local(post, root, payload, timeout_s)
        except SteppedAside:
            return JsonResult(None, "Put off: a reply was wanted.", raw, attempt, _ms(started), model, "later")
        except HttpError as e:
            return JsonResult(None, f"The local model returned an error ({e.status}).", raw,
                              attempt, _ms(started), model, "error")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return JsonResult(None, f"The local model didn't answer: {e}.", raw, attempt,
                              _ms(started), model, "error")
        raw = ((reply or {}).get("message") or {}).get("content") or ""
        data = _parse(raw, schema)
        if data is not None:
            return JsonResult(data, None, raw, attempt, _ms(started), model)
        payload = {**payload, "messages": list(messages) + [
            {"role": "assistant", "content": raw}, {"role": "user", "content": REPAIR_PROMPT}]}
    return JsonResult(None, "The model's answer wasn't valid JSON, even after one repair.",
                      raw, 2, _ms(started), model)


# Local servers without Ollama's own address, and what they take: "schema" (the shape is enforced) or "words" (it is
# asked for). LM Studio and llama.cpp are in Primnox's list of providers, and everything that wants one JSON object was
# sent to /api/chat, which they don't have: no long chat was ever summarised there, no chat read for memory, none
# given a title, and nothing said so (2026-12-24).
_speaks: "dict[str, str]" = {}
_THOUGHT = re.compile(r"<think>.*?</think>\s*", re.S | re.I)
ROOM_TO_THINK = 2_000           # tokens more, for a model that can't be told not to: cut off in a thought there is no answer


def _ask_local(post: Callable, root: str, payload: dict, timeout_s: float) -> dict:
    """One call to a server on this PC. Its reply as Ollama writes it: {"message": {"content": …}}."""
    if root not in _speaks:
        try:
            reply = post(f"{root}/api/chat", payload, timeout_s)
            # LM Studio answers 200 to an address it doesn't have, with {"error": "Unexpected endpoint or method"}.
            if isinstance(reply, dict) and (isinstance(reply.get("message"), dict) or "endpoint" not in str(reply.get("error") or "").lower()):
                return reply
        except HttpError as e:
            if e.status not in (404, 405, 501) or "model" in str(e).lower():        # Ollama says 404 of a model it hasn't got
                raise
        _speaks[root] = "schema"
    options = payload.get("options") or {}
    body = {"model": payload["model"], "messages": payload["messages"], "stream": False, "temperature": options.get("temperature", 0),
            "max_tokens": int(options.get("num_predict") or 1024) + ROOM_TO_THINK, "chat_template_kwargs": {"enable_thinking": False}}
    if _speaks[root] == "schema":
        try:
            return _as_ollama(post(f"{root}/v1/chat/completions", {**body, "response_format": {
                "type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": payload["format"]}}}, timeout_s))
        except HttpError as e:
            if e.status == 404:
                _speaks.pop(root, None)             # another server on this address by now
            if e.status not in (400, 422, 500, 501):
                raise
            _speaks[root] = "words"
    body.pop("chat_template_kwargs")
    return _as_ollama(post(f"{root}/v1/chat/completions", {**body, "messages": _with_instruction(payload["messages"], _IN_WORDS + json.dumps(payload["format"], separators=(",", ":")))}, timeout_s))


def _as_ollama(reply: dict) -> dict:
    choice = ((reply or {}).get("choices") or [{}])[0]
    return {"message": {"role": "assistant", "content": _THOUGHT.sub("", str((choice.get("message") or {}).get("content") or ""))}}


_IN_WORDS = ("Reply with only one JSON object that matches this JSON Schema: no prose before "
             "or after it, no code fence.\n")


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
    msgs = _with_instruction(messages, _IN_WORDS + json.dumps(schema, separators=(",", ":")))
    raw = ""
    for attempt in (1, 2):
        try:
            raw = "".join(gateway.stream_completion(msgs, override_profile=profile) if profile
                          else gateway.stream_completion(msgs))
        except Exception as e:  # noqa: BLE001 — errors are values here, as for Ollama
            log.warning("a structured call failed: %s", e)
            from ..kernel.scheduler import _classify        # the words the chat uses for the same failure
            return JsonResult(None, _classify(e)[1], raw, attempt, _ms(started), model, "error")
        data = _parse(raw, schema)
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
