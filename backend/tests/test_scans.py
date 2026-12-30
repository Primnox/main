"""A scanned page reaches the model as the words on it, read on this computer; where that can't be done, it is told so.

Until 2026-12-30 a scan was "needs OCR", the help promised a new document with its words, and the model was told to write one."""
from __future__ import annotations

import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from conftest import wait_until

from primnox2.artifacts import review
from primnox2.assets import ocr, pdf_text
from primnox2.assets import service as assets
from primnox2.context import service as context
from primnox2.sandbox import doc_changes
from primnox2.storage import db
from primnox2.tools import files
from primnox2.tools.builtins import _read_asset

WORDS = ["Invoice 2041", "Total: 4,250 rupees", "Due on 15 January 2027"]


def _picture(lines=WORDS, size=(1240, 1754)):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", size, "white")
    draw, font = ImageDraw.Draw(image), ImageFont.load_default(44)
    for i, line in enumerate(lines):
        draw.text((110, 150 + i * 90), line, font=font, fill="black")
    return image


def _pdf(path, pages):
    """One page for each: a picture fills it, a string is written on it, (string, picture) is a photo under a title."""
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    for page in pages:
        text, image = page if isinstance(page, tuple) else (page, None) if isinstance(page, str) else ("", page)
        if image is not None:
            c.drawImage(ImageReader(image), 0, 0, 595, 842 if not text else 500)
        c.drawString(60, 780, text)
        c.showPage()
    c.save()
    return path


@pytest.fixture
def reader(monkeypatch):
    """The recogniser of Windows, played: what it says for each page, and what it was asked for."""
    here = SimpleNamespace(says={}, asked=[])

    def read_pages(path, numbers, seconds):
        here.asked.append(list(numbers))
        return {n: here.says[n] for n in numbers if n in here.says}
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "read_pages", read_pages)
    return here


def _kept(path, name="scan.pdf"):
    """The file in the Library, read."""
    asset = assets.ingest_bytes(path.read_bytes(), name)
    wait_until(lambda: assets.get(asset["id"])["status"] != "ingesting", what="the file to be read")
    return assets.get(asset["id"])


def test_a_scan_is_read_and_says_that_it_was(tmp_path, reader):
    reader.says = {0: "\n".join(WORDS), 1: "Thank you for your order"}
    text, meta = assets._extract_text(_pdf(tmp_path / "a.pdf", [_picture(), _picture(["Thank you"])]), "pdf")
    assert "Total: 4,250 rupees" in text and "Thank you for your order" in text
    assert text.startswith("[Scanned: Primnox read all 2 pages from pictures") and "can be wrong" in text.splitlines()[0]
    assert meta["ocr"] is True and meta["page_count"] == 2 and "ocr_required" not in meta


def test_a_file_with_text_is_not_read_as_a_picture(tmp_path, reader):
    _pdf(tmp_path / "a.pdf", ["The budget for 2027 is open to everybody who works here.", " ", ("The shop", _picture()), "17"])
    text, meta = assets._extract_text(tmp_path / "a.pdf", "pdf")
    assert reader.asked == [] and "[" not in text and "ocr" not in meta


def test_only_the_scanned_pages_are_read(tmp_path, reader):
    reader.says = {1: "\n".join(WORDS), 3: ""}
    got = pdf_text.read(_pdf(tmp_path / "a.pdf", ["The budget for 2027 is open to everybody who works here.", _picture(), _picture(), _picture([]),
                                                  ("Summer 2026", _picture(["SHOP"]))]), scans=True)
    assert reader.asked == [[1, 2, 3]]                              # the last is a title over a photo
    assert got.scanned == [2] and got.unread == [3]                 # the third wasn't reached, the fourth has no words
    assert got.pages[4].strip() == "Summer 2026"
    said = " ".join(got.notes())
    assert "read page 2 from pictures" in said and "[Not read: page 3, which is a picture" in said


@pytest.mark.parametrize("numbers, total, said", [([1], 1, "its one page"), ([1, 2, 3], 3, "all 3 pages"), ([4], 9, "page 4"),
                                                  ([1, 2, 3, 7], 9, "pages 1-3 and 7"), (list(range(1, 60, 2)), 80, "18 more places")])
def test_pages_are_named_in_few_words(numbers, total, said):
    assert pdf_text._named(numbers, total).endswith(said)


