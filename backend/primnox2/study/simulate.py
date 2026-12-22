"""Simulate: the lesson's own engine, with the learner at the controls.

A lesson shows one example. Here the learner changes it and sees what the
engine makes of that: other keys, another list, a start somewhere else, an
arrow taken away. Nothing is asked of a model and nothing is saved, so it is
quick, it can't be wrong, and it can't spoil the lesson.

Goals give the playing a direction ("find a list that quick sort is slow on").
Each is a question about how the thing behaves that only trying things out
answers, and the engine says when it is reached. A goal the lesson's own
example already meets isn't offered.

Physics, chemistry, biology and economics have their own models, which run in
the app (frontend/src/app/views/study/models).
"""
from __future__ import annotations

import functools
import math
from dataclasses import replace

import sympy as sp

from . import engines, layout, practice
from .engines import maths
from .engines.base import EngineError, Step

MAX_KEY = 999
MAX_LIST = 12          # a dozen values is a hundred comparisons to step through
MAX_NODES, MAX_EDGES, MAX_NAME = 10, 24, 10
MAX_OPS = 40
MAX_EXPRESSION = 60
STRETCH, SHIFT = (-3, 3), (-10, 10)
GOAL_LIST = 6          # with fewer numbers every sort looks the same

SORTS = {"insertion": "insertion sort", "bubble": "bubble sort", "selection": "selection sort",
         "merge": "merge sort", "quick": "quick sort"}


class SimulateError(ValueError):
    """What can't be tried, in words the Study screen shows as they are."""


# ── which lessons have one ───────────────────────────────────────────────────
def available(engine: dict | None) -> str | None:
    """The engine a lesson can be tried out on, or None."""
    name = (engine or {}).get("name")
    if name in ("avl", "sorting", "search", "linear", "graph"):
        return name
    if name == "maths":
        return name if _function(str((engine.get("params") or {}).get("expression") or "")) else None
    if name == "diagram":
        state = _diagram_state(engine)
        return name if state and len(state["parts"]) > 2 and len(state["links"]) > 1 else None
    return None


