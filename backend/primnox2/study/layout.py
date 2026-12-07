"""Where everything goes, as a pure function of the plan and engine states.

The renderer draws coordinates it is given and animates between frames by
object id. Keeping layout here means "the same plan always draws the same
picture" is testable, and a tree node glides to its new place after a
rotation because its id is the same and its coordinates changed.

Units are canvas units (roughly CSS px at 100% zoom). Everything is laid out
from the top-left; the renderer fits the frame's width and height to its view.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace

from . import shapes
from .validate import Report

MARGIN = 32
TREE_GAP_X = 80   # the design board's spacing: 80 across, 70 down
TREE_GAP_Y = 70
GRAPH_CHAR_W = 9
GRAPH_PAD_X = 22
CELL_GAP = 8
POINTER_GAP = 10
LIBRARY_GAP = 24
SKETCH_ROW_W = 800            # a row of sketches wraps before it is wider than this
DEFAULT_ARRAY_SHOWN = 40
# Diagrams read left to right: a column per rank, parts stacked in it.
PART_CHAR_W = 8.5
PART_PAD_X = 28
PART_MIN_W = 72
PART_MAX_W = 170
PART_WRAP = 14           # a label longer than this wraps onto two lines
PART_LINE_H = 16
DIAGRAM_GAP_X = 64
DIAGRAM_GAP_Y = 28
LINK_LABEL_CHAR_W = 6.5
LINK_LABEL_PAD = 24
# Sequences: an actor per column, a message per row below them.
ACTOR_MIN_W = 84
ACTOR_MAX_W = 160
ACTOR_GAP_MIN = 120
ACTOR_GAP_MAX = 260
ACTOR_CLEAR = 20          # space between two actor boxes side by side
MESSAGE_GAP = 32
MESSAGE_TOP = 20
MESSAGE_LABEL_PAD = 12
# A long exchange shows its latest messages; the card stays readable and the
# learner has already watched the earlier ones go by.
MESSAGES_SHOWN = 5
# Maths: the working is a column of typeset lines, the move that made each
# one in a column beside it, and a plot to the right. Widths are estimated
# from the readable text, generously; the renderer shrinks a line that
# typesets wider than its box.
FORMULA_CHAR_W = 8.5
FORMULA_PAD = 12
FORMULA_MIN_W = 48
FORMULA_H = 34
FORMULA_TALL_H = 52       # a fraction stands taller
FORMULA_GAP = 10
MOVE_GAP = 20
MOVE_CHAR_W = 6.5
LINES_SHOWN = 6
PLOT_GAP = 36
PLOT_W = 260
PLOT_H = 160
TICK_W = 30
TICK_H = 14
TICK_GAP = 4
LABEL_CHAR_W = 6.5
POINT_R = 5
MAX_TICKS = 8


@dataclass(frozen=True)
class Placed:
    id: str
    shape: str
    x: float
    y: float
    w: float
    h: float
    text: str = ""
    kind: str = "engine"          # engine | library
    # What the engine knows about the object beyond its label, drawn beside
    # it: a tree node's balance, a graph node's visit order.
    badge: str = ""
    tone: str = ""                # alert | visited | frontier | ""
    # Maths only: the line as LaTeX for the renderer to typeset (text stays
    # the readable form), and a plot's lines and curve as SVG path data in
    # the object's own coordinates.
    tex: str = ""
    path: str = ""
    # A sketch only: {"strokes": [path data], "words": [...]} in a 0..100 box,
    # already through study/sketch.py. The box is w x w, so strokes are not
    # stretched.
    sketch: dict | None = None


# Left out of a frame when empty, so engines without them send what they did.
_OPTIONAL = ("tex", "path", "sketch")


def _object_dict(o: Placed) -> dict:
    return {k: v for k, v in asdict(o).items() if v or k not in _OPTIONAL}


@dataclass(frozen=True)
class Link:
    src: str
    dst: str
    label: str = ""
    kind: str = "edge"            # edge (engine structure) | connect (plan)
    directed: bool = False
    tone: str = ""                # now: the arrow this step added


@dataclass
class Frame:
    objects: list[Placed] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    highlight: list[str] = field(default_factory=list)
    width: float = 0.0
    height: float = 0.0
    # The engine step this frame shows ("insert", "rotate_right", "compare"),
    # so a code view can mark the line that did it. Empty for a beat with no
    # engine step.
    kind: str = ""

    def to_dict(self) -> dict:
        return {"objects": [_object_dict(o) for o in self.objects],
                "links": [asdict(l) for l in self.links],
                "highlight": list(self.highlight), "width": self.width, "height": self.height,
                "kind": self.kind}


def _size(shape: str) -> tuple[int, int]:
    return shapes.SHAPES[shape].size


# ── engine layouts ───────────────────────────────────────────────────────────
def _tree(state: dict) -> tuple[list[Placed], list[Link]]:
    w, h = _size("tree_node")
    objects: list[Placed] = []
    links: list[Link] = []
    order = [0]
    balance = state.get("balance") or {}
    show_balance = state.get("balanced", True)

    def walk(node, depth, parent):
        if node is None:
            return
        walk(node["left"], depth + 1, node)
        bal = balance.get(str(node["key"]), 0)
        objects.append(Placed(f"n{node['key']}", "tree_node",
                              MARGIN + order[0] * TREE_GAP_X, MARGIN + depth * TREE_GAP_Y,
                              w, h, str(node["key"]),
                              badge=(f"+{bal}" if bal > 0 else str(bal)) if show_balance else "",
                              tone="alert" if show_balance and abs(bal) > 1 else ""))
        order[0] += 1
        walk(node["right"], depth + 1, node)
        if parent is not None:
            links.append(Link(f"n{parent['key']}", f"n{node['key']}"))

    walk(state.get("tree"), 0, None)
    links.sort(key=lambda l: (l.src, l.dst))
    return objects, links


def _row(values: list, max_shown: int, y: float = MARGIN) -> list[Placed]:
    """Array cells left to right. Past `max_shown`, the first and last halves
    are kept and an ellipsis cell marks the gap, so the ends stay visible."""
    w, h = _size("array_cell")
    n = len(values)
    if n <= max_shown:
        shown = list(range(n))
        gap_after = None
    else:
        head = max_shown // 2
        tail = max_shown - head
        shown = list(range(head)) + list(range(n - tail, n))
        gap_after = head - 1
    objects = []
    x = MARGIN
    for k in shown:
        objects.append(Placed(f"i{k}", "array_cell", x, y, w, h, str(values[k])))
        x += w + CELL_GAP
        if k == gap_after:
            objects.append(Placed("ellipsis", "label", x, y, w, h, "…"))
            x += w + CELL_GAP
    return objects


def _search(state: dict, max_shown: int) -> list[Placed]:
    cells = _row(state.get("array") or [], max_shown)
    by_id = {c.id: c for c in cells}
    pw, ph = _size("pointer")
    stacked: dict[str, int] = {}
    pointers = []
    for name in ("lo", "mid", "hi"):
        idx = state.get(name)
        cell = by_id.get(f"i{idx}") if idx is not None else None
        if cell is None:
            continue
        level = stacked.get(cell.id, 0)
        stacked[cell.id] = level + 1
        pointers.append(Placed(f"p:{name}", "pointer", cell.x + (cell.w - pw) / 2,
                               cell.y + cell.h + POINTER_GAP + level * (ph + 4), pw, ph, name))
    return cells + pointers


# A stack and a queue side by side: the stack a column on the left, newest at
# the top; the queue a row on the right, oldest at the front (left). Each has
# its rule as its title, since that rule is the whole comparison.
PAIR_GAP = 48
PAIR_TITLE_GAP = 10


def _pair(state: dict) -> list[Placed]:
    stack, queue = state.get("stack") or [], state.get("queue") or []
    _, label_h = _size("label")
    fw, fh = _size("stack_frame")
    sw, sh = _size("queue_slot")
    titles = ("Stack: newest on top" if stack else "Stack: empty",
              "Queue: oldest at the front" if queue else "Queue: empty")
    stack_w = max(fw, len(titles[0]) * GRAPH_CHAR_W + GRAPH_PAD_X)
    top = MARGIN + label_h + PAIR_TITLE_GAP
    out = [Placed("t:stack", "label", MARGIN, MARGIN, stack_w, label_h, titles[0])]
    base = top + max(len(stack) - 1, 0) * (fh + CELL_GAP)
    out += [Placed(f"st:{k}", "stack_frame", MARGIN, base - k * (fh + CELL_GAP), fw, fh, str(v))
            for k, v in enumerate(stack)]
    qx = MARGIN + stack_w + PAIR_GAP
    queue_w = max(len(queue) * (sw + CELL_GAP) - CELL_GAP, len(titles[1]) * GRAPH_CHAR_W + GRAPH_PAD_X)
    out.append(Placed("t:queue", "label", qx, MARGIN, queue_w, label_h, titles[1]))
    out += [Placed(f"qu:{k}", "queue_slot", qx + k * (sw + CELL_GAP), top, sw, sh, str(v))
            for k, v in enumerate(queue)]
    return out


def _linear(state: dict) -> list[Placed]:
    if state.get("kind") == "both":
        return _pair(state)
    items = state.get("items") or []
    if state.get("kind") == "queue":
        w, h = _size("queue_slot")
        return [Placed(f"i{k}", "queue_slot", MARGIN + k * (w + CELL_GAP), MARGIN, w, h, str(v))
                for k, v in enumerate(items)]
    w, h = _size("stack_frame")
    base = MARGIN + max(len(items) - 1, 0) * (h + CELL_GAP)
    return [Placed(f"i{k}", "stack_frame", MARGIN, base - k * (h + CELL_GAP), w, h, str(v))
            for k, v in enumerate(items)]


def _graph(state: dict) -> tuple[list[Placed], list[Link]]:
    nodes = list(state.get("nodes") or [])
    edges = state.get("edges") or []
    adj: dict[str, list[str]] = {n: [] for n in nodes}
    for a, b in edges:
        adj[a].append(b)
        if not state.get("directed"):
            adj[b].append(a)
    level: dict[str, int] = {}
    if nodes:
        level[nodes[0]] = 0
        frontier = [nodes[0]]
        while frontier:
            nxt = []
            for n in frontier:
                for m in adj[n]:
                    if m not in level:
                        level[m] = level[n] + 1
                        nxt.append(m)
            frontier = nxt
    unreachable = max(level.values(), default=-1) + 1
    layers: dict[int, list[str]] = {}
    for n in nodes:
        layers.setdefault(level.get(n, unreachable), []).append(n)
    base_w, h = _size("graph_node")
    order = list(state.get("order") or [])
    frontier = set(state.get("frontier") or [])
    objects = []
    for depth, members in sorted(layers.items()):
        x = MARGIN
        for n in members:
            # Names, not keys: a node is as wide as its name needs.
            w = max(base_w, len(str(n)) * GRAPH_CHAR_W + GRAPH_PAD_X)
            tone = "visited" if n in order else "frontier" if n in frontier else ""
            objects.append(Placed(f"v:{n}", "graph_node", x, MARGIN + depth * (h + TREE_GAP_Y), w, h, n,
                                  badge=str(order.index(n) + 1) if n in order else "", tone=tone))
            x += w + TREE_GAP_X
    if state.get("holder"):
        top = max((o.y + o.h for o in objects), default=MARGIN) + HOLDER_GAP_Y
        objects += _holder_row(state["holder"], list(state.get("frontier") or []), top)
    directed = bool(state.get("directed"))
    links = [Link(f"v:{a}", f"v:{b}", directed=directed) for a, b in edges]
    return objects, links


HOLDER_GAP_Y = 40
HOLDER_MAX_SHOWN = 8


def _holder_row(holder: str, items: list, top: float) -> list[Placed]:
    """The search's queue or stack as a row of slots under the graph.

    The captions are about it — "Add d to the back of the queue" — and node
    tones alone cannot show that c is ahead of d. A queue reads front first,
    with the front marked; a stack reads bottom to top, with the top marked.
    Empty, it says so: that is the moment the search ends."""
    w, h = _size("queue_slot")
    text = f"{holder}:" if items else f"{holder}: empty"
    label_w = len(text) * GRAPH_CHAR_W + GRAPH_PAD_X
    row = [Placed("h:label", "label", MARGIN, top, label_w, h, text)]
    shown = items if len(items) <= HOLDER_MAX_SHOWN else items[:HOLDER_MAX_SHOWN - 1]
    x = MARGIN + label_w + CELL_GAP
    shape = "stack_frame" if holder == "stack" else "queue_slot"
    slots = []
    for k, item in enumerate(shown):
        slots.append(Placed(f"h:{k}", shape, x, top, w, h, str(item)))
        x += w + CELL_GAP
    row += slots
    if len(shown) < len(items):
        row.append(Placed("h:more", "label", x, top, w, h, f"+{len(items) - len(shown)}"))
    # The front of a queue, or the top of a stack, marked by a label of its
    # own just above that slot. As the slot's badge it was drawn at the
    # top-right (shapes.tsx), over the gap before the next slot, and a
    # student read the second item as the front (Study re-check, 2026-11-20).
    end = (slots[0] if holder == "queue" else slots[-1]) if slots and (
        holder == "queue" or len(shown) == len(items)) else None
    if end is not None:
        row.append(Placed("h:end", "label", end.x, end.y - HOLDER_MARK_H - HOLDER_MARK_GAP,
                          end.w, HOLDER_MARK_H, "front" if holder == "queue" else "top"))
    return row


HOLDER_MARK_H = 16
HOLDER_MARK_GAP = 4


def part_lines(label: str) -> list[str]:
    """One line, or two balanced ones for a label longer than PART_WRAP, so a
    long name makes a taller box rather than a very wide one. The renderer
    wraps at the same width."""
    words = label.split()
    if len(label) <= PART_WRAP or len(words) < 2:
        return [label]
    best = min(range(1, len(words)),
               key=lambda k: max(len(" ".join(words[:k])), len(" ".join(words[k:]))))
    return [" ".join(words[:best]), " ".join(words[best:])]


def _part_size(label: str) -> tuple[float, float]:
    lines = part_lines(label)
    _, h = _size("part")
    w = min(max(max(len(l) for l in lines) * PART_CHAR_W + PART_PAD_X, PART_MIN_W), PART_MAX_W)
    return w, h + (len(lines) - 1) * PART_LINE_H


def _ranks(parts: list[str], links: list[tuple[str, str]]) -> dict[str, int]:
    """Longest path from a part with nothing pointing at it, so a flow reads
    left to right. An arrow back to a part already on the current path (a
    loop: ready → running → ready) is left out of the ranking, in the order
    the parts were added, so the same diagram always ranks the same."""
    out: dict[str, list[str]] = {p: [] for p in parts}
    for a, b in links:
        out[a].append(b)
    forward: list[tuple[str, str]] = []
    state: dict[str, int] = {}  # 1 on the path, 2 done

    def visit(p: str) -> None:
        state[p] = 1
        for q in out[p]:
            if state.get(q) == 1:
                continue  # a loop back: drawn, not ranked
            forward.append((p, q))
            if q not in state:
                visit(q)
        state[p] = 2

    for p in parts:
        if p not in state:
            visit(p)
    rank = {p: 0 for p in parts}
    for _ in parts:  # longest path by relaxation; at most len(parts) rounds
        changed = False
        for a, b in forward:
            if rank[b] < rank[a] + 1:
                rank[b] = rank[a] + 1
                changed = True
        if not changed:
            break
    return rank


def _diagram(state: dict) -> tuple[list[Placed], list[Link]]:
    parts = state.get("parts") or []
    links = state.get("links") or []
    ids = [p["id"] for p in parts]
    label = {p["id"]: p["label"] for p in parts}
    rank = _ranks(ids, [(l["from"], l["to"]) for l in links])
    columns: dict[int, list[str]] = {}
    for p in ids:
        columns.setdefault(rank[p], []).append(p)
    # One pass of the barycentre heuristic: a part sits level with the parts
    # that point at it, which removes most crossings in a small diagram.
    row: dict[str, float] = {}
    for r in sorted(columns):
        members = columns[r]
        if r > 0:
            def pull(p: str, members=members) -> tuple[float, int]:
                sources = [row[l["from"]] for l in links if l["to"] == p and l["from"] in row]
                return (sum(sources) / len(sources) if sources else float("inf"), ids.index(p))
            members.sort(key=pull)
        for k, p in enumerate(members):
            row[p] = k
    size = {p: _part_size(label[p]) for p in ids}
    height = {r: sum(size[p][1] for p in m) + DIAGRAM_GAP_Y * (len(m) - 1) for r, m in columns.items()}
    tallest = max(height.values(), default=0)
    ranks = sorted(columns)
    widths = {r: max(size[p][0] for p in columns[r]) for r in ranks}
    gaps = {}
    for r in ranks:
        # Room for the labels on the arrows leaving this column.
        out_labels = [len(l["label"]) for l in links if rank.get(l["from"]) == r and l["label"]]
        gaps[r] = max(DIAGRAM_GAP_X, max(out_labels, default=0) * LINK_LABEL_CHAR_W + LINK_LABEL_PAD)
    rows = _diagram_rows(ranks, widths, gaps, tallest)
    objects: list[Placed] = []
    fresh = state.get("fresh")
    for line, line_ranks in enumerate(rows):
        x = MARGIN
        top = MARGIN + line * (tallest + DIAGRAM_ROW_GAP)
        for r in line_ranks:
            members = columns[r]
            y = top + (tallest - height[r]) / 2
            for p in members:
                w, h = size[p]
                objects.append(Placed(f"d:{p}", "part", x + (widths[r] - w) / 2, y, w, h, label[p]))
                y += h + DIAGRAM_GAP_Y
            x += widths[r] + gaps[r]
    drawn = [Link(f"d:{l['from']}", f"d:{l['to']}", l["label"], directed=True,
                  tone="now" if fresh == f"link:{i}" else "")
             for i, l in enumerate(links)]
    return objects, drawn


# A single row of parts is naturally wide (about 108px tall), and four parts
# in a row read well; the fold is for the long flows that become a strip.
DIAGRAM_MAX_ASPECT = 6.0
DIAGRAM_WRAP_MIN = 5
DIAGRAM_ROW_GAP = 56


def _diagram_rows(ranks: list[int], widths: dict, gaps: dict, tallest: float) -> list[list[int]]:
    """The flow's columns in one row, or folded into rows like lines of text
    when one row would be too wide for its height.

    Study run, 2026-11-19: key → hash → index → bucket → value drew as a
    926x108 strip, which the stage shrinks to a sliver to fit. Rows read left
    to right and top to bottom; the arrow from a row's end to the next row's
    start still joins them."""
    def width_of(line: list[int]) -> float:
        return MARGIN * 2 + sum(widths[r] for r in line) + sum(gaps[r] for r in line[:-1])

    if len(ranks) < DIAGRAM_WRAP_MIN:
        return [ranks]
    for count in range(1, len(ranks) + 1):
        per_row = -(-len(ranks) // count)
        lines = [ranks[i:i + per_row] for i in range(0, len(ranks), per_row)]
        total_h = MARGIN * 2 + len(lines) * tallest + (len(lines) - 1) * DIAGRAM_ROW_GAP
        if max(width_of(l) for l in lines) / total_h <= DIAGRAM_MAX_ASPECT or per_row <= 2:
            return lines
    return [ranks]


def _sequence(state: dict) -> tuple[list[Placed], list[Link]]:
    actors = state.get("actors") or []
    messages = state.get("messages") or []
    _, ah = _size("actor")
    widths = [min(max(len(a) * PART_CHAR_W + PART_PAD_X, ACTOR_MIN_W), ACTOR_MAX_W) for a in actors]
    col = {a: k for k, a in enumerate(actors)}
    # Each pair of neighbouring actors is as far apart as the messages between
    # them need; a message spanning two gaps has the room of both.
    need = [max(ACTOR_GAP_MIN, (widths[i] + widths[i + 1]) / 2 + ACTOR_CLEAR) for i in range(len(actors) - 1)]
    for m in messages:
        a, b = sorted((col[m["from"]], col[m["to"]]))
        per = (len(m["message"]) * LINK_LABEL_CHAR_W + 2 * MESSAGE_LABEL_PAD) / max(b - a, 1)
        for i in range(a, b):
            need[i] = max(need[i], min(per, ACTOR_GAP_MAX))
    centre: dict[str, float] = {}
    x = MARGIN + (widths[0] / 2 if widths else 0)
    for k, a in enumerate(actors):
        centre[a] = x
        if k < len(need):
            x += need[k]
    first = max(0, len(messages) - MESSAGES_SHOWN)
    shown = messages[first:]
    top = MARGIN + ah + MESSAGE_TOP
    bottom = top + max(len(shown), 1) * MESSAGE_GAP
    objects = [Placed(f"s:{a}", "actor", centre[a] - w / 2, MARGIN, w, ah, a)
               for a, w in zip(actors, widths)]
    objects += [Placed(f"l:{a}", "lifeline", centre[a], MARGIN + ah, 0, bottom - MARGIN - ah)
                for a in actors]
    if first:
        objects.append(Placed("l:earlier", "label", MARGIN, MARGIN + ah + 2, 120, MESSAGE_TOP - 4,
                              f"↑ {first} earlier"))
    links = []
    for row, m in enumerate(shown):
        k = first + row
        y = top + row * MESSAGE_GAP + MESSAGE_GAP / 2
        objects.append(Placed(f"m{k}:a", "anchor", centre[m["from"]], y, 0, 0))
        objects.append(Placed(f"m{k}:b", "anchor", centre[m["to"]], y, 0, 0))
        links.append(Link(f"m{k}:a", f"m{k}:b", m["message"], directed=True,
                          tone="now" if k == len(messages) - 1 else ""))
    return objects, links


def _working(lines: list[dict]) -> list[Placed]:
    """The latest lines of working, top to bottom, with each move in a column
    to the right of the widest line."""
    first = max(0, len(lines) - LINES_SHOWN)
    y = MARGIN + (TICK_H + FORMULA_GAP if first else 0)
    rows = []
    for k in range(first, len(lines)):
        line = lines[k]
        h = FORMULA_TALL_H if "\\frac" in line["tex"] else FORMULA_H
        w = max(len(line["text"]) * FORMULA_CHAR_W + FORMULA_PAD, FORMULA_MIN_W)
        rows.append(Placed(f"f:{k}", "formula", MARGIN, y, w, h, line["text"], tex=line["tex"]))
        y += h + FORMULA_GAP
    column = max((r.w for r in rows), default=0)
    moves = [Placed(f"{r.id}:move", "move", MARGIN + column + MOVE_GAP, r.y,
                    len(lines[int(r.id[2:])]["note"]) * MOVE_CHAR_W + 8, r.h, lines[int(r.id[2:])]["note"])
             for r in rows if lines[int(r.id[2:])]["note"]]
    earlier = [Placed("f:earlier", "tick", MARGIN, MARGIN, 120, TICK_H, f"↑ {first} earlier")] if first else []
    return earlier + rows + moves


def _nice_step(span: float) -> float:
    """1, 2 or 5 times a power of ten, giving at most MAX_TICKS ticks."""
    raw = span / MAX_TICKS
    power = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    return next(m * power for m in (1, 2, 5, 10) if m * power >= raw)


def _ticks(lo: float, hi: float) -> list[float]:
    step = _nice_step(hi - lo)
    start = math.ceil(lo / step - 1e-9)
    return [round(k * step, 10) for k in range(start, math.floor(hi / step + 1e-9) + 1)]


def _num(v: float) -> str:
    return (str(int(v)) if v == int(v) else f"{v:g}").replace("-", "−")


def _curve_path(points: list, sx, sy, y_lo: float, y_hi: float) -> str:
    """The sampled curve as path data, broken where it leaves the frame or has
    no value (a pole, a square root of a negative), and cut exactly at the
    frame's edge where it crosses it."""
    parts: list[str] = []
    pen = False

    def put(x: float, y: float) -> None:
        nonlocal pen
        parts.append(f"{'L' if pen else 'M'}{sx(x):.1f},{sy(y):.1f}")
        pen = True

    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if y0 is None or y1 is None:
            pen = False
            continue
        in0, in1 = y_lo <= y0 <= y_hi, y_lo <= y1 <= y_hi
        if in0 and not pen:
            put(x0, y0)
        if in0 and in1:
            put(x1, y1)
        elif in0 != in1:
            edge = y_hi if max(y0, y1) > y_hi else y_lo
            t = (edge - y0) / (y1 - y0)
            if in0:
                put(x0 + t * (x1 - x0), edge)
                pen = False
            else:
                pen = False
                put(x0 + t * (x1 - x0), edge)
                put(x1, y1)
        else:
            pen = False
    return " ".join(parts)


