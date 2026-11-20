"""The knowledge graph store.

Nodes and edges live in primnox.db alongside everything else, so a graph write
and its event commit together (CRS §4.1). That is the whole reason this mirrors
Graphify's output instead of querying `graphify-out/graph.json` over MCP.

Retrieval returns CITATIONS, not prose. A hit is `NODE label [src=file loc=L58]`
and the caller reads the file. For code that beats inlining source: file:line is
a cheap follow-up, and the model spends its budget on the answer rather than on
paragraphs it may not need.
"""
from __future__ import annotations

import json
import time
from collections import deque

from ..ids import EDGE, NODE, new_id
from ..storage import db

now_ms = lambda: int(time.time() * 1000)

GLOBAL = "*"

# Cheap and deliberate: the callers of this module budget in tokens, and a
# tokenizer dependency here would buy accuracy nobody spends.
def _tune(key):
    from ..settings import tunables
    return tunables.get(key)


# Deliberately the SAME tunable the context service estimates with. This module
# converts a token budget back into characters, and the context service converts
# the rendered block back into tokens — two halves of one sum. A local constant
# here read 4 while the context service read 3.5, so every block came out ~14%
# over the budget reserved for it, and an oversized retrieval block is not
# trimmed by the caller, it is dropped whole.


def _derive_type(node: dict) -> str:
    """Graphify emits no `type`; it emits shape flags. Map them.

    `_callable_class` before `_callable`: a class is callable in Python and
    carries both flags, so testing `_callable` first would file every class as
    a function.
    """
    if node.get("_callable_class"):
        return "class"
    if node.get("_callable"):
        return "function"
    file_type = node.get("file_type")
    if file_type == "rationale":
        return "rationale"
    if file_type == "document":
        return "section"
    if node.get("source_location") == "L1":
        return "file"
    return "entity"


# ── Writes ───────────────────────────────────────────────────────────────────
def upsert_node(
    conn,
    *,
    key: str,
    label: str,
    type: str,
    scope: str = GLOBAL,
    file_type: str | None = None,
    source_file: str | None = None,
    source_location: str | None = None,
    asset_id: str | None = None,
    workspace_id: str | None = None,
    metadata: dict | None = None,
) -> str:
    """Insert or refresh one node; returns its internal id.

    Keyed on (scope, key) where `key` is Graphify's stable slug, which makes a
    re-import an update rather than a duplicate.
    """
    ts = now_ms()
    row = conn.execute(
        "SELECT id FROM knowledge_nodes WHERE scope=? AND key=?", (scope, key)
    ).fetchone()
    if row:
        conn.execute(
            "UPDATE knowledge_nodes SET label=?, type=?, file_type=?, source_file=?,"
            "       source_location=?, metadata=?, updated_at=? WHERE id=?",
            (label, type, file_type, source_file, source_location,
             json.dumps(metadata) if metadata else None, ts, row["id"]),
        )
        return row["id"]

    node_id = new_id(NODE)
    conn.execute(
        "INSERT INTO knowledge_nodes"
        " (id,label,key,type,file_type,source_file,source_location,scope,"
        "  asset_id,workspace_id,salience,metadata,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,0,?,?,?)",
        (node_id, label, key, type, file_type, source_file, source_location, scope,
         asset_id, workspace_id, json.dumps(metadata) if metadata else None, ts, ts),
    )
    return node_id


