"""`build_plan`: the one entry point the lesson canvas calls.

It runs generation, lays out and times each beat as it is ready, streams it
out through `emit`, and records how the run went in `study_plan_runs`. The
lesson canvas (a later spec) owns where events go and where the plan is
stored; here `emit` is just a callable, so the suite and tests can collect
events without a socket.

Events:
  lesson.plan_ready  the skeleton exists: title, level, engine, beat count, and
                     every beat as computed, so a run that is cut short can go on
  lesson.beat        one beat: its plan entry, frames, duration, step offsets,
                     and why it still has the computed caption, if it does
  lesson.fallback    no plan could be made at all, with the reason
"""
from __future__ import annotations

import json
import logging
import time
from typing import Callable

from ..ids import new_id
from ..models import oneshot
from ..storage import db
from . import generate, layout, timing, validate
from .plan_schema import SCHEMA_VERSION

log = logging.getLogger(__name__)


def now_ms() -> int:
    return int(time.time() * 1000)


def _frames_and_times(plan: dict, sources: list[dict] | None, limits: generate.Limits,
                      max_array_shown: int, wpm: int):
    report = validate.validate(plan, page_text=generate._page_resolver(sources),
                               max_words=limits.max_words)
    frames = layout.lay_out(report, max_array_shown=max_array_shown)
    durations = timing.beat_durations([b["say"] for b in plan["beats"]], wpm=wpm)
    return frames, durations


def beat_payload(index: int, plan: dict, frames: list, durations: list) -> dict:
    """One beat as the renderer plays it. `lesson.beat` events and a saved
    lesson carry exactly this shape, so the two can never drift apart."""
    beat_frames = frames[index] if index < len(frames) else []
    return {"index": index, "beat": plan["beats"][index],
            "frames": [f.to_dict() for f in beat_frames],
            "duration_s": durations[index],
            "step_offsets": timing.step_offsets(durations[index], len(beat_frames))}


def assemble(plan: dict, sources: list[dict] | None = None) -> dict:
    """A whole validated plan as the renderer plays it."""
    from ..settings import tunables
    frames, durations = _frames_and_times(
        plan, sources, generate.Limits.from_tunables(),
        int(tunables.get("drawing.max_array_shown")), int(tunables.get("drawing.words_per_minute")))
    return {"title": plan["title"], "level": plan["level"], "engine": plan.get("engine"),
            "concepts": plan.get("concepts") or [],
            "beats": [beat_payload(i, plan, frames, durations) for i in range(len(plan["beats"]))]}


def build_plan(topic: str, *, level: str = "beginner", sources: list[dict] | None = None,
               brief: str | None = None, lesson_id: str | None = None,
               emit: Callable[[str, dict], None] | None = None,
               cancelled: Callable[[], bool] | None = None, call: Callable | None = None,
               model: str | None = None, base_url: str | None = None) -> dict:
    return _run(lambda **kw: generate.generate_plan(topic, level=level, brief=brief, sources=sources, **kw),
                topic, sources=sources, lesson_id=lesson_id, emit=emit,
                cancelled=cancelled, call=call, model=model, base_url=base_url)


def continue_plan(topic: str, plan: dict, only: set[int], *, level: str, sources: list[dict] | None = None,
                  brief: str | None = None, lesson_id: str | None = None,
                  emit: Callable[[str, dict], None] | None = None,
                  cancelled: Callable[[], bool] | None = None, call: Callable | None = None) -> dict:
    """The beats in `only` of a lesson that has the rest: streamed, laid out
    and recorded as a first run is."""
    def carry_on(on_plan, **kw):
        return generate.continue_plan(plan, only, level=level, brief=brief, sources=sources, **kw)
    return _run(carry_on, topic, sources=sources, lesson_id=lesson_id, emit=emit, cancelled=cancelled, call=call)


def _run(work: Callable[..., generate.GenerationResult], topic: str, *, sources: list[dict] | None,
         lesson_id: str | None, emit: Callable | None, cancelled: Callable | None, call: Callable | None,
         model: str | None = None, base_url: str | None = None) -> dict:
    from ..settings import tunables
    started = time.monotonic()
    limits = generate.Limits.from_tunables()
    max_array_shown = int(tunables.get("drawing.max_array_shown"))
    wpm = int(tunables.get("drawing.words_per_minute"))
    emit = emit or (lambda kind, payload: None)
    run_id = new_id("spr")
    base = {"run_id": run_id, "lesson_id": lesson_id}

    def on_plan(plan: dict) -> None:
        emit("lesson.plan_ready", {**base, "title": plan["title"], "level": plan["level"],
                                   "concepts": plan["concepts"], "engine": plan["engine"],
                                   "beats": len(plan["beats"]), "computed": plan["beats"]})

    def on_beat(index: int, plan: dict, left: str | None) -> None:
        frames, durations = _frames_and_times(plan, sources, limits, max_array_shown, wpm)
        emit("lesson.beat", {**base, **beat_payload(index, plan, frames, durations), "left": left})

    result = work(limits=limits, call=call or oneshot.complete_json_any, on_plan=on_plan, on_beat=on_beat,
                  cancelled=cancelled, model=model, base_url=base_url)

    frames: list = []
    durations: list = []
    if result.plan is not None:
        f, durations = _frames_and_times(result.plan, sources, limits, max_array_shown, wpm)
        frames = [[x.to_dict() for x in beat] for beat in f]
    else:
        emit("lesson.fallback", {**base, "reason": result.reason})

    # The stats row is diagnostics; failing to write it must not throw away
    # a lesson that was already generated.
    try:
        _record(run_id, lesson_id, topic, result, int((time.monotonic() - started) * 1000))
    except Exception:
        log.exception("couldn't record study plan run %s", run_id)
    return {**base, "outcome": result.outcome, "plan": result.plan, "frames": frames,
            "durations": durations, "reason": result.reason, "repairs": result.repairs,
            "fallback_beats": result.fallback_beats, "unanswered": result.unanswered,
            "stopped_by": result.stopped_by, "failures": result.failures, "left": result.left}


def _record(run_id: str, lesson_id: str | None, topic: str,
            result: generate.GenerationResult, duration_ms: int) -> None:
    plan = result.plan or {}
    ts = now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO study_plan_runs (id, lesson_id, topic, schema_version, model, engine,"
            " beats, repair_rounds, fallback_beats, outcome, failures, duration_ms,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, lesson_id, topic[:500], SCHEMA_VERSION, result.model,
             (plan.get("engine") or {}).get("name"), len(plan.get("beats") or []),
             result.repairs, result.fallback_beats, result.outcome,
             json.dumps(result.failures[:50]), duration_ms, ts, ts))
