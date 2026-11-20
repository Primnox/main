"""Study engines (plan tasks 1-4): the deterministic half of the drawing pipeline.

Every computed state a lesson shows comes from these, never from the model, so
the tests are property tests over many seeded random inputs rather than a few
hand-picked examples: the claim being guarded is "every state is correct",
and a handful of examples cannot show that.

No `hypothesis` in the venv, so the random loops are seeded by hand; a failure
prints the seed and the op list, which is all a reproduction needs.
"""
from __future__ import annotations

import json
import random

import pytest

from primnox2.study import engines
from primnox2.study.engines import EngineError, Step

SEEDS = range(40)


def _json_safe(steps):
    for s in steps:
        json.dumps(s.state)
        json.dumps(s.data)


# ── registry and protocol (task 1) ──────────────────────────────────────────
def test_the_registry_knows_every_engine():
    assert set(engines.NAMES) == {"avl", "sorting", "search", "linear", "graph", "diagram", "sequence", "maths"}
    for name in engines.NAMES:
        eng = engines.get(name)
        assert eng.name == name and eng.ops


def test_an_unknown_engine_is_none_not_an_exception():
    assert engines.get("quantum") is None


def test_an_unknown_op_is_an_error_value_naming_the_legal_ones():
    eng = engines.get("avl")
    result = eng.apply(eng.initial(), "rotate_sideways", {})
    assert isinstance(result, EngineError)
    assert "insert" in result.message


def test_run_chains_ops_and_stops_at_the_first_error():
    result = engines.run("avl", [("insert", {"key": 5}), ("insert", {"key": 5})])
    assert isinstance(result, EngineError)
    assert "already" in result.message


# ── AVL (task 2) ─────────────────────────────────────────────────────────────
def _inorder(node, out):
    if node:
        _inorder(node["left"], out)
        out.append(node["key"])
        _inorder(node["right"], out)
    return out


def _height(node):
    return 0 if node is None else 1 + max(_height(node["left"]), _height(node["right"]))


def _assert_avl(tree):
    keys = _inorder(tree, [])
    assert keys == sorted(keys) and len(keys) == len(set(keys)), "BST order broken"

    def check(node):
        if node is None:
            return
        assert abs(_height(node["left"]) - _height(node["right"])) <= 1, "balance broken"
        check(node["left"])
        check(node["right"])
    check(tree)


@pytest.mark.parametrize("seed", SEEDS)
def test_avl_stays_ordered_and_balanced_after_every_op(seed):
    rng = random.Random(seed)
    eng = engines.get("avl")
    state, present = eng.initial(), set()
    for _ in range(60):
        if present and rng.random() < 0.3:
            key, op = rng.choice(sorted(present)), "delete"
            present.discard(key)
        else:
            key = rng.randint(0, 99)
            if key in present:
                continue
            op = "insert"
            present.add(key)
        steps = eng.apply(state, op, {"key": key})
        assert not isinstance(steps, EngineError), f"seed {seed}: {op} {key}: {steps}"
        _json_safe(steps)
        state = steps[-1].state
        _assert_avl(state["tree"])
        assert sorted(_inorder(state["tree"], [])) == sorted(present)


def test_avl_reports_balance_factors_as_left_minus_right():
    steps = engines.run("avl", [("insert", {"key": k}) for k in (30, 20)])
    assert steps[-1].state["balance"] == {"30": 1, "20": 0}


@pytest.mark.parametrize("keys,case,rotations", [
    ((30, 20, 10), "left-left", ["rotate_right"]),
    ((10, 20, 30), "right-right", ["rotate_left"]),
    ((30, 10, 20), "left-right", ["rotate_left", "rotate_right"]),
    ((10, 30, 20), "right-left", ["rotate_right", "rotate_left"]),
])
def test_avl_names_the_case_and_traces_each_rotation(keys, case, rotations):
    steps = engines.run("avl", [("insert", {"key": k}) for k in keys])
    unbalanced = [s for s in steps if s.kind == "unbalanced"]
    assert len(unbalanced) == 1 and unbalanced[0].data["case"] == case
    assert [s.kind for s in steps if s.kind.startswith("rotate")] == rotations
    assert steps[-1].state["tree"]["key"] == 20


