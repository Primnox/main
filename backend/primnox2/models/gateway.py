"""Model Gateway + Capability Layer — CRS/1.0 §13.1, §13.2 and ARCH §5.

Two invariants:

  §13.1.1  No code outside this package branches on provider name.
  §13.2.2  This is the ONLY place the local/cloud decision is made and the
           only place PII scrubbing is applied. One gate, one audit point.

The capability layer exists because V1 already had one by accident: brain.py
discovered tool-calling support by parsing HTTP 400 bodies and caching the
answer. This makes that explicit, and adds emulation for models that cannot
call tools natively.
"""
from __future__ import annotations

import functools
import itertools
import json
import logging
import os
import hashlib
import re
import socket
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Literal

from . import failures, health, keep_alive, local_slots, memory_probe, routing, suppliers

log = logging.getLogger("primnox2.routing.gateway")



# Python's urllib follows a redirect and carries every header with it, the
# Authorization header included, to whatever host the redirect names. A
# provider URL that redirects elsewhere (a moved endpoint, a captive portal, a
# typo'd domain that is now someone else's) would hand that host the user's API
# key. Installed once for the whole backend: a redirect to a different host, or
# from https down to http, loses the key headers first; http -> https on the
# same host keeps them.
_KEY_HEADERS = frozenset({"authorization", "x-api-key", "api-key", "x-goog-api-key", "proxy-authorization"})


class _KeySafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is None:
            return None
        from urllib.parse import urlsplit
        old, nxt = urlsplit(req.full_url), urlsplit(newurl)
        moved = (old.hostname or "").lower() != (nxt.hostname or "").lower()
        downgraded = old.scheme == "https" and nxt.scheme != "https"
        if moved or downgraded:
            for store in (new.headers, new.unredirected_hdrs):
                for name in [k for k in store if k.lower() in _KEY_HEADERS]:
                    del store[name]
            log.warning("a provider request was redirected to another host; its key was not sent there")
        return new


urllib.request.install_opener(urllib.request.build_opener(_KeySafeRedirect, keep_alive.Https, keep_alive.Http))


# ── Effort (tracker 9.16) ────────────────────────────────────────────────────
# How hard the model thinks on this turn: a Code session's own setting, set by
# the scheduler around the turn (kernel/scheduler.py _run) and read by each
# provider below. A context variable, not an argument, so the many calls
# between the scheduler and a provider need no new parameter, and work on
# other threads (titles, summaries) never picks it up.
#   auto    nothing changes: Settings' thinking choice and the model's default
#   low     thinking off, for quick edits
#   medium  thinking on (Anthropic: 2k-token budget)
#   high    thinking on, longest (Anthropic: 8k; OpenAI-style and gpt-oss: "high")
EFFORTS = ("auto", "low", "medium", "high")
_effort: ContextVar[str] = ContextVar("primnox_effort", default="auto")
_ANTHROPIC_THINKING = {"medium": 2048, "high": 8192}


def turn_effort() -> str:
    value = _effort.get()
    return value if value in EFFORTS else "auto"


# What `auto` comes to for this request (auto_effort.py), or "" for the model's own default. Apart from
# the chosen effort, because only a hosted model gets it: on this computer Settings has a thinking
# switch, and thinking there can take minutes.
_auto_effort: ContextVar[str] = ContextVar("primnox_auto_effort", default="")
# (server, model) that answered 400 to `reasoning_effort` and then answered without it. Asked with it
# at every step, each step was two requests.
_no_effort: "set[tuple[str, str]]" = set()


# Set for the step after one that was stopped for planning without end.
_act_now: ContextVar[bool] = ContextVar("primnox_act_now", default=False)


@contextmanager
def act_now(value: bool):
    """Run the calls inside with as little thought as the service allows, whatever was chosen: the plan is
    made and is sent back with them. Told in words to act, the model planned again, three times over, and
    two pages in three were never written (2026-12-22). "low" and not off: with thinking off, DeepSeek is
    not shown its earlier thoughts either, and the plan is lost."""
    token = _act_now.set(bool(value))
    try:
        yield
    finally:
        _act_now.reset(token)


# Set for what only has to be written down, such as a summary of a chat.
_no_thinking: ContextVar[bool] = ContextVar("primnox_no_thinking", default=False)
# (server, model) that refused "none".
_must_think: "set[tuple[str, str]]" = set()


@contextmanager
def without_thinking():
    """Run the calls inside without any thought first. Left to itself DeepSeek counted the words of a 900-token
    summary for 17,354 tokens and 70 seconds, "low" was no better, and the summary of a chat was thirty messages
    behind the chat (2026-12-23). Without, 4 to 8 seconds, and the same summary."""
    token = _no_thinking.set(True)
    try:
        yield
    finally:
        _no_thinking.reset(token)


def effort_for_request(is_local: bool) -> str:
    if _no_thinking.get() and not is_local:
        return "none"
    if _act_now.get() and not is_local:
        return "low"
    chosen = turn_effort()
    return chosen if chosen != "auto" or is_local else _auto_effort.get() or "auto"


def think_harder() -> None:
    """The work turned out difficult (a project's check failed): more thought for the rest of this turn,
    unless the person chose how much."""
    from ..settings import tunables
    if turn_effort() == "auto" and tunables.get("models.auto_effort"):
        _auto_effort.set("medium")


@contextmanager
def effort(value: str | None, automatic: str | None = None):
    """Run the calls inside at this effort (None or unknown: auto, which comes to `automatic`)."""
    token = _effort.set(value if value in EFFORTS else "auto")
    auto = _auto_effort.set(automatic if automatic in EFFORTS else "")
    try:
        yield
    finally:
        _effort.reset(token)
        _auto_effort.reset(auto)


# The conversation the calls inside belong to (kernel/scheduler.py `_run`). OpenRouter
# keeps one session on one provider when told which session it is (its `session_id`),
# and a provider only reads back what it cached itself: without it, a conversation
# could move between providers from step to step and miss the cache every time.
_conversation: ContextVar[str] = ContextVar("primnox_conversation", default="")


@contextmanager
def conversation(conversation_id: str | None):
    token = _conversation.set(conversation_id or "")
    try:
        yield
    finally:
        _conversation.reset(token)


def about_to_be_written_to(conversation_id: str) -> None:
    """Somebody has begun a message in this chat: the Privacy Mirror's model starts loading, when the
    message is going to need it.

    It was loaded for the first message to a hosted model, which waited for it: 4 to 5 s on a server, and
    more on a laptop. Loading it as Primnox starts would take 500 MB from everybody who only came to read.
    It holds nothing up: 0.3 s at the longest while it loads (2026-12-23)."""
    from ..privacy import mirror
    if mirror.model_status() not in ("not_started", "loading"):         # loading: perhaps only its files (mirror.fetch_ahead)
        return
    try:
        from ..chat import turns
        from ..context import service as context
        from ..settings import service as settings_service
        with conversation(conversation_id):
            if (settings_service.mirror_on() and not _is_code_session()
                    and not context.provider_for(turns.model_profile_of(conversation_id))[0].is_local):
                mirror.start_model_loading()
    except Exception:                                       # noqa: BLE001 - then it loads with the message, as before
        logging.getLogger(__name__).debug("could not tell whether the Privacy Mirror will be needed", exc_info=True)


def _is_code_session() -> bool:
    """Whether this request is a Code session's work, which goes out without the Privacy Mirror.

    The owner's decision, 2026-12-22. On large projects the Mirror was busy in two of every three
    samples of a request, at about a millisecond a word-piece of new code, and it took words of
    code for people ("sans", "Pomodoro"). Chats, and what memory reads from any conversation, still
    pass it. In doubt, no: the request is scrubbed."""
    cid = _conversation.get()
    if not cid:
        return False
    try:
        from ..coding import sessions
        return sessions.folder_for(cid) is not None
    except Exception:                                       # noqa: BLE001 - then it is scrubbed
        return False


# The end of one step's thinking, where its conclusions are: about 8,000 tokens.
KEEP_THINKING = 32_000


def own_thinking(text: str) -> dict:
    """What a step thought, to sit beside its reply in the messages ({"thinking": …}), or nothing.

    Without it the model started every step of a request not knowing what it had worked out in the one
    before. Measured 2026-12-22 on DeepSeek V4.1 Flash, adding a dialect to a large project: up to 91,000
    characters of planning in a step, again and again, and no file written in 15 minutes. Code sessions
    only: elsewhere it would be more text for the Privacy Mirror to read."""
    text = (text or "").strip()
    return {"thinking": text[-KEEP_THINKING:]} if text and _is_code_session() else {}


def step_record(exchange: "list[tuple[dict, str]]", after: str = "") -> "tuple[dict, dict]":
    """What one step called and what each call answered, to sit beside the text of its two messages
    (the model's and the results'), so that a hosted model can be sent them as calls (`_as_calls`).
    `after`: words that follow the results and are no tool's, such as a note the person typed."""
    if not exchange or not _is_code_session():
        return {}, {}
    return ({"calls": [{"name": c["name"], "arguments": c.get("arguments") or {}} for c, _ in exchange]},
            {"results": [text for _, text in exchange], "after": after})


_OWN_FIELDS = ("thinking", "calls", "results", "after", "pictured")
_CALL_BLOCK = re.compile(r'\s*<tool\s+name="[^"]*"\s*>.*?</tool>\s*', re.S)


def _with_thinking(messages: list[dict], base_url: str) -> list[dict]:
    """`own_thinking` under the name the service reads it by, and our other fields taken out: a service
    may refuse one it doesn't know. Checked with a word only the thinking held: through OpenRouter
    the model recalls it from `reasoning` and not from `reasoning_content`."""
    if not any(k in m for m in messages for k in _OWN_FIELDS):
        return messages
    name = "reasoning" if suppliers.is_openrouter(base_url) else ""
    return [{**{k: v for k, v in m.items() if k not in _OWN_FIELDS}, **({name: m["thinking"]} if name and m.get("thinking") else {})}
            for m in messages]


def _as_calls(messages: list[dict], offered: "list | None" = None) -> list[dict]:
    """The steps of a Code request in the service's own form: `tool_calls`, and a `tool` message for each
    answer. As text, in our form, the model saw one way of calling in its history and used another
    itself, and mixed them: 62 of 2,259 calls came with the end of a JSON object in the command
    ('pytest -q", "description": "Run the tests"}'), 2026-12-22. One of a tool that isn't `offered` stands as it was
    made, through use_tool: a service may refuse a history with a function the request doesn't have."""
    from ..tools.registry import USE_TOOL
    names = {t["function"]["name"] for t in offered or () if isinstance(t, dict) and t.get("function")}

    def made_as(call: dict) -> tuple[str, dict]:
        if USE_TOOL in names and call["name"] not in names:
            return USE_TOOL, {"tool": call["name"], "arguments": call["arguments"]}
        return call["name"], call["arguments"]

    out: list[dict] = []
    made = 0
    for i, m in enumerate(messages):
        answers = messages[i + 1].get("results") if i + 1 < len(messages) else None
        if m.get("role") == "assistant" and m.get("calls") and answers and len(answers) == len(m["calls"]):
            ids = [f"call_{made + n}" for n in range(len(answers))]
            made += len(answers)
            out.append({**m, "content": _CALL_BLOCK.sub("\n", m.get("content") or "").strip(),
                        "tool_calls": [{"id": at, "type": "function", "function": {
                            "name": name, "arguments": json.dumps(given, ensure_ascii=False)}}
                            for at, (name, given) in zip(ids, map(made_as, m["calls"]))]})
            out += [{"role": "tool", "tool_call_id": at, "content": text} for at, text in zip(ids, answers)]
        elif m.get("results") and i and messages[i - 1].get("calls") and len(messages[i - 1]["calls"]) == len(m["results"]):
            # A tool's answer is words only, so what it saw comes after it.
            said = "\n\n".join(x for x in (
                f"[the pictures: {m['pictured']}]" if m.get("images") else
                "[pictures of an earlier version, no longer sent]" if m.get("pictured") else "", (m.get("after") or "").strip()) if x)
            if said:
                out.append({"role": "user", "content": said, **({"images": m["images"]} if m.get("images") else {})})
        else:
            out.append(m)
    return out


@functools.lru_cache(maxsize=32)
def _without_our_grammar(prompt: str) -> str:
    """The prompt without how to write a call as text, for a model that is given the tools as its own."""
    start, end = prompt.find("You can use tools. To call one, reply with exactly this block"), prompt.find("Rules:\n- Calls that only read")
    if start < 0 or end < start:
        return prompt
    said = prompt[:start] + "You can use tools: call them as functions, never as text in your reply.\n\n" + prompt[end:]
    for line in ("- The JSON must be valid and on its own lines.\n", "- Always close the block with </tool>. An unclosed block is discarded.\n"):
        said = said.replace(line, "", 1)
    # One whose description is too long to send beside the request stays here, by name.
    said = re.sub(r'^<tool name="([\w.-]+)">(\{.*\})</tool>', r"\1 \2", said, flags=re.M)
    return said.replace("each in its own block", "each its own call").replace(
        'Ask for one with <tool name="read_skill">{"name": "…"}</tool> if', "Ask for one with read_skill if")


def _session_key() -> str:
    """The conversation as OpenRouter's session id: a hash, so no Primnox id leaves the PC."""
    cid = _conversation.get()
    return hashlib.sha256(f"primnox:{cid}".encode()).hexdigest()[:32] if cid else ""


# Words that ask for more thought, as Claude Code reads them. Only phrases a person
# writes on purpose: "what do you think" must not change anything.
_THINK_HIGH = re.compile(r"\b(?:ultrathink|think (?:harder|really hard|very hard|super hard|as hard as you can)"
                         r"|think long and hard)\b", re.I)
_THINK_MEDIUM = re.compile(r"\b(?:think hard|think deeply|think carefully|think it through|think step by step)\b", re.I)
_EFFORT_RANK = {"auto": 0, "low": 1, "medium": 2, "high": 3}


