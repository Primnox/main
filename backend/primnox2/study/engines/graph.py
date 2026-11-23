"""Breadth-first and depth-first traversal, step by step.

Neighbours are visited in the order the nodes were declared, so the same graph
always gives the same traversal; a lesson's caption ("next we visit c") must
not change between two plays of the same plan.
"""
from __future__ import annotations

from collections import deque

from .base import Engine, EngineError, Step


class GraphEngine(Engine):
    name = "graph"
    ops = frozenset({"bfs", "dfs"})

    def initial(self, nodes: list | None = None, edges: list | None = None,
                directed: bool = False) -> dict | EngineError:
        if nodes is not None and not isinstance(nodes, list):
            return EngineError(f"nodes must be a list of names; got {nodes!r}.")
        if edges is not None and not isinstance(edges, list):
            return EngineError(f"edges must be a list of [from, to] pairs; got {edges!r}.")
        nodes = [str(n) for n in (nodes or [])]
        known = set(nodes)
        # Two nodes with one name would be one drawn object with two meanings.
        repeated = sorted({n for n in nodes if nodes.count(n) > 1})
        if repeated:
            return EngineError(f"Node names must be unique; {', '.join(repeated)} appears twice.")
        clean = []
        for edge in edges or []:
            if not isinstance(edge, (list, tuple)) or len(edge) != 2:
                return EngineError(f"Each edge is a [from, to] pair; got {edge!r}.")
            a, b = str(edge[0]), str(edge[1])
            if a not in known or b not in known:
                return EngineError(f"Edge {a}–{b} names a node that isn't in the graph.")
            clean.append([a, b])
        return {"nodes": nodes, "edges": clean, "directed": bool(directed),
                "order": [], "frontier": [], "visited": []}

    @staticmethod
    def _neighbours(state: dict) -> dict[str, list[str]]:
        rank = {n: i for i, n in enumerate(state["nodes"])}
        adj: dict[str, set[str]] = {n: set() for n in state["nodes"]}
        for a, b in state["edges"]:
            adj[a].add(b)
            if not state["directed"]:
                adj[b].add(a)
        return {n: sorted(adj[n], key=rank.__getitem__) for n in adj}

    @staticmethod
    def _snap(state: dict, order, frontier, visited, holder: str) -> dict:
        # `holder` names what `frontier` is — the BFS queue (front first) or
        # the DFS stack (top last) — so the layout can draw it as one, in order.
        return {**{k: state[k] for k in ("nodes", "edges", "directed")},
                "order": list(order), "frontier": list(frontier), "visited": sorted(visited),
                "holder": holder}

    def op_bfs(self, state: dict, start) -> list[Step] | EngineError:
        start = str(start)
        if start not in state["nodes"]:
            return EngineError(f"{start} is not a node in this graph.", "bfs")
        adj = self._neighbours(state)
        order, visited, queue = [], {start}, deque([start])
        distance = {start: 0}
        steps = [Step(self._snap(state, order, queue, visited, "queue"), "start",
                      f"Start at {start}. The queue holds just {start}.", (f"v:{start}",),
                      {"start": start})]
        while queue:
            node = queue.popleft()
            order.append(node)
            found = [n for n in adj[node] if n not in visited]
            for n in found:
                visited.add(n)
                distance[n] = distance[node] + 1
                queue.append(n)
            extra = f" Add {', '.join(found)} to the back of the queue." if found else ""
            steps.append(Step(self._snap(state, order, queue, visited, "queue"), "visit",
                              f"Visit {node}.{extra}",
                              (f"v:{node}",) + tuple(f"v:{n}" for n in found),
                              {"node": node, "discovered": found}))
        steps.append(Step(self._snap(state, order, [], visited, "queue"), "done",
                          f"Every node reachable from {start} has been visited.", (),
                          {"distance": distance}))
        return steps

    def op_dfs(self, state: dict, start) -> list[Step] | EngineError:
        start = str(start)
        if start not in state["nodes"]:
            return EngineError(f"{start} is not a node in this graph.", "dfs")
        adj = self._neighbours(state)
        order, visited, stack = [], set(), [start]
        steps = [Step(self._snap(state, order, stack, visited, "stack"), "start",
                      f"Start at {start}. The stack holds just {start}.", (f"v:{start}",),
                      {"start": start})]
        while stack:
            node = stack.pop()
            if node in visited:
                continue
            visited.add(node)
            order.append(node)
            pending = [n for n in reversed(adj[node]) if n not in visited]
            stack.extend(pending)
            # Said step by step: what was pushed and what is on top, or that
            # this is a dead end and which node the search backs up to. Study
            # run, 2026-11-19: six steps of "go as deep as possible before
            # backing up" never once said the push or the back-up.
            if pending:
                event = f"Visit {node}. Push {', '.join(pending)} onto the stack; {pending[-1]} is on top."
            else:
                up = next((n for n in reversed(stack) if n not in visited), None)
                event = (f"Visit {node}. Nothing new to push, so back up to {up} on top of the stack."
                         if up else f"Visit {node}. Nothing new to push, and the stack is empty.")
            steps.append(Step(self._snap(state, order, stack, visited, "stack"), "visit",
                              event, (f"v:{node}",), {"node": node, "pushed": pending}))
        steps.append(Step(self._snap(state, order, [], visited, "stack"), "done",
                          f"Every node reachable from {start} has been visited.", (),
                          {"order": list(order)}))
        return steps
