"""The Code lab: an algorithm's Python, a line at a time, with its variables.

The code is the Code format's snippets (frontend/src/app/views/study/
codeSnippets.ts), named here by their `key`. The values are the engines': a
trace runs the engine for the learner's input, then walks the snippet's
control flow over the engine's steps, taking every value (the array after a
swap, the queue after a visit, a node's balance after a rotation) from those
steps. Nothing is run that the learner typed, and no model is involved.

A trace is a list of frames, each one a line about to run and the variables
just before it, as a debugger shows them. The lines are exactly the ones
Python executes: the tests run each snippet under `sys.settrace` and compare
line by line, variable by variable.

Bad input comes back as `{"error": message}`, the engine's own words where
the engine is the one refusing.
"""
from __future__ import annotations

import copy
import logging
import re
from collections import deque
from dataclasses import dataclass, field

from . import engines
from .engines.avl import _find as avl_find
from .engines.avl import _height as avl_height
from .engines.graph import GraphEngine

log = logging.getLogger(__name__)

# What fits the lab's panels: an array is a row of cells, a tree is drawn whole.
MAX_ARRAY = 16
MAX_SORT = 12
MAX_NODES = 12
MAX_EDGES = 30
MAX_CALLS = 16
MAX_TREE = 15
MAX_INSERTS = 10
MAX_FRAMES = 3000

_SPLIT = re.compile(r"[,\s]+")


class _Mismatch(Exception):
    """An engine step that doesn't fit the code's control flow: a bug here or
    in an engine, never the learner's input."""


@dataclass(frozen=True)
class Program:
    key: str
    engine: str
    file: str
    title: str
    input_label: str
    default_input: str
    variables: tuple[str, ...]
    counts: tuple[str, ...]
    default_params: dict = field(default_factory=dict)


_GRAPH = {"nodes": ["a", "b", "c", "d", "e", "f"],
          "edges": [["a", "b"], ["a", "c"], ["b", "d"], ["c", "d"], ["c", "e"], ["d", "f"]],
          "directed": False}

PROGRAMS: dict[str, Program] = {p.key: p for p in (
    Program("binary_search", "search", "binary_search.py", "Binary search", "Search for", "23",
            ("target", "lo", "hi", "mid"), ("comparisons",),
            {"array": [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]}),
    Program("insertion_sort", "sorting", "insertion_sort.py", "Insertion sort", "Sort", "5, 2, 9, 1, 6",
            ("i", "j", "a"), ("comparisons", "swaps")),
    Program("merge_sort", "sorting", "merge_sort.py", "Merge sort", "Sort", "38, 27, 43, 3, 9, 82, 10",
            ("lo", "hi", "mid", "left", "right", "i", "j", "k", "a"), ("comparisons", "writes")),
    Program("quick_sort", "sorting", "quick_sort.py", "Quick sort", "Sort", "7, 2, 9, 4, 1, 8",
            ("lo", "hi", "pivot", "i", "j", "a"), ("comparisons", "swaps")),
    Program("bfs", "graph", "bfs.py", "Breadth-first search", "Start at", "a",
            ("start", "node", "nxt", "queue", "seen", "order"), ("visited",), _GRAPH),
    Program("dfs", "graph", "dfs.py", "Depth-first search", "Start at", "a",
            ("start", "node", "nxt", "stack", "seen", "order"), ("visited",), _GRAPH),
    Program("stack", "linear", "stack.py", "A stack", "Run", "push 3, push 8, push 5, pop, push 1, pop",
            ("value", "stack"), ("calls",), {"kind": "stack"}),
    Program("queue", "linear", "queue.py", "A queue", "Run", "enqueue 3, enqueue 8, enqueue 5, dequeue, enqueue 1, dequeue",
            ("value", "queue"), ("calls",), {"kind": "queue"}),
    Program("avl_insert", "avl", "avl_insert.py", "AVL insert", "Insert", "30, 20, 10, 25, 28, 40",
            ("key", "node", "b"), ("rotations",), {"keys": []}),
)}


# ── frames ───────────────────────────────────────────────────────────────────
class _Tracer:
    def __init__(self, counts: tuple[str, ...]):
        self.frames: list[dict] = []
        self.counts = {name: 0 for name in counts}
        self.calls: list[str] = []
        self.tree: int | None = None

    def count(self, name: str) -> None:
        self.counts[name] += 1

    def at(self, line: int | None, local: dict, note: str, lead: str, rest: str = "") -> None:
        frame = {"line": line, "vars": copy.deepcopy(local), "note": note, "lead": lead, "rest": rest,
                 "counts": dict(self.counts), "calls": list(self.calls)}
        if self.tree is not None:
            frame["tree"] = self.tree
        self.frames.append(frame)
        if len(self.frames) > MAX_FRAMES:
            raise _TooLong


class _TooLong(Exception):
    pass


class _Steps:
    def __init__(self, steps: list):
        self.steps = steps
        self.i = 0

    def peek(self) -> str | None:
        return self.steps[self.i].kind if self.i < len(self.steps) else None

    def take(self, kind: str):
        if self.peek() != kind:
            raise _Mismatch(f"expected a {kind} step at {self.i}, found {self.peek()}")
        self.i += 1
        return self.steps[self.i - 1]

    def finished(self) -> None:
        if self.i != len(self.steps):
            raise _Mismatch(f"{len(self.steps) - self.i} engine steps left over")


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def _same(what: str, ours, engine) -> None:
    if ours != engine:
        raise _Mismatch(f"{what}: the walk has {ours!r}, the engine {engine!r}")


