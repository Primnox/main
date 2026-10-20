"""Where everything goes, as a pure function of the plan and engine states.

The renderer draws coordinates it is given and animates between frames by
object id. Keeping layout here means "the same plan always draws the same
picture" is testable, and a tree node glides to its new place after a
rotation because its id is the same and its coordinates changed.

Units are canvas units (roughly CSS px at 100% zoom). Everything is laid out
from the top-left; the renderer fits the frame's width and height to its view.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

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
DEFAULT_ARRAY_SHOWN = 40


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


@dataclass(frozen=True)
class Link:
    src: str
    dst: str
    label: str = ""
    kind: str = "edge"            # edge (engine structure) | connect (plan)
    directed: bool = False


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
        return {"objects": [asdict(o) for o in self.objects],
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

    def walk(node, depth, parent):
        if node is None:
            return
        walk(node["left"], depth + 1, node)
        bal = balance.get(str(node["key"]), 0)
        objects.append(Placed(f"n{node['key']}", "tree_node",
                              MARGIN + order[0] * TREE_GAP_X, MARGIN + depth * TREE_GAP_Y,
                              w, h, str(node["key"]),
                              badge=f"+{bal}" if bal > 0 else str(bal),
                              tone="alert" if abs(bal) > 1 else ""))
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


def _linear(state: dict) -> list[Placed]:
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
    directed = bool(state.get("directed"))
    links = [Link(f"v:{a}", f"v:{b}", directed=directed) for a, b in edges]
    return objects, links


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
    return [], []


# ── library placement ────────────────────────────────────────────────────────
def _clear(rect: Placed, taken: list[Placed]) -> bool:
    for o in taken:
        if not (rect.x + rect.w + LIBRARY_GAP <= o.x or o.x + o.w + LIBRARY_GAP <= rect.x
                or rect.y + rect.h + LIBRARY_GAP <= o.y or o.y + o.h + LIBRARY_GAP <= rect.y):
            return False
    return True


def _place(item_id: str, shape: str, text: str, near: Placed | None,
           taken: list[Placed]) -> Placed:
    """First free spot, deterministic. Next to `near` when given (right, then
    below, then left), otherwise a column to the right of everything drawn."""
    w, h = _size(shape)
    if near is not None:
        candidates = [(near.x + near.w + LIBRARY_GAP, near.y),
                      (near.x, near.y + near.h + LIBRARY_GAP),
                      (near.x - w - LIBRARY_GAP, near.y)]
        for x, y in candidates:
            rect = Placed(item_id, shape, x, y, w, h, text, "library")
            if x >= 0 and y >= 0 and _clear(rect, taken):
                return rect
    right = max((o.x + o.w for o in taken), default=0) + LIBRARY_GAP
    y = MARGIN
    while True:
        rect = Placed(item_id, shape, max(right, MARGIN), y, w, h, text, "library")
        if _clear(rect, taken):
            return rect
        y += h + LIBRARY_GAP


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
            placed = _place(item.id, item.shape, item.text,
                            anchors.get(item.near) if item.near else None,
                            first_objects + library)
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
    return Placed(item.id, item.shape, item.x, max(item.y, bottom), item.w, item.h,
                  item.text, item.kind)