def _maths(state: dict) -> list[Placed]:
    objects = _working(state.get("lines") or [])
    plot = state.get("plot") or {}
    shown = plot.get("shown") or []
    if "axes" not in shown:
        return objects
    lo, hi, y_lo, y_hi = float(plot["from"]), float(plot["to"]), float(plot["y_from"]), float(plot["y_to"])
    left = max((o.x + o.w for o in objects), default=MARGIN) + PLOT_GAP + TICK_W
    top = MARGIN

    def sx(x: float) -> float:
        return left + (x - lo) / (hi - lo) * PLOT_W

    def sy(y: float) -> float:
        return top + (y_hi - y) / (y_hi - y_lo) * PLOT_H

    has_y_axis = lo <= 0 <= hi
    x0 = sx(0) if has_y_axis else left
    y0 = sy(0)
    xs, ys = _ticks(lo, hi), _ticks(y_lo, y_hi)
    grid = " ".join([f"M{sx(t) - left:.1f},0V{PLOT_H}" for t in xs]
                    + [f"M0,{sy(t) - top:.1f}H{PLOT_W}" for t in ys])
    out = [Placed("g:grid", "grid", left, top, PLOT_W, PLOT_H, path=grid),
           Placed("g:xaxis", "axis", left, y0, PLOT_W, 0, "x-axis")]
    if has_y_axis:
        out.append(Placed("g:yaxis", "axis", x0, top, 0, PLOT_H, "y-axis"))
    if "curve" in shown:
        out.append(Placed("g:curve", "curve", left, top, PLOT_W, PLOT_H, plot["fn"],
                          path=_curve_path(plot["points"], lambda x: sx(x) - left, lambda y: sy(y) - top,
                                           y_lo, y_hi)))
    out += [Placed(f"g:xt:{_num(t)}", "tick", sx(t) - TICK_W / 2, y0 + POINT_R + TICK_GAP / 2, TICK_W, TICK_H, _num(t))
            for t in xs if not (has_y_axis and t == 0)]
    out += [Placed(f"g:yt:{_num(t)}", "tick", x0 - TICK_W - TICK_GAP, sy(t) - TICK_H / 2, TICK_W, TICK_H, _num(t))
            for t in ys if t != 0]
    if has_y_axis:
        out.append(Placed("g:origin", "tick", x0 - TICK_W - TICK_GAP, y0 + POINT_R + TICK_GAP / 2, TICK_W, TICK_H, "0"))
    out.append(Placed("g:xname", "tick", left + PLOT_W + TICK_GAP, y0 - TICK_H / 2, TICK_H, TICK_H, plot["var"]))
    if has_y_axis:
        out.append(Placed("g:yname", "tick", x0 + TICK_GAP, top - TICK_H - TICK_GAP, TICK_H, TICK_H, "y"))

    # Marked points, in the order they were found. A later mark on the same
    # spot (a low point that is also the y-intercept) takes its place.
    marks: list[tuple[str, float, float, str, str]] = []
    if "crosses" in shown:
        marks += [(f"g:root{k}", c["x"], 0.0, c["text"], "above") for k, c in enumerate(plot["crosses"])]
    if "y_intercept" in shown and plot.get("y_intercept"):
        marks.append(("g:yint", 0.0, plot["y_intercept"]["y"], plot["y_intercept"]["text"], "right"))
    if "turning" in shown:
        marks += [(f"g:turn{k}", t["x"], t["y"], t["text"], "below" if t["how"] == "low point" else "above")
                  for k, t in enumerate(plot["turning"])]
    spots: dict[tuple[int, int], tuple[str, float, float, str, str]] = {}
    for mid, x, y, text, side in marks:
        if lo <= x <= hi and y_lo <= y <= y_hi:
            spots[(round(sx(x)), round(sy(y)))] = (mid, sx(x), sy(y), text, side)
    dots = [Placed(mid, "point", cx - POINT_R, cy - POINT_R, 2 * POINT_R, 2 * POINT_R, text)
            for mid, cx, cy, text, _ in spots.values()]
    # A marked point matters more than the number on the axis beside it.
    out = [o for o in out if not (o.shape == "tick" and any(_overlap(o, d, gap=0) for d in dots))]
    # Each label takes the first free place around its point, preferring the
    # side the curve leaves open. Where every place touches an axis number,
    # the label outranks the number: it takes the first place clear of
    # everything else and the numbers under it give way. Only a label with no
    # such place is left off; its point keeps its coordinates for a screen
    # reader and the ask bar.
    numbers = ("g:xt:", "g:yt:", "g:origin")
    marks_taken: list[Placed] = dots + [o for o in out if o.id in ("g:xname", "g:yname")]
    if has_y_axis:
        marks_taken.append(Placed("g:yaxis", "axis", x0 - 1, top, 2, PLOT_H))
    labels: list[Placed] = []
    for mid, cx, cy, text, side in spots.values():
        w = len(text) * LABEL_CHAR_W + 8
        centred = min(max(cx - w / 2, left), left + PLOT_W - w)
        places = {"above": (centred, cy - POINT_R - TICK_GAP - TICK_H),
                  "below": (centred, cy + POINT_R + TICK_GAP),
                  "right": (cx + POINT_R + TICK_GAP, cy - TICK_H / 2),
                  "left": (cx - POINT_R - TICK_GAP - w, cy - TICK_H / 2)}
        order = [side] + [s for s in ("above", "below", "right", "left") if s != side]
        candidates = [Placed(f"{mid}:label", "tick", places[s][0], places[s][1], w, TICK_H, text) for s in order]
        candidates = [c for c in candidates if left <= c.x and c.x + c.w <= left + PLOT_W + TICK_W
                      and top - TICK_H <= c.y <= top + PLOT_H
                      and not any(_overlap(c, o) for o in marks_taken)]
        ticks = [o for o in out if o.id.startswith(numbers)]
        label = next((c for c in candidates if not any(_overlap(c, t) for t in ticks)),
                     candidates[0] if candidates else None)
        if label is None:
            continue
        out = [o for o in out if not (o.id.startswith(numbers) and _overlap(label, o))]
        labels.append(label)
        marks_taken.append(label)
    return objects + out + labels + dots


