"""PDFs with non-Latin text must be drawn in a font that has the glyphs.

reportlab's Helvetica is Latin-1: Hindi or Chinese in it is black squares, and
the model reports a finished file. The check reads the fonts a PDF names and the
text it extracts, which is what a reader would see go wrong.
"""
from pathlib import Path

import pytest

pytest.importorskip("reportlab")
pypdf = pytest.importorskip("pypdf")

from primnox2.sandbox import doc_themes  # noqa: E402

needs_fonts = pytest.mark.skipif(
    not Path("C:/Windows/Fonts/msyh.ttc").is_file(), reason="system fonts are Windows-only here")


def _fonts_and_text(path):
    reader = pypdf.PdfReader(str(path))
    names, text = set(), ""
    for page in reader.pages:
        for f in (page["/Resources"].get("/Font") or {}).values():
            names.add(str(f.get_object()["/BaseFont"]))
        text += page.extract_text()
    return names, text


def test_latin_text_stays_in_helvetica(tmp_path):
    r = doc_themes.Report(str(tmp_path / "a.pdf"), title="Café report")
    r.text("Naïve résumé — “quoted”.")
    names, _ = _fonts_and_text(r.save())
    assert all("Helvetica" in n for n in names), names


@needs_fonts
@pytest.mark.parametrize("sample,family", [
    ("水循环从蒸发开始", "YaHei"),
    ("한국어 문서입니다", "Malgun"),
    ("पानी का चक्र", "Nirmala"),
    ("Круговорот воды", "SegoeUI"),
])
def test_other_scripts_get_a_font_that_has_them(tmp_path, sample, family):
    r = doc_themes.Report(str(tmp_path / "b.pdf"), title=sample)
    r.heading(sample).text(sample).bullets([sample]).table([[sample, "x"], [sample, "y"]])
    names, text = _fonts_and_text(r.save())
    assert sample.split()[0][:2] in text, "the words should extract back out"
    assert any(family.lower() in n.lower() for n in names), names


@needs_fonts
def test_the_sandbox_can_read_the_fonts(sandbox_ready):
    """The model builds PDFs inside the sandbox, where file access is narrower."""
    from primnox2.sandbox import manager, permissions
    code = ("for f in ('msyh.ttc', 'segoeui.ttf', 'Nirmala.ttc', 'malgun.ttf'):\n"
            "    print(f, len(open('C:/Windows/Fonts/' + f, 'rb').read(16)))\n")
    result = manager.execute(code=code, runtime="python",
                             manifest=permissions.manifest_for("python", permissions.SAFE, timeout_s=60))
    out = (result.get("stdout") or "") + (result.get("stderr") or "")
    assert "msyh.ttc 16" in out and "Nirmala.ttc 16" in out, out


# ── what people in India write (found 2026-12-31: every ₹ was a black square, on every computer) ──
def _fonts_of(monkeypatch, make) -> list[tuple[str, str]]:
    """Every letter that was drawn, with the font it was drawn in."""
    from reportlab.platypus import paragraph
    seen = []
    real = paragraph.Paragraph.__init__

    def init(self, text, style=None, *a, **kw):
        import re as _re
        from html import unescape
        now = style.fontName
        for piece in _re.split(r"(<[^<>]*>)", str(text)):
            if piece.startswith("<"):
                now = _re.search(r'name="([^"]+)"', piece).group(1) if piece.startswith("<font") else style.fontName if piece == "</font>" else now
            else:
                seen.extend((ch, now) for ch in unescape(piece))
        real(self, text, style, *a, **kw)
    monkeypatch.setattr(paragraph.Paragraph, "__init__", init)
    make()
    return seen


def test_the_rupee_is_a_rupee(tmp_path, monkeypatch):
    drawn = _fonts_of(monkeypatch, lambda: doc_themes.Report(str(tmp_path / "a.pdf"), title="Invoice").text("Pay ₹5,103 now").table([["Item", "Rate (₹)"], ["Bread", "₹180"]]).save())
    signs = [font for ch, font in drawn if ch == "₹"]
    assert len(signs) == 3 and all(doc_themes._draws(f, "₹") for f in signs)
    # And only the sign: the figures beside it look like all the others.
    assert {font for ch, font in drawn if ch in "5108"} == {"Helvetica"}


