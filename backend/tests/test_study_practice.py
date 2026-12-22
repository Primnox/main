"""Fresh review questions (study/practice.py).

The engines supply the answers, so the answers are checked here without them:
a list is sorted, a stack is popped and a tree is walked again in plain Python.
"""
from __future__ import annotations

import re

import pytest

from primnox2.study import lessons, practice

SEEDS = range(40)


def right(q):
    return q.choices[q.answer]


def numbers(text):
    return [int(n) for n in re.findall(r"-?\d+", text)]


@pytest.mark.parametrize("skill", practice.NAMES)
def test_every_seed_gives_one_question_and_always_the_same_one(skill):
    places, asked = set(), set()
    for seed in SEEDS:
        q = practice.make(skill, seed)
        assert q is not None and q == practice.make(skill, seed)
        assert 2 <= len(q.choices) == len(set(q.choices)) <= 4
        assert 0 <= q.answer < len(q.choices)
        assert q.text and q.why and q.after and q.after["objects"]
        places.add(q.answer)
        asked.add((q.text, tuple(sorted(q.choices))))
    assert len(places) > 1, "the right answer is always in the same place"
    assert len(asked) > 15, "the same few questions come back"


def test_a_skill_nobody_knows_has_no_question():
    assert practice.make("cooking:rice", 1) is None


def test_stack_and_queue_answers_by_running_them_here():
    for kind, take in (("stack", -1), ("queue", 0)):
        for seed in SEEDS:
            q = practice.make(f"linear:{kind}", seed)
            inside = []
            for op, value in re.findall(r"(push|pop|enqueue|dequeue)(?: (\d+))?(?=[,.])", q.text):
                inside.append(value) if value else inside.pop(take)
            assert right(q) == inside[take]
            assert q.frame is None, "the drawing would give the answer away"


def test_stack_vs_queue_answers_by_running_them_here():
    for seed in SEEDS:
        q = practice.make("linear:both", seed)
        values = numbers(q.text.split(" go into")[0])
        assert right(q) == f"The stack gives {values[-1]}, the queue gives {values[0]}"


def cells(frame):
    return [int(o["text"]) for o in sorted(frame["objects"], key=lambda o: o["x"]) if o["shape"] == "array_cell"]


def test_sorting_answers_by_doing_the_step_here():
    def insertion(a, q):
        n = 1 if "the first item is" in q.text else numbers(q.text)[0]
        return sorted(a[:n + 1]) + a[n + 1:]

    def selection(a, q):
        i = numbers(q.text)[0]
        a = list(a)
        j = min(range(i, len(a)), key=a.__getitem__)
        a[i], a[j] = a[j], a[i]
        return a

    def bubble(a, q):
        a = list(a)
        for i in range(len(a) - numbers(q.text)[0]):
            if a[i] > a[i + 1]:
                a[i], a[i + 1] = a[i + 1], a[i]
        return a

    def merge(a, q):
        lo, hi = map(int, re.search(r"positions (\d+)–(\d+)", q.text).groups())
        return a[:lo] + sorted(a[lo:hi + 1]) + a[hi + 1:]

    for name, step in (("insertion", insertion), ("selection", selection), ("bubble", bubble), ("merge", merge)):
        for seed in SEEDS:
            q = practice.make(f"sorting:{name}", seed)
            before = cells(q.frame)
            assert numbers(right(q)) == step(before, q), (name, q.text, before)
    for seed in SEEDS:      # any partition is right as long as the pivot splits the list
        q = practice.make("sorting:quick", seed)
        after, pivot = numbers(right(q)), cells(q.frame)[-1]
        at = after.index(pivot)
        assert sorted(after) == sorted(cells(q.frame))
        assert max(after[:at], default=-1) < pivot < min(after[at + 1:], default=99)


def test_search_answers_by_comparing_here():
    for seed in SEEDS:
        q = practice.make("search:next", seed)
        target, value = numbers(q.text)[0], numbers(q.text)[2]
        want = f"{value} is the target: found" if target == value else \
            f"Keep the half to the {'right' if target > value else 'left'} of {value}"
        assert right(q) == want


