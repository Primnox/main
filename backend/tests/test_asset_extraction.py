"""Office document extraction — assets/service.py::_extract_text().

Measured live: every .pptx ever uploaded to a real conversation landed with
`{"unsupported": True}` and no extracted text. python-pptx (and python-docx,
openpyxl) were declared dependencies and installed, and this function never
called them — so the model reporting "you haven't uploaded any PowerPoint
files" was, in the one sense that mattered, true: nothing had ever been
extracted, regardless of what model was asked to read it. These tests are
against the real libraries, not mocks, for exactly the reason every other
extractor in this file is: a library upgrade that quietly changes behavior
should break a test, not a real user's next upload.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.assets.service import _extract_text, kind_for, reprocess_unsupported
from primnox2.storage import db


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c

pptx_lib = pytest.importorskip("pptx", reason="python-pptx not installed")
docx_lib = pytest.importorskip("docx", reason="python-docx not installed")
openpyxl_lib = pytest.importorskip("openpyxl", reason="openpyxl not installed")


# ── kind_for ─────────────────────────────────────────────────────────────────
def test_kind_for_recognises_office_extensions():
    assert kind_for("deck.pptx") == "pptx"
    assert kind_for("report.docx") == "docx"
    assert kind_for("data.xlsx") == "xlsx"


# ── pptx ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def deck(tmp_path):
    from pptx import Presentation

    p = Presentation()
    one = p.slides.add_slide(p.slide_layouts[5])
    one.shapes.title.text = "Quarterly Results"
    box = one.shapes.add_textbox(0, 0, 100, 100)
    box.text_frame.text = "Revenue grew 12% year over year."

    two = p.slides.add_slide(p.slide_layouts[6])   # blank — no text at all
    rows, cols = 2, 2
    table_shape = two.shapes.add_table(rows, cols, 0, 0, 100, 100)
    table_shape.table.cell(0, 0).text = "Region"
    table_shape.table.cell(0, 1).text = "Growth"
    table_shape.table.cell(1, 0).text = "EMEA"
    table_shape.table.cell(1, 1).text = "9%"

    out = tmp_path / "deck.pptx"
    p.save(out)
    return out


def test_a_real_pptx_is_no_longer_unsupported(deck):
    text, meta = _extract_text(deck, "pptx")
    assert text is not None
    assert "unsupported" not in meta
    assert meta["slide_count"] == 2


def test_pptx_text_frames_are_extracted(deck):
    text, _ = _extract_text(deck, "pptx")
    assert "Quarterly Results" in text
    assert "Revenue grew 12% year over year." in text


def test_pptx_tables_are_extracted(deck):
    text, _ = _extract_text(deck, "pptx")
    assert "Region" in text and "EMEA" in text and "9%" in text


def test_pptx_slides_are_separated_and_ordered(deck):
    text, _ = _extract_text(deck, "pptx")
    first = text.index("--- Slide 1 ---")
    second = text.index("--- Slide 2 ---")
    assert first < second


def test_a_picture_only_deck_asks_for_ocr_not_unsupported(tmp_path):
    """The failure mode `_slides()`'s own test file (test_slide_preview.py)
    exists for — a slide that is nothing but an image. No text frame means
    nothing to extract, but that is a different, honest claim than "this
    format cannot be read at all"."""
    from pptx import Presentation

    p = Presentation()
    p.slides.add_slide(p.slide_layouts[6])   # blank, no title, no textbox
    out = tmp_path / "photos.pptx"
    p.save(out)

    text, meta = _extract_text(out, "pptx")
    assert text is None
    assert meta.get("ocr_required") is True


def test_a_corrupt_pptx_is_reported_not_crashed(tmp_path):
    bad = tmp_path / "not_really.pptx"
    bad.write_bytes(b"this is not a zip file")
    text, meta = _extract_text(bad, "pptx")
    assert text is None
    assert meta.get("unsupported") is True
    assert "reason" in meta


# ── docx ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def doc(tmp_path):
    import docx

    d = docx.Document()
    d.add_paragraph("Executive Summary")
    d.add_paragraph("The project is on schedule and under budget.")
    table = d.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Milestone"
    table.cell(0, 1).text = "Status"
    table.cell(1, 0).text = "Design review"
    table.cell(1, 1).text = "Complete"

    out = tmp_path / "report.docx"
    d.save(out)
    return out


def test_a_real_docx_is_no_longer_unsupported(doc):
    text, meta = _extract_text(doc, "docx")
    assert text is not None
    assert "unsupported" not in meta


def test_docx_paragraphs_and_tables_are_extracted(doc):
    text, _ = _extract_text(doc, "docx")
    assert "Executive Summary" in text
    assert "on schedule and under budget" in text
    assert "Milestone" in text and "Design review" in text


def test_an_empty_docx_asks_for_ocr(tmp_path):
    import docx

    d = docx.Document()
    out = tmp_path / "empty.docx"
    d.save(out)
    text, meta = _extract_text(out, "docx")
    assert text is None
    assert meta.get("ocr_required") is True


