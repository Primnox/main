"""Documents as people have them: page numbers, forms, notes, links, letterheads, layers. Each of these was changed wrongly, and called
done, when edge cases were looked for (2026-12-30)."""
from __future__ import annotations

import io
import re
import zipfile

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Cm
from PIL import Image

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
