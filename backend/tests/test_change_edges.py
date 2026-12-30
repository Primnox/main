"""Documents as people have them: page numbers, forms, notes, links, letterheads, layers. Each of these was changed wrongly, and called
done, when edge cases were looked for (2026-12-30)."""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import docx
import pypdf
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject as N, NumberObject, StreamObject, TextStringObject
from reportlab.pdfgen import canvas

from primnox2.sandbox import doc_changes

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS = nsdecls("w") + (' xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:v="urn:schemas-microsoft-com:vml"'
                     ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def R(text: str, look: str = "") -> str:
    return f'<w:r><w:rPr>{look}</w:rPr><w:t xml:space="preserve">{text}</w:t></w:r>'


def F(code: str, shows: str) -> str:
    mark = '<w:r><w:fldChar w:fldCharType="{}"/></w:r>'.format
    return mark("begin") + f'<w:r><w:instrText xml:space="preserve"> {code} </w:instrText></w:r>' + mark("separate") + R(shows) + mark("end")


def P(*inside: str, shape: str = ""):
    return parse_xml(f"<w:p {NS}><w:pPr>{shape}</w:pPr>{''.join(inside)}</w:p>")


def word(*paragraphs, name: str = "a.docx", footer=None, header=None) -> str:
    d = docx.Document()
    for p in paragraphs:
        d.element.body.insert(len(d.element.body) - 1, p)
    for where, p in (("footer", footer), ("header", header)):
        if p is not None:
            getattr(d.sections[0], where)._element.append(p)
    d.save(name)
    return name


def part(name: str, wanted: str) -> str:
    with zipfile.ZipFile(name) as z:
        return "".join(z.read(n).decode() for n in z.namelist() if re.fullmatch(wanted, n))


def said(name: str) -> list[str]:
    return [p.text for p in docx.Document(name).paragraphs]


# ── Word ─────────────────────────────────────────────────────────────────────
def test_a_page_number_stays_one_and_isnt_doubled():
    """"Page 1" put into German said "Seite 11", and "Seite 12" on the second page."""
    word(P(R("Figure "), F("SEQ Figure", "1"), R(": The site")), P(R("Text")), footer=P(R("Page "), F("PAGE", "1"), R(" of "), F("NUMPAGES", "3")))
    c = doc_changes.Change("a.docx")
    c.write("The site", "Abbildung 1: Das Gelände").write("Page", "Seite 1 von 3")
    c.save()
    foot = part("a.docx", r"word/footer1\.xml")
    assert re.sub(r"<[^>]+>", "", foot).split() == ["Seite", "PAGE", "1", "von", "NUMPAGES", "3"] and foot.count("fldChar ") == 6
    assert "SEQ Figure" in part("a.docx", r"word/document\.xml") and doc_changes.Change("a.docx").show("Abb").startswith("1  Abbildung 1: Das Gelände")
    c = doc_changes.Change("a.docx")
    c.write("Seite", "Vertraulich")                                    # the number isn't wanted any more
    c.save()
    foot = part("a.docx", r"word/footer1\.xml")
    assert re.sub(r"<[^>]+>", "", foot).strip() == "Vertraulich" and "fldChar" not in foot


def test_what_was_filled_in_stays_filled_in():
    """Tied to the file's title, to today's date or to a tick, each of these said the old thing again when Word opened the file."""
    box = ('<w:sdt><w:sdtPr>{}</w:sdtPr><w:sdtContent>{}</w:sdtContent></w:sdt>').format
    word(P(box('<w:dataBinding w:xpath="/title" w:storeItemID="{1}"/><w:text/>', R("Offer 2026"))),
         P(R("Name: "), box("<w:showingPlcHdr/><w:text/>", R("Click here to enter text.", '<w:rStyle w:val="PlaceholderText"/>'))),
         P(box('<w14:checkbox><w14:checked w14:val="0"/><w14:checkedState w14:val="2612"/></w14:checkbox>', R("☐")), R(" I agree")),
         P(R("London, "), F('DATE \\@ "d MMMM yyyy"', "3 May 2026")))
    c = doc_changes.Change("a.docx")
    c.replace("2026", "2027").write("Name", "Name: Ann Lee").write("agree", "☒ I agree").write("London", "London, 9 June 2027")
    c.save()
    xml = part("a.docx", r"word/document\.xml")
    assert not any(x in xml for x in ("dataBinding", "showingPlcHdr", "PlaceholderText", " DATE ", "fldChar")) and 'checked w14:val="1"' in xml
    assert [t for t in said("a.docx") if "London" in t] == ["London, 9 June 2027"]


def test_a_page_break_and_a_lines_end_stay():
    word(P(R("Chapter one ends."), '<w:r><w:br w:type="page"/></w:r>'), P(R("Road 1"), "<w:r><w:br/></w:r>", R("London")))
    c = doc_changes.Change("a.docx")
    assert "2  Road 1 / London" in c.show()
    c.write(1, "Das Kapitel endet.").write(2, "Weg 2 / Bonn")
    c.save()
    assert part("a.docx", r"word/document\.xml").count('w:type="page"') == 1 and "Weg 2\nBonn" in said("a.docx")


def test_links_go_where_their_words_say_and_new_words_dont_join_them():
    d = docx.Document()
    rid = lambda p: p.relate_to("https://www.old.com", docx.opc.constants.RELATIONSHIP_TYPE.HYPERLINK, is_external=True)      # noqa: E731
    head = d.sections[0].header
    link = '<w:hyperlink r:id="{}">' + R("www.old.com", '<w:color w:val="0000FF"/>') + "</w:hyperlink>"
    cell = head.add_table(1, 1, Cm(5)).cell(0, 0)
    cell._tc.append(P(link.format(rid(head.part))))
    d.element.body.insert(0, P(R("Web: "), link.format(rid(d.part))))
    d.element.body.insert(1, P(F('HYPERLINK "mailto:old@x.com"', "old@x.com")))
    d.save("a.docx")
    c = doc_changes.Change("a.docx")
    c.write("Web", "Web: www.old.com or call 020 7946 0000")
    c.save()
    d = docx.Document("a.docx")
    assert [h.text for p in d.paragraphs for h in p.hyperlinks] == ["www.old.com"] and "Web: www.old.com or call 020 7946 0000" in said("a.docx")
    c = doc_changes.Change("a.docx")
    c.replace("www.old.com", "www.new.com").replace("old@x.com", "new@x.com")
    c.save()
    rels = part("a.docx", r"word/_rels/(document|header1)\.xml\.rels")
    assert rels.count("https://www.new.com") == 2 and 'HYPERLINK "mailto:new@x.com"' in part("a.docx", r"word/document\.xml")
    c = doc_changes.Change("a.docx")
    c.write("Web", "Please ring us on 020 7946 0000")
    c.save()
    assert not any(h.text for p in docx.Document("a.docx").paragraphs for h in p.hyperlinks)


@pytest.mark.parametrize("text, old, new, says", [
    ("Rent 400 and 1,400 and 400.50 euros", "400", "500", "Rent 500 and 1,400 and 400.50 euros"),
    ("From 1 May to 21 May, Mayor May", "May", "June", "From 1 June to 21 June, Mayor June"),
    ("Dear Mr. Smith", "Mr. ", "Dr. ", "Dear Dr. Smith"), ("the big red house", "big ", "", "the red house"),
    ("Mietvertrag", "vertrag", "wagen", "Mietwagen"), ("東京都に住む", "東京", "大阪", "大阪都に住む")])
def test_a_word_is_changed_where_it_is_one(text, old, new, says):
    word(P(R(text)))
    c = doc_changes.Change("a.docx")
    c.replace(old, new)
    out = c.save()
    assert says in said("a.docx"), said("a.docx")
    assert ("Left as they are" in out) == any(x in says for x in ("1,400", "Mayor")), out


def test_a_whole_document_is_put_into_chinese():
    lines = ["The Contractor shall indemnify the Client against all claims, damages and losses arising out of the services.",
             "Neither party may assign this agreement without the prior written consent of the other party."]
    word(*(P(R(t)) for t in lines))
    c = doc_changes.Change("a.docx")
    c.write(1, "承包商应就因履行服务而产生的一切索赔、损害和损失向客户作出赔偿。").write(2, "未经另一方事先书面同意，任何一方均不得转让本协议。")
    assert "2 changes" in c.save()
    word(*(P(R(t)) for t in lines))
    c = doc_changes.Change("a.docx")
    c.write(1, "承").write(2, "未")
    with pytest.raises(ValueError, match="Most of the words"):
        c.save()


def _notes(name: str, xml: str) -> None:
    """Puts footnotes into a file, which python-docx has no way for."""
    with zipfile.ZipFile(name) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    parts["word/footnotes.xml"] = f"<w:footnotes {NS}>{xml}</w:footnotes>".encode()
    parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(b"</Types>", b'<Override PartName="/word/footnotes.xml" ContentType="application/'
                                                                        b'vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"/></Types>')
    rels = "word/_rels/document.xml.rels"
    parts[rels] = parts[rels].replace(b"</Relationships>", b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                                      b'relationships/footnotes" Target="footnotes.xml"/></Relationships>')
    with zipfile.ZipFile(name, "w") as z:
        for n, data in parts.items():
            z.writestr(n, data)


def test_everywhere_means_footnotes_and_watermarks_too():
    word(P(R("ACME sells tools.")), header=P('<w:r><w:pict><v:shape><v:textpath string="ACME DRAFT"/></v:shape></w:pict></w:r>'))
    _notes("a.docx", f'<w:footnote w:id="2"><w:p>{R("ACME is registered in Leeds.")}</w:p></w:footnote>')
    c = doc_changes.Change("a.docx")
    assert "ACME is registered in Leeds.   (in a footnote)" in c.show()
    assert "3 changes" in c.replace("ACME", "Beta").save()
    assert "Beta is registered" in part("a.docx", r"word/footnotes\.xml") and 'string="Beta DRAFT"' in part("a.docx", r"word/header1\.xml")


def test_words_that_cant_be_reached_are_named():
    d = docx.Document()
    p = d.add_paragraph("ACME sells tools.")
    d.add_comment(p.runs, text="Is ACME right?", author="Ann")
    d.save("a.docx")
    assert "Still there: 'ACME' in a comment" in doc_changes.Change("a.docx").replace("ACME", "Beta").save()


def _picture(name: str, size=(400, 300), color="red", **more) -> str:
    Image.new("RGB", size, color).save(name, **more)
    return name


def test_pictures_keep_their_numbers_when_a_line_goes():
    d = docx.Document()
    for n, color in enumerate(("red", "green", "blue"), 1):
        d.add_paragraph(f"Photo {n}: ").add_run().add_picture(_picture(f"{n}.png", color=color), width=Cm(5))
    d.save("a.docx")
    c = doc_changes.Change("a.docx")
    c.remove("Photo 1").picture(2, _picture("new.png", color="black"))
    assert "pictures: 2 (it had 3)" in c.save()
    seen = [Image.open(io.BytesIO(data)).convert("RGB").getpixel((5, 5)) for data, _ in doc_changes.Change("a.docx")._picture_files()]
    assert seen == [(0, 0, 0), (0, 0, 255)]
    c = doc_changes.Change("a.docx")
    c.remove("Photo 2")
    with pytest.raises(ValueError, match="taken out with its line"):
        c.picture(1, "new.png")


def test_a_picture_fits_its_place_and_stands_upright():
    d = docx.Document()
    d.add_paragraph("Here: ").add_run().add_picture(_picture("wide.png", (800, 450)), width=Cm(15))
    d.add_table(1, 4).cell(0, 1).text = "Cell"
    d.add_paragraph("Exact").paragraph_format.line_spacing = docx.shared.Pt(14)
    d.save("a.docx")
    turned = Image.Exif()
    turned[274] = 6
    size = lambda n: [(round(s.width.cm, 1), round(s.height.cm, 1)) for s in docx.Document(n).inline_shapes]          # noqa: E731
    c = doc_changes.Change("a.docx")
    c.picture(1, _picture("phone.jpg", (400, 300), exif=turned)).add("Cell", picture="wide.png").add("Exact", picture=_picture("n.webp"))
    c.save("b.docx")
    assert size("b.docx")[0] == (15.0, 20.0) and size("b.docx")[1][0] <= 3.8
    shape = [p for p in docx.Document("b.docx").paragraphs if p._p.findall(f".//{W}drawing")][-1]
    assert shape.paragraph_format.line_spacing_rule != docx.enum.text.WD_LINE_SPACING.EXACTLY
    c = doc_changes.Change("a.docx")
    c.picture(1, _picture("shot.png", (1080, 2400))).add("Exact", picture="shot.png")
    c.save("c.docx")
    assert all(high < 23 and abs(high / wide - 2400 / 1080) < 0.05 for wide, high in size("c.docx"))
    (doc := doc_changes.Change("a.docx"))
    with pytest.raises(ValueError, match="isn't a picture"):
        doc.picture(1, "a.docx")


def test_taking_out_a_line_never_breaks_the_file():
    d = docx.Document()
    cell = d.add_table(1, 1).cell(0, 0)
    cell.text = "Costs"
    cell.add_table(1, 1).cell(0, 0).text = "Rent"
    cell.paragraphs[-1].text = "All in euros"
    begin = '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText> TOC </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>'
    body = d.element.body
    for p in (P(begin, R("Introduction")), P(R("Costs again"), '<w:r><w:fldChar w:fldCharType="end"/></w:r>')):
        body.insert(len(body) - 1, p)
    d.save("a.docx")
    c = doc_changes.Change("a.docx")
    c.remove("All in euros").remove("Introduction")
    c.save()
    xml = part("a.docx", r"word/document\.xml")
    assert docx.Document("a.docx").tables[0].cell(0, 0)._tc[-1].tag == f"{W}p" and " TOC " in xml and xml.count("fldChar ") == 3
    assert "euros" not in xml and "Introduction" not in xml


def test_files_that_were_refused_open_and_the_others_say_why(folder):
    word(P(R("Offer")))
    data = {n: zipfile.ZipFile("a.docx").read(n) for n in zipfile.ZipFile("a.docx").namelist()}

    def variant(name: str, change) -> str:
        with zipfile.ZipFile(name, "w") as z:
            for n, raw in data.items():
                z.writestr(n, change(n, raw))
        return name
    kind = b"vnd.openxmlformats-officedocument.wordprocessingml.document.main"
    null = b'<Relationship Id="rId77" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="NULL"/></Relationships>'
    for name in (variant("m.docm", lambda n, raw: raw.replace(kind, b"vnd.ms-word.document.macroEnabled.main")),
                 variant("null.docx", lambda n, raw: raw.replace(b"</Relationships>", null) if n.startswith("word/_rels") else raw)):
        assert "1 change" in doc_changes.Change(name).replace("Offer", "Bill").save() and "Bill" in part(name, r"word/document\.xml")
    (folder / "old.docx").write_bytes(b"\xd0\xcf\x11\xe0" + b"0" * 900)
    (folder / "empty.docx").write_bytes(b"")
    for name, why in (("old.docx", "older Word file"), ("empty.docx", "damaged"), ("nowhere.docx", "There is no file")):
        with pytest.raises(ValueError, match=why):
            doc_changes.Change(name)


def test_arabic_in_place_of_english_runs_from_the_right():
    word(P(R("Good morning"), shape='<w:jc w:val="both"/>'))
    c = doc_changes.Change("a.docx")
    c.write(1, "صباح الخير")
    c.save()
    xml = part("a.docx", r"word/document\.xml")
    assert "<w:bidi/><w:jc" in xml and "<w:rtl/>" in xml


def test_a_german_word_has_other_names_for_its_headings_and_long_ones_dont_wait():
    d = docx.Document()
    d.add_paragraph("Einleitung", style="Heading 1")
    d.add_paragraph("Ein Satz.")
    d.add_paragraph("word " * 4000 + "end")
    style = d.styles["Heading 1"].element
    style.set(f"{W}styleId", "berschrift1")
    d.paragraphs[0]._p.pPr.pStyle.set(f"{W}val", "berschrift1")
    d.save("a.docx")
    c = doc_changes.Change("a.docx")
    c.add("Einleitung", "Dieser Text ist neu.").replace("end", "the end")
    c.save()
    assert [(p.text, p.style.name) for p in docx.Document("a.docx").paragraphs][1] == ("Dieser Text ist neu.", "Normal")


# ── PDF ──────────────────────────────────────────────────────────────────────
def sheet(name: str, draw, **kw) -> str:
    c = canvas.Canvas(name, **kw)
    c.setFont("Helvetica", 12)
    draw(c)
    c.save()
    return name


def raw(name: str, content: bytes, more=None, pages: int = 1, fonts: str = "Helvetica") -> str:
    """A PDF from its own instructions, for what reportlab doesn't write."""
    w = PdfWriter()
    font = w._add_object(DictionaryObject({N("/Type"): N("/Font"), N("/Subtype"): N("/Type1"), N("/BaseFont"): N("/" + fonts), N("/Encoding"): N("/WinAnsiEncoding")}))
    shared = w._add_object(DictionaryObject({N("/Font"): DictionaryObject({N("/F1"): font})}))
    for _ in range(pages):
        page = w.add_blank_page(595, 842)
        s = StreamObject()
        s.set_data(content)
        page[N("/Contents")], page[N("/Resources")] = w._add_object(s), shared
    if more:
        more(w, shared.get_object())
    w.write(name)
    return name


def words(name: str, page: int = 0) -> str:
    return pypdf.PdfReader(name).pages[page].extract_text()


def lines(name: str) -> list[str]:
    return [" ".join(line[1].split()) for line in doc_changes.Change(name).lines]


def content(name: str, page: int = 0) -> bytes:
    return pypdf.PdfReader(name).pages[page].get_contents().get_data()


def test_what_is_under_a_box_is_left_there_and_said():
    """A salary under a black bar came out beside it once the line was changed."""
    def draw(c):
        c.drawString(72, 700, "Salary 4000 euros")
        c.rect(110, 695, 100, 18, stroke=0, fill=1)
        c.setFillColorRGB(1, 1, 1)
        c.drawString(72, 600, "")
        c.setFillColorRGB(0, 0, 0)
        c.drawString(72, 640, "Paid in euros")
        c.setFillColorRGB(1, 1, 0)
        c.setFillAlpha(0.4)
        c.rect(70, 636, 90, 16, stroke=0, fill=1)                      # a marker pen: seen through
    c = doc_changes.Change(sheet("a.pdf", draw))
    assert lines("a.pdf") == ["Salary", "Paid in euros"]
    said = c.replace("Salary", "Pay").replace("euros", "dollars").save("b.pdf")
    assert lines("b.pdf") == ["Pay", "Paid in dollars"] and "Still in the file, out of sight" in said and "'euros' on page 1" in said


def _layers(w, res) -> None:
    group = lambda: w._add_object(DictionaryObject({N("/Type"): N("/OCG"), N("/Name"): TextStringObject("Notes")}))          # noqa: E731
    a, b = group(), group()
    res[N("/Properties")] = DictionaryObject({N("/On"): a, N("/Off"): b})
    w.root_object[N("/OCProperties")] = DictionaryObject({N("/OCGs"): ArrayObject([a, b]), N("/D"): DictionaryObject({N("/OFF"): ArrayObject([b])})})


def test_a_layer_that_is_off_stays_off():
    """Two layers of one name are alike in the file, and were made one: what was switched off showed."""
    raw("a.pdf", b"/OC /On BDC BT /F1 12 Tf 72 700 Td (Price 400 euros) Tj ET EMC /OC /Off BDC BT /F1 12 Tf 72 600 Td (Bought for 250) Tj ET EMC", _layers)
    assert lines("a.pdf") == ["Price 400 euros"]
    doc_changes.Change("a.pdf").replace("400", "500").save("b.pdf")
    assert lines("b.pdf") == ["Price 500 euros"] and "Bought for 250" in words("b.pdf")
    off = pypdf.PdfReader("b.pdf").trailer["/Root"]["/OCProperties"]
    assert len({x.idnum for x in off["/OCGs"]}) == 2 and off["/D"]["/OFF"][0].idnum == off["/OCGs"][1].idnum


def test_cells_that_cut_their_words_off_arent_mixed():
    cell = "q {} 690 100 20 re W n BT /F1 11 Tf {} 696 Td ({}) Tj ET Q "
    raw("a.pdf", (cell.format(60, 62, "Garden furniture and other things for outdoors") + cell.format(160, 165, "1,200.00")).encode())
    assert lines("a.pdf") == ["Garden furniture and", "1,200.00"]


def test_a_letterhead_two_pages_share_changes_on_the_page_that_was_meant():
    def form(w, res) -> None:
        s = StreamObject()
        s.update({N("/Type"): N("/XObject"), N("/Subtype"): N("/Form"), N("/BBox"): ArrayObject([NumberObject(x) for x in (0, 0, 595, 842)]),
                  N("/Resources"): DictionaryObject({N("/Font"): res.raw_get("/Font")})})
        s.set_data(b"BT /F1 14 Tf 72 780 Td (Acme Ltd, 12 High Street) Tj ET")
        res[N("/XObject")] = DictionaryObject({N("/Head"): w._add_object(s)})
    raw("a.pdf", b"/Head Do BT /F1 12 Tf 72 700 Td (A page) Tj ET", form, pages=3)
    c = doc_changes.Change("a.pdf")
    c.write(1, "Beta Ltd, 12 High Street").save("b.pdf")
    assert [words("b.pdf", n).replace("\n", " ") for n in range(3)] == ["A page Beta Ltd, 12 High Street", *["Acme Ltd, 12 High Street A page"] * 2]
    c = doc_changes.Change("a.pdf")
    c.replace("Acme", "Beta")
    assert "3 changes" in c.save("c.pdf") and all("Beta Ltd" in words("c.pdf", n) and "Acme" not in words("c.pdf", n) for n in range(3))


def test_letters_a_font_left_out_arent_used():
    """"735" was called done and stood nowhere: the font had been cut down to the letters used, and its name didn't say so."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    path = next((p for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/verdana.ttf", "/Library/Fonts/Arial.ttf") if Path(p).is_file()), None)
    if path is None:
        pytest.skip("no font of this kind here")
    pdfmetrics.registerFont(TTFont("Edge", path))
    sheet("a.pdf", lambda c: (c.setFont("Edge", 12), c.drawString(72, 700, "Total due 400 euros")))
    w = PdfWriter(clone_from="a.pdf")
    for font in w.pages[0]["/Resources"]["/Font"].values():
        font = font.get_object()
        if "+" in font["/BaseFont"]:
            font[N("/BaseFont")] = font["/FontDescriptor"][N("/FontName")] = N("/" + font["/BaseFont"].split("+")[1])
            font.pop("/ToUnicode")
            font[N("/Encoding")] = N("/WinAnsiEncoding")
    w.write("b.pdf")
    font = doc_changes.Change("b.pdf").pages[0].letters[0].look.font
    assert font.embedded and not font.subset and font.code("4") is not None and font.code("é") is None
    assert font.code("7") is not None                                  # not used so far, but there: this library keeps the plain letters


@pytest.mark.parametrize("text, old, new, says", [("Meeting on 1 May. Payment by 21 May. Ask the Mayor.", "1 May", "2 May", "Meeting on 2 May. Payment by 21 May. Ask the Mayor."),
                                                  ("Rent 400 and 1,400 euros", "400", "500", "Rent 500 and 1,400 euros")])
def test_a_number_in_a_pdf_is_changed_where_it_is_one(text, old, new, says):
    sheet("a.pdf", lambda c: c.drawString(72, 700, text))
    said = doc_changes.Change("a.pdf").replace(old, new).save()
    assert lines("a.pdf") == [says] and "Left as they are" in said


def test_new_words_have_the_colour_of_the_old_ones():
    def colours(w, res) -> None:
        ink = DictionaryObject({N("/FunctionType"): NumberObject(2), N("/Domain"): ArrayObject([NumberObject(0), NumberObject(1)]), N("/N"): NumberObject(1),
                                N("/C0"): ArrayObject([NumberObject(0)] * 4), N("/C1"): ArrayObject([NumberObject(x) for x in (0, 0, 0, 1)])})
        shade = DictionaryObject({N("/ShadingType"): NumberObject(2), N("/ColorSpace"): N("/DeviceRGB"), N("/Coords"): ArrayObject([NumberObject(x) for x in (72, 0, 300, 0)]),
                                  N("/Function"): DictionaryObject({N("/FunctionType"): NumberObject(2), N("/Domain"): ArrayObject([NumberObject(0), NumberObject(1)]),
                                                                    N("/N"): NumberObject(1), N("/C0"): ArrayObject([NumberObject(x) for x in (1, 1, 0)]),
                                                                    N("/C1"): ArrayObject([NumberObject(x) for x in (1, 0, 0)])})})
        res[N("/ColorSpace")] = DictionaryObject({N("/Ink"): ArrayObject([N("/Separation"), N("/Black"), N("/DeviceCMYK"), ink])})
        res[N("/Pattern")] = DictionaryObject({N("/P0"): DictionaryObject({N("/PatternType"): NumberObject(2), N("/Shading"): shade})})
    raw("a.pdf", b"/Ink cs 1 sc BT /F1 12 Tf 72 700 Td (Due 400 euros) Tj ET /Pattern cs /P0 scn BT /F1 12 Tf 72 650 Td (Summer party) Tj ET "
                 b"1 0 0 rg 1 0 0 RG 0.6 w BT /F1 12 Tf 2 Tr 72 600 Td (Very bold) Tj ET", colours)
    c = doc_changes.Change("a.pdf")
    ink, party, bold = (line[2].rows[0].all[0].look for line in c.lines)
    assert doc_changes._rgb(ink.paint) == (0, 0, 0) and doc_changes._rgb(party.paint) == (1, 0.5, 0)
    c.replace("400", "500").replace("Summer", "Winter").replace("Very", "Really").save("b.pdf")
    new = content("b.pdf")
    assert re.search(rb"/Pattern cs\s+/\S+ scn", new[new.index(b"Q", len(content("a.pdf")) - 20):]) and new.count(b"0.6 w") >= 2, new


def test_the_shadow_of_a_title_doesnt_become_the_title():
    def draw(c):
        c.setFillColorRGB(0.5, 0.5, 0.5)
        c.drawString(71, 699.5, "Summer 2025")
        c.setFillColorRGB(1, 0, 0)
        c.drawString(72, 700, "Summer 2025")
    c = doc_changes.Change(sheet("a.pdf", draw))
    assert [line[1] for line in c.lines] == ["Summer 2025"] and doc_changes._rgb(c.lines[0][2].rows[0].all[0].look.paint) == (1, 0, 0)
    c.replace("2025", "2026").save()
    assert lines("a.pdf") == ["Summer 2026"] and "2025" not in words("a.pdf")


def test_words_stay_out_of_fields_buttons_and_the_unseen_edge():
    def draw(c):
        c.drawString(72, 700, "Name:")
        c.acroForm.textfield(name="name", value="John Smith", x=110, y=695, width=150, height=18, fontSize=12)
        c.roundRect(72, 590, 130, 30, 8, stroke=1, fill=0)
        c.drawString(82, 600, "Book now")
        c.drawString(72, 500, "Customer: Anna")
        c.drawString(72, 486, "Invoice: 2025-118")
    sheet("a.pdf", draw)
    c = doc_changes.Change("a.pdf")
    assert "[form field 'name']  John Smith" in c.show()
    assert [line[1] for line in c.lines] == ["Name:", "Book now", "Customer: Anna", "Invoice: 2025-118"]
    for old, new in (("Name:", "Full name of the applicant:"), ("Book now", "Reserve your place in town today")):
        c = doc_changes.Change("a.pdf")
        with pytest.raises(ValueError, match="too long for the room"):
            c.write(old, new).save("b.pdf")
    assert "1 change" in doc_changes.Change("a.pdf").replace("John Smith", "Ann Lee").save("c.pdf")
    assert pypdf.PdfReader("c.pdf").get_fields()["name"]["/V"] == "Ann Lee"

    def crop(w, _) -> None:
        w.pages[0][N("/MediaBox")] = ArrayObject([NumberObject(x) for x in (0, 0, 1190, 842)])
        w.pages[0][N("/CropBox")] = ArrayObject([NumberObject(x) for x in (0, 0, 595, 842)])
    raw("d.pdf", b"BT /F1 14 Tf 60 700 Td (The meeting is on Monday in the old town hall of Reading) Tj ET", crop)
    c = doc_changes.Change("d.pdf")
    c.replace("of Reading", "of Reading, second floor, and lasts until the evening bell").save()
    assert max(g.end for g in doc_changes.Change("d.pdf").pages[0].letters) < 595


@pytest.mark.parametrize("rotate, move", [(0, "1 0 0 1 0 0"), (90, "0 1 -1 0 595 0"), (270, "0 -1 1 0 0 842"), (180, "-1 0 0 -1 595 842")])
def test_a_page_stored_on_its_side_gets_pictures_the_right_way_up(rotate, move):
    """What was put "top right" stood at the bottom, on its side, and a new picture was squeezed."""
    half = Image.new("RGB", (200, 100), "red")
    half.paste("blue", (0, 0, 100, 50))                                # blue: top left
    half.save("new.png")

    def picture(w, res) -> None:
        w.pages[0][N("/Rotate")] = NumberObject(rotate)
        buf = io.BytesIO()
        Image.new("RGB", (200, 100), "gray").save(buf, "PDF")
        old = next(iter(PdfWriter(clone_from=io.BytesIO(buf.getvalue())).pages[0]["/Resources"]["/XObject"].values())).get_object().clone(w)
        res[N("/XObject")] = DictionaryObject({N("/Im0"): old.indirect_reference or w._add_object(old)})
    raw("a.pdf", f"q {move} cm BT /F1 12 Tf 60 500 Td (Order list) Tj ET q 200 0 0 100 60 300 cm /Im0 Do Q Q".encode(), picture)
    c = doc_changes.Change("a.pdf")
    c.picture(1, "new.png").place("new.png", at="top right", width_cm=4).save("b.pdf")
    page = doc_changes.Change("b.pdf")
    assert len(page.pictures) == 2
    for _, _, box, things, name, lin in page.pictures:
        turned = lin[0] * doc_changes.math.cos(doc_changes.math.radians(rotate)) + lin[1] * doc_changes.math.sin(doc_changes.math.radians(rotate))
        assert turned > 50, (rotate, lin)                              # its bottom edge runs to the right, as it is seen
    seen = [box for _, _, box, *_ in page.pictures]
    corner = {0: (559, 806), 90: (36, 806), 270: (559, 36), 180: (36, 36)}[rotate]
    assert any(min(abs(b[0] - corner[0]), abs(b[2] - corner[0])) < 1 and min(abs(b[1] - corner[1]), abs(b[3] - corner[1])) < 1 for b in seen), seen
    made = pypdf.PdfReader("b.pdf").pages[0].images
    assert all(im.image.convert("RGB").getpixel((5, 5))[2] > 200 for im in made)          # not flipped, not turned


def test_a_picture_isnt_put_over_words():
    sheet("a.pdf", lambda c: c.drawString(420, 780, "12 High Street, Reading"))
    Image.new("RGB", (200, 100), "red").save("logo.png")
    c = doc_changes.Change("a.pdf")
    with pytest.raises(ValueError, match="already. Free at this size: top left"):
        c.place("logo.png", at="top right")
    c.place("logo.png", at="top left").place("PAID", at="top right", over=True)
    assert "2 changes" in c.save("b.pdf") and "PAID" in words("b.pdf")


def test_one_instruction_too_many_doesnt_move_the_new_words(folder):
    raw("a.pdf", b"0.5 0 0 0.5 0 0 cm q Q Q BT /F1 24 Tf 144 1400 Td (Due 400 euros) Tj ET")
    was = doc_changes.Change("a.pdf").pages[0].letters[0]
    doc_changes.Change("a.pdf").replace("400", "500").save()
    now = doc_changes.Change("a.pdf").pages[0].letters[0]
    assert (round(now.u), round(now.v), round(now.look.tall)) == (round(was.u), round(was.v), round(was.look.tall))
    (folder / "bad.pdf").write_bytes(b"%PDF-1.4 nothing")
    (folder / "empty.pdf").write_bytes(b"")
    for name, why in (("bad.pdf", "damaged"), ("empty.pdf", "damaged"), ("nowhere.pdf", "There is no file")):
        with pytest.raises(ValueError, match=why):
            doc_changes.Change(name)
