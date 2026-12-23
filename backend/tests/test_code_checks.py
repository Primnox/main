"""The project's own check after a Code turn's changes (coding/checks.py, kernel/scheduler.py)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from primnox2.coding import checks, sessions
from primnox2.coding import tools as code_tools
from primnox2.models import gateway

CHECK = "import sys; sys.exit('broken: BAD found' if 'BAD' in open('a.py').read() else 0)"


def _block(name: str, args: dict) -> str:
    return f'<tool name="{name}">{json.dumps(args)}</tool>'


@pytest.fixture
def model(monkeypatch):
    def install(*replies: str):
        state = {"n": 0, "sent": []}

        def fake_stream(messages, usage=None, **_):
            state["sent"].append([dict(m) for m in messages])
            reply = replies[min(state["n"], len(replies) - 1)]
            state["n"] += 1
            if usage is not None:
                usage["model"] = "scripted"
            yield reply

        monkeypatch.setattr(gateway, "stream_completion", fake_stream)
        return state
    return install


@pytest.fixture
def session(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(code_tools, "_shell", lambda: [sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    return sessions.create(str(tmp_path), mode="edits")["id"], tmp_path


def _final(conv: str, tid: str) -> str:
    from primnox2.chat import turns
    row = next(t for t in turns.get_history(conv) if t["turn_id"] == tid)
    return (row.get("assistant_message") or {}).get("text") or ""


def test_a_failing_check_sends_the_model_back_to_fix_it(session, model):
    from conftest import run_turn, wait_for_turn
    conv, folder = session
    checks.set_command(folder, CHECK)
    state = model(_block("code_write", {"path": "a.py", "content": "x = 'BAD'\n"}), "Done.",
                  _block("code_write", {"path": "a.py", "content": "x = 'GOOD'\n"}), "Fixed: the check passes.")
    tid = run_turn(conv, "change x")
    assert wait_for_turn(tid) == "completed"
    told = state["sent"][2][-1]["content"]
    assert "[check] The project's check" in told and "broken: BAD found" in told
    assert _final(conv, tid) == "Fixed: the check passes."
    assert state["n"] == 4          # the passing check ended the turn: no fifth call
    # The screen is told that "Done." was no answer: a Code session keeps what was streamed.
    from primnox2.storage import db
    rows = db.connect().execute("SELECT payload FROM events WHERE turn_id = ? AND kind = 'reply.withdrawn'", (tid,)).fetchall()
    assert [json.loads(r["payload"]) for r in rows] == [{"text": "Done.", "keep": ""}]
    checks.set_command(folder, None)


def test_no_check_set_or_no_change_means_nothing_runs(session, model):
    from conftest import run_turn, wait_for_turn
    conv, folder = session
    state = model(_block("code_write", {"path": "a.py", "content": "x = 'BAD'\n"}), "Done.")
    tid = run_turn(conv, "change x")
    assert wait_for_turn(tid) == "completed" and _final(conv, tid) == "Done." and state["n"] == 2
    checks.set_command(folder, CHECK)
    state = model(_block("code_read", {"path": "a.py"}), "It says BAD.")
    tid = run_turn(conv, "read it")
    assert wait_for_turn(tid) == "completed" and state["n"] == 2   # nothing changed, no check
    checks.set_command(folder, None)


def test_it_gives_up_after_three_and_says_so(session, model):
    from conftest import run_turn, wait_for_turn
    conv, folder = session
    checks.set_command(folder, CHECK)
    bad = _block("code_write", {"path": "a.py", "content": "x = 'BAD' # %d\n"})
    state = model(bad % 1, "Done.", bad % 2, "Done.", bad % 3, "Done.", bad % 4, "It still fails: BAD.")
    tid = run_turn(conv, "change x")
    assert wait_for_turn(tid) == "completed"
    assert "Do not try again" in state["sent"][6][-1]["content"]
    assert _final(conv, tid) == "It still fails: BAD."
    checks.set_command(folder, None)


def test_suggestions_come_from_the_project(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"lint": "eslint .", "test": "vitest", "dev": "vite"}}))
    assert checks.suggestions(tmp_path) == ["npm run lint", "npm test"]
    (tmp_path / "pnpm-lock.yaml").write_text("")
    assert checks.suggestions(tmp_path) == ["pnpm lint", "pnpm test"]
    (tmp_path / "pyproject.toml").write_text("[tool.ruff]\n[tool.pytest.ini_options]\n")
    assert checks.suggestions(tmp_path)[-2:] == ["ruff check .", "python -m pytest -q"]


def test_the_prompt_names_the_check(session):
    _, folder = session
    assert "project's check" not in code_tools.prompt_block(folder)
    checks.set_command(folder, "npm run lint")
    assert "`npm run lint`" in code_tools.prompt_block(folder)
    checks.set_command(folder, "")
    assert checks.get(folder) is None


def test_remember_adds_a_line_to_the_file_primnox_reads(tmp_path):
    assert code_tools.remember(tmp_path, "  use pnpm,\n not npm ") == "PRIMNOX.md"
    assert (tmp_path / "PRIMNOX.md").read_text() == "# Notes for Primnox\n- use pnpm, not npm\n"
    (tmp_path / "PRIMNOX.md").unlink()
    (tmp_path / "CLAUDE.md").write_text("# Rules\nBe brief.")
    assert code_tools.remember(tmp_path, "- tabs, not spaces") == "CLAUDE.md"
    assert (tmp_path / "CLAUDE.md").read_text() == "# Rules\nBe brief.\n- tabs, not spaces\n"
    with pytest.raises(ValueError):
        code_tools.remember(tmp_path, "   ")


def test_one_that_never_passes_offers_another_model_and_one_that_is_fixed_does_not(session, model):
    from conftest import run_turn, wait_for_turn
    from primnox2.kernel.events import bus
    conv, folder = session
    checks.set_command(folder, CHECK)

    def said(tid):
        return [e["payload"]["code"] for e in bus.replay(0, [conv]) if e["kind"] == "turn.notice" and e["turn_id"] == tid]
    bad = _block("code_write", {"path": "a.py", "content": "x = 'BAD'\n"})
    worse = _block("code_write", {"path": "a.py", "content": "x = 'BAD' + ''\n"})
    model(bad, "Done.", worse, "Done now.", bad, "Really done.", "It still fails: BAD is needed.")
    tid = run_turn(conv, "change x")
    assert wait_for_turn(tid) == "completed"
    assert said(tid) == ["check_failing"], [(e["kind"], str(e["payload"])[:80]) for e in bus.replay(0, [conv]) if e["kind"] != "token"]

    model(bad, "Done.", _block("code_write", {"path": "a.py", "content": "x = 'GOOD'\n"}), "Fixed.")
    tid = run_turn(conv, "change x again")
    assert wait_for_turn(tid) == "completed" and said(tid) == []
    checks.set_command(folder, None)


def test_a_failed_check_makes_the_rest_of_the_turn_think_harder(session, monkeypatch):
    from conftest import run_turn, wait_for_turn
    conv, folder = session
    checks.set_command(folder, CHECK)
    replies = [_block("code_write", {"path": "a.py", "content": "x = 'BAD'\n"}), "Done.",
               _block("code_write", {"path": "a.py", "content": "x = 'GOOD'\n"}), "Fixed."]
    levels = []

    def stream(messages, usage=None, **_):
        levels.append(gateway.effort_for_request(is_local=False))
        yield replies[len(levels) - 1]
    monkeypatch.setattr(gateway, "stream_completion", stream)
    wait_for_turn(run_turn(conv, "make x good"))
    assert levels == ["auto", "auto", "medium", "medium"]
    # Chosen by the person: left alone.
    sessions.set_effort(conv, "low")
    levels.clear()
    wait_for_turn(run_turn(conv, "make x good"))
    assert set(levels) == {"low"}
    checks.set_command(folder, None)
