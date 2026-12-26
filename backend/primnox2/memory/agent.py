"""The memory agent: the chat's own model (the active profile) keeps the user's
memory organised, the way
an assistant keeps its own notes: an index it always sees, earlier entries it
opens when it needs them, and tools to file and to retire.

For each saved memory, in the background and in the order they were saved,
once no reply is being written (or at most five minutes after it was queued):

  - the memory is already stored, and judged by the rules, as without it;
  - Gemma is shown the folder index (memory/folders.py), the earlier memories
    that may be related (the most similar, plus those filed in folders the new
    one names) with their day and slot, any replacement the quick rules guessed,
    and the new memory. Nothing said after it is ever shown;
  - it answers with tool calls (Ollama's native tools, reasoning off): it files
    the memory in folders and a slot, makes or updates folders, and says which
    earlier memory, if any, the new one replaced;
  - code checks every call and answers it, so a refused call can be put right:
    a memory replaces only one filed under the SAME slot (the same attribute of
    the same person or thing), only one it was shown, and a safety fact (an
    allergy, a medication) only when a second look with reasoning on is at least
    `memory.llm_verify_confidence` sure;
  - a replacement the quick rules guessed stands only if Gemma confirms it.

Why not ask about pairs: put to Gemma two sentences at a time, about ten blind
questions a save, it retired 9 of 197 facts that were never replaced on blind v2
(the trained head 1). Here it sees the related memories together, files the new
one, and a wrong "replaces" across attributes cannot pass the slot check.

Retiring uses `superseded_by`, so search, the prompt and the Memory page work
as before; every change is logged in `memory_actions` and can be undone. With
Ollama down or the model missing, the rules' result stands and saves go to the
verifier. Like the verifier, the queue lives in memory and a restart drops it.

PRIMNOX2_MEMORY_AGENT_MODEL="omniroute:<model id>" runs the same job on a cloud
model through the OmniRoute gateway (OpenAI tool calls), the safety second look
included, so the GPU is left alone. The memories then leave the machine, so it
is only ever chosen deliberately, as for the verifier.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from . import folders, head, quiet, verifier

log = logging.getLogger(__name__)

DEFAULT_MODEL = head.DEFAULT_MODEL
# A tool call is 10-60 tokens; the room is for a turn that makes several.
TURN_TOKENS = 512
# Added for a cloud model that will not turn reasoning off; "low" used 50-190.
REASONING_ROOM = 1536
COOLDOWN_S = 60

# Cloud models that answered 400 to reasoning off.
_must_reason: set[str] = set()

SYSTEM = """You keep the user's long-term memory organised, the way a careful assistant keeps its own notes.

Memory is kept in FOLDERS: one per person, pet, place, organisation, thing or activity in the user's life, plus F1, which IS the user: the person saying these memories. What the user says about themselves goes in F1; when they give their own name, add it to F1 with update_folder(folder="F1", name=...). Never make a folder for the user. A memory is filed under each SLOT it sets or adds to, "<folder id>.<key>" (F1.commute, F2.lives_in, F3.age): one file_memory call per slot, at most four, each listing every folder it is about. A slot holds ONE value at a time (where someone lives, an employer, a phone, how they commute) or MANY (hobbies, pets, trips, events, likes).

A slot belongs to the folder whose attribute it is. What someone has or uses (their car, phone, home, job, manager, doctor, school, music app) is a slot of the owner: F1.car, F1.phone, F2.manager. The thing itself gets its own folder too, listed after the owner. So "My dentist is Dr Rao" is F1.dentist, in F1 and Dr Rao's folder, and a later "I see Dr Mehta now, Dr Rao retired" is F1.dentist as well, in F1 and Dr Mehta's folder, and replaces it. The thing's own slots are for facts about the thing itself (its colour, its age).

