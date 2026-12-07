"""The lesson plan: what Gemma writes and the renderer plays.

The order of work is what makes the drawing trustworthy. The plan names an
engine and the operations to run (insert 30, insert 20, insert 10). Code runs
them and gets a numbered list of steps. Each beat then says which steps it
shows and what to say about them. The model narrates computed steps; it never
describes a state it made up.

`PLAN_SCHEMA`, `OUTLINE_SCHEMA` and `BEAT_SCHEMA` are handed to Ollama as the
`format` of a structured call, so they stay inside the JSON-schema subset it
accepts: plain objects, arrays, strings, integers, booleans, nullable fields
via a type list. No oneOf, no $ref.

`parse()` is the Python-side check. The schema constrains generation; it does
not prove the output is well formed, so nothing downstream trusts a plan that
has not been through `parse()`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import sketch as sketches

SCHEMA_VERSION = 1
LEVELS = ("beginner", "detailed")

_OP = {"type": "object", "properties": {
    "op": {"type": "string"}, "args": {"type": "object"}}, "required": ["op", "args"]}
_WORD = {"type": "object", "properties": {
    "text": {"type": "string"}, "x": {"type": "number"}, "y": {"type": "number"},
    "size": {"type": "string", "enum": list(sketches.WORD_SIZES)}}, "required": ["text", "x", "y"]}
# A `sketch` is drawn by the model itself: `strokes` are pen strokes as SVG path
# data (M L Q C Z only) in a 0..100 box, `words` are handwritten labels in the
# same box, `size` says how much room it needs, `hint` "bubble" makes it a
# speech bubble pointing at `near`. Every other shape ignores these four.
_DRAW = {"type": "object", "properties": {
    "id": {"type": "string"}, "shape": {"type": "string"}, "text": {"type": "string"},
    "near": {"type": ["string", "null"]},
    "strokes": {"type": "array", "items": {"type": "string"}},
    "words": {"type": "array", "items": _WORD},
    "size": {"type": "string", "enum": list(sketches.SIZES)},
    "hint": {"type": "string", "enum": [h for h in sketches.HINTS if h] + [""]}},
    "required": ["id", "shape", "text"]}
_CONNECT = {"type": "object", "properties": {
    "from": {"type": "string"}, "to": {"type": "string"}, "label": {"type": "string"}},
    "required": ["from", "to"]}
_SOURCE = {"type": "object", "properties": {
    "asset_id": {"type": "string"}, "page": {"type": "integer"}, "quote": {"type": "string"}},
    "required": ["asset_id", "page", "quote"]}
_CHOICE = {"type": "object", "properties": {
    "text": {"type": "string"}, "expect": {"type": ["object", "null"]}},
    "required": ["text", "expect"]}
_PREDICT = {"type": ["object", "null"], "properties": {
    "question": {"type": "string"}, "choices": {"type": "array", "items": _CHOICE},
    "answer": {"type": "integer"}}, "required": ["question", "choices", "answer"]}

BEAT_SCHEMA = {"type": "object", "properties": {
    "steps": {"type": ["array", "null"], "items": {"type": "integer"}},
    "say": {"type": "string"},
    "draw": {"type": "array", "items": _DRAW},
    "connect": {"type": "array", "items": _CONNECT},
    "highlight": {"type": "array", "items": {"type": "string"}},
    "sources": {"type": "array", "items": _SOURCE},
    "predict": _PREDICT,
    "defines": {"type": "array", "items": {"type": "string"}},
}, "required": ["steps", "say", "draw", "connect", "highlight", "sources", "predict", "defines"]}

_ENGINE = {"type": ["object", "null"], "properties": {
    "name": {"type": "string"}, "params": {"type": "object"},
    "ops": {"type": "array", "items": _OP}}, "required": ["name", "params", "ops"]}

PLAN_SCHEMA = {"type": "object", "properties": {
    "schema_version": {"type": "integer"},
    "title": {"type": "string"},
    "level": {"type": "string", "enum": list(LEVELS)},
    "concepts": {"type": "array", "items": {"type": "string"}},
    "engine": _ENGINE,
    "beats": {"type": "array", "items": BEAT_SCHEMA},
}, "required": ["schema_version", "title", "level", "concepts", "engine", "beats"]}

# The first of the two generation passes: what to teach and which engine
# operations to run, before any narration exists.
OUTLINE_SCHEMA = {"type": "object", "properties": {
    "title": {"type": "string"},
    "concepts": {"type": "array", "items": {"type": "string"}},
    "engine": _ENGINE,
    "beat_goals": {"type": "array", "items": {"type": "string"}},
}, "required": ["title", "concepts", "engine", "beat_goals"]}


@dataclass
class EngineSpec:
    name: str
    params: dict
    ops: list[tuple[str, dict]]


@dataclass
class DrawItem:
    id: str
    shape: str
    text: str = ""
    near: str | None = None
    # Only a sketch has one: its strokes and words, already through sketches.clean.
    sketch: sketches.Sketch | None = None


@dataclass
class Connect:
    src: str
    dst: str
    label: str = ""


@dataclass
class Source:
    asset_id: str
    page: int
    quote: str


@dataclass
class Choice:
    text: str
    expect: dict | None


@dataclass
class Predict:
    question: str
    choices: list[Choice]
    answer: int


@dataclass
class Beat:
    say: str
    steps: tuple[int, int] | None = None
    draw: list[DrawItem] = field(default_factory=list)
    connect: list[Connect] = field(default_factory=list)
    highlight: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    predict: Predict | None = None
    defines: list[str] = field(default_factory=list)


@dataclass
class Plan:
    title: str
    level: str
    concepts: list[str]
    engine: EngineSpec | None
    beats: list[Beat]
    schema_version: int = SCHEMA_VERSION


def _str(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _list(v) -> list:
    return v if isinstance(v, list) else []


def parse(data) -> tuple[Plan | None, list[str]]:
    """Plan, or the reasons it isn't one. Messages name the beat (1-based)
    and the field, because they go back to the model as repair instructions."""
    if not isinstance(data, dict):
        return None, ["The plan must be a JSON object."]
    errors: list[str] = []
    version = data.get("schema_version", SCHEMA_VERSION)
    if version != SCHEMA_VERSION:
        errors.append(f"schema_version is {version!r}; this app reads version {SCHEMA_VERSION}.")
    title = _str(data.get("title"))
    if not title:
        errors.append("The plan needs a title.")
    level = data.get("level", "beginner")
    if level not in LEVELS:
        errors.append(f"level must be one of {', '.join(LEVELS)}; got {level!r}.")

    engine = None
    raw_engine = data.get("engine")
    if raw_engine is not None:
        if not isinstance(raw_engine, dict) or not _str(raw_engine.get("name")):
            errors.append("engine must be null or an object with a name, params and ops.")
        else:
            ops = []
            for i, op in enumerate(_list(raw_engine.get("ops")), 1):
                if not isinstance(op, dict) or not _str(op.get("op")) \
                        or not isinstance(op.get("args", {}), dict):
                    errors.append(f"Engine op {i} needs an 'op' name and an 'args' object.")
                    continue
                ops.append((_str(op["op"]), dict(op.get("args") or {})))
            params = raw_engine.get("params") or {}
            engine = EngineSpec(_str(raw_engine["name"]),
                                params if isinstance(params, dict) else {}, ops)

    if "beats" not in data or not isinstance(data.get("beats"), list):
        errors.append("The plan needs a 'beats' list.")
        return None, errors
    if not data["beats"]:
        errors.append("The plan has no beats.")

    beats: list[Beat] = []
    for n, raw in enumerate(data["beats"], 1):
        if not isinstance(raw, dict):
            errors.append(f"Beat {n} must be an object.")
            continue
        say = _str(raw.get("say"))
        if not say:
            errors.append(f"Beat {n}: 'say' is empty. Every beat needs a caption.")
        steps = raw.get("steps")
        rng = None
        if steps is not None:
            if (not isinstance(steps, list) or len(steps) != 2
                    or not all(isinstance(s, int) and not isinstance(s, bool) for s in steps)
                    or steps[0] > steps[1]):
                errors.append(f"Beat {n}: 'steps' must be null or [first, last] step numbers "
                              f"with first ≤ last.")
            else:
                rng = (steps[0], steps[1])
        draw = []
        for d in _list(raw.get("draw")):
            if isinstance(d, dict) and _str(d.get("id")) and _str(d.get("shape")):
                shape = _str(d["shape"])
                drawing = (sketches.clean(d.get("strokes"), d.get("words"), d.get("size"), d.get("hint"))
                           if shape == "sketch" else None)
                text = sketches.clean_text(d.get("text"), sketches.MAX_ALT_CHARS * 4) if drawing else _str(d.get("text"))
                draw.append(DrawItem(_str(d["id"]), shape, text, _str(d.get("near")) or None, drawing))
            else:
                errors.append(f"Beat {n}: every drawn item needs an id and a shape.")
        connect = []
        for c in _list(raw.get("connect")):
            if isinstance(c, dict) and _str(c.get("from")) and _str(c.get("to")):
                connect.append(Connect(_str(c["from"]), _str(c["to"]), _str(c.get("label"))))
            else:
                errors.append(f"Beat {n}: every connection needs 'from' and 'to'.")
        sources = []
        for s in _list(raw.get("sources")):
            page = s.get("page") if isinstance(s, dict) else None
            if isinstance(s, dict) and _str(s.get("asset_id")) and isinstance(page, int) \
                    and not isinstance(page, bool):
                sources.append(Source(_str(s["asset_id"]), page, _str(s.get("quote"))))
            else:
                errors.append(f"Beat {n}: every source needs asset_id, a page number and a quote.")
        predict = None
        raw_p = raw.get("predict")
        if raw_p is not None:
            if not isinstance(raw_p, dict) or not _str(raw_p.get("question")) \
                    or not isinstance(raw_p.get("answer"), int):
                errors.append(f"Beat {n}: predict needs a question, choices and an answer index.")
            else:
                choices = [Choice(_str(c.get("text")),
                                  c.get("expect") if isinstance(c.get("expect"), dict) else None)
                           for c in _list(raw_p.get("choices")) if isinstance(c, dict)]
                predict = Predict(_str(raw_p["question"]), choices, raw_p["answer"])
        beats.append(Beat(
            say=say, steps=rng, draw=draw, connect=connect,
            highlight=[_str(h) for h in _list(raw.get("highlight")) if _str(h)],
            sources=sources, predict=predict,
            defines=[_str(d).lower() for d in _list(raw.get("defines")) if _str(d)]))

    concepts = [_str(c) for c in _list(data.get("concepts")) if _str(c)]
    if errors:
        return None, errors
    return Plan(title, level, concepts, engine, beats, version), []


def to_dict(plan: Plan) -> dict:
    """The inverse of `parse` for a valid plan: what is stored and streamed."""
    return {
        "schema_version": plan.schema_version, "title": plan.title, "level": plan.level,
        "concepts": list(plan.concepts),
        "engine": None if plan.engine is None else {
            "name": plan.engine.name, "params": dict(plan.engine.params),
            "ops": [{"op": op, "args": dict(args)} for op, args in plan.engine.ops]},
        "beats": [{
            "steps": list(b.steps) if b.steps else None, "say": b.say,
            "draw": [_draw_dict(d) for d in b.draw],
            "connect": [{"from": c.src, "to": c.dst, "label": c.label} for c in b.connect],
            "highlight": list(b.highlight),
            "sources": [{"asset_id": s.asset_id, "page": s.page, "quote": s.quote}
                        for s in b.sources],
            "predict": None if b.predict is None else {
                "question": b.predict.question, "answer": b.predict.answer,
                "choices": [{"text": c.text, "expect": c.expect} for c in b.predict.choices]},
            "defines": list(b.defines),
        } for b in plan.beats],
    }


def _draw_dict(d: DrawItem) -> dict:
    out = {"id": d.id, "shape": d.shape, "text": d.text, "near": d.near}
    if d.sketch is not None:
        out.update(strokes=list(d.sketch.strokes), size=d.sketch.size, hint=d.sketch.hint,
                   words=[{"text": w.text, "x": w.x, "y": w.y, "size": w.size} for w in d.sketch.words])
    return out