def effort_from_words(text: str, current: str | None) -> str | None:
    """The effort a message asks for in words, never lower than `current`."""
    asked = "high" if _THINK_HIGH.search(text or "") else "medium" if _THINK_MEDIUM.search(text or "") else None
    if asked is None:
        return current
    return asked if _EFFORT_RANK[asked] > _EFFORT_RANK.get(current or "auto", 0) else current


def _ollama_think(model: str | None, base: object) -> object:
    """What `think` an Ollama request carries at this turn's effort, or `base`
    (the Settings choice; None for none) on auto."""
    e = turn_effort()
    if e == "auto":
        return base
    if e == "low":
        return False
    # gpt-oss takes a level and ignores true/false.
    return e if "gpt-oss" in (model or "").lower() else True


def _temperature() -> float:
    """The configured sampling temperature.

    Imported late, like the other settings reads in this module, because the
    settings package pulls the model catalogue back in.
    """
    from ..settings import tunables
    return float(tunables.get("models.temperature"))


def _hosted_temperature() -> dict:
    """The temperature for a hosted model; in a Code session its own, unless the person set one.

    Our default is 0, which was measured on a very small local model. At 0 a thinking model can fall
    into writing the same thing for ever. Measured 2026-12-22, DeepSeek V4.1 Flash in Code sessions:
    a command 409,306 characters long (415 s), and a test file of 27,857 near-identical lines."""
    from ..settings import tunables
    value = _temperature()
    if value == tunables.REGISTRY["models.temperature"].default and _is_code_session():
        return {}
    return {"temperature": value}


def _ollama_context() -> int:
    from ..settings import tunables
    return int(tunables.get("models.ollama_context"))


