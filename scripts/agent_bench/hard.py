"""Hard tasks in large open-source projects: bugs planted far from where they show, wide features, a slow job.

The small tasks (tasks.py) are solved by both agents every time, so they can say which takes fewer steps and
not which is better. These are meant to be failed sometimes. The projects are public ones, fetched from PyPI at
a fixed version: what an agent reads goes to the model's provider, so a person's own code isn't used here.

`python -m scripts.agent_bench.hard` checks the tasks themselves, without a model: each planted bug must fail
its hidden check, the untouched project must pass it, and a test of the project that would give the bug away
must be listed in hard_hides.json, so that it is taken out of what the agent
sees. `--find-hides` writes that list. `--checks-only` leaves the projects' own tests unrun."""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

CACHE = Path(tempfile.gettempdir()) / "primnox-agent-bench"
PROJECTS = {"sqlglot": "30.41.0", "networkx": "3.7", "werkzeug": "3.1.9"}
HIDES = Path(__file__).with_name("hard_hides.json")
# Instructions written for one agent or the other would favour it.
NOT_FOR_AGENTS = ("CLAUDE.md", "AGENTS.md", ".claude", ".github")


@dataclass
class Hard:
    project: str
    ask: str
    check: str                                  # a script; run in the project, exit 0 is a pass
    plant: list = field(default_factory=list)   # (file, exact text, what it becomes)
    solution: list = field(default_factory=list)   # one right answer, where nothing was planted to undo
    fresh: bool = False                         # not among those Primnox was changed for
    tests: str = ""                             # what must still pass afterwards


def fetch(project: str) -> Path:
    """The project's source package, checked against the sum PyPI lists for it."""
    version = PROJECTS[project]
    kept = CACHE / f"{project}-{version}.tar.gz"
    if not kept.exists():
        with urllib.request.urlopen(f"https://pypi.org/pypi/{project}/{version}/json", timeout=60) as r:
            entry = next(u for u in json.load(r)["urls"] if u["packagetype"] == "sdist")
        with urllib.request.urlopen(entry["url"], timeout=120) as r:
            data = r.read()
        if hashlib.sha256(data).hexdigest() != entry["digests"]["sha256"]:
            raise RuntimeError(f"{project} {version} didn't match its published sum. Try again.")
        CACHE.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(data)
    return kept


def lay_out(folder: Path, task: Hard, right: bool = False, hide: bool = True) -> None:
    """The project as the agent finds it, or (`right`) as it should be afterwards."""
    with tarfile.open(fileobj=io.BytesIO(fetch(task.project).read_bytes())) as t:
        for m in t.getmembers():
            _, _, m.name = m.name.partition("/")
            if m.name and not any(m.name == n or m.name.startswith(n + "/") for n in NOT_FOR_AGENTS):
                t.extract(m, folder, filter="data")
    for name, old, new in task.solution if right else task.plant:
        path = folder / name
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise RuntimeError(f"{name} has the text to change {text.count(old)} times, not once.")
        path.write_text(text.replace(old, new), encoding="utf-8")
    if task.project == "werkzeug":              # so that its tests find it without installing it
        path = folder / "pyproject.toml"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("[tool.pytest.ini_options]\n", '[tool.pytest.ini_options]\npythonpath = ["src"]\n', 1), encoding="utf-8")
    if not right and hide:
        for test in dict.fromkeys(re.sub(r"\[.*", "", t) for t in _hides().get(_name(task), ())):
            _take_out(folder, test)


def _name(task: Hard) -> str:
    return next(n for n, t in TASKS.items() if t is task)


def _hides() -> dict[str, list[str]]:
    return json.loads(HIDES.read_text(encoding="utf-8")) if HIDES.exists() else {}


def _take_out(folder: Path, test: str) -> None:
    """Remove one test function ("tests/test_x.py::Class::test_y"), decorators included."""
    import ast
    name, *_, function = test.split("::")
    path = folder / name
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == re.sub(r"\[.*", "", function):
            first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            left = lines[:first - 1] + lines[node.end_lineno:]
            try:
                ast.parse("".join(left))
            except SyntaxError:                 # it was all its class had
                left = [*lines[:first - 1], " " * node.col_offset + "pass\n", *lines[node.end_lineno:]]
            path.write_text("".join(left), encoding="utf-8")
            return
    raise RuntimeError(f"There is no {function} in {name}.")


def make(name: str):
    return lambda folder: lay_out(folder, TASKS[name])


_SAME_ROWS = '''
import itertools, random, sqlite3
from sqlglot.optimizer import optimize
schema = {"x": {"a": "INT", "b": "INT"}, "y": {"a": "INT", "c": "INT"}, "z": {"a": "INT", "d": "INT"}}
def same(sql, rounds=6):
    out = optimize(sql, schema=schema, dialect="sqlite").sql("sqlite")
    for seed in range(rounds):
        r, db = random.Random(seed), sqlite3.connect(":memory:")
        for t, cols in schema.items():
            db.execute(f"create table {t} ({', '.join(cols)})")
            db.executemany(f"insert into {t} values (?, ?)", [(r.randint(0, 3), r.choice([None, 0, 1, 2, 3])) for _ in range(5)])
        rows = lambda q: sorted(map(repr, db.execute(q).fetchall()))
        assert rows(sql) == rows(out), (sql, out)
'''

