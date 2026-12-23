"""Several calls in one reply (kernel/scheduler.py `_batch`).

2026-12-20: the prompt said "One tool call per reply" and only the first call
ran; the rest were dropped without a word. An 84-slide deck took 30 steps, each
re-sending the whole conversation. Calls that only read now run together."""
from __future__ import annotations

import threading
import time

import pytest
from conftest import run_turn, wait_for_turn

from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.storage import db
from primnox2.tools import ahead, registry, runtime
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


class Web:
    """fetch_url as a page that takes `slow` seconds, and what ran when."""
    def __init__(self, slow: float):
        self.slow, self.now, self.most, self.asked = slow, 0, 0, []
        self.lock = threading.Lock()

    def __call__(self, args, ctx):
        with self.lock:
            self.asked.append(args["url"])
            self.now += 1
            self.most = max(self.most, self.now)
        time.sleep(self.slow)
        with self.lock:
            self.now -= 1
        if "broken" in args["url"]:
            raise ValueError("no such page")
        return {"status": "success", "summary": args["url"], "output": f"page {args['url']}"}


@pytest.fixture
def web(monkeypatch):
    page = Web(0.5)
    monkeypatch.setattr(registry.get("fetch_url"), "handler", page)
    return page


def _page(url):
    return f'<tool name="fetch_url">\n{{"url": "{url}"}}\n</tool>\n'


def test_pages_asked_for_together_are_read_together(conversation, model, web):
    """Five pages took five waits, one after another."""
    seen = model("".join(_page(f"https://e.x/{n}") for n in range(5)), "Read.")
    turn = run_turn(conversation, "read five pages")
    assert wait_for_turn(turn, timeout=60) == "completed"
    # The first on the turn's own thread, and four beside it.
    assert web.most == 5 and sorted(web.asked) == [f"https://e.x/{n}" for n in range(5)]
    # What the model gets, and what the screen shows, keep the order they were asked in.
    text = seen[1][-1]["content"]
    at = [text.index(f"page https://e.x/{n}") for n in range(5)]
    assert at == sorted(at)
    rows = db.connect().execute(
        "SELECT kind, payload FROM events WHERE turn_id=? AND kind IN ('tool.call','tool.result') ORDER BY sequence",
        (turn,)).fetchall()
    assert [r[0] for r in rows] == ["tool.call", "tool.result"] * 5


def test_a_page_that_fails_costs_only_itself(conversation, model, web):
    seen = model(_page("https://e.x/1") + _page("https://e.x/broken") + _page("https://e.x/2"), "Read.")
    assert wait_for_turn(run_turn(conversation, "read three pages"), timeout=60) == "completed"
    text = seen[1][-1]["content"]
    assert "page https://e.x/1" in text and "no such page" in text and "page https://e.x/2" in text


def test_the_same_page_twice_is_read_once(conversation, model, web):
    model(_page("https://e.x/1") * 3 + _page("https://e.x/2") * 2, "Read.")
    assert wait_for_turn(run_turn(conversation, "read"), timeout=60) == "completed"
    assert sorted(web.asked) == ["https://e.x/1", "https://e.x/2"]


def test_only_what_needs_no_question_sets_off_early(monkeypatch, web):
    ctx = registry.ToolContext()
    call = {"name": "fetch_url", "arguments": {"url": "https://e.x/1"}}
    assert ahead.start([{"name": "read_file", "arguments": {"path": "a"}}, {"name": "fetch_url", "arguments": {}},
                        {"name": "fetch_url", "arguments": "x"}], ctx) is None
    monkeypatch.setattr(registry.get("fetch_url"), "danger", registry.MEDIUM)
    assert ahead.start([call], ctx) is None
    monkeypatch.setattr(registry.get("fetch_url"), "danger", LOW)
    monkeypatch.setattr(runtime, "_benchmark_refusal", lambda *a: "not here")
    assert ahead.start([call], ctx) is None
    assert web.asked == []


def test_stopped_while_waiting_nothing_more_is_read(web):
    stop = threading.Event()
    ctx = registry.ToolContext(should_cancel=stop.is_set)
    on = ahead.start([{"name": "fetch_url", "arguments": {"url": f"https://e.x/{n}"}} for n in range(7)], ctx)
    time.sleep(0.1)
    stop.set()
    waiting = [on.take("fetch_url", {"url": f"https://e.x/{n}"}) for n in range(7)]
    assert [f.result()["status"] for f in waiting] == ["success"] * 4 + ["error"] * 3
    assert len(web.asked) == 4
    on.close()


