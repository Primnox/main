"""The memory judge: the local Gemma 4 decides, in the background, which older
memories a new one makes out of date.

The word and meaning rules (`cognition/conflict.py`) retire a memory only on
evidence they can name, and on the blind set they notice 55% of real changes
(65% with the verifier's check). A small trained model first played this part
(Laya 421M, github.com/Primnox/Memory-system `system_one/`: 105 of 112 changes
on blind v2, 1 wrong retirement). The local Gemma 4 plays it now, so there is one
installed model to look after and no training pipeline. It has the last word on
what a new memory replaced:

  - a save is stored and judged by the rules at once, exactly as without it;
  - a background thread then reads the new memory against the most similar
    standing memories and those that share a named person or thing with it
    (what catches "we broke up" ending "weekend trips with Tom"), and asks Gemma
    of each pair the question the trained head was asked, with its reasoning
    off. P(replaces) is read from the tokens it weighed where it wrote the
    relation, not from a number it states;
  - a pair at or above `memory.head_threshold` is retired, dated by the new
    memory; a retirement the rules made for this save that falls below the
    threshold is undone;
  - where it is unsure, Gemma looks again with its reasoning on, and that second
    look overrides the first only when it is itself at least
    `memory.llm_verify_confidence` sure;
  - it never retires a safety fact (an allergy, a medication) on the first look
    alone: the second look has to be sure too, or the fact stands.

The model is not shipped with the app (`ollama pull gemma4:26b-a4b-it-q4_K_M`,
about 17 GB). It is asked at `models.ollama_context`, the size chat loads it at,
so a Gemma that also answers chat is not reloaded between the two. A comparison
takes seconds where the trained head took 47 ms, which is why nothing waits for
it. With Ollama unreachable or the model not pulled it does nothing, the rules'
result stands and saves go to the verifier as before. Imports and edits are
judged by the rules alone. Like the verifier, the queue lives in memory and a
restart drops it.
"""
from __future__ import annotations

import json
import logging
import math
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from . import quiet, verifier

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gemma4:26b-a4b-it-q4_K_M"

# The question and options the trained head was asked (Memory-system
# `system_one/screen.py`), so the two can be compared pair for pair.
QUESTION = "How does the later message relate to the earlier statement?"
RELATION = {
    "replaces": "the earlier statement is no longer true now; the later one changed or ended it",
    "adds": "both stay true: a second or additional value of the same kind (another pet, another language)",
    "detail": "both stay true: the later one adds detail to the same fact",
    "other": "about a different person, thing or topic",
    "event": "a one-off event or plan that does not change the earlier fact",
}

# Made up for this prompt; none comes from an evaluation set.
_EXAMPLES = (
    ("I commute by bus, about forty minutes.", "Cycling to the office these days, twenty minutes door to door.",
     "replaces"),
    ("My laptop is a 2019 MacBook Air.", "The new ThinkPad arrived and I've set it up.", "replaces"),
    ("My brother lives in Cork.", "My brother finally moved to Galway.", "replaces"),
    ("I live in Porto.", "I live in Porto, in the Bonfim neighbourhood.", "detail"),
    ("I play the piano.", "Started learning guitar last month.", "adds"),
    ("I work at a bank.", "My sister works at a hospital.", "other"),
    ("I work from the Lisbon office.", "Flying to Berlin for a conference next week.", "event"),
)

SYSTEM = (
    "You keep a person's memory up to date. You are shown something the user said earlier and "
    f"something they said later, with the day each was said. {QUESTION}\n\n"
    "Choose exactly one relation:\n"
    + "\n".join(f"- {name}: {meaning}" for name, meaning in RELATION.items())
    + "\n\nA change may be implied rather than stated (got a new one, left, moved, switched, finished, "
    "stopped). A statement about someone else (a partner, a parent, a friend) is replaced only by a "
    "later one about that same person.\n\n"
    'Answer with JSON only: {"relation": "<one of the five>"}\n\nExamples:\n'
    + "\n".join(f'Earlier: "{old}" Later: "{new}" -> {{"relation": "{rel}"}}' for old, new, rel in _EXAMPLES)
)

# The first call loads the model from disk, about a minute on this hardware.
TIMEOUT_S = 180
# The first look's answer is about 8 tokens; the room is for a server that
# reasons although asked not to (it then says so in the log).
ANSWER_TOKENS = 256
# The second look reasons before it answers, and the reasoning counts against
# this: 200-320 tokens on the pairs it was tried on, so a small budget returns
# an empty answer.
REVIEW_TOKENS = 2048
ATTEMPTS = 2
# After a refused connection or a missing model every queued save would fail
# the same way, so none is sent here until this has passed.
COOLDOWN_S = 60