def upsert_edge(
    conn,
    *,
    source_id: str,
    target_id: str,
    relation: str,
    confidence: str,
    context: str = "",
    weight: float = 1.0,
    confidence_score: float | None = None,
    source_file: str | None = None,
    source_location: str | None = None,
    chunk_id: str | None = None,
) -> str | None:
    """Insert one edge, or strengthen the existing one. None if refused.

    A self-edge is dropped rather than raised: recursive functions produce them
    routinely and they carry no retrieval value, so failing the build over one
    would trade a whole graph for a node the walk already has.
    """
    if source_id == target_id:
        return None

    existing = conn.execute(
        "SELECT id, weight FROM knowledge_edges"
        " WHERE source_id=? AND target_id=? AND relation=? AND context=?",
        (source_id, target_id, relation, context),
    ).fetchone()
    if existing:
        # Repeated observation is evidence. Graphify emits one edge per call
        # site, so N calls from A to B should outrank a single mention.
        conn.execute(
            "UPDATE knowledge_edges SET weight=? WHERE id=?",
            (existing["weight"] + weight, existing["id"]),
        )
        return existing["id"]

    edge_id = new_id(EDGE)
    conn.execute(
        "INSERT INTO knowledge_edges"
        " (id,source_id,target_id,relation,context,confidence,confidence_score,"
        "  weight,source_file,source_location,chunk_id,created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (edge_id, source_id, target_id, relation, context, confidence,
         confidence_score, weight, source_file, source_location, chunk_id, now_ms()),
    )
    return edge_id


def clear_scope(conn, scope: str) -> int:
    """Drop a scope's nodes. Edges follow by cascade."""
    n = conn.execute("SELECT COUNT(*) AS c FROM knowledge_nodes WHERE scope=?",
                     (scope,)).fetchone()["c"]
    conn.execute("DELETE FROM knowledge_nodes WHERE scope=?", (scope,))
    return n


# ── Reads ────────────────────────────────────────────────────────────────────
def find_nodes(query: str, *, scope: str | None = None, limit: int | None = None) -> list[dict]:
    """Seed lookup: exact key, then label prefix, then substring.

    Ordered by tier so an exact hit is never buried under fuzzy ones, and by
    salience within a tier.
    """
    q = query.strip().lower()
    if not q:
        return []
    sql = (
        "SELECT *, CASE WHEN lower(key)=:q THEN 0"
        "              WHEN lower(label)=:q THEN 1"
        "              WHEN lower(label) LIKE :pre THEN 2"
        "              ELSE 3 END AS tier"
        "  FROM knowledge_nodes"
        " WHERE lower(key)=:q OR lower(label) LIKE :sub OR lower(key) LIKE :sub"
    )
    params: dict = {"q": q, "pre": f"{q}%", "sub": f"%{q}%"}
    if scope:
        sql += " AND scope=:scope"
        params["scope"] = scope
    sql += " ORDER BY tier, salience DESC, label LIMIT :limit"
    params["limit"] = limit or _tune("knowledge.seed_limit")
    return [dict(r) for r in db.connect().execute(sql, params)]


def neighbours(node_id: str, *, relation: str | None = None) -> list[dict]:
    """One hop, both directions, with the edge that got us there."""
    sql = (
        "SELECT e.relation, e.context, e.confidence, e.weight,"
        "       e.source_file AS edge_file, e.source_location AS edge_loc,"
        "       n.*, :nid AS from_id,"
        "       CASE WHEN e.source_id=:nid THEN 'out' ELSE 'in' END AS direction"
        "  FROM knowledge_edges e"
        "  JOIN knowledge_nodes n"
        "    ON n.id = CASE WHEN e.source_id=:nid THEN e.target_id ELSE e.source_id END"
        " WHERE e.source_id=:nid OR e.target_id=:nid"
    )
    params: dict = {"nid": node_id}
    if relation:
        sql += " AND e.relation=:rel"
        params["rel"] = relation
    sql += " ORDER BY e.weight DESC, n.label"
    return [dict(r) for r in db.connect().execute(sql, params)]


def walk(seeds: list[str], *, depth: int | None = None, limit: int | None = None,
         relation: str | None = None) -> tuple[list[dict], list[dict]]:
    """Breadth-first from seed node ids. Returns (nodes, edges).

    Breadth-first and not depth-first because the useful answer to "where is X
    used" is X's immediate surroundings; a deep path through one branch buries
    the direct callers under transitive ones.
    """
    depth = depth or _tune("knowledge.walk_depth")
    limit = limit or _tune("knowledge.walk_limit")
    conn = db.connect()
    seen: dict[str, dict] = {}
    edges: list[dict] = []
    edge_keys: set[tuple] = set()

    for sid in seeds:
        row = conn.execute("SELECT * FROM knowledge_nodes WHERE id=?", (sid,)).fetchone()
        if row:
            seen[sid] = dict(row) | {"hops": 0}

    frontier = deque((sid, 0) for sid in seen)
    while frontier and len(seen) < limit:
        nid, hops = frontier.popleft()
        if hops >= depth:
            continue
        for nb in neighbours(nid, relation=relation):
            key = (nid, nb["id"], nb["relation"], nb["context"])
            if key not in edge_keys:
                edge_keys.add(key)
                edges.append(nb)
            if nb["id"] not in seen:
                if len(seen) >= limit:
                    break
                seen[nb["id"]] = nb | {"hops": hops + 1}
                frontier.append((nb["id"], hops + 1))
    return list(seen.values()), edges


