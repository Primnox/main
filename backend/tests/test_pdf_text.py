"""A PDF is read up to a limit: a 350 KB one that lists a page 60,000 times kept the reader for minutes (2026-12-28)."""
from __future__ import annotations

import zlib

import pytest

from primnox2.assets import pdf_text
from primnox2.assets.service import _extract_text
from primnox2.tools.files import _file_text


def _pdf(path, listed: int, lines: int = 40) -> None:
    """One page, listed `listed` times."""
    body = zlib.compress(b"BT /F 1 Tf (abc) Tj ET\n" * lines)
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[" + b"3 0 R " * listed + b"]/Count %d>>" % listed,
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 9 9]/Resources<</Font<</F 5 0 R>>>>/Contents 4 0 R>>",
             b"<</Length %d/Filter/FlateDecode>>stream\n" % len(body) + body + b"\nendstream", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, at = b"%PDF-1.7\n", []
    for n, part in enumerate(parts, 1):
        at.append(len(out))
        out += b"%d 0 obj\n" % n + part + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % start
    path.write_bytes(out)


def test_an_ordinary_pdf_is_read_whole(tmp_path):
    _pdf(tmp_path / "a.pdf", 5)
    pages, total, *_ = pdf_text.read(tmp_path / "a.pdf")
    assert len(pages) == total == 5 and all("abc" in p for p in pages)
    text, meta = _extract_text(tmp_path / "a.pdf", "pdf")
    assert meta["page_count"] == 5 and "stopped there" not in text


@pytest.mark.parametrize("limit", [{"SUSPECT": 2000, "MAX_RATIO": 1}, {"MAX_CHARS": 2000}, {"MAX_SECONDS": -1.0}])
def test_one_with_far_too_much_text_stops_and_says_so(tmp_path, monkeypatch, limit):
    for name, value in limit.items():
        monkeypatch.setattr(pdf_text, name, value)
    _pdf(tmp_path / "a.pdf", 300)
    pages, total, *_ = pdf_text.read(tmp_path / "a.pdf")
    assert total == 300 and len(pages) < 100
    if pages:
        text, meta = _extract_text((tmp_path / "a.pdf").read_bytes(), "pdf")
        assert meta["page_count"] == 300 and text.startswith(f"[Primnox read the first {len(pages)} of this PDF's 300 pages") and "abc" in text
        assert _file_text(tmp_path / "a.pdf").startswith("[Primnox read the first")
