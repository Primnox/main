"""How many tool steps a question looks like it needs (`v2/step_budget.py`)."""

import pytest

from v2 import step_budget as sb


@pytest.mark.parametrize("question, steps", [
    ("", 1),
    ("What is this function?", 1),
    ("Explain the vault", 1),
    ("Why is login failing?", 2),
    ("Fix the failing test", 4),
    ("Refactor the retrieval router across the codebase", 8),
])
def test_a_question_gets_the_steps_it_looks_like_it_needs(question, steps):
    assert sb.predict(question) == steps


def test_doing_it_everywhere_outranks_a_simple_opening():
    """"What is" alone is one step; with "every file" behind it, it isn't."""
    assert sb.predict("What is wrong in every file here?") == 8
