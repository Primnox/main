"""The Code lab: every trace is the code it shows, run for real.

Each program's lines are read from the front end's codeSnippets.ts, the file
the lab draws, and run as Python under `sys.settrace`. The lab's frames must
name the same lines in the same order, with the same variables, as that run:
the engine's values walked through the code are what the code computes.
"""
from __future__ import annotations

import copy
import random
import re
import sys
from collections import deque
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.study import lab, lab_routes

SNIPPETS = Path(__file__).resolve().parents[2] / "frontend/src/app/views/study/codeSnippets.ts"
_BLOCK = re.compile(r"const \w+: Snippet = \{\n(.*?)\n\};", re.S)
_STRING = re.compile(r"'((?:[^'\\]|\\.)*)'")


def _snippets() -> dict[str, list[str]]:
    out = {}
    for block in _BLOCK.findall(SNIPPETS.read_text(encoding="utf-8")):
        key = re.search(r"key: '([^']+)'", block).group(1)
        body = re.search(r"lines: \[\n(.*?)\n  \],", block, re.S).group(1)
        out[key] = [_STRING.search(line).group(1) for line in body.splitlines()]
    return out


CODE = _snippets()


# ── running the snippet for real ─────────────────────────────────────────────
def _value(x):
    """A local as the lab writes it: sets and deques tagged, nodes by key."""
    if isinstance(x, deque):
        return {"deque": list(x)}
    if isinstance(x, set):
        return {"set": sorted(x)}
    if isinstance(x, list):
        return copy.deepcopy(x)
    if hasattr(x, "key") and hasattr(x, "left"):
        return {"node": x.key}
    return x


class _Node:
    def __init__(self, key):
        self.key, self.left, self.right, self.height = key, None, None, 1


def _height(n):
    return n.height if n else 0


def _update_height(n):
    n.height = 1 + max(_height(n.left), _height(n.right))


def _rotate_right(y):
    x = y.left
    y.left, x.right = x.right, y
    _update_height(y)
    _update_height(x)
    return x


def _rotate_left(x):
    y = x.right
    x.right, y.left = y.left, x
    _update_height(x)
    _update_height(y)
    return y


def _run(program: str, params: dict, text: str) -> list[tuple[int, dict]]:
    """(line, variables) for every line the snippet executes, variables taken
    just before the line runs, as a debugger shows them."""
    source = "\n".join(CODE[program]) + "\n"
    names = lab.PROGRAMS[program].variables + ("a",)
    g: dict = {"deque": deque, "Node": _Node, "height": _height, "update_height": _update_height,
               "rotate_right": _rotate_right, "rotate_left": _rotate_left}
    events: list[tuple[int, dict]] = []
    tracing = {"on": False}
    module_name = "stack" if program == "stack" else "queue" if program == "queue" else None

    def tracer(frame, event, _arg):
        if frame.f_code.co_filename != "<lab>":
            return None
        if event == "line" and tracing["on"]:
            if frame.f_code.co_name == "<module>" and frame.f_lineno != 1:
                return tracer  # the `def` lines that define push and pop
            local = {k: _value(v) for k, v in frame.f_locals.items() if k in names}
            if module_name in frame.f_globals:
                local[module_name] = _value(frame.f_globals[module_name])
            events.append((frame.f_lineno, local))
        return tracer

    code = compile(source, "<lab>", "exec")
    ops, run_params = lab._ops(lab.PROGRAMS[program], text, lab._clean_params(lab.PROGRAMS[program], params))
    sys.settrace(tracer)
    try:
        if module_name:
            tracing["on"] = True
            exec(code, g)
            for op, args in ops:
                g[op](*args.values())
            return events
        exec(code, g)
        if program == "binary_search":
            tracing["on"] = True
            g["binary_search"](list(run_params["array"]), ops[0][1]["target"])
        elif program == "insertion_sort":
            tracing["on"] = True
            g["insertion_sort"](list(run_params["array"]))
        elif program == "merge_sort":
            a = list(run_params["array"])
            tracing["on"] = True
            g["merge_sort"](a, 0, len(a))
        elif program == "quick_sort":
            a = list(run_params["array"])
            tracing["on"] = True
            g["quick_sort"](a, 0, len(a) - 1)
        elif program in ("bfs", "dfs"):
            graph = lab._adjacency(run_params)
            tracing["on"] = True
            g[program](graph, ops[0][1]["start"])
        elif program == "avl_insert":
            root = None
            for key in run_params["keys"]:
                root = g["insert"](root, key)
            tracing["on"] = True
            for _op, args in ops:
                root = g["insert"](root, args["key"])
        return events
    finally:
        sys.settrace(None)