def test_a_sentence_in_two_scripts_has_a_font_for_each(tmp_path, monkeypatch):
    words = "हर दिन 135 litres पानी, Save ₹200 &amp; more <b>जल</b>"
    if not doc_themes._draws(doc_themes._pdf_font("पानी"), "प"):
        pytest.skip("no font for Hindi on this computer")
    drawn = _fonts_of(monkeypatch, lambda: doc_themes.Report(str(tmp_path / "a.pdf")).text(words).bullets([words]).callout(words).save())
    assert drawn and not [(ch, f) for ch, f in drawn if not doc_themes._draws(f, ch)]


@pytest.mark.parametrize("text", ["पानी", "నీరు", "நீர்", "ನೀರು", "জল", "પાણી"])
def test_an_indian_script_is_not_given_the_font_of_another(text):
    font = doc_themes._pdf_font(text)
    if font.startswith("Helvetica"):
        pytest.skip("no font for an Indian script on this computer")
    assert all(doc_themes._draws(font, ch) for ch in text)


def test_a_word_in_two_fonts_keeps_its_signs_and_its_spaces(tmp_path):
    """The comma behind a Telugu word was drawn as some other letter, and "(पानी)" was never joined."""
    pytest.importorskip("uharfbuzz")
    hindi, other = doc_themes._pdf_font("पानी"), doc_themes._pdf_font("→")
    if hindi.startswith("Helvetica") or other in (hindi, "Helvetica"):
        pytest.skip("no two fonts to try it with on this computer")
    r = doc_themes.Report(str(tmp_path / "a.pdf"))

    def drawn(marked: str) -> list[tuple[str, str]]:
        p = r._para(marked, r._style("b", 11, "000000", sample="पानी"))
        p.wrap(400, 400)
        return [(w.fontName, w.text) for line in p.blPara.lines for w in line.words]
    alone = drawn("हिन्दी")[0][1]             # as it is joined by itself
    assert alone != "हिन्दी"
    parts = drawn(f'<font name="{other}">→</font>हिन्दी<font name="{other}">,</font> हिन्दी<font name="{other}">;</font>')
    assert "".join(t for _, t in parts) == f"→{alone}, {alone};"
    assert [f for f, _ in parts] == [other, hindi, other, hindi, other]


# ── tables (found 2026-12-31: "Monda" over "y" in a timetable) ──
DAYS = [["Day", *(f"Period {n}" for n in range(1, 7))]] + [
    [d, "Mathematics", "Social Studies", "Science (Lab)", "Hindi", "Computer Science", "Physical Education"] for d in ("Monday", "Wednesday", "Thursday")]


@pytest.mark.parametrize("rows", [
    DAYS,
    [["#", "Work", "Unit", "Qty", "Rate (₹)", "Amount (₹)"], [10, "Plumbing, sanitary and internal water supply for the whole of the house", "LS", 1, "4,50,000", "4,50,000"]],
    [["दिन", "काम"], ["बृहस्पतिवार", "पानी बचाना और पौधों को पानी देना, हर सुबह और हर शाम, बिना भूले"]],
], ids=["timetable", "bill", "hindi"])
def test_no_word_in_a_table_is_cut(tmp_path, rows):
    r = doc_themes.Report(str(tmp_path / "a.pdf"))
    r.table(rows)
    table = next(x for x in r.story if hasattr(x, "_colWidths"))
    assert sum(table._colWidths) == pytest.approx(r._doc.width)
    for row in table._cellvalues:
        for c, cell in enumerate(row):
            assert table._colWidths[c] - 12 >= cell.minWidth(), cell.text
    r.save()


def test_a_table_that_cannot_fit_is_still_as_wide_as_the_page(tmp_path):
    r = doc_themes.Report(str(tmp_path / "a.pdf"))
    r.table([["Link", *"abcdefghijklmnop"], ["https://example.com/" + "x" * 300, *(["Incomprehensibilities"] * 16)]])
    table = next(x for x in r.story if hasattr(x, "_colWidths"))
    assert sum(table._colWidths) == pytest.approx(r._doc.width) and min(table._colWidths) > 12
    r.save()
