"""Generation: outline, skeleton, then narration beat by beat, each one checked.

The flow, and why each step is where it is:

1. Outline (one model call): title, concepts, engine and its operations. The
   operations are dry-run immediately; an illegal one goes back to the model
   once with the engine's own message, and if it is still illegal the lesson
   is built without an engine rather than failing.
2. Skeleton (code): steps, beats, computed captions, predictions. From here
   on there is always a valid, playable lesson.
3. Narration: the model may replace a beat's caption and add callouts and
   citations. Steps and predictions are never taken from the model. Each beat
   is validated with the whole plan; failures go back with the validator's
   exact messages, up to `repair_rounds`, after which the beat keeps its
   computed caption.

   How many beats one call writes is `Limits.narration_batch`. A local model
   writes one beat per call, so the first beat arrives in seconds and the
   learner can start. A cloud model, or any model where each call has a fixed
   cost, writes a run of beats in one call: the instructions and source pages
   are sent once instead of once per beat. The reply is still checked beat by
   beat, in order, and a beat that fails the checks is written again on its
   own, with the same repair rounds as before. A call that answers badly turns
   the rest of the lesson back to one beat per call. So a lesson costs at most
   one wasted call more than it did, and usually many fewer.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Callable

from ..models import oneshot
from . import engines, plan_schema, prompts, shapes, skeleton, validate
from .engines import EngineError
from .engines.diagram import grow_order
from .engines.maths import plain_caption, tidy


@dataclass
class Limits:
    max_words: int = 40
    repair_rounds: int = 1
    max_objects: int = 40
    max_beats: int = 14
    timeout_s: float = 180.0
    outline_tokens: int = 900
    # Source pages give the model more to plan from, and it plans more: on
    # Gemma 4 a hash-table outline with its textbook page ran 1,662 to over
    # 2,877 characters (that one cut off mid-JSON at 900 tokens), against
    # 849 to 1,016 without it.
    outline_tokens_with_sources: int = 1600
    beat_tokens: int = 500
    # Beats written per call: 1 is a call per beat, N a run of N, 0 chooses by
    # model (see `batch_size`). 1 here, not 0, so code that builds Limits itself
    # keeps asking for one beat at a time; the setting is what turns auto on.
    narration_batch: int = 1
    batch_token_cap: int = 4096

    @classmethod
    def from_tunables(cls) -> "Limits":
        from ..settings import tunables
        return cls(max_words=tunables.get("drawing.max_words_per_beat"),
                   repair_rounds=tunables.get("drawing.repair_rounds"),
                   max_objects=tunables.get("drawing.max_objects"),
                   max_beats=tunables.get("drawing.max_beats"),
                   timeout_s=tunables.get("drawing.call_timeout_s"),
                   narration_batch=tunables.get("drawing.narration_batch"))


@dataclass
class GenerationResult:
    outcome: str                       # ok | fallback | partial | failed
    plan: dict | None = None
    report: validate.Report | None = None
    repairs: int = 0
    fallback_beats: int = 0
    failures: list[str] = field(default_factory=list)
    reason: str | None = None
    model: str | None = None


def _page_resolver(sources: list[dict] | None):
    pages = {(s["asset_id"], int(s["page"])): s.get("text") or "" for s in sources or []}
    if not pages:
        return None
    return lambda asset_id, page: pages.get((asset_id, page))


def _check_engine(raw, max_objects: int, *, salvage: bool = False) -> tuple[dict | None, str | None]:
    """A cleaned engine spec, or why it can't run. Ops and item lists are cut
    to `max_objects` before the dry run, so a model that asks for 50 inserts
    gets a lesson of `max_objects` inserts rather than an error. `salvage` is
    the last chance, after a repair: maths keeps the working up to a move it
    can't make, which still teaches more than notes."""
    if raw is None:
        return None, None
    if not isinstance(raw, dict) or engines.get(str(raw.get("name"))) is None:
        return None, f"engine must be one of {', '.join(engines.NAMES)}, or null."
    params = raw.get("params") or {}
    if not isinstance(params, dict):
        return None, f"params must be an object, like {{\"array\": [...]}}; got {params!r}."
    params = dict(params)
    for key in ("keys", "array", "items", "nodes", "actors"):
        if isinstance(params.get(key), list):
            params[key] = params[key][:max_objects]
    ops = [o for o in (raw.get("ops") or []) if isinstance(o, dict) and o.get("op")][:max_objects]
    for o in ops:
        if not isinstance(o["op"], str) or not isinstance(o.get("args") or {}, dict):
            return None, f"each op is {{\"op\": name, \"args\": {{...}}}}; got {o!r}."
    clean = {"name": raw["name"], "params": params,
             "ops": [{"op": o["op"], "args": dict(o.get("args") or {})} for o in ops]}
    if clean["name"] == "diagram":
        if not any(o["op"] == "connect" for o in clean["ops"]):
            return None, ("a diagram needs arrows: after adding the parts, connect each one to what it "
                          "feeds, calls or turns into, with connect ops.")
        clean["ops"] = grow_order(clean["ops"])
    if clean["name"] == "maths":
        tidied = tidy(params, clean["ops"], keep_prefix=salvage)
        if isinstance(tidied, EngineError):
            return None, tidied.message
        clean["ops"] = tidied
    result = engines.run(clean["name"], [(o["op"], o["args"]) for o in clean["ops"]], **params)
    if isinstance(result, EngineError):
        return None, result.message
    if not result:
        return None, "the engine has no operations to run, so nothing would be drawn."
    return clean, None