A new memory has just been saved. You see the folders so far, the earlier memories that may be related, and the new one. You never see anything said after it. Use the tools:
1. File it with file_memory: the slot's folder first, then every other folder it is about. Reuse an existing folder and an existing slot key whenever it fits, whatever the wording. Make a folder with new_folder only for a specific person, pet, place, organisation, thing or activity that has none yet ("friends" and "work" are not folders). Someone called "my sister" and later "my sister Ana" is one folder: add the name with update_folder. One-off happenings go to <folder>.events.
2. If the new memory makes an earlier one no longer true, call replace with that memory's id. Only an earlier memory about the same attribute of the same person or thing can be replaced, and most new memories replace nothing: a second value of something that holds many (another pet, another language), more detail about the same fact, news about someone else, and a one-off event or plan all leave earlier memories standing. A change can be implied: got a new one, moved, switched, left, finished, stopped.
3. If the quick rules guessed a replacement, confirm it with replace only if it is right; otherwise leave it and it is undone.
4. Before done, look again at every earlier memory under a ONE-value slot the new memory also fills: replace it if the new memory changes it.
5. Call done.
Use open_folder or search_memory only when what you were shown is not enough."""


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": required}}}


_STR = {"type": "string"}
TOOLS = [
    # The folder's type is asked for as "category": Gemma left a parameter named
    # "type" out of every call, over and over, on the development set.
    _fn("new_folder", "Make a folder for a specific person, pet, place, organisation, thing or activity.",
        {"name": _STR, "category": {"type": "string", "enum": [t for t in folders.TYPES if t != "speaker"]},
         "link": {"type": "string", "description": "how it relates to the user, e.g. 'my sister'"},
         "aliases": {"type": "array", "items": _STR, "description": "other ways it is called, e.g. 'my sister', 'sis'"}},
        ["name", "category", "link"]),
    _fn("update_folder", "Rename a folder, add aliases, or change its link.",
        {"folder": _STR, "name": _STR, "add_aliases": {"type": "array", "items": _STR}, "link": _STR}, ["folder"]),
    _fn("file_memory", "File a memory (the new one unless another id is given) under one slot it sets or adds "
                       "to, in every folder it is about. Call it again for each further slot, at most four.",
        {"memory": {"type": "string", "description": "'new', or an earlier memory's id"},
         "folders": {"type": "array", "items": _STR, "description": "folder ids, the slot's folder first"},
         "slot": {"type": "string", "description": "<folder id>.<snake_case key>, e.g. F1.commute"},
         "holds": {"type": "string", "enum": list(folders.HOLDS)},
         "kind": {"type": "string", "enum": list(folders.KINDS)},
         "move": {"type": "boolean", "description": "true to file it ONLY under this slot, dropping its others"}},
        ["folders", "slot", "holds", "kind"]),
    _fn("replace", "Say that the new memory makes an earlier one no longer true.",
        {"old_id": {"type": "string", "description": "the earlier memory's id, e.g. m3"}, "reason": _STR}, ["old_id"]),
    _fn("open_folder", "List the earlier memories filed in a folder.", {"folder": _STR}, ["folder"]),
    _fn("search_memory", "Search the earlier memories.", {"query": _STR}, ["query"]),
    _fn("done", "Finish with this memory.", {}, []),
]


@dataclass
class Job:
    new_id: str
    text: str
    # What the verifier would have been asked about this save, handed on to it
    # when the model cannot be reached.
    fallback: verifier.Job | None = None


# What this process has done, for the benchmark and for tests; never persisted.
stats = {"jobs": 0, "steps": 0, "calls": 0, "refused": 0, "checks": 0, "retired": 0, "restored": 0,
         "unfiled": 0, "failed": 0, "ms": 0}


def reset_stats() -> None:
    for key in stats:
        stats[key] = 0


def _tunable(key: str):
    from ..settings import tunables
    return tunables.get(key)


def enabled() -> bool:
    # A paused memory learns nothing from chats either (memory/service.py).
    return bool(_tunable("memory.agent")) and not _tunable("memory.paused")


ACTIVE = "active"


def model_name() -> str:
    # Default: the model the chat is using right now (the active profile), so
    # memory is filed by the same model the user picked. A fixed model can
    # still be forced with PRIMNOX2_MEMORY_AGENT_MODEL (an Ollama name, or
    # "omniroute/<id>").
    return os.getenv("PRIMNOX2_MEMORY_AGENT_MODEL") or ACTIVE


def uses_active() -> bool:
    return model_name() == ACTIVE


def _active_endpoint() -> "tuple[str, dict, str] | None":
    """(chat/completions URL, headers, model) of the active chat profile, or
    None when it is not an OpenAI-compatible provider."""
    from ..models import gateway
    from ..settings.cli_connections import plan_refused
    provider, _ = gateway.active_provider()
    base = getattr(provider, "base_url", "")
    if plan_refused(base):       # this asks the address itself, past the gateway's own check
        return None
    model = getattr(provider, "model", "")
    if not base or not model or getattr(provider, "api_type", "openai") == "anthropic":
        return None
    headers = {"Content-Type": "application/json", "x-omniroute-no-cache": "true"}
    key = getattr(provider, "api_key", "")
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return f"{base}/chat/completions", headers, model


def _off_device(body: dict, send) -> dict:
    """`send(body)` with names, numbers and addresses replaced on the way out and
    put back in the answer, as a chat message's are (gateway._scrub_outbound).
    Memories are the most personal text there is, and until 2026-12-17 they left
    for the active cloud model as they were written."""
    from ..models import gateway
    session, sent = gateway._scrub_outbound(body.get("messages") or [])
    if session is None:                                # switched off by the person
        return send(body)

    def each(value, change):
        if isinstance(value, str):
            return change(value)
        if isinstance(value, dict):
            return {k: each(v, change) for k, v in value.items()}
        return [each(v, change) for v in value] if isinstance(value, list) else value

    def calls(message: dict, change) -> dict:
        if not message.get("tool_calls"):
            return message
        out = []
        for c in message["tool_calls"]:
            fn = dict(c.get("function") or {})
            try:
                fn["arguments"] = json.dumps(each(json.loads(fn.get("arguments") or "{}"), change), ensure_ascii=False)
            except (TypeError, ValueError):
                fn["arguments"] = change(str(fn.get("arguments") or ""))
            out.append({**c, "function": fn})
        return {**message, "tool_calls": out}

    reply = send({**body, "messages": [calls(m, session.scrub) for m in sent]})
    for choice in reply.get("choices") or []:
        message = choice.get("message")
        if isinstance(message, dict):
            if isinstance(message.get("content"), str):
                message["content"] = session.rehydrate(message["content"])
            choice["message"] = calls(message, session.rehydrate)
    return reply


def _post_active(body: dict) -> dict:
    from ..models import gateway
    if gateway.active_provider()[0].is_local:
        return _send_active(body)
    return _off_device(body, _send_active)


def _send_active(body: dict) -> dict:
    found = _active_endpoint()
    if found is None:
        raise ValueError("the active chat model is not an OpenAI-compatible endpoint")
    url, headers, model = found
    from ..models import gateway, spend
    paid = not gateway.active_provider()[0].is_local and not spend.is_free(model)
    if paid:
        spend.check()
    req = urllib.request.Request(url, data=json.dumps(dict(body, model=model)).encode(), headers=headers)
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=max(head.TIMEOUT_S, 180)) as r:
                reply = json.loads(r.read())
            if paid:
                spend.record((reply.get("usage") or {}).get("cost"))
            return reply
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt:
                raise
    raise AssertionError("unreachable")


def cloud_model() -> str | None:
    """The OmniRoute model id when the agent runs in the cloud, else None."""
    model = model_name()
    return model[len(verifier._OMNIROUTE):] if model.startswith(verifier._OMNIROUTE) else None


# ── Reaching the model ───────────────────────────────────────────────────────
_state = {"warned": False, "down_until": 0.0, "device": None, "ready": False}
_ready_lock = threading.Lock()


def _chat(messages: list[dict]) -> dict:
    if uses_active():
        return _chat_openai(None, messages, post=_post_active)
    cloud = cloud_model()
    if cloud:
        return _chat_cloud(cloud, messages)
    # The native route, at the size chat loads models at: Ollama reloads a
    # model whenever a request asks for another context size.
    return head._post("/api/chat", {
        "model": model_name(), "stream": False, "think": False, "tools": TOOLS, "messages": messages,
        "options": {"temperature": 0, "num_ctx": int(_tunable("models.ollama_context")),
                    "num_predict": TURN_TOKENS}})


def _omniroute() -> str:
    return os.getenv("OMNIROUTE_HOST", "http://127.0.0.1:20128").rstrip("/").removesuffix("/v1")


def _post_cloud(body: dict) -> dict:
    return _off_device(body, _send_cloud)


def _send_cloud(body: dict) -> dict:
    # OmniRoute caches replies by prompt; a job must see the model's own answer.
    req = urllib.request.Request(f"{_omniroute()}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-omniroute-no-cache": "true"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=head.TIMEOUT_S) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            # The provider behind the gateway fails a request now and then (a
            # 502 after 20 s, then fine); one more try before the agent stands
            # down for COOLDOWN_S. Out of credit (402) or refused (4xx) is final.
            if e.code < 500 or attempt:
                raise
    raise AssertionError("unreachable")


def _openai_messages(messages: list[dict]) -> list[dict]:
    """The job's messages as an OpenAI endpoint takes them: arguments as JSON
    text, and each tool answer tied to its call by id rather than by name."""
    out = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            calls = []
            for c in m["tool_calls"]:
                fn = c.get("function") or {}
                args = fn.get("arguments")
                calls.append({"id": c.get("id"), "type": "function",
                              "function": {"name": fn.get("name", ""),
                                           "arguments": args if isinstance(args, str) else json.dumps(args or {})}})
            out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m.get("tool_call_id"), "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def _chat_cloud(model: str, messages: list[dict]) -> dict:
    return _chat_openai(model, messages, post=_post_cloud)


def _chat_openai(model, messages: list[dict], *, post) -> dict:
    """One turn through OmniRoute, answered in the shape Ollama gives, so the
    job runs the same either way. Calls without an id get one, unique within
    the job, for the tool answers to name.

    Reasoning is off, as for Gemma. A model that refuses that (Gemini 3.7 Flash
    does) reasons at "low" with room for it on top of the turn: its reasoning
    counts against max_tokens, and at 512 it once spent them all and answered
    nothing."""
    body = {"model": model, "stream": False, "temperature": 0, "max_tokens": TURN_TOKENS,
            "reasoning": {"enabled": False}, "tools": TOOLS, "messages": _openai_messages(messages)}
    key = model or ACTIVE
    if key in _must_reason:
        body |= {"max_tokens": TURN_TOKENS + REASONING_ROOM, "reasoning": {"effort": "low"}}
    try:
        reply = post(body)
    except urllib.error.HTTPError as e:
        if e.code != 400 or key in _must_reason:
            raise
        _must_reason.add(key)
        return _chat_openai(model, messages, post=post)
    message = ((reply.get("choices") or [{}])[0].get("message") or {})
    calls = [dict(c, id=c.get("id") or f"call_{len(messages)}_{i}")
             for i, c in enumerate(message.get("tool_calls") or [])]
    return {"message": {"role": "assistant", "content": message.get("content") or "", "tool_calls": calls}}


def _review(asked: str) -> verifier.Verdict | None:
    """The safety second look, on the agent's own model. In the cloud the
    confidence is read from token probabilities only: a model that sends none
    gives 0, so a safety fact never goes on its word alone."""
    cloud = cloud_model()
    if uses_active():
        cloud, post = None, _post_active
    elif not cloud:
        return head.review(asked)
    else:
        post = _post_cloud
    began = time.perf_counter()
    body = {"model": cloud, "stream": False, "temperature": 0, "max_tokens": head.REVIEW_TOKENS,
            "logprobs": True, "top_logprobs": 5,
            "messages": [{"role": "system", "content": head.SYSTEM}, {"role": "user", "content": asked}]}
    try:
        try:
            reply = post(body)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            reply = post({k: v for k, v in body.items() if k not in ("logprobs", "top_logprobs")})
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError):
        return None
    choice = (reply.get("choices") or [{}])[0]
    logprobs = (choice.get("logprobs") or {}).get("content") or []
    got = head.read({"message": {"content": (choice.get("message") or {}).get("content") or ""},
                     "logprobs": logprobs})
    if got is None:
        return None
    sure = got[1] if logprobs else 0.0
    return verifier.Verdict(got[0], sure, int((time.perf_counter() - began) * 1000))


def available() -> bool:
    """Whether a save should go to the agent: switched on, and not inside the
    pause after the model could not be reached. Never asks the server."""
    return enabled() and time.monotonic() >= _state["down_until"]


def device() -> str | None:
    return _state["device"]


def _unavailable(why: str) -> None:
    _state["down_until"] = time.monotonic() + COOLDOWN_S
    _state["ready"] = False
    if not _state["warned"]:
        _state["warned"] = True
        log.warning("memory agent: %s; updates are judged by the rules alone", why)


def _ready() -> bool:
    with _ready_lock:
        if _state["ready"]:
            return True
        if time.monotonic() < _state["down_until"]:
            return False
        if uses_active():
            # Nothing to probe cheaply on every provider; the first job's own
            # call is the check, and a failure there sets the cooldown.
            if _active_endpoint() is None:
                _unavailable("the active chat model is not an OpenAI-compatible endpoint")
                return False
            _state["ready"] = True
            return True
        cloud = cloud_model()
        server = "OmniRoute" if cloud else "Ollama"
        try:
            if cloud:
                # Listing costs nothing; a request would bill a turn.
                with urllib.request.urlopen(f"{_omniroute()}/v1/models", timeout=head.TIMEOUT_S) as r:
                    listed = {m.get("id") for m in json.loads(r.read()).get("data", [])}
                if cloud not in listed:
                    _unavailable(f"OmniRoute has no model {cloud}")
                    return False
            else:
                head._post("/api/show", {"model": model_name()})
        except urllib.error.HTTPError as e:
            _unavailable(f"{server} has no model {model_name()} (HTTP {e.code})")
            return False
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError) as e:
            _unavailable(f"{server} could not be reached ({getattr(e, 'reason', e)})")
            return False
        _state["ready"] = True
        return True


def prepare() -> bool:
    """Load the model now and note where it runs, for benchmarks that want the
    cold start paid first."""
    if not enabled() or not _ready():
        return False
    if uses_active():
        found = _active_endpoint()
        _state["device"] = f"{found[2]} (the active chat model)" if found else None
        return True
    if cloud_model():
        _state["device"] = f"{cloud_model()} via OmniRoute (cloud)"
        return True
    try:
        _chat([{"role": "user", "content": "Say ok."}])
        loaded = next((m for m in head._get("/api/ps").get("models", []) if m.get("name") == model_name()), None)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False
    share = (loaded or {}).get("size_vram", 0) / max(1, (loaded or {}).get("size", 0) or 1)
    _state["device"] = f"{model_name()} via Ollama" + (f", {share:.0%} on the GPU" if loaded else "")
    return True


# ── One job ──────────────────────────────────────────────────────────────────
class _Session:
    """What Gemma is shown for one new memory, and what its tool calls decide."""

    def __init__(self, job: Job, view: dict):
        self.job, self.new = job, view["new"]
        self.earlier = {r["id"]: r for r in view["standing"] + view["retired_here"]}
        self.guessed = {r["id"] for r in view["retired_here"]}
        self.names: dict[str, str] = {}        # m3 -> memory id
        self.ids: dict[str, str] = {}          # memory id -> m3
        self.retire: dict[str, dict] = {}
        self.reasons: dict[str, str] = {}
        self.filed = folders.filing(self.new["id"])
        self.checked = False
        self.finished = False

    # ── how memories are written for Gemma ──
    def name(self, memory_id: str) -> str:
        if memory_id not in self.ids:
            short = f"m{len(self.ids) + 1}"
            self.ids[memory_id], self.names[short] = short, memory_id
        return self.ids[memory_id]

    def lines(self, rows: list[dict]) -> str:
        have = folders.slots()
        filed = folders.filings([r["id"] for r in rows])
        out = []
        for r in sorted(rows, key=lambda r: r["created_at"]):
            f = filed.get(r["id"])
            where = ", ".join(f"{s} ({have.get(s, 'one')})" for s in f["slots"]) if f else "not filed"
            out.append(f'{self.name(r["id"])} [{head._day(r["created_at"])}] {where}: "{r["text"]}"')
        return "\n".join(out)

    def first_message(self, related: list[dict]) -> str:
        parts = ["Folders so far:", folders.index_text(), ""]
        parts += ["Earlier memories that may be related (id, day said, slot):",
                  self.lines(related) if related else "(none)", ""]
        if self.guessed:
            guessed = ", ".join(self.name(i) for i in sorted(self.guessed, key=lambda i: self.earlier[i]["created_at"]))
            parts += [f"The quick rules guessed that the new memory replaces {guessed}. "
                      "Confirm with replace only if that is right; otherwise it is undone.", ""]
        parts.append(f'New memory [{head._day(self.new["created_at"])}]: "{self.new["text"]}"')
        return "\n".join(parts)

    # ── the tools ──
    def run(self, name: str, args: dict) -> str:
        stats["calls"] += 1
        tool = getattr(self, f"_t_{name}", None)
        if tool is None:
            return self._refuse(f"there is no tool {name!r}")
        try:
            return tool(args if isinstance(args, dict) else {})
        except ValueError as e:
            return self._refuse(str(e))

    def _refuse(self, why: str) -> str:
        stats["refused"] += 1
        return f"refused: {why}"

    def _memory(self, ref) -> str | None:
        ref = str(ref or "new").strip()
        if ref.lower() in ("new", "", self.new["id"]):
            return self.new["id"]
        mid = self.names.get(ref)
        return mid if mid in self.earlier else None

    def _t_new_folder(self, a: dict) -> str:
        me = folders.speaker()
        name, link = str(a.get("name", "")).strip(), str(a.get("link", "")).strip().lower()
        if link in _SELF_LINKS or name.lower() in {me["name"].lower(), *(x.lower() for x in me["aliases"])}:
            return self._refuse(f"{me['id']} is the user; to record their name, use "
                                f"update_folder(folder=\"{me['id']}\", name=...)")
        found = folders.find_folder(a.get("name", ""), a.get("link", ""))
        if found:
            return f"already there: {folders.describe(found)}; use it"
        category = str(a.get("category") or a.get("type") or "").strip().lower()
        if category not in folders.TYPES or category == "speaker":
            return self._refuse('new_folder needs "category", one of: '
                                + ", ".join(t for t in folders.TYPES if t != "speaker"))
        f = folders.new_folder(a.get("name", ""), category, link=a.get("link", ""),
                               aliases=_as_list(a.get("aliases")))
        return f"ok: made {folders.describe(f)}"

    def _t_update_folder(self, a: dict) -> str:
        f = folders.update_folder(str(a.get("folder", "")), name=a.get("name"),
                                  add_aliases=_as_list(a.get("add_aliases")), link=a.get("link"))
        return f"ok: {folders.describe(f)}" if f else self._refuse(f"no folder {a.get('folder')!r}")

    def _t_file_memory(self, a: dict) -> str:
        target = self._memory(a.get("memory"))
        if target is None:
            return self._refuse(f"no memory {a.get('memory')!r} among those shown")
        who = "the new memory" if target == self.new["id"] else self.name(target)
        slot = folders.normal_slot(str(a.get("slot", "")))
        folders.parse_slot(slot)
        holds = folders.ensure_slot(slot, "many" if "many" in str(a.get("holds", "")).lower() else "one")
        got = folders.file(target, _as_list(a.get("folders")), slot, str(a.get("kind", "fact")),
                           only=_truthy(a.get("move")), actor="agent")
        if target == self.new["id"]:
            self.filed = got
        return f"ok: {who} is filed under {', '.join(got['slots'])} ({slot}: {holds}), in {', '.join(got['folders'])}"

    def _t_replace(self, a: dict) -> str:
        ref = str(a.get("old_id", "")).strip()
        mid = self.names.get(ref)
        if mid not in self.earlier:
            return self._refuse(f"no earlier memory {ref!r} among those shown; use an id from the list")
        if not self.filed:
            return self._refuse("file the new memory first (file_memory), then replace")
        old = self.earlier[mid]
        theirs = folders.filing(mid)
        if theirs is None:
            return self._refuse(f"{ref} has no slot yet; file it first with file_memory(memory=\"{ref}\", ...)")
        if not set(theirs["slots"]) & set(self.filed["slots"]):
            return self._refuse(
                f"{ref} is filed under {', '.join(theirs['slots'])} and the new memory under "
                f"{', '.join(self.filed['slots'])}. A memory only replaces one about the same attribute of the same "
                "person or thing. If the new memory really sets one of those, file it under that slot too and call "
                "replace again; otherwise leave it.")
        # Same slot is not enough when the slot belongs to someone else: a
        # memory about Ravi filed by mistake under Priya's folder would share
        # her "lives_in" and retire her address. Outside the speaker's own
        # folder, the new memory must name whoever the slot is about (their
        # name or an alias); when it does not, nothing is replaced.
        shared = set(theirs["slots"]) & set(self.filed["slots"])
        if not any(_names_owner(slot, self.new["text"]) for slot in shared):
            owners = ", ".join(sorted({_owner_label(slot) for slot in shared}))
            return self._refuse(
                f"the new memory does not name {owners}, whose slot it would change, so {ref} stays. "
                "If it really is about them, it will say so; otherwise file it in the right folder.")
        from . import service
        from ..cognition import side_by_side
        if side_by_side.somebody_else(self.new["text"], old["text"]):
            return self._refuse(f"{ref} is about somebody else than the new memory; both stay")
        if service._is_safety_fact(old["text"]):
            sure = _tunable("memory.llm_verify_confidence")
            verdict = _review(head.state(old, self.new))
            backs = verdict is not None and verdict.relation == "replaces" and verdict.confidence >= sure
            if verdict is not None:
                verifier._record(verifier.Job(self.new["id"], self.new["text"]),
                                 {"id": mid, "text": old["text"], "sim": None}, verdict, backs, model=model_label())
            if not backs:
                return self._refuse(f"{ref} is a safety fact and a second look did not confirm the change; it stays")
        self.retire[mid] = {"id": mid, "text": old["text"]}
        self.reasons[mid] = str(a.get("reason", ""))[:200]
        return f"ok: {ref} will be retired, replaced by the new memory"

    def _t_open_folder(self, a: dict) -> str:
        fid = str(a.get("folder", "")).strip()
        if folders.folder(fid) is None:
            return self._refuse(f"no folder {fid!r}")
        rows = folders.members(fid, among=set(self.earlier))
        return self.lines([self.earlier[r["id"]] for r in rows]) or f"{fid} has no earlier memories"

    def _t_search_memory(self, a: dict) -> str:
        from . import service
        hits = [h for h in service.search(str(a.get("query", "")), limit=20) if h["id"] in self.earlier]
        return self.lines([self.earlier[h["id"]] for h in hits[:8]]) or "nothing found"

    def _t_done(self, a: dict) -> str:
        if not self.filed:
            return self._refuse("the new memory is not filed yet; call file_memory, then done")
        if not self.checked:
            # Asked once: on the development set Gemma filed a new phone, car or
            # manager beside the old one and finished without a word about it.
            self.checked = True
            open_ = self._sharing_one_value_slot()
            if open_:
                stats["checks"] += 1
                listed = "; ".join(f"{self.name(mid)} ({', '.join(slots)})" for mid, slots in open_)
                return (f"check first: {listed} shares a one-value slot with the new memory. If the new memory "
                        "changes it, call replace with its id; if both stay true, call done again.")
        self.finished = True
        return "ok"

    def _sharing_one_value_slot(self) -> list[tuple[str, list[str]]]:
        have = folders.slots()
        mine = {s for s in self.filed["slots"] if have.get(s) == "one"}
        shown = [mid for mid in self.ids if mid in self.earlier and mid not in self.retire]
        out = []
        for mid, f in folders.filings(shown).items():
            shared = sorted(mine & set(f["slots"]))
            if shared:
                out.append((mid, shared))
        return out


_SELF_LINKS = frozenset({"speaker", "me", "myself", "self", "user", "the user", "i", "the speaker"})


def _names_owner(slot: str, text: str) -> bool:
    """Whether `text` names the person or thing `slot` belongs to. The speaker's
    own slots always pass: a memory is written about the user."""
    import re
    fid = slot.split(".", 1)[0]
    if fid == folders.SPEAKER:
        return True
    owner = folders.folder(fid)
    if owner is None:
        return False
    names = [owner.get("name") or "", *(owner.get("aliases") or [])]
    lowered = text.lower()
    return any(n.strip() and re.search(rf"(?<!\w){re.escape(n.strip().lower())}(?!\w)", lowered)
               for n in names)


def _owner_label(slot: str) -> str:
    owner = folders.folder(slot.split(".", 1)[0])
    return f"\"{owner['name']}\"" if owner and owner.get("name") else slot.split(".", 1)[0]


def _transcript(job: Job, messages: list[dict]) -> None:
    """For development sets only: every job's conversation, appended to the file
    PRIMNOX2_MEMORY_AGENT_LOG names. It holds what the user said, so it is never
    on in the app and never pointed at a test set's run."""
    path = os.getenv("PRIMNOX2_MEMORY_AGENT_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"new_id": job.new_id, "messages": messages}, ensure_ascii=False, default=str) + "\n")
    except OSError:
        log.warning("memory agent: could not write the transcript", exc_info=True)


def _truthy(value) -> bool:
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(v) for v in value]