@pytest.mark.parametrize("there, says, why", [(False, {}, "can read those only on Windows"), (True, {0: ""}, "found no words in them"),
                                              (True, {}, "the text reader of Windows, which Primnox reads them with, didn't work")])
def test_a_scan_that_cannot_be_read_is_called_that(tmp_path, monkeypatch, there, says, why):
    monkeypatch.setattr(ocr, "available", lambda: there)
    monkeypatch.setattr(ocr, "read_pages", lambda *a: says)
    asset = _kept(_pdf(tmp_path / "a.pdf", [_picture()]), f"letter-{len(why)}.pdf")
    block, *_ = context._render_assets([asset], 1000)
    told = _read_asset({"asset_id": asset["id"]}, SimpleNamespace(conversation_id=None, turn_id=None, should_cancel=lambda: False))
    for words in (block, told["output"]):
        assert "a scan" in words and why in words and "don't guess" in words and "OCR" not in words
    db.connect().execute("DELETE FROM assets WHERE id=?", (asset["id"],))


def test_what_an_incognito_chat_opens_is_not_written_for_the_reader(tmp_path, reader):
    data = _pdf(tmp_path / "a.pdf", [_picture()]).read_bytes()
    assert assets.text_without_keeping(data, "a.pdf") == "" and reader.asked == []


def test_a_scan_in_a_folder_is_read_when_asked_for_and_once(tmp_path, reader, monkeypatch):
    monkeypatch.setattr(files, "resolve", lambda path: (tmp_path / path, None))
    monkeypatch.setattr(files, "shown", lambda path: path.name)
    reader.says = {0: "\n".join(WORDS)}
    _pdf(tmp_path / "a.pdf", [_picture()])
    assert "0 match" in files._search_files({"path": ".", "text": "rupees"}, None)["output"] and reader.asked == []
    assert "4,250 rupees" in files._read_file({"path": "a.pdf"}, None)["output"]
    assert "2041" in files._read_file({"path": "a.pdf", "start_line": 2}, None)["output"]
    assert "1 match" in files._search_files({"path": "a.pdf", "text": "rupees"}, None)["output"]
    assert reader.asked == [[0]]
    files._scans.clear()


def test_scans_from_before_are_read_once(tmp_path, reader, monkeypatch):
    monkeypatch.setattr(ocr, "available", lambda: False)
    old, blank = _kept(_pdf(tmp_path / "a.pdf", [_picture()]), "old.pdf"), _kept(_pdf(tmp_path / "b.pdf", [_picture([])]), "blank.pdf")
    db.connect().execute("UPDATE assets SET metadata=? WHERE id=?", (json.dumps({"page_count": 1, "ocr_required": True}), old["id"]))
    reader.asked.clear()
    assert assets.read_old_scans() == 0 and reader.asked == []
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(ocr, "read_pages", lambda path, *a: reader.asked.append(1) or {0: "\n".join(WORDS) if str(path) == old["path"] else ""})
    assert assets.read_old_scans() == 1 and len(reader.asked) == 2
    assert "4,250 rupees" in assets.get(old["id"])["extracted_text"] and assets.get(old["id"])["status"] == "ready"
    assert assets.read_old_scans() == 0 and len(reader.asked) == 2          # the empty one was looked at too
    for a in (old, blank):
        db.connect().execute("DELETE FROM asset_chunks WHERE asset_id=?", (a["id"],))
        db.connect().execute("DELETE FROM assets WHERE id=?", (a["id"],))


def test_a_new_document_made_from_a_scan_is_not_missing_its_pictures(tmp_path, reader, monkeypatch):
    from primnox2.assets import versions
    reader.says = {0: "\n".join(WORDS)}
    asset = _kept(_pdf(tmp_path / "a.pdf", [_picture(), ("The shop in the summer of 2026, seen from the other side of the road", _picture())]), "scan-and-photo.pdf")
    assert asset["metadata"]["pictures"] == 1           # the photo; the scanned page is no picture in the document
    scan = _kept(_pdf(tmp_path / "b.pdf", [_picture()]), "scan-alone.pdf")
    monkeypatch.setattr(versions, "chat_files", lambda *a, **k: {"scan-alone.pdf": {**scan, "given": True}})
    monkeypatch.setattr(assets, "for_turn", lambda turn: [scan])
    _pdf(tmp_path / "new.pdf", ["Invoice 2041"])
    assert review._pictures_lost(str(tmp_path), ["new.pdf"], {}, "turn", "chat") == []


