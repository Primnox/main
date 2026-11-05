"""Weight-space programming in Primnox Core — the compiled intent network,
the spelling layer and the associative memory.

The evaluation floors at the bottom are the measured numbers (see
`python -m primnox2.engine --eval`). They exist so a change that makes the
network worse fails loudly instead of quietly shipping.
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta

import pytest

from primnox2.engine import MemoryStore, PrimnoxCore, evaluate, intent_spec, nlu, spelling, weights

NOW = datetime(2026, 11, 5, 9, 30)


# ── the network is compiled, not trained ─────────────────────────────────
def test_weights_are_a_pure_function_of_the_spec():
    a, b = weights.compile_network(), weights.compile_network()
    assert a.columns == b.columns and a.idf == b.idf            # same spec, same weights, every time
    rows, features = a.shape
    assert rows == sum(len(v) for v in intent_spec.PROTOTYPES.values())
    assert features > 500


def test_changing_the_spec_is_the_only_way_to_change_a_weight():
    spec = {k: list(v) for k, v in intent_spec.PROTOTYPES.items()}
    before = weights.compile_network(spec).classify("feed the goldfish")
    spec["chat"] = spec["chat"] + ["feed the goldfish"]
    after = weights.compile_network(spec).classify("feed the goldfish")
    assert after[0][0] == "chat" and after[0][1] > (before[0][1] if before else 0)


@pytest.mark.skipif(importlib.util.find_spec("numpy") is None, reason="numpy only needed for the dense export")
def test_dense_export_computes_the_same_network():
    import numpy as np

    net = weights.network()
    w1, w2, features = net.as_dense()
    assert w1.shape == net.shape and w2.shape == (len(net.intents), net.shape[0])
    x = np.zeros(len(features), dtype=np.float32)
    col = {f: j for j, f in enumerate(features)}
    for f, v in net.encode("organise my day").items():
        x[col[f]] = v
    h = w1 @ x                                                   # layer 1, as a matrix product
    y = (w2 * h).max(axis=1)                                     # layer 2: max-pool per intent
    assert net.intents[int(y.argmax())] == "plan_day"
    sparse_best = net.classify("organise my day")[0]
    assert abs(float(y.max()) - sparse_best[1]) < 1e-4


def test_rows_are_unit_vectors():
    net = weights.network()
    norms: dict[int, float] = {}
    for entries in net.columns.values():
        for row, w in entries:
            norms[row] = norms.get(row, 0.0) + w * w
    assert all(abs(n - 1.0) < 1e-6 for n in norms.values())


# ── understanding beyond the rules ───────────────────────────────────────
@pytest.mark.parametrize("text, intent", [
    ("orgnise my dya", "plan_day"),
    ("arrange my agenda for today", "plan_day"),
    ("remnd me to call mom at 5", "reminder"),
    ("remindme to stretch at 6", "reminder"),
    ("kill some time with me", "bored"),
    ("back to where we were", "continue"),
    ("tel me a joke", "creative_joke"),
    ("what info do you have on me", "recall"),
    ("nudge me in 15 minutes to stand up", "reminder"),
])
def test_typos_and_new_phrasings(text, intent):
    assert nlu.parse_rules_only(text, NOW).intent != intent      # the rules alone miss these
    assert nlu.parse(text, NOW).intent == intent


@pytest.mark.parametrize("text", [
    "I'm taking a plane to goa", "the planet is warming", "I finished the memory layer",
    "my day was long", "the plan worked out great", "I'm working on my thesis", "I live in Bangalore",
])
def test_statements_are_not_rerouted(text):
    assert nlu.parse(text, NOW).intent == "chat"


def test_a_shape_match_alone_is_not_evidence():
    # Same form as "do it"/"who am i", no shared content — must stay a question about the world.
    assert nlu.parse("why is the sky blue", NOW).intent == "knowledge"


# ── spelling: proposals only, never forced ───────────────────────────────
@pytest.mark.parametrize("typo, fix", [
    ("orgnise", "organise"), ("remnd", "remind"), ("joek", "joke"), ("helo", "hello"),
    ("hellooo", "hello"), ("boored", "bored"), ("reccomend", "recommend"), ("rember", "remember"),
    ("remindme", "remind me"), ("organzie", "organize"),
])
def test_typo_shaped_corrections(typo, fix):
    assert spelling.correct_word(typo) == fix


@pytest.mark.parametrize("real_word", ["layer", "plane", "planet", "plant", "racing", "joker", "named",
                                       "thesis", "world", "board"])
def test_real_words_are_left_alone(real_word):
    assert spelling.correct_word(real_word) is None


def test_names_are_left_alone():
    assert spelling.propose("my friend Remnd is here") == []


def test_corrected_text_is_what_gets_saved():
    core = PrimnoxCore(MemoryStore(), clock=lambda: NOW)
    reply = core.respond("remnd me to call mom at 5")
    assert "call mom" in reply.text and "remnd" not in reply.text
    assert any(line.startswith("spelling: remnd → remind") for line in reply.trace)


# ── associative memory ───────────────────────────────────────────────────
def _store() -> MemoryStore:
    m = MemoryStore()
    m.add_fact("attribute", "Rex", key="dog's name", text="my dog's name is Rex", now=NOW)
    m.add_fact("attribute", "Riya", key="sister", text="my sister is called Riya", now=NOW)
    m.add_fact("allergic_to", "peanuts", text="I'm allergic to peanuts", now=NOW)
    m.touch_project("thesis", now=NOW, description="my thesis on climate models")
    m.touch_project("Primnox", now=NOW, description="Primnox, an AI OS")
    return m


@pytest.mark.parametrize("query, expected", [
    ("what is my pet called", "Rex"), ("anything about my family", "Riya"),
    ("the climate thing", "thesis"), ("the AI project", "Primnox"), ("can I eat a snickers bar", "peanuts"),
])
def test_association_reaches_what_word_overlap_cannot(query, expected):
    m = _store()
    assert not [f for f in m.search(query, limit=3) if f["value"] == expected]
    hit = m.associate(query, k=1)[0].payload[1]
    assert (hit.get("value") or hit.get("name")) == expected


def test_unrelated_questions_recall_nothing():
    assert _store().associate("tell me about quantum physics") == []


def test_a_write_is_recallable_at_once_and_a_forget_removes_it():
    m = _store()
    m.add_fact("likes", "salsa dancing", text="I love salsa dancing", now=NOW)
    assert m.associate("what kind of dancing do I do", k=1)[0].payload[1]["value"] == "salsa dancing"
    m.forget("salsa dancing")
    assert not [h for h in m.associate("what kind of dancing do I do") if h.payload[1].get("value") == "salsa dancing"]


def test_attention_sums_to_at_most_one():
    hits = _store().associate("my family and my dog", k=3, min_similarity=0.0)
    assert 0 < sum(h.attention for h in hits) <= 1.0 + 1e-6


def test_continue_picks_the_project_you_name():
    now = {"t": NOW}
    core = PrimnoxCore(MemoryStore(), clock=lambda: now["t"])
    history: list[tuple[str, str]] = []
    for msg in ("I'm writing my thesis on climate models", "I'm building Primnox, an AI OS"):
        now["t"] += timedelta(minutes=5)
        reply = core.respond(msg, history)
        history += [("user", msg), ("assistant", reply.text)]
    assert "thesis" in core.respond("continue the climate thing", history).text.split("\n")[0]


def test_food_question_gets_an_allergy_warning():
    core = PrimnoxCore(MemoryStore(), clock=lambda: NOW)
    core.respond("I'm allergic to peanuts")
    assert "allergic to peanuts" in core.respond("can I eat a snickers bar?").text


# ── measured floors ──────────────────────────────────────────────────────
def _total(result: dict) -> tuple[int, int, int]:
    return (sum(r["rules"] for r in result.values()), sum(r["hybrid"] for r in result.values()),
            sum(r["n"] for r in result.values()))


def test_heldout_floor():
    rules, hybrid, n = _total(evaluate.intents(evaluate.eval_set.HELDOUT_2))
    assert hybrid >= 39 and hybrid > rules, f"weights+rules {hybrid}/{n} vs rules {rules}/{n}"


def test_heldout_statements_floor():
    stay = evaluate.intents(evaluate.eval_set.HELDOUT_2)["stay"]
    assert stay["hybrid"] >= 16, stay                         # misreads of plain statements must not grow


def test_dev_set_floor():
    result = evaluate.intents(evaluate.eval_set.ALL)
    assert result["stay"]["hybrid"] == result["stay"]["n"]
    assert result["typo"]["hybrid"] >= 39 and result["paraphrase"]["hybrid"] >= 39


def test_memory_floor():
    m = evaluate.memory()
    assert m["associative"] >= 11 and m["associative"] > m["word_overlap"], m
