"""Fresh questions on what a lesson taught: new numbers every time.

A flashcard asked five times teaches its own answer: the learner remembers
"it was B", not how a tree is rebalanced. So where Primnox computes the
subject, a review asks about an example nobody has seen: a new tree, list,
graph or equation is made from a seed, the lesson's own engine runs it, and the
right answer is what the engine did. The model is never asked, so there is no
wrong answer key, no cost and no limit to how many there are.

A question is a pure function of its skill and seed. The answer that comes
back carries the seed, the question is made again and graded, and nothing
about a question on screen has to be stored.

`skills_of` says which skills a lesson taught; `make` makes one question.
"""
from __future__ import annotations

import random
import re
import string
from dataclasses import dataclass

from . import engines, layout, skeleton
from .engines import EngineError, Step
from .engines.maths import BOTH_SIDES, FUNCTIONS

CHOICES = 3
# Seeds to try before giving up on a skill; a random tree that never goes out
# of balance has nothing to ask, so some don't work out.
TRIES = 60

NAMES = {
    "avl:rotation": "AVL rotations",
    "search:next": "Binary search",
    "sorting:insertion": "Insertion sort",
    "sorting:selection": "Selection sort",
    "sorting:bubble": "Bubble sort",
    "sorting:merge": "Merge sort",
    "sorting:quick": "Quick sort",
    "graph:bfs": "Breadth-first search",
    "graph:dfs": "Depth-first search",
    "linear:stack": "Stacks",
    "linear:queue": "Queues",
    "linear:both": "Stack vs queue",
    "maths:linear": "Solving linear equations",
    "maths:quadratic": "Solving quadratics",
    "maths:expand": "Expanding brackets",
    "maths:factor": "Factoring",
    "maths:differentiate": "Differentiating polynomials",
}


@dataclass(frozen=True)
class Question:
    text: str
    choices: list[str]
    answer: int
    why: str                     # what the engine did, in its own words
    frame: dict | None = None    # the drawing the question is about
    after: dict | None = None    # the drawing once it has happened


# ── what a lesson taught ─────────────────────────────────────────────────────
def skills_of(engine: dict | None) -> list[str]:
    """The skills a lesson's engine spec practised, in the order it did."""
    if not engine:
        return []
    name = engine.get("name")
    params = engine.get("params") or {}
    ops = [o for o in engine.get("ops") or [] if isinstance(o, dict)]
    found: list[str] = []
    if name == "avl":
        found = ["avl:rotation"]
    elif name == "search":
        found = ["search:next"]
    elif name == "sorting":
        found = [f"sorting:{(o.get('args') or {}).get('algorithm', 'insertion')}" for o in ops]
    elif name == "graph":
        found = [f"graph:{o.get('op')}" for o in ops]
    elif name == "linear":
        found = [f"linear:{params.get('kind', 'stack')}"]
    elif name == "maths":
        found = _maths_skills(params, ops)
    return [s for s in dict.fromkeys(found) if s in NAMES]


def _maths_skills(params: dict, ops: list[dict]) -> list[str]:
    """Only what the practice below really practises. A lesson on the chain rule
    or on sin(x) = 1/2 isn't revised by differentiating x² + 3x, so it keeps its
    own questions instead."""
    expression = str(params.get("expression") or "")
    words = set(re.findall(r"[A-Za-z]+", expression))
    if words & set(FUNCTIONS) or len({c for w in words for c in w}) != 1:
        return []
    squared = bool(re.search(r"(\^|\*\*)\s*2|²", expression))
    higher = bool(re.search(r"(\^|\*\*)\s*([3-9]|\d\d)|[³⁴]", expression))
    brackets = "(" in expression
    names = [o.get("op") for o in ops]
    out: list[str] = []
    for op in names:
        if op in BOTH_SIDES and "=" in expression and not (squared or higher or brackets):
            out.append("maths:linear")
        elif op == "solve" and not higher:
            out.append("maths:quadratic" if squared or brackets else "maths:linear")
        elif op in ("expand", "factor") and not higher:
            out.append(f"maths:{op}")
        elif op == "differentiate" and not brackets and "/" not in expression:
            out.append("maths:differentiate")
    return out