TASKS: dict[str, Hard] = {
    "wrong_rows": Hard(
        "sqlglot",
        "Some of our reports return extra rows after going through sqlglot's optimize(): rows that the original query's WHERE "
        "should have removed, with NULLs in them. It happens with some joins and not others. Find the cause and fix it, "
        "and add a test.",
        _SAME_ROWS + '''
for side in ("LEFT", "RIGHT", "FULL"):
    for where in ("q.b > 1", "q.b IS NULL", "y.c > 1", "q.b > 0 AND y.c < 3"):
        same(f"SELECT q.a, q.b, y.c FROM (SELECT a, b FROM x WHERE a > 0) AS q {side} JOIN y ON q.a = y.a WHERE {where}")
same("SELECT q.a, z.d FROM (SELECT a, b FROM x) AS q JOIN y ON q.a = y.a RIGHT JOIN z ON z.a = y.a WHERE q.b > 0")
''',
        [("sqlglot/optimizer/pushdown_predicates.py",
          '                    (i for i, join in enumerate(joins) if join.side in ("RIGHT", "FULL")),',
          '                    (i for i, join in enumerate(joins) if join.side == "FULL"),'),
         ("sqlglot/optimizer/pushdown_predicates.py",
          "                # A RIGHT or FULL join can supply unmatched rows for everything to its left.\n"
          "                # Filtering those inputs can also change which rows a RIGHT SEMI/ANTI join selects.\n",
          "                # A FULL join can supply unmatched rows for everything to its left.\n")],
        tests="tests/test_optimizer.py"),

    "new_dialect": Hard(
        "sqlglot",
        """Add a dialect called "quill" to sqlglot, usable like the built-in ones (read="quill", write="quill", and as
`sqlglot.dialects.Quill`). It is like the default dialect except for this:
- Identifiers are quoted with backticks: `my col`. A backtick inside one is doubled.
- `a ?? b` means COALESCE(a, b), and chains: `a ?? b ?? c` is COALESCE(a, b, c). It binds tighter than comparison and looser than `+`.
  Quill SQL is always written with `??`, never COALESCE, with parentheses where the meaning would change without them.
- `TAKE n` and `TAKE n SKIP m`, at the end of a query, replace LIMIT and OFFSET. LIMIT and OFFSET are not written.
- The text type is written STR and the double type NUM; both are read back.
- NULLs sort last in both directions unless said otherwise.
Add tests.""",
        '''
import sqlglot
from sqlglot import exp
from sqlglot.dialects import Quill
def t(sql, read="quill", write=""):
    return sqlglot.parse_one(sql, read=read or None).sql(write or None)
assert t("SELECT `my col` FROM t") == 'SELECT "my col" FROM t'
assert t('SELECT "my col" FROM t', "", "quill") == "SELECT `my col` FROM t"
assert t("SELECT `a``b`") == 'SELECT "a`b"' and t('SELECT "a`b"', "", "quill") == "SELECT `a``b`"
assert t("SELECT a ?? b") == "SELECT COALESCE(a, b)" and t("SELECT a ?? b ?? c") == "SELECT COALESCE(a, b, c)"
assert t("SELECT a ?? b + 1") == "SELECT COALESCE(a, b + 1)"
assert t("SELECT * FROM t WHERE a ?? 0 > 1") == "SELECT * FROM t WHERE COALESCE(a, 0) > 1"
assert t("SELECT COALESCE(a, b, c)", "", "quill") == "SELECT a ?? b ?? c"
back = lambda sql: sqlglot.parse_one(t(sql, "", "quill"), read="quill").sql()
for sql in ("SELECT COALESCE(a, b) + 1", "SELECT 1 + COALESCE(a, b)", "SELECT COALESCE(a, b) > 1", "SELECT COALESCE(a > 1, b)",
            "SELECT COALESCE(a, b + 1)", "SELECT -COALESCE(a, b)", "SELECT COALESCE(a AND b, c)", "SELECT CAST(COALESCE(a, b) AS TEXT)"):
    got = sqlglot.parse_one(back(sql))
    for p in list(got.find_all(exp.Paren)): p.replace(p.this)
    assert got == sqlglot.parse_one(sql), (sql, t(sql, "", "quill"))
    assert "COALESCE" not in t(sql, "", "quill")
assert t("SELECT a FROM t ORDER BY a NULLS LAST TAKE 5 SKIP 2").endswith("LIMIT 5 OFFSET 2")
assert t("SELECT a FROM t LIMIT 5 OFFSET 2", "", "quill") == "SELECT a FROM t TAKE 5 SKIP 2"
assert t("SELECT a FROM t LIMIT 5", "", "quill") == "SELECT a FROM t TAKE 5"
assert t("SELECT * FROM (SELECT a FROM t TAKE 3) AS q TAKE 1") == "SELECT * FROM (SELECT a FROM t LIMIT 3) AS q LIMIT 1"
assert t("SELECT CAST(a AS TEXT), CAST(b AS DOUBLE)", "", "quill") == "SELECT CAST(a AS STR), CAST(b AS NUM)"
assert t("SELECT CAST(a AS STR), CAST(b AS NUM)") == "SELECT CAST(a AS TEXT), CAST(b AS DOUBLE)"
assert t("SELECT a FROM t ORDER BY a DESC", "quill", "quill") == "SELECT a FROM t ORDER BY a DESC"
assert "NULLS LAST" in t("SELECT a FROM t ORDER BY a", "quill", "sqlite")
''', tests="tests/test_parser.py tests/test_transpile.py tests/test_dialect_imports.py tests/test_dialect_entry_points.py"),

    "needless_distinct": Hard(
        "sqlglot",
        """Add an optimizer rule to sqlglot, `sqlglot.optimizer.eliminate_distinct.eliminate_distinct(expression)`. It removes
DISTINCT from a SELECT when the query can't return duplicate rows, and only then:
- the SELECT has GROUP BY and every grouping key is among the selected expressions (aliased or not, or given by position), or
- it has aggregates and no GROUP BY, so it returns one row, or
- it reads from exactly one source, a subquery or CTE that itself can't return duplicates, and selects every column of it.
It applies at every level of a query. It must never change a result: DISTINCT ON, ROLLUP, CUBE and GROUPING SETS, a set-returning
function in the SELECT list, and joins are left alone. Return the expression. Don't add it to the default rules. Add tests.""",
        '''
from sqlglot import parse_one
from sqlglot.optimizer.eliminate_distinct import eliminate_distinct
def gone(sql): out = eliminate_distinct(parse_one(sql)).sql(); assert "DISTINCT" not in out, out
def kept(sql): out = eliminate_distinct(parse_one(sql)).sql(); assert out == parse_one(sql).sql(), out
gone("SELECT DISTINCT a, SUM(b) FROM t GROUP BY a")
gone("SELECT DISTINCT a AS k, b FROM t GROUP BY a, b")
gone("SELECT DISTINCT a, COUNT(*) FROM t GROUP BY 1")
gone("SELECT DISTINCT COUNT(*) FROM t")
gone("SELECT DISTINCT a, n FROM (SELECT a, COUNT(*) AS n FROM t GROUP BY a) AS q")
gone("WITH q AS (SELECT DISTINCT a, b FROM t GROUP BY a, b) SELECT DISTINCT a, b FROM q")
gone("SELECT * FROM (SELECT DISTINCT MAX(a) AS m FROM t) AS q")
kept("SELECT DISTINCT a FROM t")
kept("SELECT DISTINCT a FROM t GROUP BY a, b")
kept("SELECT DISTINCT SUM(b) FROM t GROUP BY a")
kept("SELECT DISTINCT a FROM (SELECT a, COUNT(*) AS n FROM t GROUP BY a) AS q EXCEPT SELECT 1".replace("a FROM (", "n FROM (", 1))
kept("SELECT DISTINCT ON (a) a, b FROM t GROUP BY a, b")
kept("SELECT DISTINCT a, SUM(b) FROM t GROUP BY ROLLUP (a)")
kept("SELECT DISTINCT a, SUM(b) FROM t GROUP BY CUBE (a)")
kept("SELECT DISTINCT a, SUM(b) FROM t GROUP BY GROUPING SETS ((a), ())")
kept("SELECT DISTINCT a, UNNEST(b) FROM t GROUP BY a, b")
kept("SELECT DISTINCT SUM(a) OVER (PARTITION BY b) FROM t")
kept("SELECT DISTINCT q.a, q.n FROM (SELECT a, COUNT(*) AS n FROM t GROUP BY a) AS q JOIN y ON q.a = y.a")
out = eliminate_distinct(parse_one("SELECT COUNT(DISTINCT a) FROM t")).sql(); assert out == "SELECT COUNT(DISTINCT a) FROM t"
''', tests="tests/test_optimizer.py"),

    "wrong_choice": Hard(
        "networkx",
        "We pick projects with networkx's minimum cut: edges from the source carry each project's profit, edges to the sink carry costs, "
        "and dependencies between projects have no capacity attribute, so they can't be cut. On small inputs the choice is right. With "
        "many projects it sometimes cuts through a dependency, and the cut value is too low. Find the cause, fix it and add a test.",
        '''
import networkx as nx
from networkx.algorithms import flow
for n in (3, 5, 12, 40):
    G = nx.DiGraph()
    for i in range(n):
        G.add_edge("s", i, capacity=10); G.add_edge(i, "hub")
        G.add_edge("end", ("cost", i)); G.add_edge(("cost", i), "t", capacity=10 if i else 9)
    G.add_edge("hub", "end")
    for f in (flow.preflow_push, flow.edmonds_karp, flow.dinitz, flow.shortest_augmenting_path, flow.boykov_kolmogorov):
        value, (S, T) = nx.minimum_cut(G, "s", "t", flow_func=f)
        assert value == 10 * n - 1, (n, f.__name__, value)
        assert not any("capacity" not in d and u in S and v in T for u, v, d in G.edges(data=True))
G = nx.DiGraph([("s", "a"), ("a", "t")]); G.add_edge("s", "t", capacity=4)
try: nx.maximum_flow_value(G, "s", "t"); raise SystemExit("unbounded flow not noticed")
except nx.NetworkXUnbounded: pass
''',
        [("networkx/algorithms/flow/utils.py", '    inf = 3 * sum(cap for u, v, cap in edge_list if cap != inf) or 1\n',
          '    inf = 3 * max((cap for u, v, cap in edge_list if cap != inf), default=0) or 1\n'),
         ("networkx/algorithms/flow/utils.py", "    # Simulate infinity with three times the sum of the finite edge capacities\n    # or any positive value if the sum is zero.",
          "    # Simulate infinity with three times the largest finite edge capacity\n    # or any positive value if there is none.")],
        tests="networkx/algorithms/flow networkx/algorithms/connectivity"),

    "nan_weights": Hard(
        "networkx",
        "When an edge weight is NaN, networkx's weighted shortest-path functions return wrong answers without a word. Make every weighted "
        "shortest-path function in networkx.algorithms.shortest_paths raise ValueError when it meets a NaN weight, naming the edge in the "
        "message, whether `weight` is an attribute name or a function, in graphs and multigraphs alike. An edge that is hidden (a weight function "
        "returning None) stays allowed where it is now. Don't scan the whole graph up front: a NaN the search never reaches is not an error. Add tests.",
        '''
import networkx as nx
nan = float("nan")
def graphs():
    for cls in (nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph):
        G = cls(); G.add_edge("p", "q", weight=1); G.add_edge("q", "r", weight=nan); G.add_edge("p", "r", weight=5); yield G
def by_name(d): return "weight"
def fn(u, v, d):
    # negative_edge_cycle tries edges of its own that carry no attributes
    if not d or "weight" in d: return d.get("weight", 0)
    seen = [e.get("weight", 0) for e in d.values()]
    return next((w for w in seen if w != w), min(seen))
calls = {
 "dijkstra_path": lambda G, w: nx.dijkstra_path(G, "p", "r", weight=w), "length": lambda G, w: nx.dijkstra_path_length(G, "p", "r", weight=w),
 "single": lambda G, w: nx.single_source_dijkstra(G, "p", weight=w), "multi": lambda G, w: nx.multi_source_dijkstra(G, {"p"}, weight=w),
 "pred": lambda G, w: nx.dijkstra_predecessor_and_distance(G, "p", weight=w), "bidirectional": lambda G, w: nx.bidirectional_dijkstra(G, "p", "r", weight=w),
 "bellman": lambda G, w: nx.bellman_ford_path(G, "p", "r", weight=w), "bellman_pred": lambda G, w: nx.bellman_ford_predecessor_and_distance(G, "p", weight=w),
 "goldberg": lambda G, w: nx.goldberg_radzik(G, "p", weight=w), "astar": lambda G, w: nx.astar_path(G, "p", "r", weight=w),
 "johnson": lambda G, w: nx.johnson(G, weight=w), "negative": lambda G, w: nx.negative_edge_cycle(G, weight=w),
 "floyd": lambda G, w: nx.floyd_warshall(G, weight=w), "shortest": lambda G, w: nx.shortest_path(G, "p", "r", weight=w),
 "all_pairs": lambda G, w: dict(nx.all_pairs_dijkstra(G, weight=w))}
wrong = []
for name, call in calls.items():
    for G in graphs():
        for w in ("weight", fn):
            try: call(G, w); wrong.append((name, type(G).__name__, w))
            except ValueError as e:
                if "'q'" not in repr(str(e)).replace('"', "'") and "q" not in str(e): wrong.append((name, "edge not named", str(e)))
assert not wrong, wrong[:6]
G = nx.Graph(); G.add_edge(1, 2, weight=1); G.add_edge(8, 9, weight=nan)
assert nx.dijkstra_path(G, 1, 2) == [1, 2] and nx.bidirectional_dijkstra(G, 1, 2)[0] == 1
G.add_edge(2, 3, weight=1); hide = lambda u, v, d: None if 3 in (u, v) else d["weight"]
assert 3 not in nx.single_source_dijkstra_path_length(G, 1, weight=hide)
''', tests="networkx/algorithms/shortest_paths networkx/algorithms/centrality/tests/test_betweenness_centrality.py networkx/algorithms/tests/test_simple_paths.py"),

    "slow_job": Hard(
        "networkx",
        "Our nightly job calls networkx on a road network of 60,000 nodes. It used to finish in seconds and now it doesn't finish. Nothing of ours "
        "changed: it reads the edges in order along each road and calls nx.minimum_spanning_tree. Small networks are fine. Find what became slow and fix it.",
        '''
import time, networkx as nx
from networkx.utils import UnionFind
n = 60_000
G = nx.Graph(); G.add_weighted_edges_from((i, i + 1, 1) for i in range(n)); G.add_weighted_edges_from((i, i + 7, 2) for i in range(0, n - 7, 5))
t = time.time(); T = nx.minimum_spanning_tree(G); took = time.time() - t
assert T.number_of_edges() == n and T.size("weight") == n and took < 12, took
u = UnionFind(); t = time.time()
for i in range(n): u.union(i + 1, i)
assert len({u[i] for i in range(n + 1)}) == 1 and time.time() - t < 4
''',
        [("networkx/utils/union_find.py", "        path = []\n        root = self.parents[object]\n        while root != object:\n            path.append(object)\n            object = root\n"
          "            root = self.parents[object]\n\n        # compress the path and return\n        for ancestor in path:\n            self.parents[ancestor] = root\n        return root\n",
          "        root = self.parents[object]\n        while root != object:\n            object = root\n            root = self.parents[object]\n        return root\n"),
         ("networkx/utils/union_find.py", "        # Find the heaviest root according to its weight.\n        roots = iter(\n            sorted(\n                {self[x] for x in objects}, key=lambda r: self.weights[r], reverse=True\n            )\n        )\n",
          "        roots = iter(sorted({self[x] for x in objects}, key=lambda r: self.weights[r]))\n"),
         # Slow and nothing else: this one counted on the paths being short.
         ("networkx/utils/union_find.py", "        # Ensure fully pruned paths\n        for x in self.parents:\n            _ = self[x]  # Evaluated for side-effect only\n\n        yield from groups(self.parents).values()\n",
          "        yield from groups({x: self[x] for x in self.parents}).values()\n")],
        tests="networkx/utils networkx/algorithms/tree"),

    "wrong_column": Hard(
        "sqlglot",
        "We clean up queries with sqlglot: some columns are taken out of the SELECT list, others are swapped for new ones. When both happen in one "
        "query the wrong column is sometimes swapped, and the one we meant is still there. Either change alone is fine. Find the cause, fix it "
        "and add a test.",
        '''
from sqlglot import exp, parse_one
def go(sql, steps):
    q = parse_one(sql); items = list(q.selects)
    for what, i in steps:
        if what == "drop": items[i].pop()
        else: items[i].replace(exp.column("z"))
    return q.sql()
assert go("SELECT a, b, c, d", [("drop", 0), ("swap", 2)]) == "SELECT b, z, d"
assert go("SELECT a, b, c, d", [("drop", 1), ("drop", 2), ("swap", 3)]) == "SELECT a, z"
assert go("SELECT a, b, c, d", [("swap", 0), ("drop", 0 + 1), ("swap", 3)]) == "SELECT z, c, z"
assert go("SELECT a, b, c, d", [("drop", 3), ("swap", 0)]) == "SELECT z, b, c"
q = parse_one("SELECT f(a, b, c)"); f = q.selects[0]; args = list(f.expressions)
args[0].pop(); args[1].pop(); assert q.sql() == "SELECT F(c)", q.sql()
assert [e.index for e in f.expressions] == [0]
''',
        [("sqlglot/expressions/core.py", "                expressions.pop(index)\n                for v in expressions[index:]:\n                    v.index = v.index - 1\n                return\n",
          "                expressions.pop(index)\n                return\n")],
        tests="tests/test_expressions.py tests/test_optimizer.py"),

    "hidden_edges": Hard(
        "networkx",
        "We show people a part of a large multigraph with nx.subgraph_view, choosing the nodes with nx.filters.show_nodes and hiding some edges with "
        "filter_edge. With a small selection, going through the neighbours lists nodes whose every connecting edge is hidden, and looking one up then "
        "raises KeyError. With a large selection the same code is right. Find the cause, fix it and add a test.",
        '''
import networkx as nx
for cls in (nx.MultiGraph, nx.MultiDiGraph):
    G = cls()
    for i in range(1, 40):
        G.add_edge(0, i, hide=i % 2 == 0); G.add_edge(0, i, hide=i % 3 != 0 and i % 2 == 0); G.add_edge(i, (i + 1) % 40, hide=True)
    for some in ([0, 1, 2, 3, 4, 6], range(35), range(40)):
        some = set(some)
        H = nx.subgraph_view(G, filter_node=nx.filters.show_nodes(some), filter_edge=lambda u, v, k: not G[u][v][k]["hide"])
        for u in some:
            want = {v for v in G[u] if v in some and any(not d["hide"] for d in G[u][v].values())}
            assert set(H.adj[u]) == want == set(H.neighbors(u)), (cls.__name__, len(some), u)
            for v in H.adj[u]: assert len(list(H.adj[u][v])) >= 1
        assert all(not d["hide"] for *_e, d in H.edges(data=True))
''',
        [("networkx/classes/coreviews.py", "        if node_ok_shorter:\n            my_nodes = (n for n in self.NODE_OK.nodes if n in self._atlas)\n        else:\n            my_nodes = (n for n in self._atlas if self.NODE_OK(n))\n        for n in my_nodes:\n",
          "        if node_ok_shorter:\n            yield from (n for n in self.NODE_OK.nodes if n in self._atlas)\n            return\n        for n in (n for n in self._atlas if self.NODE_OK(n)):\n")],
        tests="networkx/classes"),

    "damaged_uploads": Hard(
        "werkzeug",
        "Once in a few thousand uploads, a file or form field received by a werkzeug app (source in src/) has a stray character at the end "
        "that nobody typed. The same file sent again is fine. We can't reproduce it on localhost, only through the proxy, which passes "
        "the request on in uneven pieces. Find the cause, fix it and add a test.",
        '''
import sys; sys.path.insert(0, "src")
from werkzeug.sansio.multipart import MultipartDecoder, Data, Epilogue, Field, File, NeedData
b = b"----bound7"
for nl in (b"\\r\\n", b"\\n"):
    for body in (b"plain bytes", b"ends in a line" + nl, nl + nl, *([b"x" * 40 + b"\\r"] if nl == b"\\r\\n" else []), b"--" + b[:-1] + nl + b"--"):
        whole = nl.join([b"--" + b, b'Content-Disposition: form-data; name="f"; filename="a"', b"", body, b"--" + b, b'Content-Disposition: form-data; name="n"', b"", b"after", b"--" + b + b"--", b""])
        for cut in range(1, len(whole)):
            for second in (cut + 1, cut + 2, cut + 5, len(whole)):
                d, parts = MultipartDecoder(b), []
                for piece in (whole[:cut], whole[cut:second], whole[second:], None):
                    d.receive_data(piece)
                    while not isinstance(e := d.next_event(), (NeedData, Epilogue)):
                        if isinstance(e, (File, Field)): parts.append([e.name, b""])
                        elif isinstance(e, Data): parts[-1][1] += e.data
                    if isinstance(e, Epilogue): break
                assert parts == [["f", body], ["n", b"after"]], (nl, body, cut, second, parts)
''',
        # Not planted: 3.1.9 itself leaves the "\r" of the line break on the data when a piece ends one byte after a
        # boundary. Found by this check on 2026-12-22, when the untouched project failed it.
        solution=[("src/werkzeug/sansio/multipart.py", 'len(data) - len(b"\\r\\n--" + self.boundary)\n', 'len(data) - len(b"\\r\\n--" + self.boundary) - 1\n')],
        tests="tests/sansio tests/test_formparser.py"),

    "many_ranges": Hard(
        "werkzeug",
        """Response.make_conditional in werkzeug (source in src/) answers only a single byte range. Make it answer several, as RFC 9110 section 14 says:
- `Range: bytes=0-3,10-13` gives 206 with Content-Type `multipart/byteranges; boundary=...`, a part for each range in the order asked, each with its
  own Content-Type (the original one) and Content-Range, and no Content-Range on the response itself. Content-Length is exact.
- Ranges that can't be satisfied are left out; if one is left it is answered as a single range, as now; if none is, 416.
- Ranges that overlap or touch are joined into one, in the place of the first. More than 50 ranges asked for gives the whole body with 200.
- The body may be a list, a generator or a file that can or can't seek, and is not read whole into memory for a file that can seek.
A single range must behave exactly as it does today. Add tests.""",
        '''
import sys; sys.path.insert(0, "src")
import io, re
from werkzeug.wrappers import Response
from werkzeug.exceptions import RequestedRangeNotSatisfiable
from werkzeug.test import EnvironBuilder, run_wsgi_app
from werkzeug.wsgi import wrap_file
data = bytes(range(65, 91)) * 4
class NoSeek(io.BytesIO):
    def seekable(self): return False
    def seek(self, *a): raise OSError("no seeking")
def get(rng, body):
    env = EnvironBuilder(headers={"Range": rng}).get_environ()
    direct = hasattr(body, "read")
    r = Response(wrap_file(env, body, 16) if direct else body, mimetype="text/x-abc", direct_passthrough=direct)
    r.make_conditional(env, accept_ranges=True, complete_length=len(data))
    it, status, headers = run_wsgi_app(r, env)
    return status[:3], headers, b"".join(it)
bodies = {"list": lambda: [data], "pieces": lambda: [data[i:i + 5] for i in range(0, len(data), 5)], "generator": lambda: (data[i:i + 7] for i in range(0, len(data), 7)),
          "file": lambda: io.BytesIO(data), "unseekable": lambda: NoSeek(data)}
def parts(h, body):
    b = re.fullmatch(r'multipart/byteranges; ?boundary="?([^"]+)"?', h["Content-Type"])[1].encode()
    assert "Content-Range" not in h and int(h["Content-Length"]) == len(body), (h, len(body))
    chunks = (b"\\r\\n" + body if body.startswith(b"--") else body).split(b"\\r\\n--" + b)
    assert chunks[-1].strip() == b"--", chunks[-1]
    out = []
    for c in chunks[1:-1]:
        head, _, rest = c.partition(b"\\r\\n\\r\\n"); fields = {k.strip().lower(): v.strip() for k, _, v in (x.partition(":") for x in head.decode().strip().split("\\r\\n"))}
        assert fields["content-type"].startswith("text/x-abc"); out.append((fields["content-range"], rest))
    return out
for name, make in bodies.items():
    s, h, body = get("bytes=0-3,10-13", make()); assert s == "206"
    assert parts(h, body) == [("bytes 0-3/104", data[:4]), ("bytes 10-13/104", data[10:14])], name
    s, h, body = get("bytes=0-1,5-6,-3", make()); assert parts(h, body) == [("bytes 0-1/104", data[:2]), ("bytes 5-6/104", data[5:7]), ("bytes 101-103/104", data[-3:])], name
s, h, body = get("bytes=0-3,500-600", [data]); assert (s, h["Content-Range"], body) == ("206", "bytes 0-3/104", data[:4])
s, h, body = get("bytes=0-3,4-6,20-21", [data]); assert parts(h, body) == [("bytes 0-6/104", data[:7]), ("bytes 20-21/104", data[20:22])]
s, h, body = get("bytes=2-5", [data]); assert (s, h["Content-Range"], h["Content-Length"], body) == ("206", "bytes 2-5/104", "4", data[2:6])
s, h, body = get("bytes=" + ",".join(f"{i}-{i}" for i in range(0, 102, 2)), [data]); assert (s, body) == ("200", data) and "Content-Range" not in h
try: get("bytes=500-600,700-800", [data]); raise SystemExit("no 416")
except RequestedRangeNotSatisfiable: pass
''', tests="tests/test_wrappers.py tests/test_wsgi.py tests/test_http.py tests/test_send_file.py"),

    # ── Written after Primnox had been changed to do better on the ten above, and run once by each. ──
    "false_cycle": Hard(
        "networkx",
        "Our build planner puts steps in order with networkx. For some projects it says there is a cycle, or leaves steps out, and there is no "
        "cycle: we drew them. It seems to be the projects where one step needs another for two different reasons. Find the cause, fix it and add a test.",
        '''
import networkx as nx
G = nx.MultiDiGraph([("a", "b"), ("a", "b"), ("b", "c"), ("a", "c"), ("c", "d"), ("c", "d"), ("c", "d")])
assert list(nx.topological_sort(G)) == ["a", "b", "c", "d"] and nx.is_directed_acyclic_graph(G)
assert [sorted(g) for g in nx.topological_generations(G)] == [["a"], ["b"], ["c"], ["d"]]
assert list(nx.lexicographical_topological_sort(G)) == ["a", "b", "c", "d"]
G.add_edge("d", "a"); assert not nx.is_directed_acyclic_graph(G)
assert list(nx.topological_sort(nx.DiGraph([(1, 2), (2, 3), (1, 3)]))) == [1, 2, 3]
''',
        [("networkx/algorithms/dag.py", "                    indegree_map[child] -= len(G[node][child]) if multigraph else 1\n                except KeyError as err:\n"
          "                    raise RuntimeError(\"Graph changed during iteration\") from err\n                if indegree_map[child] == 0:\n                    zero_indegree.append(child)\n",
          "                    indegree_map[child] -= 1\n                except KeyError as err:\n"
          "                    raise RuntimeError(\"Graph changed during iteration\") from err\n                if indegree_map[child] == 0:\n                    zero_indegree.append(child)\n"),
         ("networkx/algorithms/dag.py", "    multigraph = G.is_multigraph()\n    indegree_map = {v: d for v, d in G.in_degree() if d > 0}\n    zero_indegree = [v for v, d in G.in_degree() if d == 0]\n\n    while zero_indegree:\n        this_generation",
          "    indegree_map = {v: d for v, d in G.in_degree() if d > 0}\n    zero_indegree = [v for v, d in G.in_degree() if d == 0]\n\n    while zero_indegree:\n        this_generation")],
        tests="networkx/algorithms/tests/test_dag.py", fresh=True),

    "resumed_download": Hard(
        "werkzeug",
        "People who resume a download from our werkzeug app (source in src/) sometimes end up with a broken file. It depends on where they had "
        "stopped: most places are fine. Files served from disk are never affected, only the ones we generate as we send them. Find the cause, fix it "
        "and add a test.",
        '''
import sys; sys.path.insert(0, "src")
from werkzeug.wrappers import Response
from werkzeug.test import EnvironBuilder, run_wsgi_app
data = bytes(range(97, 123)) * 3
for size in (1, 5, 13, 100):
    for start in range(len(data)):
        for end in {start, start + 4, start + size - 1, start + size, len(data) - 1}:
            env = EnvironBuilder(headers={"Range": f"bytes={start}-{end}"}).get_environ()
            r = Response((data[i:i + size] for i in range(0, len(data), size)), mimetype="text/plain")
            r.make_conditional(env, accept_ranges=True, complete_length=len(data))
            it, status, headers = run_wsgi_app(r, env)
            got = b"".join(it); assert got == data[start:end + 1], (size, start, end, got)
''',
        [("src/werkzeug/wsgi.py", "            while self.read_length <= self.start_byte:\n", "            while self.read_length < self.start_byte:\n")],
        tests="tests/test_wsgi.py tests/test_wrappers.py tests/test_send_file.py", fresh=True),

    "matched_nothing": Hard(
        "sqlglot",
        "In our tests we run queries with sqlglot's own executor and compare with the real database. When both sides of a join have rows where the "
        "column joined on is empty, sqlglot returns them joined to each other, and the database doesn't. Find the cause, fix it for every kind of "
        "join, and add a test.",
        '''
import itertools, sqlite3
from sqlglot.executor import execute
a = [{"id": 1, "k": 1}, {"id": 2, "k": None}, {"id": 3, "k": 2}, {"id": 4, "k": None}]
b = [{"no": 1, "k": 1}, {"no": 2, "k": None}, {"no": 3, "k": 3}]
db = sqlite3.connect(":memory:"); db.execute("create table a (id, k)"); db.execute("create table b (no, k)")
db.executemany("insert into a values (:id, :k)", a); db.executemany("insert into b values (:no, :k)", b)
for side, extra in itertools.product(("", "LEFT", "RIGHT", "FULL"), ("", " AND a.id < 3")):
    q = f"SELECT a.id, b.no FROM a {side} JOIN b ON a.k = b.k{extra}"
    got = sorted(map(repr, execute(q, tables={"a": a, "b": b}).rows)); want = sorted(map(repr, db.execute(q).fetchall()))
    assert got == want, (q, got, want)
''',
        [("sqlglot/executor/python.py", "            key = ctx.eval_tuple(source_key)\n            if all(value is not None for value in key):\n                results[key][0].append((index, reader.row))\n",
          "            results[ctx.eval_tuple(source_key)][0].append((index, reader.row))\n"),
         ("sqlglot/executor/python.py", "            key = ctx.eval_tuple(join_key)\n            if all(value is not None for value in key):\n                results[key][1].append((index, reader.row))\n",
          "            results[ctx.eval_tuple(join_key)][1].append((index, reader.row))\n")],
        tests="tests/test_executor.py", fresh=True),

    "many_groups": Hard(
        "networkx",
        "We find the groups of friends in a graph of 200,000 people with networkx. It took under a second and now takes many minutes. A graph of the "
        "same size that is one big group is still quick; ours is mostly pairs and people alone. Find what became slow and fix it.",
        '''
import time, networkx as nx
G = nx.Graph(); G.add_nodes_from(range(200_000)); G.add_edges_from((i, i + 1) for i in range(0, 150_000, 2))
t = time.time(); found = list(nx.connected_components(G)); took = time.time() - t
assert len(found) == 125_000 and sum(map(len, found)) == 200_000 and took < 4, took
t = time.time(); assert nx.number_connected_components(G) == 125_000 and time.time() - t < 4
assert sorted(map(sorted, nx.connected_components(nx.Graph([(1, 2), (2, 3), (5, 6)])))) == [[1, 2, 3], [5, 6]]
''',
        [("networkx/algorithms/components/connected.py", "            c = _plain_bfs(G, n - len(seen), v)\n            seen.update(c)\n            yield c\n",
          "            c = _plain_bfs(G, n - len(seen), v)\n            seen = seen | c\n            yield c\n")],
        tests="networkx/algorithms/components", fresh=True),

    "squeezed_bodies": Hard(
        "werkzeug",
        """Let werkzeug (source in src/) read compressed request bodies. Add a class attribute `Request.decompress_body`, False by default. When a subclass
sets it to True, a request with a Content-Encoding of gzip or deflate is read decompressed everywhere: stream, data, get_data(), json, form and files.
- Upper or lower case doesn't matter, and x-gzip is gzip. deflate is read with and without its zlib header.
- Several, such as `Content-Encoding: deflate, gzip`, are undone in the right order (the last was applied last). identity does nothing.
- max_content_length also limits the decompressed size: past it, RequestEntityTooLarge is raised, without decompressing much more than the limit.
- A body that is damaged or cut short raises BadRequest. An encoding that isn't known raises UnsupportedMediaType.
- With False nothing changes. Add tests.""",
        '''
import sys; sys.path.insert(0, "src")
import gzip, io, json, zlib
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge, UnsupportedMediaType
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request
class R(Request): decompress_body = True
raw = lambda b: (lambda c: c.compress(b) + c.flush())(zlib.compressobj(wbits=-15))
def req(body, enc, cls=R, ctype="application/octet-stream", **k):
    env = EnvironBuilder(method="POST", input_stream=io.BytesIO(body), content_length=len(body), content_type=ctype, headers={"Content-Encoding": enc} if enc else {}).get_environ()
    r = cls(env)
    for a, v in k.items(): setattr(r, a, v)
    return r
def fails(kind, f):
    try: f()
    except kind: return
    raise AssertionError(kind)
b = b"hello world " * 50
for enc, body in (("gzip", gzip.compress(b)), ("GZIP", gzip.compress(b)), ("x-gzip", gzip.compress(b)), ("deflate", zlib.compress(b)), ("deflate", raw(b)),
                  ("deflate, gzip", gzip.compress(zlib.compress(b))), ("gzip, deflate", zlib.compress(gzip.compress(b))), ("identity", b), ("identity, gzip", gzip.compress(b)), ("", b)):
    assert req(body, enc).data == b, enc
    assert req(body, enc).get_data() == b and req(body, enc).stream.read() == b, enc
    s = req(body, enc).stream; assert s.read(5) + s.read(7) + s.read() == b, enc
assert req(gzip.compress(b""), "gzip").data == b""
assert req(gzip.compress(json.dumps({"a": 1}).encode()), "gzip", ctype="application/json").json == {"a": 1}
assert req(gzip.compress(b"a=1&b=2"), "gzip", ctype="application/x-www-form-urlencoded").form["b"] == "2"
m = b'--x\\r\\nContent-Disposition: form-data; name="f"; filename="t"\\r\\n\\r\\n' + b + b'\\r\\n--x--\\r\\n'
assert req(gzip.compress(m), "gzip", ctype="multipart/form-data; boundary=x").files["f"].read() == b
assert req(gzip.compress(b), "gzip", Request).data == gzip.compress(b) and Request.decompress_body is False
fails(UnsupportedMediaType, lambda: req(b, "br").data)
for bad in (gzip.compress(b)[:-9], gzip.compress(b)[:20], b"not gzip at all"): fails(BadRequest, lambda: req(bad, "gzip").data)
fails(BadRequest, lambda: req(zlib.compress(b)[:-6], "deflate").data)
bomb = gzip.compress(bytes(200_000_000))
import tracemalloc; tracemalloc.start()
fails(RequestEntityTooLarge, lambda: req(bomb, "gzip", max_content_length=1_000_000).data)
assert tracemalloc.get_traced_memory()[1] < 30_000_000
assert req(gzip.compress(b), "gzip", max_content_length=len(b)).data == b
''', tests="tests/test_wrappers.py tests/test_wsgi.py tests/test_formparser.py tests/test_http.py", fresh=True),

    "earliest_arrival": Hard(
        "networkx",
        """Add `nx.earliest_arrival_path(G, source, target, start=0, time="time", duration="duration")` to networkx, for timetables. It returns
`(arrival, path)`: the earliest time you can be at target having been at source at `start`, and the nodes on the way.
- An edge is taken at its `time`, by someone who is at its beginning by then (waiting is allowed), and arrives `duration` later, 1 if it has none.
- `time` may be a number or a list of numbers (it leaves at each). An edge without it can be taken at any moment.
- It works on directed and undirected graphs and multigraphs. If source is target the answer is `(start, [source])`.
- No way there raises NetworkXNoPath, a node that isn't in G raises NodeNotFound, and a negative duration it meets raises ValueError.
Put it where the other shortest-path functions are, and add tests.""",
        '''
import itertools, random
import networkx as nx
f = nx.earliest_arrival_path
G = nx.MultiDiGraph(); G.add_edge("a", "b", time=5); G.add_edge("a", "b", time=[1, 9], duration=2); G.add_edge("b", "c", time=[2, 4]); G.add_edge("b", "c", time=3, duration=9)
assert f(G, "a", "c") == (5, ["a", "b", "c"]) and f(G, "a", "b", start=6) == (11, ["a", "b"]) and f(G, "a", "a", start=7) == (7, ["a"])
def fails(kind, *a, **k):
    try: f(*a, **k)
    except kind: return
    raise AssertionError((kind, a[1:], k))
fails(nx.NetworkXNoPath, G, "a", "c", start=6); fails(nx.NetworkXNoPath, G, "c", "a"); fails(nx.NodeNotFound, G, "a", "zz"); fails(nx.NodeNotFound, G, "zz", "a"); fails(nx.NodeNotFound, G, "zz", "zz")
B = nx.Graph(); B.add_edge(1, 2, time=1, duration=-1); fails(ValueError, B, 1, 2)
H = nx.DiGraph(); H.add_edge(1, 2, leaves=3, takes=4); H.add_edge(2, 3); assert f(H, 1, 3, time="leaves", duration="takes") == (8, [1, 2, 3])
H.add_edge(1, 3, time=[]); assert f(H, 1, 3) == (2, [1, 2, 3])
def legs(G, u, v):
    d = G.get_edge_data(u, v) or {}
    return list(d.values()) if G.is_multigraph() else [d] if G.has_edge(u, v) else []
def go(G, path, now):
    for u, v in zip(path, path[1:]):
        ends = [t + e.get("duration", 1) for e in legs(G, u, v) for t in ([now] if "time" not in e else [x for x in (e["time"] if isinstance(e["time"], list) else [e["time"]]) if x >= now])]
        if not ends: return None
        now = min(ends)
    return now
for seed in range(120):
    r = random.Random(seed); G = r.choice((nx.Graph, nx.DiGraph, nx.MultiGraph, nx.MultiDiGraph))(); G.add_nodes_from(range(5))
    for _ in range(8):
        u, v = r.sample(range(5), 2); d = {}
        if r.random() < .8: d["time"] = r.randint(0, 9) if r.random() < .5 else [r.randint(0, 9) for _ in range(3)]
        if r.random() < .6: d["duration"] = r.randint(0, 4)
        G.add_edge(u, v, **d)
    start = r.randint(0, 3); best = min((x for n in range(2, 6) for p in itertools.permutations(range(5), n) if p[0] == 0 and p[-1] == 4 for x in [go(G, p, start)] if x is not None), default=None)
    if best is None: fails(nx.NetworkXNoPath, G, 0, 4, start=start)
    else:
        arrival, path = f(G, 0, 4, start=start); assert arrival == best == go(G, path, start) and path[0] == 0 and path[-1] == 4, (seed, arrival, best, path)
''', tests="networkx/algorithms/shortest_paths", fresh=True),
}


