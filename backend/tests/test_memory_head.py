"""The memory head: a small trained model that decides, in the background, which
older memories a new one makes out of date.

The model is never loaded here. `head._scorer` is replaced by a table of
P(replaces) per (older, newer) pair, and a fake encoder maps text onto a few
concepts so similarity behaves predictably.
"""
from __future__ import annotations

import re

import pytest

from primnox2.memory import head
from primnox2.memory import service as memory
from primnox2.memory import verifier
from primnox2.storage import db
from primnox2.tools import retrieval

CONCEPTS = {
    "music": {"spotify", "apple", "music", "playlist", "tidal"},
    "database": {"postgres", "mysql", "database", "sqlite"},
    "commute": {"subway", "bike", "commute", "streetcar", "tram"},
    "health": {"allergic", "penicillin", "amoxicillin", "allergy"},
    "people": {"tom", "boyfriend", "together"},
}


class FakeEncoder:
    def __call__(self, texts):
        out = []
        for text in texts:
            words = set(re.findall(r"[a-z]+", text.lower()))
            out.append([1.0 if words & group else 0.0 for group in CONCEPTS.values()] + [0.3])
        return out


class Scorer:
    """P(replaces) by (older text, newer text); 0.0 for any pair not listed."""

    def __init__(self, table=None):
        self.table = dict(table or {})
        self.states: list[str] = []

    def __call__(self, states):
        self.states += states
        out = []
        for state in states:
            older, newer = re.findall(r'said: "(.*)"', state)
            out.append(self.table.get((older, newer), 0.0))
        return out


@pytest.fixture(autouse=True)
def judging(monkeypatch):
    monkeypatch.setattr(retrieval, "_encoder", FakeEncoder())
    monkeypatch.setattr(retrieval, "_failed", False)
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD", "1")
    monkeypatch.delenv("PRIMNOX2_MEMORY_LLM_VERIFY", raising=False)
    monkeypatch.setattr(head, "_state", {"warned": False, "failed": False, "device": None})
    head.reset_stats()
    with db.tx() as c:
        c.execute("DELETE FROM memories")
        c.execute("DELETE FROM memory_verifications")
    yield
    memory.drain_verifications()
    with db.tx() as c:
        c.execute("DELETE FROM memories")
        c.execute("DELETE FROM memory_verifications")


def scoring(monkeypatch, table=None) -> Scorer:
    scorer = Scorer(table)
    monkeypatch.setattr(head, "_scorer", scorer)
    return scorer


def supervising(monkeypatch, relation="replaces", confidence=0.99):
    asked: list[tuple[str, str]] = []

    def fake(new, old):
        asked.append((new, old))
        return None if relation is None else verifier.Verdict(relation, confidence, 5)

    monkeypatch.setattr(verifier, "ask", fake)
    return asked


def said(*texts):
    out = [memory.remember(t) for t in texts]
    memory.drain_verifications()
    return out


def retired_by(memory_id):
    return memory.get(memory_id)["superseded_by"]


OLD_APP, NEW_APP = "Spotify is basically my entire day.", "Switched to Apple Music, it came free with the Mac."
OLD_DB, NEW_DB = "I use Postgres", "I use MySQL"


# ── the flag and the model ───────────────────────────────────────────────────
def test_the_head_is_off_by_default(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_MEMORY_HEAD", raising=False)
    assert not head.enabled()


def test_flag_off_never_asks_the_head(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD", "0")
    scorer = scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.99})
    first, _ = said(OLD_APP, NEW_APP)
    assert scorer.states == [] and retired_by(first["id"]) is None


def test_with_no_model_installed_the_verifier_gets_the_save(monkeypatch, tmp_path):
    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_MODEL", str(tmp_path / "missing"))
    monkeypatch.setenv("PRIMNOX2_MEMORY_LLM_VERIFY", "1")
    asked = supervising(monkeypatch)
    first, second = said(OLD_APP, NEW_APP)
    assert not head.available()
    assert asked == [(NEW_APP, OLD_APP)]
    assert retired_by(first["id"]) == second["id"]


class _FakeAgent:
    def __init__(self, p):
        self.p = p

    def predict_batch(self, states, questions):
        return [{"answers": {"relation": {"probabilities": {"replaces": self.p}}}} for _ in states]