def _overlap(a: Placed, b: Placed, gap: float = 2) -> bool:
    return not (a.x + a.w + gap <= b.x or b.x + b.w + gap <= a.x
                or a.y + a.h + gap <= b.y or b.y + b.h + gap <= a.y)


def engine_scene(engine: str | None, state: dict | None, *,
                 max_array_shown: int = DEFAULT_ARRAY_SHOWN) -> tuple[list[Placed], list[Link]]:
    if not engine or not state:
        return [], []
    if engine == "avl":
        return _tree(state)
    if engine == "sorting":
        return _row(state.get("array") or [], max_array_shown), []
    if engine == "search":
        return _search(state, max_array_shown), []
    if engine == "linear":
        return _linear(state), []
    if engine == "graph":
        return _graph(state)
    if engine == "diagram":
        return _diagram(state)
    if engine == "sequence":
        return _sequence(state)
    if engine == "maths":
        return _maths(state), []
    return [], []


# ── library placement ────────────────────────────────────────────────────────
def _clear(rect: Placed, taken: list[Placed]) -> bool:
    for o in taken:
        if not (rect.x + rect.w + LIBRARY_GAP <= o.x or o.x + o.w + LIBRARY_GAP <= rect.x
                or rect.y + rect.h + LIBRARY_GAP <= o.y or o.y + o.h + LIBRARY_GAP <= rect.y):
            return False
    return True