# P(replaces) for each state, in order; None where no usable answer came back.
Scorer = Callable[[list[str]], list["float | None"]]


@dataclass
class Job:
    new_id: str
    text: str
    # What the verifier would have been asked about this save, handed on to it
    # when the model cannot be reached.
    fallback: verifier.Job | None = None


# What this process has done, for the benchmark and for tests; never persisted.
stats = {"jobs": 0, "scored": 0, "unanswered": 0, "escalated": 0, "retired": 0, "restored": 0,
         "failed": 0, "ms": 0}


def reset_stats() -> None:
    for key in stats:
        stats[key] = 0


def _tunable(key: str):
    from ..settings import tunables
    return tunables.get(key)


def enabled() -> bool:
    return bool(_tunable("memory.head"))


def model_name() -> str:
    return os.getenv("PRIMNOX2_MEMORY_HEAD_MODEL") or DEFAULT_MODEL


# ── Asking Gemma ─────────────────────────────────────────────────────────────
_scorer: Scorer | None = None
_state = {"warned": False, "down_until": 0.0, "device": None}
_load_lock = threading.Lock()


def _host() -> str:
    host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    return host if "://" in host else f"http://{host}"


def _post(path: str, body: dict) -> dict:
    from ..models import local_slots
    req = urllib.request.Request(f"{_host()}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    # A slot like any chat reply: the head and the agent (which posts through
    # here) share Ollama's parallel slots with chat, Study and the verifier.
    with local_slots.slot(), urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.loads(r.read())


def _get(path: str) -> dict:
    with urllib.request.urlopen(f"{_host()}{path}", timeout=TIMEOUT_S) as r:
        return json.loads(r.read())


def _chat(asked: str, *, think: bool) -> dict:
    # The native route: Ollama's /v1 route ignores num_ctx.
    body = {"model": model_name(), "stream": False, "think": think, "logprobs": True, "top_logprobs": 5,
            "options": {"temperature": 0, "num_ctx": int(_tunable("models.ollama_context")),
                        "num_predict": REVIEW_TOKENS if think else ANSWER_TOKENS},
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": asked}]}
    if not think:
        # It constrains the whole reply, so it is left off when there is
        # reasoning to write first.
        body["format"] = "json"
    return _post("/api/chat", body)


_VALUE = re.compile(r'"relation"\s*:\s*"')


def _distribution(logprobs: list) -> dict[str, float] | None:
    """How likely Gemma found each relation, read from the alternatives it
    weighed at the token where it wrote the relation's name. The last such
    place counts: with reasoning on, the reasoning comes first in the same list
    and may spell out a relation of its own. None without token probabilities."""
    tokens = [entry.get("token") or "" for entry in logprobs]
    found = list(_VALUE.finditer("".join(tokens)))
    if not found:
        return None
    at, pos = found[-1].end(), 0
    for entry, token in zip(logprobs, tokens):
        if pos <= at < pos + len(token):
            weight: dict[str, float] = {}
            for alt in entry.get("top_logprobs") or []:
                word = (alt.get("token") or "")[at - pos:].strip(' "').lower()
                named = [r for r in RELATION if word and r.startswith(word)]
                if len(named) == 1:
                    weight[named[0]] = weight.get(named[0], 0.0) + math.exp(alt.get("logprob", -math.inf))
            total = sum(weight.values())
            return {r: w / total for r, w in weight.items()} if total else None
        pos += len(token)
    return None


def read(reply: dict) -> tuple[str, float, float] | None:
    """(relation, P(that relation), P(replaces)) from one reply, or None when it
    names no relation. Without token probabilities the named relation counts as
    certain."""
    message = reply.get("message") or {}
    content = message.get("content") or ""
    start, end = content.find("{"), content.rfind("}")
    try:
        relation = str(json.loads(content[start:end + 1])["relation"]).strip().lower()
    except (ValueError, KeyError, TypeError):
        if not content.strip() and message.get("thinking"):
            log.warning("memory head: %s reasoned past its token budget and gave no answer", model_name())
        return None
    if relation not in RELATION:
        return None
    seen = _distribution(reply.get("logprobs") or [])
    if not seen or relation not in seen:
        seen = {relation: 1.0}
    return relation, seen[relation], seen.get("replaces", 0.0)


def _first_look(asked: str) -> float | None:
    """P(replaces) with reasoning off. A server that is down or has no such
    model raises; an answer that cannot be read is asked for once more, then
    None."""
    began = time.perf_counter()
    for _ in range(ATTEMPTS):
        try:
            got = read(_chat(asked, think=False))
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as e:
            if not isinstance(e.reason, TimeoutError):
                raise
            got = None
        except (TimeoutError, ValueError):
            got = None
        if got is not None:
            stats["ms"] += int((time.perf_counter() - began) * 1000)
            return got[2]
    stats["unanswered"] += 1
    return None


def review(asked: str) -> verifier.Verdict | None:
    """The second look, reasoning first: the relation and how sure Gemma was of
    it, or None when nothing usable came back."""
    began = time.perf_counter()
    try:
        got = read(_chat(asked, think=True))
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError):
        return None
    if got is None:
        return None
    return verifier.Verdict(got[0], got[1], int((time.perf_counter() - began) * 1000))


def _score(states: list[str]) -> list[float | None]:
    return [_first_look(s) for s in states]


def device() -> str | None:
    """Where the model ran, as Ollama reported it after prepare(); None before."""
    return _state["device"]


def available() -> bool:
    """Whether a save should go to the judge rather than the verifier: switched
    on, and not inside the pause after the model could not be reached. Checked
    on every save, so it never asks the server itself."""
    return enabled() and time.monotonic() >= _state["down_until"]


def _unavailable(why: str) -> None:
    _state["down_until"] = time.monotonic() + COOLDOWN_S
    if not _state["warned"]:
        _state["warned"] = True
        log.warning("memory head: %s; updates are judged by the rules alone", why)


def _load() -> Scorer | None:
    global _scorer
    with _load_lock:
        if _scorer is not None:
            return _scorer
        if time.monotonic() < _state["down_until"]:
            return None
        try:
            _post("/api/show", {"model": model_name()})
        except urllib.error.HTTPError as e:
            _unavailable(f"Ollama has no model {model_name()} (HTTP {e.code})")
            return None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, ValueError) as e:
            _unavailable(f"Ollama could not be reached ({getattr(e, 'reason', e)})")
            return None
        _scorer = _score
        return _scorer