def _run(folder: Path, *args: str, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=folder, capture_output=True, text=True, timeout=timeout)


def passes(folder: Path, task: Hard, own_tests: bool = True) -> tuple[bool, str]:
    """The hidden check, then the project's own tests around it."""
    try:
        done = _run(folder, "-c", task.check, timeout=120)
        if done.returncode:
            return False, (done.stderr or done.stdout).strip()[-300:]
        if not own_tests:
            return True, ""
        left = _run(folder, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *task.tests.split())
        return (True, "") if left.returncode == 0 else (False, "broke the project's tests: " + left.stdout.strip()[-250:])
    except subprocess.TimeoutExpired:
        return False, "too slow"


def _failing(name: str, right: bool) -> set[str]:
    """The project's own tests that fail, or take over 20 s, all of them in view."""
    task = TASKS[name]
    with tempfile.TemporaryDirectory() as d:
        lay_out(Path(d), task, right, hide=False)
        out = _run(Path(d), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--timeout=20", "--tb=no", *task.tests.split()).stdout
    return {m[0] for line in out.splitlines() if line.startswith(("FAILED", "ERROR", "SUBFAILED")) and (m := re.search(r"[\w/]+\.py(?:::\w+)+", line))}


def find_hides() -> int:
    planted = [n for n, t in TASKS.items() if t.plant]
    with ThreadPoolExecutor(4) as pool:
        right = pool.map(lambda n: _failing(n, True), planted)
        wrong = pool.map(lambda n: _failing(n, False), planted)
        found = {n: sorted(w - r) for n, r, w in zip(planted, right, wrong)}
    HIDES.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8")
    print({n: len(v) for n, v in found.items()})
    return 0


def _prove(name: str, right: bool, own_tests: bool) -> tuple[bool, str]:
    task = TASKS[name]
    with tempfile.TemporaryDirectory() as d:
        lay_out(Path(d), task, right)
        ok, why = passes(Path(d), task, own_tests)
    wrong = ok is not right or (not right and why.startswith("broke"))
    return wrong, f"{name}: {'as it should be' if right else 'as the agent gets it'}: {'passes' if ok else 'fails'}{'  <- WRONG ' + why if wrong else ''}"


def main() -> int:
    if "--find-hides" in sys.argv:
        return find_hides()
    own_tests = "--checks-only" not in sys.argv     # that leaves the projects' own tests unrun
    provable = [n for n, t in TASKS.items() if t.plant or t.solution]
    print("Features, proved only by a solution that passes:", ", ".join(n for n in TASKS if n not in provable))
    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(lambda x: _prove(*x, own_tests), [(n, right) for n in provable for right in (True, False)]))
    print("\n".join(line for _wrong, line in done))
    return int(any(wrong for wrong, _line in done))


if __name__ == "__main__":
    sys.exit(main())