def warm_local_model(timeout: float = 600.0) -> str:
    """Load the active local model now, at the context size turns will use.

    Without it the first message after starting the app waited for Ollama to
    load the model (seconds on a GPU, far longer on a CPU). Loading it at the
    wrong size would not help: a later request with a different num_ctx makes
    Ollama load it again. Returns what happened, for the boot log. Never raises.
    """
    import urllib.request
    try:
        provider, model = active_provider()
    except Exception as exc:                                  # pragma: no cover
        return f"skipped ({exc})"
    if not getattr(provider, "is_ollama", False):
        return "skipped (not a local Ollama model)"
    root = provider.base_url[:-3] if provider.base_url.endswith("/v1") else provider.base_url
    load = {k: v for k, v in ollama_load_options().items() if k != "think"}
    body = json.dumps({"model": model or provider.model, "prompt": "", "stream": False,
                       "options": {"num_ctx": _ollama_context()}, **load}).encode()
    try:
        req = urllib.request.Request(f"{root}/api/generate", data=body,
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": USER_AGENT})
        started = time.time()
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
        return f"{model or provider.model} loaded in {time.time() - started:.1f}s"
    except Exception as exc:
        return f"not loaded ({exc})"


def ollama_load_options() -> dict:
    """What every native Ollama request carries besides the messages: how long
    the model stays loaded, and thinking when the user chose it (see
    models.ollama_think; unset leaves the model's own default)."""
    from ..settings import tunables
    out = {"keep_alive": f"{int(tunables.get('models.ollama_keep_alive_minutes'))}m"}
    think = int(tunables.get("models.ollama_think"))
    if think:
        out["think"] = think == 2
    return out


# Where an Ollama with no `kind` on its profile is recognised from. Read from
# the same variable Ollama itself reads, so a moved server is still found.
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if "://" not in OLLAMA_HOST:
    OLLAMA_HOST = f"http://{OLLAMA_HOST}"


Support = Literal["native", "emulated", "none"]

# Loopback in its three spellings. ONE definition, because "is this local"
# decides both whether the payload is scrubbed and whether the failover chain
# may leave the machine — two answers that must never be able to disagree
# about the same URL. It was duplicated in both provider classes before the
# chain existed, when only the first of those two questions was being asked.
_LOCAL_RE = re.compile(r"https?://(127\.0\.0\.1|localhost|\[::1\])")   # kept for callers that import it


def is_local_url(base_url: str) -> bool:
    """Whether the URL's HOST is this machine. Judged on the parsed host, not
    the start of the string: "http://localhost.attacker.com",
    "http://127.0.0.1.nip.io" and "http://localhost@evil.com" all begin like a
    local address and are not one, and counting them as local skipped the
    Privacy Mirror and let a local session fall back to them."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit((base_url or "").strip())
        host = (parts.hostname or "").rstrip(".").lower()
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not host:
        return False
    if host in ("localhost", "::1"):
        return True
    import ipaddress
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


# A localhost ADDRESS is not a localhost DESTINATION. LiteLLM and
# every other gateway of that shape listen on 127.0.0.1 and forward to a cloud
# provider a millisecond later — so the URL heuristic above, used alone, would
# answer "local" and skip the Privacy Mirror for a prompt that is about to
# leave the machine. The catalogue's `kind` is the authority when it is known;
# the heuristic is the fallback for an endpoint nobody has classified.
ON_DEVICE_KINDS = frozenset({"ollama", "local"})
OFF_DEVICE_KINDS = frozenset({"cloud", "gateway"})


def on_device_for(kind: str, base_url: str) -> bool:
    if kind in ON_DEVICE_KINDS:
        return True
    if kind in OFF_DEVICE_KINDS:
        return False
    return is_local_url(base_url)


# ...and a SECOND question, which is not the same one. "Off-device" decides
# whether the payload is scrubbed; "needs a key" decides whether calling it
# without one is pointless. A gateway is off-device and needs no credential —
# the keys live in it — so deriving one answer from the other would make one
# unusable without pasting in a fake key. Only a direct cloud endpoint needs one.
def requires_key_for(kind: str, base_url: str) -> bool:
    if kind == "cloud":
        return True
    if kind in ON_DEVICE_KINDS or kind == "gateway":
        return False
    return not is_local_url(base_url)

# Sent on every outbound provider request.
#
# Python's default `Python-urllib/3.11` is rejected outright by Cloudflare's
# browser-integrity check — measured against capi.aerolink.lat, which answered
# HTTP 403 "error code: 1010" to every request: every model, both auth styles,
# both endpoint shapes, and even a bare GET /v1/models. The identical request
# with this header returns 200.
#
# This is also the likely explanation for V1's "provider returned non-JSON with
# HTTP 200" crash: a Cloudflare challenge page is HTML, and `resp.json()` on
# HTML raises exactly the JSONDecodeError V1 surfaced as a chat bubble.
#
# Nothing here is a bypass of authentication — the API key still does the
# authenticating. It only stops a legitimate desktop client from being
# misidentified as a bot because it did not name itself.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass
class Capabilities:
    tool_calling: Support = "emulated"
    vision: Support = "none"
    json_mode: bool = False
    streaming: bool = True
    # The fallback window for a model id that matches nothing in `_REGISTRY`.
    # It used to be 8192, which was a slow, invisible bug: an unrecognised model
    # (any provider-prefixed id — `openrouter/z-ai/glm-5.2:free` — or any family
    # not listed below) had its history budget capped near 6k tokens no matter
    # how large its real window was, and `context/service.py` then dropped the
    # oldest turns to fit. 32k is the smallest window any current chat model
    # ships with, so an unknown model is far more likely to be starved by 8192
    # than to overflow 32768 — and an overestimate degrades safely: the
    # assembler still clips history, and a provider that genuinely cannot take
    # the prompt answers 400, which the failover path already surfaces.
    context_window: int = 32_768
    max_output: int = 4096
    parallel_tool_calls: bool = False


# Static registry, overridden by runtime probes. Keyed by a substring of the
# model id so a version bump does not silently fall back to defaults — and so a
# provider prefix (`openrouter/…`, `together/…`) still resolves, since the match
# is anywhere in the string. First hit wins, so order the entries most-specific
# first where two could both match.
_REGISTRY: list[tuple[str, Capabilities]] = [
    # Families that see pictures, ahead of the general entries they would
    # otherwise match ("qwen", "llama", "kimi"): context/images.py sends them
    # the picture itself, everyone else its OCR text.
    ("qwen2.5-vl", Capabilities("emulated", "native", True, True, 32_768, 8_192, False)),
    ("qwen3-vl",  Capabilities("emulated", "native", True, True, 128_000, 16_384, False)),
    ("kimi-vl",   Capabilities("emulated", "native", True, True, 128_000, 16_384, False)),
    ("llava",     Capabilities("emulated", "native", False, True, 32_768, 4_096, False)),
    ("vision",    Capabilities("native", "native", True, True, 128_000, 8_192, False)),
    ("pixtral",   Capabilities("native", "native", True, True, 128_000, 16_384, False)),
    ("gemma-3",   Capabilities("emulated", "native", True, True, 128_000, 8_192, False)),
    ("gemma3",    Capabilities("emulated", "native", True, True, 128_000, 8_192, False)),
    ("grok-4",    Capabilities("native", "native", True, True, 256_000, 32_768, True)),
    ("gpt-oss",   Capabilities("native", "none", True, True, 128_000, 32_768, True)),
    ("gpt-4",     Capabilities("native", "native", True, True, 128_000, 16_384, True)),
    ("gpt-5",     Capabilities("native", "native", True, True, 400_000, 128_000, True)),
    ("claude",    Capabilities("native", "native", True, True, 200_000, 64_000, True)),
    ("gemini",    Capabilities("native", "native", True, True, 1_000_000, 8_192, True)),
    ("llama",     Capabilities("native", "none", True, True, 128_000, 8_192, False)),
    ("qwen",      Capabilities("emulated", "none", True, True, 32_768, 8_192, False)),
    # 64,000 until 2026-12-23. The smallest DeepSeek still served holds 131,072.
    # OpenRouter lists V4.1 Flash as taking pictures. This is what answers while that list can't be had.
    ("deepseek-v4.1-flash", Capabilities("emulated", "native", True, True, 128_000, 8_192, False)),
    ("deepseek",  Capabilities("emulated", "none", True, True, 128_000, 8_192, False)),
    ("glm",       Capabilities("native", "none", True, True, 200_000, 32_768, False)),
    ("kimi",      Capabilities("emulated", "none", True, True, 128_000, 16_384, False)),
    # `mixtral` before `mistral`: neither is a substring of the other, but
    # keeping the sparse-MoE line above the dense one documents that they are
    # different windows on purpose.
    ("mixtral",   Capabilities("native", "none", True, True, 32_768, 8_192, False)),
    ("mistral",   Capabilities("native", "none", True, True, 128_000, 16_384, False)),
    ("echo",      Capabilities("emulated", "none", False, True, 8_192, 4_096, False)),
]

_probe_cache: dict[tuple[str, str], Capabilities] = {}


def capabilities_for(base_url: str, model: str) -> Capabilities:
    key = (base_url, model)
    if key in _probe_cache:
        return _probe_cache[key]
    lowered = (model or "").lower()
    caps = next((c for frag, c in _REGISTRY if frag in lowered), Capabilities())
    _probe_cache[key] = caps
    return caps


def guessed_window(base_url: str, model: str, local: bool | None = None) -> int:
    """The window when nobody has said, from the model's name.

    On this machine a model holds what it was loaded with, often far less than it
    could, and a local server may drop the start of a long prompt without a word
    (LM Studio does), so there the cautious family table stands.
    """
    from . import windows

    if local is None:
        local = is_local_url(base_url)
    known = None if local else windows.by_name(model)
    return known or capabilities_for(base_url, model).context_window


def context_window_for(provider, model: str) -> int:
    """The window the model will actually be run with, in tokens.

    The registry says what a model can take; Ollama loads it at
    `models.ollama_context` whatever that is. Sizing the prompt from the
    registry alone meant a lowered setting silently cut off the start of
    every long prompt — the loss the native route exists to prevent.
    """
    return context_window_info(provider, model)[0]


def context_window_info(provider, model: str) -> tuple[int, str]:
    """(tokens, source): "provider", "ollama" or "error" when the provider said
    (models/context_probe.py), "estimate" when it goes by the model's name."""
    from . import context_probe

    base = getattr(provider, "base_url", "local")
    window = guessed_window(base, model, bool(getattr(provider, "is_local", False)))
    source = "estimate"
    # OpenRouter's public list first (models/or_catalogue.py): the probe below
    # asked with Anthropic-style headers and got another list, so DeepSeek V4.1
    # Flash ran at the table's 64,000 tokens instead of 1,048,576, and long
    # chats were summarised sixteen times too early (2026-12-21).
    listed = None
    if suppliers.is_openrouter(base):
        from . import or_catalogue
        listed = or_catalogue.window(model)
    found = (listed, "provider") if listed else context_probe.detected(provider, model)
    if found:
        window, source = found
    if getattr(provider, "is_ollama", False):
        window = min(window, _ollama_context())
    return window, source


# ── Providers ────────────────────────────────────────────────────────────────
class EchoProvider:
    """A local provider that needs no key and no network.

    Its purpose is that `v2` runs end to end on a clean checkout: the turn
    lifecycle, streaming, cancellation and reconnect are all exercisable
    without credentials. It is also the only honest way to test the runtime
    without conflating runtime bugs with provider flakiness.
    """

    name = "echo"
    base_url = "local://echo"
    is_local = True
    requires_key = False

    def __init__(self, nothing_chosen: bool = False):
        self.nothing_chosen = nothing_chosen

    def stream(self, messages: list[dict], model: str = "echo", usage: dict | None = None,
               thinking: bool = False, on_thinking: Callable[[str], None] | None = None) -> Iterator[str]:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        reply = (
            f"You said: {last}\n\n"
            "No model is chosen yet, so all Primnox can do is repeat what you type. Choose one in Settings › Models."
        ) if self.nothing_chosen else (
            f"You said: {last}\n\n"
            "This is the echo provider — no network, no key, nothing leaves the machine. "
            "It exists so the turn lifecycle, streaming, cancellation and reconnect can be "
            "exercised without credentials. Point Settings at a real provider for real replies."
        )
        for word in reply.split(" "):
            yield word + " "
            time.sleep(0.03)


# Comfortably longer than any legitimate slow-but-real reply measured
# against a free-tier channel under load (worst case seen: ~78s for a
# multi-step tool turn on a small model) — this exists to bound a provider
# that has gone genuinely silent, not to rush one that is merely slow.
_STREAM_DEADLINE_S = 180.0
# A model on this machine is bounded by the machine, not by a network: a 7B
# model on CPU with the tool catalogue in its prompt measured past 120s before
# its first token (2026-09-26, 7 GB RAM, integrated GPU), and every such turn
# failed as "couldn't reach the provider". The cloud limits above exist to cut
# off a stalled connection; nothing stalls on localhost, it is just slow.
_LOCAL_READ_TIMEOUT_S = 600.0
_LOCAL_STREAM_DEADLINE_S = 900.0


# "Has the user pressed Stop?", for the reply being streamed on this thread.
_stop_asked: ContextVar["Callable[[], bool] | None"] = ContextVar("primnox_stop", default=None)
_STOP_POLL_S = 0.5


def stoppable(stream, asked: Callable[[], bool], checking: "Callable[[int | None], None] | None" = None):
    """`stream`, but cut off as soon as `asked()` is true, even while the model
    is silent. Raises local_slots.Abandoned, like Stop while waiting in line.
    `checking` hears how far the Privacy Mirror is with a long request (_scrub_watched)."""
    token, telling = _stop_asked.set(asked), _checking.set(checking)
    try:
        yield from stream
    finally:
        _checking.reset(telling)
        _stop_asked.reset(token)


def _open(req, timeout: float):
    """urlopen, but Stop ends the wait for the first byte too. A server may
    send nothing, not even headers, until the model's first word (the CLI
    bridge does), and the read cannot be interrupted before there is one. So it
    waits on another thread, which closes whatever arrives too late."""
    keep_alive.keep(req)
    asked = _stop_asked.get()
    if asked is None:
        return urllib.request.urlopen(req, timeout=timeout)
    box: dict = {}
    lock, ready, gone = threading.Lock(), threading.Event(), threading.Event()

    def _wait():
        try:
            box["resp"] = urllib.request.urlopen(req, timeout=timeout)
        except BaseException as exc:                       # noqa: BLE001
            box["error"] = exc                             # raised on the caller's thread
        with lock:
            ready.set()
            if gone.is_set() and "resp" in box:
                _cut(box["resp"])

    threading.Thread(target=_wait, daemon=True).start()
    while not ready.wait(_STOP_POLL_S):
        if asked():
            with lock:
                if not ready.is_set():
                    gone.set()
                    raise local_slots.Abandoned()
    if "error" in box:
        raise box["error"]
    return box["resp"]


def _cut(resp) -> None:
    """Unblock a read of `resp` from another thread. The socket itself has to
    be closed: on Windows neither close() nor shutdown() wakes a pending read
    (close() waits behind it)."""
    try:
        sock = resp.fp.raw._sock
        try:
            sock.shutdown(socket.SHUT_RDWR)                # wakes it elsewhere
        except OSError:
            pass
        # Not sock.close(): the response still holds the socket, so that only
        # lowers a count. Detached first, so nothing closes the number twice.
        socket.close(sock.detach())
    except Exception:                                      # noqa: BLE001
        pass
    try:
        resp.close()
    except Exception:                                      # noqa: BLE001
        pass  # the read this unblocks will raise; that IS the point


# A line that brings words (a reply's, a thought's or a call's), not a keep-alive or a ping.
_WORDS = re.compile(rb'"(?:content|reasoning|reasoning_content|text|thinking|arguments|partial_json)"\s*:\s*"[^"]')
# However steadily the words come, a reply is cut after this many of its deadlines.
_MOST_DEADLINES = 5


def _bounded_stream(resp, deadline_s: float = _STREAM_DEADLINE_S):
    """Yield lines from an HTTP streaming response, force-closing it if the
    TOTAL time since the request opened exceeds `deadline_s`.

    Measured 2026-08-30: a turn sat in `thinking` for 250+ seconds with no
    resolution, and cancelling it (`{"ok": true}` from the API) did nothing
    — the worker thread was blocked inside `for raw in resp:`, which only
    advances when the provider sends a byte. `urlopen(..., timeout=120)`
    bounds each individual socket read, not the request as a whole: a
    provider that trickles even one byte every so often (a keep-alive
    newline, a slow-but-alive connection) resets that per-read clock
    indefinitely without ever finishing, and there was no separate ceiling
    on the total.

    A watchdog thread is the fix because nothing else can be: the blocking
    read is synchronous C code the interpreter cannot interrupt from
    outside except by acting on the socket itself. Closing `resp` from
    another thread unblocks the read one way or another — as an exception
    on some platforms/timings, as a quiet early EOF on others (see below
    for why both are handled the same way).

    The same thread watches for Stop (see `stoppable`): the token loop only
    notices it when a token arrives, and a model can be silent for minutes.

    Whether a force-close makes the blocked read RAISE or just return an
    early, quiet EOF is platform- and timing-dependent — Windows and Linux
    disagree, and even one platform is not perfectly consistent about it.
    Guessing wrong in the "quiet EOF" direction would be worse than doing
    nothing: a truncated reply would look exactly like a short, complete
    one and get shown as if the provider had genuinely finished. So
    `watchdog_fired` is checked unconditionally after the loop too, not
    only from an exception handler — whichever way the close surfaces,
    the watchdog having fired is what makes this a timeout, not how it
    surfaced.

    The time counts from the last words that came, up to `_MOST_DEADLINES` of it:
    what hung was a connection with nothing in it. Counted from the start, it cut a
    Code reply at 180 s that had been arriving all along (2026-12-17), and threw
    away everything in it.
    """
    watchdog_fired = False
    began = heard = time.monotonic()
    stopped = False
    done = threading.Event()
    asked = _stop_asked.get()                               # read on this thread

    def _watchdog():
        nonlocal watchdog_fired, stopped
        while True:
            end = min(heard + deadline_s, began + deadline_s * _MOST_DEADLINES)
            left = end - time.monotonic()
            if done.wait(max(0.0, min(left, _STOP_POLL_S) if asked else left)):
                return
            if time.monotonic() >= min(heard + deadline_s, began + deadline_s * _MOST_DEADLINES):
                watchdog_fired = True
                break
            try:
                if asked and asked():
                    stopped = True
                    break
            except Exception:                              # noqa: BLE001
                pass  # a failed check must not end a healthy reply
        _cut(resp)

    threading.Thread(target=_watchdog, daemon=True).start()  # never blocks process exit
    try:
        for raw in resp:
            if watchdog_fired or stopped:
                break                                       # a byte and the close raced; don't trust it
            if _WORDS.search(raw):
                heard = time.monotonic()
            yield raw
    except Exception:
        if not (watchdog_fired or stopped):
            raise
        # fall through — reported below either way
    finally:
        done.set()
    if stopped:
        raise local_slots.Abandoned()
    if watchdog_fired:
        raise TimeoutError(
            f"provider sent no complete reply within {deadline_s:.0f}s "
            "(connection force-closed; see _bounded_stream)")


def _raise_stream_error(error) -> None:
    """A provider can fail after answering 200, in the middle of the stream.
    Skipped, that reads as a reply that simply ended."""
    if not error:
        return
    if isinstance(error, dict):
        kind = str(error.get("type") or error.get("code") or "").strip()
        message = str(error.get("message") or error)
        raise RuntimeError(f"{kind}: {message}" if kind else message)
    raise RuntimeError(str(error))


# The tools to offer in the request itself, for one step. Primnox's tools go in the
# prompt as text and work with any model; this is only for asking again after a
# reply whose call was lost on the way. Offered like this, a supplier that takes
# the model's call markup out sends the call back in the field made for it.
_offered: "ContextVar[list | None]" = ContextVar("primnox_offered_tools", default=None)


@contextmanager
def offering(tools: "list | None", forced: bool = False):
    """Offer `tools` in the request. A cloud model gets them on every step unless
    `tools.native_calls` is 0; a model on this computer only when `forced` (the
    retry after a silent reply), because small local models were measured to
    call worse in their own format than in Primnox's text one."""
    token = _offered.set(tools or None)
    forced_token = _offer_forced.set(forced)
    try:
        yield
    finally:
        _offered.reset(token)
        _offer_forced.reset(forced_token)


_offer_forced: ContextVar[bool] = ContextVar("primnox_offer_forced", default=False)


# The person's own message, and who to tell which parts of it were hidden.
_own_words: "ContextVar[tuple[str, Callable[[list[dict]], None]] | None]" = ContextVar("primnox_own_words", default=None)


@contextmanager
def telling_hidden(words: str, tell: "Callable[[list[dict]], None]"):
    """While a request is made, `tell` hears where in `words` the Privacy Mirror
    replaced something (ScrubSession.hidden_in), once a supplier has taken the
    scrubbed request. It is not called when nothing was replaced."""
    token = _own_words.set((words, tell))
    try:
        yield
    finally:
        _own_words.reset(token)


# What the model has written in the reply it is working on (privacy.mirror.OwnWords).
_this_reply: "ContextVar[object | None]" = ContextVar("primnox_this_reply", default=None)


@contextmanager
def same_reply(own):
    """While requests are made for one reply, `own` keeps what the model writes in it, so that its own
    words are handed back to it as it wrote them rather than read for private details."""
    token = _this_reply.set(own)
    try:
        yield
    finally:
        _this_reply.reset(token)


# Told how far the Privacy Mirror is, in percent, while it reads a request that takes it a while; None when it is done.
_checking: "ContextVar[Callable[[int | None], None] | None]" = ContextVar("primnox_checking", default=None)
CHECKING_SAID_AFTER_S = 1.5


def _scrub_watched(messages: list[dict]) -> tuple["ScrubSession | None", list[dict]]:
    """_scrub_outbound, saying how far it is and stopping when asked to.

    The model reads some 2,000 characters a second on four cores, so a long log pasted into a chat takes it a
    minute. All that time the reply said "Thinking", with nothing sent yet, and Stop did nothing."""
    from ..privacy import mirror
    tell, asked, began = _checking.get(), _stop_asked.get(), time.monotonic()
    texts = [m["content"] for i, m in enumerate(messages)
             if isinstance(m.get("content"), str) and not (i == 0 and m.get("role") == "system")]
    total, done, said = max(1, mirror.unread(texts)), 0, None

    def goes_on(characters: int) -> bool:
        nonlocal done, said
        done += characters
        percent = min(95, 100 * done // total // 5 * 5)
        if tell is not None and percent != said and time.monotonic() - began > CHECKING_SAID_AFTER_S:
            said = percent
            tell(percent)
        return asked is None or not asked()

    try:
        with mirror.watched(goes_on):
            return _scrub_outbound(messages)
    except mirror.StoppedReading:
        raise local_slots.Abandoned() from None
    finally:
        if said is not None:
            tell(None)


def _native_tools_on() -> bool:
    from ..settings import tunables
    try:
        return bool(tunables.get("tools.native_calls"))
    except Exception:                                       # noqa: BLE001 - no settings yet
        return True


# About 75,000 tokens in one call. It was 120,000 characters for a few hours, and stopped a real page at
# 120,426; a whole illustrated page is 100,000 to 400,000. Going in circles is caught long before.
LONGEST_CALL = 300_000
_CALL_LOOP_WINDOW, _CALL_LOOP_TIMES = 12_000, 20


CODE_STREAM_DEADLINE_S = 1200.0


_ESCAPED_SIGN = re.compile(r"(?<!\\)((?:\\\\)*)\\u00[aA]7")


class _StructuredCalls:
    """Tool calls a model made natively (OpenAI's `tool_calls`, Anthropic's
    `tool_use`), put back into the reply as the text Primnox reads, in order.
    Cloud models are offered the tools in the request (`offering`); even when
    they are not, some servers lift the model's own call markup out of the
    text, and without this the reply looked empty and the turn failed."""

    def __init__(self) -> None:
        self._calls: dict[int, list[str]] = {}
        self._checked = 0

    def runaway(self) -> int:
        """How long the call being written is, when it is not going to end: past the length any real file
        written in one piece has, or the same words over and over. 0 while it is fine."""
        args = next(reversed(self._calls.values()))[1] if self._calls else ""
        if len(args) < self._checked + 4_000:
            self._checked = min(self._checked, len(args))
            return 0
        self._checked = len(args)
        tail = args[-_CALL_LOOP_WINDOW:]
        looping = len(tail) == _CALL_LOOP_WINDOW and tail.count(tail[-120:]) >= _CALL_LOOP_TIMES
        return len(args) if looping or len(args) > LONGEST_CALL else 0

    def __bool__(self) -> bool:
        return bool(self._calls)

    def add(self, calls) -> None:
        for at, call in enumerate(calls if isinstance(calls, list) else ()):
            fn = call.get("function") if isinstance(call, dict) else None
            if not isinstance(fn, dict):
                continue
            entry = self._calls.setdefault(call.get("index") if isinstance(call.get("index"), int) else at, ["", ""])
            entry[0] = entry[0] or str(fn.get("name") or "")
            args = fn.get("arguments")
            entry[1] += args if isinstance(args, str) else json.dumps(args) if isinstance(args, dict) else ""

    def as_text(self) -> Iterator[str]:
        for _, (name, args) in sorted(self._calls.items()):
            if name:
                # "</" escaped as "<\/", which JSON reads back as the same text: a file
                # whose content holds "</tool>" would otherwise end the block early.
                body = (args.strip() or "{}").replace("</", "<\\/")
                # The sign round a stand-in, written as JSON may write it. Left so, the Privacy Mirror
                # didn't know its own §USERNAME_1§, and the tool was sent to a folder by that name.
                body = _ESCAPED_SIGN.sub(r"\1§", body)
                yield f'\n<tool name="{name.removeprefix("functions.")}">\n{body}\n</tool>'
        self._calls.clear()


def _without_images(messages: list[dict]) -> list[dict]:
    return [{k: v for k, v in m.items() if k != "images"} if "images" in m else m for m in messages]


_NOT_SHOWN = ("[The pictures this speaks of were not sent: this model reads words only. Go by the words above. Never say what a picture "
              "shows, and where that matters, tell the user that it takes a model that can see pictures.]")


def _said_unseen(messages: list[dict]) -> list[dict]:
    """What a tool saw, for a model that takes no pictures: the words stay, and it is told that there is nothing more.
    It read "pictures of it follow", got none, and was free to make up what they showed (2026-12-29). The same line each
    time, also where the pictures are too old to be sent, so that what was sent before stays as it was."""
    return [{**{k: v for k, v in m.items() if k not in ("images", "pictured")}, "content": f"{m.get('content') or ''}\n\n{_NOT_SHOWN}",
             **({"after": "\n\n".join(x for x in (_NOT_SHOWN, m.get("after")) if x)} if m.get("results") else {})}
            if m.get("pictured") or any(p.get("says") for p in m.get("images") or ()) else m for m in messages]


def _with_images(messages: list[dict], can_see: bool, style: str) -> list[dict]:
    """Pictures beside a message (context/images.py) as the provider's own image
    parts when the model can see; otherwise dropped, the OCR text being there."""
    if not any(m.get("images") for m in messages):
        return _without_images(messages)
    if not can_see:
        return _without_images(messages)
    out = []
    for m in messages:
        pics = m.get("images")
        if not pics:
            out.append(_without_images([m])[0])
            continue
        text = m.get("content")
        parts = list(text) if isinstance(text, list) else ([{"type": "text", "text": text}] if text else [])
        images = []
        for p in pics:
            if p.get("says"):                               # which page it is, or which picture out of which file
                images.append({"type": "text", "text": f'{p["says"]}:'})
            images.append({"type": "image", "source": {"type": "base64", "media_type": p["mime"], "data": p["data"]}} if style == "anthropic"
                          else {"type": "image_url", "image_url": {"url": f'data:{p["mime"]};base64,{p["data"]}'}})
        out.append({**{k: v for k, v in m.items() if k != "images"}, "content": images + parts})
    return out


LIST_WAIT_S = 5.0


def _can_see(base_url: str, model: str, wait_s: float = 0.0) -> bool:
    """OpenRouter's own word when it has one (models/or_catalogue.py), else the table. `wait_s`: how long it may take to come, for what has a
    picture with it."""
    if suppliers.is_openrouter(base_url):
        from . import or_catalogue
        said = or_catalogue.takes_images(model, wait_s)
        if said is not None:
            return said
    return capabilities_for(base_url, model).vision != "none"


def _wait_for(messages: list[dict]) -> float:
    return LIST_WAIT_S if any(m.get("images") for m in messages) else 0.0


def _takes_tools(base_url: str, model: str) -> bool:
    """False only when OpenRouter says the model takes no tools: sent anyway, it
    answers 404 and the request is made twice."""
    if suppliers.is_openrouter(base_url):
        from . import or_catalogue
        return or_catalogue.takes_tools(model) is not False
    return True


# OpenAI refuses a request whose tool description is over 1,024 characters. One cut to this length
# keeps its place in the prompt, where it is whole.
LONGEST_DESCRIPTION = 1000


def _without_catalogue(messages: list[dict], offered: "list | None") -> list[dict]:
    """The messages with the prompt's own description of each offered tool taken out.

    Every tool was described twice in every request that offered them: 14,000 characters in the prompt
    and 18,000 beside it (2026-12-22). For a request that goes without `tools` (a model on this
    computer, one that refuses them) the prompt's list is the only one, so the caller keeps `messages`."""
    names = tuple(t["function"]["name"] for t in offered or () if isinstance(t, dict) and t.get("function")
                  and len(t["function"].get("description") or "") < LONGEST_DESCRIPTION)
    if not names or not messages or messages[0].get("role") != "system" or not isinstance(messages[0].get("content"), str):
        return messages
    return [{**messages[0], "content": _slim(messages[0]["content"], names)}, *messages[1:]]


@functools.lru_cache(maxsize=32)
def _slim(prompt: str, names: tuple) -> str:
    entry = re.compile(r'^<tool name="(?:' + "|".join(map(re.escape, names)) + r')">\{[^\n]*\n(?:[ \t]+[^\n]*\n)*', re.M)
    slim = entry.sub("", prompt)
    return slim.replace("Available tools:\n", "Available tools: the ones listed with this request.\n", 1) if slim != prompt else prompt


def _anthropic_tools(offered: "list | None") -> list[dict]:
    """The OpenAI-style tool list (tools/runtime.py `schemas_in`) as Anthropic's API takes it."""
    out = []
    for t in offered or ():
        fn = t.get("function") if isinstance(t, dict) else None
        if isinstance(fn, dict) and fn.get("name"):
            out.append({"name": fn["name"], "description": fn.get("description") or fn["name"],
                        "input_schema": fn.get("parameters") or {"type": "object", "properties": {}}})
    return out


class OpenAICompatProvider:
    """Anything speaking the OpenAI chat-completions wire format.

    Covers OpenAI, Groq, Ollama, LlamaCpp and most 'custom' endpoints, which is
    why the runtime does not need a class per vendor.
    """

    name = "openai-compat"
    # Seconds one reply may take when the catalogue marks this provider slow
    # (see _timeouts); 0 keeps the cloud default.
    reply_timeout_s: float = 0.0

    def __init__(self, base_url: str, api_key: str, model: str,
                 on_device: bool | None = None, needs_key: bool | None = None,
                 kind: str = "") -> None:
        from ..settings.cli_connections import key_for
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or key_for(base_url)      # Primnox's own bridge has a key nobody types in
        self.model = model
        self.kind = kind
        # Models OpenRouter may move to by itself when this one is busy or down (its `models`).
        self.backups: list[str] = []
        # None means "nobody said" — fall back to the URL heuristic. Set
        # explicitly for a gateway, whose address lies about its destination.
        self._on_device = on_device
        self._needs_key = needs_key

    @property
    def is_local(self) -> bool:
        if self._on_device is not None:
            return self._on_device
        return is_local_url(self.base_url)

    @property
    def requires_key(self) -> bool:
        if self._needs_key is not None:
            return self._needs_key
        return not self.is_local

    def _timeouts(self) -> tuple[float, float]:
        """(per-read timeout, whole-reply deadline) — generous on this machine."""
        if self.is_local:
            return _LOCAL_READ_TIMEOUT_S, _LOCAL_STREAM_DEADLINE_S
        # A provider the catalogue marks slow (settings.models.activate). The
        # Codex bridge sends nothing until the CLI has written the whole
        # reply; measured 2026-11-22, an animated 9-slide HTML deck passed the
        # 120 s read timeout, the turn failed over to a provider with no credit,
        # and the user got "Something went wrong".
        if self.reply_timeout_s:
            return self.reply_timeout_s, self.reply_timeout_s + 60.0
        # A page thought out and written in one reply is six minutes at an ordinary speed. In Code a
        # reply that is going nowhere is stopped for that, not for its length (2026-12-22: a page was cut
        # off while it was being written, and the request failed).
        return 120.0, CODE_STREAM_DEADLINE_S if _is_code_session() else _STREAM_DEADLINE_S

    @property
    def is_ollama(self) -> bool:
        if self.kind:
            return self.kind == "ollama"
        loopback = _LOCAL_RE.sub(lambda m: m.group(0).replace(m.group(1), "127.0.0.1"), self.base_url)
        host = _LOCAL_RE.sub(lambda m: m.group(0).replace(m.group(1), "127.0.0.1"), OLLAMA_HOST)
        return loopback.startswith(host + "/") or loopback == host

    def stream(self, messages: list[dict], model: str | None = None,
               usage: dict | None = None, thinking: bool = False,
               on_thinking: Callable[[str], None] | None = None) -> Iterator[str]:
        import urllib.request

        # Ollama's OpenAI-compatible route takes no context size and loads the
        # model at 4,096 tokens whatever the body says (measured on 0.34: an
        # `options.num_ctx` there is ignored, and a model already loaded larger
        # is reloaded back down). The desktop system prompt alone is 4,318
        # tokens, so every Computer Use turn silently lost the start of its
        # instructions and the model stopped emitting tool calls. The native
        # route is the one that honours `num_ctx`. It takes a string per
        # message, so structured content keeps the route that understands it.
        # Not where the fixed part is marked to be kept by itself: together, what is on somebody's list would be in it.
        if not (suppliers.is_openrouter(self.base_url) and needs_cache_markers(model or self.model)):
            messages = _one_system(messages)
        sees = _can_see(self.base_url, model or self.model, _wait_for(messages))
        steps = messages = messages if sees else _said_unseen(messages)
        messages = _with_images(_with_thinking(messages, self.base_url), sees, "openai")
        if self.is_ollama and all(isinstance(m.get("content"), str) for m in messages):
            yield from self._stream_ollama(messages, model, usage, on_thinking)
            return

        on_openrouter = suppliers.is_openrouter(self.base_url)
        skip = suppliers.to_skip(model or self.model) if on_openrouter else []
        route = {**({"ignore": skip} if skip else {}),
                 **(suppliers.quick(model or self.model) if on_openrouter and _is_code_session() else {})}
        offered = _offered.get() if _offered.get() and _takes_tools(self.base_url, model or self.model) and (
            _offer_forced.get() or (not self.is_local and _native_tools_on())) else None
        whole, messages = messages, _without_catalogue(messages, offered)
        if offered and messages is not whole and _is_code_session() and not needs_cache_markers(model or self.model):
            messages = _with_images(_with_thinking(_as_calls(_without_catalogue(steps, offered), offered), self.base_url), sees, "openai")
            messages[0] = {**messages[0], "content": _without_our_grammar(messages[0]["content"])}
        if on_openrouter and needs_cache_markers(model or self.model):
            whole, messages = _mark_for_cache(whole), _mark_for_cache(messages)
        session = _session_key() if on_openrouter else ""
        level = effort_for_request(self.is_local)
        if level == "none" and (self.base_url, model or self.model) in _must_think:
            level = "low"
        body = json.dumps({
            "model": model or self.model,
            "messages": messages,
            **({"session_id": session} if session else {}),
            "stream": True,
            # Sent explicitly rather than left to the provider. Omitting it
            # inherits whatever the server prefers -- ~0.8 on Ollama -- and
            # every turn here offers tools, which are structured output that a
            # high temperature actively degrades. See models.temperature.
            #
            # Only on this path: the Anthropic route below enables thinking,
            # and that API requires temperature 1, so pinning it there would
            # trade a real capability for a knob Claude does not need.
            **_hosted_temperature(),
            # Most OpenAI-compatible servers honour this and send a final
            # usage-only chunk; the ones that don't simply omit it.
            "stream_options": {"include_usage": True},
            # The turn's effort (9.16), for servers with reasoning models.
            **({"reasoning_effort": level} if level != "auto" and (self.base_url, model or self.model) not in _no_effort else {}),
            **({"models": self.backups} if self.backups else {}),
            **({"tools": offered} if offered else {}),
            **({"provider": route} if route else {}),
        }).encode()

        def request(data: bytes):
            return urllib.request.Request(
                f"{self.base_url}/chat/completions",
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                    **suppliers.app_headers(self.base_url),
                    **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}),
                },
            )
        read_timeout, deadline = self._timeouts()
        try:
            opened = _open(request(body), timeout=read_timeout)
        except urllib.error.HTTPError as exc:
            # A model or server with no reasoning setting refuses the field
            # (400). The effort is the session's, the model is not, so it is
            # asked again without it rather than failing the turn. The same for
            # tools offered in the request, and for passing suppliers over when
            # that leaves the model with none (404).
            plain = json.loads(body)
            # A model with no tool support: OpenRouter answers 404 ("no endpoints
            # found that support tool use") where others say 400.
            extras = ({"reasoning_effort", "tools", "session_id"} & set(plain) if exc.code == 400
                      else {"provider", "tools"} & set(plain))
            if exc.code not in (400, 404) or not extras:
                raise
            opened = None
            if exc.code == 404 and extras == {"provider", "tools"}:
                # Which companies may answer, first and alone: the model may well take tools.
                plain.pop("provider")
                extras = {"tools"}
                try:
                    opened = _open(request(json.dumps(plain).encode()), timeout=read_timeout)
                except urllib.error.HTTPError as again:
                    if again.code != 404:
                        raise
            if exc.code == 400 and "reasoning_effort" in extras:
                # The likeliest culprit alone first, so tools aren't lost for its sake.
                plain.pop("reasoning_effort")
                extras = extras - {"reasoning_effort"}
                try:
                    opened = _open(request(json.dumps(plain).encode()), timeout=read_timeout)
                    # A model that can't stop thinking may still take the other efforts.
                    (_must_think if level == "none" else _no_effort).add((self.base_url, model or self.model))
                except urllib.error.HTTPError as again:
                    if again.code != 400 or not extras:
                        raise
            if opened is None:
                for extra in extras:
                    plain.pop(extra)
                if "tools" in extras:
                    plain["messages"] = whole           # the prompt's own list is the only one now
                opened = _open(request(json.dumps(plain).encode()), timeout=read_timeout)
        finished = False
        structured = _StructuredCalls()
        supplier, wrote, said, ended = None, 0, False, None

        def last():
            """The calls sent in their own field; with none and no words, the supplier lost the reply.
            It may still say it ended with "tool_calls": on 2026-12-17 a Code job died of such blanks
            and not one was counted, because only "stop" was."""
            calls = list(structured.as_text())
            if on_openrouter and wrote and not said and not calls and ended in ("stop", "tool_calls"):
                suppliers.blank(model or self.model, supplier)
            yield from calls
        with opened as resp:
            for raw in _bounded_stream(resp, deadline):
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    yield from last()
                    return
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                _raise_stream_error(chunk.get("error"))
                supplier = chunk.get("provider") or supplier
                if isinstance(chunk.get("usage"), dict):
                    wrote = chunk["usage"].get("completion_tokens") or wrote
                if usage is not None and chunk.get("usage"):
                    u = chunk["usage"]
                    _absorb_usage(usage, _openai_usage(u))
                    usage["model"] = chunk.get("model")
                    # What the call cost, when the provider says (OpenRouter
                    # does). Never estimated: chat/usage.py shows unknown as
                    # unknown.
                    if isinstance(u.get("cost"), (int, float)):
                        usage["cost_usd"] = float(u["cost"])
                choices = chunk.get("choices") or [{}]
                reason = (choices[0] or {}).get("finish_reason")
                finished = finished or bool(reason)
                ended = reason or ended
                if usage is not None and reason == "length":
                    usage["cut_off"] = True
                if usage is not None and reason == "content_filter":
                    usage["refused"] = True
                try:
                    delta_obj = chunk["choices"][0]["delta"]
                except (KeyError, IndexError):
                    continue
                # No request field turns this on — a reasoning model (DeepSeek-R1,
                # QwQ, and most others behind an OpenAI-compatible endpoint) just
                # includes it unprompted. `thinking`/`on_thinking` are accepted
                # for symmetry with AnthropicProvider so the gateway can call
                # either without branching on provider type, but this path
                # never needs the caller to have asked first.
                reasoning = delta_obj.get("reasoning_content") or delta_obj.get("reasoning")
                if reasoning and on_thinking is not None:
                    on_thinking(reasoning)
                content = delta_obj.get("content")
                if content:
                    said = said or bool(content.strip())
                    yield content
                structured.add(delta_obj.get("tool_calls"))
                if delta_obj.get("tool_calls") and (size := structured.runaway()):
                    log.warning("%s stopped: one call had grown to %d characters", model or self.model, size)
                    if usage is not None:
                        usage["runaway"] = size
                    return
        if finished:              # a connection that dropped leaves half a call
            yield from last()
        # Reached only without "[DONE]". Some servers never send it, but one
        # that sends no finish_reason either has hung up mid-reply.
        if usage is not None and not finished:
            usage["cut_off"] = "dropped"

    def _stream_ollama(self, messages: list[dict], model: str | None, usage: dict | None,
                       on_thinking: Callable[[str], None] | None) -> Iterator[str]:
        import urllib.request

        import urllib.error

        root = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
        payload = {
            "model": model or self.model,
            "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
            "stream": True,
            # `think` is sent only when models.ollama_think asks for it;
            # otherwise the model's default applies, as on the /v1 route.
            "options": {"temperature": _temperature(), "num_ctx": _ollama_context()},
            **ollama_load_options(),
        }
        think = _ollama_think(payload["model"], payload.get("think"))
        if think is None:
            payload.pop("think", None)
        else:
            payload["think"] = think

        def request(body: dict):
            return urllib.request.Request(
                f"{root}/api/chat", data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json", "User-Agent": USER_AGENT,
                         **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
            )

        read_timeout, deadline = self._timeouts()
        try:
            resp = _open(request(payload), timeout=read_timeout)
        except urllib.error.HTTPError as exc:
            # A model with no thinking mode refuses any `think` (400 "does not
            # support thinking"). The setting is global, the model is not, so
            # that model is asked again without it rather than failing the turn.
            if exc.code != 400 or "think" not in payload:
                raise
            payload.pop("think")
            resp = _open(request(payload), timeout=read_timeout)
        structured = _StructuredCalls()
        with resp:
            for raw in _bounded_stream(resp, deadline):
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if chunk.get("error"):
                    raise RuntimeError(f"ollama: {chunk['error']}")
                message = chunk.get("message") or {}
                if message.get("thinking") and on_thinking is not None:
                    on_thinking(message["thinking"])
                if message.get("content"):
                    yield message["content"]
                structured.add(message.get("tool_calls"))
                if chunk.get("done"):
                    yield from structured.as_text()
                    if usage is not None:
                        if chunk.get("done_reason") == "length":
                            usage["cut_off"] = True
                        usage["input_tokens"] = chunk.get("prompt_eval_count")
                        usage["output_tokens"] = chunk.get("eval_count")
                        usage["model"] = chunk.get("model")
                    return
        if usage is not None:
            usage["cut_off"] = "dropped"