# Which engine moves a maths skill stands for, so a lesson's own question on the
# same move isn't asked beside it.
MATHS_COVERS = {"maths:linear": {*BOTH_SIDES, "solve"}, "maths:quadratic": {"solve"},
                "maths:expand": {"expand"}, "maths:factor": {"factor"},
                "maths:differentiate": {"differentiate"}}


# ── one question ─────────────────────────────────────────────────────────────
def make(skill: str, seed: int) -> Question | None:
    """The question this skill and seed stand for; the same pair always gives
    the same one. None only for a skill that isn't known."""
    if skill not in NAMES:
        return None
    engine, _, what = skill.partition(":")
    for attempt in range(TRIES):
        rng = random.Random(f"{skill}/{seed}/{attempt}")
        q = _MAKERS[engine](what, rng)
        if q is not None:
            return q
    return None


def picture(engine: str, state: dict | None, highlight=(), kind: str = "") -> dict | None:
    objects, links = layout.engine_scene(engine, state)
    if not objects:
        return None
    width, height = layout._bounds(objects)
    drawn = {o.id for o in objects}
    return layout.Frame(objects, links, [h for h in highlight if h in drawn], width, height, kind).to_dict()


def _run(name: str, ops: list[tuple[str, dict]], **params) -> list[Step] | None:
    steps = engines.run(name, ops, **params)
    return None if isinstance(steps, EngineError) or not steps else steps


def _shuffled(rng: random.Random, right: str, wrong: list[str]) -> tuple[list[str], int] | None:
    wrong = [w for w in dict.fromkeys(wrong) if w != right][:CHOICES - 1]
    if not wrong:
        return None
    choices = [right, *wrong]
    rng.shuffle(choices)
    return choices, choices.index(right)


def _from_predict(rng: random.Random, engine: str, steps: list[Step], at: int, last: int | None = None) -> Question | None:
    """The lesson's own kind of question (skeleton.predict), about step `at`:
    what happens at `at + 1`, shown through step `last`."""
    ask = skeleton.predict(engine, steps[at], steps[at + 1])
    if ask is None:
        return None
    last = at + 1 if last is None else last
    order = list(range(len(ask["choices"])))
    rng.shuffle(order)
    return Question(ask["question"], [ask["choices"][i]["text"] for i in order], order.index(ask["answer"]),
                    " ".join(s.event for s in steps[at + 1:last + 1]),
                    picture(engine, steps[at].state, steps[at].changed),
                    picture(engine, steps[last].state, steps[last].changed))


def _avl(_what: str, rng: random.Random) -> Question | None:
    keys = rng.sample(range(1, 100), rng.randint(4, 7))
    steps = _run("avl", [("insert", {"key": k}) for k in keys])
    if steps is None:
        return None
    turns = [i for i, s in enumerate(steps[:-1]) if s.kind == "unbalanced"]
    if not turns:
        return None
    at = rng.choice(turns)
    last = at + 1
    while last + 1 < len(steps) and steps[last + 1].kind in ("rotate_left", "rotate_right"):
        last += 1
    return _from_predict(rng, "avl", steps, at, last)


def _search(_what: str, rng: random.Random) -> Question | None:
    array = sorted(rng.sample(range(1, 100), rng.randint(8, 11)))
    target = rng.choice(array) if rng.random() < 0.7 else rng.randint(1, 99)
    steps = _run("search", [("binary_search", {"target": target})], array=array)
    if steps is None:
        return None
    return _from_predict(rng, "search", steps, rng.choice([i for i, s in enumerate(steps) if s.kind == "mid"]))


def _listed(values) -> str:
    return ", ".join(str(v) for v in values)


