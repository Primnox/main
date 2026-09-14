"""The Relevance Gate — the checkpoint between "a retrieval source found
something" and "the model gets to see it".

`context/service.py::_retrieve()` calls three sources every single turn —
memory, this conversation's own graph, the indexed corpus — and, until this
module existed, whatever each source returned went straight into the prompt.
No domain check, no score check, nothing. That is exactly the shape of the
48-nodes-from-"files" bug (see `cognition/__init__.py`): a source can be
individually well-behaved and the AGGREGATE can still leak.

Two things this gate does NOT try to do, on purpose:

  It does not re-implement each source's own filtering. `knowledge.query()`
  already rejects generic single-word seeds before it ever renders a block —
  that stays there, because it has node-level information (match counts,
  types) this gate does not receive. This gate operates one level up, on
  whole rendered blocks, where source-agnostic questions are asked: is this
  source's domain even relevant to this turn, and can it explain why it
  returned what it did.

  It does not call an LLM. A relevance judgement made by asking the model
  "is this relevant?" costs a full round trip on every turn, for every
  candidate, and hands the exact judgement this package exists to take AWAY
  from the model right back to it. Every check here is cheap, deterministic,
  and explainable — restated from a call, not asserted.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Candidate:
    """One retrieval source's contribution, before it has earned a place in
    the prompt.

    `domain` is what `router.py` grants or withholds access to — see there
    for the full set. `score` is optional because not every source can
    produce one (memory is injected whole; see the note in `_retrieve()` on
    why filtering it by relevance would be wrong in the first place) — a
    candidate with no score is judged on domain access alone.
    """
    domain: str
    source: str
    label: str
    text: str
    score: float | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class Decision:
    """One candidate's outcome, kept whether it was accepted or not — a
    gate that only records what it let through cannot answer "why didn't
    Primnox use X", which is the question this whole module exists to make
    answerable."""
    candidate: Candidate
    accepted: bool
    reason: str


@dataclass
class GateResult:
    accepted: list[Candidate]
    decisions: list[Decision]

    def trace(self) -> str:
        """A short, human-readable accounting of what happened — this is
        what `observability` (a later phase) persists per turn, and what a
        developer reads first when Primnox cites something surprising."""
        lines = []
        for d in self.decisions:
            verdict = "KEEP" if d.accepted else "DROP"
            lines.append(f"{verdict} [{d.candidate.domain}/{d.candidate.source}] "
                        f"{d.candidate.label}: {d.reason}")
        return "\n".join(lines)


# Score-less candidates (memory, the live conversation graph) are judged on
# domain access alone — there is nothing else to judge them on, and that is
# a deliberate, not a missing, property. See the note in `_retrieve()`:
# memory is small by construction and injected whole, and a live
# conversation graph is by definition about the conversation it is attached
# to. A default score would either wave every such candidate through
# (indistinguishable from not gating at all) or reject them all
# (indistinguishable from removing them) — neither is an honest default, so
# there isn't one; domain is the only axis these are checked on.
def gate(
    candidates: list[Candidate],
    *,
    allowed_domains: set[str] | None = None,
    min_score: float = 0.0,
) -> GateResult:
    """Filter candidates down to what actually earns a place in the prompt.

    `allowed_domains=None` means no domain restriction — every candidate
    passes that check. This is the correct default for a caller that has
    not run a router yet (Phase 1 ships this gate usable standalone;
    `router.py` is what actually populates `allowed_domains` with something
    narrower than "everything").
    """
    decisions: list[Decision] = []
    accepted: list[Candidate] = []

    for c in candidates:
        if allowed_domains is not None and c.domain not in allowed_domains:
            decisions.append(Decision(
                c, False,
                f"domain {c.domain!r} not in this turn's allowed set {sorted(allowed_domains)}"))
            continue

        if c.score is not None and c.score < min_score:
            decisions.append(Decision(
                c, False, f"score {c.score:.2f} below the {min_score:.2f} floor"))
            continue

        decisions.append(Decision(c, True, "accepted"))
        accepted.append(c)

    return GateResult(accepted=accepted, decisions=decisions)
