"""The shape library: everything a lesson can draw.

Two kinds. ENGINE shapes (tree nodes, array cells, graph nodes, ...) are never
placed by the model: the renderer draws them from the engine's state, so their
ids follow a fixed convention ("n30", "i3", "v:a") that plans refer to.
LIBRARY shapes (boxes, labels, callouts, code, source cards) are what a plan
adds around them, each with an id the plan chooses.

Versioned so a stored plan can say which library it was written against.
Adding a shape here needs no change to the model or its prompts; the prompt
lists `LIBRARY` names at call time.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

LIBRARY_VERSION = 1


@dataclass(frozen=True)
class Shape:
    name: str
    kind: str              # "engine" | "library"
    size: tuple[int, int]  # default width, height in canvas units
    anchors: tuple[str, ...] = ("top", "right", "bottom", "left")
    needs_text: bool = False
    max_chars: int = 0


_SHAPES = [
    # Engine shapes: drawn from engine state, never placed by a plan.
    Shape("tree_node", "engine", (52, 52), ("top", "bottom")),
    Shape("edge", "engine", (0, 0), ()),
    Shape("array_cell", "engine", (48, 48), ("top", "bottom")),
    Shape("pointer", "engine", (24, 18), ("top",)),
    Shape("stack_frame", "engine", (120, 36)),
    Shape("queue_slot", "engine", (48, 48)),
    Shape("graph_node", "engine", (48, 48)),
    Shape("part", "engine", (120, 44)),
    Shape("actor", "engine", (110, 34), ("bottom",)),
    Shape("lifeline", "engine", (0, 0), ()),
    # The invisible end of a message arrow on a lifeline.
    Shape("anchor", "engine", (0, 0), ()),
    # Maths: a typeset line of working, the move that made it, and a plot's
    # axes, grid, curve, labels and marked points.
    Shape("formula", "engine", (160, 34), ("left", "right")),
    Shape("move", "engine", (120, 34), ()),
    Shape("axis", "engine", (0, 0), ()),
    Shape("grid", "engine", (0, 0), ()),
    Shape("curve", "engine", (0, 0), ()),
    Shape("tick", "engine", (28, 14), ()),
    Shape("point", "engine", (10, 10), ()),
    # Library shapes: placed by a plan, around the engine object.
    Shape("box", "library", (140, 56), needs_text=True, max_chars=60),
    Shape("label", "library", (120, 24), needs_text=True, max_chars=60),
    Shape("callout", "library", (200, 64), needs_text=True, max_chars=120),
    Shape("code_block", "library", (280, 120), needs_text=True, max_chars=800),
    Shape("source_card", "library", (240, 120), needs_text=True, max_chars=400),
    # Drawn by the model itself, stroke by stroke (study/sketch.py). `text` is
    # the description a screen reader gets; the picture is strokes and words.
    # Its real size comes from its size hint (sketch.SIDE).
    Shape("sketch", "library", (160, 160), needs_text=False, max_chars=120),
]
SHAPES: dict[str, Shape] = {s.name: s for s in _SHAPES}
LIBRARY: tuple[str, ...] = tuple(s.name for s in _SHAPES if s.kind == "library")
# Notes about a moment ("left side is two levels taller") are wiped when their
# beat ends, as a teacher wipes them, because two beats later they are false.
# Boxes, code and source cards are reference material and stay on the board.
TRANSIENT: frozenset[str] = frozenset({"callout", "label"})
# A source card shows quoted page text, so it is only ever built from a
# citation the validator checked; a plan that drew one could put model prose
# on screen dressed as a quote.
DRAWABLE: tuple[str, ...] = tuple(s for s in LIBRARY if s != "source_card")

ENGINE_SHAPES: dict[str, tuple[str, ...]] = {
    "avl": ("tree_node", "edge"),
    "sorting": ("array_cell",),
    "search": ("array_cell", "pointer"),
    "linear": ("stack_frame", "queue_slot", "label"),
    "graph": ("graph_node", "edge", "queue_slot", "stack_frame", "label"),
    "diagram": ("part", "edge"),
    "sequence": ("actor", "lifeline", "anchor", "edge"),
    "maths": ("formula", "move", "axis", "grid", "curve", "tick", "point"),
}

# A plan's own ids: short, lower-case, and never shaped like an engine id, so
# "n30" always means tree node 30 and can't be shadowed by a drawn label.
LIBRARY_ID = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
ENGINE_ID = re.compile(r"^(n-?\d+|i\d+|st:\d+|qu:\d+|v:.+|d:.+|s:.+|l:.+|m\d+:[ab]|f:.+|g:.+|engine)$")


def engine_labels(engine: str, state: dict | None) -> set[str]:
    """The text the renderer writes on the engine's objects ("10" on node
    n10, "16" in a cell). A plan box or label carrying one of these is the
    model redrawing the engine's drawing beside it."""
    if not state:
        return set()
    if engine == "avl":
        return {i[1:] for i in engine_object_ids(engine, state)}
    if engine in ("sorting", "search"):
        return {str(v) for v in state.get("array") or []}
    if engine == "linear":
        if state.get("kind") == "both":
            return {str(v) for v in (state.get("stack") or []) + (state.get("queue") or [])}
        return {str(v) for v in state.get("items") or []}
    if engine == "graph":
        return {str(n) for n in state.get("nodes") or []}
    if engine == "diagram":
        return {p["label"] for p in state.get("parts") or []}
    if engine == "sequence":
        return set(state.get("actors") or []) | {m["message"] for m in state.get("messages") or []}
    if engine == "maths":
        return {line["text"] for line in state.get("lines") or []}
    return set()


