"""The engine protocol every study engine follows.

An engine is pure: `apply(state, op, args)` returns the steps that op produces
and touches nothing else. States are plain JSON (dicts, lists, ints, strings)
because they travel to the renderer as event payloads and are stored inside a
lesson plan.

Errors are VALUES (`EngineError`), never exceptions to the caller. The
validator dry-runs a model's plan through these engines and turns an error's
message straight into a repair instruction for the model, so a message has to
say what is wrong and what would be legal: "30 has balance +2; rotate right,
not left", not a traceback.
"""
from __future__ import annotations

import inspect
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Step:
    """One thing that happens, and the state right after it.

    `kind` is the machine tag the renderer and validator key on ("insert",
    "unbalanced", "rotate_right", "compare", ...). `event` is the plain
    sentence a caption can fall back on. `changed` names the objects to
    highlight, in the renderer's ids: "n30" for tree node 30, "i3" for array
    index 3, "v:a" for graph node a.
    """
    state: dict
    kind: str
    event: str
    changed: tuple = ()
    data: dict = field(default_factory=dict)


@dataclass(frozen=True)
class EngineError:
    message: str
    op: str | None = None


class Engine:
    """Base class: op dispatch and argument checking, so each engine only
    writes `op_<name>` methods and an `initial()`."""

    name: str = ""
    ops: frozenset[str] = frozenset()

    def initial(self, **params) -> dict | EngineError:  # pragma: no cover - abstract
        raise NotImplementedError

    def apply(self, state: dict, op: str, args: dict | None = None) -> list[Step] | EngineError:
        if not isinstance(op, str) or op not in self.ops:
            return EngineError(
                f"The {self.name} engine has no operation {op!r}. "
                f"It can: {', '.join(sorted(self.ops))}.", op)
        method = getattr(self, f"op_{op}")
        args = dict(args or {})
        try:
            inspect.signature(method).bind(state, **args)
        except TypeError:
            wanted = [p for p in inspect.signature(method).parameters if p != "state"]
            return EngineError(
                f"{op} takes {', '.join(wanted) or 'no arguments'}; got "
                f"{', '.join(sorted(args)) or 'none'}.", op)
        return method(state, **args)


def whole_number(value, what: str = "Keys") -> EngineError | None:
    """`True` is an int in Python; a key of `True` is a bug, not a 1."""
    if isinstance(value, bool) or not isinstance(value, int):
        return EngineError(f"{what} must be whole numbers; got {value!r}.")
    return None