def _absorb_usage(sink: dict, reported: dict) -> None:
    """Merge a provider's usage block, including its cache accounting.

    `input_tokens` alone is NOT the prompt size when prompt caching is in play
    — it counts only the uncached remainder. A 600-token system prompt that was
    cached reports `input_tokens: 2`, which reads as "this turn was free" and
    is wrong by two orders of magnitude. The cache fields have to be added back
    to get the real prompt size, and kept separately because they are billed at
    different rates (writes cost more than normal input, reads far less).
    """
    for field in ("input_tokens", "output_tokens",
                  "cache_creation_input_tokens", "cache_read_input_tokens"):
        value = reported.get(field)
        if value is not None:
            sink[field] = value
    sink["prompt_tokens_total"] = (
        (sink.get("input_tokens") or 0)
        + (sink.get("cache_creation_input_tokens") or 0)
        + (sink.get("cache_read_input_tokens") or 0)
    )

def _openai_usage(u: dict) -> dict:
    """An OpenAI-style usage block in Primnox's terms, cache reads and writes apart.

    `prompt_tokens` counts the whole prompt, cached or not. What came from the
    cache is `prompt_tokens_details.cached_tokens` (OpenAI, OpenRouter for every
    provider, and DeepSeek's own API as `prompt_cache_hit_tokens`); what was
    written to it, where writing is billed, is `cache_write_tokens` (OpenRouter).
    Until 2026-12-21 only `prompt_tokens` was read, so Usage showed no cache
    reads for DeepSeek at all, where caching happens on every step."""
    details = u.get("prompt_tokens_details") if isinstance(u.get("prompt_tokens_details"), dict) else {}
    read = details.get("cached_tokens") or u.get("prompt_cache_hit_tokens") or 0
    written = details.get("cache_write_tokens") or 0
    prompt = u.get("prompt_tokens")
    out = {"output_tokens": u.get("completion_tokens")}
    if isinstance(prompt, (int, float)):
        out["input_tokens"] = max(0, int(prompt) - int(read) - int(written))
    if read:
        out["cache_read_input_tokens"] = int(read)
    if written:
        out["cache_creation_input_tokens"] = int(written)
    return out