def test_avl_unbalanced_step_names_the_node_and_its_balance():
    steps = engines.run("avl", [("insert", {"key": k}) for k in (30, 20, 10)])
    ub = next(s for s in steps if s.kind == "unbalanced")
    assert ub.data["node"] == 30 and ub.data["balance"] == 2
    assert "n30" in ub.changed


def test_avl_duplicate_and_missing_keys_are_error_values():
    eng = engines.get("avl")
    state = engines.run("avl", [("insert", {"key": 5})])[-1].state
    dup = eng.apply(state, "insert", {"key": 5})
    missing = eng.apply(state, "delete", {"key": 9})
    assert isinstance(dup, EngineError) and "5 is already in the tree" in dup.message
    assert isinstance(missing, EngineError) and "9 is not in the tree" in missing.message


def test_avl_rejects_a_non_integer_key():
    eng = engines.get("avl")
    assert isinstance(eng.apply(eng.initial(), "insert", {"key": "ten"}), EngineError)


# ── sorting and search (task 3) ──────────────────────────────────────────────
@pytest.mark.parametrize("algorithm", ["insertion", "merge", "quick", "bubble", "selection"])
@pytest.mark.parametrize("seed", range(25))
def test_every_sort_ends_sorted_and_keeps_the_same_values(algorithm, seed):
    rng = random.Random(seed)
    data = [rng.randint(-20, 20) for _ in range(rng.randint(0, 14))]
    eng = engines.get("sorting")
    steps = eng.apply(eng.initial(array=data), "sort", {"algorithm": algorithm})
    assert not isinstance(steps, EngineError)
    _json_safe(steps)
    assert steps[-1].state["array"] == sorted(data)
    assert steps[-1].kind == "done"


def test_insertion_sort_comparison_count_is_within_its_bounds():
    data = [5, 4, 3, 2, 1]
    steps = engines.get("sorting").apply(engines.get("sorting").initial(array=data),
                                         "sort", {"algorithm": "insertion"})
    compares = [s for s in steps if s.kind == "compare"]
    assert len(data) - 1 <= len(compares) <= len(data) * (len(data) - 1) // 2


def test_a_compare_step_names_the_two_positions():
    eng = engines.get("sorting")
    steps = eng.apply(eng.initial(array=[2, 1]), "sort", {"algorithm": "insertion"})
    cmp = next(s for s in steps if s.kind == "compare")
    assert set(cmp.changed) == {"i0", "i1"}


# Live run, 2026-11-20: "selection sort" was drawn as three labelled boxes,
# not an array, because the engine had no selection sort; bubble sort is
# the other one nearly every course starts with.
def test_bubble_sort_passes_until_a_pass_makes_no_swap():
    eng = engines.get("sorting")
    steps = eng.apply(eng.initial(array=[3, 1, 2]), "sort", {"algorithm": "bubble"})
    assert [s.kind for s in steps if s.kind in ("swap", "pass")][:2] == ["swap", "swap"]
    passes = [s for s in steps if s.kind == "pass"]
    assert len(passes) == 2 and "no swaps" in passes[-1].event.lower()
    assert steps[-1].state["array"] == [1, 2, 3]


def test_bubble_sort_on_a_sorted_array_stops_after_one_pass():
    eng = engines.get("sorting")
    steps = eng.apply(eng.initial(array=[1, 2, 3, 4]), "sort", {"algorithm": "bubble"})
    assert not [s for s in steps if s.kind == "swap"]
    assert len([s for s in steps if s.kind == "pass"]) == 1


