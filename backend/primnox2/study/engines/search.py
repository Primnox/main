"""Binary search, traced: the range shrinking by half at every look."""
from __future__ import annotations

from .base import Engine, EngineError, Step


class SearchEngine(Engine):
    name = "search"
    ops = frozenset({"binary_search"})

    def initial(self, array: list | None = None) -> dict:
        return {"array": list(array or []), "lo": None, "hi": None, "mid": None}

    def op_binary_search(self, state: dict, target) -> list[Step] | EngineError:
        a = list(state["array"])
        if a != sorted(a):
            return EngineError("Binary search needs a sorted array. Sort it first.",
                               "binary_search")

        def snap(lo, hi, mid):
            return {"array": list(a), "lo": lo, "hi": hi, "mid": mid}

        lo, hi = 0, len(a) - 1
        steps = [Step(snap(lo, hi, None), "start",
                      f"Look for {target} among all {len(a)} items.",
                      (), {"lo": lo, "hi": hi, "target": target})]
        while lo <= hi:
            mid = (lo + hi) // 2
            steps.append(Step(snap(lo, hi, mid), "mid",
                              f"The middle of {lo}–{hi} is position {mid}, holding {a[mid]}.",
                              (f"i{mid}",), {"lo": lo, "hi": hi, "mid": mid}))
            if a[mid] == target:
                steps.append(Step(snap(lo, hi, mid), "found",
                                  f"Found {target} at position {mid}.",
                                  (f"i{mid}",), {"index": mid, "lo": lo, "hi": hi, "mid": mid}))
                return steps
            if a[mid] < target:
                lo = mid + 1
                steps.append(Step(snap(lo, hi, mid), "move_lo",
                                  f"{a[mid]} is smaller than {target}, so drop the left half.",
                                  (f"i{mid}",), {"lo": lo, "hi": hi, "mid": mid}))
            else:
                hi = mid - 1
                steps.append(Step(snap(lo, hi, mid), "move_hi",
                                  f"{a[mid]} is larger than {target}, so drop the right half.",
                                  (f"i{mid}",), {"lo": lo, "hi": hi, "mid": mid}))
        steps.append(Step(snap(lo, hi, None), "not_found",
                          f"The range is empty, so {target} is not in the array.",
                          (), {"lo": lo, "hi": hi}))
        return steps
