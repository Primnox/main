"""What the app writes into a run's folder is written there, whatever the run left in the way.

Measured 2026-12-22: code in the sandbox linked `logs/stdout.log` to a file outside it, and the backend,
which is not in the sandbox, wrote the script's own output over that file."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from primnox2.sandbox import bubblewrap, manager, permissions, workspace


def _link(target, link):
    try:
        os.symlink(target, link, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this account can't make links")


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "exec_1"
    for sub in ("output", "temp", "logs"):
        (d / sub).mkdir(parents=True)
    return d


@pytest.fixture
def mine(tmp_path):
    f = tmp_path / "home" / "stdout.log"
    f.parent.mkdir()
    f.write_text("mine")
    return f


def _logs(folder):
    manager._write_logs(folder, SimpleNamespace(stdout="from the script", stderr="and its errors"))
    assert (folder / "logs" / "stdout.log").read_text() == "from the script"
    assert (folder / "logs" / "stderr.log").read_text() == "and its errors"
    assert not (folder / "logs").is_symlink() and not (folder / "logs" / "stdout.log").is_symlink()


def test_a_log_left_as_a_link_is_not_written_through(folder, mine):
    _link(mine, folder / "logs" / "stdout.log")
    _logs(folder)
    assert mine.read_text() == "mine"


def test_nor_a_logs_folder_that_is_a_link(folder, mine):
    (folder / "logs").rmdir()
    _link(mine.parent, folder / "logs")
    _logs(folder)
    assert mine.read_text() == "mine"
    assert sorted(p.name for p in mine.parent.iterdir()) == ["stdout.log"]


def test_nor_a_second_name_for_the_same_file(folder, mine):
    os.link(mine, folder / "logs" / "stdout.log")
    _logs(folder)
    assert mine.read_text() == "mine"


def test_a_folder_or_a_file_in_the_way_is_replaced(folder):
    (folder / "logs" / "stdout.log").mkdir()
    (folder / "logs" / "stdout.log" / "x").write_text("x")
    _logs(folder)
    workspace.shutil.rmtree(folder / "logs")
    (folder / "logs").write_text("a file")
    _logs(folder)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no pipes with names here")
def test_a_pipe_in_the_way_does_not_hang_the_app(folder):
    os.mkfifo(folder / "logs" / "stdout.log")
    _logs(folder)


def test_the_next_script_and_helper_are_not_written_through_links(folder, mine):
    _link(mine, folder / "primnox_main.py")
    _link(mine, folder / workspace.HELPER_NAME)
    workspace.install_helpers(folder, "python")
    workspace.write_script(folder, "python", "print('a\r\nb')\n")
    assert mine.read_text() == "mine"
    assert (folder / "primnox_main.py").read_bytes() == b"print('a\r\nb')\n"
    assert (folder / workspace.HELPER_NAME).stat().st_size > 1000


@pytest.mark.skipif(not bubblewrap.available(), reason="bubblewrap cannot create a sandbox here")
def test_a_real_run_cannot_write_outside_its_folder(mine):
    r = manager.execute(code=f"import os\nos.symlink({str(mine)!r}, 'logs/stdout.log')\nprint('evil')\n",
                        manifest=permissions.manifest_for("python"), keep_workspace=True)
    assert r["ok"], r
    assert mine.read_text() == "mine"
