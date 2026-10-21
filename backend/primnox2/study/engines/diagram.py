"""Parts and the arrows between them: a structure or a flow, built up one
piece at a time.

The model decides what the parts are and how they connect; this engine only
keeps that honest as a structure (every arrow joins two parts that exist, no
part is declared twice) and records the order things appear in. Unlike the
algorithm engines it can't prove the content right: it is what makes the
drawing tidy and the order of the lesson exact, so a prediction ("what does
the CPU connect to?") has exactly one answer.
"""
from __future__ import annotations

import re

from .base import Engine, EngineError, Step

ID = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
MAX_LABEL = 24
MAX_LINK_LABEL = 24


class DiagramEngine(Engine):
    name = "diagram"
    ops = frozenset({"add", "connect"})

    def initial(self) -> dict:
        return {"parts": [], "links": [], "fresh": None}

    @staticmethod
    def _label(state: dict, part_id: str) -> str:
        return next(p["label"] for p in state["parts"] if p["id"] == part_id)

    def op_add(self, state: dict, id, label) -> list[Step] | EngineError:
        if not isinstance(id, str) or not ID.match(id):
            return EngineError(f"A part id is short, lower-case letters, digits or _, like \"cpu\"; "
                               f"got {id!r}.", "add")
        if not isinstance(label, str) or not label.strip():
            return EngineError(f"Part {id} needs a label, the words shown in its box.", "add")
        label = " ".join(label.split())
        if len(label) > MAX_LABEL:
            return EngineError(f"Part {id}'s label is {len(label)} characters; keep it to "
                               f"{MAX_LABEL} or fewer, like \"Page table\".", "add")
        if any(p["id"] == id for p in state["parts"]):
            return EngineError(f"There is already a part {id}; give each part its own id.", "add")
        nxt = {**state, "parts": state["parts"] + [{"id": id, "label": label}], "fresh": f"d:{id}"}
        return [Step(nxt, "add", f"Add {label}.", (f"d:{id}",), {"id": id, "label": label})]

    def op_connect(self, state: dict, label: str = "", **ends) -> list[Step] | EngineError:
        # `from` is a Python keyword, so the two ends arrive as keyword args.
        src, dst = ends.get("from"), ends.get("to")
        unknown = sorted(set(ends) - {"from", "to"})
        if unknown:
            return EngineError(f"connect takes from, to and label; got {', '.join(unknown)}.", "connect")
        known = {p["id"] for p in state["parts"]}
        for end, value in (("from", src), ("to", dst)):
            if value not in known:
                have = ", ".join(sorted(known)) or "none yet"
                return EngineError(f"connect's {end} must be a part added before it; {value!r} isn't. "
                                   f"Parts so far: {have}.", "connect")
        if src == dst:
            return EngineError(f"An arrow joins two different parts; both ends are {src}.", "connect")
        if any(l["from"] == src and l["to"] == dst for l in state["links"]):
            return EngineError(f"There is already an arrow from {src} to {dst}.", "connect")
        label = " ".join(str(label or "").split())
        if len(label) > MAX_LINK_LABEL:
            return EngineError(f"The arrow label is {len(label)} characters; keep it to "
                               f"{MAX_LINK_LABEL} or fewer, a verb or two like \"reads from\".", "connect")
        link = {"from": src, "to": dst, "label": label}
        nxt = {**state, "links": state["links"] + [link], "fresh": f"link:{len(state['links'])}"}
        a, b = self._label(state, src), self._label(state, dst)
        event = f"{a} → {b}: {label}." if label else f"{a} connects to {b}."
        return [Step(nxt, "connect", event, (f"d:{src}", f"d:{dst}"),
                     {"from": src, "to": dst, "label": label, "from_label": a, "to_label": b})]


def grow_order(ops: list[dict]) -> list[dict]:
    """The same diagram, with each part added just before the first arrow that
    uses it, so the picture grows as the lesson explains it rather than every
    box appearing first and every arrow after. The final drawing is
    unchanged; parts no arrow uses keep their place at the start."""
    adds = {o["args"].get("id"): o for o in ops if o.get("op") == "add"}
    used: set = set()
    grown: list[dict] = []
    for o in ops:
        if o.get("op") != "connect":
            continue
        for end in (o["args"].get("from"), o["args"].get("to")):
            if end in adds and end not in used:
                grown.append(adds[end])
                used.add(end)
        grown.append(o)
    alone = [o for o in ops if o.get("op") == "add" and o["args"].get("id") not in used]
    return alone + grown
