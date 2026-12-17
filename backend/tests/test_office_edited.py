"""Files changed by hand in the viewer (frontend/src/web/office/edit.ts), held to what opens them.

The frontend's officeEdit.test.ts writes them when OFFICE_OUT is set; this reads them with the
Python libraries and checks every part against Microsoft's schemas, comparing with the file
before the change so a fault the original had is not blamed on the edit. Files made from nothing
(a sheet or slides saved from the workspace: sheetDoc.test.ts, canvas.test.ts) may have none:

    OFFICE_OUT=<dir> npx vitest run tests/officeEdit.test.ts tests/sheetDoc.test.ts tests/canvas.test.ts   (in frontend/)
    OFFICE_OUT=<dir> python -m pytest tests/test_office_edited.py   (in backend/)
"""
from __future__ import annotations

import os
import re
import zipfile
from pathlib import Path

import pytest

OUT = Path(os.environ.get("OFFICE_OUT") or "nowhere")
FIXTURES = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "office"
SCHEMAS = Path(__file__).resolve().parents[1] / "primnox2/skills/pptx/scripts/office/schemas/ISO-IEC29500-4_2016"
MADE = sorted(p.name for p in OUT.glob("*.*")) if OUT.is_dir() else []

pytestmark = pytest.mark.skipif(not MADE, reason="set OFFICE_OUT to files written by officeEdit.test.ts")


def faults(path: Path) -> set[str]:
    """What the schema says against each part, without line numbers."""
    from lxml import etree
    out: set[str] = set()
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        for name in z.namelist():
            if not name.endswith((".xml", ".rels")):
                continue
            root = etree.fromstring(z.read(name))
            xsd = {"word": "wml.xsd", "ppt": "pml.xsd", "xl": "sml.xsd"}.get(name.split("/")[0])
            if not xsd or "_rels" in name or not re.search(r"(document|slide\d+|slideMaster\d+|slideLayout\d+|notesSlide\d+|notesMaster\d+|presentation|sheet\d+|workbook|styles|table\d+)\.xml$", name):
                continue
            schema = _schema(xsd)
            if not schema.validate(root):
                out |= {f"{name}: {e.message}" for e in schema.error_log}
    return out


_kept: dict = {}


def _schema(name: str):
    from lxml import etree
    if name not in _kept:
        _kept[name] = etree.XMLSchema(etree.parse(str(SCHEMAS / name)))
    return _kept[name]


@pytest.mark.parametrize("name", MADE)
def test_an_edited_file_opens_and_breaks_no_rule(name):
    path = OUT / name
    original = FIXTURES / name.split("-", 1)[1]
    if name.endswith(".docx"):
        import docx
        assert docx.Document(str(path)).paragraphs
    elif name.endswith(".pptx"):
        import pptx
        assert len(pptx.Presentation(str(path)).slides)
    else:
        import openpyxl
        assert openpyxl.load_workbook(path).worksheets
    had = faults(original) if original.is_file() else set()
    new = {re.sub(r"'[^']*'", "''", f) for f in faults(path)} - {re.sub(r"'[^']*'", "''", f) for f in had}
    assert not new


def test_what_was_typed_is_what_is_read():
    import openpyxl
    book = openpyxl.load_workbook(OUT / "cells-trip.xlsx")["Costs"]
    row = next(r for r in book.iter_rows() if r[0].value == 'Snacks & "tea" <3')
    assert row[1].value == "007"
    assert str(row[3].value).startswith("=C")
    assert row[4].value.isoformat().startswith("2027-01-05")
