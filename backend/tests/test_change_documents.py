"""A person's PDF or Word file, changed where it stands: its pictures, fonts and layout are still there.

2026-12-30: asked to change one number in a document, three models made it again from its words. Four PDFs of four came
back without their two pictures, and a Word file with one or none.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import docx
import pypdf
import pytest
from conftest import run_turn, wait_for_turn, wait_until
from docx.shared import Cm
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from primnox2.artifacts import review
from primnox2.assets import pictures, service as assets, versions
from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.sandbox import doc_changes, doc_themes, manager
from primnox2.skills import loader
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """What a script has in the sandbox: a folder of its own, and the helper beside it."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(__import__("sys").modules, "primnox_docs", doc_themes)
    for name, colour in (("logo", "#8E95E1"), ("site", "#2C5F2D"), ("new", "#C0392B")):
        Image.new("RGB", (60, 30), colour).save(f"{name}.png")
    return tmp_path


def word(name="plan.docx") -> str:
    d = docx.Document()
    d.add_heading("Garden plan 2026", 0)
    p = d.add_paragraph("Our logo: ")
    p.add_run().add_picture("logo.png", width=Cm(3))
    p.add_run(" for the 2026 season")
    p = d.add_paragraph("The budget is ")
    p.add_run("4,0").bold = True            # as Word keeps it: one number in two pieces
    p.add_run("00 euros").bold = True
    p.add_run(" for the whole year.")
    d.add_picture("site.png", width=Cm(12))
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Seeds", "300"
    d.sections[0].header.paragraphs[0].text = "Draft of May"
    d.save(name)
    return name


def pdf(name="plan.pdf", text=None) -> str:
    c = canvas.Canvas(name, pagesize=A4)
    c.setFont("Helvetica-Bold", 24)
    c.drawString(60, 770, "Garden plan 2026")
    c.drawImage("logo.png", 430, 750, 100, 50)
    p = Paragraph(text or "The budget is 4,000 euros for the whole year. It pays for seeds, soil and the new fence along the river, "
                  "which was damaged by the storm in January and has to be replaced before spring.",
                  ParagraphStyle("a", fontName="Times-Roman", fontSize=12, leading=16))
    _, tall = p.wrap(330, 400)
    p.drawOn(c, 60, 735 - tall)
    c.drawImage("site.png", 60, 420, 400, 200)
    c.setFont("Times-Italic", 10)
    c.drawString(60, 405, "Figure 1: the site in May")
    c.save()
    return name


def words_of(name: str) -> str:
    if name.endswith(".pdf"):
        return re.sub(r"\s+", " ", " ".join(p.extract_text() for p in pypdf.PdfReader(name).pages))
    d = docx.Document(name)
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells])


# ── a Word file ──────────────────────────────────────────────────────────────
def test_words_change_in_a_word_file_and_the_pictures_stay(folder):
    c = doc_changes.Change(word())
    c.replace("4,000 euros", "5,000 euros").replace("2026 season", "2027 season").replace("300", "350").replace("May", "June")
    said = c.save()
    assert "pictures: 2 (it had 2)" in said
    d = docx.Document("plan.docx")
    assert "Our logo:  for the 2027 season" in [p.text for p in d.paragraphs]
    assert [r.text for r in d.paragraphs[2].runs if r.bold and r.text] and "5,000 euros" in "".join(r.text for r in d.paragraphs[2].runs if r.bold)
    assert d.tables[0].cell(0, 1).text == "350" and d.sections[0].header.paragraphs[0].text == "Draft of June"
    assert pictures.count("plan.docx") == 2


def test_the_usual_way_loses_a_picture_which_is_why_there_is_another(folder):
    d = docx.Document(word())
    d.paragraphs[1].text = d.paragraphs[1].text.replace("2026", "2027")
    d.save("plan.docx")
    assert pictures.count("plan.docx") == 1


def test_a_line_is_written_taken_out_and_put_in(folder):
    c = doc_changes.Change(word())
    listed = c.show()
    assert "[picture 1]" in listed and "[picture 2]" in listed
    number = int(re.search(r"(\d+)\W+The budget is", listed).group(1))
    c.add(number, "Paid in two parts.")
    c.write(number, "The budget is 6,000 euros.")
    c.add(number, picture="new.png", width_cm=2)
    c.save("out.docx")
    text = words_of("out.docx")
    assert "The budget is 6,000 euros." in text and "Paid in two parts." in text and "4,000" not in text
    assert pictures.count("out.docx") == 3 and pictures.count("plan.docx") == 2


# ── a PDF ────────────────────────────────────────────────────────────────────
def test_words_change_in_a_pdf_and_everything_else_is_as_it_was(folder):
    before = pypdf.PdfReader(pdf())
    fonts = set(before.pages[0]["/Resources"]["/Font"])
    images = [i.data for i in before.pages[0].images]
    c = doc_changes.Change("plan.pdf")
    c.replace("4,000 euros", "5,000 euros")
    assert "pictures: 2 (it had 2)" in c.save()
    page = pypdf.PdfReader("plan.pdf").pages[0]
    text = words_of("plan.pdf")
    assert "The budget is 5,000 euros for the whole year." in text and "4,000" not in text
    assert "Garden plan 2026" in text and "Figure 1: the site in May" in text
    assert [i.data for i in page.images] == images
    assert fonts <= set(page["/Resources"]["/Font"])


