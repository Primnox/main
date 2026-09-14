"""Cognition: the Relevance Gate.

See `cognition/__init__.py` for what this generalizes — the 48-nodes-from-
"files" bug, where a retrieval source's output reached the model with no
check on domain or relevance at all.
"""
from __future__ import annotations

from primnox2.cognition.relevance import Candidate, gate


def _c(domain="corpus", source="graph", label="x", text="text", score=None):
    return Candidate(domain=domain, source=source, label=label, text=text, score=score)


def test_a_candidate_with_no_domain_restriction_passes():
    result = gate([_c()])
    assert result.accepted == [result.decisions[0].candidate]
    assert result.decisions[0].accepted


def test_a_candidate_outside_the_allowed_domains_is_dropped():
    result = gate([_c(domain="corpus")], allowed_domains={"user_memory"})
    assert result.accepted == []
    assert not result.decisions[0].accepted
    assert "corpus" in result.decisions[0].reason


def test_a_candidate_inside_the_allowed_domains_passes():
    result = gate([_c(domain="user_memory")], allowed_domains={"user_memory", "corpus"})
    assert len(result.accepted) == 1


def test_a_scoreless_candidate_is_judged_on_domain_alone():
    """Memory and the live conversation graph have no score to give — see
    the module docstring for why that's deliberate, not a gap. A scoreless
    candidate inside its allowed domain must still pass."""
    result = gate([_c(domain="user_memory", score=None)],
                  allowed_domains={"user_memory"}, min_score=0.9)
    assert len(result.accepted) == 1


def test_a_scored_candidate_below_the_floor_is_dropped():
    result = gate([_c(score=0.2)], min_score=0.5)
    assert result.accepted == []
    assert "0.20" in result.decisions[0].reason
    assert "0.50" in result.decisions[0].reason


def test_a_scored_candidate_at_or_above_the_floor_passes():
    result = gate([_c(score=0.5)], min_score=0.5)
    assert len(result.accepted) == 1


def test_domain_and_score_are_independent_checks():
    """Passing the domain check does not exempt a candidate from the score
    check, and vice versa — both must hold."""
    result = gate(
        [_c(domain="corpus", score=0.9), _c(domain="corpus", score=0.1),
         _c(domain="other", score=0.9)],
        allowed_domains={"corpus"}, min_score=0.5,
    )
    assert len(result.accepted) == 1
    assert result.accepted[0].score == 0.9
    assert result.accepted[0].domain == "corpus"


def test_order_is_preserved():
    ordered = [_c(label="a"), _c(label="b"), _c(label="c")]
    result = gate(ordered)
    assert [c.label for c in result.accepted] == ["a", "b", "c"]


def test_trace_reports_every_candidate_kept_or_not():
    result = gate(
        [_c(domain="corpus", label="kept"), _c(domain="other", label="dropped")],
        allowed_domains={"corpus"},
    )
    trace = result.trace()
    assert "KEEP" in trace and "kept" in trace
    assert "DROP" in trace and "dropped" in trace


def test_an_empty_candidate_list_is_a_valid_empty_result():
    result = gate([])
    assert result.accepted == []
    assert result.decisions == []
    assert result.trace() == ""
