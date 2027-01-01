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
from primnox2.context import images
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
    assert reader.asked == [[1, 2, 3, 4]]
    assert got.scanned == [2] and got.unread == [3, 5]              # the third and the last weren't reached, the fourth has no words
    assert got.pages[4].strip() == "Summer 2026"
    said = " ".join(got.notes())
    assert "read page 2 from pictures" in said and "[Not read: pages 3 and 5, which are pictures" in said


@pytest.mark.parametrize("numbers, total, said", [([1], 1, "its one page"), ([1, 2, 3], 3, "all 3 pages"), ([4], 9, "page 4"),
                                                  ([1, 2, 3, 7], 9, "pages 1-3 and 7"), (list(range(1, 60, 2)), 80, "18 more places")])
def test_pages_are_named_in_few_words(numbers, total, said):
    assert pdf_text._named(numbers, total).endswith(said)


@pytest.mark.parametrize("there, says, why", [(False, {}, "can read those only on Windows"), (True, {0: ""}, "found no words in them"),
                                              (True, {}, "the text reader of Windows, which Primnox reads them with, didn't work")])
def test_a_scan_that_cannot_be_read_is_called_that(tmp_path, monkeypatch, there, says, why):
    monkeypatch.setattr(ocr, "available", lambda: there)
    monkeypatch.setattr(ocr, "read_pages", lambda *a: says)
    # For a model that sees no pictures. One that does gets the page itself, and which one this was came from the tests run before.
    monkeypatch.setattr(images, "may_look", lambda *a: False)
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


def _pages(path, draw, count=1, size=(595, 842)):
    """A PDF whose pages `draw(canvas, number)` makes."""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=size)
    for n in range(count):
        draw(c, n)
        c.showPage()
    c.save()
    return path


def _image(*said, size=(620, 877)):
    from reportlab.lib.utils import ImageReader
    return ImageReader(_picture(list(said) or WORDS, size))


def test_a_stamped_scan_that_was_not_read_says_so(tmp_path, reader):
    """Only the stamps came, and nothing said that there was more (2026-12-30)."""
    path = _pages(tmp_path / "a.pdf", lambda c, n: (c.drawImage(_image(f"Page {n}"), 0, 0, 595, 842), c.drawString(40, 828, COURT)), 3)
    reader.says = {0: "\n".join(WORDS)}                             # and no time for the others
    got = pdf_text.read(path, scans=True)
    assert got.scanned == [1] and got.unread == [2, 3] and "Not read: pages 2-3" in got.notes()[-1]
    text, meta = assets._extract_text(path.read_bytes(), "pdf")     # an incognito chat has no file to read from
    assert "Not read: all 3 pages" in text and "scan" not in meta


def test_a_slide_deck_over_a_picture_is_no_scan(tmp_path, reader):
    def slide(c, n):
        c.drawImage(back, 0, 0, 960, 540)
        c.drawImage(_image("SHOP", size=(300, 200)), 600, 100, 300, 200)
        c.drawString(60, 460, f"Quarter {n + 1}: sales rose to {n * 13 + 100} thousand euros")
    back = _image(" ")
    path = _pages(tmp_path / "a.pdf", slide, 4, (960, 540))
    assert pdf_text.read(path, scans=True).pages[1].strip() == "Quarter 2: sales rose to 113 thousand euros" and reader.asked == []


def test_words_that_are_text_do_not_come_twice(tmp_path, reader):
    """A brochure's page, its caption and the sign in its photo: what the reader makes of the caption is left out."""
    said = "Our garden rooms are built from local oak and come with a ten year guarantee"
    path = _pages(tmp_path / "a.pdf", lambda c, n: (c.drawImage(_image("x"), 0, 282, 595, 560), c.drawString(40, 240, said)))
    reader.says = {0: "Our garden r0oms are built from local oak and c0me with a ten year guarantee\nOak and Stone Garden Rooms Ltd"}
    got = pdf_text.read(path, scans=True)
    assert got.pages[0].splitlines() == [said, "Oak and Stone Garden Rooms Ltd"] and got.shown == 0      # it is still a picture