def test_a_longer_wording_takes_new_lines_and_loses_no_word(folder):
    c = doc_changes.Change(pdf())
    c.replace("seeds, soil", "seeds, soil, two benches, a water butt")
    c.save()
    text = words_of("plan.pdf")
    assert "It pays for seeds, soil, two benches, a water butt and the new fence along the river" in text
    assert text.count("replaced before spring") == 1


def test_a_pdf_says_no_rather_than_spoil_the_page(folder):
    c = doc_changes.Change(pdf())
    with pytest.raises(ValueError):
        c.replace("9,999 euros", "1 euro")
    with pytest.raises(ValueError):
        c.replace("Figure 1: the site in May", "Figure 1: " + "a very long caption that goes on " * 60)
        c.save()
    with pytest.raises(ValueError, match="place"):
        c.add(1, "text")
    Image.new("RGB", (600, 800), "white").save("scan.pdf")
    with pytest.raises(ValueError):
        doc_changes.Change("scan.pdf").replace("a", "b")


# What 22 PDFs from the web showed (tax forms, papers, a court of rules, a press release, 2026-12-30) that ours had not.
def page(draw, name="other.pdf") -> str:
    c = canvas.Canvas(name, pagesize=A4)
    c.setFont("Times-Roman", 12)
    draw(c)
    c.save()
    return name


def rows_of(name="other.pdf") -> dict:
    """Every line on the first page: its words, and where they stand."""
    return {r.text: r for r in doc_changes._rows_of(doc_changes.Change(name).pages[0])}