def _sorting(algorithm: str, rng: random.Random) -> Question | None:
    array = rng.sample(range(1, 40), rng.randint(5, 6))
    steps = _run("sorting", [("sort", {"algorithm": algorithm})], array=array)
    if steps is None:
        return None
    ends = [i for i, s in enumerate(steps) if s.kind in ("placed", "merged", "pass")]
    stages = []       # (the list before the stage, the step that ends it)
    before = array
    for i in ends[:1] if algorithm == "quick" else ends[:4]:
        after = steps[i].state["array"]
        if after != before:
            stages.append((before, steps[i]))
        before = after
    if not stages:
        return None
    before, end = rng.choice(stages)
    after, data = end.state["array"], end.data
    if algorithm == "insertion":
        n = data["sorted_upto"]
        ask = (f"Insertion sort: the first {'item is' if n == 1 else f'{n} items are'} in order, and "
               f"{before[n]} is put in its place next. What does the list look like then?")
    elif algorithm == "selection":
        ask = f"Selection sort fills position {data['sorted_upto']} next. What does the list look like then?"
    elif algorithm == "bubble":
        ask = f"Bubble sort makes pass {data['pass']} over this list. What does it look like after the pass?"
    elif algorithm == "merge":
        ask = f"Merge sort merges positions {data['lo']}–{data['hi'] - 1}. What does the list look like then?"
    else:
        ask = (f"Quick sort partitions the list around its last item, {data['pivot']}. "
               f"What does the list look like then?")
    picked = _shuffled(rng, _listed(after), _other_lists(rng, algorithm, before, after))
    if picked is None:
        return None
    return Question(ask, *picked, end.event, picture("sorting", {"array": before}),
                    picture("sorting", end.state, end.changed))


def _other_lists(rng: random.Random, algorithm: str, before: list, after: list) -> list[str]:
    """What the same list looks like after a different idea of the same step:
    another sort's first stage, or two items the wrong way round. Never the
    list unchanged, and never the right one."""
    out = []
    for other in ("insertion", "selection", "bubble", "quick"):
        if other == algorithm:
            continue
        steps = _run("sorting", [("sort", {"algorithm": other})], array=before) or []
        stage = next((s.state["array"] for s in steps if s.kind in ("placed", "pass")
                      and s.state["array"] != before), None)
        if stage:
            out.append(stage)
    out.append(sorted(before))
    rng.shuffle(out)
    for i in rng.sample(range(len(after) - 1), len(after) - 1):
        swapped = list(after)
        swapped[i], swapped[i + 1] = swapped[i + 1], swapped[i]
        out.append(swapped)
    return [_listed(x) for x in out if x not in (before, after)]


def _graph(op: str, rng: random.Random) -> Question | None:
    # Letters in a random order: named as they are joined on, the next one is
    # nearly always the next letter, and nobody has to search anything.
    nodes = list(string.ascii_lowercase[:rng.randint(6, 7)])
    rng.shuffle(nodes)
    # At most two steps from the start: a long chain has one way to go, and is
    # drawn too small to read.
    edges, depth = [], {nodes[0]: 0}
    for node in nodes[1:]:
        parent = rng.choice([n for n, d in depth.items() if d < 2 and sum(e[0] == n for e in edges) < 3])
        edges.append([parent, node])
        depth[node] = depth[parent] + 1
    for _ in range(rng.randint(1, 2)):
        a, b = rng.sample(nodes, 2)
        if [a, b] not in edges and [b, a] not in edges:
            edges.append([a, b])
    # Sorted for the engine, which takes neighbours in the order it is given.
    steps = _run("graph", [(op, {"start": nodes[0]})], nodes=sorted(nodes), edges=edges)
    if steps is None:
        return None
    visits = [s for s in steps if s.kind == "visit"]
    # At least two nodes are still to come, so there is something to choose.
    at = rng.randint(1, max(1, len(visits) - 3))
    if len(visits) < at + 2:
        return None
    now, nxt = visits[at], visits[at + 1]
    order = now.state["order"]
    left = [n for n in nodes if n not in order]
    right = nxt.data["node"]
    waiting = [n for n in now.state["frontier"] if n in left and n != right]
    others = list(dict.fromkeys(waiting)) + [n for n in left if n != right and n not in waiting]
    picked = _shuffled(rng, right, others)
    if picked is None:
        return None
    # The queue or stack is what the learner has to keep in their head: drawn,
    # its first slot is the answer.
    seen = {**now.state, "frontier": [], "holder": ""}
    called = "Breadth-first" if op == "bfs" else "Depth-first"
    return Question(f"{called} search has visited {_listed(order)}. Which node does it visit next? "
                    f"(Neighbours are taken in alphabetical order.)", *picked, nxt.event,
                    picture("graph", seen), picture("graph", nxt.state, nxt.changed))


