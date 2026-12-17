"""The documentation's list of tools keeps up with the tools (documentation/tool_words.py)."""
import runpy
from pathlib import Path

import primnox2.app  # noqa: F401 - registers every tool
from primnox2.tools import registry

WORDS = Path(__file__).resolve().parents[2] / "documentation" / "tool_words.py"


def test_every_tool_is_in_the_documentation():
    said = {name for rows in runpy.run_path(str(WORDS))["TOOLS"].values() for name in rows}
    have = {s.name for s in registry.all_specs() if not s.name.startswith("mcp__")}
    # Fewer tools exist off Windows, so only a missing one is wrong. Other tests register
    # stand-ins of their own; only names from Primnox's own modules count.
    ours = {n for n in have if getattr(registry.get(n).handler, "__module__", "").startswith("primnox2")}
    assert not ours - said, f"Add words for {sorted(ours - said)} to documentation/tool_words.py"