def a_font(*names) -> str:
    """The first of these fonts this computer has, ready to draw with."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for path in names:
        if Path(path).is_file():
            name = f"Tested{Path(path).stem}"
            pdfmetrics.registerFont(TTFont(name, path))
            return name
    pytest.skip("none of the fonts this needs is on this computer")


WIDE = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf")
CHINESE = ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc")


def test_what_underlines_a_link_goes_with_it(folder):
    def draw(c):
        c.drawString(60, 700, "Please visit our website at ")
        x = 60 + c.stringWidth("Please visit our website at ")
        wide = c.stringWidth("www.example.org")
        c.drawString(x, 700, "www.example.org")
        c.line(x, 698.5, x + wide, 698.5)
        c.rect(x, 697, wide, 0.5, stroke=0, fill=1)
        c.linkURL("https://www.example.org/", (x, 697, x + wide, 710))
        c.line(60, 650, 500, 650)
    c = doc_changes.Change(page(draw))
    c.replace("our website", "the website of the town council")
    c.save()
    c = doc_changes.Change("other.pdf")
    p, = c.pages
    row, = doc_changes._rows_of(p)
    begin = next(g.u for g, ch in row.cells if ch == "w" and g.u > row.right - 90)
    box = [float(x) for x in p.page["/Annots"][0].get_object()["/Rect"]]
    under = sorted((round(s.x0), round(s.x1)) for s in p.strokes)
    assert row.text == "Please visit the website of the town council at www.example.org"
    assert under == sorted([(60, 500)] + [(round(begin), round(row.right))] * 2) and [round(box[0]), round(box[2])] == [round(begin), round(row.right)]


def test_a_link_whose_words_are_its_address_goes_to_the_new_one(folder):
    from docx.opc.constants import RELATIONSHIP_TYPE

    def draw(c):
        for y, words, to in ((700, "www.example.org", "http://www.example.org/"), (680, "our shop", "https://shop.example.org/"), (660, "hello@example.org", "mailto:hello@example.org")):
            c.drawString(60, y, words)
            c.linkURL(to, (60, y - 3, 60 + c.stringWidth(words), y + 10))
    page(draw)
    d = docx.Document()
    for words, to in (("www.example.org", "http://www.example.org/"), ("our shop", "https://shop.example.org/"), ("hello@example.org", "mailto:hello@example.org")):
        p = d.add_paragraph("See ")
        link = p._p.makeelement(f"{doc_changes._W}hyperlink", {f"{doc_changes._R}id": d.part.relate_to(to, RELATIONSHIP_TYPE.HYPERLINK, is_external=True)})
        link.append(p.add_run(words)._r)
        p._p.append(link)
    d.save("other.docx")
    want = ["http://www.example.net/plan", "https://shop.example.org/", "mailto:post@example.net"]
    for name in ("other.pdf", "other.docx"):
        c = doc_changes.Change(name)
        c.replace("www.example.org", "www.example.net/plan").replace("our shop", "the shop").replace("hello@example.org", "post@example.net")
        c.save()
    assert [str(a.get_object()["/A"]["/URI"]) for a in pypdf.PdfReader("other.pdf").pages[0]["/Annots"]] == want
    d = docx.Document("other.docx")
    assert [d.part.rels[a.get(f"{doc_changes._R}id")].target_ref for a in d.element.body.iter(f"{doc_changes._W}hyperlink")] == want


def test_a_dotted_line_keeps_its_number_where_it_was(folder):
    def draw(c):
        for y, words, number in ((700, "Budget", "3"), (684, "Plants and soil", "12"), (668, "The fence", "14")):
            wide = c.stringWidth(words)
            c.drawString(60, y, words)
            c.drawString(64 + wide, y, "." * int((426 - 68 - wide) / 3))
            c.drawRightString(436, y, number)
    c = doc_changes.Change(page(draw))
    assert [t for _, t, *_ in c.lines] == ["Budget ..... 3", "Plants and soil ..... 12", "The fence ..... 14"]
    before = rows_of()
    c.replace("Budget", "Budget for the whole year").replace("fence", "wall").write(2, "Plants ..... 9")
    c.save()
    after = [r for r in doc_changes._rows_of(doc_changes.Change("other.pdf").pages[0])]
    assert [re.sub(r" ?\.+ ?", "|", r.text) for r in after] == ["Budget for the whole year|3", "Plants|9", "The wall|14"]
    for r, was in zip(after, before.values()):
        dots = [g for g, ch in r.cells if ch == "."]
        words = max(g.end for g, ch in r.cells if g and g.end <= dots[0].u + 0.01 and ch not in ". ")
        assert abs(r.right - was.right) < 0.1
        assert 0 <= dots[0].u - words < 8 and all(2.5 < b.u - a.u < 3.5 for a, b in zip(dots, dots[1:]))
    c = doc_changes.Change("other.pdf")
    with pytest.raises(ValueError, match="too long"):
        c.write(1, "Budget for the whole year and for the one that follows it, with all that was promised to everybody in May ..... 3").save()


def test_a_raised_figure_stays_with_its_number(folder):
    def draw(c):
        t = c.beginText(60, 700)
        t.textOut("We trained the small model for 60 × 10")
        t.setFont("Times-Roman", 8)
        t.setRise(4.4)
        t.textOut("4")
        t.setRise(0)
        t.setFont("Times-Roman", 12)
        t.textOut(" steps.")
        c.drawText(t)
    c = doc_changes.Change(page(draw))
    assert c.lines[0][1] == "We trained the small model for 60 × 10⁴ steps."
    c.replace("small", "much larger")
    c.save()
    row, = rows_of().values()
    four, zero = (next(g for g, ch in row.cells if ch == one) for one in ("⁴", "0"))
    assert row.text == "We trained the much larger model for 60 × 10⁴ steps." and four.v - row.v > 4 and four.look.tall < 9
    c = doc_changes.Change("other.pdf")
    c.replace("104 steps", "10⁵ steps")
    c.save()
    row, = rows_of().values()
    five = next(g for g, ch in row.cells if ch == "⁵")
    assert row.text.endswith("60 × 10⁵ steps.") and 3 < five.v - row.v < 5 and five.look.tall < 9 and zero.look.tall > 11


def test_scripts_whose_letters_join_are_refused_and_nothing_is_spoiled(folder):
    font = a_font(*WIDE)

    def draw(c):
        c.setFont(font, 12)
        c.drawString(60, 700, "The budget for 2026 is open.")
        c.drawString(60, 660, "\u0645\u064a\u0632\u0627\u0646\u064a\u0629 2026")
    was = Path(page(draw)).read_bytes()
    c = doc_changes.Change("other.pdf")
    for change in (lambda: c.replace("open", "\u0916\u0941\u0932\u093e"), lambda: doc_changes.Change("other.pdf").replace("2026", "2027")):
        with pytest.raises(ValueError, match="letters join"):
            change().save()
    assert Path("other.pdf").read_bytes() == was
    c = doc_changes.Change("other.pdf")
    c.replace("2026 is", "2027 is").write(2, "Budget 2026")         # our letters can still be changed, and take the place of others
    c.save()
    assert {"The budget for 2027 is open.", "Budget 2026"} <= set(rows_of())


def test_a_translated_page_runs_from_the_left(folder):
    font = a_font(*WIDE)

    def draw(c):
        c.setFont(font, 12)
        c.drawRightString(500, 720, "\u0627\u0644\u0645\u0642\u062f\u0645\u0629")
        for n, count in enumerate((9, 9, 4)):
            c.drawRightString(500, 700 - 15 * n, " ".join(["\u0627\u0644\u0645\u064a\u0632\u0627\u0646\u064a\u0629"] * count))
    c = doc_changes.Change(page(draw))
    assert len(c.lines) == 2
    left = min(r.left for r in rows_of().values())
    c.write(1, "Introduction").write(2, "The budget pays for seeds, soil and the new fence along the river, which was damaged by the storm in January.")
    c.save()
    assert all(abs(r.left - left) < 1 and r.right < 501 for r in rows_of().values()) and "Introduction" in rows_of()


def test_the_fonts_for_a_script_have_its_letters():
    a_font(*CHINESE)
    from reportlab.pdfbase import pdfmetrics

    face = pdfmetrics.getFont(doc_themes._pdf_font("\u7aef\u5230\u7aef")).face
    assert ord("\u7aef") in face.charToGlyph


def test_chinese_lines_end_anywhere_but_before_a_comma(folder):
    font = a_font(*CHINESE)
    words = "互联网贸易已经变得几乎完全依赖金融机构作为可信任的第三方来处理电子支付。尽管对于大部分交易这种系统运行得足够好，但仍需忍受基于信任模型这个固有缺点。"

    def draw(c):
        c.setFont(font, 12)
        for n in range(0, len(words), 25):
            c.drawString(60, 700 - n / 25 * 18, words[n:n + 25])
    c = doc_changes.Change(page(draw))
    assert [t for _, t, *_ in c.lines] == [words]
    c.replace("金融机构", "大型的金融机构")
    c.save()
    rows = [r for r in doc_changes._rows_of(doc_changes.Change("other.pdf").pages[0])]
    assert "".join(r.text for r in rows) == words.replace("金融机构", "大型的金融机构")
    assert all(r.right < 362 and r.text[0] not in "，。" and r.size > 11.9 for r in rows) and all(r.right > 330 for r in rows[:-1])


def test_a_letter_is_borrowed_from_another_font_of_the_file(folder):
    font = a_font(*WIDE)
    many = "".join(chr(n) for n in (*range(0x100, 0x180), *range(0x391, 0x3a2), *range(0x3b1, 0x3ca), *range(0x410, 0x450)))

    def draw(c):
        c.setFont(font, 8)
        for n in range(0, len(many), 40):
            c.drawString(60, 700 - n, many[n:n + 40])
        c.drawString(60, 300, "МОСТ через реку")
    c = doc_changes.Change(page(draw))
    fonts = {g.look.font.name for g in c.pages[0].letters}
    c.replace("МОСТ", "ĀĂ МОСТ")
    c.save()
    p = doc_changes.Change("other.pdf").pages[0]
    row = next(r for r in doc_changes._rows_of(p) if "МОСТ" in r.text)
    assert row.text == "ĀĂ МОСТ через реку" and {g.look.font.name for g in p.letters} == fonts


def test_what_belongs_together_is_one_line_and_nothing_else(folder):
    def draw(c):
        c.setFont("Times-Roman", 10)
        c.drawString(60, 780, "Table 3: Categories and subcategories of the measures (continued)")
        c.line(50, 774, 400, 774)
        c.drawString(70, 762, "Categories of the measures that were taken in the year")
        for y, number, asks in ((730, "35a", "Amount of line 34 that you want refunded, check here"), (716, "35b", "Routing number of the bank it should go to")):
            c.drawString(60, y, number)
            c.drawString(90, y, asks)
        c.rect(50, 660, 78, 30)
        c.drawString(56, 670, "attach Sch. EIC")
        c.drawString(137, 670, "Clergy filing Schedule SE")
        c.drawString(60, 630, '[2] H. Massias, X. Avila, and J. Quisquater, "Design of a secure service')
        c.drawString(78, 619, 'with minimal trust," In 20th Symposium, May 1999.')
        c.drawString(60, 602, '[3] S. Haber and W. Stornetta, "How to time-stamp a digital document,')
        c.drawString(78, 591, 'in ten steps," In Journal of Cryptology, 1991.')
        c.setFont("Courier", 10)
        for y, code in ((560, "double lambda = z * (q / p);"), (549, "double sum = 1.0;"), (538, "int i;")):
            c.drawString(60, y, code)
        c.setFont("Times-Roman", 12)
        for n, words in enumerate(("Recent indicators suggest that the economy expanded at a strong pace in the", "third quarter, and job gains have moderated since earlier in the year but remain",
                                   "strong. The rate has stayed low, and what comes next is not known to anybody at", "this time.")):
            c.drawString(60, 500 - 27.6 * n, words)
    read = [" ".join(t.split()) for _, t, *_ in doc_changes.Change(page(draw)).lines]
    assert read[:2] == ["Table 3: Categories and subcategories of the measures (continued)", "Categories of the measures that were taken in the year"]
    assert "Amount of line 34 that you want refunded, check here" in read and "Routing number of the bank it should go to" in read
    assert "attach Sch. EIC" in read and "Clergy filing Schedule SE" in read
    assert '[2] H. Massias, X. Avila, and J. Quisquater, "Design of a secure service with minimal trust," In 20th Symposium, May 1999.' in read
    assert any(t.startswith("[3]") and t.endswith("1991.") for t in read)
    assert "double lambda = z * (q / p);" in read and "double sum = 1.0;" in read


def test_only_letters_the_file_really_has_are_drawn_with_its_font(folder):
    """TeX's table names every letter; the file holds a few. "convolutions" came out as "con olutions"."""
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

    table = DecodedStreamObject()
    table.set_data(b"26 beginbfchar\n" + b"".join(b"<%02X> <%04X>\n" % (n, n) for n in range(97, 123)) + b"endbfchar")
    about = DictionaryObject({NameObject("/Flags"): NumberObject(4), NameObject("/CharSet"): TextStringObject("/a/b/x"), NameObject("/FontFile"): NumberObject(0)})
    font = doc_changes._Font(DictionaryObject({
        NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/ABCDEF+CMMI10"), NameObject("/FirstChar"): NumberObject(97),
        NameObject("/Widths"): ArrayObject([NumberObject(500)] * 26), NameObject("/ToUnicode"): table, NameObject("/FontDescriptor"): about}))
    assert font.code("a") == 97 and font.code("v") is None
    font.seen.add(118)                      # drawn somewhere in the file after all
    assert font.code("v") == 118


