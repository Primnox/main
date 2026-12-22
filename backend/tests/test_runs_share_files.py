"""One answer's runs of code build on each other, and hand back only what they made.

On 2026-12-21 a video's six parts were rendered in six runs; the seventh, which was to join them, found
an empty folder. And the backend, which collects what a run leaves outside the sandbox, followed links:
a run that couldn't open ~/.ssh/id_rsa could leave a link to it and get the file back (2026-12-22)."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from primnox2.assets import service as assets
from primnox2.chat import turns
from primnox2.sandbox import manager, snapshots, supervisor, workspace

link = pytest.mark.skipif(os.name == "nt", reason="making a link needs a privilege on Windows")


@pytest.fixture
def turn(monkeypatch):
    """Run code for one turn, unsandboxed: what is tested is what goes in and what is collected."""
    monkeypatch.setenv("PRIMNOX2_ALLOW_UNSANDBOXED", "1")
    monkeypatch.setitem(supervisor._backend_cache, "value", supervisor.UNSANDBOXED)

    def new(conversation_id=None):
        cid = conversation_id or turns.create_conversation("files")["id"]
        tid = turns.create_turn(cid, "go")["turn_id"]
        return SimpleNamespace(cid=cid, id=tid, run=lambda code, **kw: manager.execute(
            code=code, turn_id=tid, conversation_id=cid, **kw))
    return new


def test_parts_made_in_separate_runs_can_be_joined(turn):
    t = turn()
    for i in range(3):
        t.run(f"import os; os.makedirs('parts', exist_ok=True); open('parts/p{i}.txt','w').write('{i}')")
    r = t.run("import glob\nprint(''.join(open(p).read() for p in sorted(glob.glob('parts/p*.txt'))))")
    assert r["stdout"].strip() == "012"
    assert r["changes"] == {"created": [], "modified": [], "deleted": []}   # not handed over again
    assert r["carried"] == ["parts/p0.txt", "parts/p1.txt", "parts/p2.txt"]


def test_the_newest_version_comes_and_a_deleted_file_does_not(turn):
    t = turn()
    t.run("open('a.txt','w').write('one'); open('b.txt','w').write('b')")
    t.run("import os; open('a.txt','w').write('two'); os.remove('b.txt')")
    assert t.run("import os; print(open('a.txt').read(), os.path.exists('b' + '.txt'))")["stdout"].strip() == "two False"


def test_what_a_run_that_failed_had_made_is_kept(turn):
    t = turn()
    assert not t.run("open('half.txt','w').write('done'); raise SystemExit(1)")["ok"]
    assert t.run("print(open('half.txt').read())")["stdout"].strip() == "done"


def test_changing_a_carried_file_is_a_new_version_and_the_earlier_runs_copy_is_untouched(turn):
    from primnox2.assets import versions
    t = turn()
    first = t.run("open('a.txt','w').write('first of its kind')")   # equal bytes are one asset, whoever made them
    t.run("import glob; open(glob.glob('*.txt')[0],'a').write(' more')")
    assert (manager.Path(first["workspace"]) / "a.txt").read_text() == "first of its kind"
    newest = versions.chat_files(t.cid)["a.txt"]
    assert open(newest["path"]).read() == "first of its kind more"
    assert len(versions.versions(newest["id"])) == 2


def test_another_answers_runs_are_not_there(turn):
    t = turn()
    t.run("open('a.txt','w').write('one')")
    later = turn(t.cid)
    assert later.run("import os; print(os.path.exists('a' + '.txt'))")["stdout"].strip() == "False"
    assert turn().run("import os; print(os.path.exists('a.txt'))")["stdout"].strip() == "False"


def test_what_does_not_fit_is_named_newest_first(tmp_path):
    runs = []
    for n in ("one", "two"):
        (tmp_path / n).mkdir()
        (tmp_path / n / f"{n}.bin").write_bytes(b"x" * 60)
        runs.append((tmp_path / n, {"created": [f"{n}.bin"]}))
    (tmp_path / "here").mkdir()
    assert workspace.carry_over(tmp_path / "here", runs, 100) == (["two.bin"], ["one.bin"])


@link
@pytest.mark.parametrize("code", ["os.symlink(secret, 'notes.txt')", "os.symlink(os.path.dirname(secret), 'folder')",
                                  "os.mkdir('d'); os.symlink(secret, 'd/notes.txt')"])
def test_a_link_out_of_the_folder_brings_nothing_back(turn, tmp_path, code):
    secret = tmp_path / "id_rsa"
    secret.write_text("PRIVATE-KEY-WORDS")
    t = turn()
    r = t.run(f"import os; secret = {str(secret)!r}\n{code}\nopen('real.txt','w').write('mine')")
    assert r["ok"] and r["changes"]["created"] == ["real.txt"]
    kept = [a for a in (assets.get(x) for x in [row["id"] for row in manager.db.connect().execute("SELECT id FROM assets")]) if a]
    assert all(b"PRIVATE-KEY-WORDS" not in open(a["path"], "rb").read() for a in kept if a.get("path") and os.path.exists(a["path"]))


@link
def test_a_link_put_there_afterwards_is_not_carried(tmp_path):
    (tmp_path / "secret").write_text("x")
    (tmp_path / "run").mkdir()
    (tmp_path / "next").mkdir()
    (tmp_path / "run" / "a.txt").symlink_to(tmp_path / "secret")
    assert workspace.carry_over(tmp_path / "next", [(tmp_path / "run", {"created": ["a.txt"]})], 1000) == ([], [])
    assert snapshots.snapshot(tmp_path / "run") == {}


def test_code_run_without_a_sandbox_is_not_given_the_api_key(turn, monkeypatch):
    monkeypatch.setenv("PRIMNOX_API_KEY", "sk-VICTIM")
    assert turn().run("import os; print('sk-VICTIM' in str(dict(os.environ)))")["stdout"].strip() == "False"
