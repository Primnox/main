"""The memory head: a small trained model that decides which older memories a new
one makes out of date.

The word and meaning rules (`cognition/conflict.py`) retire a memory only on
evidence they can name, and on the blind set they notice 55% of real changes
(65% with the verifier's check). A 421M-parameter decision model (Laya,
fine-tuned on generated people; github.com/Primnox/Memory-system, `system_one/`)
noticed 85% with 2 wrong retirements in 112 and raised answer accuracy from 59%
to 67%. When it is installed it has the last word on what a new memory replaced:

  - a save is stored and judged by the rules at once, exactly as without it;
  - a background thread then reads the new memory against the most similar
    standing memories and those that share a named person or thing with it
    (what catches "we broke up" ending "weekend trips with Tom"), asking of each
    pair the one question the head was trained on;
  - a pair it scores at or above `memory.head_threshold` is retired, dated by the
    new memory; a retirement the rules made for this save that it scores below
    the threshold is undone;
  - where it is unsure, the verifier's model is asked, and overrides it only when
    that model is itself at least `memory.llm_verify_confidence` sure (on the
    development pairs a supervisor allowed to override at will made things worse);
  - it never retires a safety fact (an allergy, a medication) on its own word: the
    verifier's model has to be sure too, or the fact stands.

The model is not shipped with the app (about 800 MB). With no model in
`PRIMNOX2_MEMORY_HEAD_MODEL` (default `<data>/models/memory-head`), `laya` not
installed, the encoder down, or the model failing, it does nothing and the rules' result stands;
saves then go to the verifier as before. Imports and edits are judged by the rules
alone. Like the verifier, the queue lives in memory and a restart drops it.
"""
from __future__ import annotations

import importlib.util
import logging
import os
import queue
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from . import verifier

log = logging.getLogger(__name__)

# The question and options exactly as the head was trained on them
# (Memory-system `system_one/screen.py`). Other wording is a different question.
RELATION = {
    "replaces": "the earlier statement is no longer true now; the later one changed or ended it",
    "adds": "both stay true: a second or additional value of the same kind (another pet, another language)",
    "detail": "both stay true: the later one adds detail to the same fact",
    "other": "about a different person, thing or topic",
    "event": "a one-off event or plan that does not change the earlier fact",
}
QUESTIONS = {"relation": {"type": "choice",
                          "instructions": "How does the later message relate to the earlier statement?",
                          "criteria": RELATION}}

# How the training data linked statements about the same person or thing
# (Memory-system `system_one/build_train.py`): capitalised words used as names
# somewhere other than the start of a sentence, and "my <relative or thing>".
_KIN = re.compile(r"\bmy (wife|husband|partner|boyfriend|girlfriend|fianc[eé]e?|son|daughter|kids?|mum|mom|"
                  r"mother|dad|father|brother|sister|grandma|grandmother|grandpa|grandfather|aunt|uncle|"
                  r"cousin|niece|nephew|dog|cat|puppy|kitten|boss|manager|landlord|flatmate|roommate|"
                  r"car|bike|flat|apartment|house|phone|laptop|gym|doctor|therapist)\b", re.I)
_WORD = re.compile(r"[A-Z][a-zA-Z'\-]+")
_SELF = frozenset({"I", "I'm", "I've", "I'd", "I'll"})

# P(replaces) for each state, in order.
Scorer = Callable[[list[str]], list[float]]


@dataclass
class Job:
    new_id: str
    text: str


# What this process has done, for the benchmark and for tests; never persisted.
stats = {"jobs": 0, "scored": 0, "escalated": 0, "retired": 0, "restored": 0, "failed": 0}


def reset_stats() -> None:
    for key in stats:
        stats[key] = 0


def _tunable(key: str):
    from ..settings import tunables
    return tunables.get(key)


def enabled() -> bool:
    return bool(_tunable("memory.head"))


def model_path() -> Path:
    configured = os.getenv("PRIMNOX2_MEMORY_HEAD_MODEL")
    if configured:
        return Path(configured)
    home = Path(os.getenv("PRIMNOX2_HOME", Path.home() / "Documents" / "Primnox2"))
    return home / "models" / "memory-head"


# ── The model ────────────────────────────────────────────────────────────────
_scorer: Scorer | None = None
_state = {"warned": False, "failed": False, "device": None}
_load_lock = threading.Lock()

# Any DirectX 12 GPU on Windows (AMD, Intel, NVIDIA), then NVIDIA's own runtime.
# On an RX 9060 XT this is 50 ms a comparison against 0.6 s on the CPU, with the
# same probabilities to four decimals.
_GPU_PROVIDERS = ("DmlExecutionProvider", "CUDAExecutionProvider")


def device() -> str | None:
    """Where the loaded model runs: an ONNX Runtime provider name, "cpu", or None."""
    return _state["device"]


def available() -> bool:
    """Whether a save should go to the head rather than the verifier: switched
    on, and a model that is loaded or can be (checked without loading it)."""
    if not enabled() or _state["failed"]:
        return False
    if _scorer is not None:
        return True
    return (model_path() / "model.safetensors").is_file() and importlib.util.find_spec("laya") is not None


def _warn(why: str) -> None:
    if not _state["warned"]:
        _state["warned"] = True
        log.warning("memory head: %s; updates are judged by the rules alone", why)