# Model families that cache only where a request marks it, through OpenRouter.
# Measured from OpenRouter's caching guide, 2026-12-21: Anthropic and Alibaba's Qwen
# need `cache_control` on a content part (Anthropic: at most four); Gemini caches by
# itself from 2.5 on and honours the last marker before that. OpenAI, DeepSeek, Grok,
# Moonshot and Groq cache on their own and need nothing. Before this, only the direct
# Anthropic route was marked, so Claude through OpenRouter re-bought the whole
# conversation at full price on every step.
_EXPLICIT_CACHE = ("anthropic/", "google/gemini", "qwen/qwen3-coder-plus", "qwen/qwen-plus", "qwen/qwen-max")


def needs_cache_markers(model: str | None) -> bool:
    name = (model or "").lower().split(":")[0]
    return name.startswith(_EXPLICIT_CACHE) or name.startswith("~anthropic/")


def _with_marker(content):
    """Message content with a cache marker on its last text part, or None if it has none."""
    marker = {"type": "ephemeral"}
    if isinstance(content, str):
        return [{"type": "text", "text": content, "cache_control": marker}] if content else None
    if isinstance(content, list) and content:
        parts = [dict(p) if isinstance(p, dict) else p for p in content]
        for i in range(len(parts) - 1, -1, -1):
            if isinstance(parts[i], dict) and parts[i].get("type") == "text" and parts[i].get("text"):
                parts[i]["cache_control"] = marker
                return parts
    return None


def _one_system(messages: list[dict]) -> list[dict]:
    """The preamble as one message. It is built in parts (the rules, the person's instructions, what is on their list), and
    a chat with more than the first was refused outright by Qwen 3.5's own template in llama.cpp, which LM Studio and vLLM
    run too: "System message must be at the beginning", a 500 the person read as the provider having trouble
    (2026-12-25). The fixed part stays first, so what a server kept of it is still the start of the next request."""
    first = next((i for i, m in enumerate(messages) if m.get("role") != "system"), len(messages))
    lead = messages[:first]
    if first < 2 or not all(isinstance(m.get("content"), str) for m in lead):
        return messages
    return [{**lead[0], "content": "\n\n".join(m["content"] for m in lead if m["content"])}, *messages[first:]]


def _mark_for_cache(messages: list[dict]) -> list[dict]:
    """Two breakpoints, the ones `_cacheable_system` and `_cacheable_conversation` set on
    the direct route: the end of the fixed preamble (the first system message, the
    same on every turn) and the end of the conversation so far (so the next step of
    the tool loop reads all of it back). Nothing that changes between steps is ever
    rewritten, which is what makes the second one collectable. Below the smallest
    size a provider caches, no marker: it would be ignored or charged for nothing."""
    from ..context.service import estimate_tokens

    if not messages or sum(estimate_tokens(str(m.get("content", ""))) for m in messages) < MIN_CACHEABLE_TOKENS:
        return messages
    out = [dict(m) for m in messages]
    first_system = next((i for i, m in enumerate(out) if m.get("role") == "system"), None)
    if first_system is not None and estimate_tokens(str(out[first_system].get("content", ""))) >= MIN_CACHEABLE_TOKENS:
        marked = _with_marker(out[first_system].get("content"))
        if marked is not None:
            out[first_system]["content"] = marked
    # Only once there is an earlier step to read back: the first call of a turn
    # would pay the write (1.25x) for a turn that may never take a second step.
    later = [i for i, m in enumerate(out) if m.get("role") != "system"]
    if len(later) >= 2 and later[-1] != first_system:
        marked = _with_marker(out[later[-1]].get("content"))
        if marked is not None:
            out[later[-1]]["content"] = marked
    return out


# Anthropic's minimum cacheable prefix. Below this the API ignores the marker,
# so sending it is pointless rather than harmful — but checking first keeps the
# request honest about what it is asking for.
MIN_CACHEABLE_TOKENS = 1024


def _cacheable_system(parts: list[str]):
    """The system prompt, marked so the provider can cache it between calls.

    This is the single largest saving available to a tool-using turn, and it
    was being left entirely on the table. The prefix — grammar, rules, the
    tool catalogue, memory, the skills index — is ~2,800 tokens and is
    IDENTICAL on every iteration of the tool loop by construction: the
    scheduler builds it once before the loop and the loop only ever appends.
    Measured, an eight-step turn is billed ~36,500 tokens, of which about
    22,300 is that unchanged prefix re-sent seven more times at full price.

    A local model already avoids this for free — llama.cpp and Ollama reuse
    the KV cache on an exact prefix match, which is exactly what an
    append-only message list gives them. A hosted one does not unless asked,
    and Anthropic's way of being asked is a `cache_control` marker on the last
    block that should be cached. Reads then cost about a tenth of an ordinary
    input token.

    The accounting for this already existed — `_merge_usage` sums
    `cache_creation_input_tokens` and `cache_read_input_tokens` and has a
    comment explaining that `input_tokens` alone under-reports when caching is
    in play. Something was written to measure a saving nothing was requesting.

    The marker goes on the FIRST system message only. `context.build` puts
    the fixed preamble there and what it looked up for this question — memory,
    document excerpts, graph hits — in the system messages after it. Joined
    and marked as one block, a turn whose lookup differed from the last one
    wrote a new cache entry (1.25x the input price) and never read one back:
    across turns the saving was a surcharge. The tool loop inside a turn is
    still covered, by the conversation marker, whose prefix includes all of it.

    Returned as a plain string when the preamble is below the threshold,
    which is also the shape every provider that is not Anthropic understands.
    """
    from ..context.service import estimate_tokens

    if estimate_tokens(parts[0]) < MIN_CACHEABLE_TOKENS:
        return " ".join(parts)
    return ([{"type": "text", "text": parts[0], "cache_control": {"type": "ephemeral"}}]
            + [{"type": "text", "text": p} for p in parts[1:]])


def _cacheable_conversation(convo: list[dict]) -> list[dict]:
    """Mark the end of the conversation so the tool loop stops re-buying it.

    `_cacheable_system` caches the preamble, which is the largest single
    block, and stops there — so on an eight-step turn the preamble is read
    back cheaply seven times while every tool result is re-sent at FULL price
    on every step after it. The block that never changes was cached and the
    part that grows was not, which is backwards: the growing part is the one
    being paid for repeatedly.

    Measured on `bench_compaction.py`'s eight-step workload, with the result
    store compacting from the first result:

        system block only              8,226 billed   93.3% under no-cache
        breakpoint at the end of it    6,104 billed   95.0%

    THIS IS ONLY SAFE BECAUSE NOTHING IS EVER REWRITTEN. A prefix cache keys
    on exact bytes, so marking a conversation that gets edited between steps
    would invalidate the whole prefix and buy a cache write it never reads
    back — a loss, not a saving. `observations.Ledger` decides once, at
    append time, and the loop only ever appends; that invariant is what makes
    the breakpoint collectable, and it is why the two mechanisms compound
    instead of cancelling.

    The marker goes on the LAST message rather than a fixed position, because
    the prefix worth caching is everything sent so far and that grows by one
    exchange each step. Anthropic reads the longest cached prefix at or below
    the marker, so last-message placement collects the previous step's write.

    Only from the second message on. A conversation of one message is the
    first call of a turn: there is no earlier prefix to read, and the write
    would be paid by a turn that may never take a second step — which is the
    measured 1% loss at one step that `observations.strategy` already refuses.
    """
    from ..context.service import estimate_tokens

    if len(convo) < 2:
        return convo

    total = sum(estimate_tokens(str(m.get("content", ""))) for m in convo)
    if total < MIN_CACHEABLE_TOKENS:
        # Below the provider's minimum cacheable size the marker is ignored
        # and, on some gateways, charged for anyway. Not worth the request.
        return convo

    marked = list(convo)
    last = dict(marked[-1])
    content = last.get("content")
    if isinstance(content, str):
        last["content"] = [{"type": "text", "text": content,
                            "cache_control": {"type": "ephemeral"}}]
    elif isinstance(content, list) and content:
        blocks = [dict(b) if isinstance(b, dict) else b for b in content]
        if isinstance(blocks[-1], dict):
            blocks[-1]["cache_control"] = {"type": "ephemeral"}
        last["content"] = blocks
    else:
        return convo
    marked[-1] = last
    return marked



