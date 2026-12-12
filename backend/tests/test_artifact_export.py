"""A document artifact as Word or PowerPoint."""
import io

import pytest

from primnox2.artifacts import export

DOC = """# Trip plan

A week in Lisbon, **cheap** and slow.

## Before
- Book flights
- Renew *passport*

## Budget
| Item | Cost |
|---|---|
| Flights | 200 |
"""


def test_markdown_reads_as_blocks():
    kinds = [b.kind for b in export.parse(DOC)]
    assert kinds == ["heading", "para", "heading", "list", "heading", "table"]


def test_slides_follow_the_sections():
    title, subtitle, sections = export._sections("x", export.parse(DOC))
    assert title == "Trip plan" and subtitle == "A week in Lisbon, cheap and slow."
    assert [s[0] for s in sections] == ["Before", "Budget"]


def test_underscores_inside_words_are_not_emphasis():
    assert export.runs("snake_case_name") == [("", "snake_case_name")]


def test_word_file_has_real_headings():
    docx = pytest.importorskip("docx")
    d = docx.Document(io.BytesIO(export.to_docx("Trip plan", DOC)))
    styles = [p.style.name for p in d.paragraphs]
    assert "Title" in styles and "Heading 2" in styles and "List Bullet" in styles
    assert len(d.tables) == 1


def test_deck_has_a_title_and_a_slide_per_section():
    pptx = pytest.importorskip("pptx")
    deck = pptx.Presentation(io.BytesIO(export.to_pptx("Trip plan", DOC)))
    assert len(deck.slides) >= 3


def test_only_documents_export():
    with pytest.raises(ValueError):
        export.export("x", "html", "<p>x</p>", "docx")