def test_what_was_typed_into_a_form_is_read(tmp_path):
    from pypdf import PdfReader, PdfWriter
    from pypdf.annotations import FreeText
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "a.pdf"))
    c.drawString(60, 700, "Holiday request")
    form = c.acroForm
    form.textfield(name="who", tooltip="Name of the applicant", x=60, y=650)
    form.textfield(name="code", tooltip="Password", x=60, y=600, fieldFlags="password")
    form.checkbox(name="paid", tooltip="Paid leave", x=60, y=550, checked=True)
    form.checkbox(name="half", tooltip="Half days", x=60, y=500, checked=False)
    c.save()
    out = PdfWriter(clone_from=PdfReader(tmp_path / "a.pdf"))
    out.update_page_form_field_values(out.pages[0], {"who": "Marguerite Oduya", "code": "tulip99"})
    out.add_annotation(0, FreeText(text="3 May to 17 May", rect=(60, 400, 300, 420)))
    out.write(tmp_path / "b.pdf")
    page = pdf_text.read(tmp_path / "b.pdf").pages[0]
    assert "Holiday request" in page and "Name of the applicant: Marguerite Oduya" in page and "Paid leave: ticked" in page
    assert "Written on the page: 3 May to 17 May" in page and "Half" not in page and "tulip99" not in page


def test_a_broken_page_does_not_lose_the_others(tmp_path, reader):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, StreamObject
    out = PdfWriter(clone_from=PdfReader(_pdf(tmp_path / "a.pdf", ["The first page", "The second page", "The third page"])))
    bad = StreamObject()
    bad.set_data(b"BT (The second page) Tj ET")
    bad[NameObject("/Filter")] = NameObject("/Unheard")
    out.pages[1][NameObject("/Contents")] = out._add_object(bad)
    out.write(tmp_path / "b.pdf")
    text, meta = assets._extract_text(tmp_path / "b.pdf", "pdf")
    assert "The first page" in text and "The third page" in text and "Not read: page 2" in text and "damaged" not in meta
    reader.says = {1: "The second page"}
    assert "The second page" in assets._extract_text(tmp_path / "b.pdf", "pdf")[0]


def test_letters_that_are_none(tmp_path, reader, monkeypatch):
    """Half of an emoji can't be saved, and failed the message; a font without a table of its letters gives control signs."""
    from pypdf import PageObject
    said = ["party \ud83c", "\x06\x18\x08\x01\x05 \x07a\x02", "\uf0b7 A list with a bullet from a symbol font"]
    path = _pdf(tmp_path / "a.pdf", ["one", "two", "three"])
    monkeypatch.setattr(PageObject, "extract_text", lambda self, *a, **k: said[self.page_number])
    got = pdf_text.read(path, scans=True)
    "\n".join(got.pages).encode()
    assert got.pages[0].startswith("party") and got.pages[1] == "" and got.unread == [2] and reader.asked == [[1]]
    assert got.pages[2].strip() == "A list with a bullet from a symbol font"


def test_an_empty_file_is_no_scan(tmp_path, reader):
    text, meta = assets._extract_text(_pages(tmp_path / "a.pdf", lambda c, n: None), "pdf")
    assert text is None and assets.why_no_text(meta).startswith("empty") and reader.asked == []