def test_no_font_for_a_script_is_said_and_not_drawn_as_boxes(folder, monkeypatch):
    monkeypatch.setattr(doc_themes, "_pdf_font", lambda text, bold=False: a_font(*WIDE))       # the first there is, without these letters
    monkeypatch.setattr(doc_changes, "_FOLDERS", ())
    c = doc_changes.Change(pdf())
    with pytest.raises(ValueError, match="No font on this computer"):
        c.replace("seeds", "\ua000\ua001").save()


def test_a_first_letter_three_lines_high_stays(folder):
    def draw(c):
        c.setFont("Times-Roman", 40)
        c.drawString(60, 672, "T")
        c.setFont("Times-Roman", 12)
        for n, (x, words) in enumerate(((88, "he centre is an independent"), (88, "and nonprofit organization"), (88, "that was established by all"), (60, "in 1988 to increase awareness of"), (60, "the history of the country."))):
            c.drawString(x, 700 - 14 * n, words)
    c = doc_changes.Change(page(draw))
    c.replace("established", "founded")
    c.save()
    assert next(r for t, r in rows_of().items() if t == "T").size == 40 and any("was founded by all" in t for t in rows_of())


def test_a_double_spaced_page_is_read_in_paragraphs(folder):
    def draw(c):
        p = Paragraph("Recent indicators suggest that economic activity expanded at a strong pace in the third quarter. Job gains have "
                      "moderated since earlier in the year but remain strong, and the rate has stayed low. " * 3,
                      ParagraphStyle("a", fontName="Times-Roman", fontSize=12, leading=27.6))
        _, tall = p.wrap(460, 700)
        p.drawOn(c, 60, 780 - tall)
    c = doc_changes.Change(page(draw))
    assert len(c.lines) == 1
    c.replace("a strong pace", "a pace nobody had expected")
    c.save()
    assert words_of("other.pdf").count("a pace nobody had expected") == 3