# ── binary search ────────────────────────────────────────────────────────────
def _binary_search(steps: list, params: dict, t: _Tracer) -> str:
    a = params["array"]
    s = _Steps(steps)
    start = s.take("start")
    target = start.data["target"]
    v: dict = {"a": a, "target": target}
    t.at(2, v, f"lo, hi = 0, {len(a) - 1}", "Start with the whole array.", start.event)
    v.update(lo=start.data["lo"], hi=start.data["hi"])
    while True:
        lo, hi = v["lo"], v["hi"]
        if s.peek() == "not_found":
            end = s.take("not_found")
            t.at(3, v, f"{lo} <= {hi}? no", f"Is lo ≤ hi, {lo} ≤ {hi}?", "No. The range is empty.")
            t.at(11, v, "returns None", "Return None.", end.event)
            s.finished()
            return f"binary_search returned None: {target} isn't in the array."
        step = s.take("mid")
        mid = step.data["mid"]
        t.at(3, v, f"{lo} <= {hi}? yes", f"Is lo ≤ hi, {lo} ≤ {hi}?", "Yes, so there is still a range to search.")
        t.at(4, v, f"mid = {mid}", f"mid = ({lo} + {hi}) // 2 = {mid}.", step.event)
        v["mid"] = mid
        x = a[mid]
        t.count("comparisons")
        if s.peek() == "found":
            found = s.take("found")
            t.at(5, v, f"{x} == {target}? yes", f"Is a[{mid}] = {x} equal to {target}?", "Yes.")
            t.at(6, v, f"returns {mid}", f"Return {mid}.", found.event)
            s.finished()
            return f"binary_search returned {mid}: a[{mid}] is {target}."
        smaller = x < target
        move = s.take("move_lo" if smaller else "move_hi")
        if smaller:
            t.at(5, v, f"{x} == {target}? no", f"Is a[{mid}] = {x} equal to {target}?",
                 f"No, and {x} is smaller, so the target can only be to the right. Next, lo moves to {mid + 1}.")
            t.at(7, v, f"{x} < {target}? yes", f"Is {x} smaller than {target}?", "Yes, so look right of mid.")
            t.at(8, v, f"lo = {mid + 1}", f"lo = {mid} + 1 = {mid + 1}.", move.event)
            _same("lo", mid + 1, move.data["lo"])
            v["lo"] = mid + 1
        else:
            t.at(5, v, f"{x} == {target}? no", f"Is a[{mid}] = {x} equal to {target}?",
                 f"No, and {x} is bigger, so the target can only be to the left. Next, hi moves to {mid - 1}.")
            t.at(7, v, f"{x} < {target}? no", f"Is {x} smaller than {target}?", "No, so look left of mid.")
            t.at(10, v, f"hi = {mid - 1}", f"hi = {mid} - 1 = {mid - 1}.", move.event)
            _same("hi", mid - 1, move.data["hi"])
            v["hi"] = mid - 1


# ── sorting ──────────────────────────────────────────────────────────────────
def _insertion_sort(steps: list, params: dict, t: _Tracer) -> str:
    s = _Steps(steps)
    v: dict = {"a": list(params["array"])}
    n = len(v["a"])
    placed = ""
    for i in range(1, n):
        a = v["a"]
        t.at(2, v, f"i = {i}", f"Next, i = {i}.",
             f"{placed} Now take a[{i}] = {a[i]} and move it left until it fits.".strip())
        v["i"] = i
        t.at(3, v, f"j = {i}", f"j = {i}.", "j follows the value as it moves left.")
        v["j"] = i
        while True:
            j = v["j"]
            if j == 0:
                t.at(4, v, "j > 0? no", "Is j > 0?", "No. The value reached the front, so it stays there.")
                placed = s.take("placed").event
                break
            step = s.take("compare")
            _same("array", v["a"], step.state["array"])
            x, y = v["a"][j - 1], v["a"][j]
            t.count("comparisons")
            swaps = s.peek() == "swap"
            t.at(4, v, f"{x} > {y}? {_yes(swaps)}", f"Is a[{j - 1}] = {x} bigger than a[{j}] = {y}?",
                 "Yes, so they swap." if swaps else "No, so it stays where it is.")
            if not swaps:
                placed = s.take("placed").event
                break
            swap = s.take("swap")
            t.count("swaps")
            t.at(5, v, f"a[{j - 1}], a[{j}] = {y}, {x}", f"Swap a[{j - 1}] and a[{j}].", swap.event)
            v["a"] = list(swap.state["array"])
            t.at(6, v, f"j = {j - 1}", f"j = {j} - 1 = {j - 1}.", "Follow the value one place left.")
            v["j"] = j - 1
    t.at(2, v, "loop ends", "No more values of i.", placed)
    done = s.take("done")
    t.at(7, v, f"returns {v['a']}", "Return a.", done.event)
    s.finished()
    return f"a is sorted: {v['a']}."


