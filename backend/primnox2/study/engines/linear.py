"""Stacks and queues. One engine, because they share a shape (a row of items)
and differ only in which end is taken from.

kind "both" draws a stack and a queue side by side. "queue vs stack" was
asked live three times and could only ever draw one of them; with both, the
same values go into each (add), and one removal (remove) shows the stack
giving back the newest while the queue gives back the oldest.
"""
from __future__ import annotations

from .base import Engine, EngineError, Step

_OPS_FOR = {"stack": ("push", "pop"), "queue": ("enqueue", "dequeue")}
_BOTH_OPS = ("add", "remove", "push", "pop", "enqueue", "dequeue")
KINDS = ("stack", "queue", "both")


class LinearEngine(Engine):
    name = "linear"
    ops = frozenset(_BOTH_OPS)

    def initial(self, kind: str = "stack", items: list | None = None) -> dict | EngineError:
        if not isinstance(kind, str) or kind not in KINDS:
            return EngineError(f"Unknown kind {kind!r}; use stack, queue or both.")
        if items is not None and not isinstance(items, list):
            return EngineError(f"items must be a list; got {items!r}.")
        if kind == "both":
            return {"kind": "both", "stack": list(items or []), "queue": list(items or [])}
        return {"kind": kind, "items": list(items or [])}

    @staticmethod
    def _wrong_kind(state: dict, op: str) -> EngineError | None:
        if state["kind"] == "both":
            return None if op in _BOTH_OPS else EngineError(f"{op} isn't an operation here.", op)
        allowed = _OPS_FOR[state["kind"]]
        if op not in allowed:
            return EngineError(f"A {state['kind']} uses {allowed[0]} and {allowed[1]}, not {op}.",
                               op)
        return None

    # ── one structure, or one side of the pair ──────────────────────────────
    def op_push(self, state: dict, value) -> list[Step] | EngineError:
        return self._wrong_kind(state, "push") or self._add(state, value, "push", "stack", "on top")

    def op_enqueue(self, state: dict, value) -> list[Step] | EngineError:
        return (self._wrong_kind(state, "enqueue")
                or self._add(state, value, "enqueue", "queue", "at the back"))

    def op_pop(self, state: dict) -> list[Step] | EngineError:
        return self._wrong_kind(state, "pop") or self._take(state, "pop", "stack", "top")

    def op_dequeue(self, state: dict) -> list[Step] | EngineError:
        return self._wrong_kind(state, "dequeue") or self._take(state, "dequeue", "queue", "front")

    # ── the pair ────────────────────────────────────────────────────────────
    def op_add(self, state: dict, value) -> list[Step] | EngineError:
        if state["kind"] != "both":
            return self._wrong_kind(state, "add")
        stack, queue = state["stack"] + [value], state["queue"] + [value]
        return [Step({"kind": "both", "stack": stack, "queue": queue}, "add",
                     f"{value} goes on top of the stack and at the back of the queue.",
                     (f"st:{len(stack) - 1}", f"qu:{len(queue) - 1}"), {"value": value})]

    def op_remove(self, state: dict) -> list[Step] | EngineError:
        if state["kind"] != "both":
            return self._wrong_kind(state, "remove")
        stack, queue = list(state["stack"]), list(state["queue"])
        if not stack or not queue:
            return EngineError("The stack and the queue are empty, so there is nothing to remove.",
                               "remove")
        top, front = stack.pop(), queue.pop(0)
        return [Step({"kind": "both", "stack": stack, "queue": queue}, "remove",
                     f"The stack gives back {top}, the newest; the queue gives back {front}, "
                     f"the oldest.", (), {"stack_value": top, "queue_value": front})]

    # ── shared ──────────────────────────────────────────────────────────────
    @staticmethod
    def _add(state: dict, value, kind: str, side: str, where: str) -> list[Step]:
        if state["kind"] == "both":
            new = {**state, side: state[side] + [value]}
            prefix = "st" if side == "stack" else "qu"
            return [Step(new, kind, f"{value} goes {where} of the {side}.",
                         (f"{prefix}:{len(new[side]) - 1}",), {"value": value})]
        items = list(state["items"]) + [value]
        return [Step({"kind": state["kind"], "items": items}, kind,
                     f"{value} goes {where}.", (f"i{len(items) - 1}",), {"value": value})]

    @staticmethod
    def _take(state: dict, kind: str, side: str, end: str) -> list[Step] | EngineError:
        both = state["kind"] == "both"
        items = list(state[side] if both else state["items"])
        if not items:
            return EngineError(f"The {side} is empty, so there is nothing to {kind}.", kind)
        index = -1 if side == "stack" else 0
        value = items.pop(index)
        if both:
            return [Step({**state, side: items}, kind, f"{value} comes off the {end} of the {side}.",
                         (), {"value": value})]
        position = len(items) if index == -1 else 0
        return [Step({"kind": state["kind"], "items": items}, kind,
                     f"{value} comes off the {end}.", (f"i{position}",), {"value": value})]
