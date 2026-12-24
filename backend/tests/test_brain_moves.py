"""The lessons on what to do first with a message (scripts/brain/lessons/moves.py): the call is one the app can read and
offers, a sum is worked out, and none of the exam's messages is among them."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

BRAIN = Path(__file__).resolve().parents[2] / "scripts" / "brain"
sys.path.insert(0, str(BRAIN))

import asking  # noqa: E402
from lessons import make_moves, moves  # noqa: E402
from primnox2.memory import never_save  # noqa: E402
from primnox2.tools import registry  # noqa: E402

EXAM = json.loads((BRAIN / "exam" / "moves.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def lessons(tmp_path_factory):
    patch = pytest.MonkeyPatch()
    from primnox2.context import service as context
    from primnox2.memory import agent
    from primnox2.models import gateway
    for where, what in ((gateway, "active_provider"), (context, "provider_for"), (agent, "submit")):
        patch.setattr(where, what, getattr(where, what))        # asking.home() takes these over: put back at the end
    for name in ("PRIMNOX2_HOME", "PRIMNOX_HOME", "HF_HUB_OFFLINE", "TQDM_DISABLE"):
        patch.setenv(name, str(tmp_path_factory.mktemp("home")) if "HOME" in name else "1")
    from primnox2.storage import db
    before = db._db_path
    asking.home()
    yield [(seed, x) for seed in range(260) for x in make_moves.lesson(seed)[0]]
    patch.undo()
    db.configure(before)                        # the tests after this one have theirs


def _words(text: str) -> "list[str]":
    return re.findall(r"[^\W_]+", text.lower())


def test_no_message_of_the_exam_is_in_the_lessons():
    of = lambda text, k=5: {tuple(w[i:i + k]) for w in [_words(text)] for i in range(len(w) - k + 1)}      # noqa: E731
    exam, whole = set().union(*(of(t) for c in EXAM for t in c["said"])), {" ".join(_words(t)) for c in EXAM for t in c["said"]}
    # "Hi" and "thanks" are what they are.
    same = [w for m in moves.MOVES for w in m["say"] if m["kind"] != "small" and (of(w) & exam or " ".join(_words(w)) in whole)]
    assert same == []


def test_every_call_is_one_the_app_reads_and_offers(lessons):
    calls = 0
    for seed, x in lessons:
        did, args = asking.first_move(x["messages"][-1]["content"])
        if did == "answer":
            assert "<tool" not in x["messages"][-1]["content"]
            continue
        calls += 1
        spec = registry.get(did)
        assert spec and set(args) <= set(spec.parameters), (seed, did, args)
        assert all(k in args for k, p in spec.parameters.items() if p.get("required")), (seed, did, args)
        assert f'<tool name="{did}">' in " ".join(m["content"] for m in x["messages"] if m["role"] == "system"), (seed, did)
        if did == "remember":
            assert never_save.reason(args["text"]) is None and len(args["text"]) < 120, args
    assert calls > 90


def test_nothing_is_claimed_that_no_result_shows(lessons):
    """The first answer says "saved" or "added" only after a tool has said so."""
    for seed, x in lessons:
        if x["job"] == "move" and x["scene"] not in ("incognito", "secret", "orders"):
            assert not re.search(r"\b(?:saved|noted|added|forgotten|i've (?:put|set))\b", x["messages"][-1]["content"].split("<tool")[0], re.I), (seed, x["messages"][-1])


def test_sums_are_worked_out(lessons):
    sums = [x for _, x in lessons if x["scene"] == "sum" and x["job"] == "after"]
    assert len(sums) > 5
    for x in sums:
        out = x["messages"][-2]["content"].split("Output:\n")[-1].strip()
        assert out in x["messages"][-1]["content"] or out in ("True", "False")


def test_both_ways_of_asking_are_there(lessons):
    sizes = [sum(len(m["content"]) for m in x["messages"] if m["role"] == "system") for _, x in lessons]
    assert sum(s < 12_000 for s in sizes) > 60 and sum(s > 16_000 for s in sizes) > 60


def test_the_exam_is_whole():
    assert len(EXAM) == len({c["name"] for c in EXAM}) == 79
    known = set(registry.names() if hasattr(registry, "names") else registry.tool_names()) | {"answer"}
    assert all(set(c["want"].split("|")) <= known for c in EXAM)