def test_the_gpu_export_is_preferred_when_it_loads(monkeypatch):
    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setattr(head, "_gpu_agent", lambda: (_FakeAgent(0.9), "DmlExecutionProvider"))
    monkeypatch.setattr(head, "_cpu_agent", lambda: pytest.fail("the CPU model was loaded"))
    scorer = head._load()
    assert scorer(["a", "b"]) == [0.9, 0.9]
    assert head.device() == "DmlExecutionProvider"


def test_the_cpu_model_is_used_when_there_is_no_gpu_export(monkeypatch):
    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setattr(head, "_gpu_agent", lambda: None)
    monkeypatch.setattr(head, "_cpu_agent", lambda: _FakeAgent(0.2))
    assert head._load()(["a"]) == [0.2]
    assert head.device() == "cpu"


def test_a_gpu_that_fails_to_start_falls_back_to_the_cpu(monkeypatch, caplog):
    def broken():
        raise RuntimeError("DmlExecutionProvider did not initialise")

    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setattr(head, "_gpu_agent", broken)
    monkeypatch.setattr(head, "_cpu_agent", lambda: _FakeAgent(0.3))
    with caplog.at_level("WARNING", logger=head.log.name):
        assert head._load()(["a"]) == [0.3]
    assert head.device() == "cpu"
    assert any("GPU" in r.getMessage() for r in caplog.records)


# ── what it decides ──────────────────────────────────────────────────────────
def test_the_head_retires_an_update_the_rules_left_standing(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.9})
    first, second = said(OLD_APP, NEW_APP)
    assert retired_by(first["id"]) == second["id"]
    assert memory.get(second["id"])["supersedes"] == f'["{first["id"]}"]'
    assert head.stats["retired"] == 1


def test_the_retirement_is_dated_by_the_new_memory(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.9})
    first, second = said(OLD_APP, NEW_APP)
    assert memory.get(first["id"])["updated_at"] == memory.get(second["id"])["created_at"]


def test_below_the_threshold_nothing_is_retired(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.4})
    first, _ = said(OLD_APP, NEW_APP)
    assert retired_by(first["id"]) is None


def test_the_threshold_is_the_tunable(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.4})
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_THRESHOLD", "0.3")
    first, second = said(OLD_APP, NEW_APP)
    assert retired_by(first["id"]) == second["id"]


def test_a_retirement_the_rules_made_and_the_head_does_not_back_is_undone(monkeypatch):
    scoring(monkeypatch, {(OLD_DB, NEW_DB): 0.05})
    monkeypatch.setattr(head, "_scorer", None)          # the rules alone first, to be sure they retire it
    first = memory.remember(OLD_DB)
    second = memory.remember(NEW_DB)
    memory.drain_verifications()
    assert retired_by(first["id"]) == second["id"], "precondition: the rules retire this pair"
    with db.tx() as c:
        c.execute("DELETE FROM memories")
    scoring(monkeypatch, {(OLD_DB, NEW_DB): 0.05})
    first, second = said(OLD_DB, NEW_DB)
    assert retired_by(first["id"]) is None
    assert memory.get(second["id"])["supersedes"] is None
    assert head.stats["restored"] == 1


def test_a_retirement_the_rules_made_and_the_head_backs_stays(monkeypatch):
    scoring(monkeypatch, {(OLD_DB, NEW_DB): 0.95})
    first, second = said(OLD_DB, NEW_DB)
    assert retired_by(first["id"]) == second["id"]
    assert head.stats["restored"] == 0


def test_the_question_is_worded_exactly_as_the_head_was_trained(monkeypatch):
    scorer = scoring(monkeypatch)
    said(OLD_APP, NEW_APP)
    (state,) = scorer.states
    assert re.fullmatch(r'Earlier \(\d{4}-\d\d-\d\d\) the user said: "Spotify is basically my entire day\."\n'
                        r'Later \(\d{4}-\d\d-\d\d\) the user said: "Switched to Apple Music, it came free '
                        r'with the Mac\."', state)
    assert head.QUESTIONS["relation"]["instructions"] == "How does the later message relate to the earlier statement?"
    assert set(head.QUESTIONS["relation"]["criteria"]) == {"replaces", "adds", "detail", "other", "event"}


# ── which pairs it is asked about ────────────────────────────────────────────
def test_only_earlier_standing_memories_are_candidates(monkeypatch):
    scorer = scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.9})
    said(OLD_APP, NEW_APP, "Tidal now, the playlist sync is better.")
    # the second save is judged against the first; the third against the second
    # only, because the first is already retired
    pairs = [tuple(re.findall(r'said: "(.*)"', s)) for s in scorer.states]
    assert pairs == [(OLD_APP, NEW_APP), (NEW_APP, "Tidal now, the playlist sync is better.")]


