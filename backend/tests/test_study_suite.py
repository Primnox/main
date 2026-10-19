"""The topic suite's dry run (plan task 17): the scripted model through the
real pipeline gives a well-formed report.

It calls the suite's pieces rather than its main(), which re-points the
database; tests share the session's scratch database and must not move it.
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timezone
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "study_suite" / "run.py"


@pytest.fixture(scope="module")
def suite():
    spec = importlib.util.spec_from_file_location("study_suite_run", _PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_suite_has_twenty_topics_with_unique_ids_and_some_pages_to_cite(suite):
    topics = suite.load_topics()
    assert len(topics) == 20
    assert len({t["id"] for t in topics}) == 20
    assert sum(1 for t in topics if t.get("sources")) >= 5


def test_every_topic_plans_cleanly_with_the_scripted_model(suite):
    rows = [suite.run_topic(t, dry_run=True) for t in suite.load_topics()]
    bad = [(r["id"], r["outcome"], r["reason"], r["failures"]) for r in rows if r["outcome"] != "ok"]
    assert not bad
    assert all(r["first_beat_s"] is not None and r["beats"] > 0 for r in rows)
    summary = suite.summarise(rows)
    assert summary["citations"] == summary["citations_verified"] == 5
    assert suite.meets_bar(summary)


def test_the_report_has_a_verdict_and_one_row_per_topic(suite):
    topics = [t for t in suite.load_topics() if t["id"] in {"bfs", "big-o", "avl-single-rotation"}]
    rows = [suite.run_topic(t, dry_run=True) for t in topics]
    md = suite.to_markdown(rows, suite.summarise(rows), mode="dry run", model=None,
                           when=datetime(2026, 10, 20, tzinfo=timezone.utc))
    assert "**Valid (ok): 3/3**" in md
    assert "meets the spec's bar" in md
    table = [line for line in md.splitlines() if line.startswith("| ") and not line.startswith("| Topic")]
    assert sorted(line.split(" | ")[0][2:] for line in table) == ["avl-single-rotation", "bfs", "big-o"]


def test_a_crashing_model_is_a_failed_row_not_a_crashed_suite(suite, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("ollama went away")

    monkeypatch.setattr(suite, "scripted_model", lambda topic: boom)
    row = suite.run_topic(suite.load_topics()[0], dry_run=True)
    assert row["outcome"] == "failed"
    assert row["first_beat_s"] is None


def test_a_miss_on_validity_or_citations_misses_the_bar(suite):
    base = {"topics": 20, "ok": 18, "citations": 5, "citations_verified": 5}
    assert suite.meets_bar(base)
    assert not suite.meets_bar({**base, "ok": 17})
    assert not suite.meets_bar({**base, "citations_verified": 4})
    assert suite.meets_bar({"topics": 3, "ok": 3, "citations": 0, "citations_verified": 0})
    assert not suite.meets_bar({"topics": 3, "ok": 2, "citations": 0, "citations_verified": 0})