def _merge_sort(steps: list, params: dict, t: _Tracer) -> str:
    s = _Steps(steps)
    shared = {"a": list(params["array"])}

    def emit(line, local, note, lead, rest=""):
        t.at(line, {"a": shared["a"], **local}, note, lead, rest)

    def call(lo: int, hi: int) -> None:
        t.calls.append(f"merge_sort(a, {lo}, {hi})")
        local: dict = {"lo": lo, "hi": hi}
        small = hi - lo <= 1
        emit(2, local, f"{hi} - {lo} <= 1? {_yes(small)}", f"Does a[{lo}:{hi}] hold one item or none?",
             "Yes, so it is already sorted." if small else f"No, it holds {hi - lo}, so split it.")
        if small:
            emit(3, local, "return", "Return.", "Nothing to do for one item.")
            t.calls.pop()
            return
        split = s.take("split")
        mid = split.data["mid"]
        emit(4, local, f"mid = {mid}", f"mid = ({lo} + {hi}) // 2 = {mid}.", split.event)
        local["mid"] = mid
        emit(5, local, f"merge_sort(a, {lo}, {mid})", f"Sort the left half, a[{lo}:{mid}].",
             "This call comes back with those items in order.")
        call(lo, mid)
        emit(6, local, f"merge_sort(a, {mid}, {hi})", f"Sort the right half, a[{mid}:{hi}].",
             "This call comes back with those items in order.")
        call(mid, hi)
        a = shared["a"]
        left, right = a[lo:mid], a[mid:hi]
        emit(7, local, f"left, right = {left}, {right}", "Copy out both sorted halves.",
             f"left is {left}, right is {right}.")
        local.update(left=left, right=right)
        emit(8, local, "i = j = 0", "Start at the front of each half.", "i reads left, j reads right.")
        local.update(i=0, j=0)
        for k in range(lo, hi):
            emit(9, local, f"k = {k}", f"k = {k}.", f"Fill position {k} next.")
            local["k"] = k
            i, j = local["i"], local["j"]
            if i < len(left) and j < len(right):
                step = s.take("compare")
                _same("compare", (left[i], right[j]), (step.data["left"], step.data["right"]))
                t.count("comparisons")
                take_left = left[i] <= right[j]
                emit(10, local, f"{left[i]} <= {right[j]}? {_yes(take_left)}",
                     f"Is left[{i}] = {left[i]} at most right[{j}] = {right[j]}?",
                     "Yes, so the left one goes first." if take_left else "No, so the right one goes first.")
            else:
                take_left = j == len(right)
                if take_left:
                    emit(10, local, "right is used up", "Is right used up?", "Yes, so the rest come from left.")
                else:
                    emit(10, local, "left is used up", "Is anything left in left?", "No, so the rest come from right.")
            write = s.take("write")
            t.count("writes")
            if take_left:
                emit(11, local, f"a[{k}] = {left[i]}", f"a[{k}] = left[{i}] = {left[i]}.", write.event)
                shared["a"] = list(write.state["array"])
                emit(12, local, f"i = {i + 1}", f"i = {i + 1}.", "Move along left.")
                local["i"] = i + 1
            else:
                emit(14, local, f"a[{k}] = {right[j]}", f"a[{k}] = right[{j}] = {right[j]}.", write.event)
                shared["a"] = list(write.state["array"])
                emit(15, local, f"j = {j + 1}", f"j = {j + 1}.", "Move along right.")
                local["j"] = j + 1
        merged = s.take("merged")
        emit(9, local, "loop ends", f"Positions {lo}–{hi - 1} are filled.", merged.event)
        t.calls.pop()

    call(0, len(shared["a"]))
    s.take("done")
    s.finished()
    return f"a is sorted: {shared['a']}."