def _assert_same(program: str, params: dict, text: str) -> dict:
    out = lab.trace(program, params, text)
    assert out["error"] is None, out["error"]
    ours = [(f["line"], f["vars"]) for f in out["frames"] if f["line"] is not None]
    real = _run(program, params, text)
    assert [line for line, _ in ours] == [line for line, _ in real], f"{program} {text!r}: lines differ"
    for n, ((line, mine), (_, theirs)) in enumerate(zip(ours, real)):
        for name in set(mine) | set(theirs):
            assert mine.get(name) == theirs.get(name), (
                f"{program} {text!r} frame {n} (line {line}): {name} is {mine.get(name)!r} in the lab, "
                f"{theirs.get(name)!r} when run")
    return out


# ── the snippets and the programs agree ──────────────────────────────────────
def test_every_program_has_its_code_and_every_snippet_a_program():
    assert set(CODE) == set(lab.PROGRAMS)


def test_frames_name_lines_that_exist():
    for key in lab.PROGRAMS:
        out = lab.trace(key)
        assert out["error"] is None, (key, out["error"])
        assert out["frames"][-1]["line"] is None  # the finished state
        for f in out["frames"][:-1]:
            assert 1 <= f["line"] <= len(CODE[key])
            assert f["lead"]


# ── each program, traced and run ─────────────────────────────────────────────
ARRAY = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]


@pytest.mark.parametrize("target", ARRAY + [1, 3, 24, 100])
def test_binary_search_matches_the_code(target):
    _assert_same("binary_search", {"array": ARRAY}, str(target))


@pytest.mark.parametrize("array", [[], [7], [4, 9], [1, 1, 2, 3, 3]])
def test_binary_search_edges_match_the_code(array):
    for target in sorted(set(array)) + [0, 10]:
        _assert_same("binary_search", {"array": array}, str(target))


def _arrays():
    rng = random.Random(7)
    fixed = [[], [1], [2, 1], [3, 3, 1], [5, 2, 9, 1, 6], [1, 2, 3, 4], [4, 3, 2, 1], [2.5, -1, 0, 2.5]]
    return fixed + [[rng.randint(-20, 40) for _ in range(rng.randint(2, 12))] for _ in range(12)]


@pytest.mark.parametrize("program", ["insertion_sort", "merge_sort", "quick_sort"])
def test_sorts_match_the_code(program):
    for array in _arrays():
        text = ", ".join(str(x) for x in array) or "0"
        if not array:
            # An empty box is an input error; an empty array comes from a lesson.
            continue
        out = _assert_same(program, {}, text)
        assert out["frames"][-1]["vars"]["a"] == sorted(array)


GRAPHS = [
    {"nodes": ["a", "b", "c", "d", "e", "f"],
     "edges": [["a", "b"], ["a", "c"], ["b", "d"], ["c", "d"], ["c", "e"], ["d", "f"]]},
    {"nodes": ["s", "t", "u", "v", "w"], "edges": [["s", "t"], ["t", "u"], ["u", "s"], ["v", "w"]]},
    {"nodes": ["1", "2", "3", "4"], "edges": [["1", "2"], ["2", "3"], ["3", "1"], ["3", "4"]], "directed": True},
    {"nodes": ["x"], "edges": []},
]


@pytest.mark.parametrize("program", ["bfs", "dfs"])
def test_traversals_match_the_code(program):
    for graph in GRAPHS:
        for start in graph["nodes"]:
            _assert_same(program, graph, start)


@pytest.mark.parametrize("program,text", [
    ("stack", "push 3, push 8, push 5, pop, push 1, pop"),
    ("stack", "push a, pop, push b, push c, pop, pop"),
    ("queue", "enqueue 3, enqueue 8, enqueue 5, dequeue, enqueue 1, dequeue"),
    ("queue", "enqueue x, dequeue, enqueue 2"),
])
def test_stacks_and_queues_match_the_code(program, text):
    _assert_same(program, {}, text)


@pytest.mark.parametrize("keys,text", [
    ([], "30, 20, 10, 25, 28, 40"),
    ([], "30, 20, 10"), ([], "10, 20, 30"), ([], "30, 10, 20"), ([], "10, 30, 20"),
    ([50, 30, 70], "20, 40, 60, 80, 10"),
    ([8], "4, 12, 2, 6, 1"),
])
def test_avl_insert_matches_the_code(keys, text):
    _assert_same("avl_insert", {"keys": keys}, text)


def test_avl_insert_random_sequences_match_the_code():
    rng = random.Random(11)
    for _ in range(15):
        keys = rng.sample(range(1, 60), rng.randint(0, 6))
        inserts = rng.sample([k for k in range(1, 60) if k not in keys], rng.randint(1, 8))
        _assert_same("avl_insert", {"keys": keys}, ", ".join(map(str, inserts)))


