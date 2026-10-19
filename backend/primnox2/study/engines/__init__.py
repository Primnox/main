"""The V1 engines and the registry the validator and service look them up in.

V1 is computer science only (user decision, 2026-10-19): trees, sorting,
searching, stacks and queues, graph traversal. Adding a subject means adding
an engine here, never teaching the model to draw that subject itself.
"""
from __future__ import annotations

from .avl import AvlEngine
from .base import Engine, EngineError, Step
from .graph import GraphEngine
from .linear import LinearEngine
from .search import SearchEngine
from .sorting import SortingEngine

__all__ = ["Engine", "EngineError", "Step", "NAMES", "get", "run"]

_ENGINES: dict[str, Engine] = {e.name: e for e in (
    AvlEngine(), SortingEngine(), SearchEngine(), LinearEngine(), GraphEngine())}
NAMES: tuple[str, ...] = tuple(_ENGINES)


def get(name: str) -> Engine | None:
    return _ENGINES.get(name)


def run(name: str, ops: list[tuple[str, dict]], **params) -> list[Step] | EngineError:
    """Start from `initial(**params)` and apply `ops` in order, returning every
    step, or the first error. This is the validator's dry run: a plan whose
    ops come back as an error never reaches the renderer."""
    engine = get(name)
    if engine is None:
        return EngineError(f"There is no {name!r} engine. Available: {', '.join(NAMES)}.")
    state = engine.initial(**params)
    if isinstance(state, EngineError):
        return state
    steps: list[Step] = []
    for op, args in ops:
        result = engine.apply(state, op, args)
        if isinstance(result, EngineError):
            return result
        steps.extend(result)
        state = result[-1].state
    return steps