def _gpu_agent():
    """The model's ONNX export (an `*.onnx` file beside the checkpoint) on a GPU
    provider, with the provider's name; None when there is no export or no GPU
    provider in this ONNX Runtime. Raises when a GPU is there but will not start."""
    exports = sorted(model_path().glob("*.dml.onnx")) or sorted(model_path().glob("*.onnx"))
    if not exports or importlib.util.find_spec("onnxruntime") is None:
        return None
    import onnxruntime as ort
    provider = next((p for p in _GPU_PROVIDERS if p in ort.get_available_providers()), None)
    if provider is None:
        return None
    from laya.onnx_agent import ONNXAgent
    agent = ONNXAgent(str(model_path()), onnx_path=str(exports[0]))
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if provider == "DmlExecutionProvider":
        # DirectML runs with both of these off. Its Reshape also refuses
        # allowzero=1, which the torch exporter writes; the `.dml.onnx` export is
        # patched (Memory-system system_one/onnx_dml.py).
        options.enable_mem_pattern = False
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    agent.session = ort.InferenceSession(str(exports[0]), sess_options=options,
                                         providers=[provider, "CPUExecutionProvider"])
    if agent.session.get_providers()[0] != provider:
        raise RuntimeError(f"{provider} did not start")
    return agent, provider


def _cpu_agent():
    from laya.agent import Agent
    return Agent(str(model_path()), device="cpu")


def _load() -> Scorer | None:
    global _scorer
    with _load_lock:
        if _scorer is not None or _state["failed"]:
            return _scorer
        agent = None
        try:
            found = _gpu_agent()
            if found is not None:
                agent, _state["device"] = found
        except Exception as e:
            log.warning("memory head: the GPU export could not be started (%s); using the CPU", e)
        if agent is None:
            try:
                agent, _state["device"] = _cpu_agent(), "cpu"
            except Exception as e:
                _state["failed"] = True
                _warn(f"the model at {model_path()} could not be loaded ({e})")
                return None
        log.info("memory head: running on %s", _state["device"])

        def score(states: list[str]) -> list[float]:
            results = agent.predict_batch(states, QUESTIONS)
            return [float(r["answers"]["relation"]["probabilities"]["replaces"]) for r in results]

        _scorer = score
        return _scorer


def prepare() -> bool:
    """Load the model now, for benchmarks that want the cold start paid first."""
    return enabled() and _load() is not None


# ── What to ask about ────────────────────────────────────────────────────────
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
    """The standing memories to put to the head, most similar first, then those
    sharing a name; the rules' own retirements for this save are always among
    them, so the head can undo them. None without an encoder."""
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
def _supervisor(job: Job, cand: dict, applied_if: Callable[[verifier.Verdict], bool]):
    """The verifier model's verdict on one pair, recorded as training data."""
    stats["escalated"] += 1
    verdict = verifier.ask(job.text, cand["text"])
    if verdict is not None:
        verifier._record(verifier.Job(job.new_id, job.text),
                         {"id": cand["id"], "text": cand["text"], "sim": None},
                         verdict, applied_if(verdict))
    return verdict


def decide(job: Job, cand: dict, p: float) -> bool:
    """Whether `cand` is replaced by the new memory."""
    from . import service
    threshold = _tunable("memory.head_threshold")
    sure = _tunable("memory.llm_verify_confidence")
    replaced = p >= threshold
    verdict = None
    if _tunable("memory.head_supervise") and abs(p - threshold) < _tunable("memory.head_unsure"):
        verdict = _supervisor(job, cand, lambda v: v.confidence >= sure and v.relation == "replaces")
        if verdict is not None and verdict.confidence >= sure:
            replaced = verdict.relation == "replaces"
    if replaced and not cand.get("retired_here") and service._is_safety_fact(cand["text"]):
        if verdict is None:
            verdict = _supervisor(job, cand, lambda v: v.confidence >= sure and v.relation == "replaces")
        replaced = verdict is not None and verdict.relation == "replaces" and verdict.confidence >= sure
    return replaced


def _process(job: Job) -> None:
    from . import service
    if not enabled():
        return
    scorer = _scorer or _load()
    if scorer is None:
        return
    view = service.head_view(job.new_id, job.text)
    if view is None:
        return
    chosen = candidates(view)
    if not chosen:
        return
    stats["jobs"] += 1
    try:
        probs = scorer([state(c, view["new"]) for c in chosen])
    except Exception as e:
        stats["failed"] += 1
        _warn(f"the model failed ({e})")
        return
    stats["scored"] += len(chosen)
    retire, restore = [], []
    for cand, p in zip(chosen, probs):
        replaced = decide(job, cand, p)
        if replaced and not cand.get("retired_here"):
            retire.append(cand)
        elif not replaced and cand.get("retired_here"):
            restore.append(cand)
    done = service.apply_head(job.new_id, job.text, retire, restore)
    stats["retired"] += done["retired"]
    stats["restored"] += done["restored"]


# ── Running in the background ────────────────────────────────────────────────
_jobs: queue.Queue[Job] = queue.Queue()
_lock = threading.Lock()
_thread: threading.Thread | None = None
_running = False


def submit(job: Job | None) -> None:
    if job is None:
        return
    _jobs.put(job)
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
                    job = _jobs.get_nowait()
                except queue.Empty:
                    _running = False
                    return
            try:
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