# ── reprocess_unsupported() ─────────────────────────────────────────────────
_ZTEST_COUNTER = [0]


def _insert_stale(path, original_name: str) -> str:
    """A row shaped exactly like the ones measured live: uploaded before
    kind_for() knew this extension, stuck at kind='other' with no text."""
    _ZTEST_COUNTER[0] += 1
    aid = f"asset_ZTEST{_ZTEST_COUNTER[0]:04d}"
    with db.tx() as c:
        c.execute(
            "INSERT INTO assets (id,kind,source,original_name,path,sha256,bytes,mime,"
            "                    status,extracted_text,metadata,created_at)"
            " VALUES (?,'other','upload',?,?,?,?,?,'ready',NULL,'{\"unsupported\": true}',?)",
            (aid, original_name, str(path), aid, path.stat().st_size,
             "application/octet-stream", 1),
        )
    return aid


@pytest.fixture
def clean_assets():
    yield
    with db.tx() as c:
        c.execute("DELETE FROM asset_chunks WHERE asset_id LIKE 'asset_ZTEST%'")
        c.execute("DELETE FROM assets WHERE id LIKE 'asset_ZTEST%'")


def test_reprocess_extracts_a_stale_pptx(deck, clean_assets):
    row_id = _insert_stale(deck, "old_deck.pptx")

    result = reprocess_unsupported()
    assert row_id in {a["id"] for a in result["assets"]}

    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (row_id,)).fetchone()
    assert row["kind"] == "pptx"
    assert "Quarterly Results" in row["extracted_text"]
    assert "unsupported" not in json.loads(row["metadata"])


def test_reprocess_creates_chunks_for_the_reprocessed_text(deck, clean_assets):
    row_id = _insert_stale(deck, "old_deck3.pptx")
    reprocess_unsupported()
    chunks = db.connect().execute(
        "SELECT COUNT(*) c FROM asset_chunks WHERE asset_id=?", (row_id,)).fetchone()
    assert chunks["c"] > 0


def test_reprocess_leaves_genuinely_unsupported_assets_alone(tmp_path, clean_assets):
    other = tmp_path / "archive.zip"
    other.write_bytes(b"PK\x03\x04fake zip bytes")
    row_id = _insert_stale(other, "archive.zip")

    result = reprocess_unsupported()
    assert row_id not in {a["id"] for a in result["assets"]}
    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (row_id,)).fetchone()
    assert row["kind"] == "other"


def test_reprocess_is_a_no_op_the_second_time(deck, clean_assets):
    row_id = _insert_stale(deck, "old_deck2.pptx")

    first = reprocess_unsupported()
    assert row_id in {a["id"] for a in first["assets"]}
    second = reprocess_unsupported()
    assert row_id not in {a["id"] for a in second["assets"]}, \
        "a row already reprocessed (kind != 'other') was picked up again"


def test_reprocess_endpoint_fixes_a_stale_pptx_over_http(client, deck, clean_assets):
    row_id = _insert_stale(deck, "old_deck4.pptx")
    result = client.post("/assets/reprocess").json()
    assert row_id in {a["id"] for a in result["assets"]}


def test_reprocess_skips_a_row_whose_file_is_gone(tmp_path, clean_assets):
    gone = tmp_path / "vanished.pptx"
    gone.write_bytes(b"placeholder")
    row_id = _insert_stale(gone, "vanished.pptx")
    gone.unlink()

    result = reprocess_unsupported()   # must not raise
    assert row_id not in {a["id"] for a in result["assets"]}
    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (row_id,)).fetchone()
    assert row["kind"] == "other", "a row with no bytes behind it must not be marked fixed"


# ── xlsx ─────────────────────────────────────────────────────────────────────
@pytest.fixture
def workbook(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Budget"
    ws.append(["Item", "Cost"])
    ws.append(["Server", 1200])
    ws.append(["Licenses", 340])

    ws2 = wb.create_sheet("Notes")
    ws2.append(["Reviewed quarterly"])

    out = tmp_path / "budget.xlsx"
    wb.save(out)
    return out


def test_a_real_xlsx_is_no_longer_unsupported(workbook):
    text, meta = _extract_text(workbook, "xlsx")
    assert text is not None
    assert "unsupported" not in meta
    assert meta["sheet_count"] == 2


def test_xlsx_sheets_are_all_extracted_and_named(workbook):
    text, _ = _extract_text(workbook, "xlsx")
    assert "Sheet: Budget" in text
    assert "Sheet: Notes" in text
    assert "Server" in text and "1200" in text
    assert "Reviewed quarterly" in text


def test_an_empty_xlsx_is_genuinely_empty_not_ocr_required(tmp_path):
    """Unlike a scanned PDF or a photo-only slide, a blank workbook has
    nothing plausibly unread inside it — "" is the honest answer, not a
    request for a capability this function does not have."""
    import openpyxl

    wb = openpyxl.Workbook()
    out = tmp_path / "blank.xlsx"
    wb.save(out)
    text, meta = _extract_text(out, "xlsx")
    assert text == ""
    assert "ocr_required" not in meta
    assert "unsupported" not in meta