def related(view: dict) -> list[dict]:
    """The earlier memories worth showing: the most similar, those filed in a
    folder the new memory names, and any the quick rules retired for it."""
    from . import embeddings, service
    new, pool = view["new"], view["standing"] + view["retired_here"]
    if not pool:
        return []
    cap = int(_tunable("memory.agent_related"))
    by_id = {r["id"]: r for r in pool}
    compared = embeddings.compare(new["text"], pool)
    if compared is not None:
        _, sims = compared
        chosen = sorted(pool, key=lambda r: -sims[r["id"]])[:cap]
    else:
        chosen = [by_id[h["id"]] for h in service.search(new["text"], limit=cap * 2) if h["id"] in by_id][:cap]
    seen = {r["id"] for r in chosen}
    for fid in folders.named(new["text"]):
        for r in folders.members(fid, among=set(by_id))[-cap:]:
            if r["id"] not in seen:
                chosen.append(by_id[r["id"]])
                seen.add(r["id"])
    chosen += [r for r in view["retired_here"] if r["id"] not in seen]
    return chosen


def _process(job: Job) -> None:
    from . import service
    if not enabled():
        return
    if not _ready():
        verifier.submit([job.fallback])
        return
    view = service.head_view(job.new_id, job.text)
    if view is None:
        return
    folders.speaker()
    session = _Session(job, view)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": session.first_message(related(view))}]
    stats["jobs"] += 1
    began = time.perf_counter()
    nudged = False
    try:
        for _ in range(int(_tunable("memory.agent_steps"))):
            stats["steps"] += 1
            reply = (_chat(messages).get("message") or {})
            calls = reply.get("tool_calls") or []
            if not calls:
                if session.filed or nudged:
                    break
                nudged = True
                messages += [{"role": "assistant", "content": reply.get("content") or ""},
                             {"role": "user", "content": "Use the tools: file the new memory with file_memory, "
                                                         "then call done."}]
                continue
            messages.append({"role": "assistant", "content": reply.get("content") or "", "tool_calls": calls})
            for call in calls:
                fn = call.get("function") or {}
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except (ValueError, RecursionError):
                        args = {}
                answer = {"role": "tool", "tool_name": fn.get("name", ""),
                          "content": session.run(str(fn.get("name", "")), args or {})}
                if call.get("id"):
                    answer["tool_call_id"] = call["id"]
                messages.append(answer)
            if session.finished:
                break
    except Exception as e:
        stats["failed"] += 1
        _unavailable(f"{model_name()} failed ({e})")
        return
    finally:
        stats["ms"] += int((time.perf_counter() - began) * 1000)
        _transcript(job, messages)
    if not session.filed:
        # An agent that did not do its job undoes nothing: the rules' result stands.
        stats["unfiled"] += 1
        return
    restore = [{"id": i, "text": session.earlier[i]["text"]} for i in session.guessed if i not in session.retire]
    retire = [c for i, c in session.retire.items() if i not in session.guessed]
    if not retire and not restore and not (session.retire.keys() & session.guessed):
        return
    service.apply_head(job.new_id, job.text, retire, restore)
    for mid in session.retire:
        if (service.get(mid) or {}).get("superseded_by") == job.new_id:
            stats["retired"] += 1
            folders.log("replace", actor="agent", memory_id=mid, detail={
                "new_id": job.new_id, "old_text": session.earlier[mid]["text"], "reason": session.reasons.get(mid, ""),
                "rules_guessed": mid in session.guessed})
    for cand in restore:
        if (service.get(cand["id"]) or {}).get("superseded_by") is None:
            stats["restored"] += 1
            folders.log("keep", actor="agent", memory_id=cand["id"],
                        detail={"new_id": job.new_id, "old_text": cand["text"]})