def test_a_memory_sharing_a_name_is_asked_even_past_the_similarity_cap(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_CANDIDATES", "1")
    scorer = scoring(monkeypatch)
    said("Weekend trips with Tom are the best part of my month.",
         "I take the tram to work.",
         "I bike to work most days.",
         "Tom and I broke up last week.")
    asked = [tuple(re.findall(r'said: "(.*)"', s)) for s in scorer.states[-2:]]
    olds = {older for older, newer in asked if newer == "Tom and I broke up last week."}
    assert "Weekend trips with Tom are the best part of my month." in olds


# ── when it is unsure, and what it never does alone ──────────────────────────
def test_an_unsure_head_is_overridden_by_a_sure_supervisor(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    asked = supervising(monkeypatch, "another_value", 0.99)
    first, _ = said(OLD_APP, NEW_APP)
    assert asked == [(NEW_APP, OLD_APP)]
    assert retired_by(first["id"]) is None


def test_a_hesitant_supervisor_leaves_the_heads_call(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    supervising(monkeypatch, "another_value", 0.7)
    first, second = said(OLD_APP, NEW_APP)
    assert retired_by(first["id"]) == second["id"]


def test_a_sure_head_is_not_escalated(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.97})
    asked = supervising(monkeypatch, "another_value", 0.99)
    first, second = said(OLD_APP, NEW_APP)
    assert asked == [] and retired_by(first["id"]) == second["id"]


def test_supervision_can_be_turned_off(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_SUPERVISE", "0")
    asked = supervising(monkeypatch, "another_value", 0.99)
    first, second = said(OLD_APP, NEW_APP)
    assert asked == [] and retired_by(first["id"]) == second["id"]


ALLERGY, LATER = "I'm allergic to penicillin.", "Turns out the penicillin allergy was a misdiagnosis, the test was clear."


def test_a_safety_fact_is_never_retired_on_the_heads_word_alone(monkeypatch):
    scoring(monkeypatch, {(ALLERGY, LATER): 0.99})
    supervising(monkeypatch, None)                       # no supervisor reachable
    first, _ = said(ALLERGY, LATER)
    assert retired_by(first["id"]) is None


def test_a_safety_fact_is_retired_when_the_supervisor_is_sure_too(monkeypatch):
    scoring(monkeypatch, {(ALLERGY, LATER): 0.99})
    asked = supervising(monkeypatch, "replaces", 0.99)
    first, second = said(ALLERGY, LATER)
    assert asked == [(LATER, ALLERGY)]
    assert retired_by(first["id"]) == second["id"]


def test_supervised_answers_are_recorded_as_training_data(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    supervising(monkeypatch, "another_value", 0.99)
    said(OLD_APP, NEW_APP)
    (row,) = verifier.decisions()
    assert (row["old_text"], row["new_text"], row["relation"], row["applied"]) == (
        OLD_APP, NEW_APP, "another_value", 0)


# ── the world moving on meanwhile ────────────────────────────────────────────
def test_a_memory_forgotten_meanwhile_is_not_retired(monkeypatch):
    first = memory.remember(OLD_APP)

    def forget_then_score(states):
        memory.forget(first["id"])
        return [0.99] * len(states)

    monkeypatch.setattr(head, "_scorer", forget_then_score)
    memory.remember(NEW_APP)
    memory.drain_verifications()
    assert memory.get(first["id"])["superseded_by"] is None


def test_the_head_never_runs_without_an_encoder(monkeypatch):
    scorer = scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.99})
    monkeypatch.setattr(retrieval, "_encoder", None)
    monkeypatch.setattr(retrieval, "_failed", True)
    first, _ = said(OLD_APP, NEW_APP)
    assert scorer.states == [] and retired_by(first["id"]) is None


def test_a_head_that_fails_leaves_the_rules_result_and_logs_once(monkeypatch, caplog):
    def broken(states):
        raise RuntimeError("model blew up")

    monkeypatch.setattr(head, "_scorer", broken)
    with caplog.at_level("WARNING", logger=head.log.name):
        first, second = said(OLD_DB, NEW_DB)
        said("Spotify all day.")
    assert retired_by(first["id"]) == second["id"]       # the rules' own decision stands
    assert len([r for r in caplog.records if "memory head" in r.getMessage()]) == 1
