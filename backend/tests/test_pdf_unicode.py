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