COURT = "Case 1:20-cv-01234-ABC   Document 12   Filed 03/04/21   Page 3 of 20"


def test_a_scan_with_a_stamp_over_it_is_read_and_keeps_the_stamp(tmp_path, reader):
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "a.pdf"), pagesize=(595, 842))
    for n in range(4):                                          # in four strips, as some scanners send it
        c.drawImage(ImageReader(_picture().crop((0, n * 438, 1240, (n + 1) * 438))), 20, 816 - (n + 1) * 198, 555, 198)
    c.drawString(40, 828, COURT)
    c.save()
    reader.says = {0: COURT + "\n" + "\n".join(WORDS)}
    got = pdf_text.read(tmp_path / "a.pdf", scans=True)
    assert got.scanned == [1] and got.pages[0].startswith("Case 1:20-cv-01234-ABC") and "4,250 rupees" in got.pages[0]


def test_words_saved_as_shapes_are_read_too(tmp_path, reader):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "a.pdf"))
    path = c.beginPath()
    for x in range(60, 400, 12):
        path.rect(x, 700, 6, 14)
    c.drawPath(path, fill=1)
    c.save()
    reader.says = {0: "Open day on Saturday"}
    text, meta = assets._extract_text(tmp_path / "a.pdf", "pdf")
    assert "Open day on Saturday" in text and meta["ocr"] is True


def test_a_photo_with_a_sign_on_it_is_still_a_picture_in_the_document(tmp_path, reader):
    reader.says = {1: "STOP"}
    asset = _kept(_pdf(tmp_path / "a.pdf", ["The crossing by the school, seen from the road, in May.", _picture(["STOP"])]), "crossing.pdf")
    assert "STOP" in asset["extracted_text"] and asset["metadata"]["pictures"] == 1


def test_a_locked_file_is_called_locked(tmp_path, monkeypatch):
    from pypdf import PdfReader, PdfWriter
    out = PdfWriter(clone_from=PdfReader(_pdf(tmp_path / "a.pdf", ["Budget"])))
    out.encrypt("secret", "other", algorithm="AES-256")
    out.write(tmp_path / "locked.pdf")
    text, meta = assets._extract_text(tmp_path / "locked.pdf", "pdf")
    assert text is None and "locked with a password" in assets.why_no_text(meta)
    monkeypatch.setattr(files, "resolve", lambda path: (tmp_path / path, None))
    monkeypatch.setattr(files, "shown", lambda path: path.name)
    assert "locked with a password" in files._read_file({"path": "locked.pdf"}, None)["output"]


def test_a_file_a_tool_has_just_fetched_is_waited_for(tmp_path, reader, monkeypatch):
    import threading
    go = threading.Event()
    monkeypatch.setattr(ocr, "read_pages", lambda *a: go.wait(20) and {0: "\n".join(WORDS)})
    asset = assets.ingest_bytes(_pdf(tmp_path / "a.pdf", [_picture()]).read_bytes(), "fetched.pdf")
    threading.Timer(1.0, go.set).start()
    ctx = SimpleNamespace(conversation_id=None, turn_id=None, should_cancel=lambda: False)
    assert "4,250 rupees" in _read_asset({"asset_id": asset["id"]}, ctx)["output"]


def test_many_scans_are_waited_for_as_long_as_they_get_done(monkeypatch):
    from primnox2.kernel import scheduler
    left = [["a", "b", "c"]] * 4 + [["b", "c"]] * 4 + [["c"]] * 4 + [[]]        # each takes 0.8 s, and one may take 1
    fake = SimpleNamespace(pending_for_turn=lambda turn: left.pop(0) if len(left) > 1 else left[0], failed_for_turn=lambda turn: [])
    monkeypatch.setattr(scheduler, "ASSET_WAIT_S", 1.0)
    monkeypatch.setattr(scheduler.turns, "set_status", lambda *a, **k: None)
    here = SimpleNamespace(_fail_on_broken_assets=lambda *a: False, _cancelled=lambda job: False)
    assert scheduler.Scheduler._await_assets(here, {"id": "job"}, "turn", "chat", fake) is True


def test_a_course_forgets_that_an_old_scan_said_nothing(tmp_path, reader, monkeypatch):
    from primnox2.study import material
    asset = _kept(_pdf(tmp_path / "a.pdf", [_picture()]), "lecture.pdf")            # the reader has no answer yet
    assert asset["metadata"]["scan"] == "failed" and material.pages(asset["id"]) == [(1, "")]
    reader.says = {0: "\n".join(WORDS)}
    assert assets.read_old_scans() >= 1
    assert "4,250 rupees" in material.pages(asset["id"])[0][1]