def test_selection_sort_finds_the_smallest_then_swaps_it_into_place():
    eng = engines.get("sorting")
    steps = eng.apply(eng.initial(array=[4, 2, 3, 1]), "sort", {"algorithm": "selection"})
    first_swap = next(s for s in steps if s.kind == "swap")
    assert first_swap.state["array"][0] == 1 and "1" in first_swap.event
    assert set(first_swap.changed) == {"i0", "i3"}
    placed = [s for s in steps if s.kind == "placed"]
    assert len(placed) == 3


def test_an_unknown_sort_is_an_error_value():
    eng = engines.get("sorting")
    assert isinstance(eng.apply(eng.initial(array=[1]), "sort", {"algorithm": "bogo"}),
                      EngineError)


@pytest.mark.parametrize("seed", SEEDS)
def test_binary_search_finds_present_values_and_reports_missing_ones(seed):
    rng = random.Random(seed)
    data = sorted(rng.sample(range(100), rng.randint(1, 15)))
    target = rng.choice(data) if rng.random() < 0.6 else 100 + seed
    eng = engines.get("search")
    steps = eng.apply(eng.initial(array=data), "binary_search", {"target": target})
    assert not isinstance(steps, EngineError)
    _json_safe(steps)
    final = steps[-1]
    if target in data:
        assert final.kind == "found" and data[final.data["index"]] == target
    else:
        assert final.kind == "not_found"
    assert len([s for s in steps if s.kind == "mid"]) <= len(data).bit_length()


def test_binary_search_refuses_an_unsorted_array():
    eng = engines.get("search")
    result = eng.apply(eng.initial(array=[3, 1, 2]), "binary_search", {"target": 2})
    assert isinstance(result, EngineError) and "sorted" in result.message


# ── stack, queue, graph traversal (task 4) ───────────────────────────────────
def test_a_stack_pops_last_in_first():
    steps = engines.run("linear", [("push", {"value": v}) for v in (1, 2, 3)] + [("pop", {})],
                        kind="stack")
    assert steps[-1].data["value"] == 3 and steps[-1].state["items"] == [1, 2]


def test_a_queue_dequeues_first_in_first():
    steps = engines.run("linear", [("enqueue", {"value": v}) for v in (1, 2, 3)]
                        + [("dequeue", {})], kind="queue")
    assert steps[-1].data["value"] == 1 and steps[-1].state["items"] == [2, 3]


def test_popping_an_empty_stack_is_an_error_value():
    eng = engines.get("linear")
    assert isinstance(eng.apply(eng.initial(kind="stack"), "pop", {}), EngineError)


def test_a_stack_refuses_queue_ops():
    eng = engines.get("linear")
    result = eng.apply(eng.initial(kind="stack"), "enqueue", {"value": 1})
    assert isinstance(result, EngineError) and "push" in result.message


def _random_graph(rng, n):
    nodes = [f"v{i}" for i in range(n)]
    edges = [[a, b] for i, a in enumerate(nodes) for b in nodes[i + 1:] if rng.random() < 0.3]
    return nodes, edges


@pytest.mark.parametrize("seed", SEEDS)
def test_bfs_visits_in_non_decreasing_distance_and_each_node_once(seed):
    rng = random.Random(seed)
    nodes, edges = _random_graph(rng, rng.randint(1, 10))
    eng = engines.get("graph")
    steps = eng.apply(eng.initial(nodes=nodes, edges=edges), "bfs", {"start": nodes[0]})
    assert not isinstance(steps, EngineError)
    _json_safe(steps)
    order = steps[-1].state["order"]
    assert len(order) == len(set(order)) and order[0] == nodes[0]
    dist = steps[-1].data["distance"]
    assert [dist[v] for v in order] == sorted(dist[v] for v in order)


