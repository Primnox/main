"""The Linux sandbox (bubblewrap) enforces what bubblewrap.py says it does.

Each test is a measurement through the real Sandbox Manager — the same path
run_python, run_node and run_shell take — not a check on the command line we
build. Skipped where bubblewrap cannot create a sandbox (Windows, macOS, a
Linux without bwrap or without user namespaces), because there the backend is
refused and these claims are not being made.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import pytest

from primnox2.sandbox import bubblewrap, manager, permissions, supervisor

pytestmark = pytest.mark.skipif(not bubblewrap.available(),
                                reason="bubblewrap cannot create a sandbox here")


def run(code: str, runtime: str = "python", **limits) -> dict:
    return manager.execute(code=code, runtime=runtime,
                           manifest=permissions.manifest_for(runtime, **limits), keep_workspace=True)


def test_it_is_the_backend_in_use():
    assert supervisor.available_backend(refresh=True) == supervisor.BUBBLEWRAP
    assert run("print('hello')")["backend"] == supervisor.BUBBLEWRAP


def test_there_is_no_network():
    r = run("import socket\n"
            "try:\n"
            "    socket.create_connection(('1.1.1.1', 80), timeout=3)\n"
            "    print('CONNECTED')\n"
            "except OSError:\n"
            "    print('no network')\n")
    assert r["stdout"].strip() == "no network", r


def test_the_users_files_and_the_backend_do_not_exist_inside(tmp_path):
    secret = tmp_path / "private.txt"
    secret.write_text("not for the sandbox")
    backend_source = Path(manager.__file__).resolve()
    r = run("import os\n"
            f"for p in [{str(secret)!r}, {str(backend_source)!r}, '/etc/shadow', '/root']:\n"
            "    print(p, os.path.exists(p))\n")
    assert r["ok"], r
    assert "True" not in r["stdout"], r["stdout"]


def test_another_executions_directory_is_not_there():
    first = run("open('mine.txt', 'w').write('first run')")
    assert first["ok"] and first["workspace"], first
    r = run(f"import os\nprint(os.path.exists({first['workspace']!r}))")
    assert r["stdout"].strip() == "False", r


def test_secrets_in_the_backends_environment_do_not_reach_the_script(monkeypatch):
    monkeypatch.setenv("PRIMNOX_API_KEY", "sk-must-not-leak")
    r = run("import os\nprint(os.environ.get('PRIMNOX_API_KEY'))\nprint(sorted(os.environ))")
    assert "sk-must-not-leak" not in r["stdout"], r["stdout"]


def test_home_is_unreachable_so_a_desktop_folder_fails_loudly():
    r = run("import os\nos.makedirs(os.path.expanduser('~/Desktop/PrimnoxTest'))\n")
    assert not r["ok"], r
    assert not Path(bubblewrap.NO_HOME).exists()


def test_the_root_and_tmp_are_read_only_but_the_directory_is_writable():
    r = run("import os\n"
            "for p in ('/newdir', '/usr/x', '/tmp/x'):\n"
            "    try:\n"
            "        os.makedirs(p); print('WROTE', p)\n"
            "    except OSError as e:\n"
            "        print('refused', p, e.errno)\n"
            "open('here', 'w').write('x'); print('cwd ok')\n")
    assert r["ok"] and "WROTE" not in r["stdout"] and "cwd ok" in r["stdout"], r


def test_what_it_writes_in_its_directory_is_captured():
    r = run("open('report.txt', 'w').write('done')\nprint('wrote it')")
    assert r["ok"], r
    assert any(f.endswith("report.txt") for f in r["changes"]["created"]), r["changes"]


def test_output_streams_and_every_shell_command_runs():
    r = run("echo one; echo two\necho three", runtime="shell")
    assert r["ok"], r
    assert r["stdout"].split() == ["one", "two", "three"], r["stdout"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_node_runs_and_prints_what_javascript_really_prints():
    r = run("console.log(2**53 + 1)", runtime="node")
    assert r["ok"], r
    assert r["stdout"].strip() == "9007199254740992"


def test_a_runaway_is_stopped_at_its_timeout_with_nothing_left_running():
    started = time.time()
    r = run("import subprocess, time\n"
            "subprocess.Popen(['sleep', '600'])\n"
            "while True: time.sleep(1)\n", timeout_s=2)
    assert not r["ok"] and r["code"] == "timeout", r
    assert time.time() - started < 20
    leftover = [p for p in os.listdir("/proc") if p.isdigit()
                and _cmdline(p) == "sleep 600"]
    assert not leftover, leftover


def test_memory_over_the_limit_is_a_memoryerror_in_the_script():
    r = run("b = bytearray(1500 * 2**20)\nprint('allocated')", memory_mb=256)
    assert not r["ok"], r
    assert "MemoryError" in r["stderr"] and "allocated" not in r["stdout"], r


def test_a_directory_past_its_disk_limit_is_stopped_and_failed():
    r = run("import time\n"
            "with open('fill', 'wb') as f:\n"
            "    for _ in range(60):\n"
            "        f.write(b'x' * 2**20); f.flush(); time.sleep(0.05)\n", disk_mb=16)
    assert not r["ok"] and r["code"] == "disk_limit_exceeded", r


def test_cpu_cores_is_a_real_cap():
    r = run("import os\nprint(len(os.sched_getaffinity(0)))", cpu_cores=1)
    assert r["stdout"].strip() == "1", r


@pytest.mark.skipif(getattr(os, "getuid", lambda: 1)() == 0, reason="the kernel exempts root from RLIMIT_NPROC")
def test_a_fork_bomb_is_capped():
    r = run("import os, time\n"
            "n = 0\n"
            "try:\n"
            "    while n < 5000:\n"
            "        if os.fork() == 0:\n"
            "            time.sleep(3); os._exit(0)\n"
            "        n += 1\n"
            "except OSError:\n"
            "    pass\n"
            "print(n)\n", timeout_s=30)
    assert int(r["stdout"].strip()) <= bubblewrap.SANDBOX_TASKS, r


def test_cancel_stops_it():
    deadline = time.time() + 2
    started = time.time()
    r = manager.execute(code="import time\nwhile True: time.sleep(1)", runtime="python",
                        manifest=permissions.manifest_for("python"),
                        should_cancel=lambda: time.time() > deadline)
    assert not r["ok"] and r["code"] == "cancelled_by_user", r
    assert time.time() - started < 15


def _cmdline(pid: str) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode().strip()
    except OSError:
        return ""


def test_a_chart_comes_back_without_matplotlibs_font_cache():
    """Seen in a relay run: the first chart in a fresh sandbox listed
    fontlist-v3.11.0.json (matplotlib's cache, in temp/) as a file it made."""
    pytest.importorskip("matplotlib")
    r = run("import matplotlib\nmatplotlib.use('Agg')\nimport matplotlib.pyplot as plt\n"
            "plt.bar(['a', 'b'], [1, 2])\nplt.savefig('chart.png')\n")
    assert r["ok"], r
    assert r["changes"]["created"] == ["chart.png"], r["changes"]


def test_pandas_imports_inside_the_sandbox():
    """requirements.txt lists pandas for the sandbox; it has to load there,
    from the read-only interpreter tree, not just on the host."""
    pytest.importorskip("pandas")
    r = run("import pandas as pd\nprint(pd.DataFrame({'a': [3, 5, 10]})['a'].mean())")
    assert r["ok"], r
    assert r["stdout"].strip() == "6.0", r


def test_a_script_can_import_the_documents_helper_and_a_file_beside_it():
    r = run("open('beside.py', 'w').write('WORD = 7')\n"
            "import beside, primnox_docs\n"
            "print(beside.WORD, primnox_docs.__name__)\n")
    assert r["stdout"].strip() == "7 primnox_docs", r


def test_a_script_waiting_for_ever_is_stopped_and_one_that_works_is_not(monkeypatch):
    from primnox2.sandbox import appcontainer
    monkeypatch.setattr(appcontainer, "IDLE_HANG_S", 2)
    r = run("import time\ntime.sleep(60)", timeout_s=40)
    assert not r["ok"] and "blocked" in r["error"] and r["code"] == "hung", r
    # Quiet, but at work: here and in a program it started.
    busy = "import time\nt = time.time()\nwhile time.time() - t < 4: pass\n"
    assert run(busy)["ok"]
    assert run(f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {busy!r}], check=True)")["ok"]