REPLY_TOKENS = 16_000
SMALL_REPLY_TOKENS = 4096


class AnthropicProvider:
    """Anthropic's messages API — a different wire format, same contract.

    Kept as its own adapter rather than special-cased inside the OpenAI one:
    translating to a provider's format is the adapter's whole job, and mixing
    two formats in one class is how that job stops being separable.
    """

    name = "anthropic"

    def __init__(self, base_url: str, api_key: str, model: str,
                 on_device: bool | None = None, needs_key: bool | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        # None means "nobody said" — fall back to the URL heuristic. Set
        # explicitly for a gateway, whose address lies about its destination.
        self._on_device = on_device
        self._needs_key = needs_key

    @property
    def is_local(self) -> bool:
        if self._on_device is not None:
            return self._on_device
        return is_local_url(self.base_url)

    @property
    def requires_key(self) -> bool:
        if self._needs_key is not None:
            return self._needs_key
        return not self.is_local

    def stream(self, messages: list[dict], model: str | None = None,
               usage: dict | None = None, thinking: bool = False,
               on_thinking: Callable[[str], None] | None = None) -> Iterator[str]:
        import urllib.request

        # Anthropic takes the system prompt as a top-level field, not a message.
        sees = _can_see(self.base_url, model or self.model, _wait_for(messages))
        messages = _with_images(_with_thinking(messages if sees else _said_unseen(messages), ""), sees, "anthropic")
        system = [m["content"] for m in messages if m["role"] == "system"]
        convo = [m for m in messages if m["role"] != "system"]

        # Thinking's budget has to come out of max_tokens, not add to it — the
        # API rejects a budget >= max_tokens outright. The reply gets
        # REPLY_TOKENS on top of it: at the old 4096 a long page or file was
        # chopped partway. Only what is actually written is billed.
        budget = 1024
        e = effort_for_request(False)
        if e in ("low", "none"):
            thinking = False
        elif e in _ANTHROPIC_THINKING:
            thinking, budget = True, _ANTHROPIC_THINKING[e]

        offered = _offered.get() if (_offer_forced.get() or _native_tools_on()) else None
        native = _anthropic_tools(offered)
        slim = [m["content"] for m in _without_catalogue(messages, offered if native else None) if m["role"] == "system"]

        def request(reply_tokens: int, with_tools: bool = True):
            total = reply_tokens + (budget if thinking else 0)
            body = json.dumps({
                "model": model or self.model,
                "max_tokens": total,
                "stream": True,
                **({"system": _cacheable_system(slim if native and with_tools else system)} if system else {}),
                "messages": _cacheable_conversation(convo),
                **({"thinking": {"type": "enabled", "budget_tokens": budget}} if thinking else {}),
                **({"tools": native} if native and with_tools else {}),
            }).encode()
            return urllib.request.Request(
                f"{self.base_url}/v1/messages",
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                    "x-api-key": self.api_key,
                    "anthropic-version": "2023-06-01",
                    **suppliers.app_headers(self.base_url),
                },
            )

        try:
            opened = _open(request(REPLY_TOKENS), timeout=120)
        except urllib.error.HTTPError as exc:
            # An older model allows less and refuses the request outright; so
            # may one given a tool schema it won't take. Asked again without both.
            if exc.code != 400:
                raise
            opened = _open(request(SMALL_REPLY_TOKENS, with_tools=False), timeout=120)
        finished = False
        calls = _StructuredCalls()
        block_index = -1
        with opened as resp:
            for raw in _bounded_stream(resp):
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    event = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue

                # Real token counts, straight from the provider. `message_start`
                # carries the input count, `message_delta` the running output
                # count — estimating either from character counts is guesswork
                # when the provider is already telling us.
                if usage is not None:
                    if event.get("type") == "message_start":
                        u = event.get("message", {}).get("usage", {}) or {}
                        _absorb_usage(usage, u)
                        usage["model"] = event.get("message", {}).get("model")
                    elif event.get("type") == "message_delta":
                        _absorb_usage(usage, event.get("usage", {}) or {})

                if event.get("type") == "error":
                    _raise_stream_error(event.get("error") or "unknown error")

                if event.get("type") == "message_stop" or (
                        event.get("type") == "message_delta"
                        and (event.get("delta") or {}).get("stop_reason")):
                    finished = True

                if usage is not None and event.get("type") == "message_delta" and (
                        (event.get("delta") or {}).get("stop_reason")
                        in ("max_tokens", "model_context_window_exceeded")):
                    usage["cut_off"] = True
                if usage is not None and event.get("type") == "message_delta" and (
                        (event.get("delta") or {}).get("stop_reason") == "refusal"):
                    usage["refused"] = True

                # A native call: its name opens the block, its input arrives as
                # pieces of JSON, and it becomes the text form when the reply ends.
                if event.get("type") == "content_block_start":
                    block_index = event.get("index", block_index + 1)
                    block = event.get("content_block") or {}
                    if block.get("type") == "tool_use":
                        calls.add([{"index": block_index, "function": {"name": block.get("name"), "arguments": ""}}])
                    continue
                if event.get("type") == "content_block_delta" and (event.get("delta") or {}).get("type") == "input_json_delta":
                    calls.add([{"index": event.get("index", block_index),
                                "function": {"arguments": event["delta"].get("partial_json") or ""}}])
                    continue

                if event.get("type") == "content_block_delta":
                    delta = event.get("delta", {})
                    # A thinking block streams as `thinking_delta` (payload
                    # key `thinking`, not `text`) followed eventually by a
                    # `signature_delta` — the signature is only needed to hand
                    # the block back to the API on a later turn, which this
                    # gateway does not do, so it's dropped rather than parsed.
                    if delta.get("type") == "thinking_delta":
                        piece = delta.get("thinking")
                        if piece and on_thinking is not None:
                            on_thinking(piece)
                        continue
                    text = delta.get("text")
                    if text:
                        yield text
        if finished:              # a dropped connection leaves half a call
            yield from calls.as_text()
        if usage is not None and not finished:
            usage["cut_off"] = "dropped"


def _load_env_file() -> None:
    """Read `v2/.env` into the environment, without overriding real env vars.

    This exists because AppData is not reachable for everyone: it is hidden in
    Explorer, `%APPDATA%` does not expand in bash, and on some setups the path
    resolves differently from one shell to the next. A file sitting in the
    project you already have open in an editor has none of those problems.

    Real environment variables win, so this can never silently override a key
    passed on the command line.

    The dev-tree-relative path only resolves in a dev checkout — inside a
    frozen build, `__file__` sits somewhere under PyInstaller's per-launch
    extraction temp dir, which has no "three parents up to v2/" to find and
    is wiped on every restart regardless. Next to the installed executable is
    used instead when frozen, same reasoning (and the same fallback shape) as
    privacy/mirror.py's _resolve_model_source() second candidate: writable,
    and still there on the next launch.
    """
    path = (Path(sys.executable).resolve().parent / ".env" if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[3] / ".env")
    if not path.is_file():
        return
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and value and not os.environ.get(key):
                os.environ[key] = value
    except OSError:
        return


_load_env_file()


def _v1_settings() -> dict:
    """Read V1's settings.json, if it exists.

    V2 reads the provider you already configured rather than asking you to
    enter it twice. Read-only, and only the provider fields are touched — V2
    never writes to V1's settings.
    """
    # Matches settings_manager.get_appdata_dir() in V1 — the directory is
    # "primnox_extension", a leftover from when Primnox shipped as a browser
    # extension. Guessing "Primnox" here silently fell back to the echo
    # provider with no error, which is exactly the kind of quiet failure worth
    # not having: if the path is wrong we want to know.
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) / "primnox_extension" if appdata else Path.home() / ".primnox_extension"
    path = base / "settings.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


# Built-in providers, so `active_model` from V1 resolves without a name branch
# anywhere outside this module (CRS §13.1.1).
_BUILTIN = {
    "Groq_Llama_3": ("https://api.groq.com/openai/v1", "groq_api_key", "groq_model", "openai"),
    "OpenAI_GPT_4o": ("https://api.openai.com/v1", "openai_api_key", "openai_model", "openai"),
    "Anthropic": ("https://api.anthropic.com", "anthropic_api_key", "anthropic_model", "anthropic"),
}


def active_provider():
    """Resolve the configured provider. Falls back to echo, never to a crash.

    Order: environment variables, then V1's saved settings, then echo.
    """
    # An explicit escape hatch. Without it, a machine with V1 settings on disk
    # can never reach the echo provider, which makes the "runs on a clean
    # checkout with no key" property untestable on exactly the machines where
    # you most want to separate a runtime bug from a provider problem.
    if os.getenv("PRIMNOX_PROVIDER", "").strip().lower() == "echo":
        return EchoProvider(), "echo"

    base = os.getenv("PRIMNOX_BASE_URL", "").strip()
    key = os.getenv("PRIMNOX_API_KEY", "").strip()
    model = os.getenv("PRIMNOX_MODEL", "").strip()
    api_type = os.getenv("PRIMNOX_API_TYPE", "openai").strip()
    # Written by settings.models.activate() alongside the URL. Without it the
    # environment round-trip would lose the one fact the URL cannot express:
    # that this localhost port is a gateway to the cloud, not a model on it.
    kind = os.getenv("PRIMNOX_PROVIDER_KIND", "").strip()
    if base and model:
        if api_type == "anthropic":
            return AnthropicProvider(base, key, model, on_device_for(kind, base),
                                     requires_key_for(kind, base)), model
        provider = OpenAICompatProvider(base, key, model, on_device_for(kind, base),
                                        requires_key_for(kind, base), kind=kind)
        try:
            provider.reply_timeout_s = float(os.getenv("PRIMNOX_REPLY_TIMEOUT_S") or 0)
        except ValueError:
            provider.reply_timeout_s = 0.0
        return provider, model

    settings = _v1_settings()
    active = settings.get("active_model", "")

    if active == "Custom":
        wanted = settings.get("active_custom_provider_id", "")
        profile = next((p for p in settings.get("custom_providers", [])
                        if p.get("id") == wanted), None)
        if profile and profile.get("base_url") and profile.get("model"):
            kind = str(profile.get("kind") or "")
            args = (profile["base_url"], profile.get("api_key", ""), profile["model"],
                    on_device_for(kind, profile["base_url"]), requires_key_for(kind, profile["base_url"]))
            if profile.get("api_type") == "anthropic":
                return AnthropicProvider(*args), profile["model"]
            return OpenAICompatProvider(*args, kind=kind), profile["model"]

    if active in _BUILTIN:
        url, key_field, model_field, kind = _BUILTIN[active]
        api_key = (settings.get(key_field) or "").strip()
        if api_key:
            chosen = (settings.get(model_field) or "").strip() or active
            cls = AnthropicProvider if kind == "anthropic" else OpenAICompatProvider
            return cls(url, api_key, chosen), chosen

    return EchoProvider(nothing_chosen=True), "echo"


def describe_active() -> dict:
    """What the UI shows in the context panel. Never includes the key."""
    provider, model = active_provider()
    return {
        "provider": type(provider).__name__.replace("Provider", ""),
        "model": model,
        "local": provider.is_local,
        "base_url": getattr(provider, "base_url", "local"),
    }


# ── The gate (§13.2) ─────────────────────────────────────────────────────────
def _failover_attempts() -> int:
    try:
        from ..settings import tunables
        return int(tunables.get("models.failover_attempts"))
    except Exception as exc:                                  # noqa: BLE001
        log.debug("tunables unavailable (%s); failover disabled for this call", exc)
        return 1        # no settings store yet — behave like the old single gate


def _open_stream(provider, messages, model, usage, thinking, on_thinking):
    """Call a provider's stream(), tolerating the older three-argument shape.

    NOTHING HAS BEEN EXECUTED when this returns. A generator function does not
    run its body until the first `next()`, which is precisely why failover has
    to be driven off the first token rather than off this call.
    """
    try:
        return provider.stream(messages, model, usage=usage,
                               thinking=thinking, on_thinking=on_thinking)
    except TypeError:
        log.debug("%s.stream() has the legacy signature; calling it positionally",
                  type(provider).__name__)
        return provider.stream(messages, model)


def _pinned_first(chain_iter, pin_label: str | None):
    """Yield the candidate labelled `pin_label` first, then the others in
    their original order. Lazy until the pin is found, so an unpinned call
    costs nothing extra."""
    if not pin_label:
        yield from chain_iter
        return
    skipped: list = []
    found = False
    for cand in chain_iter:
        if not found and cand.label == pin_label:
            found = True
            yield cand
            yield from skipped
            skipped = []
        elif found:
            yield cand
        else:
            skipped.append(cand)
    yield from skipped


def failover_notice(route: list) -> str | None:
    """The user-facing sentence for a step that was answered by something
    other than the first candidate, or None when nothing failed over."""
    if not route or len(route) < 2:
        return None
    answered = next((r for r in reversed(route) if r.get("status") == "ok"), None)
    failed = [r for r in route if r.get("status") in ("failed", "skipped")]
    if answered is None or not failed:
        return None

    def name(r: dict) -> str:
        where = "local" if r.get("local") else "cloud"
        return f"{r.get('provider')} ({r.get('model')}, {where})"

    first = failed[0]
    if first.get("reason") == "plan_not_allowed":
        return f"{first.get('error')} This reply came from {name(answered)}."
    why = first.get("reason") or first.get("status")
    return (f"Model fallback: {first.get('provider')} ({first.get('model')}) unavailable "
            f"({why}); answered by {name(answered)}")