def _quick_sort(steps: list, params: dict, t: _Tracer) -> str:
    s = _Steps(steps)
    shared = {"a": list(params["array"])}

    def emit(line, local, note, lead, rest=""):
        t.at(line, {"a": shared["a"], **local}, note, lead, rest)

    def call(lo: int, hi: int) -> None:
        t.calls.append(f"quick_sort(a, {lo}, {hi})")
        local: dict = {"lo": lo, "hi": hi}
        done = lo >= hi
        emit(2, local, f"{lo} >= {hi}? {_yes(done)}", f"Is lo ≥ hi, {lo} ≥ {hi}?",
             "Yes: one item or none, already in place." if done else f"No, so partition a[{lo}..{hi}].")
        if done:
            emit(3, local, "return", "Return.", "Nothing to sort here.")
            t.calls.pop()
            return
        step = s.take("pivot")
        pivot = step.data["pivot"]
        emit(4, local, f"pivot = {pivot}", f"pivot = a[{hi}] = {pivot}.", step.event)
        local["pivot"] = pivot
        emit(5, local, f"i = {lo}", f"i = {lo}.", "Everything left of i will be smaller than the pivot.")
        local["i"] = lo
        for j in range(lo, hi):
            emit(6, local, f"j = {j}", f"j = {j}.", f"Look at a[{j}] = {shared['a'][j]}.")
            local["j"] = j
            compare = s.take("compare")
            _same("array", shared["a"], compare.state["array"])
            t.count("comparisons")
            x = shared["a"][j]
            smaller = x < pivot
            emit(7, local, f"{x} < {pivot}? {_yes(smaller)}", f"Is a[{j}] = {x} smaller than the pivot {pivot}?",
                 "Yes, so it joins the left part." if smaller else "No, so it stays on the right.")
            if smaller:
                i = local["i"]
                if i != j:
                    swap = s.take("swap")
                    t.count("swaps")
                    emit(8, local, f"a[{i}], a[{j}] = {shared['a'][j]}, {shared['a'][i]}",
                         f"Swap a[{i}] and a[{j}].", swap.event)
                    shared["a"] = list(swap.state["array"])
                else:
                    emit(8, local, f"a[{i}] is a[{j}]", f"Swap a[{i}] and a[{j}].",
                         "They are the same place, so nothing moves.")
                emit(9, local, f"i = {i + 1}", f"i = {i + 1}.", "The left part grows by one.")
                local["i"] = i + 1
        i = local["i"]
        emit(6, local, "loop ends", "Every item has been compared with the pivot.", f"i is {i}, so the pivot goes there.")
        placed = s.take("placed")
        _same("pivot place", i, placed.data["at"])
        emit(10, local, f"a[{i}], a[{hi}] = {pivot}, {shared['a'][i]}", f"Swap the pivot into a[{i}].", placed.event)
        shared["a"] = list(placed.state["array"])
        emit(11, local, f"quick_sort(a, {lo}, {i - 1})", f"Sort a[{lo}..{i - 1}], the smaller values.",
             "This call comes back with them in order.")
        call(lo, i - 1)
        emit(12, local, f"quick_sort(a, {i + 1}, {hi})", f"Sort a[{i + 1}..{hi}], the larger values.",
             "This call comes back with them in order.")
        call(i + 1, hi)
        t.calls.pop()

    call(0, len(shared["a"]) - 1)
    s.take("done")
    s.finished()
    return f"a is sorted: {shared['a']}."


# ── graphs ───────────────────────────────────────────────────────────────────
def _adjacency(params: dict) -> dict[str, list[str]]:
    return GraphEngine._neighbours(engines.start("graph", params))


def _seen(names) -> dict:
    return {"set": sorted(names)}


def _bfs(steps: list, params: dict, t: _Tracer) -> str:
    adj = _adjacency(params)
    s = _Steps(steps)
    start_step = s.take("start")
    start = start_step.data["start"]
    v: dict = {"start": start}
    t.at(2, v, f"order, seen = [], {{{start!r}}}", f"Nothing visited yet; {start!r} counts as seen.", start_step.event)
    order: list = []
    seen = {start}
    queue = deque([start])
    v.update(order=order, seen=_seen(seen))
    t.at(3, v, f"queue = deque([{start!r}])", f"queue = deque([{start!r}]).",
         "The queue holds what to visit next, oldest first.")
    v["queue"] = {"deque": list(queue)}
    while s.peek() == "visit":
        step = s.take("visit")
        t.at(4, v, "queue is not empty", "Is anything in the queue?", f"Yes: {list(queue)}.")
        node = queue.popleft()
        _same("next node", node, step.data["node"])
        t.at(5, v, f"node = {node!r}", f"Take {node!r} from the front.", "First in, first out.")
        v.update(node=node, queue={"deque": list(queue)})
        t.count("visited")
        t.at(6, v, f"order.append({node!r})", f"Visit {node!r}.", step.event)
        order.append(node)
        v["order"] = list(order)
        for nxt in adj[node]:
            t.at(7, v, f"nxt = {nxt!r}", f"Next neighbour of {node!r}: {nxt!r}.", "")
            v["nxt"] = nxt
            new = nxt not in seen
            _same(f"{nxt} discovered", new, nxt in step.data["discovered"])
            t.at(8, v, f"{nxt!r} not in seen? {_yes(new)}", f"Has {nxt!r} been seen?",
                 "No, so queue it." if new else "Yes, so skip it.")
            if new:
                t.at(9, v, f"seen.add({nxt!r})", f"Mark {nxt!r} as seen.", "So it is queued only once.")
                seen.add(nxt)
                v["seen"] = _seen(seen)
                t.at(10, v, f"queue.append({nxt!r})", f"Add {nxt!r} to the back of the queue.", "")
                queue.append(nxt)
                v["queue"] = {"deque": list(queue)}
        _same("queue", list(queue), step.state["frontier"])
        t.at(7, v, "loop ends", f"No more neighbours of {node!r}.", "")
    done = s.take("done")
    t.at(4, v, "queue is empty", "Is anything in the queue?", "No, so every node reachable from the start is visited.")
    t.at(11, v, f"returns {order}", "Return the visit order.", done.event)
    s.finished()
    return f"bfs returned {order}."