def _place(item_id: str, shape: str, text: str, near: Placed | None,
           taken: list[Placed], drawing: dict | None = None, side: int = 0,
           above: bool = False) -> Placed:
    """First free spot, deterministic. Next to `near` when given (right, then
    below, then left), otherwise a column to the right of everything drawn."""
    w, h = (side, side) if side else _size(shape)
    if near is not None:
        candidates = [(near.x + near.w + LIBRARY_GAP, near.y),
                      (near.x, near.y + near.h + LIBRARY_GAP),
                      (near.x - w - LIBRARY_GAP, near.y)]
        if above:
            # A speech bubble sits over the one speaking, its tail pointing down.
            candidates.insert(0, (near.x + (near.w - w) / 2, near.y - h - LIBRARY_GAP))
        for x, y in candidates:
            rect = Placed(item_id, shape, x, y, w, h, text, "library", sketch=drawing)
            if x >= 0 and y >= 0 and _clear(rect, taken):
                return rect
    if drawing is not None:
        return _place_sketch(item_id, text, w, taken, drawing)
    right = max((o.x + o.w for o in taken), default=0) + LIBRARY_GAP
    y = MARGIN
    while True:
        rect = Placed(item_id, shape, max(right, MARGIN), y, w, h, text, "library")
        if _clear(rect, taken):
            return rect
        y += h + LIBRARY_GAP


