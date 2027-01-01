"""No program Primnox starts is handed the person's API key (primnox2/child_env.py)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

import primnox2
from primnox2.child_env import child_env
from primnox2.coding import safe_git
from primnox2.mcp.client import StdioClient

SECRET = "sk-VICTIM-SECRET"
ROOT = Path(primnox2.__file__).parent


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("PRIMNOX_API_KEY", SECRET)
    monkeypatch.setenv("MY_OWN_TOKEN", "mine")


def test_primnoxs_secrets_are_left_out_and_the_persons_own_stay(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_LOCAL_KEY", "x")
    monkeypatch.setenv("PRIMNOX2_KEYRING", "memory")
    env = child_env(PRIMNOX_CODE="1")
    assert "PRIMNOX_API_KEY" not in env and "PRIMNOX2_LOCAL_KEY" not in env
    assert env["MY_OWN_TOKEN"] == "mine" and env["PRIMNOX_CODE"] == "1"
    assert env["PRIMNOX2_KEYRING"] == "memory" and "PATH" in {k.upper() for k in env}


def test_an_mcp_server_does_not_get_it():
    say = "import os,sys,json;m=json.loads(sys.stdin.readline());print(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':dict(os.environ)}),flush=True)"
    client = StdioClient("t", sys.executable, ["-c", say], env={"GIVEN": "yes"})
    try:
        seen = client.request("env", {}, timeout=20)
    finally:
        client.close()
    assert seen["GIVEN"] == "yes" and SECRET not in json.dumps(seen)


def test_git_does_not_get_it(tmp_path):
    for verb in ("status", "commit"):
        assert SECRET not in safe_git.prepare(sys.executable, tmp_path, (verb,), timeout=20)[1].values()


# Every place that starts a program. One that inherits everything (no env=, or os.environ whole) is
# how the key got out, so each is either given a clean one or listed here with why it needn't be.
STARTS = re.compile(r"subprocess\.(?:Popen|run)\(|PtyProcess\.spawn\(")
FINE = {
    "cli.py": "the terminal client: a process of its own, started by the person from their shell",
    "tui/app.py": "the same client on the whole screen",
    "benchmark/service.py": "this backend again, which needs the key to call the model",
    "skills/pptx/scripts/office/soffice.py": "runs inside the sandbox, which starts from an empty environment",
    "skills/pptx/scripts/thumbnail.py": "the same",
    "sandbox/bubblewrap.py": "its own cleared environment",
}
SYSTEM = re.compile(r"""\(\s*\[\s*(?:"(?:taskkill|icacls)"|sys\.executable, "-I"|(?:exe|candidate), "-c")""")

# Scripts that came with other people's skills. Primnox never imports or starts one itself: a Code session runs them, after a yes each time
# (coding/command_risk.py), as it runs any command of a project, and that one starts from a clean environment.
OTHERS = "skills/others/"


def test_no_place_that_starts_a_program_hands_on_the_whole_environment():
    loose = []
    for path in sorted(ROOT.rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if name.startswith(OTHERS):
            continue
        text = path.read_text(encoding="utf-8")
        for m in STARTS.finditer(text):
            call = _call(text, m.end() - 1)
            if name not in FINE and not SYSTEM.match(call) and "env=" not in call and "**kwargs" not in call:
                loose.append(f"{name}: {call[:80]}")
        if name not in FINE and re.search(r"\*\*os\.environ|dict\(os\.environ|os\.environ\.copy", text):
            loose.append(f"{name}: passes os.environ whole")
    assert loose == []


def _call(text: str, at: int) -> str:
    depth = 0
    for i in range(at, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return text[at:i + 1]
    return text[at:]



def test_a_projects_own_files_cannot_ask_for_it():
    from primnox2.coding import hook_kinds
    from primnox2.mcp import manager
    assert manager._expand("${PRIMNOX_API_KEY}|${MY_OWN_TOKEN}") == "|mine"
    assert "child_env" in hook_kinds.__dict__
