"""A PowerPoint file as markdown, one block per slide.

Adapted from `scripts/slide_text.py` in Anthropic's pptx skill (Apache License
2.0; see skills/pptx/NOTICE.md). Changed from a command-line script
into a function that returns text, and its errors into `ValueError` so the
caller can refuse with a sentence instead of exiting.

Why it exists: "summarise this deck" and "what's on slide 4 of my lecture" were
answered with "I can't read PowerPoint files" — read_file handled PDF and Word
but not the format students are handed most often.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

from ..assets import unpacked

SUFFIXES = {".pptx", ".pptm", ".potx", ".ppsx"}


def _position(shape):
    try:
        return (shape.top or 0, shape.left or 0)
    except Exception:
        return (0, 0)


def _one_line(text) -> str:
    return " ".join(str(text).split())


def _table(rows) -> list[str]:
    lines = ["| " + " | ".join(_one_line(c).replace("|", "\\|") for c in r) + " |" for r in rows]
    if lines:
        lines.insert(1, "|" + " --- |" * len(rows[0]))
    return lines


def _chart(chart) -> list[str]:
    heading = "### Chart"
    try:
        if chart.has_title and chart.chart_title.has_text_frame:
            heading += ": " + _one_line(chart.chart_title.text_frame.text)
        categories = [c.label for c in chart.plots[0].categories]
        series = [(s.name, list(s.values)) for s in chart.series]
    except Exception as e:
        return [heading, f"[chart data not readable ({type(e).__name__})]"]
    rows = [["Category", *(name for name, _ in series)]]
    for i, category in enumerate(categories):
        rows.append([category, *(v[i] if i < len(v) else "" for _, v in series)])
    return [heading, "", *_table(rows)]


def _shape(shape) -> list[str]:
    tag = shape._element.tag
    if tag.endswith("}grpSp"):
        return _shapes(shape.shapes)
    if tag.endswith("}pic"):
        alt = _one_line(shape._element._nvXxPr.cNvPr.get("descr", ""))
        return [f"![{alt}]({shape.name})"]
    if getattr(shape, "has_table", False) and shape.has_table:
        return ["", *_table([[c.text for c in r.cells] for r in shape.table.rows]), ""]
    if getattr(shape, "has_chart", False) and shape.has_chart:
        return ["", *_chart(shape.chart), ""]
    if shape.has_text_frame and shape.text_frame.text.strip():
        text = shape.text_frame.text.replace("\v", "\n")
        is_title = shape.is_placeholder and shape.placeholder_format.idx == 0
        return ["# " + text.lstrip() if is_title else text]
    return []


def _members(shapes) -> list:
    try:
        return list(shapes)
    except Exception:
        pass
    members = []
    for i in range(len(shapes)):
        try:
            members.append(shapes[i])
        except Exception as e:
            members.append(e)
    return members


def _shapes(shapes) -> list[str]:
    lines = []
    for shape in sorted(_members(shapes), key=_position):
        try:
            if isinstance(shape, Exception):
                raise shape
            lines += _shape(shape)
        except Exception as e:
            lines.append(f"[shape not readable ({type(e).__name__})]")
    return lines


def _slide(slide, number: int) -> str:
    lines = [f"<!-- Slide number: {number} -->", *_shapes(slide.shapes)]
    try:
        notes = slide.notes_slide.notes_text_frame if slide.has_notes_slide else None
        if notes is not None and notes.text.strip():
            lines += ["", "### Notes:", notes.text.replace("\v", "\n")]
    except Exception as e:
        lines += ["", f"[notes not readable ({type(e).__name__})]"]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines).strip())


def deck_text(path: Path) -> str:
    """Every slide's title, text, tables, chart data, picture alt text and
    speaker notes, shapes top to bottom. Raises ValueError for a file that is
    not a readable deck."""
    from pptx.package import Package

    if not zipfile.is_zipfile(path):
        raise ValueError("it is corrupt, password-protected, or an old .ppt file "
                         "(only .pptx can be read; open it in PowerPoint and save as .pptx)")
    unpacked.check(path)
    try:
        deck = getattr(Package.open(str(path)).main_document_part, "presentation", None)
    except Exception as e:
        raise ValueError(f"it could not be opened as a presentation ({type(e).__name__})") from e
    if deck is None:
        raise ValueError("it is not a PowerPoint presentation")
    blocks = [_slide(s, n) for n, s in enumerate(deck.slides, 1)]
    return "\n\n".join(blocks) or "[no slides]"
