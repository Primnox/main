"""The web's memory (frontend/src/web/memory) goes by this one's prompts, lists and patterns: scripts/web_memory.py writes them."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_what_the_web_shares_with_this_memory_is_up_to_date():
    path = ROOT / "scripts/web_memory.py"
    if not path.exists():
        pytest.skip("only the backend is here")
    spec = importlib.util.spec_from_file_location("web_memory", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    for file, text in ((script.SHARED, script.shared()), (script.PARITY, script.parity())):
        assert file.read_text(encoding="utf-8") == text, f"run python scripts/web_memory.py: {file.name} is out of date"


def test_a_pattern_javascript_has_no_words_for_is_refused():
    import re

    from importlib import util
    spec = util.spec_from_file_location("web_memory", ROOT / "scripts/web_memory.py")
    script = util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.js(re.compile(r"\bhi\b|[\U0001F602\U0001F923]", re.I)) == r"/\bhi\b|(?:\ud83d\ude02|\ud83e\udd23)/i"
    for bad in (re.compile(r"a # b", re.X), re.compile(r"(?i:a)b"), re.compile("[a\U0001F602]")):
        with pytest.raises(ValueError):
            script.js(bad)
