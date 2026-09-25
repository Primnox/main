"""What a sandboxed run says it created, and where.

Measured through the app on 2026-09-25: asked to move a folder to the Desktop,
the model ran Python in the sandbox, where `~` does not expand, so it made a
folder literally named `~` in the sandbox's own directory. The tool reported
"ran successfully, created ~/Desktop/PrimnoxTest/alpha.txt, …", and the reply
told the user the folder was on their Desktop. Nothing was.

The real sandbox, not a stand-in.
"""
from __future__ import annotations

from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext

# A relative "Desktop" folder: `~` itself now fails loudly (see
# test_sandbox_reach_is_honest), but a path that merely looks like the user's
# Desktop still has to be reported as the sandbox's.
CODE = (
    "import os\n"
    "folder = os.path.join('Desktop', 'PrimnoxTest')\n"
    "os.makedirs(folder, exist_ok=True)\n"
    "open(os.path.join(folder, 'alpha.txt'), 'w').write('a')\n"
    "print('done')\n"
)


def test_files_a_sandboxed_run_creates_are_said_to_be_in_the_sandbox():
    result = builtins._execute_code("python", CODE, ToolContext(conversation_id=None), "safe")
    assert result["status"] == "success", result
    assert "alpha.txt" in result["summary"], result["summary"]
    assert "not on the user's computer" in result["summary"], result["summary"]
