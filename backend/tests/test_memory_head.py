"""The memory judge: the local Gemma 4 decides, in the background, which older
memories a new one makes out of date.

Gemma is never called here. `head._scorer` is replaced by a table of
P(replaces) per (older, newer) pair, `head.review` (the second look) by a fake,
and a fake encoder maps text onto a few concepts so similarity behaves
predictably. What is sent to Ollama, and how its replies are read, is checked
on canned replies.
"""
from __future__ import annotations

import math
import re

import pytest

from primnox2.memory import head
from primnox2.memory import service as memory
from primnox2.memory import verifier
from primnox2.settings import tunables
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
    monkeypatch.setattr(head, "_state", {"warned": False, "down_until": 0.0, "device": None})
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
    """Gemma's second look, faked; records (newer, older) for each pair it saw."""
    asked: list[tuple[str, str]] = []

    def fake(state):
        older, newer = re.findall(r'said: "(.*)"', state)
        asked.append((newer, older))
        return None if relation is None else verifier.Verdict(relation, confidence, 5)

    monkeypatch.setattr(head, "review", fake)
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
def test_the_judge_is_off_by_default(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_MEMORY_HEAD", raising=False)
    assert not head.enabled()


def test_flag_off_never_asks_the_judge(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD", "0")
    scorer = scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.99})
    first, _ = said(OLD_APP, NEW_APP)
    assert scorer.states == [] and retired_by(first["id"]) is None


