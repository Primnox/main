"""AVL trees: insert and delete with every rotation traced.

Trees are nested dicts `{"key", "left", "right"}` and are never mutated: each
operation builds new nodes along the changed path. That is what lets every
`Step` carry its own correct snapshot instead of a reference to a tree that a
later rotation rewrites.

Balance is reported as LEFT height minus RIGHT height, the textbook
convention. A course whose slides use the opposite sign gets that conflict
flagged by the harness, not silently resolved here.
"""
from __future__ import annotations

from .base import Engine, EngineError, Step, whole_number


def _node(key: int, left: dict | None = None, right: dict | None = None) -> dict:
    return {"key": key, "left": left, "right": right}


def _height(n: dict | None) -> int:
    return 0 if n is None else 1 + max(_height(n["left"]), _height(n["right"]))


def _bf(n: dict | None) -> int:
    return 0 if n is None else _height(n["left"]) - _height(n["right"])


def _find(n: dict | None, key: int) -> dict | None:
    while n is not None and n["key"] != key:
        n = n["left"] if key < n["key"] else n["right"]
    return n


def _path(n: dict | None, key: int) -> list[int]:
    """Keys from the root down to `key`, or to where `key` would go."""
    out = []
    while n is not None:
        out.append(n["key"])
        if key == n["key"]:
            break
        n = n["left"] if key < n["key"] else n["right"]
    return out


def _insert(n: dict | None, key: int) -> dict:
    if n is None:
        return _node(key)
    if key < n["key"]:
        return _node(n["key"], _insert(n["left"], key), n["right"])
    return _node(n["key"], n["left"], _insert(n["right"], key))


def _min_key(n: dict) -> int:
    while n["left"] is not None:
        n = n["left"]
    return n["key"]


def _delete(n: dict | None, key: int) -> dict | None:
    if n is None:
        return None
    if key < n["key"]:
        return _node(n["key"], _delete(n["left"], key), n["right"])
    if key > n["key"]:
        return _node(n["key"], n["left"], _delete(n["right"], key))
    if n["left"] is None:
        return n["right"]
    if n["right"] is None:
        return n["left"]
    successor = _min_key(n["right"])
    return _node(successor, n["left"], _delete(n["right"], successor))


def _replace(n: dict, key: int, sub: dict) -> dict:
    if n["key"] == key:
        return sub
    if key < n["key"]:
        return _node(n["key"], _replace(n["left"], key, sub), n["right"])
    return _node(n["key"], n["left"], _replace(n["right"], key, sub))


def _rot_right(y: dict) -> dict:
    x = y["left"]
    return _node(x["key"], x["left"], _node(y["key"], x["right"], y["right"]))


def _rot_left(x: dict) -> dict:
    y = x["right"]
    return _node(y["key"], _node(x["key"], x["left"], y["left"]), y["right"])


def _balances(n: dict | None, out: dict) -> dict:
    if n is not None:
        out[str(n["key"])] = _bf(n)
        _balances(n["left"], out)
        _balances(n["right"], out)
    return out


def _state(tree: dict | None, balanced: bool = True) -> dict:
    # balanced=False is a plain binary search tree: no rotations, and no
    # balance factors to draw or to state — a BST lesson never mentions them.
    return {"tree": tree, "balance": _balances(tree, {}) if balanced else {}, "balanced": balanced}


