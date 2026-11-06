"""The engines and the registry the validator and service look them up in.

The algorithm engines (trees, sorting, searching, stacks and queues, graph
traversal) compute every state, so their drawings are right by construction.
The general ones, diagram (parts and arrows) and sequence (who sends what to
whom), take their content from the model and make the structure and its
order exact. The maths engine works a formula line by line and sketches a
function, with sympy making every move. Adding a subject means adding an
engine here, never teaching the model to draw that subject itself.
"""
from __future__ import annotations

import inspect

from .avl import AvlEngine
from .base import Engine, EngineError, Step
from .diagram import DiagramEngine
from .graph import GraphEngine
from .linear import LinearEngine
from .maths import MathsEngine
from .search import SearchEngine
from .sequence import SequenceEngine
from .sorting import SortingEngine

__all__ = ["Engine", "EngineError", "Step", "NAMES", "get", "run", "start"]

_ENGINES: dict[str, Engine] = {e.name: e for e in (
    AvlEngine(), SortingEngine(), SearchEngine(), LinearEngine(), GraphEngine(),
    DiagramEngine(), SequenceEngine(), MathsEngine())}
NAMES: tuple[str, ...] = tuple(_ENGINES)
# Engines that lay out what the model said rather than compute it.
GENERAL: frozenset[str] = frozenset({"diagram", "sequence"})
# Engines whose drawing is the whole picture, so narration adds no notes
# beside it: the general ones, and maths, where a note would be maths the
# model wrote itself next to working that was computed.
NO_NOTES: frozenset[str] = GENERAL | {"maths"}


def get(name: str) -> Engine | None:
    return _ENGINES.get(name)


# What a malformed value from the model raises inside an engine. They are
# turned into EngineError at this boundary, so the validator and the repair
# prompt see a message instead of the request dying.
_BAD_INPUT = (TypeError, ValueError, IndexError, KeyError, AttributeError)


def start(name: str, params) -> dict | EngineError:
    """`initial(**params)` for model-written params: unknown names are listed,
    and a value of the wrong type is an error, not an exception."""
    engine = get(name)
    if engine is None:
        return EngineError(f"There is no {name!r} engine. Available: {', '.join(NAMES)}.")
    if not isinstance(params, dict):
        return EngineError(f"params must be an object, like {{\"array\": [...]}}; got {params!r}.")
    accepted = [p for p in inspect.signature(engine.initial).parameters]
    unknown = sorted(str(k) for k in params if k not in accepted)
    if unknown:
        return EngineError(f"The {name} engine has no param {', '.join(unknown)}. "
                           f"It takes: {', '.join(accepted) or 'none'}.")
    try:
        return engine.initial(**params)
    except _BAD_INPUT as exc:
        return EngineError(f"The {name} engine can't start from those params ({exc}).")


def run(name: str, ops: list[tuple[str, dict]], **params) -> list[Step] | EngineError:
    """Start from `initial(**params)` and apply `ops` in order, returning every
    step, or the first error. This is the validator's dry run: a plan whose
    ops come back as an error never reaches the renderer."""
    engine = get(name)
    state = start(name, params)
    if isinstance(state, EngineError):
        return state
    steps: list[Step] = []
    for op, args in ops:
        if not isinstance(op, str):
            return EngineError(f"An op must be a name like \"insert\"; got {op!r}.")
        if args is not None and not isinstance(args, dict):
            return EngineError(f"{op}'s args must be an object, like {{\"key\": 5}}; got {args!r}.", op)
        try:
            result = engine.apply(state, op, args)
        except _BAD_INPUT as exc:
            return EngineError(f"{op} couldn't run with {args!r} ({exc}).", op)
        if isinstance(result, EngineError):
            return result
        steps.extend(result)
        state = result[-1].state
    return steps
