"""Sorting, traced comparison by comparison: insertion, merge, quick, bubble
and selection sort.

Every step snapshots the whole array, so the renderer never has to replay
earlier steps to know what a bar should show. Arrays in a lesson are small
(the service caps them through `drawing.max_objects`), which is what makes
full snapshots cheap enough.
"""
from __future__ import annotations

from .base import Engine, EngineError, Step

ALGORITHMS = ("insertion", "merge", "quick", "bubble", "selection")


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class SortingEngine(Engine):
    name = "sorting"
    ops = frozenset({"sort"})

    def initial(self, array: list | None = None) -> dict | EngineError:
        if array is not None and not isinstance(array, list):
            return EngineError(f"array must be a list of numbers; got {array!r}.")
        array = list(array or [])
        if not all(_is_number(v) for v in array):
            return EngineError("Sorting works on numbers; the array has something else in it.")
        return {"array": array}

    def op_sort(self, state: dict, algorithm: str = "insertion") -> list[Step] | EngineError:
        if algorithm not in ALGORITHMS:
            return EngineError(
                f"Unknown sort {algorithm!r}. Pick one of: {', '.join(ALGORITHMS)}.", "sort")
        a = list(state["array"])
        steps: list[Step] = []
        getattr(self, f"_{algorithm}")(a, steps)
        steps.append(Step({"array": list(a)}, "done",
                          f"Sorted: {', '.join(map(str, a))}." if a else "Sorted.",
                          (), {"algorithm": algorithm}))
        return steps

    @staticmethod
    def _insertion(a: list, steps: list[Step]) -> None:
        for i in range(1, len(a)):
            j = i
            while j > 0:
                steps.append(Step({"array": list(a)}, "compare",
                                  f"Compare {a[j - 1]} and {a[j]}.",
                                  (f"i{j - 1}", f"i{j}"), {"i": j - 1, "j": j}))
                if a[j - 1] <= a[j]:
                    break
                a[j - 1], a[j] = a[j], a[j - 1]
                steps.append(Step({"array": list(a)}, "swap",
                                  f"{a[j]} is larger than {a[j - 1]}, so it moves right.",
                                  (f"i{j - 1}", f"i{j}"), {"i": j - 1, "j": j}))
                j -= 1
            steps.append(Step({"array": list(a)}, "placed",
                              f"The first {i + 1} items are now in order.",
                              tuple(f"i{k}" for k in range(i + 1)), {"sorted_upto": i}))

    @staticmethod
    def _bubble(a: list, steps: list[Step]) -> None:
        n = len(a)
        for done in range(n - 1):
            swaps = 0
            for j in range(n - 1 - done):
                steps.append(Step({"array": list(a)}, "compare", f"Compare {a[j]} and {a[j + 1]}.",
                                  (f"i{j}", f"i{j + 1}"), {"i": j, "j": j + 1}))
                if a[j] > a[j + 1]:
                    a[j], a[j + 1] = a[j + 1], a[j]
                    swaps += 1
                    steps.append(Step({"array": list(a)}, "swap",
                                      f"Swap {a[j + 1]} and {a[j]}: {a[j + 1]} is larger.",
                                      (f"i{j}", f"i{j + 1}"), {"i": j, "j": j + 1}))
            last = n - 1 - done
            if not swaps:
                steps.append(Step({"array": list(a)}, "pass",
                                  f"Pass {done + 1} made no swaps, so the list is sorted.",
                                  (), {"pass": done + 1, "swaps": 0}))
                return
            steps.append(Step({"array": list(a)}, "pass",
                              f"Pass {done + 1} done: {a[last]} has bubbled up to position {last}.",
                              (f"i{last}",), {"pass": done + 1, "swaps": swaps}))

    @staticmethod
    def _selection(a: list, steps: list[Step]) -> None:
        n = len(a)
        for i in range(n - 1):
            smallest = i
            for j in range(i + 1, n):
                steps.append(Step({"array": list(a)}, "compare",
                                  f"Compare {a[j]} with the smallest, {a[smallest]}.",
                                  (f"i{j}", f"i{smallest}"), {"i": j, "smallest_at": smallest}))
                if a[j] < a[smallest]:
                    smallest = j
            if smallest != i:
                caption = f"The smallest is {a[smallest]}: swap it with {a[i]} at position {i}."
                a[i], a[smallest] = a[smallest], a[i]
                steps.append(Step({"array": list(a)}, "swap", caption,
                                  (f"i{i}", f"i{smallest}"), {"i": i, "j": smallest}))
            steps.append(Step({"array": list(a)}, "placed",
                              f"Position {i} is final: the first {i + 1} items are in order."
                              if i else "Position 0 is final: it holds the smallest.",
                              tuple(f"i{k}" for k in range(i + 1)), {"sorted_upto": i}))

    def _merge(self, a: list, steps: list[Step], lo: int = 0, hi: int | None = None) -> None:
        hi = len(a) if hi is None else hi
        if hi - lo <= 1:
            return
        mid = (lo + hi) // 2
        steps.append(Step({"array": list(a)}, "split",
                          f"Split positions {lo}–{hi - 1} into two halves.",
                          tuple(f"i{k}" for k in range(lo, hi)), {"lo": lo, "mid": mid, "hi": hi}))
        self._merge(a, steps, lo, mid)
        self._merge(a, steps, mid, hi)
        left, right = a[lo:mid], a[mid:hi]
        i = j = 0
        k = lo
        while i < len(left) and j < len(right):
            steps.append(Step({"array": list(a)}, "compare",
                              f"Compare {left[i]} and {right[j]}.", (f"i{k}",),
                              {"left": left[i], "right": right[j], "at": k}))
            if left[i] <= right[j]:
                a[k] = left[i]
                i += 1
            else:
                a[k] = right[j]
                j += 1
            steps.append(Step({"array": list(a)}, "write", f"Write {a[k]} at position {k}.",
                              (f"i{k}",), {"at": k, "value": a[k]}))
            k += 1
        for value in left[i:] + right[j:]:
            a[k] = value
            steps.append(Step({"array": list(a)}, "write", f"Write {value} at position {k}.",
                              (f"i{k}",), {"at": k, "value": value}))
            k += 1
        steps.append(Step({"array": list(a)}, "merged",
                          f"Positions {lo}–{hi - 1} are merged in order.",
                          tuple(f"i{x}" for x in range(lo, hi)), {"lo": lo, "hi": hi}))

    def _quick(self, a: list, steps: list[Step], lo: int = 0, hi: int | None = None) -> None:
        hi = len(a) - 1 if hi is None else hi
        if lo >= hi:
            return
        pivot = a[hi]
        steps.append(Step({"array": list(a)}, "pivot", f"Use {pivot} as the pivot.",
                          (f"i{hi}",), {"at": hi, "pivot": pivot}))
        i = lo
        for j in range(lo, hi):
            steps.append(Step({"array": list(a)}, "compare", f"Compare {a[j]} with the pivot {pivot}.",
                              (f"i{j}", f"i{hi}"), {"i": j, "pivot_at": hi}))
            if a[j] < pivot:
                if i != j:
                    a[i], a[j] = a[j], a[i]
                    steps.append(Step({"array": list(a)}, "swap",
                                      f"{a[i]} is smaller than the pivot, so it moves left.",
                                      (f"i{i}", f"i{j}"), {"i": i, "j": j}))
                i += 1
        if i != hi:
            a[i], a[hi] = a[hi], a[i]
        steps.append(Step({"array": list(a)}, "placed",
                          f"The pivot {pivot} lands at position {i}: smaller values left, "
                          f"larger right.", (f"i{i}",), {"at": i, "pivot": pivot}))
        self._quick(a, steps, lo, i - 1)
        self._quick(a, steps, i + 1, hi)