# ── Running in the background ────────────────────────────────────────────────
_jobs: "queue.Queue[tuple[float, Job]]" = queue.Queue()

# Filed once the chat is quiet, at most five minutes after queueing (memory/quiet.py).
_lock = threading.Lock()
_thread: threading.Thread | None = None
_running = False


def submit(job: Job | None) -> None:
    if job is None:
        return
    _jobs.put((time.monotonic(), job))
    with _lock:
        global _thread, _running
        if _running:
            return
        _running = True
        _thread = threading.Thread(target=_work, name="memory-agent", daemon=True)
        _thread.start()


def _work() -> None:
    # A thread per burst, as the verifier's: it ends with its database connection.
    global _running
    from ..storage import db
    try:
        while True:
            with _lock:
                try:
                    queued_at, job = _jobs.get_nowait()
                except queue.Empty:
                    _running = False
                    return
            try:
                quiet.wait(queued_at)
                _process(job)
            except Exception:
                log.warning("memory agent: a job failed", exc_info=True)
            finally:
                _jobs.task_done()
    finally:
        db.close_connection()


def drain() -> None:
    """Block until every queued save has been filed."""
    _jobs.join()
    thread = _thread
    if thread is not None:
        thread.join()



def model_label() -> str:
    """The real model behind the agent, for the action log."""
    if uses_active():
        found = _active_endpoint()
        return found[2] if found else ACTIVE
    return model_name()