def render(nodes: list[dict], edges: list[dict], *, token_budget: int | None = None) -> str:
    """Format a subgraph as citation lines, trimmed to a token budget.

    Nodes first: they are the answer's anchors, and a truncation that ate them
    would leave edges referring to labels the model never saw.
    """
    # Imported here so that loading the graph does not load the context
    # service and the model gateway behind it.
    from ..context.service import chars_within

    token_budget = token_budget or _tune("knowledge.query_tokens")
    lines: list[str] = []
    for n in sorted(nodes, key=lambda x: (x.get("hops", 0), -x.get("weight", 0) or 0)):
        loc = f" loc={n['source_location']}" if n.get("source_location") else ""
        src = f" src={n['source_file']}" if n.get("source_file") else ""
        lines.append(f"NODE {n['label']} [{n['type']}{src}{loc}]")

    by_id = {n["id"]: n for n in nodes}
    for e in edges:
        other = by_id.get(e["id"])
        if other is None:
            continue
        origin = by_id.get(e["from_id"])
        a = origin["label"] if origin else e["from_id"]
        b = other["label"]
        if e.get("direction") == "in":
            a, b = b, a
        ctx = f" ctx={e['context']}" if e.get("context") else ""
        at = f" at={e['edge_file']}:{e['edge_loc']}" if e.get("edge_loc") else ""
        lines.append(f"EDGE {a} --{e['relation']} [{e['confidence']}{ctx}]--> {b}{at}")

    # Cut by the same estimate the budget was reserved with: graph lines are
    # paths, line numbers and arrows, which cost more tokens per character
    # than prose, so a character count ran over the share computed for them.
    out = "\n".join(lines)
    fit = max(200, chars_within(out, token_budget))
    if len(out) > fit:
        cut = out[:fit].rfind("\n")
        out = out[: cut if cut > 0 else fit] + "\n… (truncated to budget)"
    return out


# Measured live, 2026-08-30: a user asked an ordinary question about their
# own uploaded files — "read these files for me", nothing to do with any
# codebase — and the single-word fallback below tried "these" first (the
# longest word), which happened to match exactly 2 nodes: two unrelated
# docstring sentences that each contain the word "these" in passing
# ("...none of these execute anything themselves", "...which of these
# assets already have nodes..."). A LOW match count was read as "specific
# enough" and both got walked into context anyway.
#
# The match-count guard below (added first, kept because it catches a
# different failure) would not have stopped this one — "these" is not
# common IN THIS CORPUS, it is a stopword, which is a property of the
# word, not of how often it happens to appear. This is a closed, standard,
# well-known set — the finite kind of list this file already trusts
# elsewhere (see _NEVER_SCRUB / _COUNTRY_NAMES in privacy/mirror.py for
# the same reasoning) — so filtered by membership, not by measuring this
# corpus specifically.
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "this", "that", "these", "those", "here", "there",
    "for", "with", "from", "into", "onto", "about", "over", "under",
    "and", "or", "but", "not", "no", "nor",
    "have", "has", "had", "do", "does", "did",
    "will", "would", "can", "could", "should", "shall", "may", "might", "must",
    "you", "your", "yours", "me", "my", "mine", "we", "our", "ours",
    "it", "its", "they", "their", "them", "he", "him", "his", "she", "her",
    "what", "which", "who", "whom", "whose", "when", "where", "why", "how",
    "please", "just", "some", "any", "all", "each", "every", "other",
}

