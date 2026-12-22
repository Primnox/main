"""Simulate: the lesson's engine with the learner's own settings.

What it counts and calls a goal reached is a claim about how the thing
behaves, so the goals are checked by reaching them, and by their being
reachable from the settings the screen offers.
"""
from __future__ import annotations

import itertools

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from primnox2.study import lessons, routes, simulate


def lesson_on(name, ops, **params):
    return {"name": name, "params": params, "ops": [{"op": op, "args": args} for op, args in ops]}


AVL = lesson_on("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
SORT = lesson_on("sorting", [("sort", {"algorithm": "insertion"})], array=[5, 2, 9, 1])
SEARCH = lesson_on("search", [("binary_search", {"target": 23})], array=[2, 5, 8, 12, 16, 23, 38])
STACK = lesson_on("linear", [("push", {"value": "A"}), ("push", {"value": "B"})], kind="stack")
GRAPH = lesson_on("graph", [("bfs", {"start": "a"})], nodes=list("abcdef"),
                  edges=[["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"], ["e", "f"]])
CURVE = lesson_on("maths", [("plot", {"from": -2, "to": 7})], expression="x^2 - 5x + 6")
LEAF = lesson_on("diagram", [("add", {"id": i, "label": l}) for i, l in
                             (("light", "Light"), ("water", "Water"), ("leaf", "Chloroplast"), ("sugar", "Glucose"))]
                 + [("connect", {"from": a, "to": b}) for a, b in (("light", "leaf"), ("water", "leaf"), ("leaf", "sugar"))])


def goals(out):
    return {g["id"]: g["done"] for g in out["goals"]}


def counts(out):
    return {c["label"]: c["value"] for c in out["counts"]}


def tried(engine, **inputs):
    return simulate.run(engine, inputs)


# ── every engine ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("engine", [AVL, SORT, SEARCH, STACK, GRAPH, CURVE, LEAF], ids=lambda e: e["name"])
def test_it_starts_from_the_lessons_own_example_with_nothing_reached(engine):
    out = simulate.run(engine)
    assert out["engine"] == engine["name"] and out["frames"] and out["frames"][-1]["frame"]["objects"]
    assert out["goals"] and not any(g["done"] for g in out["goals"])
    assert simulate.run(engine, out["inputs"]) == out, "its own settings sent back change nothing"


@pytest.mark.parametrize("engine, bad", [
    (AVL, {"ops": [["insert", 5], ["insert", 5]]}), (AVL, {"ops": [["delete", 5]]}), (AVL, {"ops": [["insert", 2.5]]}),
    (AVL, {"ops": [["insert", 10 ** 9]]}), (AVL, {"ops": [["insert", k] for k in range(41)]}), (AVL, {"ops": "x"}),
    (AVL, {"ops": [["insert"]]}), (SORT, {"array": []}), (SORT, {"array": list(range(13))}), (SORT, {"array": ["a"]}),
    (SORT, {"algorithm": "bogo"}), (SORT, {"array": [float("nan")]}), (SEARCH, {"array": [3, 1, 2]}),
    (SEARCH, {"target": None}), (STACK, {"ops": [["pop", None]]}), (STACK, {"ops": [["push", "  "]]}),
    (STACK, {"ops": [["enqueue", "A"]]}), (GRAPH, {"nodes": []}), (GRAPH, {"edges": [["a", "z"]]}),
    (GRAPH, {"nodes": ["a", "a"]}), (GRAPH, {"edges": 4}), (CURVE, {"expression": "2 + 2"}), (CURVE, {"stretch": 0}),
    (CURVE, {"up": 99}), (CURVE, {"expression": "import os"}), (LEAF, {"removed": None}),
])
def test_what_cannot_be_tried_is_said_in_a_sentence(engine, bad):
    with pytest.raises(simulate.SimulateError) as said:
        tried(engine, **bad)
    assert str(said.value)[0].isupper() or str(said.value)[0].isdigit()
    assert str(said.value).endswith(".") and "Traceback" not in str(said.value)


def test_lessons_with_nothing_to_run_have_none():
    assert simulate.available(None) is None
    assert simulate.available(lesson_on("sequence", [], actors=["a", "b"])) is None
    assert simulate.available(lesson_on("maths", [], expression="2 + 3*4")) is None
    assert simulate.available(lesson_on("diagram", [("add", {"id": "a", "label": "A"})])) is None
    assert simulate.available(lesson_on("maths", [], expression="2x + 3 = 11")) == "maths"
    with pytest.raises(simulate.SimulateError):
        simulate.run(None)


# ── trees ────────────────────────────────────────────────────────────────────
def test_a_tree_plays_only_the_latest_change_and_says_what_balancing_saves():
    out = tried(AVL, ops=[["insert", k] for k in (1, 2, 3, 4, 5)])
    assert [f["frame"]["kind"] for f in out["frames"]][:2] == ["", "insert"]
    assert "Insert 5." in out["frames"][1]["event"]
    assert counts(out) == {"Keys": "5", "Levels": "3", "Rotations": "2", "Levels without balancing": "5"}
    plain = tried(AVL, ops=[["insert", k] for k in (1, 2, 3, 4, 5)], balanced=False)
    assert goals(plain)["chain"] and counts(plain)["Levels with balancing"] == "3" and "Rotations" not in counts(plain)


def test_tree_goals():
    assert goals(tried(AVL, ops=[["insert", k] for k in (30, 10, 20)]))["double"]
    assert goals(tried(AVL, ops=[["insert", k] for k in (4, 2, 5, 1)] + [["delete", 5]]))["delete"]
    assert goals(tried(AVL, ops=[["insert", k] for k in (4, 2, 6, 1, 3, 5, 7)]))["full"]
    shown = lesson_on("avl", [("insert", {"key": k}) for k in (30, 10, 20)])
    assert "double" not in goals(simulate.run(shown)), "the lesson has done that one"


def test_an_empty_tree_can_be_started_from():
    assert tried(AVL, ops=[])["frames"] == []


# ── sorting and searching ────────────────────────────────────────────────────
def test_every_sort_is_counted_on_the_same_list():
    out = tried(SORT, array=[1, 2, 3, 4, 5, 6], algorithm="quick")
    table = {r["label"]: r["values"] for r in out["table"]}
    # Merge: two threes at 2 comparisons each, then 3 to put the halves together.
    assert table["Insertion sort"] == [5, 0] and table["Bubble sort"] == [5, 0]
    assert table["Selection sort"][0] == 15 and table["Quick sort"][0] == 15 and table["Merge sort"][0] == 7
    assert [r["label"] for r in out["table"] if r["now"]] == ["Quick sort"]
    assert goals(out) == {"insertion-best": True, "insertion-worst": False, "quick-worst": True, "upset": True}


def test_quick_sort_counts_its_pivots_moves():
    # By hand: 1 to the front, then the pivots 2, 3 and 5 into place; 8 is already there.
    out = tried(SORT, array=[6, 3, 8, 1, 5, 2], algorithm="quick")
    assert counts(out) == {"Comparisons": "11", "Moves": "4"}
    assert {r["label"]: r["values"][1] for r in out["table"]} == {
        "Insertion sort": 10, "Bubble sort": 10, "Selection sort": 4, "Merge sort": 16, "Quick sort": 4}
    assert counts(tried(SORT, array=[1, 2, 3], algorithm="quick"))["Moves"] == "0"


@pytest.mark.parametrize("algorithm, numbers", [
    ("insertion", [6, 5, 4, 3, 2, 1]), ("bubble", [6, 5, 4, 3, 2, 1]), ("selection", [1, 2, 3, 4, 5, 6]),
    ("merge", [1, 2, 3, 4, 5, 6, 7, 8]), ("quick", [1, 2, 3, 4, 5, 6]),
])
def test_each_sorts_own_goal_can_be_reached(algorithm, numbers):
    lesson = lesson_on("sorting", [("sort", {"algorithm": algorithm})], array=[3, 1, 2])
    own = {k: v for k, v in goals(tried(lesson, array=numbers)).items() if k.startswith(algorithm)}
    assert any(own.values()), own


def test_search_goals():
    a = [1, 3, 5, 7, 9, 11, 13, 15]
    assert goals(tried(SEARCH, array=a, target=7))["first"]
    assert goals(tried(SEARCH, array=a, target=15))["slow"]
    assert goals(tried(SEARCH, array=a, target=8))["missing"]
    quick = tried(SEARCH, array=a, target=1)
    assert goals(quick)["linear"] and counts(quick) == {"Looks": "3", "Looking one by one": "1"}


def test_a_long_lesson_list_is_cut_around_what_it_looks_for():
    long = lesson_on("search", [("binary_search", {"target": 90})], array=list(range(0, 100, 3)))
    inputs = simulate.run(long)["inputs"]
    assert len(inputs["array"]) == simulate.MAX_LIST and 90 in inputs["array"]


# ── stacks, queues and graphs ────────────────────────────────────────────────
def test_stack_and_queue_goals():
    push, pop = [["push", v] for v in "ABC"], [["pop", None]] * 3
    out = tried(STACK, ops=push + pop)
    assert goals(out) == {"reverse": True, "order": False} and counts(out) == {"Out of the stack": "C, B, A"}
    assert goals(tried(STACK, ops=[o for p in zip(push, pop) for o in p]))["order"]
    both = lesson_on("linear", [("add", {"value": "A"}), ("add", {"value": "B"})], kind="both")
    assert goals(tried(both, ops=[["add", "A"], ["remove", None]]))["same"]
    out = tried(both, ops=[["add", v] for v in "ABC"] + [["remove", None]] * 3)
    assert goals(out) == {"reverse": True, "order": True, "same": True}


def test_graph_goals_and_a_better_start_is_hinted_at():
    out = simulate.run(GRAPH)
    assert counts(out) == {"Order": "a, b, c, d, e, f", "Reached": "6 of 6", "Farthest": "3 steps away"}
    cut = tried(GRAPH, edges=[["a", "b"], ["b", "d"], ["c", "e"], ["e", "f"]])
    assert goals(cut)["cut"] and counts(cut)["Reached"] == "3 of 6"
    assert goals(tried(GRAPH, edges=[["a", n] for n in "bcdef"])) == {"same": True, "cut": False, "ring": True}
    assert tried(GRAPH, start="f")["note"] == "From another start, nothing is more than 3 steps away."
    assert tried(GRAPH, start="gone")["inputs"]["start"] == "a", "a start that was taken out moves to the first node"


# ── functions ────────────────────────────────────────────────────────────────
def test_a_curve_is_moved_and_says_where_it_crosses():
    out = simulate.run(CURVE)
    assert counts(out)["Crosses the x-axis"] == "(2, 0), (3, 0)"
    assert goals(tried(CURVE, up=1))["none"]
    assert goals(tried(CURVE, stretch=-1))["flip"]
    assert goals(tried(CURVE, up=-6))["origin"]


def test_a_goal_the_sliders_cannot_reach_is_not_set():
    # The turning point of x^2 - 5x + 6 is at -0.25, between the slider's halves.
    assert "touch" not in goals(simulate.run(CURVE))
    even = lesson_on("maths", [("plot", {})], expression="x^2 - 4x + 3")
    assert goals(tried(even, up=1))["touch"]
    assert goals(tried(even, up=1, right=-2))["tip"]


@pytest.mark.parametrize("text", ["sin(x)", "exp(x)", "1/x", "2x + 1", "x^3 - 3x", "y = x^2", "x^2 = 9"])
def test_any_one_letter_function_can_be_moved(text):
    lesson = lesson_on("maths", [], expression=text)
    for stretch, right, up in itertools.product((-1.5, 1), (0, 2.5), (-3, 0)):
        assert tried(lesson, stretch=stretch, right=right, up=up)["frames"][0]["frame"]["objects"]


# ── diagrams ─────────────────────────────────────────────────────────────────
def test_taking_a_part_out_follows_the_arrows_and_leaves_the_verdict_to_the_learner():
    out = tried(LEAF, removed=["water"])
    tones = {o["id"]: o["tone"] for o in out["frames"][0]["frame"]["objects"]}
    assert tones == {"d:light": "", "d:water": "off", "d:leaf": "frontier", "d:sugar": "frontier"}
    assert out["frames"][0]["event"] == "Without Water, this could change: Chloroplast and Glucose."
    assert out["note"] == "Chloroplast still gets something from Light. Would that be enough?"
    assert goals(out) == {"most": True, "last": False}
    last = tried(LEAF, removed=["sugar"])
    assert goals(last)["last"] and "nothing else here changes" in last["frames"][0]["event"]


# ── over http ────────────────────────────────────────────────────────────────
def test_the_route_runs_a_lesson_and_saves_nothing():
    app = FastAPI()
    app.include_router(routes.router)
    client = TestClient(app)
    made = lessons.create("AVL rotations", quick=True)
    assert made["simulate"] == "avl"
    url = f"/lessons/{made['id']}/simulate"
    assert client.post(url, json={}).json()["engine"] == "avl"
    r = client.post(url, json={"inputs": {"ops": [["delete", 1]]}})
    assert r.status_code == 400 and r.json()["detail"] == "1 is not in the tree, so it can't be deleted."
    assert lessons.get(made["id"]) == made
    assert client.post("/lessons/ls_none/simulate", json={}).status_code == 404