class AvlEngine(Engine):
    name = "avl"
    ops = frozenset({"insert", "delete"})

    def initial(self, keys: list[int] | None = None, balanced: bool = True) -> dict | EngineError:
        """An empty tree, or one built from `keys` without tracing the build:
        a lesson that starts from "here is a tree" should not replay how it
        got there.

        `balanced` is False for a plain binary search tree. Study run,
        2026-11-19: a beginner BST lesson was planned on this engine (the only
        tree) and showed AVL balance numbers nobody explained; keys inserted
        in order would have shown rotations a BST never does."""
        if keys is not None and not isinstance(keys, list):
            return EngineError(f"keys must be a list of whole numbers; got {keys!r}.")
        if not isinstance(balanced, bool):
            return EngineError(f"balanced must be true or false; got {balanced!r}.")
        state = _state(None, balanced)
        for key in keys or []:
            steps = self.op_insert(state, key)
            if isinstance(steps, EngineError):
                return steps
            state = steps[-1].state
        return state

    def op_insert(self, state: dict, key: int) -> list[Step] | EngineError:
        bad = whole_number(key)
        if bad:
            return bad
        tree = state["tree"]
        if _find(tree, key) is not None:
            return EngineError(f"{key} is already in the tree. This tree keeps each key once.",
                               "insert")
        balanced = state.get("balanced", True)
        path = _path(tree, key)
        tree = _insert(tree, key)
        walk = (f" Walk {' → '.join(str(k) for k in path)}, then place it." if path
                else " It becomes the root.")
        steps = [Step(_state(tree, balanced), "insert", f"Insert {key}.{walk}", (f"n{key}",),
                      {"key": key, "path": path})]
        if balanced:
            self._rebalance(tree, path, steps)
        return steps

    def op_delete(self, state: dict, key: int) -> list[Step] | EngineError:
        bad = whole_number(key)
        if bad:
            return bad
        tree = state["tree"]
        node = _find(tree, key)
        if node is None:
            return EngineError(f"{key} is not in the tree, so it can't be deleted.", "delete")
        path = _path(tree, key)
        successor = None
        if node["left"] is not None and node["right"] is not None:
            successor = _min_key(node["right"])
            # Heights change from the successor's old parent upward, and the
            # deleted node's place now holds the successor's key.
            recheck = [successor if k == key else k for k in _path(tree, successor)[:-1]]
        else:
            recheck = path[:-1]
        balanced = state.get("balanced", True)
        tree = _delete(tree, key)
        text = f"Delete {key}."
        changed: tuple = (f"n{key}",)
        if successor is not None:
            text += f" Its in-order successor, {successor}, takes its place."
            changed += (f"n{successor}",)
        steps = [Step(_state(tree, balanced), "delete", text, changed,
                      {"key": key, "successor": successor})]
        if balanced:
            self._rebalance(tree, recheck, steps)
        return steps

    @staticmethod
    def _rebalance(tree: dict | None, recheck: list[int], steps: list[Step]) -> dict | None:
        """Walk back up `recheck` (root-to-leaf keys) and fix every node out of
        balance, tracing each decision and rotation as its own step."""
        for key in reversed(recheck):
            node = _find(tree, key)
            if node is None:
                continue
            b = _bf(node)
            if abs(b) <= 1:
                continue
            if b > 1:
                case = "left-left" if _bf(node["left"]) >= 0 else "left-right"
            else:
                case = "right-right" if _bf(node["right"]) <= 0 else "right-left"
            steps.append(Step(
                _state(tree), "unbalanced",
                f"{key} is out of balance ({b:+d}). This is the {case} case.",
                (f"n{key}",), {"node": key, "balance": b, "case": case}))

            if case in ("left-right", "right-left"):
                child = node["left"] if case == "left-right" else node["right"]
                fixed = _rot_left(child) if case == "left-right" else _rot_right(child)
                kind = "rotate_left" if case == "left-right" else "rotate_right"
                tree = _replace(tree, child["key"], fixed)
                steps.append(Step(
                    _state(tree), kind,
                    f"Rotate {kind.split('_')[1]} at {child['key']} to straighten the bend.",
                    (f"n{child['key']}", f"n{fixed['key']}"),
                    {"at": child["key"], "new_root": fixed["key"]}))
                node = _find(tree, key)

            left_heavy = case in ("left-left", "left-right")
            fixed = _rot_right(node) if left_heavy else _rot_left(node)
            kind = "rotate_right" if left_heavy else "rotate_left"
            tree = _replace(tree, key, fixed)
            steps.append(Step(
                _state(tree), kind,
                f"Rotate {kind.split('_')[1]} at {key}. {fixed['key']} moves up, and the "
                f"keys stay in the same order.",
                (f"n{key}", f"n{fixed['key']}"), {"at": key, "new_root": fixed["key"]}))
        return tree
