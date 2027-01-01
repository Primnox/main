"""Python for a Code session: the computer's own, in the project, with Primnox's document tools beside it.

A Code session has no sandbox (the owner's wish of 2027-01-01). `run_python`, `run_node` and `run_shell` stood in its list all the same: they see an
empty folder, so what they made wasn't in the project and what they read wasn't there. What they were good for there, a PDF or a deck, is made by a script
that runs in the project with code_run, which asks as any command of the session does. What it makes is in the project, where the person is."""
from __future__ import annotations

import os
from pathlib import Path

from ..sandbox import interpreter, pylibs

# What runs in the sandbox, and so has no place in a Code session (coding/tools.py HIDDEN_IN_CODE).
SANDBOX_TOOLS = frozenset({"run_python", "run_node", "run_shell", "run_workspace_script", "save_tool"})
REFUSED = ("A Code session has no sandbox: nothing ran. Commands run in the project itself, with code_run. For Python, write the script with code_write "
           "and run it with code_run.")


# `primnox_docs` and `primnox_change`, by those names, and in bin/ the command that runs Python with them.
HELPERS = Path(__file__).with_name("for_scripts")
COMMAND = "primnox-python"


def env() -> dict[str, str]:
    """For a command of a Code session: `primnox-python` is found, and knows its Python. By name and not by path in the command, because Auto reads
    commands: one that names a folder outside the project, or Primnox's own, is rightly put to the person."""
    try:
        python = interpreter.python_executable()
    except (interpreter.NoInterpreter, OSError):
        return {}
    folders = [str(HELPERS)] + [str(d) for d in (pylibs.installed_folder(),) if d]
    return {"PRIMNOX_PYTHON": python, "PRIMNOX_PYTHON_PATH": os.pathsep.join(folders),
            "PATH": str(HELPERS / "bin") + os.pathsep + os.environ.get("PATH", "")}


def in_the_prompt() -> str:
    """The line every Code session has. Without it a model put matplotlib into the person's own Python for one chart (2027-01-01)."""
    return ("" if not env() else
            "- For a chart, a PDF, or a Word, Excel or PowerPoint file, nothing has to be installed: write a script in the project with code_write and run it with "
            f"Primnox's own Python, which has the libraries: `{COMMAND} make.py`. read_skill themed-documents says how the file is made. "
            "The project's own code runs with the project's Python.\n")


def recipe() -> str:
    """How a script that uses Primnox's document tools is run from a Code session."""
    if not env():
        return ("There is no sandbox and no run_python in a Code session. Where this says run_python, write a script in the project with code_write and run it "
                "with code_run. Python isn't installed on this computer: tell the person, if it is needed.")
    return ("There is no sandbox and no run_python in a Code session. Where this says run_python, write the script in the project with code_write, run it with "
            f"code_run as `{COMMAND} make.py`, "
            "and delete it afterwards if it was only for this. `primnox_docs` and `primnox_change` are there. What it saves is in the project: say where.")