def test_the_rest_of_a_long_scan_is_read_afterwards(tmp_path, reader, monkeypatch):
    seconds = []

    def reads(path, numbers, limit):
        seconds.append(limit)
        return {n: f"Clause {n + 1} of the contract, in full" for n in numbers[:None if limit > 100 else 2]}
    monkeypatch.setattr(ocr, "read_pages", reads)
    path = _pages(tmp_path / "a.pdf", lambda c, n: c.drawImage(_image(f"Contract {n}"), 0, 0, 595, 842), 5)
    asset = _kept(path, "contract.pdf")
    wait_until(lambda: "Clause 5" in assets.get(asset["id"])["extracted_text"] and assets.get(asset["id"])["metadata"].get("looked_long"),
               what="the rest of the scan")
    assert "Not read" not in assets.get(asset["id"])["extracted_text"] and seconds == [pdf_text.SCAN_SECONDS, assets.OLD_SCAN_SECONDS]
    assert assets.read_old_scans() == 0


def test_a_file_that_is_one_line_is_read_in_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(files, "resolve", lambda path: (tmp_path / path, None))
    monkeypatch.setattr(files, "shown", lambda path: path.name)
    (tmp_path / "data.txt").write_text("a" * 60_000 + " the end")
    first = files._read_file({"path": "data.txt"}, None)["output"]
    assert '"start_line": 4' in first and "the end" in files._read_file({"path": "data.txt", "start_line": 4}, None)["output"]


def test_a_search_says_which_files_it_could_not_look_into(tmp_path, monkeypatch, reader):
    monkeypatch.setattr(files, "resolve", lambda path: (tmp_path, None))
    monkeypatch.setattr(files, "shown", lambda path: path.name)
    _pdf(tmp_path / "scan.pdf", [_picture()])
    said = files._search_files({"text": "rupees", "path": "x"}, None)["output"]
    assert "Not searched: 1 PDF without text" in said and reader.asked == []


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


def test_what_stands_beside_each_other_is_one_line_but_not_two_columns_of_text():
    receipt = [f"20 {y} 300 {y + 30} {n} x seeds" for n, y in ((1, 100), (2, 150))] + ["30 200 180 230 TOTAL", "700 104 780 132 1.15", "702 149 780 181 2.25",
                                                                                      "700 201 790 229 3.40"]
    assert ocr._laid_out("\n".join(receipt)) == "1 x seeds   1.15\n2 x seeds   2.25\nTOTAL   3.40"
    lower = [f"100 {200 + y} 900 {230 + y} left {y}" for y in range(0, 300, 50)] + [f"1000 {220 + y} 1800 {250 + y} right {y}" for y in range(0, 300, 50)]
    assert [x.split()[0] for x in ocr._laid_out("\n".join(lower)).splitlines()] == ["left"] * 6 + ["right"] * 6
    left = [f"20 {y} 480 {y + 30} the left side goes on {y}" for y in range(100, 600, 50)]
    right = [f"520 {y} 980 {y + 30} the right side goes on {y}" for y in range(100, 600, 50)]
    assert ocr._laid_out("\n".join(left + right)).splitlines()[:2] == ["the left side goes on 100", "the left side goes on 150"]
    assert ocr._laid_out("") == ""


def test_chinese_and_japanese_come_without_a_space_after_each_character():
    said = lambda text: ocr._laid_out("0 0 9 9 " + text)          # noqa: E731
    assert said("\u8bf7 \u5728 3 \u6708 15 \u65e5 \u524d \u4ed8 \u6b3e \u3002 Thank you") == "\u8bf7\u5728 3 \u6708 15 \u65e5\u524d\u4ed8\u6b3e\u3002 Thank you"
    assert said("\ud68c\uc758 \ub294 at ten") == "\ud68c\uc758 \ub294 at ten"               # Korean puts spaces between words


def test_changing_a_scan_says_what_can_be_done(tmp_path):
    says = doc_changes.Change(str(_pdf(tmp_path / "a.pdf", [_picture()]))).show()
    assert "is a scan" in says and "read_asset" in says and "Never guess" in says and "[picture 1]" in says