def _dfs(steps: list, params: dict, t: _Tracer) -> str:
    adj = _adjacency(params)
    s = _Steps(steps)
    start_step = s.take("start")
    start = start_step.data["start"]
    v: dict = {"start": start}
    t.at(2, v, "order, seen = [], set()", "Nothing visited or seen yet.", start_step.event)
    order: list = []
    seen: set = set()
    v.update(order=order, seen=_seen(seen))
    t.at(3, v, f"stack = [{start!r}]", f"stack = [{start!r}].", "The stack holds what to visit next, newest first.")
    stack = [start]
    v["stack"] = list(stack)

    def pop_one() -> str:
        t.at(4, v, "stack is not empty", "Is anything on the stack?", f"Yes: {stack}.")
        node = stack.pop()
        t.at(5, v, f"node = {node!r}", f"Take {node!r} off the top.", "Last in, first out.")
        v.update(node=node, stack=list(stack))
        return node

    def skip(node: str) -> None:
        t.at(6, v, f"{node!r} in seen? yes", f"Has {node!r} been visited?", "Yes, it was reached another way first.")
        t.at(7, v, "continue", "Skip it.", "Back to the top of the loop.")

    while s.peek() == "visit":
        step = s.take("visit")
        node = pop_one()
        while node in seen:
            skip(node)
            node = pop_one()
        _same("next node", node, step.data["node"])
        t.at(6, v, f"{node!r} in seen? no", f"Has {node!r} been visited?", "No.")
        t.at(8, v, f"seen.add({node!r})", f"Mark {node!r} as seen.", "")
        seen.add(node)
        v["seen"] = _seen(seen)
        t.count("visited")
        t.at(9, v, f"order.append({node!r})", f"Visit {node!r}.", step.event)
        order.append(node)
        v["order"] = list(order)
        for nxt in reversed(adj[node]):
            t.at(10, v, f"nxt = {nxt!r}", f"Next neighbour of {node!r}: {nxt!r}.",
                 "Neighbours go on in reverse, so the first one comes off first.")
            v["nxt"] = nxt
            new = nxt not in seen
            t.at(11, v, f"{nxt!r} not in seen? {_yes(new)}", f"Has {nxt!r} been visited?",
                 "No, so push it." if new else "Yes, so leave it.")
            if new:
                t.at(12, v, f"stack.append({nxt!r})", f"Push {nxt!r}.", "")
                stack.append(nxt)
                v["stack"] = list(stack)
        _same("stack", stack, step.state["frontier"])
        t.at(10, v, "loop ends", f"No more neighbours of {node!r}.", "")
    while stack:
        skip(pop_one())
    done = s.take("done")
    t.at(4, v, "stack is empty", "Is anything on the stack?", "No, so every node reachable from the start is visited.")
    t.at(13, v, f"returns {order}", "Return the visit order.", done.event)
    s.finished()
    return f"dfs returned {order}."


# ── stacks and queues ────────────────────────────────────────────────────────
def _linear(steps: list, params: dict, t: _Tracer) -> str:
    queue = params["kind"] == "queue"
    name = "queue" if queue else "stack"
    items: list = []
    v: dict = {}
    t.at(1, v, f"{name} = {'deque()' if queue else '[]'}", f"Start with an empty {name}.",
         "enqueue adds at the back; dequeue takes from the front." if queue
         else "push and pop work on its top, the end of the list.")
    shown = (lambda: {"deque": list(items)}) if queue else (lambda: list(items))
    for step in steps:
        t.count("calls")
        if step.kind in ("push", "enqueue"):
            value = step.data["value"]
            t.calls[:] = [f"{step.kind}({value!r})"]
            t.at(3, {"value": value, name: shown()}, f"{name}.append({value!r})",
                 f"{step.kind}({value!r}): add it at the {'back' if queue else 'top'}.", step.event)
            items.append(value)
        else:
            t.calls[:] = [f"{step.kind}()"]
            value = items[0] if queue else items[-1]
            t.at(5, {name: shown()}, f"returns {value!r}",
                 f"{step.kind}(): take the {'front' if queue else 'top'} item.", step.event)
            items.pop(0 if queue else -1)
        _same(name, items, step.state["items"])
    t.calls.clear()
    return f"The {name} ends as {shown()['deque'] if queue else items}."


