"""The computer-use benchmark as the app runs it (primnox2/benchmark).

No run is started here — a real one opens browsers and applications. What is
pinned is everything around that process: reading its progress, listing what
it wrote, and above all the guard, because it is the one part that sits inside
every tool call the person's own chats make.
"""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from primnox2.benchmark import service as benchmark  # noqa: E402
from primnox2.chat import turns  # noqa: E402
from primnox2.tools import registry, runtime  # noqa: E402
from primnox2.tools.registry import LOW, ToolContext, ToolSpec  # noqa: E402


# ── progress ─────────────────────────────────────────────────────────────────
class _FakeProcess:
    def __init__(self, text: str, code: int = 0) -> None:
        self.stdout = io.StringIO(text)
        self.code = code

    def wait(self, timeout=None):
        return self.code


def test_progress_lines_become_rows(tmp_path):
    output = "\n".join([
        "backend http://127.0.0.1:4109 · Ollama (local) · qwen3.5:9b",
        "[  1/13] PLANNING       real_explorer_move/real  (8 calls, 39.7s) — in Final Reports=False",
        "[  2/13] PASS           real_notepad_save/real  (6 calls, 26.3s)",
        "[  3/13] INFRA          real_settings_device_name/real  (0 calls, 0.0s) — skipped: Settings is already open",
        "",
        "composite 43.5 · success {'value': 0.333, 'n': 12} · report.md",
    ])
    run = benchmark._Run("r", "primnox", "real", tmp_path, _FakeProcess(output))
    benchmark._follow(run)

    assert run.model == "Ollama (local) · qwen3.5:9b"
    assert run.total == 13 and len(run.rows) == 3
    assert run.rows[0] == {"index": 1, "variant": "real_explorer_move/real", "outcome": "planning", "calls": 8,
                           "seconds": 39.7, "detail": "in Final Reports=False"}
    assert run.rows[1]["outcome"] == "pass" and run.rows[1]["detail"] == ""
    assert run.composite == "43.5"
    assert run.status == "finished"


def test_a_stopped_run_says_stopped_not_failed(tmp_path):
    run = benchmark._Run("r", "primnox", "real", tmp_path, _FakeProcess("", code=3221225786))
    run.stopping = True
    benchmark._follow(run)
    assert run.status == "stopped"


def test_start_refuses_what_it_does_not_offer():
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.start("model", "real", "http://127.0.0.1:4109")
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.start("primnox", "everything", "http://127.0.0.1:4109")


# ── runs on disk ─────────────────────────────────────────────────────────────
def _write_run(root, name, rows, card=True):
    path = root / name
    path.mkdir(parents=True)
    with open(path / "results.jsonl", "w", encoding="utf-8") as fh:
        for primary, variant in rows:
            fh.write(json.dumps({"variant": variant, "family": variant.split("/")[0], "category": "real_primitive",
                                 "classification": {"primary": primary, "tags": [], "detail": f"{primary} detail"},
                                 "calls": 3, "duration": 12.5, "final": "done"}) + "\n")
    if card:
        (path / "scorecard.json").write_text(json.dumps({"meta": {"model": "Ollama (local) · qwen3.5:9b"},
                                                         "composite": 61.2}), encoding="utf-8")
    return path


def test_runs_are_listed_newest_first_with_their_score(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "results_dir", lambda: tmp_path)
    _write_run(tmp_path, "20260915-100000-oracle-real", [("success", "a/real"), ("success", "b/real")])
    _write_run(tmp_path, "20260915-120000-primnox-real",
               [("success", "a/real"), ("planning", "b/real"), ("infra", "c/real")], card=False)

    runs = benchmark.list_runs()

    assert [r["id"] for r in runs] == ["20260915-120000-primnox-real", "20260915-100000-oracle-real"]
    newest, reference = runs
    assert newest["agent"] == "primnox" and newest["scope"] == "real"
    assert (newest["passed"], newest["scored"], newest["variants"]) == (1, 2, 3), "infra is not scored"
    assert newest["complete"] is False, "no scorecard means the run was stopped or is still going"
    assert reference["agent"] == "reference" and reference["composite"] == 61.2


def test_a_run_id_cannot_walk_out_of_the_results_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark, "results_dir", lambda: tmp_path / "benchmark")
    (tmp_path / "benchmark").mkdir()
    (tmp_path / "secret").mkdir()
    for bad in ("..", "../secret", "..\\secret", "a/b"):
        with pytest.raises(KeyError):
            benchmark.get_run(bad)


# ── the guard ────────────────────────────────────────────────────────────────
@pytest.fixture
def guarded(monkeypatch):
    calls = []
    spec = ToolSpec(name="bench_probe_click", description="test tool", parameters={}, danger=LOW,
                    handler=lambda args, ctx: calls.append(args) or {"status": "success", "summary": "clicked"})
    registry.register(spec)
    monkeypatch.setattr(benchmark, "_guard_function", lambda name: object())
    monkeypatch.setattr("cua_bench.realapps.check_guard",
                        lambda guard, name, args, conversation_id: "Discord is read-only in this benchmark")
    yield calls
    benchmark._guards.clear()
    registry._REGISTRY.pop("bench_probe_click", None)


def test_the_guard_covers_only_the_benchmark_conversation(guarded):
    bench = turns.create_conversation("CUA bench · probe")["id"]
    theirs = turns.create_conversation("their own chat")["id"]
    benchmark.set_guard(bench, "discord_read_only")

    blocked = runtime.execute("bench_probe_click", {}, ToolContext(conversation_id=bench, turn_id=None))
    assert blocked["status"] == "error" and blocked["summary"].startswith("blocked: ")
    assert guarded == [], "a guarded call never reaches the tool"

    allowed = runtime.execute("bench_probe_click", {}, ToolContext(conversation_id=theirs, turn_id=None))
    assert allowed["status"] == "success", "the person's own chats are not guarded"
    assert guarded == [{}]


def test_clearing_the_guard_lets_the_conversation_act_again(guarded):
    bench = turns.create_conversation("CUA bench · probe")["id"]
    benchmark.set_guard(bench, "discord_read_only")
    benchmark.set_guard(bench, None)
    result = runtime.execute("bench_probe_click", {}, ToolContext(conversation_id=bench, turn_id=None))
    assert result["status"] == "success"


def test_only_known_guards_can_be_installed():
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.set_guard("conv", "__import__")
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.set_guard("conv", "not_a_guard")
    with pytest.raises(benchmark.BenchmarkError):
        benchmark.set_guard("", "discord_read_only")


def test_a_guard_that_cannot_be_evaluated_refuses(monkeypatch):
    benchmark._guards["conv_bench"] = "discord_read_only"
    try:
        def broken(*_):
            raise RuntimeError("boom")
        monkeypatch.setattr(benchmark, "refusal_for", broken)
        refusal = runtime._benchmark_refusal("click_element", {}, ToolContext(conversation_id="conv_bench"))
        assert refusal and "could not be checked" in refusal
    finally:
        benchmark._guards.clear()