def engine_object_ids(engine: str, state: dict | None) -> set[str]:
    """The ids of everything the renderer draws for this engine state."""
    if not state:
        return set()
    if engine == "avl":
        out: set[str] = set()
        stack = [state.get("tree")]
        while stack:
            node = stack.pop()
            if node:
                out.add(f"n{node['key']}")
                stack.extend((node["left"], node["right"]))
        return out
    if engine in ("sorting", "search"):
        return {f"i{k}" for k in range(len(state.get("array") or []))}
    if engine == "linear":
        if state.get("kind") == "both":
            return ({f"st:{k}" for k in range(len(state.get("stack") or []))}
                    | {f"qu:{k}" for k in range(len(state.get("queue") or []))})
        return {f"i{k}" for k in range(len(state.get("items") or []))}
    if engine == "graph":
        return {f"v:{n}" for n in state.get("nodes") or []}
    if engine == "diagram":
        return {f"d:{p['id']}" for p in state.get("parts") or []}
    if engine == "sequence":
        actors = state.get("actors") or []
        ends = {f"m{k}:{e}" for k in range(len(state.get("messages") or [])) for e in "ab"}
        return {f"s:{a}" for a in actors} | {f"l:{a}" for a in actors} | ends
    if engine == "maths":
        return maths_object_ids(state)
    return set()


def maths_object_ids(state: dict) -> set[str]:
    """Each line of working, and the pieces of the plot sketched so far. The
    plot's ticks and labels are drawn too, but nothing needs to point at them."""
    out = {f"f:{k}" for k in range(len(state.get("lines") or []))}
    plot = state.get("plot") or {}
    shown = plot.get("shown") or []
    if "axes" in shown:
        out.add("g:xaxis")
        if plot["from"] <= 0 <= plot["to"]:
            out.add("g:yaxis")
    if "crosses" in shown:
        out |= {f"g:root{k}" for k in range(len(plot.get("crosses") or []))}
    if "y_intercept" in shown:
        out.add("g:yint")
    if "turning" in shown:
        out |= {f"g:turn{k}" for k in range(len(plot.get("turning") or []))}
    if "curve" in shown:
        out.add("g:curve")
    return out