def stream_completion(messages: list[dict], usage: dict | None = None,
                       scrub_map: list | None = None,
                       on_thinking: Callable[[str], None] | None = None,
                       route: list | None = None,
                       override_profile: str | None = None,
                       on_wait: Callable[[int], bool] | None = None,
                       pin_label: str | None = None) -> Iterator[str]:
    """Every outbound model call passes through here.

    `pin_label` is the Candidate.label that answered an earlier step of this
    same turn. It is tried first, so a multi-step turn does not walk the chain
    afresh and mix models (and tool grammars) within one answer. If it is not
    in the chain, or it fails, the rest of the chain still applies.

    An explicit `override_profile` means the user chose that model: a failure
    nobody could classify (UNKNOWN) is raised rather than handed to another
    provider. Classified provider-side failures (429, 5xx, network) still fail
    over, and the caller is told through `route` (see `failover_notice`).

    `on_wait` is told how many replies are ahead while a local Ollama request
    waits for a free slot (local_slots), and 0 once it is sent; returning
    False gives up the wait (local_slots.Abandoned, not a provider failure).

    `override_profile` names a saved model profile to try FIRST for this one
    call — a per-turn choice, never a settings change (see
    `routing.chain()`'s docstring). Everything downstream of the candidate
    chosen — failover to the rest of the chain on failure, health tracking,
    the Privacy Mirror gate, the local/cloud trust boundary — behaves exactly
    as it does for the globally active provider, because it IS the same
    machinery: `routing.chain()` just resolves a different head candidate.

    Local providers skip scrubbing entirely — nothing leaves the device, so
    there is nothing to pseudonymize. Cloud providers get the Privacy Mirror
    applied here (but for a Code session: `_is_code_session`), at this one boundary — both directions of it: outbound
    messages are pseudonymized before `provider.stream()` ever sees them, and
    the reply is rehydrated before a single token leaves this function. That
    is what makes this the one gate rather than half of one: a caller that
    only saw the scrubbed request and rehydrated the response itself would be
    a second place that could get out of sync with this one.

    `scrub_map` is an output parameter, following the same convention as
    `usage`: the caller (kernel/scheduler.py) passes a list in, and if the
    turn's outbound payload got scrubbed, this function appends the session's
    reveal map to it before returning — which is how the caller learns there
    is something to show without this module needing to know about turns,
    conversations, or the event bus.

    `on_thinking` is a callback rather than a second output parameter like
    `scrub_map`, because thinking arrives incrementally, mid-stream — the
    caller needs each piece as it lands to flush it as its own event, not
    the accumulated whole after this generator is exhausted. `stream_completion`
    itself stays a plain `Iterator[str]` of reply text throughout; thinking is
    always a side channel, never mixed into the yielded stream, so nothing
    that reads this function's return value needs to know it exists.

    `route` is a third output parameter in the same style: one entry per
    provider this turn touched, in order, each saying what happened to it.
    Uninteresting on the happy path; the whole story when a turn failed over,
    which is otherwise invisible to everything downstream.

    FAILOVER COMMITS ON THE FIRST TOKEN. A provider that dies before yielding
    anything can be replaced silently — nothing downstream has seen a byte, so
    nothing has to be taken back. A provider that dies after yielding cannot:
    restarting on another model would splice two half-answers into one reply,
    and neither the user nor the transcript could tell where the seam was. So
    the first token is the point of no return, and a failure after it is
    raised, not routed around.
    """
    # Only Anthropic's wire format needs to be TOLD to think — an
    # unsupported model answers this with a 400 rather than ignoring it, so
    # it is opt-in (see settings/service.py's ALLOWED entry for why there is
    # no safe default). OpenAI-compatible reasoning models need no such flag;
    # they include reasoning_content unprompted, so that provider reads
    # `thinking` from `settings_service` too, but only to decide whether it's
    # worth bothering — it never sends anything different because of it.
    from ..settings import service as settings_service
    from ..settings.models import refused
    thinking = settings_service.get("model.thinking_enabled", "off") == "on"

    if (own := _this_reply.get()) is not None:
        own.by_host = False             # until this request has ended well
    policy = failures.FailoverPolicy(max_attempts=_failover_attempts())
    lockout = health.Lockout.resolve()
    attempts: list[dict] = []
    sess = None
    outbound = messages
    scrubbed_for_cloud = False
    tried = 0
    first_failure: failures.Failure | None = None
    first_exception: BaseException | None = None
    turn_started = time.time()

    def note(**entry) -> None:
        attempts.append(entry)
        if route is not None:
            route.append(entry)

    log.debug("turn starting: %d message(s), thinking=%s, budget=%d attempt(s)",
              len(messages), thinking, policy.max_attempts)

    # `override_profile=` passed only when actually set, not unconditionally
    # — keeps the ordinary call shape (`routing.chain(limit)`, one argument)
    # identical to before this parameter existed, which several existing
    # tests monkeypatch `routing.chain` to expect.
    chain_call = (routing.chain(policy.max_attempts, override_profile=override_profile)
                 if override_profile else routing.chain(policy.max_attempts))
    queue = list(_pinned_first(chain_call, pin_label))
    waited_out: set = set()
    asked_again: dict = {}
    given_a_key: set = set()
    while queue:
        cand = queue.pop(0)
        if tried >= policy.max_attempts:
            log.warning("attempt budget of %d exhausted; %s and anything after it "
                        "will not be tried", policy.max_attempts, cand.label)
            note(provider=cand.label, model=cand.model, status="skipped",
                 reason="attempt_budget_exhausted")
            break

        # Catch a missing key here rather than letting the provider answer 403.
        # A remote endpoint's refusal is indistinguishable from a wrong model, a
        # revoked key, or a proxy problem — so the one case we can identify
        # ourselves should be named precisely instead of guessed at afterwards.
        if cand.requires_key and not cand.api_key:
            log.error("%s (%s) has no API key configured", cand.label, cand.model)
            note(provider=cand.label, model=cand.model, status="skipped", reason="no_key")
            if first_exception is None:
                first_exception = RuntimeError(
                    f"No API key is configured for "
                    f"{getattr(cand.provider, 'base_url', 'this provider')}. "
                    "Add one in Settings — the model name is not the problem.")
            continue

        # A profile from before 2026-12-26 that sends requests through a Claude plan or Antigravity, which their
        # makers don't allow, or through OmniRoute (settings/models.py `refused`). Said, as a missing key is: the person chose it.
        if why := refused(getattr(cand.provider, "base_url", "")):
            log.error("%s (%s) is one Primnox may not send requests through", cand.label, cand.model)
            note(provider=cand.label, model=cand.model, status="skipped", reason="plan_not_allowed", error=why)
            if first_exception is None:
                first_exception = PlanNotAllowed(why)
            continue

        # An open breaker costs nothing to consult and saves a full connect
        # timeout, so it is checked before the attempt is counted: being
        # skipped is not an attempt, and must not consume the turn's budget.
        if health.is_open(cand.key):
            note(provider=cand.label, model=cand.model, status="skipped",
                 reason="circuit_open", opens_in_s=round(health.opens_in_s(cand.key), 1),
                 error=(health.circuit(cand.key).last_error or "")[:300])
            continue

        # Scrubbed once for the whole chain, not once per attempt: every cloud
        # candidate gets the same placeholders, so whichever one answers can be
        # rehydrated from the same session — and a retry does not pay for the
        # scrub again. A local candidate reached from a cloud head is handed
        # the scrubbed payload too; pseudonymized text is never the wrong thing
        # to send somewhere that was already allowed to see the real thing.
        if not cand.is_local and not scrubbed_for_cloud:
            if not _is_code_session():
                _refuse_pictures(messages, getattr(cand.provider, "base_url", ""), cand.model)
            sess, outbound = (None, messages) if _is_code_session() else _scrub_watched(messages)
            scrubbed_for_cloud = True
            log.debug("outbound payload %s for the cloud leg of this chain",
                      "scrubbed" if sess is not None else "NOT scrubbed (Code session, mirror off or failed)")

        tried += 1
        started = time.time()
        log.info("attempt %d/%d -> %s (%s)%s",
                 tried, policy.max_attempts, cand.label, cand.model,
                 " [failover]" if attempts else "")
        # A web-bridge route that drops everything but the last message
        # (memory_probe.py) gets the conversation folded into that message.
        # Unknown web routes are asked in the background, so the turn never
        # waits on the probe. Every other route is sent exactly what it
        # always was.
        payload = outbound
        if not cand.is_local and memory_probe.is_web_route(cand.model):
            base = str(getattr(cand.provider, "base_url", "") or "")
            if memory_probe.forgetful(base, cand.model):
                payload = memory_probe.flatten(outbound)
                log.info("%s forgets history — sending the conversation as one message",
                         cand.label)
            elif memory_probe.verdict(base, cand.model) is None:
                memory_probe.probe_in_background(cand.provider, cand.model)
        try:
            if getattr(cand.provider, "is_ollama", False):
                # Ollama queues what it has no slot for without saying so;
                # Primnox holds the request instead and says how long the line is.
                stream = local_slots.gated(
                    lambda p=cand.provider, m=cand.model, body=payload:
                        _open_stream(p, body, m, usage, thinking, on_thinking),
                    on_wait)
            else:
                stream = _open_stream(cand.provider, payload, cand.model,
                                      usage, thinking, on_thinking)
            # The generator body has not run yet. THIS is where the request is
            # actually made, and therefore where a dead provider announces
            # itself — while failover is still free.
            first = next(stream)
        except StopIteration:
            # A clean, empty reply. Not a failure — some models legitimately
            # answer nothing — but there is nothing to yield and nothing to
            # rehydrate either.
            elapsed = (time.time() - started) * 1000
            health.record_success(cand.key, elapsed)
            log.info("%s answered empty in %dms", cand.label, round(elapsed))
            note(provider=cand.label, model=cand.model, status="ok", empty=True,
                 ms=round(elapsed), local=cand.is_local)
            _commit_scrub_map(sess, scrub_map)
            return
        except (KeyboardInterrupt, SystemExit, GeneratorExit, local_slots.Abandoned):
            # Cancellation, not failure. Recording it against the provider
            # would bench a healthy endpoint because the user pressed stop.
            log.info("%s cancelled by the caller after %dms",
                     cand.label, round((time.time() - started) * 1000))
            raise
        except BaseException as exc:                          # noqa: BLE001
            elapsed = (time.time() - started) * 1000
            failure = failures.from_exception(exc, cand.label, cand.model)
            # The body is read once, above; the turn's error message needs what it said.
            exc.primnox_failure = failure
            # AI credits whose key an admin replaced: the new one is fetched and the same model asked again, before the
            # refusal counts against it or a fallback answers in its place.
            if failure.type == failures.AUTHENTICATION_ERROR and not cand.is_local and cand.key not in given_a_key:
                from ..account import admin_proxy
                if fresh := admin_proxy.key_after_refusal(str(getattr(cand.provider, "base_url", "") or ""), cand.api_key):
                    given_a_key.add(cand.key)
                    cand.provider.api_key = fresh
                    log.warning("%s had its key replaced; asking it again with the new one", cand.label)
                    note(provider=cand.label, model=cand.model, status="again", reason=failure.type, ms=round(elapsed))
                    tried -= 1
                    queue.insert(0, cand)
                    continue
            # A provider's stumble (a 502, a dropped line) is asked again first, on the model the
            # person chose. With one provider, which most people have, one 500 used to end the turn
            # (2026-12-22), and two in a row paused the provider for half a minute. Not counted
            # against its health until it has had its tries.
            pauses = AGAIN_AFTER_S if not queue else AGAIN_AFTER_S[:1]
            asked = asked_again.get(cand.key, 0)
            if (failure.type in (failures.PROVIDER_5XX, failures.NETWORK_ERROR) and not cand.is_local
                    and asked < len(pauses)):
                asked_again[cand.key] = asked + 1
                log.warning("%s stumbled (%s); asking it again in %.1fs", cand.label, failure.summary, pauses[asked])
                note(provider=cand.label, model=cand.model, status="again", reason=failure.type, ms=round(elapsed))
                if _wait_out(pauses[asked] - 0.5, on_wait):
                    tried -= 1
                    queue.insert(0, cand)
                    continue
            health.record_failure(cand.key, failure, lockout)
            note(provider=cand.label, model=cand.model, status="failed",
                 reason=failure.type, retryable=failure.retryable,
                 error=failure.message[:300], ms=round(elapsed))
            if first_failure is None:
                first_failure = failure
                # Kept when the chosen model was passed over for a reason of its own (no key, a plan not allowed):
                # a fallback that then failed replaced it, and the person read about a model they never chose.
                first_exception = first_exception or exc

            # A per-minute limit that clears in seconds is waited out once, on the
            # same route, before giving up on it: measured on Groq's free tier
            # (8,000 tokens a minute, ~5,000 per request), every turn that used a
            # tool made its second request inside the minute, was told "try again
            # in 7-26s", and failed outright.
            if (failure.type == failures.RATE_LIMIT and failure.retry_after_s is not None
                    and failure.retry_after_s <= SHORT_RATE_WAIT_S and cand.key not in waited_out
                    and not health.is_open(cand.key)):
                waited_out.add(cand.key)
                log.warning("%s asked to wait %.0fs; waiting, then trying it again",
                            cand.label, failure.retry_after_s)
                if _wait_out(failure.retry_after_s, on_wait):
                    tried -= 1
                    queue.insert(0, cand)
                    continue
            if override_profile and failure.type == failures.UNKNOWN:
                log.error("%s failed with an unclassified error and the user pinned "
                          "this profile; not failing over: %s", cand.label, failure.message[:300])
                raise
            if not failures.should_failover(failure, policy):
                log.error("%s failed with %s and the chain stops here: %s",
                          cand.label, failure.summary, failure.message[:300])
                if _passed_over(first_exception):
                    raise first_exception from exc
                raise
            log.warning("%s failed with %s after %dms; trying the next provider",
                        cand.label, failure.summary, round(elapsed))
            continue

        elapsed = (time.time() - started) * 1000
        health.record_success(cand.key, elapsed)
        note(provider=cand.label, model=cand.model, status="ok",
             ms=round(elapsed), failed_over=bool(attempts), local=cand.is_local)
        if attempts[:-1]:
            log.warning("FAILED OVER to %s (%s) — first token in %dms, %d earlier "
                        "candidate(s) did not answer",
                        cand.label, cand.model, round(elapsed), len(attempts) - 1)
        else:
            log.info("%s answered, first token in %dms", cand.label, round(elapsed))
        _commit_scrub_map(sess, scrub_map)
        said: list[str] = []
        for tok in _emit(first, stream, sess):
            said.append(tok)
            yield tok
        if not cand.is_local and sess is not None:
            from ..privacy.mirror import standing_in, written_by_hosted_model
            hidden = {e["original"]: e["label"] for e in sess.mapping}
            written_by_hosted_model("".join(said), standing_in("".join(said), hidden))
            if (own := _this_reply.get()) is not None:
                own.by_host, own.hidden = True, hidden
        log.debug("turn complete in %.1fs via %s",
                  time.time() - turn_started, cand.label)
        return

    # Nothing answered. The FIRST failure is raised rather than the last: it is
    # the one about the provider the user actually chose, and "your Groq key is
    # rejected" is a more useful thing to read than a connection error from the
    # third fallback they have never heard of.
    log.error("no provider answered this turn: %s",
              "; ".join(f"{a['provider']}={a['status']}"
                        f"{'(' + a['reason'] + ')' if a.get('reason') else ''}"
                        for a in attempts) or "no candidates at all")
    if first_exception is None:
        # Nothing was TRIED is not the same as nothing configured. A route
        # whose breaker is open is skipped, not attempted — measured
        # 2026-09-26: a gateway's login expired (401), the breaker
        # opened for 300s, and every turn in that window told the user no
        # provider was configured, which surfaced as "Something went wrong".
        benched = [a for a in attempts if a.get("reason") == "circuit_open"]
        if benched:
            first = benched[0]
            said = (first.get("error") or "").lower()
            if "429" in said or "rate limit" in said or "too many requests" in said:
                # The provider's own JSON (cut mid-word, with the account's org
                # id in it) was the message here; it says nothing a person needs.
                daily = any(k in said for k in ("per day", "(tpd)", "(rpd)", "daily"))
                raise ProviderBenched(
                    f"{first['provider']} ({first['model']}) hit the provider's "
                    f"{'daily ' if daily else ''}rate limit, so Primnox is holding off for about "
                    f"{human_wait(first.get('opens_in_s') or 0)}. It will try again by itself; "
                    "pick another model in Settings to keep going now.")
            if any(k in said for k in ("payment required", "402", "insufficient", "out of credit", "quota", "billing", "top up")):
                # As above: `Payment Required {"error":{"message":"Top up at least…` was shown, cut in the middle of a word.
                raise ProviderBenched(
                    f"The account behind {first['model']} is out of credit or has used up its allowance, so Primnox is "
                    f"holding off for about {human_wait(first.get('opens_in_s') or 0)}. Top it up with the provider, or "
                    "pick another model in Settings to keep going now.")
            why = ((first.get("error") or "").strip().splitlines() or [""])[0].split("{")[0].strip()[:160]
            raise ProviderBenched(
                f"{first['provider']} ({first['model']}) is paused for about "
                f"{max(1, round(first.get('opens_in_s') or 0))}s after repeated failures"
                + (f" — last error: {why}" if why else "")
                + ". Primnox will try it again automatically; fix the cause or pick "
                  "another model to continue now.")
        raise RuntimeError(
            "No provider is configured. Add one in Settings — Primnox has "
            "nothing to send this turn to.")
    if len(attempts) <= 1 or first_failure is None or _passed_over(first_exception):
        raise first_exception
    label = first_failure.provider
    raise RuntimeError(
        f"All {len(attempts)} providers failed this turn. "
        f"{label}: {first_exception}"
    ) from first_exception