def test_a_picture_is_put_in_the_place_of_another(folder):
    c = doc_changes.Change(pdf())
    c.picture(1, "new.png")
    c.save()
    shown = [i.image.convert("RGB").getpixel((5, 5)) for i in pypdf.PdfReader("plan.pdf").pages[0].images]
    assert len(shown) == 2 and sum(r > 150 and g < 100 for r, g, _ in shown) == 1


@pytest.mark.parametrize("make", [word, pdf])
def test_the_pictures_come_out_as_files(folder, make):
    files = doc_changes.pictures_from(make())
    assert len(files) == 2 and all(f.startswith("temp/") for f in files)
    assert [Image.open(f).size for f in files] == [(60, 30)] * 2


@pytest.mark.parametrize("make", [word, pdf])
def test_what_was_not_meant_is_not_saved(folder, make):
    """Both saved by a small model and called done: nothing changed at all, and one letter written into each line."""
    name = make()
    before = Path(name).read_bytes()
    with pytest.raises(ValueError, match="Nothing was changed"):
        doc_changes.Change(name).save()
    c = doc_changes.Change(name).replace("4,000", "5,000")
    with pytest.raises(ValueError, match="primnox_docs"):
        c.save("plan.pdf" if make is word else "plan.docx")
    c = doc_changes.Change(name)
    long = [n for n, text, *_ in c.lines if len(text) > 20]
    c.replace("4,000 euros for the whole year", "4,000 euros for the whole year" + " and the one after it" * 4)
    c.save()
    before = Path(name).read_bytes()
    c = doc_changes.Change(name)
    for n, letter in zip(long, "123456"):
        c.write(n, letter)
    with pytest.raises(ValueError, match="Most of the words"):
        c.save()
    assert Path(name).read_bytes() == before
    c = doc_changes.Change(name)
    for n in long:
        c.remove(n)
    assert "change" in c.save()                 # taken out on purpose is another matter


def test_saving_says_what_the_lines_say_now(folder):
    c = doc_changes.Change(pdf())
    said = c.replace("4,000", "5,000").replace("river", "road").save()
    assert said.startswith("plan.pdf: 2 changes") and "5,000 euros for the whole year" in said and "along the road" in said
    assert "plan.pdf" in c.save()               # again, with nothing new


# ── counting ─────────────────────────────────────────────────────────────────
def test_pictures_are_counted_and_a_file_that_cannot_be_read_is_not(folder):
    assert pictures.count(word()) == 2 and pictures.count(pdf()) == 2
    Path("bad.pdf").write_bytes(b"%PDF-1.4 no")
    Path("bad.docx").write_bytes(b"PK no")
    assert pictures.count("bad.pdf") in (None, 0) and pictures.count("bad.docx") is None and pictures.count("notes.txt") is None


# ── in the app ───────────────────────────────────────────────────────────────
def attach(conversation, scripted, name: str, says="look") -> tuple[str, str]:
    scripted("Here it is.")
    aid = assets.ingest_bytes(Path(name).read_bytes(), name)["id"]
    wait_until(lambda: assets.get(aid)["status"] != "ingesting", what="file read")
    turn = run_turn(conversation, says, asset_ids=(aid,))
    wait_for_turn(turn)
    return aid, turn


@pytest.mark.parametrize("make", [word, pdf])
def test_the_model_is_told_of_the_pictures_and_how_to_keep_them(conversation, scripted, folder, make):
    name = make()
    aid, _ = attach(conversation, scripted, name)
    assert assets.get(aid)["metadata"]["pictures"] == 2
    said = context._files_block(conversation, set())
    assert f"{name} (2 pictures)" in said and "primnox_change import Change" in said and "pictures_from" in said


def test_a_file_without_pictures_is_not_said_to_have_any(conversation, scripted, folder):
    d = docx.Document()
    d.add_paragraph("Only words")
    d.save("plain.docx")
    attach(conversation, scripted, "plain.docx")
    said = context._files_block(conversation, set())
    assert "plain.docx." in said and "picture" not in said


CHANGES = ["Change the budget in this pdf to 5,000 euros.", "please fix the typos in this", "Can you replace the logo with the one I attached",
           "the total should be 4,200", "Read this and correct the spelling mistakes", "translate this pdf into French",
           "i want the name changed to Priya", "make the title bigger", "make it 5,000 euros instead of 4,000",
           "Edit this PDF: change the date to 5 May and keep everything else", "sign it with my name", "translate it to Hindi and keep the layout"]