def _merge(beat: dict, data: dict, can_draw: bool = True) -> dict:
    """The model's narration over the skeleton beat. Only narration fields are
    taken; steps and predict always stay the skeleton's, and on a diagram,
    sequence or maths lesson nothing is drawn beside the picture."""
    out = dict(beat)
    say = data.get("say")
    if isinstance(say, str) and say.strip():
        out["say"] = say.strip()
    keys = ("draw", "connect", "highlight", "sources", "defines") if can_draw else ("highlight", "sources", "defines")
    for key in keys:
        if isinstance(data.get(key), list):
            out[key] = data[key]
    return out


def _drawn_ids(plan: dict, report: validate.Report, index: int) -> list[str]:
    engine = plan["engine"]["name"] if plan.get("engine") else None
    state = None
    for k in range(index + 1):
        if k < len(report.beat_steps) and report.beat_steps[k]:
            state = report.beat_steps[k][-1].state
    if state is None and engine:
        state = engines.get(engine).initial(**plan["engine"]["params"])
    ids = set(shapes.engine_object_ids(engine, state)) if engine else set()
    # Earlier beats' notes were wiped when their beat ended; only what is
    # still on the board can be pointed at.
    for beat in plan["beats"][:index]:
        ids.update(d["id"] for d in beat.get("draw") or []
                   if isinstance(d, dict) and d.get("id") and d.get("shape") not in shapes.TRANSIENT)
    return sorted(ids)


ARROW_ONLY_GOAL = ("only the new arrow: say what this link means and why it happens, "
                   "without describing the parts again")


@dataclass
class _Narration:
    """What every beat of one narration pass shares."""
    level: str
    brief: str | None
    sources: list[dict] | None
    limits: Limits
    call: Callable
    call_kw: dict
    result: GenerationResult
    goals: list[str]
    name: str | None
    page_text: Callable | None

    @property
    def can_draw(self) -> bool:
        return self.name not in engines.NO_NOTES


def batch_size(limits: Limits, call: Callable, beats: int) -> int:
    """Beats written per call. `narration_batch` 0 chooses by model: the local
    one Primnox runs through Ollama writes a beat at a time so the lesson starts
    sooner; any other model writes the whole lesson at once."""
    size = limits.narration_batch
    if size == 0:
        local = call is oneshot.complete_json_any and oneshot.active_is_local()
        size = 1 if local else beats
    return max(1, min(size, beats))


def _beat_inputs(run: _Narration, plan: dict, report: validate.Report, i: int):
    beat_steps = report.beat_steps[i] if i < len(report.beat_steps) else []
    goal = run.goals[i] if i < len(run.goals) else ""
    # An asked-about arrow is a step of its own, and a model narrated it by
    # describing the part again: "Water comes up from the roots…", then
    # "Water flows from the roots…".
    if not goal and run.name == "diagram" and beat_steps and all(s.kind == "connect" for s in beat_steps):
        goal = ARROW_ONLY_GOAL
    return goal, [s.event for s in beat_steps], _drawn_ids(plan, report, i)