def start(engine: dict) -> dict:
    """The lesson's example as the controls' first setting."""
    name, params = engine["name"], engine.get("params") or {}
    ops = [(o["op"], o.get("args") or {}) for o in engine.get("ops") or []]
    first = ops[0][1] if ops else {}
    if name == "avl":
        made = [["insert", k] for k in params.get("keys") or []] + [[op, a.get("key")] for op, a in ops]
        return {"ops": made[:MAX_OPS], "balanced": params.get("balanced", True)}
    if name == "sorting":
        return {"array": list(params.get("array") or [])[:MAX_LIST], "algorithm": first.get("algorithm", "insertion")}
    if name == "search":
        array = list(params.get("array") or [])
        target = first.get("target", array[0] if array else 0)
        if len(array) > MAX_LIST:       # keep the number looked for in what is kept
            at = array.index(target) if target in array else 0
            lo = min(max(at - MAX_LIST // 2, 0), len(array) - MAX_LIST)
            array = array[lo:lo + MAX_LIST]
        return {"array": array, "target": target}
    if name == "linear":
        kind = params.get("kind", "stack")
        put = {"stack": "push", "queue": "enqueue", "both": "add"}[kind]
        return {"kind": kind, "ops": ([[put, v] for v in params.get("items") or []]
                                      + [[op, a.get("value")] for op, a in ops])[:MAX_OPS]}
    if name == "graph":
        nodes = [str(n) for n in params.get("nodes") or []][:MAX_NODES]
        return {"nodes": nodes, "edges": [[str(a), str(b)] for a, b in params.get("edges") or []
                                          if str(a) in nodes and str(b) in nodes][:MAX_EDGES],
                "directed": bool(params.get("directed")), "algorithm": ops[0][0] if ops else "bfs",
                "start": str(first.get("start", nodes[0] if nodes else ""))}
    if name == "maths":
        return {"expression": _function(str(params["expression"])), "stretch": 1, "right": 0, "up": 0}
    return {"removed": []}


# ── a run ────────────────────────────────────────────────────────────────────
def run(engine: dict, inputs: dict | None = None) -> dict:
    """What the engine makes of these settings (the lesson's own with none):
    frames to play, what was counted, and the goals reached."""
    name = available(engine)
    if name is None:
        raise SimulateError("This lesson has nothing to try out.")
    own = start(engine)
    try:
        inputs = _CLEAN[name]({**own, **(inputs or {})})
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        if isinstance(exc, SimulateError):
            raise
        raise SimulateError("Those settings can’t be tried. Change them, or start over.") from exc
    out = _RUN[name](inputs, engine)
    # What the lesson showed is no challenge.
    try:
        given = {g["id"] for g in _RUN[name](_CLEAN[name](own), engine)["goals"] if g["done"]}
    except SimulateError:
        given = set()
    return {"engine": name, "inputs": inputs, "note": "", "table": [], **out,
            "goals": [g for g in out["goals"] if g["id"] not in given]}


def _goal(id: str, text: str, done: bool) -> dict:
    return {"id": id, "text": text, "done": bool(done)}


def _count(label: str, value) -> dict:
    return {"label": label, "value": str(value)}


def _steps(name: str, ops: list[tuple[str, dict]], **params) -> list[Step]:
    out = engines.run(name, ops, **params)
    if isinstance(out, EngineError):
        raise SimulateError(out.message)
    return out


def _frames(name: str, steps: list[Step]) -> list[dict]:
    return [{"frame": f, "event": s.event} for s in steps
            if (f := practice.picture(name, s.state, s.changed, s.kind)) is not None]


def _number(value, what: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > MAX_KEY:
        raise SimulateError(f"{what} between -{MAX_KEY} and {MAX_KEY}.")
    return int(value) if float(value).is_integer() else value


def _numbers(values) -> list:
    if not isinstance(values, list) or not values:
        raise SimulateError("Type a few numbers, with commas between them.")
    if len(values) > MAX_LIST:
        raise SimulateError(f"Use at most {MAX_LIST} numbers, so every step can be followed.")
    return [_number(v, "Use numbers") for v in values]


def _whole_ops(ops) -> list[list]:
    if not isinstance(ops, list) or len(ops) > MAX_OPS:
        raise SimulateError(f"That’s {MAX_OPS} changes, as many as fit. Undo some, or start over.")
    return [[str(op), value] for op, value in ops]


# ── trees ────────────────────────────────────────────────────────────────────
def _clean_avl(inputs: dict) -> dict:
    ops = _whole_ops(inputs["ops"])
    for op in ops:
        op[1] = _number(op[1], "Use a whole number")
    return {"ops": ops, "balanced": bool(inputs["balanced"])}


def _levels(tree: dict | None) -> int:
    return 0 if tree is None else 1 + max(_levels(tree["left"]), _levels(tree["right"]))


def _size(tree: dict | None) -> int:
    return 0 if tree is None else 1 + _size(tree["left"]) + _size(tree["right"])


def _run_avl(inputs: dict, _engine: dict) -> dict:
    ops, balanced = [(op, {"key": key}) for op, key in inputs["ops"]], inputs["balanced"]
    each, before, state = [], None, engines.start("avl", {"balanced": balanced})
    for op, args in ops:                      # a step knows its tree, not which change it came from
        out = engines.get("avl").apply(state, op, args)
        if isinstance(out, EngineError):
            raise SimulateError(out.message)
        each.append(out)
        before, state = state, out[-1].state
    # Only the latest change is played, from the tree it was made to.
    played = [Step(before, "", "", (), {}), *each[-1]] if each else []
    tree, keys, levels = state["tree"], _size(state["tree"]), _levels(state["tree"])
    turns = sum(s.kind.startswith("rotate") for out in each for s in out)
    other = _steps("avl", ops, balanced=not balanced) if ops else []
    counts = [_count("Keys", keys), _count("Levels", levels)]
    if balanced:
        counts.append(_count("Rotations", turns))
    if other:
        counts.append(_count("Levels without balancing" if balanced else "Levels with balancing",
                             _levels(other[-1].state["tree"])))
    cases = {s.data.get("case") for out in each for s in out if s.kind == "unbalanced"}
    goals = [
        _goal("double", "Add keys until one needs two rotations to fix.", cases & {"left-right", "right-left"}),
        _goal("delete", "Delete a key that sets off a rotation.",
              any(op == "delete" and any(s.kind.startswith("rotate") for s in out) for (op, _), out in zip(ops, each))),
        _goal("full", "Fit 7 keys into 3 levels.", keys >= 7 and levels == 3),
        _goal("chain", "Turn balancing off and get 5 levels out of 5 keys.", not balanced and keys == 5 and levels == 5),
    ]
    return {"frames": _frames("avl", played), "counts": counts, "goals": goals}


# ── sorting ──────────────────────────────────────────────────────────────────
def _clean_sorting(inputs: dict) -> dict:
    if inputs["algorithm"] not in SORTS:
        raise SimulateError("Pick one of the five sorts.")
    return {"array": _numbers(inputs["array"]), "algorithm": inputs["algorithm"]}


def _run_sorting(inputs: dict, engine: dict) -> dict:
    array, algorithm = inputs["array"], inputs["algorithm"]
    runs = {a: _steps("sorting", [("sort", {"algorithm": a})], array=array) for a in SORTS}
    looks = {a: sum(s.kind == "compare" for s in r) for a, r in runs.items()}
    moves = {a: sum(s.kind in ("swap", "write") for s in r) for a, r in runs.items()}
    # Quick sort swaps its pivot into place without a step of its own for it, so
    # those were missing: 1 move where [6, 3, 8, 1, 5, 2] takes 4.
    ends = [[s.data["at"] for s in runs["quick"] if s.kind == kind] for kind in ("pivot", "placed")]
    moves["quick"] += sum(was != now for was, now in zip(*ends))
    n, pairs = len(array), len(array) * (len(array) - 1) // 2
    enough, distinct = n >= GOAL_LIST, len(set(array)) == n
    more = f"{GOAL_LIST} or more"
    own = {
        "insertion": [_goal("insertion-best", f"Find {more} numbers that insertion sort needs the fewest comparisons for.",
                            enough and looks["insertion"] == n - 1),
                      _goal("insertion-worst", f"Now {more} different numbers it has to compare every pair of.",
                            enough and distinct and looks["insertion"] == pairs)],
        "bubble": [_goal("bubble-best", f"Find {more} numbers that bubble sort is done with after one pass.",
                         enough and looks["bubble"] == n - 1),
                   _goal("bubble-worst", f"Now {more} numbers where every comparison is also a swap.",
                         enough and moves["bubble"] == looks["bubble"] == pairs)],
        "selection": [_goal("selection-still", f"Find {more} numbers that selection sort never has to swap. Did it look any less?",
                            enough and moves["selection"] == 0)],
        "merge": [_goal("merge-best", "Find 8 different numbers that merge sort sorts in 12 comparisons.",
                        n == 8 and distinct and looks["merge"] == 12)],
        "quick": [_goal("quick-worst", f"Find {more} different numbers that make quick sort compare every pair.",
                        enough and distinct and looks["quick"] == pairs)],
    }
    lesson = start(engine)["algorithm"]
    goals = own.get(lesson, []) + (own["quick"] if lesson != "quick" else own["insertion"][:1]) + [
        _goal("upset", f"Find {more} numbers that bubble sort sorts with fewer comparisons than merge sort.",
              enough and looks["bubble"] < looks["merge"])]
    return {"frames": _frames("sorting", [Step({"array": array}, "", "", (), {})] + runs[algorithm]),
            "counts": [_count("Comparisons", looks[algorithm]), _count("Moves", moves[algorithm])],
            "table": [{"label": words.capitalize(), "values": [looks[a], moves[a]], "now": a == algorithm}
                      for a, words in SORTS.items()],
            "goals": goals}


# ── searching ────────────────────────────────────────────────────────────────
def _clean_search(inputs: dict) -> dict:
    return {"array": _numbers(inputs["array"]), "target": _number(inputs["target"], "Look for a number")}


def _run_search(inputs: dict, _engine: dict) -> dict:
    array, target = inputs["array"], inputs["target"]
    steps = _steps("search", [("binary_search", {"target": target})], array=array)
    looks, n = sum(s.kind == "mid" for s in steps), len(array)
    found = target in array
    most = n.bit_length()
    return {"frames": _frames("search", steps),
            "counts": [_count("Looks", looks), _count("Looking one by one", array.index(target) + 1 if found else n)],
            "goals": [
                _goal("first", "Look for a number it finds at the first look.", found and looks == 1 and n > 2),
                _goal("slow", "Look for one that takes as many looks as this list ever needs.", looks == most and n >= 7),
                _goal("missing", "Look for a number that isn’t there. How does it know?", not found),
                _goal("linear", "Find a list and a number where looking one by one is quicker.",
                      found and array.index(target) + 1 < looks)]}


# ── stacks and queues ────────────────────────────────────────────────────────
def _clean_linear(inputs: dict) -> dict:
    kind = inputs["kind"]
    if kind not in ("stack", "queue", "both"):
        raise SimulateError("Pick a stack, a queue, or both.")
    ops = _whole_ops(inputs["ops"])
    for op in ops:
        if op[0] in ("push", "enqueue", "add"):
            op[1] = " ".join(str(op[1] if op[1] is not None else "").split())[:MAX_NAME]
            if not op[1]:
                raise SimulateError("Type something to add.")
        else:
            op[1] = None
    return {"kind": kind, "ops": ops}


def _run_linear(inputs: dict, _engine: dict) -> dict:
    kind = inputs["kind"]
    ops = [(op, {"value": v} if v is not None else {}) for op, v in inputs["ops"]]
    steps = _steps("linear", ops, kind=kind) if ops else []
    into = [v for _, v in inputs["ops"] if v is not None]
    key = {"stack": "stack_value", "queue": "queue_value"}
    out = {side: [s.data.get(key[side], s.data.get("value")) for (op, _), s in zip(inputs["ops"], steps)
                  if op in ("pop" if side == "stack" else "dequeue", "remove")] for side in key}
    counts, goals = [], []
    for side in key if kind == "both" else (kind,):
        counts.append(_count(f"Out of the {side}", ", ".join(map(str, out[side])) or "nothing yet"))
    if kind in ("stack", "both"):
        goals.append(_goal("reverse", "Put in three different things and get them out of the stack backwards.",
                           len(set(into[:3])) == 3 and out["stack"][:3] == into[:3][::-1]))
    if kind in ("queue", "both"):
        goals.append(_goal("order", "Put in three different things and get them out of the queue in the same order.",
                           len(set(into[:3])) == 3 and out["queue"][:3] == into[:3]))
    if kind == "stack":
        goals.append(_goal("order", "Get three different things out of the stack in the order you put them in.",
                           any(len(set(out["stack"][i:i + 3])) == 3 and out["stack"][i:i + 3] == into[i:i + 3]
                               for i in range(len(out["stack"]) - 2))))
    if kind == "both":
        goals.append(_goal("same", "Make the stack and the queue give back the same thing.",
                           any(s.kind == "remove" and s.data["stack_value"] == s.data["queue_value"] for s in steps)))
    shown = [*([Step(steps[-2].state, "", "", (), {})] if len(steps) > 1 else []), *steps[-1:]]
    return {"frames": _frames("linear", shown), "counts": counts, "goals": goals}


# ── graphs ───────────────────────────────────────────────────────────────────
def _clean_graph(inputs: dict) -> dict:
    nodes = [" ".join(str(n).split())[:MAX_NAME] for n in inputs["nodes"]]
    if not 1 <= len(nodes) <= MAX_NODES or not all(nodes):
        raise SimulateError(f"Use between 1 and {MAX_NODES} nodes, each with a name.")
    if len(set(nodes)) < len(nodes):
        raise SimulateError("There is already a node with that name.")
    edges = []
    for a, b in inputs["edges"]:
        if a == b or a not in nodes or b not in nodes:
            raise SimulateError("Join two different nodes of the graph.")
        if [a, b] not in edges and (inputs["directed"] or [b, a] not in edges):
            edges.append([a, b])
    if len(edges) > MAX_EDGES:
        raise SimulateError(f"That’s {MAX_EDGES} edges, as many as can be told apart.")
    if inputs["algorithm"] not in ("bfs", "dfs"):
        raise SimulateError("Pick breadth-first or depth-first.")
    return {"nodes": nodes, "edges": edges, "directed": bool(inputs["directed"]), "algorithm": inputs["algorithm"],
            "start": inputs["start"] if inputs["start"] in nodes else nodes[0]}


def _run_graph(inputs: dict, _engine: dict) -> dict:
    graph = {k: inputs[k] for k in ("nodes", "edges", "directed")}
    nodes = graph["nodes"]

    def visit(op: str, at: str) -> list[Step]:
        return _steps("graph", [(op, {"start": at})], **graph)

    def reach(at: str) -> tuple[int, int]:
        """How many nodes can't be reached from here, and how far the farthest of the rest is."""
        far = visit("bfs", at)[-1].data["distance"]
        return len(nodes) - len(far), max(far.values())

    bfs, dfs = visit("bfs", inputs["start"]), visit("dfs", inputs["start"])
    steps = bfs if inputs["algorithm"] == "bfs" else dfs
    order, (missed, far) = steps[-1].state["order"], reach(inputs["start"])
    everywhere = [reach(n) for n in nodes]
    whole = [f for m, f in everywhere if m == 0]
    counts = [_count("Order", ", ".join(order)), _count("Reached", f"{len(nodes) - missed} of {len(nodes)}"),
              _count("Farthest", f"{far} {'step' if far == 1 else 'steps'} away")]
    goals = [
        _goal("same", "Make breadth-first and depth-first visit five or more nodes in the same order." if len(nodes) >= 5
              else "Make breadth-first and depth-first visit every node in the same order.",
              len(order) >= min(5, len(nodes)) and bfs[-1].state["order"] == dfs[-1].state["order"]),
        _goal("cut", "Take away one edge so that some node can’t be reached.", missed > 0),
        _goal("ring", "Start where nothing is more than 2 steps away." if len(nodes) >= 5
              else "Start where everything is 1 step away.",
              missed == 0 and far <= (2 if len(nodes) >= 5 else 1) and len(nodes) > 2),
    ]
    note = ""
    if whole and missed == 0 and far > min(whole):
        note = f"From another start, nothing is more than {min(whole)} {'step' if min(whole) == 1 else 'steps'} away."
    return {"frames": _frames("graph", steps), "counts": counts, "goals": goals, "note": note}


# ── functions ────────────────────────────────────────────────────────────────
@functools.lru_cache(maxsize=256)
def _function(expression: str) -> str | None:
    """The one-letter function a maths lesson is about, as text: what it plots,
    or for an equation, its two sides' difference (zero where it is solved)."""
    parsed = engines.start("maths", {"expression": expression})
    if isinstance(parsed, EngineError):
        return None
    line = parsed["start"]
    f = maths._function_of(line)
    if f is None or isinstance(maths._variable(f), EngineError):
        return None
    text = maths.plain(f)
    return text if len(text) <= MAX_EXPRESSION else None


def _clean_maths(inputs: dict) -> dict:
    text = _function(str(inputs["expression"])[:MAX_EXPRESSION * 2])
    if text is None:
        raise SimulateError("Type a function of one letter, like x^2 - 4x + 3 or sin(x).")
    out = {"expression": text}
    for key, (lo, hi), what in (("stretch", STRETCH, "Stretch"), ("right", SHIFT, "Move"), ("up", SHIFT, "Move")):
        value = inputs[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
            raise SimulateError(f"{what} it by a number between {lo} and {hi}.")
        out[key] = round(value * 2) / 2
    if out["stretch"] == 0:
        raise SimulateError("Stretched by 0, every height becomes 0 and the curve is a flat line. Pick another number.")
    return out


def _moved(inputs: dict) -> tuple[sp.Expr, sp.Symbol]:
    f = maths.parse(inputs["expression"])
    x = maths._variable(f)
    a, right, up = (sp.Rational(str(inputs[k])) for k in ("stretch", "right", "up"))
    g = a * f.subs(x, x - right) + up
    return (sp.expand(g) if g.is_polynomial(x) else g), x


def _run_maths(inputs: dict, engine: dict) -> dict:
    g, x = _moved(inputs)
    span = next((o.get("args") or {} for o in engine.get("ops") or [] if o.get("op") == "plot"), {})
    steps = _steps("maths", [("plot", span)], expression=maths.plain(g))
    plot = steps[-1].state["plot"]
    # Only the plot: the working is the lesson's, and it isn't of this curve.
    objects, _ = layout.engine_scene("maths", {"lines": [], "plot": plot})
    width, height = layout._bounds(objects)
    crosses, turns = [c["text"] for c in plot["crosses"]], [t["text"] for t in plot["turning"]]
    counts = [_count("Crosses the x-axis", ", ".join(crosses) or "nowhere here"),
              _count("Turns", ", ".join(turns) or "nowhere here")]
    goals = [_goal("flip", "Turn it upside down.", inputs["stretch"] < 0),
             _goal("origin", "Make it go through (0, 0).", sp.simplify(g.subs(x, 0)) == 0)]
    if g.is_polynomial(x) and sp.degree(g, x) == 2:
        apart = sp.discriminant(g, x)
        low = sp.expand(maths.parse(inputs["expression"]))
        tip = sp.solve(sp.diff(low, x), x)[0]
        height_at = low.subs(x, tip)
        # Only what the sliders can reach: they go in halves.
        reachable = (2 * height_at).is_integer and abs(height_at) <= SHIFT[1]
        goals.append(_goal("none", "Lift it off the x-axis, so it never crosses.", apart < 0))
        if reachable:
            goals.append(_goal("touch", "Make it just touch the x-axis, at one point.", apart == 0))
        if reachable and (2 * tip).is_integer and abs(tip) <= SHIFT[1]:
            goals.append(_goal("tip", "Bring its turning point to (0, 0).",
                               apart == 0 and sp.simplify(g.subs(x, 0)) == 0))
    frame = layout.Frame(objects, [], [], width, height, "curve").to_dict()
    return {"frames": [{"frame": frame, "event": plot["fn"]}], "counts": counts, "goals": goals}


# ── diagrams ─────────────────────────────────────────────────────────────────
def _diagram_state(engine: dict) -> dict | None:
    steps = engines.run("diagram", [(o["op"], o.get("args") or {}) for o in engine.get("ops") or []],
                        **(engine.get("params") or {}))
    return None if isinstance(steps, EngineError) or not steps else steps[-1].state


def _clean_diagram(inputs: dict) -> dict:
    return {"removed": sorted({str(p) for p in inputs["removed"]})}


def _after(links: list[dict], start_at: set[str]) -> set[str]:
    """Every part the arrows lead to from these, themselves left out."""
    seen, todo = set(start_at), list(start_at)
    while todo:
        here = todo.pop()
        for link in links:
            if link["from"] == here and link["to"] not in seen:
                seen.add(link["to"])
                todo.append(link["to"])
    return seen - start_at


def _run_diagram(inputs: dict, engine: dict) -> dict:
    """One part taken out, and what the arrows lead to from it. Whether the
    rest would still work is the learner's to say: an arrow doesn't tell a
    thing it needs from one that only helps."""
    state = _diagram_state(engine)
    label = {p["id"]: p["label"] for p in state["parts"]}
    gone = {p for p in inputs["removed"] if p in label}
    links = state["links"]
    touched = _after(links, gone)
    objects, drawn = layout.engine_scene("diagram", {**state, "fresh": None})
    missing, after = {f"d:{p}" for p in gone}, {f"d:{p}" for p in touched}
    objects = [replace(o, tone="off" if o.id in missing else "frontier" if o.id in after else "") for o in objects]
    drawn = [replace(link, tone="off" if missing & {link.src, link.dst} else "") for link in drawn]
    width, height = layout._bounds(objects)

    def names(ids) -> str:
        words = [label[p["id"]] for p in state["parts"] if p["id"] in ids]
        return ", ".join(words[:-1]) + (" and " if len(words) > 1 else "") + words[-1] if words else ""

    note, event = "", "Click a part to take it out."
    if gone:
        event = f"Without {names(gone)}, this could change: {names(touched)}." if touched \
            else f"No arrow leads on from {names(gone)}, so nothing else here changes."
        still = [(p, {l["from"] for l in links if l["to"] == p and l["from"] not in gone}) for p in touched
                 if any(l["to"] == p and l["from"] in gone for l in links)]
        for part, left in sorted(still, key=lambda s: list(label).index(s[0])):
            note += (f"{label[part]} still gets something from {names(left)}. Would that be enough? "
                     if left else f"{label[part]} has nothing coming in any more. ")
    weight = {p: len(_after(links, {p})) for p in label}
    one = next(iter(gone)) if len(gone) == 1 else None
    goals = [_goal("most", "Find a part that the most others come after.", one and weight[one] == max(weight.values())),
             _goal("last", "Find a part that nothing here needs.", one and weight[one] == 0)]
    return {"frames": [{"frame": layout.Frame(objects, drawn, [], width, height, "").to_dict(), "event": event}],
            "counts": [], "goals": goals if min(weight.values()) == 0 else goals[:1], "note": note.strip()}


_CLEAN = {"avl": _clean_avl, "sorting": _clean_sorting, "search": _clean_search, "linear": _clean_linear,
          "graph": _clean_graph, "maths": _clean_maths, "diagram": _clean_diagram}
_RUN = {"avl": _run_avl, "sorting": _run_sorting, "search": _run_search, "linear": _run_linear,
        "graph": _run_graph, "maths": _run_maths, "diagram": _run_diagram}