def test_chinese_and_japanese_come_without_a_space_after_each_character():
    assert ocr._joined("\u8bf7 \u5728 3 \u6708 15 \u65e5 \u524d \u4ed8 \u6b3e \u3002 Thank you") == "\u8bf7\u5728 3 \u6708 15 \u65e5\u524d\u4ed8\u6b3e\u3002 Thank you"
    assert ocr._joined("\ud68c\uc758 \ub294 at ten") == "\ud68c\uc758 \ub294 at ten"               # Korean puts spaces between words


def test_changing_a_scan_says_what_can_be_done(tmp_path):
    says = doc_changes.Change(str(_pdf(tmp_path / "a.pdf", [_picture()]))).show()
    assert "is a scan" in says and "read_asset" in says and "Never guess" in says and "[picture 1]" in says


def test_what_the_reader_prints_is_put_to_its_pages(tmp_path, monkeypatch):
    ran = {}

    def run(command, env, **_):
        ran.update(env)
        return SimpleNamespace(returncode=0, stdout="\ufeff\f0\r\nInvoice 2041\r\nTotal\r\n\f4\r\n\f5\r\nEnd\r\n".encode(), stderr=b"page 4: bad")
    monkeypatch.setattr(ocr, "available", lambda: True)
    monkeypatch.setattr(subprocess, "run", run)
    assert ocr.read_pages(tmp_path / "a.pdf", [0, 4, 5, 6], 30) == {0: "Invoice 2041\nTotal", 4: "", 5: "End"}
    assert ran["PRIMNOX_OCR_PAGES"] == "0,4,5,6" and ran["PRIMNOX_OCR_SECONDS"] == "30"


windows = pytest.mark.skipif(not ocr.available(), reason="uses the recogniser built into Windows")


@windows
def test_windows_reads_a_scan_however_it_was_made(tmp_path):
    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    page = _picture()
    c = canvas.Canvas(str(tmp_path / "a.pdf"), pagesize=(595, 842))
    c.drawImage(ImageReader(page), 0, 0, 595, 842)
    c.showPage()
    for n in range(4):                                          # a scanner that sends a page in strips
        c.drawImage(ImageReader(page.crop((0, n * 438, 1240, (n + 1) * 438))), 0, 842 - (n + 1) * 210.5, 595, 210.5)
    c.showPage()
    c.setPageSize((842, 595))                                   # one put in sideways, and turned by the page
    c.drawImage(ImageReader(page.rotate(90, expand=True)), 0, 0, 842, 595)
    c.showPage()
    c.setPageSize((595, 842))
    c.drawImage(ImageReader(page.convert("1")), 0, 0, 595, 842)     # black and white only
    c.showPage()
    c.showPage()                                                # an empty back
    c.save()
    out = PdfWriter(clone_from=PdfReader(tmp_path / "a.pdf"))
    out.pages[2].rotate(90)
    out.write(tmp_path / "b.pdf")
    stored = tmp_path / "stored-without-an-extension"
    shutil.copy(tmp_path / "b.pdf", stored)
    text, meta = assets._extract_text(stored, "pdf")
    got = pdf_text.read(stored, scans=True)
    assert got.scanned == [1, 2, 3, 4] and not got.unread, (text, meta)
    for said in got.pages[:4]:
        assert "4,250 rupees" in said and "January 2027" in said, got.pages
    assert meta["ocr"] is True


@windows
def test_windows_stops_in_time_and_a_broken_file_is_no_error(tmp_path):
    import time
    path = _pdf(tmp_path / "a.pdf", [_picture()] * 40)
    start = time.monotonic()
    all_of_them = ocr.read_pages(path, list(range(40)), 90)
    took = time.monotonic() - start
    assert took < 45, f"40 pages took {took:.0f} s, and SCAN_SECONDS is meant to be enough for most scans"
    assert len(all_of_them) == 40 and all("rupees" in t for t in all_of_them.values())
    assert 0 < len(ocr.read_pages(path, list(range(40)), 1)) < 40
    (tmp_path / "b.pdf").write_bytes(b"%PDF-1.7 not one")
    assert ocr.read_pages(tmp_path / "b.pdf", [0], 30) == {}
