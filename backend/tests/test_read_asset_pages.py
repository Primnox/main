"""A long document is read in pages (tools/builtins.py `_document_page`).

2026-12-20: an 84-slide lecture deck came back from read_asset as its first
2,000 characters with no way on; the model wrote 30 python-pptx scripts and hit
the step limit after 10 minutes, answering from part of the deck."""
from __future__ import annotations

from primnox2.tools.builtins import _DOC_CHARS, _document_page

DECK = "\n\n".join(f"<!-- Slide number: {n} -->\nTopic {n}\n\n### Notes:\n{'detail ' * 40}" for n in range(1, 85))


def test_the_first_page_says_what_is_not_read_yet():
    out = _document_page(DECK, "CO 2 PPT.pptx", {})["output"]
    assert "Slide number: 1 -->" in out and "NOT READ YET" in out and '"start_line"' in out
    assert len(out) < _DOC_CHARS + 2000


def test_start_line_reads_on_to_the_end():
    seen, start = "", 1
    for _ in range(20):
        out = _document_page(DECK, "deck", {"start_line": start})["output"]
        seen += out
        if "NOT READ YET" not in out:
            break
        start = int(out.split("NOT READ YET: lines ")[1].split("-")[0])
    assert "Slide number: 84 -->" in seen


def test_find_jumps_to_a_slide():
    out = _document_page(DECK, "deck", {"find": "Topic 42"})["output"]
    assert "1 line(s) mention 'topic 42'" in out and "Slide number: 42" in out
    assert "Topic 41" not in out


def test_a_short_document_comes_whole():
    out = _document_page("one\ntwo", "note.txt", {})["output"]
    assert "NOT READ YET" not in out and "two" in out
