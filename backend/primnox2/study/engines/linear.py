"""Stacks and queues. One engine, two kinds, because they share a shape (a row
of items) and differ only in which end is taken from."""
from __future__ import annotations

from .base import Engine, EngineError, Step

_OPS_FOR = {"stack": ("push", "pop"), "queue": ("enqueue", "dequeue")}


class LinearEngine(Engine):
    name = "linear"
    ops = frozenset({"push", "pop", "enqueue", "dequeue"})

    def initial(self, kind: str = "stack", items: list | None = None) -> dict | EngineError:
        if not isinstance(kind, str) or kind not in _OPS_FOR:
            return EngineError(f"Unknown kind {kind!r}; use stack or queue.")
        if items is not None and not isinstance(items, list):
            return EngineError(f"items must be a list; got {items!r}.")
        return {"kind": kind, "items": list(items or [])}

    @staticmethod
    def _wrong_kind(state: dict, op: str) -> EngineError | None:
        allowed = _OPS_FOR[state["kind"]]
        if op not in allowed:
            return EngineError(f"A {state['kind']} uses {allowed[0]} and {allowed[1]}, not {op}.",
                               op)
        return None

    def op_push(self, state: dict, value) -> list[Step] | EngineError:
        return self._wrong_kind(state, "push") or self._add(state, value, "push", "on top")

    def op_enqueue(self, state: dict, value) -> list[Step] | EngineError:
        return self._wrong_kind(state, "enqueue") or self._add(state, value, "enqueue", "at the back")

    def op_pop(self, state: dict) -> list[Step] | EngineError:
        return self._wrong_kind(state, "pop") or self._take(state, -1, "pop", "top")

    def op_dequeue(self, state: dict) -> list[Step] | EngineError:
        return self._wrong_kind(state, "dequeue") or self._take(state, 0, "dequeue", "front")

    @staticmethod
    def _add(state: dict, value, kind: str, where: str) -> list[Step]:
        items = list(state["items"]) + [value]
        return [Step({"kind": state["kind"], "items": items}, kind,
                     f"{value} goes {where}.", (f"i{len(items) - 1}",), {"value": value})]

    @staticmethod
    def _take(state: dict, index: int, kind: str, end: str) -> list[Step] | EngineError:
        items = list(state["items"])
        if not items:
            return EngineError(f"The {state['kind']} is empty, so there is nothing to {kind}.",
                               kind)
        value = items.pop(index)
        position = len(items) if index == -1 else 0
        return [Step({"kind": state["kind"], "items": items}, kind,
                     f"{value} comes off the {end}.", (f"i{position}",), {"value": value})]
