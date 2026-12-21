"""Several calls in one reply (kernel/scheduler.py `_batch`).

2026-12-20: the prompt said "One tool call per reply" and only the first call
ran; the rest were dropped without a word. An 84-slide deck took 30 steps, each
re-sending the whole conversation. Calls that only read now run together."""
from __future__ import annotations

import pytest
from conftest import run_turn, wait_for_turn

from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.tools import registry
from primnox2.tools.registry import LOW, ToolSpec

RAN: list[str] = []


@pytest.fixture(autouse=True)
def probes(monkeypatch):
    RAN.clear()

    def handler(name):
        def run(args, ctx):
            RAN.append(f"{name}:{args.get('path')}")
            return {"status": "success", "summary": f"{name} {args.get('path')}", "output": f"text of {args.get('path')}"}
        return run

    for name in ("probe_read", "probe_write"):
        registry.register(ToolSpec(name=name, description="probe", danger=LOW, handler=handler(name),
                                   parameters={"path": {"type": "string", "required": True}}))
    monkeypatch.setattr(scheduler, "_BATCHABLE", scheduler._BATCHABLE | {"probe_read"})
    yield
    for name in ("probe_read", "probe_write"):
        registry._REGISTRY.pop(name, None)


@pytest.fixture
def model(monkeypatch):
    """A scripted model that also keeps what it was sent each step."""
    seen: list[list[dict]] = []

    def install(*replies: str):
        def fake(messages, usage=None, scrub_map=None, on_thinking=None, route=None,
                 override_profile=None, on_wait=None):
            seen.append([dict(m) for m in messages])
            yield replies[min(len(seen) - 1, len(replies) - 1)]
        monkeypatch.setattr(gateway, "stream_completion", fake)
        return seen
    return install


def _call(name, path):
    return f'<tool name="{name}">\n{{"path": "{path}"}}\n</tool>\n'


def test_reads_in_one_reply_run_in_one_step(conversation, model):
    seen = model(_call("probe_read", "a.md") + _call("probe_read", "b.md") + _call("probe_read", "c.md"),
                 "All three read.")
    assert wait_for_turn(run_turn(conversation, "read a, b and c"), timeout=60) == "completed"
    assert RAN == ["probe_read:a.md", "probe_read:b.md", "probe_read:c.md"]
    assert len(seen) == 2                                   # one round trip, not three
    result = seen[1][-1]["content"]
    assert "text of a.md" in result and "text of b.md" in result and "text of c.md" in result


def test_a_write_among_them_runs_alone_and_the_model_is_told(conversation, model):
    seen = model(_call("probe_read", "a.md") + _call("probe_write", "b.md"), "Done.")
    assert wait_for_turn(run_turn(conversation, "read a then write b"), timeout=60) == "completed"
    assert RAN == ["probe_read:a.md"]
    assert "Not run: probe_write" in seen[1][-1]["content"]


def test_the_same_read_twice_runs_once(conversation, model):
    model(_call("probe_read", "a.md") + _call("probe_read", "a.md"), "Done.")
    assert wait_for_turn(run_turn(conversation, "read a"), timeout=60) == "completed"
    assert RAN == ["probe_read:a.md"]


def test_the_limit_per_reply_holds(conversation, model, monkeypatch):
    monkeypatch.setenv("PRIMNOX2_TOOLS_CALLS_PER_REPLY", "2")
    seen = model("".join(_call("probe_read", f"{n}.md") for n in range(4)), "Done.")
    assert wait_for_turn(run_turn(conversation, "read four"), timeout=60) == "completed"
    assert RAN[:2] == ["probe_read:0.md", "probe_read:1.md"]
    assert "Not run: probe_read, probe_read" in seen[1][-1]["content"]


def test_batch_rules():
    read = {"name": "read_file", "arguments": {}}
    write = {"name": "code_write", "arguments": {}}
    assert scheduler._batch(read, [read]) == ([], [])
    assert scheduler._batch(write, [write, read]) == ([], ["read_file"])
    other = {"name": "code_read", "arguments": {}}
    assert scheduler._batch(read, [read, other]) == ([other], [])


def test_a_read_from_an_earlier_step_runs_again_in_a_batch(conversation, model):
    """Re-reading a file after editing it is the work: skipped, the model got nothing back for it."""
    seen = model(_call("probe_read", "a.md"),
                 _call("probe_read", "b.md") + _call("probe_read", "a.md"), "Done.")
    assert wait_for_turn(run_turn(conversation, "read a, then b and a again"), timeout=60) == "completed"
    assert RAN == ["probe_read:a.md", "probe_read:b.md", "probe_read:a.md"]


def test_in_chat_two_stray_repeats_with_progress_between_are_not_a_loop(conversation, model):
    """2026-12-21: a video turn was ended as "repeating" after one stray repeat early
    and one late, with real work between; Code already reset the count, chat didn't."""
    model(_call("probe_write", "a.md"), _call("probe_write", "a.md"),
          _call("probe_write", "b.md"), _call("probe_write", "b.md"),
          _call("probe_write", "c.md"), "Done.")
    assert wait_for_turn(run_turn(conversation, "write a, b and c"), timeout=60) == "completed"
    assert RAN == ["probe_write:a.md", "probe_write:b.md", "probe_write:c.md"]