# ── AVL trees ────────────────────────────────────────────────────────────────
def _avl(steps: list, t: _Tracer, start_state: dict) -> tuple[str, list[dict]]:
    s = _Steps(steps)
    trees: list[dict] = []

    def show(state: dict) -> None:
        trees.append({"tree": state["tree"], "balance": state["balance"]})
        t.tree = len(trees) - 1

    def node_ref(key):
        return None if key is None else {"node": key}

    state = start_state
    show(state)
    while s.peek() == "insert":
        step = s.take("insert")
        key, path = step.data["key"], step.data["path"]
        before = state["tree"]
        # Going down: one call per node on the path, each choosing a side.
        for depth, k in enumerate(path):
            t.calls[:] = [f"insert({p}, {key})" for p in path[:depth + 1]]
            local = {"node": node_ref(k), "key": key}
            t.at(2, local, "node is None? no", "Is node empty?", f"No, it holds {k}.")
            left = key < k
            t.at(4, local, f"{key} < {k}? {_yes(left)}", f"Is {key} smaller than {k}?",
                 "Yes, so it goes in the left subtree." if left else "No, so it goes in the right subtree.")
            child = (avl_find(before, k) or {}).get("left" if left else "right")
            ref = child["key"] if child else None
            t.at(5 if left else 7, local, f"insert({ref}, {key})",
                 f"Insert into {k}'s {'left' if left else 'right'} subtree.",
                 "This call comes back with that subtree, the key in it.")
        t.calls[:] = [f"insert({p}, {key})" for p in path] + [f"insert(None, {key})"]
        local = {"node": None, "key": key}
        t.at(2, local, "node is None? yes", "Is node empty?", f"Yes: this is where {key} goes.")
        t.at(3, local, f"returns Node({key})", f"Return Node({key}).", step.event)
        state = step.state
        show(state)
        # Coming back up: each node updates its height and checks its balance,
        # its parent too after it rotates, since the rotation returns to it.
        for depth in reversed(range(len(path))):
            k = path[depth]
            t.calls[:] = [f"insert({p}, {key})" for p in path[:depth + 1]]
            local = {"node": node_ref(k), "key": key}
            here = avl_find(state["tree"], k)
            t.at(8, local, f"height = {avl_height(here)}", f"Update {k}'s height.", f"It is now {avl_height(here)}.")
            hl, hr = avl_height(here["left"]), avl_height(here["right"])
            b = hl - hr
            _same(f"balance of {k}", b, state["balance"][str(k)])
            nxt = s.steps[s.i] if s.peek() == "unbalanced" else None
            out = nxt is not None and nxt.data["node"] == k
            _same(f"{k} out of balance", abs(b) > 1, out)
            unbalanced = s.take("unbalanced") if out else None
            t.at(9, local, f"b = {b}", f"b = height(left) − height(right) = {hl} − {hr} = {b}.",
                 unbalanced.event if unbalanced else f"{k} is in balance.")
            local["b"] = b
            case = unbalanced.data["case"] if unbalanced else None
            lk = here["left"]["key"] if here["left"] else None
            rk = here["right"]["key"] if here["right"] else None
            if b > 1:
                t.at(10, local, f"{key} < {lk}? {_yes(case == 'left-left')}", "Is b > 1, with the key left of node.left?",
                     "Yes: left-left, one right rotation fixes it." if case == "left-left"
                     else "b > 1, but the key went right of the left child.")
            else:
                t.at(10, local, "b > 1? no", "Is b > 1?", "No.")
            if case == "left-left":
                t.at(11, local, "returns rotate_right(node)", f"Rotate right at {k}.", "")
                state = s.take("rotate_right").state
                t.count("rotations")
                show(state)
                continue
            if b < -1:
                t.at(12, local, f"{key} > {rk}? {_yes(case == 'right-right')}", "Is b < −1, with the key right of node.right?",
                     "Yes: right-right, one left rotation fixes it." if case == "right-right"
                     else "b < −1, but the key went left of the right child.")
            else:
                t.at(12, local, "b < -1? no", "Is b < −1?", "No.")
            if case == "right-right":
                t.at(13, local, "returns rotate_left(node)", f"Rotate left at {k}.", "")
                state = s.take("rotate_left").state
                t.count("rotations")
                show(state)
                continue
            t.at(14, local, f"b > 1? {_yes(b > 1)}", "Is b > 1?",
                 "Yes: left-right, so two rotations." if b > 1 else "No.")
            if case == "left-right":
                first = s.take("rotate_left")
                t.at(15, local, f"node.left = rotate_left({lk})", f"Rotate left at {lk} first.", first.event)
                t.count("rotations")
                state = first.state
                show(state)
                second = s.take("rotate_right")
                t.at(16, local, "returns rotate_right(node)", f"Then rotate right at {k}.", second.event)
                t.count("rotations")
                state = second.state
                show(state)
                continue
            t.at(17, local, f"b < -1? {_yes(b < -1)}", "Is b < −1?",
                 "Yes: right-left, so two rotations." if b < -1 else "No.")
            if case == "right-left":
                first = s.take("rotate_right")
                t.at(18, local, f"node.right = rotate_right({rk})", f"Rotate right at {rk} first.", first.event)
                t.count("rotations")
                state = first.state
                show(state)
                second = s.take("rotate_left")
                t.at(19, local, "returns rotate_left(node)", f"Then rotate left at {k}.", second.event)
                t.count("rotations")
                state = second.state
                show(state)
                continue
            t.at(20, local, f"returns Node({k})", f"Return {k}.", "Its subtree is in balance.")
    t.calls.clear()
    s.finished()
    keys = sorted(int(k) for k in state["balance"])
    return f"The tree holds {keys}, every node in balance.", trees


# ── input ────────────────────────────────────────────────────────────────────
def _number(text: str):
    """A typed number as the engines take it; anything else stays as typed,
    so the engine's own message says what's wrong with it."""
    try:
        return int(text)
    except ValueError:
        pass
    try:
        value = float(text)
    except ValueError:
        return text
    return value if value == value and abs(value) != float("inf") else text


def _words(text: str) -> list[str]:
    return [w for w in _SPLIT.split(text.strip()) if w]


class _InputError(ValueError):
    pass