@pytest.mark.parametrize("seed", SEEDS)
def test_dfs_visits_each_reachable_node_once(seed):
    rng = random.Random(seed)
    nodes, edges = _random_graph(rng, rng.randint(1, 10))
    eng = engines.get("graph")
    bfs = eng.apply(eng.initial(nodes=nodes, edges=edges), "bfs", {"start": nodes[0]})
    dfs = eng.apply(eng.initial(nodes=nodes, edges=edges), "dfs", {"start": nodes[0]})
    assert sorted(dfs[-1].state["order"]) == sorted(bfs[-1].state["order"])
    assert len(dfs[-1].state["order"]) == len(set(dfs[-1].state["order"]))


def test_a_traversal_from_an_unknown_node_is_an_error_value():
    eng = engines.get("graph")
    result = eng.apply(eng.initial(nodes=["a"], edges=[]), "bfs", {"start": "z"})
    assert isinstance(result, EngineError) and "z" in result.message


def test_steps_are_frozen_values():
    steps = engines.run("avl", [("insert", {"key": 1})])
    assert isinstance(steps[0], Step)
    with pytest.raises(Exception):
        steps[0].kind = "changed"


# ── model input that doesn't fit is an error value, never a crash ─────────────
# Each case is something a language model plausibly writes in an outline. The
# engines are fed model output, so every one of these must come back as an
# EngineError the repair prompt can quote, not an exception.
@pytest.mark.parametrize("name,params,ops", [
    ("search", {"array": [1, 3, 5, 7]}, [("binary_search", {"target": "5"})]),
    ("search", {"array": [1, 3, 5, 7], "target": 5}, [("binary_search", {"target": 5})]),
    ("search", {"array": [3, "x"]}, [("binary_search", {"target": 3})]),
    ("avl", {"keys": 5}, []),
    ("sorting", {"array": 5}, [("sort", {})]),
    ("sorting", {"array": [1, "b", 3]}, [("sort", {})]),
    ("linear", {"kind": "stack", "items": 5}, []),
    ("linear", {"kind": ["stack"]}, []),
    ("graph", {"nodes": 5}, []),
    ("graph", {"nodes": ["a", "b"], "edges": [["a"]]}, []),
    ("graph", {"nodes": ["a", "b", "a"]}, []),
    ("avl", {}, [(["x"], {})]),
    ("avl", {}, [("insert", [1])]),
])
def test_malformed_model_input_is_an_error_value_not_a_crash(name, params, ops):
    result = engines.run(name, ops, **params)
    assert isinstance(result, engines.EngineError), result
    assert result.message


def test_an_unknown_param_is_named_in_the_error():
    result = engines.run("search", [("binary_search", {"target": 5})], array=[1, 5], target=5)
    assert isinstance(result, engines.EngineError)
    assert "target" in result.message and "array" in result.message


# ── a plain binary search tree ───────────────────────────────────────────────
# Study run, 2026-11-19: "how inserting into a binary search tree works" was
# planned on the AVL engine (the only tree), so a beginner BST lesson carried
# unexplained balance numbers on every node — and keys inserted in order would
# have shown AVL rotations, which a plain BST never does.

def test_an_unbalanced_tree_never_rotates():
    steps = engines.run("avl", [("insert", {"key": k}) for k in (1, 2, 3)], balanced=False)
    assert [s.kind for s in steps] == ["insert", "insert", "insert"]
    tree = steps[-1].state["tree"]
    assert tree["key"] == 1 and tree["right"]["key"] == 2 and tree["right"]["right"]["key"] == 3


def test_the_default_tree_still_rebalances():
    steps = engines.run("avl", [("insert", {"key": k}) for k in (1, 2, 3)])
    assert "rotate_left" in [s.kind for s in steps]
    assert steps[-1].state["tree"]["key"] == 2


def test_an_unbalanced_tree_carries_no_balance_and_says_so():
    state = engines.run("avl", [("insert", {"key": 5}), ("insert", {"key": 3})], balanced=False)[-1].state
    assert state["balanced"] is False and state["balance"] == {}


