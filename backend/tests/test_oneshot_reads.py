"""What counts as an answer in JSON (primnox2/models/oneshot.py _parse)."""
from __future__ import annotations

import pytest

from primnox2.models.oneshot import _parse

ONE = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}
TWO = {"type": "object", "properties": {"title": {"type": "string"}, "tile": {"type": "object"}}, "required": ["title"]}


@pytest.mark.parametrize("raw,text", [
    ('{"summary": "plain"}', "plain"), ('{"summary": "two\nlines"}', "two\nlines"), ('{"summary": "two\\nlines"}', "two\nlines"),
    ('{"summary": "tap "Sync this iPhone", then wait"}', 'tap "Sync this iPhone", then wait'), ('{"summary": "tap \\"Sync\\" and "wait""}', 'tap "Sync" and "wait"'),
    ('```json\n{"summary": "she said "no"\nand left"}\n```', 'she said "no"\nand left'), ('Here it is:\n{"summary": "a "b" c"}', 'a "b" c'),
    ('{"summary": "in C:\\Users\\me and "there""}', 'in C:\\Users\\me and "there"')])
def test_one_text_is_read_as_it_was_meant(raw, text):
    assert _parse(raw, ONE) == {"summary": text}


@pytest.mark.parametrize("raw", ["", "no json", '{"summary": ""}'[:-3], '{"summary": "cut off in the mid', '{"other": "x "y""}'])
def test_what_is_no_answer_stays_none(raw):
    assert _parse(raw, ONE) is None


def test_only_where_a_single_text_was_asked_for():
    assert _parse('{"title": "a "b" c", "tile": {}}', TWO) is None and _parse('{"title": "x"}', TWO) == {"title": "x"}
    assert _parse('{"summary": "a "b" c"}') is None


LONG = "The person plans a wedding for their sister Divya on 21 February at Lake Hall, with 260 guests. The caterer is Spice Route. " * 3


@pytest.mark.parametrize("raw, text", [
    ('{"summary": "' + LONG + "The budget is 8 la", LONG.rstrip()), ('{"summary": "' + LONG + 'She said "no roses. Only mari', LONG + 'She said "no roses.'), ('```json\n{"summary": "' + LONG + "\\n- the hall wants 50,0", LONG.rstrip())])
def test_a_long_one_that_ran_into_the_limit_is_good_up_to_its_last_sentence(raw, text):
    """Thrown away, it was written a second time: two and a half minutes more on a slow PC."""
    assert _parse(raw, ONE)["summary"].strip() == text.strip()


def test_but_one_long_sentence_without_an_end_is_asked_for_again():
    assert _parse('{"summary": "' + "and so on " * 60, ONE) is None