def human_wait(seconds: float) -> str:
    """A wait as a person says it: seconds, minutes or hours."""
    if seconds < 90:
        return f"{max(1, round(seconds))} seconds"
    minutes = round(seconds / 60)
    return f"{minutes} minutes" if minutes < 90 else f"{round(seconds / 3600)} hours"


# Longest provider-requested wait sat out inside a turn. Per-minute limits
# clear in seconds; anything longer is a daily cap or an outage, and the turn
# says so instead of hanging.
SHORT_RATE_WAIT_S = 30.0

# Before asking a hosted model again after its server or the line failed: twice when there is no
# other to go to, once when there is.
AGAIN_AFTER_S = (0.6, 2.5)


def _wait_out(seconds: float, on_wait: "Callable[[int], bool] | None") -> bool:
    """Sleep `seconds` (plus a beat), asking `on_wait` whether the turn is still
    wanted. False if it was stopped meanwhile."""
    deadline = time.time() + seconds + 0.5
    while time.time() < deadline:
        if on_wait is not None and not on_wait(0):
            return False
        time.sleep(min(0.5, max(0.0, deadline - time.time())))
    return True


def _passed_over(first: BaseException | None) -> bool:
    """Whether the first model was never asked (no key, a plan not allowed). It has said why in words of its own."""
    return first is not None and getattr(first, "primnox_failure", None) is None


class PlanNotAllowed(RuntimeError):
    """The chosen model is a plan whose maker doesn't let another app use it. The message is for the person."""


class ProviderBenched(RuntimeError):
    """Every candidate was skipped because its breaker is open."""


def _commit_scrub_map(sess, scrub_map: list | None) -> None:
    """Publish the reveal map only once a provider has actually committed.

    Extending it per attempt would show the user a privacy reveal for a request
    that was abandoned before it produced a single token.
    """
    if sess is not None and scrub_map is not None:
        scrub_map.extend(sess.mapping)
        log.debug("published a reveal map of %d entry(ies)", len(sess.mapping))
    own = _own_words.get()
    if sess is not None and own is not None:
        try:
            hidden = sess.hidden_in(own[0])
            if hidden:
                own[1](hidden)
        except Exception:                                  # noqa: BLE001
            log.exception("could not say which of the person's words were hidden")  # the reply goes on


def _emit(first: str, rest: Iterator[str], sess) -> Iterator[str]:
    """Yield the committed stream, rehydrating if the payload was scrubbed."""
    if sess is None:
        yield first
        yield from rest
        return

    from ..privacy.mirror import StreamRehydrator
    rehy = StreamRehydrator(sess)
    own = _this_reply.get()
    written: list[str] = []
    shown: list[str] = []
    # itertools.chain, not `(first, *rest)` — unpacking would drain the entire
    # reply into a tuple before the first token was yielded, turning a
    # streaming gate into a buffering one.
    for tok in itertools.chain((first,), rest):
        out = rehy.feed(tok)
        written.append(tok)
        if out:
            shown.append(out)
            yield out
    tail = rehy.flush()
    if tail:
        shown.append(tail)
        yield tail
    # Only here: `sess` is there when the request went through the Mirror, so what was written was
    # written by a model that saw stand-ins. A reply that was stopped never gets this far.
    if own is not None:
        own.keep("".join(shown), "".join(written), sess)


# Told to the model only when something was actually replaced. Without it the
# model reads a placeholder as the user's own mistake: measured 2026-11-24 on a
# fresh install (Mirror on by default), "https://github.com/psf/requests what is
# this" reached Claude as "§URL_1§ what is this", and three link-reading turns
# in a row answered that the user had pasted a placeholder instead of a link,
# although a fetch_url on §URL_1§ would have been rehydrated and worked.
PLACEHOLDER_NOTE = (
    "Privacy note: some values in this conversation (links, names, places, numbers) are shown "
    "as placeholders like §URL_1§ or §CITY_1§. Each one stands for a real value the user wrote, "
    "hidden from you on purpose. It is not a mistake by the user. Use a placeholder exactly as "
    "written, inside tool arguments too: it is swapped back for the real value before any tool "
    "runs and before the user sees your reply. Never ask the user for the real value and never "
    "say they sent a placeholder. When what is hidden would decide something, such as the currency "
    "of a price, the language or a local rule, don't guess: leave it in [brackets], like [price], "
    "and say so.")


def _with_placeholder_note(messages: list[dict]) -> list[dict]:
    """The note goes at the END of the system message, so the cached prefix of
    the prompt is the same whether or not this step scrubbed anything."""
    out = list(messages)
    for i, m in enumerate(out):
        if m.get("role") == "system" and isinstance(m.get("content"), str):
            out[i] = {**m, "content": m["content"].rstrip() + "\n\n" + PLACEHOLDER_NOTE}
            return out
    return [{"role": "system", "content": PLACEHOLDER_NOTE}] + out


class MirrorHidesPictures(RuntimeError):
    """Pictures with the Privacy Mirror on: nothing was sent."""


def _refuse_pictures(messages: list[dict], base_url: str, model: str) -> None:
    """A picture the person attached, for a hosted model that could look at it, with the Privacy Mirror on: said, not left out.

    It was dropped without a word, and the answer was a guess from whatever text could be read in it (the owner's decision,
    2026-12-30). Not for a model that reads words only: switching the Mirror off would change nothing there. What a tool saw
    is `pictured`: it has its words, and the model is told that the pictures weren't sent. So has a document, whose pages (`says`)
    aren't drawn with the Mirror on (context/images.py may_look)."""
    from ..settings import service as settings_service
    if (any(not p.get("says") for m in messages if not m.get("pictured") for p in m.get("images") or ()) and settings_service.mirror_on()
            and _can_see(base_url, model, LIST_WAIT_S)):
        raise MirrorHidesPictures("Your message wasn't sent. The Privacy Mirror is on, and it can't hide personal details in a picture. "
                                  "Switch it off in Settings \u203a Privacy & Security and try again, send the message without the "
                                  "picture, or choose a model on this computer.")


class MirrorNotReady(RuntimeError):
    """The Privacy Mirror's model is still on its way, so nothing was sent."""


def _scrub_outbound(messages: list[dict]) -> tuple["ScrubSession | None", list[dict]]:
    """Pseudonymize everything about to leave the device through one
    ScrubSession, so the cloud model sees consistent placeholders for repeated
    values and the reply can be rehydrated unambiguously.

    Returns (session, scrubbed_messages). `session` is None when the feature
    is off or the scrub itself fails — the caller then sends `messages`
    unchanged rather than blocking the turn on a privacy layer that isn't
    working, mirroring V1's own "log and continue unscrubbed" choice at this
    exact boundary.

    One thing does hold the message back: a model that isn't there yet, because it
    is loading or downloading or couldn't be. The patterns alone know no names
    or addresses, and after 45 s of waiting the message went out with only them.
    It raises MirrorNotReady instead (2026-12-25). Who chose to go without the
    model (models/parts.py) has said that the patterns are enough.

    Primnox's own system prompt, the FIRST message, is EXEMPT, and that is not
    a privacy hole: it contains none of the user's data, and it carries the
    tool syntax the model has to reproduce verbatim. Later system messages are
    the user's data (memory, attached files, the summary of earlier turns; see
    context/service.py) and are scrubbed like anything else. Scrubbing the
    prompt was
    measured doing real damage — `<run_python>...</run_python>` came back as
    §BIC_1§ (detected as a bank code), `react` as §STATE_1§, a lone `|` as
    §USERAGENT_1§ — so the model was being handed instructions it could no
    longer follow, in exchange for hiding nothing. Every other role still goes
    through the scrubber untouched by this change.
    """
    from ..settings import service as settings_service
    if not settings_service.mirror_on():
        return None, messages
    # Pictures stay on this PC while the Mirror is on: it scrubs personal details
    # out of text, and a picture can't be scrubbed. One the person attached never
    # gets this far where the model could have seen it (_refuse_pictures).
    messages = _with_thinking(_without_images(_said_unseen(messages)), "")

    try:
        from ..privacy.mirror import ScrubSession, ensure_model_ready, model_status
        # Waits for a cold-start model load so the FIRST cloud message of a
        # session is never sent unscrubbed. Normally instant once the model
        # has loaded once — see ensure_model_ready()'s own docstring.
        if not ensure_model_ready(timeout=45):
            state = model_status()
            if state in ("loading", "not_started"):
                raise MirrorNotReady("The Privacy Mirror is still getting its model, so your message was not sent. "
                                     "Try again in a few minutes. Settings › Privacy & Security shows how far it is.")
            if state != "declined":
                raise MirrorNotReady("The Privacy Mirror couldn't get its model, so your message was not sent. Check your "
                                     "connection and try again, or go on without it in Settings › Privacy & Security.")
        sess = ScrubSession()
        scrubbed = []
        own, back = _this_reply.get(), []
        for i, m in enumerate(messages):
            content = m.get("content")
            wrote = own.find(content) if own is not None and m.get("role") == "assistant" and isinstance(content, str) else None
            if wrote is not None:
                back.append((i, wrote))
            elif isinstance(content, str) and not (i == 0 and m.get("role") == "system"):
                m = {**m, "content": sess.scrub_reply(content) if m.get("role") == "assistant" else sess.scrub(content)}
            scrubbed.append(m)
        # Last, when every detail in the rest of the request is known.
        for i, wrote in back:
            scrubbed[i] = {**scrubbed[i], "content": sess.hand_back(*wrote)}
        if sess.to_original:
            scrubbed = _with_placeholder_note(scrubbed)
        return sess, scrubbed
    except (MirrorNotReady, MirrorHidesPictures):
        raise
    except Exception as exc:
        import logging
        logging.getLogger("primnox2.privacy").warning(
            f"Privacy Mirror scrub failed (sending unscrubbed): {exc}")
        return None, messages