NOT_CHANGES = ["what does this change in my contract?", "summarize this pdf", "make a pdf about saving water", "turn this into a deck",
               "convert this pdf to word", "how do i change the date in a pdf?", "add the dates in this to my calendar", "translate this for me",
               "give me a summary as a word document", "write a reply to this letter", "create a new report from this pdf with charts",
               "write the answers to the questions in this pdf", "make the notes from chapter 2", "explain page 3", "make this look better"]


def test_a_change_brings_the_skill_that_keeps_the_file(conversation, scripted, folder):
    _, turn = attach(conversation, scripted, pdf())
    for said in CHANGES:
        assert [s.name for s in loader.chosen(said, conversation, turn)] == ["changing-documents"], said
    for said in NOT_CHANGES:
        assert "changing-documents" not in [s.name for s in loader.chosen(said, conversation, turn)], said


def test_later_in_the_chat_only_when_the_file_is_meant(conversation, scripted, folder):
    attach(conversation, scripted, pdf())
    _, later = None, run_turn(conversation, "thanks")
    wait_for_turn(later)
    assert [s.name for s in loader.chosen("now change the date in the pdf", conversation, later)] == ["changing-documents"]
    assert [s.name for s in loader.chosen("change the caption in plan.pdf", conversation, later)][0] == "changing-documents"
    assert "changing-documents" not in [s.name for s in loader.chosen("fix this code for me", conversation, later)]


def test_a_document_primnox_made_is_still_changed_in_its_script(conversation, scripted, folder):
    scripted("ok")
    turn = run_turn(conversation, "make a pdf")
    wait_for_turn(turn)
    made = assets.ingest_bytes(Path(pdf()).read_bytes(), "made.pdf", source="tool_output", conversation_id=conversation, turn_id=turn)
    wait_until(lambda: assets.get(made["id"])["status"] != "ingesting", what="file read")
    assert versions.chat_files(conversation)["made.pdf"]["given"] is False
    assert "changing-documents" not in [s.name for s in loader.chosen("change the date in the pdf", conversation, turn)]


def test_a_chat_without_a_file_gets_the_same_skills_as_ever(conversation, scripted):
    for said in ("make a pdf about saving water", "write a pdf briefing", "make me a pitch deck"):
        assert loader.chosen(said, conversation, None) == loader.select(said), said


# ── in the sandbox ───────────────────────────────────────────────────────────
def run(conversation, turn, code: str) -> dict:
    return runtime.execute("run_python", {"code": code}, ToolContext(conversation_id=conversation, turn_id=turn))


def second_turn(conversation, says="Change it") -> str:
    turn = run_turn(conversation, says)
    wait_for_turn(turn)
    return turn


@pytest.mark.parametrize("make", [word, pdf])
def test_a_script_changes_the_persons_file(conversation, scripted, folder, sandbox_ready, make):
    name = make()
    aid, _ = attach(conversation, scripted, name)
    out = run(conversation, second_turn(conversation),
              f"from primnox_change import Change\nc = Change('{name}')\nc.replace('4,000 euros', '5,000 euros')\nprint(c.save())")
    assert out["status"] == "success" and "pictures: 2 (it had 2)" in out["output"], out
    assert f"{name} is changed" in out["summary"] and "Primnox checked" not in out["output"]
    assert "primnox_change.py" not in str(out["changes"])
    new = assets.get(versions.head(aid))
    assert new["id"] != aid and pictures.count(new["path"], name) == 2


def test_the_original_attached_again_is_the_original(conversation, scripted, folder, sandbox_ready):
    """The same bytes are one asset: what was made of it earlier was opened in place of what the person had just attached."""
    aid, _ = attach(conversation, scripted, word())
    change = "from primnox_change import Change\nc = Change('plan.docx')\nc.replace('4,000 euros', '5,000 euros')\nprint(c.save())"
    assert run(conversation, second_turn(conversation), change)["status"] == "success"
    assert versions.chat_files(conversation)["plan.docx"]["id"] == versions.head(aid) != aid
    look = "from primnox_change import Change\nprint(Change('plan.docx').show('budget'))"
    assert "5,000" in run(conversation, second_turn(conversation), look)["output"]
    again, turn = attach(conversation, scripted, "plan.docx")
    assert again == aid and versions.chat_files(conversation)["plan.docx"]["id"] == aid
    assert "4,000" in run(conversation, turn, look)["output"]
    read = runtime.execute("read_asset", {"asset_id": aid}, ToolContext(conversation_id=conversation, turn_id=turn))
    assert "4,000" in read["output"] and "5,000" not in read["output"]
    assert "pictures: 2 (it had 2)" in run(conversation, turn, change)["output"]
    assert versions.chat_files(conversation)["plan.docx"]["id"] == versions.head(aid)


def test_lost_pictures_are_said_and_the_original_can_be_had_again(conversation, scripted, folder, sandbox_ready):
    aid, _ = attach(conversation, scripted, word())
    turn = second_turn(conversation)
    out = run(conversation, turn, "import docx\nd = docx.Document('plan.docx')\nfor p in d.paragraphs:\n    p.text = p.text\nd.save('plan.docx')\nprint('ok')")
    assert "plan.docx has no pictures now, and it had 2" in out["output"] and "original/plan.docx" in out["output"]
    out = run(conversation, turn, "from primnox_change import Change\nc = Change('original/plan.docx')\nc.replace('4,000', '5,000')\nprint(c.save('plan.docx'))")
    assert "pictures: 2" in out["output"] and "Primnox checked" not in out["output"], out
    new = assets.get(versions.head(aid))
    assert pictures.count(new["path"], "plan.docx") == 2 and new["original_name"] == "plan.docx"