def test_the_model_is_gemma_unless_set(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_MEMORY_HEAD_MODEL", raising=False)
    assert head.model_name() == "gemma4:26b-a4b-it-q4_K_M"
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_MODEL", "gemma4:e4b")
    assert head.model_name() == "gemma4:e4b"


def test_with_ollama_unreachable_the_verifier_gets_the_save(monkeypatch):
    # conftest points OLLAMA_HOST at a port that refuses at once.
    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setenv("PRIMNOX2_MEMORY_LLM_VERIFY", "1")
    asked = []

    def fake_ask(new, old):
        asked.append((new, old))
        return verifier.Verdict("replaces", 0.99, 5)

    monkeypatch.setattr(verifier, "ask", fake_ask)
    first, second = said(OLD_APP, NEW_APP)
    assert not head.available()
    assert asked == [(NEW_APP, OLD_APP)]
    assert retired_by(first["id"]) == second["id"]


def test_the_judge_is_tried_again_after_the_pause(monkeypatch):
    head._unavailable("down")
    assert not head.available()
    monkeypatch.setattr(head, "_state", {**head._state, "down_until": 0.0})
    assert head.available()


# ── what is sent to Ollama ───────────────────────────────────────────────────
def capturing(monkeypatch, reply):
    sent: list[tuple[str, dict]] = []

    def fake_post(path, body):
        sent.append((path, body))
        return reply

    monkeypatch.setattr(head, "_post", fake_post)
    return sent


def test_the_first_look_asks_the_native_route_with_reasoning_off(monkeypatch):
    sent = capturing(monkeypatch, {"message": {"content": '{"relation": "replaces"}'}})
    state = head.state({"text": OLD_APP, "created_at": 0}, {"text": NEW_APP, "created_at": 86_400_000})
    assert head._first_look(state) == 1.0
    ((path, body),) = sent
    assert path == "/api/chat"
    assert body["model"] == head.model_name()
    assert body["think"] is False and body["format"] == "json" and body["logprobs"] is True
    assert body["options"]["num_ctx"] == tunables.get("models.ollama_context")
    assert body["options"]["num_predict"] == head.ANSWER_TOKENS
    assert body["options"]["temperature"] == 0
    assert body["messages"] == [{"role": "system", "content": head.SYSTEM}, {"role": "user", "content": state}]


def test_the_second_look_reasons_with_room_to_answer(monkeypatch):
    sent = capturing(monkeypatch, {"message": {"thinking": "...", "content": '```json\n{"relation": "adds"}\n```'}})
    verdict = head.review("Earlier ... Later ...")
    assert (verdict.relation, verdict.confidence) == ("adds", 1.0)
    ((_, body),) = sent
    assert body["think"] is True and "format" not in body
    assert body["options"]["num_predict"] == head.REVIEW_TOKENS >= 1024


def test_the_prompt_asks_the_heads_question_with_its_five_relations():
    assert head.QUESTION == "How does the later message relate to the earlier statement?"
    assert head.QUESTION in head.SYSTEM
    assert set(head.RELATION) == {"replaces", "adds", "detail", "other", "event"}
    for name, meaning in head.RELATION.items():
        assert f"- {name}: {meaning}" in head.SYSTEM


def test_the_pair_is_shown_as_the_head_was_shown_it(monkeypatch):
    scorer = scoring(monkeypatch)
    said(OLD_APP, NEW_APP)
    (state,) = scorer.states
    assert re.fullmatch(r'Earlier \(\d{4}-\d\d-\d\d\) the user said: "Spotify is basically my entire day\."\n'
                        r'Later \(\d{4}-\d\d-\d\d\) the user said: "Switched to Apple Music, it came free '
                        r'with the Mac\."', state)


# ── how replies are read ─────────────────────────────────────────────────────
def lp(token, *alternatives):
    """One token Gemma wrote, with the alternatives it weighed as (token, p)."""
    return {"token": token, "logprob": 0.0,
            "top_logprobs": [{"token": t, "logprob": math.log(p)} for t, p in alternatives]}


def test_p_replaces_comes_from_the_tokens_it_weighed():
    reply = {"message": {"content": '{"relation": "replaces"}'},
             "logprobs": [lp('{"'), lp("relation"), lp('":'), lp(' "'),
                          lp("re", ("re", 0.6), ("adds", 0.3), ("other", 0.1)), lp("places"), lp('"}')]}
    relation, p_relation, p_replaces = head.read(reply)
    assert relation == "replaces"
    assert p_relation == pytest.approx(0.6) and p_replaces == pytest.approx(0.6)


def test_the_last_relation_counts_when_the_reasoning_names_one_first():
    reasoning = [lp("The"), lp(' "'), lp("relation"), lp('": "'), lp("replaces", ("replaces", 1.0)), lp('"')]
    answer = [lp('{"'), lp("relation"), lp('": "'), lp("other", ("other", 0.9), ("replaces", 0.1)), lp('"}')]
    reply = {"message": {"thinking": "...", "content": '{"relation": "other"}'}, "logprobs": reasoning + answer}
    assert head.read(reply) == ("other", pytest.approx(0.9), pytest.approx(0.1))


def test_without_token_probabilities_the_named_relation_is_taken_as_certain():
    assert head.read({"message": {"content": '{"relation": "detail"}'}}) == ("detail", 1.0, 0.0)


def test_a_reply_naming_no_known_relation_is_no_answer():
    assert head.read({"message": {"content": '{"relation": "supersedes"}'}}) is None
    assert head.read({"message": {"content": "I think it replaces it."}}) is None


def test_reasoning_that_runs_out_of_budget_is_no_answer_and_says_so(caplog):
    with caplog.at_level("WARNING", logger=head.log.name):
        assert head.read({"message": {"thinking": "Let me consider...", "content": ""}}) is None
    assert any("token budget" in r.getMessage() for r in caplog.records)


def test_an_unreadable_answer_is_asked_for_once_more_then_given_up(monkeypatch):
    sent = capturing(monkeypatch, {"message": {"content": "not json"}})
    assert head._first_look("Earlier ... Later ...") is None
    assert len(sent) == head.ATTEMPTS and head.stats["unanswered"] == 1


# ── what it decides ──────────────────────────────────────────────────────────
def test_the_judge_retires_an_update_the_rules_left_standing(monkeypatch):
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


def _rules_retire_db_pair(monkeypatch):
    monkeypatch.setattr(head, "_scorer", None)
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD", "0")      # the rules alone, to be sure they retire it
    first = memory.remember(OLD_DB)
    second = memory.remember(NEW_DB)
    memory.drain_verifications()
    assert retired_by(first["id"]) == second["id"], "precondition: the rules retire this pair"
    with db.tx() as c:
        c.execute("DELETE FROM memories")
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD", "1")


def test_a_retirement_the_rules_made_and_the_judge_does_not_back_is_undone(monkeypatch):
    _rules_retire_db_pair(monkeypatch)
    scoring(monkeypatch, {(OLD_DB, NEW_DB): 0.05})
    first, second = said(OLD_DB, NEW_DB)
    assert retired_by(first["id"]) is None
    assert memory.get(second["id"])["supersedes"] is None
    assert head.stats["restored"] == 1


def test_a_retirement_the_rules_made_and_the_judge_backs_stays(monkeypatch):
    scoring(monkeypatch, {(OLD_DB, NEW_DB): 0.95})
    first, second = said(OLD_DB, NEW_DB)
    assert retired_by(first["id"]) == second["id"]
    assert head.stats["restored"] == 0


def test_a_pair_with_no_answer_keeps_the_rules_decision(monkeypatch):
    _rules_retire_db_pair(monkeypatch)
    monkeypatch.setattr(head, "_scorer", lambda states: [None] * len(states))
    first, second = said(OLD_DB, NEW_DB)
    assert retired_by(first["id"]) == second["id"]
    assert head.stats["restored"] == 0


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
def test_an_unsure_first_look_is_overridden_by_a_sure_second_look(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    asked = supervising(monkeypatch, "adds", 0.99)
    first, _ = said(OLD_APP, NEW_APP)
    assert asked == [(NEW_APP, OLD_APP)]
    assert retired_by(first["id"]) is None


def test_a_hesitant_second_look_leaves_the_first(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    supervising(monkeypatch, "adds", 0.7)
    first, second = said(OLD_APP, NEW_APP)
    assert retired_by(first["id"]) == second["id"]


def test_a_sure_first_look_is_not_escalated(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.97})
    asked = supervising(monkeypatch, "adds", 0.99)
    first, second = said(OLD_APP, NEW_APP)
    assert asked == [] and retired_by(first["id"]) == second["id"]


def test_the_second_look_can_be_turned_off(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    monkeypatch.setenv("PRIMNOX2_MEMORY_HEAD_SUPERVISE", "0")
    asked = supervising(monkeypatch, "adds", 0.99)
    first, second = said(OLD_APP, NEW_APP)
    assert asked == [] and retired_by(first["id"]) == second["id"]


ALLERGY, LATER = "I'm allergic to penicillin.", "Turns out the penicillin allergy was a misdiagnosis, the test was clear."


def test_a_safety_fact_is_never_retired_on_the_first_look_alone(monkeypatch):
    scoring(monkeypatch, {(ALLERGY, LATER): 0.99})
    supervising(monkeypatch, None)                       # the second look gives no answer
    first, _ = said(ALLERGY, LATER)
    assert retired_by(first["id"]) is None


def test_a_safety_fact_is_retired_when_the_second_look_is_sure_too(monkeypatch):
    scoring(monkeypatch, {(ALLERGY, LATER): 0.99})
    asked = supervising(monkeypatch, "replaces", 0.99)
    first, second = said(ALLERGY, LATER)
    assert asked == [(LATER, ALLERGY)]
    assert retired_by(first["id"]) == second["id"]


def test_a_safety_fact_stands_when_the_second_look_is_not_sure_enough(monkeypatch):
    scoring(monkeypatch, {(ALLERGY, LATER): 0.99})
    supervising(monkeypatch, "replaces", 0.9)
    first, _ = said(ALLERGY, LATER)
    assert retired_by(first["id"]) is None


def test_second_looks_are_recorded_as_training_data(monkeypatch):
    scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.6})
    supervising(monkeypatch, "adds", 0.99)
    said(OLD_APP, NEW_APP)
    (row,) = verifier.decisions()
    assert (row["old_text"], row["new_text"], row["relation"], row["applied"], row["model"]) == (
        OLD_APP, NEW_APP, "adds", 0, head.model_name())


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


def test_the_judge_never_runs_without_an_encoder(monkeypatch):
    scorer = scoring(monkeypatch, {(OLD_APP, NEW_APP): 0.99})
    monkeypatch.setattr(retrieval, "_encoder", None)
    monkeypatch.setattr(retrieval, "_failed", True)
    first, _ = said(OLD_APP, NEW_APP)
    assert scorer.states == [] and retired_by(first["id"]) is None


def test_a_judge_that_fails_leaves_the_rules_result_and_logs_once(monkeypatch, caplog):
    def broken(states):
        raise RuntimeError("model blew up")

    monkeypatch.setattr(head, "_scorer", broken)
    with caplog.at_level("WARNING", logger=head.log.name):
        first, second = said(OLD_DB, NEW_DB)
        said("Spotify all day.")
    assert retired_by(first["id"]) == second["id"]       # the rules' own decision stands
    assert len([r for r in caplog.records if "memory head" in r.getMessage()]) == 1