def test_traversal_answers_by_walking_the_graph_here():
    for op in ("bfs", "dfs"):
        for seed in SEEDS:
            q = practice.make(f"graph:{op}", seed)
            near: dict[str, set] = {}
            for link in q.frame["links"]:
                a, b = (str(link[k]).split(":")[-1] for k in ("src", "dst"))
                near.setdefault(a, set()).add(b)
                near.setdefault(b, set()).add(a)
            visited = re.search(r"has visited ([a-z, ]+)\.", q.text).group(1).split(", ")
            order = []
            waiting = [visited[0]]
            while waiting:
                node = waiting.pop(0 if op == "bfs" else -1)
                if node in order:
                    continue
                order.append(node)
                more = sorted(near[node] - set(order), reverse=op == "dfs")
                waiting += [n for n in more if op == "dfs" or n not in waiting]
            assert order[:len(visited)] == visited
            assert right(q) == order[len(visited)]
            drawn = " ".join(str(o["text"]) for o in q.frame["objects"]).lower()
            assert "queue" not in drawn and "stack" not in drawn


def test_maths_answers_with_plain_arithmetic():
    up = {"²": "**2", "³": "**3", "⁴": "**4", "−": "-", "–": "-"}

    def value(text, x):
        for a, b in up.items():
            text = text.replace(a, b)
        text = re.sub(r"(\d)(?=[x(])", r"\1*", text)
        text = re.sub(r"(?<=[x)])\(", "*(", text)
        text = re.sub(r"(?<=\d)\s*\(", "*(", text)
        return eval(text, {"__builtins__": {}}, {"x": x})

    for skill, word in (("expand", "Expand"), ("factor", "Factor")):
        for seed in SEEDS:
            q = practice.make(f"maths:{skill}", seed)
            start = re.search(rf"{word} (.+?)\. What", q.text).group(1)
            same = [c for c in q.choices if all(value(c, x) == value(start, x) for x in (-3, 0, 2, 5))]
            assert same == [right(q)], q
    for seed in SEEDS:
        q = practice.make("maths:differentiate", seed)
        start, h = re.search(r"Differentiate (.+?)\. What", q.text).group(1), 1e-5
        slope = [c for c in q.choices if all(
            abs(value(c, x) - (value(start, x + h) - value(start, x - h)) / (2 * h)) < 1e-3 for x in (-2, 1, 3))]
        assert slope == [right(q)], q


def test_the_built_in_lessons_all_have_a_skill_to_practise():
    for key, spec in lessons.BUILT_IN.items():
        assert practice.skills_of(spec["engine"]), key


@pytest.mark.parametrize("expression, op, skills", [
    ("2x + 3 = 11", "subtract", ["maths:linear"]),
    ("2x + 3 = 11", "solve", ["maths:linear"]),
    ("x^2 - 5x + 6 = 0", "solve", ["maths:quadratic"]),
    ("(x + 2)(x + 3)", "expand", ["maths:expand"]),
    ("x^2 + 5x + 6", "factor", ["maths:factor"]),
    ("3x^2 + 2x", "differentiate", ["maths:differentiate"]),
    # Not what the practice asks, so the lesson keeps its own questions.
    ("sin(x)", "differentiate", []),
    ("(x + 1)^3", "differentiate", []),
    ("x^3 - x = 0", "solve", []),
    ("2x + 3y = 6", "solve", []),
])
def test_a_maths_lesson_is_practised_only_where_the_practice_fits(expression, op, skills):
    engine = {"name": "maths", "params": {"expression": expression}, "ops": [{"op": op, "args": {"value": "3"}}]}
    assert practice.skills_of(engine) == skills


def test_a_lesson_with_no_engine_has_no_skills():
    assert practice.skills_of(None) == []
    assert practice.skills_of({"name": "diagram", "params": {}, "ops": [{"op": "add", "args": {}}]}) == []
