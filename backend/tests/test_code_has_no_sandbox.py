"""A Code session has no sandbox (the owner's wish of 2027-01-01): what ran in one saw an empty folder, not the project."""
import os
import subprocess

import pytest

from primnox2.coding import own_python, sessions
from primnox2.storage import db
from primnox2.tools import builtins, runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture
def code(tmp_path):
    db.connect()
    project = tmp_path / "project"
    project.mkdir()
    return sessions.create(str(project), "ask")["id"]


@pytest.fixture
def chat():
    from primnox2.chat import conversations
    return conversations.create("A chat")["id"] if hasattr(conversations, "create") else None


def ctx(conversation_id):
    return ToolContext(job_id="j", conversation_id=conversation_id, turn_id=None)


@pytest.mark.parametrize("said", ["fix the tests", "plot the csv in the sandbox", "make a pdf of the readme"])
def test_it_isnt_offered_there(code, said):
    prompt = runtime.system_prompt(conversation_id=code, user_text=said, request=said)
    assert "code_run" in prompt and "there is no sandbox here" in prompt
    for name in own_python.SANDBOX_TOOLS:
        assert name not in prompt, name


@pytest.mark.parametrize("name,args", [("run_python", {"code": "print(1)"}), ("run_shell", {"command": "dir"}), ("run_node", {"code": "1"}),
                                       ("run_workspace_script", {"workspace_id": "w", "file": "a.py"})])
def test_called_all_the_same_it_runs_nothing_and_says_what_does(code, name, args, monkeypatch):
    from primnox2.sandbox import manager
    for run in [n for n in dir(manager) if n.startswith(("run", "execute")) and callable(getattr(manager, n))]:
        monkeypatch.setattr(manager, run, lambda *a, **k: pytest.fail("it ran"))
    r = runtime.execute(name, args, ctx(code))
    assert r["status"] == "error" and "code_run" in str(r) and "nothing ran" in str(r)


def test_a_chat_still_has_it():
    assert all(runtime.get(n) is not None for n in own_python.SANDBOX_TOOLS)
    assert "run_python" in runtime.system_prompt(user_text="plot this csv", request="plot this csv")


def test_a_skill_says_how_it_is_done_there_and_only_there(code):
    there = builtins._read_skill({"name": "themed-documents"}, ctx(code))["output"]
    assert there.startswith("[There is no sandbox and no run_python in a Code session.") and "`primnox-python make.py`" in there
    assert "no sandbox" not in builtins._read_skill({"name": "themed-documents"}, ctx(None))["output"][:200]


def test_a_document_is_made_in_the_project_by_primnoxs_own_python(tmp_path):
    """`primnox-python make.py`, as code_run starts it: found by its name, with the helper, and the file lands beside the script."""
    pytest.importorskip("reportlab")
    (tmp_path / "make.py").write_text("import sys\nfrom primnox_docs import Report\nfrom primnox_change import Change\nr = Report('a.pdf', title='₹200')\nr.text('One')\n"
                                      "r.save()\nprint(sys.argv[1:])\n", encoding="utf-8")
    env = {**os.environ, **own_python.env()}
    done = subprocess.run("primnox-python make.py \"two words\"", shell=True, cwd=tmp_path, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "a.pdf").read_bytes()[:5] == b"%PDF-" and done.stdout.strip() == "['two words']"
    (tmp_path / "make.py").write_text("raise SystemExit(3)", encoding="utf-8")
    assert subprocess.run("primnox-python make.py", shell=True, cwd=tmp_path, env=env).returncode == 3


def test_the_projects_own_python_is_left_alone():
    """Only its own command has Primnox's libraries."""
    assert not {"PYTHONPATH", "PYTHONHOME"} & set(own_python.env())


def test_asking_for_a_pdf_isnt_sent_to_a_tool_that_isnt_there():
    from primnox2.kernel.scheduler import _unmet_request
    flags = dict(incognito=False, saved_memory=False, changed_agenda=False, changed_document=False)
    assert _unmet_request("make a pdf of the readme", "Done.", **flags) == "run_python"
    assert _unmet_request("make a pdf of the readme", "Done.", in_code=True, **flags) is None


@pytest.mark.parametrize("mode,script,asks", [("auto", "make.py", False), ("ask", "make.py", True), ("auto", "C:/elsewhere/x.py", True)])
def test_the_command_runs_by_itself_in_auto_and_asks_elsewhere(tmp_path, monkeypatch, mode, script, asks):
    """It took the place of a tool that asked nothing in Auto. A script that isn't the project's is another matter."""
    from primnox2.tools import registry
    from primnox2.tools.runtime import broker
    asked, ran = [], []
    monkeypatch.setattr(broker, "request", lambda **kw: asked.append(kw["detail"]) or "deny")
    monkeypatch.setattr(registry.get("code_run"), "handler", lambda a, c: ran.append(a["command"]) or {"status": "success", "summary": "ok", "output": ""})
    (tmp_path / "make.py").write_text("print(1)", encoding="utf-8")
    conversation = sessions.create(str(tmp_path), mode)["id"]
    runtime.execute("code_run", {"command": f"primnox-python {script}"}, ctx(conversation))
    assert (bool(asked), bool(ran)) == (asks, not asks), asked
