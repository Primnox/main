"""Search ranks memories with its own encoder (gte-small); everything else keeps
MiniLM. Neither model is loaded here: both are fakes that map text onto concepts."""
from __future__ import annotations

import re
import zlib

import pytest

from primnox2.memory import embeddings
from primnox2.memory import service as memory
from primnox2.storage import db
from primnox2.tools import retrieval


def concepts(groups):
    """Each text gets its own direction (so unrelated texts score ~0) plus a heavy
    shared direction per concept it mentions (so related ones score ~0.9)."""
    class Fake:
        calls = 0

        def __call__(self, texts):
            Fake.calls += len(texts)
            out = []
            for text in texts:
                words = set(re.findall(r"[a-z]+", text.lower()))
                own = [0.0] * 64
                own[zlib.crc32(text.encode()) % 64] = 1.0
                out.append([3.0 if words & g else 0.0 for g in groups] + own)
            return out
    return Fake()


# MiniLM, as the tests see it: blind to hobbies
BLIND = concepts([{"phone", "pixel"}])
# the search encoder: knows knitting and watercolours are hobbies
SEEING = concepts([{"phone", "pixel"}, {"hobby", "hobbies", "knit", "watercolours", "creative"}])


@pytest.fixture(autouse=True)
def encoders(monkeypatch):
    monkeypatch.setattr(retrieval, "_encoder", BLIND)
    monkeypatch.setattr(retrieval, "_failed", False)
    monkeypatch.setattr(embeddings, "_search_fn", SEEING)
    monkeypatch.setattr(embeddings, "_search_vectors", {})
    monkeypatch.setenv("PRIMNOX2_MEMORY_EMBEDDINGS", "1")
    monkeypatch.setenv("PRIMNOX2_MEMORY_SEARCH_ENCODER", "1")
    with db.tx() as c:
        c.execute("DELETE FROM memories")
    yield
    with db.tx() as c:
        c.execute("DELETE FROM memories")


def found(question, **kw):
    return [h["text"] for h in memory.search(question, **kw)]


KNIT = "In the evenings I knit, mostly socks."
PHONE = "I'm on a Pixel 8a."


def test_search_finds_by_the_search_encoders_meaning():
    memory.remember(KNIT)
    memory.remember(PHONE)
    assert found("what creative hobbies do I do")[:1] == [KNIT]


def test_without_the_search_encoder_the_shared_one_ranks(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_SEARCH_ENCODER", "0")
    memory.remember(KNIT)
    memory.remember(PHONE)
    assert KNIT not in found("what creative hobbies do I do")


def test_a_search_encoder_still_loading_leaves_the_shared_one(monkeypatch):
    monkeypatch.setattr(embeddings, "_search_fn", None)
    monkeypatch.setattr(embeddings, "_search_state", {"loading": True, "failed": False})
    memory.remember(KNIT)
    assert KNIT not in found("what creative hobbies do I do")


def test_its_floor_is_its_own_tunable(monkeypatch):
    memory.remember(KNIT)
    monkeypatch.setenv("PRIMNOX2_MEMORY_SEARCH_MIN_SIMILARITY", "0.999")
    assert KNIT not in found("what creative hobbies do I do")


def test_each_text_is_encoded_once_across_searches(monkeypatch):
    counter = concepts([{"hobby", "hobbies", "knit", "creative"}])
    monkeypatch.setattr(embeddings, "_search_fn", counter)
    memory.remember(KNIT)
    memory.remember(PHONE)
    found("what creative hobbies do I do")
    first = type(counter).calls
    found("any creative hobbies?")
    assert type(counter).calls - first == 1                 # only the new question


def test_a_retired_memory_stays_out_however_similar():
    old = memory.remember("My hobby is knitting socks.")
    memory.remember("I gave up knitting, these days my hobby is watercolours.")
    with db.tx() as c:                                      # make sure it is retired whatever the rules said
        c.execute("UPDATE memories SET superseded_by=(SELECT id FROM memories WHERE id!=?) WHERE id=?",
                  (old["id"], old["id"]))
    assert "My hobby is knitting socks." not in found("what creative hobbies do I do")


def test_a_failing_search_encoder_falls_back_and_logs(monkeypatch, caplog):
    def broken(texts):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(embeddings, "_search_fn", broken)
    memory.remember(PHONE)
    with caplog.at_level("WARNING", logger=embeddings.log.name):
        assert found("which phone do I use")[:1] == [PHONE]
    assert any("search encoder" in r.getMessage() for r in caplog.records)