def _try_beat(run: _Narration, plan: dict, i: int, data: dict):
    """The plan with the model's narration in beat `i`, its report, and what is
    wrong with it (empty when the beat passes)."""
    if run.name == "maths" and isinstance(data.get("say"), str):
        data = {**data, "say": plain_caption(data["say"])}
    trial = copy.deepcopy(plan)
    trial["beats"][i] = _merge(plan["beats"][i], data, run.can_draw)
    trial_report = validate.validate(trial, page_text=run.page_text, max_words=run.limits.max_words)
    problems = [f.message for f in trial_report.findings
                if f.severity == "error" and f.beat in (i + 1, None)]
    return trial, trial_report, problems


def _narrate_beat(run: _Narration, plan: dict, report: validate.Report, i: int):
    """One beat in a call of its own, repaired up to `repair_rounds`. Returns
    (plan, report, accepted); a beat that is not accepted keeps its computed caption."""
    goal, steps_text, drawn = _beat_inputs(run, plan, report, i)
    msgs = prompts.narration_messages(
        title=plan["title"], level=run.level, brief=run.brief,
        goal=goal, steps=steps_text,
        drawn=drawn, sources=run.sources, max_words=run.limits.max_words,
        can_draw=run.can_draw, earlier=[b["say"] for b in plan["beats"][:i]],
        computed=run.name == "maths")
    for attempt in range(run.limits.repair_rounds + 1):
        res = run.call(msgs, prompts.NARRATION_SCHEMA, max_tokens=run.limits.beat_tokens, **run.call_kw)
        if not res.ok:
            run.result.failures.append(f"Beat {i + 1}: {res.error}")
            break
        trial, trial_report, problems = _try_beat(run, plan, i, res.data)
        if not problems:
            return trial, trial_report, True
        if attempt < run.limits.repair_rounds:
            run.result.repairs += 1
            msgs = msgs + [{"role": "assistant", "content": res.raw},
                           {"role": "user", "content": prompts.repair_message(problems)}]
        else:
            run.result.failures.extend(problems)
    return plan, report, False


def _narrate_run(run: _Narration, plan: dict, report: validate.Report, start: int, end: int,
                 on_beat: Callable | None, cancelled: Callable | None):
    """Beats `start`..`end` from one call. Each beat of the reply is then checked
    in order, exactly as a beat of its own call would be, and one that fails is
    written again on its own. Returns (plan, report, usable): not usable when the
    call gave nothing, so the caller stops batching."""
    inputs = [_beat_inputs(run, plan, report, i) for i in range(start, end)]
    msgs = prompts.batch_narration_messages(
        title=plan["title"], level=run.level, brief=run.brief,
        beats=[{"goal": g, "steps": s, "drawn": d} for g, s, d in inputs],
        sources=run.sources, max_words=run.limits.max_words, can_draw=run.can_draw,
        earlier=[b["say"] for b in plan["beats"][:start]], computed=run.name == "maths",
        first=start + 1)
    cap = min(run.limits.beat_tokens * (end - start), run.limits.batch_token_cap)
    res = run.call(msgs, prompts.BATCH_SCHEMA, max_tokens=cap, **run.call_kw)
    drafts = res.data.get("beats") if res.ok and isinstance(res.data.get("beats"), list) else []
    if not drafts:
        run.result.failures.append(
            f"Beats {start + 1} to {end}: {res.error or 'the reply had no beats'}, "
            "so they were written one by one.")
    for k, i in enumerate(range(start, end)):
        if cancelled and cancelled():
            run.result.outcome = "partial"
            return plan, report, False
        accepted = False
        draft = drafts[k] if k < len(drafts) else None
        if isinstance(draft, dict):
            trial, trial_report, problems = _try_beat(run, plan, i, draft)
            if not problems:
                plan, report, accepted = trial, trial_report, True
        if not accepted:
            plan, report, accepted = _narrate_beat(run, plan, report, i)
        if not accepted:
            run.result.fallback_beats += 1
        if on_beat:
            on_beat(i, plan)
    return plan, report, bool(drafts)