def test_one_made_again_from_its_words_is_noticed(conversation, scripted, folder, sandbox_ready):
    _, turn = attach(conversation, scripted, pdf())
    out = run(conversation, turn, "from primnox_docs import Report\nr = Report('new-plan.pdf', title='Garden plan')\nr.text('5,000 euros')\nprint(r.save())")
    assert "new-plan.pdf has no pictures, and the user's plan.pdf has 2" in out["output"]
    out = run(conversation, turn, "from primnox_docs import Report\nfrom primnox_change import pictures_from\nr = Report('new-plan.pdf', title='Garden plan')\n"
                                  "for f in pictures_from('plan.pdf'):\n    r.picture(f, 'The site')\nprint(r.save())")
    assert out["status"] == "success" and "Primnox checked" not in out["output"], out


def test_a_script_that_looks_round_finds_the_file(conversation, scripted, folder, sandbox_ready):
    attach(conversation, scripted, pdf())
    out = manager.execute(code="import os\nprint([f for f in os.listdir('.') if f.endswith('.pdf')])", conversation_id=conversation)
    assert "plan.pdf" in out["stdout"]


# ── in the installed app ─────────────────────────────────────────────────────
def test_the_installer_takes_the_python_the_sandbox_copies():
    """They are read as files, so nothing imports them, and the installed app had none until 2026-12-30."""
    here = Path(__file__).resolve().parents[1]
    spec = (here / "primnox_backend.spec").read_text(encoding="utf-8")
    listed = re.search(r'include_py_files=True, includes=\[(.*?)\]', spec, re.S).group(1)
    patterns = re.findall(r'"([^"]+)"', listed)
    package = here / "primnox2"
    taken = {p for pattern in patterns for p in package.glob(pattern)}
    from primnox2.sandbox import workspace
    needed = {workspace._HELPER_SOURCE, workspace._CHANGE_SOURCE, *(package / "skills" / "pptx").rglob("*.py")}
    assert needed <= taken


# ── the right file, of two chats, two tries, two of one name ─────────────────
def _change(name: str, old: str, new: str) -> str:
    return f"from primnox_change import Change\nc = Change({name!r})\nc.replace({old!r}, {new!r})\nprint(c.save())"


def _says(asset: dict) -> str:
    return "\n".join(p.text for p in docx.Document(asset["path"]).paragraphs)


def _word(text: str, name: str) -> str:
    d = docx.Document()
    d.add_paragraph(text)
    d.save(name)
    return name


def _chat() -> str:
    return turns.create_conversation("x")["id"]


def test_two_chats_that_change_one_file_each_keep_their_own(scripted, folder, sandbox_ready):
    """The CV for one firm was the other firm's in both chats, and the Library had only the later one."""
    one, other = _chat(), _chat()
    aid, t1 = attach(one, scripted, _word("To COMPANY, from Priya of the two chats", "cv.docx"))
    assert run(one, t1, _change("cv.docx", "COMPANY", "Apple"))["status"] == "success"
    _, t2 = attach(other, scripted, "cv.docx")
    assert run(other, t2, _change("cv.docx", "COMPANY", "Bosch"))["status"] == "success"
    assert "Apple" in _says(versions.chat_files(one)["cv.docx"]) and "Bosch" in _says(versions.chat_files(other)["cv.docx"])
    listed = {r["id"] for r in assets.list_assets()}
    assert {versions.chat_files(c)["cv.docx"]["id"] for c in (one, other)} <= listed and aid not in listed
    mine = versions.chat_files(one)["cv.docx"]["id"]
    assert versions.head(mine) == mine                                  # what the viewer opens


def test_a_new_try_starts_from_the_file_as_it_was(conversation, scripted, folder, sandbox_ready):
    """"In Spanish, not French" translated the French one; the same change again wasn't found."""
    from primnox2.app import _carry_attachments
    _, _ = attach(conversation, scripted, _word("Good morning", "note.docx"))
    first = second_turn(conversation, "translate it to French")
    assert run(conversation, first, _change("note.docx", "Good morning", "Bonjour"))["status"] == "success"
    for says in ("Buenos días", "Bonjour"):                             # the last gives the very bytes of the first try
        again = turns.retry_turn(first, "again")["turn_id"]
        _carry_attachments(first, again)
        out = run(conversation, again, _change("note.docx", "Good morning", says))
        assert out["status"] == "success", out
        assert _says(versions.chat_files(conversation)["note.docx"]) == says
        assert _says(versions.chat_files(conversation, before_turn=again)["note.docx"]) == "Good morning"
        first = again


def test_two_files_of_one_name_in_a_message_can_both_be_opened(conversation, scripted, folder, sandbox_ready):
    scripted("ok")
    ids = []
    for total in ("100", "250"):
        (folder / total).mkdir()
        made = _word(f"Total {total}", f"{total}/invoice.docx")
        ids.append(assets.ingest_bytes(Path(made).read_bytes(), "invoice.docx")["id"])
    wait_until(lambda: all(assets.get(i)["status"] == "ready" for i in ids), what="files read")
    turn = run_turn(conversation, "Add both totals", asset_ids=tuple(ids))
    wait_for_turn(turn)
    out = run(conversation, turn, "import docx\nfor n in ('invoice.docx', 'invoice (2).docx'):\n    print(docx.Document(n).paragraphs[0].text)")
    assert "Total 100" in out["output"] and "Total 250" in out["output"], out
    said = "\n".join(m["content"] for m in context.build(conversation, "and?", turn_id=turn).messages)
    assert "--- invoice (2).docx (asset" in said