def test_avl_rotations_are_counted_and_trees_drawn():
    out = lab.trace("avl_insert", {"keys": []}, "30, 10, 20")
    assert out["frames"][-1]["counts"] == {"rotations": 2}
    last_tree = out["trees"][out["frames"][-1]["tree"]]
    assert last_tree["tree"]["key"] == 20


# ── what the panels show ─────────────────────────────────────────────────────
def test_binary_search_frames_carry_the_boards_story():
    out = lab.trace("binary_search", {"array": ARRAY}, "23")
    # The board's moment: line 5, comparing 56 with 23, two comparisons in.
    frame = next(f for f in out["frames"] if f["line"] == 5 and f["vars"].get("mid") == 7)
    assert frame["note"] == "56 == 23? no"
    assert frame["lead"] == "Is a[7] = 56 equal to 23?"
    assert "Next, hi moves to 6." in frame["rest"]
    assert frame["counts"] == {"comparisons": 2}
    assert out["result"] == "binary_search returned 5: a[5] is 23."
    assert [c["name"] for c in out["cases"]] == ["target in the middle", "first element", "last element", "missing → None"]
    assert all(c["ok"] for c in out["cases"])


def test_recursive_programs_show_their_calls():
    out = lab.trace("merge_sort", None, "4, 1, 3")
    depths = {len(f["calls"]) for f in out["frames"]}
    assert max(depths) == 3
    assert out["frames"][0]["calls"] == ["merge_sort(a, 0, 3)"]


def test_a_lessons_graph_is_returned_for_drawing():
    out = lab.trace("bfs", GRAPHS[1], "s")
    assert out["graph"] == {"nodes": ["s", "t", "u", "v", "w"],
                            "edges": [["s", "t"], ["t", "u"], ["u", "s"], ["v", "w"]], "directed": False}


# ── input the engines refuse ─────────────────────────────────────────────────
@pytest.mark.parametrize("program,params,text,message", [
    ("binary_search", None, "abc", "The target must be a number, like 23; got 'abc'."),
    ("binary_search", None, "", "Type a number to search for."),
    ("binary_search", None, "3 4", "Search for one number at a time."),
    ("binary_search", {"array": [9, 3, 1]}, "3", "Binary search needs a sorted array. Sort it first."),
    ("binary_search", {"array": list(range(40))}, "3", "The lab searches arrays of up to 16 items."),
    ("insertion_sort", None, "3, x, 1", "Sorting works on numbers; the array has something else in it."),
    ("merge_sort", None, ", ".join(["1"] * 13), "The lab sorts up to 12 numbers at a time."),
    ("bfs", None, "z", "z is not a node in this graph."),
    ("dfs", {"nodes": ["a", "a"], "edges": []}, "a", "Node names must be unique; a appears twice."),
    ("stack", None, "pop", "The stack is empty, so there is nothing to pop."),
    ("stack", None, "jump 3", "Use push and pop, like: push 3, push 5, pop"),
    ("queue", None, "push 3", "A queue uses enqueue and dequeue, not push."),
    ("avl_insert", None, "30, 20, 20", "20 is already in the tree. AVL trees keep each key once."),
    ("avl_insert", None, "3.5", "Keys must be whole numbers; got 3.5."),
    ("avl_insert", {"keys": "nope"}, "1", "keys must be a list of whole numbers; got 'nope'."),
    ("nonsense", None, "1", None),
])
def test_bad_input_is_a_plain_error(program, params, text, message):
    out = lab.trace(program, params, text)
    assert out["error"]
    assert "frames" not in out
    if message:
        assert out["error"] == message
    else:
        assert out["error"].startswith("There is no program 'nonsense' in the lab.")


# ── over HTTP ────────────────────────────────────────────────────────────────
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(lab_routes.router)
    return TestClient(app)


def test_trace_route(client):
    ok = client.post("/lab/trace", json={"program": "binary_search", "params": {"array": [1, 3, 5]}, "input": "5"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["error"] is None and body["file"] == "binary_search.py" and body["input_label"] == "Search for"
    assert body["frames"][-1]["lead"] == "Finished."

    refused = client.post("/lab/trace", json={"program": "binary_search", "input": "seven"})
    assert refused.status_code == 200
    assert refused.json()["error"] == "The target must be a number, like 23; got 'seven'."

    default = client.post("/lab/trace", json={"program": "dfs"})
    assert default.json()["input"] == "a" and default.json()["error"] is None

    assert client.post("/lab/trace", json={"program": "stack", "input": "x" * 401}).status_code == 422