def prepare() -> bool:
    """Load the model now and note where it runs, for benchmarks that want the
    cold start paid first."""
    if not enabled() or _load() is None:
        return False
    warm = state({"text": "I live in Porto.", "created_at": 0}, {"text": "I live in Porto, in Bonfim.", "created_at": 0})
    try:
        if _first_look(warm) is None:
            return False
        loaded = next((m for m in _get("/api/ps").get("models", []) if m.get("name") == model_name()), None)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False
    stats["ms"] = 0
    if loaded and loaded.get("size"):
        share = loaded.get("size_vram", 0) / loaded["size"]
        _state["device"] = f"{model_name()} via Ollama, {share:.0%} on the GPU"
    else:
        _state["device"] = f"{model_name()} via Ollama"
    return True


# ── What to ask about ────────────────────────────────────────────────────────
# How the training data linked statements about the same person or thing
# (Memory-system `system_one/build_train.py`): capitalised words used as names
# somewhere other than the start of a sentence, and "my <relative or thing>".
_KIN = re.compile(r"\bmy (wife|husband|partner|boyfriend|girlfriend|fianc[eé]e?|son|daughter|kids?|mum|mom|"
                  r"mother|dad|father|brother|sister|grandma|grandmother|grandpa|grandfather|aunt|uncle|"
                  r"cousin|niece|nephew|dog|cat|puppy|kitten|boss|manager|landlord|flatmate|roommate|"
                  r"car|bike|flat|apartment|house|phone|laptop|gym|doctor|therapist)\b", re.I)
_WORD = re.compile(r"[A-Z][a-zA-Z'\-]+")
_SELF = frozenset({"I", "I'm", "I've", "I'd", "I'll"})


def _names(texts: list[str]) -> set[str]:
    seen = set()
    for text in texts:
        for m in _WORD.finditer(text):
            before = text[:m.start()].rstrip()
            if before and before[-1] not in ".!?\"“(":
                word = m.group().split("'")[0]
                if word not in _SELF:
                    seen.add(word)
    return seen


def _entities(text: str, names: set[str]) -> set[str]:
    found = {w.split("'")[0] for w in _WORD.findall(text)} & names
    return found | {"my " + m.group(1).lower() for m in _KIN.finditer(text)}


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()


