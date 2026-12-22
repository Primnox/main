"""A small Office file that unpacks to gigabytes is left closed, and costs nothing to refuse."""
from __future__ import annotations

import io
import zipfile

import docx
import openpyxl
import pytest
from pptx import Presentation

from primnox2.assets import preview, service, sheet_rows, unpacked
from primnox2.tools import files, pptx_text

MB = 1024 * 1024


def _office(kind) -> bytes:
    buf = io.BytesIO()
    if kind == "docx":
        d = docx.Document()
        d.add_paragraph("hello")
        d.save(buf)
    elif kind == "xlsx":
        w = openpyxl.Workbook()
        w.active["A1"] = "hello"
        w.save(buf)
    else:
        p = Presentation()
        p.slides.add_slide(p.slide_layouts[0]).shapes.title.text = "hello"
        p.save(buf)
    return buf.getvalue()


PART = {"docx": "word/document.xml", "xlsx": "xl/worksheets/sheet1.xml", "pptx": "ppt/slides/slide1.xml"}


def _bomb(kind, size=64 * MB, lie=False) -> bytes:
    """The same file with one part blown up to `size` of spaces, and, for `lie`, a header that says it is small."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(_office(kind))) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            with new.open(info.filename, "w", force_zip64=True) as f:
                f.write(old.read(info))
                for _ in range(size // MB if info.filename == PART[kind] else 0):
                    f.write(b" " * MB)
        if lie:
            new.getinfo(PART[kind]).file_size = 2000
    return out.getvalue()


@pytest.fixture(scope="module", params=["docx", "xlsx", "pptx"])
def bomb(request, tmp_path_factory):
    path = tmp_path_factory.mktemp("bomb") / f"b.{request.param}"
    path.write_bytes(_bomb(request.param))
    assert path.stat().st_size < 2 * MB
    return request.param, path


def test_the_viewer_says_why_it_left_it_closed(bomb):
    kind, path = bomb
    seen = preview.describe({"id": "a", "original_name": path.name, "path": str(path), "bytes": 1, "mime": ""})
    assert seen["kind"] == "unreadable"
    assert seen["reason"].startswith("It unpacks to far more than a file of its size should")


def test_so_do_the_reader_for_uploads_and_the_file_tool(bomb):
    kind, path = bomb
    text, meta = service._extract_text(path, kind)
    assert text is None and "unpacks to far more" in meta["reason"]
    with pytest.raises(unpacked.TooLarge):
        files._file_text(path)


def test_a_zip_that_lies_about_its_size_is_measured():
    for kind in PART:
        with pytest.raises(unpacked.TooLarge):
            unpacked.check(_bomb(kind, lie=True), sheets=kind == "xlsx")


def test_ordinary_files_open(tmp_path):
    for kind in PART:
        path = tmp_path / f"ok.{kind}"
        path.write_bytes(_office(kind))
        assert unpacked.check(path) < MB
        assert "hello" in files._file_text(path)
        assert preview.describe({"id": "a", "original_name": path.name, "path": str(path)})["kind"] in ("document", "sheets", "slides")


def test_a_large_plain_workbook_is_not_taken_for_one():
    w = openpyxl.Workbook(write_only=True)
    s = w.create_sheet()
    for n in range(20_000):
        s.append([n, "same words in every row", 0, 0, 0, n * 2])
    buf = io.BytesIO()
    w.save(buf)
    assert unpacked.check(buf.getvalue(), sheets=True) > 3 * MB
    book, formulas = sheet_rows.open_pair(buf.getvalue())
    book.close()
    formulas.close()


def test_a_deck_with_a_large_picture_that_does_not_shrink_is_fine():
    import os
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(_office("pptx"))) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            new.writestr(info.filename, old.read(info))
        new.writestr("ppt/media/image1.png", os.urandom(40 * MB))
    assert unpacked.check(out.getvalue()) < MB