def _ops(program: Program, text: str, params: dict) -> tuple[list[tuple[str, dict]], dict]:
    """The engine ops (and params) the learner's text asks for."""
    if program.engine == "search":
        words = _words(text)
        if not words:
            raise _InputError("Type a number to search for.")
        if len(words) > 1:
            raise _InputError("Search for one number at a time.")
        return [("binary_search", {"target": _number(words[0])})], params
    if program.engine == "sorting":
        words = _words(text)
        if not words:
            raise _InputError("Type some numbers to sort, like 5, 2, 9.")
        if len(words) > MAX_SORT:
            raise _InputError(f"The lab sorts up to {MAX_SORT} numbers at a time.")
        algorithm = program.key.split("_")[0]
        return [("sort", {"algorithm": algorithm})], {"array": [_number(w) for w in words]}
    if program.engine == "graph":
        start = text.strip()
        if not start:
            raise _InputError("Type the node to start at.")
        return [(program.key, {"start": start})], params
    if program.engine == "linear":
        verbs = ("enqueue", "dequeue") if params.get("kind") == "queue" else ("push", "pop")
        ops = []
        for part in (p.strip() for p in text.split(",")):
            if not part:
                continue
            word, _, value = part.partition(" ")
            word = word.lower()
            if word in ("push", "enqueue"):
                value = value.strip()
                if not value:
                    raise _InputError(f"{word} needs a value, like {word} 3.")
                if len(value) > 12:
                    raise _InputError("Keep each value to 12 characters.")
                ops.append((word, {"value": _number(value)}))
            elif word in ("pop", "dequeue"):
                if value.strip():
                    raise _InputError(f"{word} takes no value.")
                ops.append((word, {}))
            else:
                raise _InputError(f"Use {verbs[0]} and {verbs[1]}, like: {verbs[0]} 3, {verbs[0]} 5, {verbs[1]}")
        if not ops:
            raise _InputError(f"Type some calls, like: {verbs[0]} 3, {verbs[0]} 5, {verbs[1]}")
        if len(ops) > MAX_CALLS:
            raise _InputError(f"The lab runs up to {MAX_CALLS} calls at a time.")
        return ops, {"kind": params.get("kind", "stack")}
    words = _words(text)
    if not words:
        raise _InputError("Type the keys to insert, like 30, 20, 10.")
    if len(words) > MAX_INSERTS:
        raise _InputError(f"The lab inserts up to {MAX_INSERTS} keys at a time.")
    return [("insert", {"key": _number(w)}) for w in words], params


def _clean_params(program: Program, params: dict | None) -> dict:
    """A lesson's params for this program's engine, within what the lab draws."""
    merged = dict(program.default_params)
    for k, value in (params or {}).items():
        merged[k] = value
    if program.engine == "search":
        array = merged.get("array")
        if isinstance(array, list) and len(array) > MAX_ARRAY:
            raise _InputError(f"The lab searches arrays of up to {MAX_ARRAY} items.")
        return {"array": array}
    if program.engine == "graph":
        nodes, edges = merged.get("nodes"), merged.get("edges")
        if isinstance(nodes, list) and len(nodes) > MAX_NODES:
            raise _InputError(f"The lab walks graphs of up to {MAX_NODES} nodes.")
        if isinstance(edges, list) and len(edges) > MAX_EDGES:
            raise _InputError(f"The lab walks graphs of up to {MAX_EDGES} edges.")
        return {k: merged[k] for k in ("nodes", "edges", "directed") if k in merged}
    if program.engine == "linear":
        return {"kind": "queue" if program.key == "queue" else "stack"}
    if program.engine == "avl":
        keys = merged.get("keys") or []
        if isinstance(keys, list) and len(keys) > MAX_TREE:
            raise _InputError(f"The lab starts from trees of up to {MAX_TREE} keys.")
        return {"keys": keys}
    return {}


# ── checks ───────────────────────────────────────────────────────────────────
def _final(steps: list) -> dict:
    return steps[-1].state


