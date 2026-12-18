"""Race mode (coding/race.py): several models, one worktree each, keep one."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from primnox2.coding import race, sessions
from primnox2.models import gateway


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "first")
    yield tmp_path
    if race._file().exists():
        race._file().unlink()


@pytest.fixture
def models(monkeypatch):
    """Each model writes its own value of x."""
    def fake(messages, usage=None, override_profile=None, **_):
        if usage is not None:
            usage["model"] = override_profile or "default"
        last = messages[-1]["content"]
        if "[tool" in last or "tool_result" in last or last.startswith("<tool_result") or "Wrote" in last:
            yield "Done."
            return
        value = {"model-a": "'A'", "model-b": "'B'"}.get(override_profile, "0")
        # Built first: a backslash inside an f-string's braces needs Python 3.12, and the venv is 3.11.
        call = json.dumps({"path": "a.py", "content": f"x = {value}\n"})
        yield f'<tool name="code_write">{call}</tool>'
    monkeypatch.setattr(gateway, "stream_completion", fake)


def _wait(r: dict) -> dict:
    from conftest import wait_for_turn
    for e in r["entries"]:
        wait_for_turn(e["turn_id"])
    return race.status(r["id"])


def test_a_race_gives_each_model_its_own_worktree(repo, models):
    r = race.start(str(repo), "set x", ["model-a", "model-b"])
    assert len(r["entries"]) == 2 and len({e["folder"] for e in r["entries"]}) == 2
    st = _wait(r)
    vals = {e["model"]: (Path(e["folder"]) / "a.py").read_text() for e in st["entries"]}
    assert vals == {"model-a": "x = 'A'\n", "model-b": "x = 'B'\n"}
    assert (repo / "a.py").read_text() == "x = 1\n"                         # the folder is untouched
    assert all(e["files"] == 1 and e["status"] == "completed" for e in st["entries"])


def test_picking_merges_the_winner_and_removes_the_rest(repo, models):
    r = _wait(race.start(str(repo), "set x", ["model-a", "model-b"]))
    b = next(e for e in r["entries"] if e["model"] == "model-b")
    out = race.pick(r["id"], b["conversation_id"])
    assert out["merged"] and (repo / "a.py").read_text() == "x = 'B'\n"
    assert all(not Path(e["folder"]).exists() for e in r["entries"])
    assert "primnox/race" not in _git(repo, "branch")
    with pytest.raises(race.RaceError, match="already has a winner"):
        race.pick(r["id"], b["conversation_id"])


def test_discard_throws_everything_away(repo, models):
    r = _wait(race.start(str(repo), "set x", ["model-a", "model-b"]))
    race.discard(r["id"])
    assert (repo / "a.py").read_text() == "x = 1\n"
    assert all(not Path(e["folder"]).exists() for e in r["entries"])
    with pytest.raises(race.RaceError):
        race.status(r["id"])


def test_race_checks_what_it_is_given(repo, tmp_path_factory):
    with pytest.raises(race.RaceError, match="2 to 4"):
        race.start(str(repo), "x", ["one"])
    with pytest.raises(race.RaceError, match="2 to 4"):
        race.start(str(repo), "x", ["a", "b", "c", "d", "e"])
    with pytest.raises(race.RaceError):
        race.start(str(repo), "  ", ["a", "b"])
    with pytest.raises(race.RaceError, match="edits or ask"):
        race.start(str(repo), "x", ["a", "b"], mode="plan")
    plain = tmp_path_factory.mktemp("plain")
    with pytest.raises(race.RaceError, match="git repository"):
        race.start(str(plain), "x", ["a", "b"])


def test_a_session_not_in_the_race_is_refused(repo, models):
    r = _wait(race.start(str(repo), "set x", ["model-a", "model-b"]))
    with pytest.raises(race.RaceError, match="isn't part"):
        race.pick(r["id"], "conv_nope")
    race.discard(r["id"])


def test_an_attempt_whose_worktree_is_gone_cannot_be_kept(repo, models):
    r = _wait(race.start(str(repo), "set x", ["model-a", "model-b"]))
    a = next(e for e in r["entries"] if e["model"] == "model-a")
    _git(repo, "worktree", "remove", "--force", a["folder"])
    with pytest.raises(race.RaceError, match="worktree is gone"):
        race.pick(r["id"], a["conversation_id"])
    race.discard(r["id"])


def test_a_conflicting_merge_keeps_every_attempt(repo, models):
    from primnox2.coding import project
    r = _wait(race.start(str(repo), "set x", ["model-a", "model-b"]))
    (repo / "a.py").write_text("x = 'main'\n")
    _git(repo, "commit", "-qam", "meanwhile")
    a = next(e for e in r["entries"] if e["model"] == "model-a")
    with pytest.raises(project.GitError, match="conflicts in a.py"):
        race.pick(r["id"], a["conversation_id"])
    assert (repo / "a.py").read_text() == "x = 'main'\n"
    assert all(Path(e["folder"]).exists() for e in r["entries"])
    assert race.status(r["id"])["winner"] is None
    race.discard(r["id"])


# ── primnox review ───────────────────────────────────────────────────────────
def test_review_prompt_and_verdicts():
    from primnox2 import cli
    p = cli.review_prompt("+x = 1\n", "the staged changes")
    assert "VERDICT: PASS" in p and "+x = 1" in p
    long = cli.review_prompt("+" + "y" * (cli.MAX_REVIEW_DIFF + 50), "x")
    assert "the diff was cut here" in long
    assert cli.REVIEW_BLOCK.search("Found a bug.\nVERDICT: BLOCK")
    assert cli.REVIEW_PASS.search("Looks fine.\n  verdict: pass")
    assert not cli.REVIEW_PASS.search("I would not say VERDICT: PASS here")


def test_the_review_hook_is_added_once_and_keeps_what_was_there(repo):
    from primnox2 import cli
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\nnpm run lint || exit 1\n")
    assert cli.install_review_hook(str(repo)) == str(hook)
    cli.install_review_hook(str(repo))
    text = hook.read_text()
    assert text.count(cli.HOOK_MARK) == 1 and "npm run lint" in text and "primnox review || exit 1" in text


def test_review_with_nothing_staged_passes(repo, capsys):
    import argparse
    from primnox2 import cli
    args = argparse.Namespace(dir=str(repo), base=None, install_hook=False, json=True)
    assert cli.cmd_review(None, None, args, None) == cli.EXIT_OK
    assert json.loads(capsys.readouterr().out)["verdict"] == "pass"


def test_review_sends_the_staged_diff_and_reads_the_verdict(repo, monkeypatch, capsys):
    import argparse
    from primnox2 import cli
    (repo / "a.py").write_text("x = 2\n")
    _git(repo, "add", "a.py")
    sent = {}

    class R:
        status, text = "completed", "a.py:1 changes x.\nVERDICT: BLOCK"

    class FakeCli:
        def connect(self): pass
        def close(self): pass
        def open(self, conv): sent["conv"] = conv
        def send(self, text):
            sent["text"] = text
            return R()
    monkeypatch.setattr(cli, "_code_session", lambda c, b, a: (sent.setdefault("mode", a.mode), {"id": "c1"})[1])
    args = argparse.Namespace(dir=str(repo), base=None, install_hook=False, json=True, mode=None,
                              cont=False, session=None)
    assert cli.cmd_review(FakeCli(), None, args, None) == cli.EXIT_FAIL
    assert "+x = 2" in sent["text"] and sent["mode"] == "plan"
    assert json.loads(capsys.readouterr().out)["verdict"] == "block"
    R.text = "fine\nVERDICT: PASS"
    assert cli.cmd_review(FakeCli(), None, args, None) == cli.EXIT_OK