def _linear(kind: str, rng: random.Random) -> Question | None:
    values = rng.sample(range(1, 30), 5)
    if kind == "both":
        used = values[:rng.randint(3, 4)]
        steps = _run("linear", [("add", {"value": v}) for v in used] + [("remove", {})], kind="both", items=[])
        if steps is None:
            return None
        first, last = used[0], used[-1]
        right = f"The stack gives {last}, the queue gives {first}"
        picked = _shuffled(rng, right, [f"The stack gives {first}, the queue gives {last}", f"Both give {last}",
                                        f"Both give {first}"][:rng.randint(2, 3)])
        return Question(f"{_listed(used)} go into a stack and a queue, in that order. "
                        f"One item comes out of each. What do they give?", *picked, steps[-1].event,
                        picture("linear", steps[-2].state), picture("linear", steps[-1].state))
    put, take = ("push", "pop") if kind == "stack" else ("enqueue", "dequeue")
    # In, in, in, out, in…: what is inside has to be followed, not read off.
    ops = [(put, values[0]), (put, values[1]), (put, values[2]), (take, None), (put, values[3])]
    if rng.random() < 0.5:
        ops.insert(rng.randint(2, 4), (put, values[4]))
    if rng.random() < 0.4:
        ops.append((take, None))
    steps = _run("linear", [(o, {} if v is None else {"value": v}) for o, v in ops] + [(take, {})],
                 kind=kind, items=[])
    if steps is None:
        return None
    before, last = steps[-2].state, steps[-1]
    inside = before["items"]
    gone = [s.data["value"] for s in steps[:-1] if s.kind == take]
    wrong = [str(v) for v in ([inside[0], inside[-1], *inside, *gone])]
    picked = _shuffled(rng, str(last.data["value"]), wrong)
    if picked is None:
        return None
    said = ", ".join(o if v is None else f"{o} {v}" for o, v in ops)
    return Question(f"An empty {kind}: {said}. What does the next {take} give back?", *picked,
                    f"It held {_listed(inside)}. {last.event}", None, picture("linear", before))


def _term(k: int, x: str = "x") -> str:
    """" + 3x", " - x", "" for 0: one term, with its sign."""
    if not k:
        return ""
    size = "" if abs(k) == 1 and x else str(abs(k))
    return f" {'+' if k > 0 else '-'} {size}{x}"


def _nonzero(rng: random.Random, lo: int, hi: int) -> int:
    return rng.choice([n for n in range(lo, hi + 1) if n])


def _maths(what: str, rng: random.Random) -> Question | None:
    a, b = _nonzero(rng, -7, 7), _nonzero(rng, -7, 7)
    if what == "linear":
        k, x, c = rng.randint(2, 9), _nonzero(rng, -9, 9), _nonzero(rng, -12, 12)
        expression = f"{k}x{_term(c, '')} = {k * x + c}"
        move = ("subtract", {"value": str(c)}) if c > 0 else ("add", {"value": str(-c)})
        ops = rng.choice([[("solve", {})], [move], [move, ("divide", {"value": str(k)})]])
    elif what == "quadratic":
        expression, ops = f"x^2{_term(a + b)}{_term(a * b, '')} = 0", [("solve", {})]
    elif what == "expand":
        expression, ops = f"(x{_term(a, '')})(x{_term(b, '')})", [("expand", {})]
    elif what == "factor":
        expression, ops = f"x^2{_term(a + b)}{_term(a * b, '')}", [("factor", {})]
    else:
        n = rng.randint(2, 4)
        expression = f"{rng.randint(2, 6)}x^{n}{_term(a)}{_term(b, '')}"
        ops = [("differentiate", {})]
    steps = _run("maths", ops, expression=expression)
    if steps is None or len(steps) < 2:
        return None
    return _from_predict(rng, "maths", steps, len(steps) - 2)


_MAKERS = {"avl": _avl, "search": _search, "sorting": _sorting, "graph": _graph, "linear": _linear, "maths": _maths}