def test_searches_go_out_two_at_a_time(monkeypatch):
    """Engines answer a burst with "No results"."""
    search = Web(0.1)
    monkeypatch.setattr(registry.get("web_search"), "handler", lambda a, c: search({"url": a["query"]}, c))
    on = ahead.start([{"name": "web_search", "arguments": {"query": f"q{n}"}} for n in range(6)], registry.ToolContext())
    assert [on.take("web_search", {"query": f"q{n}"}).result()["summary"] for n in range(6)] == [f"q{n}" for n in range(6)]
    assert search.most == 2
    on.close()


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


def test_edits_go_together_only_where_they_need_no_asking():
    edit = lambda n: {"name": "code_edit", "arguments": {"path": n}}     # noqa: E731
    run = {"name": "code_run", "arguments": {}}
    read = {"name": "code_read", "arguments": {}}
    first = edit("a")
    assert scheduler._batch(first, [first, edit("b"), run]) == ([], ["code_edit", "code_run"])
    assert [c["name"] for c in scheduler._batch(first, [first, edit("b"), read, run], edits=True)[0]] == ["code_edit", "code_read", "code_run"]
    # A command with something after it, or by itself first, may be what the rest depends on.
    assert scheduler._batch(first, [first, run, edit("b")], edits=True) == ([], ["code_run", "code_edit"])
    assert scheduler._batch(run, [run, first], edits=True) == ([], ["code_edit"])


@pytest.fixture
def session(tmp_path, monkeypatch):
    import sys as _sys

    from primnox2.coding import sessions
    from primnox2.coding import tools as code_tools
    monkeypatch.setattr(code_tools, "_shell", lambda: [_sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)
    for n in "abc":
        (tmp_path / f"{n}.py").write_text(f"{n} = 'old'\n")
    return sessions.create(str(tmp_path), mode="auto")["id"], tmp_path


def _edit(path, old, new):
    import json
    return f'<tool name="code_edit">{json.dumps({"path": path, "old_text": old, "new_text": new})}</tool>\n'


def test_three_edits_and_the_command_that_checks_them_are_one_step(session, model):
    conv, folder = session
    seen = model("".join(_edit(f"{n}.py", "old", "new") for n in "abc")
                 + '<tool name="code_run">{"command": "print(open(\'c.py\').read())"}</tool>', "All renamed.")
    assert wait_for_turn(run_turn(conv, "rename old to new"), timeout=60) == "completed"
    assert [(folder / f"{n}.py").read_text() for n in "abc"] == [f"{n} = 'new'\n" for n in "abc"]
    assert len(seen) == 2 and "c = 'new'" in seen[1][-1]["content"]


def test_nothing_goes_on_from_an_edit_that_failed(session, model):
    conv, folder = session
    seen = model(_edit("a.py", "old", "new") + _edit("b.py", "not there", "x") + _edit("c.py", "old", "new"), "Stopped.")
    assert wait_for_turn(run_turn(conv, "edit"), timeout=60) == "completed"
    assert (folder / "a.py").read_text() == "a = 'new'\n" and (folder / "c.py").read_text() == "c = 'old'\n"
    assert "Not run: code_edit. The edit before them failed" in seen[1][-1]["content"]

    (folder / "a.py").write_text("a = 'old'\n")
    seen.clear()
    model(_edit("a.py", "not there", "x") + _edit("c.py", "old", "new"), "Stopped.")
    assert wait_for_turn(run_turn(conv, "edit again"), timeout=60) == "completed"
    assert (folder / "c.py").read_text() == "c = 'old'\n"


def test_in_ask_mode_they_are_still_one_at_a_time(session, model):
    from primnox2.coding import sessions
    conv, _folder = session
    sessions.set_mode(conv, "ask")
    assert not scheduler._edits_go_together(conv)
    sessions.set_mode(conv, "edits")
    assert scheduler._edits_go_together(conv)


def test_the_map_arrives_whole():
    assert scheduler._sent_whole("code_map")
