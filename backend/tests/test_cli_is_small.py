"""The terminal client starts at once and is a small part of the build: it talks to the engine and brings none of it."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def test_it_brings_nothing_of_the_engine():
    code = ("import sys; from primnox2 import cli, on_path, refused_plans\nfrom primnox2.tui import app\n"
            "print(' '.join(sorted(m for m in sys.modules if m.startswith('primnox2.') or m in ('fastapi', 'sqlite3', 'sqlcipher3', 'numpy', 'uvicorn', 'PIL'))))")
    r = subprocess.run([sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, timeout=60,
                       env={k: v for k, v in os.environ.items() if k != "PRIMNOX2_KEYRING"})          # that one is the tests' own
    assert r.returncode == 0, r.stderr
    ours = {"primnox2." + m for m in ("child_env", "cli", "coding", "coding.safe_git", "context", "context.cards", "local_key", "on_path", "refused_plans", "said_safely",
                                      "tui", "tui.app", "tui.look", "tui.parts", "tui.sheets", "tui.words")}
    assert set(r.stdout.split()) == ours


def test_no_part_of_it_that_is_only_sometimes_needed_does_either():
    """An import inside a function is packed as well, whether it ever runs or not."""
    import ast
    for name in ("cli.py", "on_path.py", "tui/app.py", "tui/parts.py", "tui/sheets.py", "tui/words.py", "tui/__init__.py"):
        for node in ast.walk(ast.parse((BACKEND / "primnox2" / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                said = node.module or ""
                assert not said.startswith(("settings", "kernel", "storage", "models", "chat", "tools", "memory", "account")), (name, said)


def test_whoever_reads_may_stop_reading(tmp_path):
    r = subprocess.run([sys.executable, "-c", "import sys, os; from primnox2 import cli\n"
                        "cli.print_status = lambda *a: (_ for _ in ()).throw(BrokenPipeError())\nsys.exit(cli.main(['status', '--url', 'http://127.0.0.1:9']))"],
                       cwd=BACKEND, capture_output=True, text=True, timeout=60, env=os.environ | {"PRIMNOX2_HOME": str(tmp_path)})
    assert (r.returncode, r.stderr) == (0, "")