def _cases(program: Program, params: dict, input_text: str) -> list[dict]:
    """A few inputs worth trying, each with whether the engine's answer agrees
    with plain Python's: what the board calls its tests."""
    out: list[dict] = []

    def check(name: str, text: str, agrees) -> None:
        try:
            ops, run_params = _ops(program, text, params)
        except _InputError:
            return
        steps = engines.run(program.engine, ops, **run_params)
        ok = not isinstance(steps, engines.EngineError) and bool(agrees(steps, ops, run_params))
        out.append({"name": name, "input": text, "ok": ok})

    if program.engine == "search":
        a = params.get("array") or []
        if not a:
            return out

        def found(steps, ops, _p):
            target = ops[0][1]["target"]
            last = steps[-1]
            if last.kind == "found":
                return a[last.data["index"]] == target
            return target not in a

        check("target in the middle", str(a[len(a) // 2]), found)
        check("first element", str(a[0]), found)
        check("last element", str(a[-1]), found)
        missing = next((x for x in range(min(a) - 1, max(a) + 2) if x not in a), None)
        if missing is not None:
            check("missing → None", str(missing), found)
    elif program.engine == "sorting":
        words = _words(input_text)
        numbers = [_number(w) for w in words]
        if not numbers or not all(isinstance(x, (int, float)) for x in numbers):
            return out

        def sorted_ok(steps, _ops, run_params):
            return _final(steps)["array"] == sorted(run_params["array"])

        as_text = lambda xs: ", ".join(str(x) for x in xs)  # noqa: E731
        check("your numbers", input_text, sorted_ok)
        check("already sorted", as_text(sorted(numbers)), sorted_ok)
        check("reversed", as_text(sorted(numbers, reverse=True)), sorted_ok)
        if len(numbers) > 1:
            check("with a repeat", as_text(numbers + [numbers[0]])
                  if len(numbers) < MAX_SORT else as_text(numbers[:-1] + [numbers[0]]), sorted_ok)
    elif program.engine == "graph":
        try:
            adj = _adjacency(params)
        except (TypeError, KeyError):
            return out

        def walk(start: str) -> list[str]:
            # A second, plain traversal to hold the engine's against.
            order, seen, todo = [], set(), deque([start]) if program.key == "bfs" else [start]
            if program.key == "bfs":
                seen.add(start)
                while todo:
                    node = todo.popleft()
                    order.append(node)
                    for n in adj[node]:
                        if n not in seen:
                            seen.add(n)
                            todo.append(n)
                return order
            while todo:
                node = todo.pop()
                if node in seen:
                    continue
                seen.add(node)
                order.append(node)
                todo.extend(n for n in reversed(adj[node]) if n not in seen)
            return order

        for node in list(adj)[:4]:
            check(f"from {node}", node, lambda steps, ops, _p: _final(steps)["order"] == walk(ops[0][1]["start"]))
    elif program.engine == "linear":
        queue = program.key == "queue"
        add, take = ("enqueue", "dequeue") if queue else ("push", "pop")

        def same_as_list(steps, ops, _p):
            items: list = []
            for op, args in ops:
                if op == add:
                    items.append(args["value"])
                else:
                    items.pop(0 if queue else -1)
            return _final(steps)["items"] == items

        check(f"{add} then {take}", f"{add} 1, {take}", same_as_list)
        check(f"{'first in, first out' if queue else 'last in, first out'}",
              f"{add} 1, {add} 2, {add} 3, {take}, {take}", same_as_list)
        # This one holds when the engine refuses: there is nothing to take.
        refused = engines.run(program.engine, [(take, {})], kind=params["kind"])
        out.append({"name": f"{take} from empty → error", "input": take,
                    "ok": isinstance(refused, engines.EngineError)})
    else:
        def balanced(steps, _ops, _p):
            state = _final(steps)
            keys = []

            def inorder(n):
                if n is not None:
                    inorder(n["left"])
                    keys.append(n["key"])
                    inorder(n["right"])
            inorder(state["tree"])
            return keys == sorted(keys) and all(abs(b) <= 1 for b in state["balance"].values())

        for name, text in (("left-left", "30, 20, 10"), ("right-right", "10, 20, 30"),
                           ("left-right", "30, 10, 20"), ("right-left", "10, 30, 20")):
            check(name, text, balanced)
    return out


# ── the trace ────────────────────────────────────────────────────────────────
_WALKS = {"binary_search": _binary_search, "insertion_sort": _insertion_sort, "merge_sort": _merge_sort,
          "quick_sort": _quick_sort, "bfs": _bfs, "dfs": _dfs, "stack": _linear, "queue": _linear}


def trace(key: str, params: dict | None = None, input_text: str | None = None) -> dict:
    """Run `key`'s engine on the learner's input and walk its code, frame by
    frame. Problems with the input come back as `{"error": ...}`."""
    program = PROGRAMS.get(key)
    if program is None:
        return {"error": f"There is no program {key!r} in the lab. It has: {', '.join(PROGRAMS)}."}
    text = program.default_input if input_text is None else str(input_text)
    head = {"program": program.key, "engine": program.engine, "file": program.file, "title": program.title,
            "input_label": program.input_label, "input": text, "variables": list(program.variables)}
    try:
        clean = _clean_params(program, params if isinstance(params, dict) else None)
        start = engines.start(program.engine, clean)
        if isinstance(start, engines.EngineError):
            return {**head, "error": start.message}
        ops, run_params = _ops(program, text, clean)
    except _InputError as exc:
        return {**head, "error": str(exc)}
    steps = engines.run(program.engine, ops, **run_params)
    if isinstance(steps, engines.EngineError):
        return {**head, "params": run_params, "error": steps.message}
    tracer = _Tracer(program.counts)
    extra: dict = {}
    try:
        if program.engine == "avl":
            result, extra["trees"] = _avl(steps, tracer, engines.start("avl", run_params))
        else:
            result = _WALKS[program.key](steps, run_params, tracer)
    except _TooLong:
        return {**head, "params": run_params, "error": "That makes a trace too long to step through. Try fewer items."}
    except _Mismatch as exc:
        log.error("lab trace for %s doesn't fit its code: %s", key, exc)
        return {**head, "params": run_params,
                "error": "This trace doesn't line up with the code, which is a bug in Primnox. Try another input."}
    last = tracer.frames[-1]["vars"] if tracer.frames else {}
    tracer.at(None, last, "", "Finished.", result)
    if program.engine == "graph":
        graph = engines.start("graph", run_params)
        extra["graph"] = {k: graph[k] for k in ("nodes", "edges", "directed")}
    return {**head, "params": run_params, "frames": tracer.frames, "result": result,
            "cases": _cases(program, run_params, text), "error": None, **extra}
