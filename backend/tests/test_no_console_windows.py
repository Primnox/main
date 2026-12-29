"""No program Primnox starts shows a black window.

The installed engine has no console, so Windows opens one for each console program it starts without saying otherwise. On a
new PC the first thing to be seen of Primnox was a terminal called icacls, over the sign-in screen, for as long as the
sandbox took to set up (2026-12-28).
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "primnox2"
# The command line runs in a terminal already, bubblewrap is Linux's, and a skill's scripts run in the sandbox.
FINE = {"cli.py", "sandbox/bubblewrap.py"}


def starts(source: str):
    for n in ast.walk(ast.parse(source)):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and getattr(n.func.value, "id", "") == "subprocess"
                and n.func.attr in ("run", "Popen", "call", "check_call", "check_output")
                # `**kw` is looked at by whoever wrote it.
                and not {"creationflags", None} & {k.arg for k in n.keywords}):
            yield n.lineno


def test_every_program_is_started_without_one():
    found = [f"{name}:{line}" for p in ROOT.rglob("*.py")
             if (name := p.relative_to(ROOT).as_posix()) not in FINE and not name.startswith("skills/")
             for line in starts(p.read_text("utf-8-sig"))]
    assert not found, f"these show a black window in the installed app: {found}"


def test_and_the_test_would_see_one():
    assert list(starts('subprocess.run(["icacls"])')) == [1]
    assert not list(starts('subprocess.run(["icacls"], creationflags=0)'))