def _narrate(plan: dict, goals: list[str], *, level: str, brief: str | None,
             sources: list[dict] | None, limits: Limits, call: Callable, call_kw: dict,
             on_beat: Callable | None, cancelled: Callable | None,
             result: GenerationResult) -> dict:
    page_text = _page_resolver(sources)
    report = validate.validate(plan, page_text=page_text, max_words=limits.max_words)
    name = plan["engine"]["name"] if plan.get("engine") else None
    run = _Narration(level=level, brief=brief, sources=sources, limits=limits, call=call,
                     call_kw=call_kw, result=result, goals=goals, name=name, page_text=page_text)
    total = len(plan["beats"])
    size = batch_size(limits, call, total)
    i = 0
    while i < total:
        if cancelled and cancelled():
            result.outcome = "partial"
            break
        if size > 1 and total - i > 1:
            end = min(i + size, total)
            plan, report, usable = _narrate_run(run, plan, report, i, end, on_beat, cancelled)
            if result.outcome == "partial":
                break
            if not usable:
                size = 1       # this model can't answer in runs: one beat per call from here
            i = end
            continue
        plan, report, accepted = _narrate_beat(run, plan, report, i)
        if not accepted:
            result.fallback_beats += 1
        if on_beat:
            on_beat(i, plan)
        i += 1
    result.plan = plan
    result.report = validate.validate(plan, page_text=page_text, max_words=limits.max_words)
    if result.outcome != "partial":
        result.outcome = "fallback" if result.fallback_beats else "ok"
    return plan


def generate_plan(topic: str, *, level: str = "beginner", brief: str | None = None,
                  sources: list[dict] | None = None, limits: Limits | None = None,
                  call: Callable = oneshot.complete_json_any, on_plan: Callable | None = None,
                  on_beat: Callable | None = None, cancelled: Callable | None = None,
                  model: str | None = None, base_url: str | None = None) -> GenerationResult:
    limits = limits or Limits()
    call_kw = {"model": model, "base_url": base_url, "timeout_s": limits.timeout_s}
    result = GenerationResult(outcome="ok")

    msgs = prompts.outline_messages(topic, level=level, brief=brief, sources=sources,
                                    max_objects=limits.max_objects, max_beats=limits.max_beats)
    outline_tokens = limits.outline_tokens_with_sources if sources else limits.outline_tokens
    out = call(msgs, plan_schema.OUTLINE_SCHEMA, max_tokens=outline_tokens, **call_kw)
    result.model = getattr(out, "model", None)
    if not out.ok:
        result.outcome, result.reason = "failed", out.error
        return result
    outline = out.data
    engine, problem = _check_engine(outline.get("engine"), limits.max_objects)
    if problem:
        retry_msgs = msgs + [{"role": "assistant", "content": out.raw},
                             {"role": "user", "content": prompts.outline_repair_message(problem)}]
        again = call(retry_msgs, plan_schema.OUTLINE_SCHEMA, max_tokens=outline_tokens, **call_kw)
        if again.ok:
            outline = again.data
            engine, problem = _check_engine(outline.get("engine"), limits.max_objects, salvage=True)
        if problem:
            result.failures.append(f"Engine dropped: {problem}")
            engine = None

    title = str(outline.get("title") or topic).strip() or topic
    concepts = [str(c) for c in outline.get("concepts") or [] if str(c).strip()]
    goals = [str(g).strip() for g in outline.get("beat_goals") or [] if str(g).strip()]
    plan = skeleton.build(engine["name"] if engine else None, engine, beat_goals=goals or [title],
                          level=level, title=title, concepts=concepts,
                          max_beats=limits.max_beats, max_words=limits.max_words)
    if on_plan:
        on_plan(plan)
    _narrate(plan, goals if not engine else [], level=level, brief=brief, sources=sources,
             limits=limits, call=call, call_kw=call_kw, on_beat=on_beat, cancelled=cancelled,
             result=result)
    return result


def renarrate(plan: dict, *, level: str, brief: str | None = None, sources: list[dict] | None = None,
              limits: Limits | None = None, call: Callable = oneshot.complete_json_any,
              on_beat: Callable | None = None, model: str | None = None,
              base_url: str | None = None) -> GenerationResult:
    """New narration at a different depth. The engine, its steps and every
    prediction are untouched, so the drawing is exactly the same lesson."""
    limits = limits or Limits()
    plan = copy.deepcopy(plan)
    plan["level"] = level
    result = GenerationResult(outcome="ok")
    _narrate(plan, [], level=level, brief=brief, sources=sources, limits=limits, call=call,
             call_kw={"model": model, "base_url": base_url, "timeout_s": limits.timeout_s},
             on_beat=on_beat, cancelled=None, result=result)
    return result