def test_an_unbalanced_delete_does_not_rebalance():
    ops = [("insert", {"key": k}) for k in (5, 3, 8, 9)] + [("delete", {"key": 3})]
    steps = engines.run("avl", ops, balanced=False)
    assert not any(s.kind.startswith("rotate") for s in steps)
    assert steps[-1].state["tree"]["key"] == 5


# ── DFS says what the stack does ─────────────────────────────────────────────
# Study run, 2026-11-19: six DFS steps in a row read "Visit X and go as deep as
# possible before backing up." — never the push, never the back-up after a dead
# end, which is the idea the lesson exists to teach.

_DFS = dict(nodes=["a", "b", "c", "d", "e", "f"],
            edges=[["a", "b"], ["a", "c"], ["b", "d"], ["c", "e"], ["d", "f"]])


def test_dfs_names_what_it_pushes_and_what_is_on_top():
    visits = [s for s in engines.run("graph", [("dfs", {"start": "a"})], **_DFS) if s.kind == "visit"]
    assert visits[0].event == "Visit a. Push c, b onto the stack; b is on top."


def test_dfs_says_when_it_backs_up_and_to_what():
    visits = [s for s in engines.run("graph", [("dfs", {"start": "a"})], **_DFS) if s.kind == "visit"]
    at_f = next(s for s in visits if s.data["node"] == "f")
    assert at_f.event == "Visit f. Nothing new to push, so back up to c on top of the stack."
    assert len({s.event for s in visits}) == len(visits)


# ── a stack and a queue side by side ─────────────────────────────────────────
# "queue vs stack" was asked live three times and could only ever draw one of
# them. kind "both" takes the same values into each, so a removal shows the
# stack giving back the newest while the queue gives back the oldest.
def _both(*ops):
    return engines.run("linear", list(ops), kind="both", items=[])


def test_both_take_the_same_values_and_give_back_opposite_ends():
    steps = _both(("add", {"value": "a"}), ("add", {"value": "b"}), ("add", {"value": "c"}),
                  ("remove", {}))
    last = steps[-1]
    assert last.kind == "remove"
    assert last.data == {"stack_value": "c", "queue_value": "a"}
    assert last.state["stack"] == ["a", "b"] and last.state["queue"] == ["b", "c"]
    assert "newest" in last.event and "oldest" in last.event


def test_in_both_push_and_enqueue_touch_only_their_own_side():
    steps = _both(("push", {"value": 1}), ("enqueue", {"value": 2}))
    assert steps[-1].state["stack"] == [1] and steps[-1].state["queue"] == [2]


def test_removing_from_an_empty_pair_is_an_error_value():
    assert isinstance(_both(("remove", {})), EngineError)


def test_add_and_remove_belong_to_both_only():
    assert isinstance(engines.run("linear", [("add", {"value": 1})], kind="stack", items=[]), EngineError)


def test_the_pair_is_laid_out_stack_left_queue_right_with_their_rules_as_titles():
    from primnox2.study import layout
    state = {"kind": "both", "stack": ["a", "b", "c"], "queue": ["a", "b", "c"]}
    placed = {p.id: p for p in layout._linear(state)}
    stack = [placed[f"st:{k}"] for k in range(3)]
    queue = [placed[f"qu:{k}"] for k in range(3)]
    assert max(p.x + p.w for p in stack) < min(p.x for p in queue)
    assert stack[2].y < stack[0].y                 # newest on top
    assert queue[0].x < queue[2].x                 # oldest at the front
    assert "newest" in placed["t:stack"].text and "oldest" in placed["t:queue"].text


def test_the_tutor_names_the_end_that_comes_out_next():
    from primnox2.study import ask
    state = {"kind": "both", "stack": ["a", "b"], "queue": ["a", "b"]}
    assert "newest" in ask.describe("linear", state, {"id": "st:1"})
    assert "oldest" in ask.describe("linear", state, {"id": "qu:0"})