def _place_sketch(item_id: str, text: str, side: int, taken: list[Placed], drawing: dict) -> Placed:
    """Sketches fill the board in reading order, a row at a time, so a lesson
    of eight pictures is a 3 x 3 page rather than one very wide strip."""
    step = 20
    y = MARGIN
    while True:
        x = MARGIN
        while x + side <= SKETCH_ROW_W or x == MARGIN:
            rect = Placed(item_id, "sketch", x, y, side, side, text, "library", sketch=drawing)
            if _clear(rect, taken):
                return rect
            x += step
        y += step


def _sketch_of(item) -> tuple[dict | None, int, str]:
    """The cleaned drawing, its side, and which way a bubble leans, for a plan
    item; (None, 0, "") for any other shape."""
    if item.shape != "sketch":
        return None, 0, ""
    from . import sketch as sketches
    drawing = item.sketch or sketches.clean()
    return drawing, sketches.SIDE[drawing.size], drawing.hint


def _bounds(objects: list[Placed]) -> tuple[float, float]:
    return (max((o.x + o.w for o in objects), default=0) + MARGIN,
            max((o.y + o.h for o in objects), default=0) + MARGIN)


def lay_out(report: Report, *, max_array_shown: int = DEFAULT_ARRAY_SHOWN) -> list[list[Frame]]:
    """Frames for a validated plan: one list per beat, one frame per engine
    step it shows (a beat with no steps gets one frame of the current state).

    Library items are placed once, in the beat that draws them, against the
    engine objects of that beat's first frame, and keep their place after;
    notes (shapes.TRANSIENT) are wiped when their beat ends."""
    plan = report.plan
    if plan is None:
        return []
    engine = plan.engine.name if plan.engine else None
    state = None
    if plan.engine:
        from . import engines
        state = engines.get(engine).initial(**plan.engine.params)
    library: list[Placed] = []
    connects: list[Link] = []
    beats: list[list[Frame]] = []
    for n, beat in enumerate(plan.beats):
        steps = report.beat_steps[n] if n < len(report.beat_steps) else []
        states = [s.state for s in steps] or [state]
        first_objects, _ = engine_scene(engine, states[0], max_array_shown=max_array_shown)
        anchors = {o.id: o for o in first_objects + library}
        for item in beat.draw:
            drawing, side, hint = _sketch_of(item)
            near = anchors.get(item.near) if item.near else None
            placed = _place(item.id, item.shape, item.text, near, first_objects + library,
                            drawing.to_dict() if drawing else None, side, above=hint == "bubble")
            if hint == "bubble":
                placed = _with_bubble(placed, near)
            library.append(placed)
            anchors[placed.id] = placed
        connects += [Link(c.src, c.dst, c.label, "connect") for c in beat.connect]
        frames = []
        for i, st in enumerate(states):
            objs, links = engine_scene(engine, st, max_array_shown=max_array_shown)
            # A later engine frame can grow into space a library item took;
            # the item moves down below the engine objects rather than overlap.
            settled = [_settle(item, objs) for item in library]
            everything = objs + settled
            width, height = _bounds(everything)
            # The engine knows what each step touched (the unbalanced node, the
            # two cells compared), so the frame points at it even when the
            # narration names nothing; an id the frame doesn't draw is dropped.
            drawn = {o.id for o in everything}
            # What changed earlier in the same beat stays marked, as the board
            # keeps the key just inserted lit while the node it unbalanced
            # turns red: the beat is one thought, not a series of resets.
            earlier = [h for j in range(min(i, len(steps))) for h in steps[j].changed]
            changed = list(steps[i].changed) if i < len(steps) else []
            highlight = list(dict.fromkeys(h for h in [*beat.highlight, *earlier, *changed] if h in drawn))
            joined = [c for c in connects if c.src in drawn and c.dst in drawn]
            frames.append(Frame(everything, links + joined, highlight, width, height,
                                kind=steps[i].kind if i < len(steps) else ""))
        beats.append(frames)
        state = states[-1]
        library = [item for item in library if item.shape not in shapes.TRANSIENT]
        kept = {o.id for o in library}
        connects = [c for c in connects if _survives(c, kept)]
    return beats


def _survives(link: Link, library_ids: set[str]) -> bool:
    """A connection stays while neither end is a wiped note. Engine ends are
    judged per frame (a node can leave the tree), library ends here."""
    return all(end in library_ids or shapes.ENGINE_ID.match(end) for end in (link.src, link.dst))


def _settle(item: Placed, engine_objects: list[Placed]) -> Placed:
    if _clear(item, engine_objects):
        return item
    bottom = max(o.y + o.h for o in engine_objects) + LIBRARY_GAP
    return replace(item, y=max(item.y, bottom))


def _with_bubble(placed: Placed, near: Placed | None) -> Placed:
    """A bubble's outline is its first stroke, the tail leaning towards the
    object that is speaking. Placed already, so its side is known."""
    from . import sketch as sketches
    toward = "down"
    if near is not None:
        dx = near.x + near.w / 2 - (placed.x + placed.w / 2)
        toward = "left" if dx < -placed.w / 4 else "right" if dx > placed.w / 4 else "down"
    drawing = dict(placed.sketch or {})
    drawing["strokes"] = [sketches.bubble_stroke(toward)] + list(drawing.get("strokes") or [])
    return replace(placed, sketch=drawing)