def state(older: dict, newer: dict) -> str:
    return (f'Earlier ({_day(older["created_at"])}) the user said: "{older["text"]}"\n'
            f'Later ({_day(newer["created_at"])}) the user said: "{newer["text"]}"')


def candidates(view: dict) -> list[dict] | None:
    """The standing memories to put to the judge, most similar first, then those
    sharing a name; the rules' own retirements for this save are always among
    them, so the judge can undo them. None without an encoder."""
    from . import embeddings
    new, standing = view["new"], view["standing"]
    retired_here = view["retired_here"]
    pool = standing + [r for r in retired_here if r["id"] not in {s["id"] for s in standing}]
    if not pool:
        return []
    compared = embeddings.compare(new["text"], pool)
    if compared is None:
        return None
    _, sims = compared
    ranked = sorted(pool, key=lambda r: -sims[r["id"]])
    cap = int(_tunable("memory.head_candidates"))
    chosen = ranked[:cap]
    names = _names(view["earlier_texts"] + [new["text"]])
    mine = _entities(new["text"], names)
    linked = [r for r in ranked[cap:] if _entities(r["text"], names) & mine]
    chosen += linked[:int(_tunable("memory.head_linked"))]
    chosen_ids = {r["id"] for r in chosen}
    chosen += [r for r in retired_here if r["id"] not in chosen_ids]
    return chosen


# ── Deciding ─────────────────────────────────────────────────────────────────
def _supervisor(job: Job, cand: dict, asked: str, applied_if: Callable[[verifier.Verdict], bool]):
    """Gemma's second look at one pair, recorded as the verifier's answers are."""
    stats["escalated"] += 1
    verdict = review(asked)
    if verdict is not None:
        verifier._record(verifier.Job(job.new_id, job.text),
                         {"id": cand["id"], "text": cand["text"], "sim": None},
                         verdict, applied_if(verdict), model=model_name())
    return verdict


def decide(job: Job, cand: dict, p: float, asked: str) -> bool:
    """Whether `cand` is replaced by the new memory, given the first look's
    P(replaces) for `asked` (the pair as Gemma was shown it)."""
    from . import service
    threshold = _tunable("memory.head_threshold")
    sure = _tunable("memory.llm_verify_confidence")
    replaced = p >= threshold
    verdict = None

    def backs(v: verifier.Verdict) -> bool:
        return v.confidence >= sure and v.relation == "replaces"

    if _tunable("memory.head_supervise") and abs(p - threshold) < _tunable("memory.head_unsure"):
        verdict = _supervisor(job, cand, asked, backs)
        if verdict is not None and verdict.confidence >= sure:
            replaced = verdict.relation == "replaces"
    if replaced and not cand.get("retired_here") and service._is_safety_fact(cand["text"]):
        if verdict is None:
            verdict = _supervisor(job, cand, asked, backs)
        replaced = verdict is not None and backs(verdict)
    return replaced


def _process(job: Job) -> None:
    from . import service
    if not enabled():
        return
    scorer = _scorer or _load()
    if scorer is None:
        verifier.submit([job.fallback])
        return
    view = service.head_view(job.new_id, job.text)
    if view is None:
        return
    chosen = candidates(view)
    if not chosen:
        return
    stats["jobs"] += 1
    asked = [state(c, view["new"]) for c in chosen]
    try:
        probs = scorer(asked)
    except Exception as e:
        stats["failed"] += 1
        _unavailable(f"{model_name()} failed ({e})")
        return
    stats["scored"] += len(chosen)
    retire, restore = [], []
    for cand, p, pair in zip(chosen, probs, asked):
        if p is None:
            continue    # no answer for this pair: the rules' decision stands
        replaced = decide(job, cand, p, pair)
        if replaced and not cand.get("retired_here"):
            retire.append(cand)
        elif not replaced and cand.get("retired_here"):
            restore.append(cand)
    done = service.apply_head(job.new_id, job.text, retire, restore)
    stats["retired"] += done["retired"]
    stats["restored"] += done["restored"]


# ── Running in the background ────────────────────────────────────────────────
_jobs: "queue.Queue[tuple[float, Job]]" = queue.Queue()  # (queued at, job)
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
        _thread = threading.Thread(target=_work, name="memory-head", daemon=True)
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
                log.warning("memory head: a job failed", exc_info=True)
            finally:
                _jobs.task_done()
    finally:
        db.close_connection()


def drain() -> None:
    """Block until every queued save has been judged."""
    _jobs.join()
    thread = _thread
    if thread is not None:
        thread.join()