# A single-word fallback seed that alone matches more nodes than this isn't
# naming anything specific — it's a common word that happens to appear all
# over the indexed text (comments, docstrings, prose), and every match past
# this is noise, not signal.
#
# Measured the same afternoon: the single-word fallback next tried "files",
# which alone matched 48 nodes in THIS project's own indexed source
# (builtins.py, registry.py, runtime.py...). The walk from those seeds
# pulled Primnox's own internal function names into context, and the model
# cited them back at the user as if they were relevant —
# "_search_assets()", "builtins.py" — in a conversation that was never
# about this codebase at all.
#
#   'files' 48   'read' 42   'data' 45   'work' 50   — measured, too generic
#   'these' 2    'help' 2    'project' 4              — measured, specific enough
#   ('these' is excluded above regardless, by the stopword list — a low
#   count here does not mean a word is a meaningful seed, only that this
#   particular corpus does not happen to repeat it often)
#
# 15 sits in the gap: comfortably above every specific term measured,
# comfortably below every generic one. A real, narrow seed staying under it
# is the common case — this only cuts off a word whose fan-out already says
# it isn't one.
_SEED_FALLBACK_MAX_MATCHES = 15

# One more residual case, same afternoon: with both guards above in place,
# "please help me with these files" STILL leaked — "help" survives both
# (not a stopword, and only 2 matches, well under the ceiling), but both of
# its matches are pure coincidence: a `rationale` sentence that happens to
# contain the word "helper" mid-explanation, and one whose label is a
# 60-character description, not a name. A low match count says a word is
# rare in this corpus; it says nothing about whether the thing it rarely
# matches is what the word actually meant.
#
# `rationale` nodes are prose BY CONSTRUCTION (a "why", not a "what" —
# see privacy/mirror.py's own comments for the same shape of thing), so an
# isolated common word landing inside one is close to guaranteed noise. The
# PRIMARY search two lines up is left alone — the user's exact phrase
# matching a rationale sentence in full is real signal, worth keeping — this
# only narrows what a single bare fallback word is allowed to seed from.
_FALLBACK_EXCLUDED_TYPES = {"rationale"}


def query(question: str, *, scope: str | None = None, depth: int = 2,
          token_budget: int | None = None, relation: str | None = None) -> str:
    """The retrieval entry point: question in, citation lines out."""
    seeds = find_nodes(question, scope=scope)
    if not seeds:
        words = [w for w in question.split() if w.lower().strip(".,!?;:'\"") not in _STOPWORDS]
        for word in sorted(words, key=len, reverse=True)[:3]:
            if len(word) > 3:
                candidates = find_nodes(word, scope=scope, limit=_SEED_FALLBACK_MAX_MATCHES + 1)
                if len(candidates) > _SEED_FALLBACK_MAX_MATCHES:
                    continue  # too generic to be a real seed — see the note above
                candidates = [c for c in candidates if c.get("type") not in _FALLBACK_EXCLUDED_TYPES]
                if candidates:
                    seeds = candidates
                    break
    if not seeds:
        return ""
    nodes, edges = walk([s["id"] for s in seeds], depth=depth, relation=relation)
    return render(nodes, edges, token_budget=token_budget)


def stats(scope: str | None = None) -> dict:
    conn = db.connect()
    where, params = ("WHERE scope=?", (scope,)) if scope else ("", ())
    nodes = conn.execute(f"SELECT COUNT(*) AS c FROM knowledge_nodes {where}", params).fetchone()["c"]
    edges = conn.execute(
        "SELECT COUNT(*) AS c FROM knowledge_edges e"
        + (" JOIN knowledge_nodes n ON n.id=e.source_id WHERE n.scope=?" if scope else ""),
        params,
    ).fetchone()["c"]
    by_conf = {r["confidence"]: r["c"] for r in conn.execute(
        "SELECT confidence, COUNT(*) AS c FROM knowledge_edges GROUP BY confidence")}
    return {"nodes": nodes, "edges": edges, "by_confidence": by_conf}