def test_what_the_reader_prints_is_put_to_its_pages(tmp_path, monkeypatch):
    ran = {}

    def run(command, env, **_):
        ran.update(env)
        return SimpleNamespace(returncode=0, stdout="\ufeff\f0\r\n10 10 90 30 Invoice 2041\r\n10 50 60 70 Total\r\n\f4\r\n\f5\r\n1 2 3 4 End\r\n".encode(), stderr=b"page 4: bad")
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


LETTER = """Green Hill Garden Club, 4 Mill Lane, Harrow
Dear Mr Okafor,
thank you for your letter of 3 January. Your plot is number 17, next to
the water tap. The yearly fee is 84.50 euros, due on 15 March 2027.
Please bring your own tools, and close the gate when you leave.""".splitlines()


@windows
def test_windows_reads_pages_that_were_put_in_wrong(tmp_path):
    page = _picture(LETTER, (1768, 2500))
    turned = [page, page.rotate(180), page.rotate(90, expand=True), page.rotate(-90, expand=True), page.rotate(3, fillcolor="white"),
              _picture(["Invoice 2041"]).rotate(180)]
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "a.pdf"))
    for image in turned:
        size = (595, 842) if image.height > image.width else (842, 595)
        c.setPageSize(size)
        c.drawImage(ImageReader(image), 0, 0, *size)
        c.showPage()
    c.save()
    got = pdf_text.read(tmp_path / "a.pdf", scans=True)
    for n, said in enumerate(got.pages[:5]):
        assert "The yearly fee is 84.50 euros" in said and said.startswith("Green Hill"), (n, got.pages)
    assert got.pages[5] == "Invoice 2041"
    page.rotate(90, expand=True).save(tmp_path / "photo.png")
    assert "The yearly fee is 84.50 euros" in ocr.read_text(tmp_path / "photo.png")


@windows
def test_windows_keeps_a_price_with_its_item_on_a_long_receipt(tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", (700, 5000), "white")
    draw, font = ImageDraw.Draw(image), ImageFont.load_default(40)
    for n in range(1, 51):
        draw.text((30, n * 90), f"{n} x seed packet", font=font, fill="black")
        draw.text((560, n * 90), f"{n}.{n % 9 + 1}5", font=font, fill="black")
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "a.pdf"), pagesize=(227, 1621))
    c.drawImage(ImageReader(image), 0, 0, 227, 1621)
    c.save()
    image.save(tmp_path / "photo.png")
    for said in (pdf_text.read(tmp_path / "a.pdf", scans=True).pages[0], ocr.read_text(tmp_path / "photo.png")):
        rows = [" ".join(row.split()) for row in said.splitlines()]
        right = sum(f"{n} x seed packet {n}.{n % 9 + 1}5" in rows for n in range(1, 51))
        assert right > 40, said


@windows
def test_windows_stops_in_time_and_a_broken_file_is_no_error(tmp_path):
    import time
    from PIL import Image, ImageDraw, ImageFont
    full = Image.new("RGB", (1768, 2500), "white")
    draw, font = ImageDraw.Draw(full), ImageFont.load_default(36)
    for n in range(45):
        draw.text((110, 120 + n * 50), LETTER[n % 4 + 1].replace("letter", "rupees"), font=font, fill="black")
    path = _pdf(tmp_path / "a.pdf", [full] * 40)
    start = time.monotonic()
    all_of_them = ocr.read_pages(path, list(range(40)), 90)
    took = time.monotonic() - start
    import warnings
    warnings.warn(f"TIMED 40 full pages in {took:.1f} s", stacklevel=1)
    assert took < 60, f"40 pages took {took:.0f} s, and SCAN_SECONDS is meant to be enough for most scans"
    assert len(all_of_them) == 40 and all("rupees" in t for t in all_of_them.values())
    assert 0 < len(ocr.read_pages(path, list(range(40)), 1)) < 40
    (tmp_path / "b.pdf").write_bytes(b"%PDF-1.7 not one")
    assert ocr.read_pages(tmp_path / "b.pdf", [0], 30) == {}