def test_a_run_that_was_stopped_while_saving_does_not_spoil_the_file(conversation, scripted, folder, sandbox_ready):
    _, turn = attach(conversation, scripted, _word("The plan", "plan.docx"))
    run(conversation, turn, "data = open('plan.docx', 'rb').read()\nopen('plan.docx', 'wb').write(data[:500])\nraise SystemExit(3)")
    assert _says(versions.chat_files(conversation)["plan.docx"]) == "The plan"
    assert run(conversation, turn, _change("plan.docx", "plan", "report"))["status"] == "success"           # in the same answer too
    assert _says(versions.chat_files(conversation)["plan.docx"]) == "The report"


@pytest.mark.parametrize("name, spelled", [("U\u0308bersicht.docx", "'\u00dcbersicht.docx'"), ("Anna's plan.docx", "'Anna\\'s plan.docx'"),
                                           ("\u00dcbersicht2.docx", "'\\u00dcbersicht2.docx'"), ("Plan3.DOCX", "'plan3.docx'"),
                                           ("plan4.docx", "os.path.join('original', 'plan4.docx')"), ("plan5.docx", "'./original/plan5.docx'")])
def test_a_file_is_brought_however_the_code_spells_it(conversation, scripted, folder, sandbox_ready, name, spelled):
    _, turn = attach(conversation, scripted, _word(f"It is here: {name}", name))
    out = run(conversation, turn, f"import docx, os\nprint(docx.Document({spelled}).paragraphs[0].text)")
    assert "It is here" in out["output"], out


def test_a_persons_main_py_is_theirs(conversation, scripted, folder, sandbox_ready):
    (folder / "main.py").write_text("print('mine')\n")
    (folder / "copy.py").write_text("raise SystemExit('not the one Python means')\n")
    attach(conversation, scripted, "copy.py")
    _, turn = attach(conversation, scripted, "main.py")
    out = run(conversation, turn, "import copy, os\nprint(os.listdir('.'))\nsaid = open('main.py').read()\nopen('main.py', 'w').write(said.replace('mine', 'yours'))")
    assert out["status"] == "success", out
    assert "yours" in Path(versions.chat_files(conversation)["main.py"]["path"]).read_text()


OTHER_WORDS = ["can u change the date in this pdf", "chnage the date to 5 may", "4000 -> 5000", "black out the names", "anonymise this",
               "Ändere das Datum in diesem PDF auf den 5. Mai", "übersetze das PDF ins Englische", "change la date du document au 5 mai",
               "cambia la fecha a 5 de mayo", "verander de datum in deze pdf", "is pdf me date change kar do",
               "Please change the date in this document and create a new PDF", "replace the address, and save it as a new file",
               "Can you change the budget and give me the new pdf",
               "change the budget to 5,000 and save it as plan-new.pdf", "I'd like the title to read Garden 2027"]
NOT_THE_FILE = ["update me on what this says", "put this in simple words", "cut the crap and tell me what this is about",
                "move the meeting to 5pm", "make it short: what is it about?", "correct me if I'm wrong but the rent is 900?",
                "edit: I meant page 3. what does it say?", "was steht in diesem PDF?", "change the date and turn it into a deck"]


def test_a_change_is_seen_in_everyday_words_and_other_languages(conversation, scripted, folder):
    _, turn = attach(conversation, scripted, pdf())
    for said in OTHER_WORDS:
        assert [s.name for s in loader.chosen(said, conversation, turn)] == ["changing-documents"], said
    for said in NOT_THE_FILE:
        assert "changing-documents" not in [s.name for s in loader.chosen(said, conversation, turn)], said


@pytest.mark.parametrize("asked, code, told_of", [
    ("take out the second picture", "from primnox_change import Change\nc = Change('plan.docx')\nc.remove(next(n for n, _, _, p in c.lines if len(c.pictures) in p))\nprint(c.save())", False),
    ("put the table into Excel", "import openpyxl\nw = openpyxl.Workbook()\nw.active.append(['Seeds', 300])\nw.save('table.xlsx')", False),
    ("change the budget to 5,000 and save it as plan-new.docx",
     "import docx\nd = docx.Document('plan.docx')\np = next(p for p in d.paragraphs if p._p.xpath('.//pic:pic'))\np._p.getparent().remove(p._p)\nd.save('plan-new.docx')", True)])
def test_pictures_are_missed_where_they_are_meant_to_stay(conversation, scripted, folder, sandbox_ready, asked, code, told_of):
    """In the same message, and when the file was attached a message earlier."""
    assert not any(review._FEWER.search(x) for x in ("change the date without losing the pictures", "don't remove the pictures", "keep the logo and only change page 2"))
    _, now = attach(conversation, scripted, word(), says=asked)
    later = _chat()
    attach(later, scripted, "plan.docx", says="What does it say?")
    for chat, turn in ((conversation, now), (later, second_turn(later, asked))):
        out = run(chat, turn, code)
        assert out["status"] == "success", out
        assert ("and the user's plan.docx has 2" in out["output"] or "before you changed it" in out["output"]) == told_of, out["output"]
