"""The look over finished work: it finds what is wrong, and is silent about what is fine."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from primnox2.artifacts import review, service
from primnox2.chat import turns
from primnox2.sandbox import doc_themes
from primnox2.tools import registry
from primnox2.tools import runtime  # noqa: F401  registers the tools

GOOD = """<!doctype html><html lang="en"><head><title>Costs</title><meta name="viewport" content="width=device-width, initial-scale=1">
<style>:root{--ink:#1b1f24;--bg:#fbfbf8;--accent:#1d3f8a}body{color:var(--ink);background:var(--bg);font:16px/1.5 system-ui}
main{max-width:720px;margin:auto;padding:24px}button{background:var(--accent);color:#fff;border:0;min-height:40px}
:focus-visible{outline:3px solid var(--accent)}</style></head><body><main><h1>Trip costs</h1>
<label for="amount">Amount</label><input id="amount" type="number"><button type="button" id="add">Add cost</button></main>
<script>document.getElementById('add').onclick=()=>localStorage.setItem('x','1')</script></body></html>"""

BAD = """<html><head><title>x</title><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">
<style>body{color:#999;background:#fff}h1{background:linear-gradient(90deg,#667eea,#764ba2);-webkit-background-clip:text;background-clip:text}
.card{border-left:4px solid #667eea;width:900px}.tiny{font-size:10px}*{outline:none}.p{animation:spin 1s linear infinite}</style></head>
<body><h1>🚀 Unlock</h1><button>✨ Go</button><input placeholder="Name"><div onclick="go()">Open</div><img src="a.png">
<p>Lorem ipsum dolor</p><script>function go(){alert('hi')}</script></body></html>"""


def test_a_good_page_gets_no_notes():
    assert review.review_html(GOOD) == []


@pytest.mark.parametrize("script, missing", [
    ("Looks.clouds('#top'); Looks.ink('li');", "Looks.clouds()"),
    ("Looks.vase('#a'); Looks.box('#b');", "Looks.box() and Looks.vase()"),
    ("Looks.sky('#top', { hour: 'dawn' });", ""),
    ("const c = Looks.mix(['#fff', 1]); Looks.pattern('#p').another();", ""),
    ("shop.Looks.browse();", ""),
])
def test_a_call_the_looks_kit_does_not_have_is_told(script, missing):
    """A made-up call stops the script, and the place it was to draw in stays empty (skills/standout-looks)."""
    notes = review.review_html(GOOD.replace("</script>", script + "</script>"))
    assert ([n for n in notes if n.startswith(f"It calls {missing}, ")] == notes and len(notes) == 1) if missing else notes == []


def test_a_bad_page_is_told_what_stops_it_working_first():
    notes = review.review_html(BAD)
    text = "\n".join(notes)
    for said in ("fonts.googleapis.com", "alert() does nothing", "filler text", "too faint", "no label (Name)", "10px is too small",
                 "Use <button>", "Focus outlines", "viewport", "900px wide", "no alt text", "gradient text", "purple gradient",
                 "emoji used as icons", "stripe", "prefers-reduced-motion"):
        assert said in text, f"missed: {said}\n{text}"
    assert "fonts.googleapis.com" in notes[0]
    assert review.of_artifact("html", BAD).count("\n- ") == review.MOST


@pytest.mark.parametrize("snippet", [
    "<script src='https://cdn.tailwindcss.com'></script>",                       # swapped for an offline copy
    "<script src='https://cdn.jsdelivr.net/npm/chart.js'></script>",
    "<label>Name <input></label>", "<input aria-label='Name'>", "<input type='hidden'>",
    "<a href='https://example.com'>a link out is fine</a>",
    "<script>function confirm(x){} confirm('mine')</script>", "<script>my.alert('x')</script>",
])
def test_it_is_silent_when_not_sure(snippet):
    assert review.review_html(GOOD.replace("</main>", snippet + "</main>")) == []


def test_odd_input_is_never_an_error():
    for content in ("", "<", "<style>{{{", "a { color: } }", "<div" * 2000, "\x00", "<style>a{color:var(--a)}:root{--a:var(--a)}</style>"):
        review.of_artifact("html", content)
    assert review.of_artifact("markdown", "# x") == "" and review.of_files(None, ["a.pptx"]) == ""
    assert review.of_files("/nowhere", ["a.pptx"]) == ""


def _deck(path, **kw):
    d = doc_themes.Deck(str(path), theme="terracotta", title="Hampi", subtitle="Three days")
    d.kpi("The trip", [("Days", "3"), ("Budget", "7,100")])
    d.chart("Money", ["Stay", "Food"], {"Spent": (2600, 2150)})
    d.bullets("Before you go", ["Carry cash", "Start early"])
    d.table("Costs", [["What", "Cost"], ["Coracle", "100"]])
    d.save()
    return path


def test_primnox_own_files_pass_their_own_check(tmp_path):
    """The makers and the check agree, or every deck would be sent back."""
    assert review.review_pptx(_deck(tmp_path / "a.pptx")) == []
    s = doc_themes.Sheet(str(tmp_path / "a.xlsx"), title="Costs", currency="₹")
    s.table("Costs", ["Item", "Planned", "Spent"], [["Stay", 2800, 2600.5], ["Food", 1900, 2150]], formats={"Planned": "money", "Spent": "money"},
            formulas={"Left": "=[Planned]-[Spent]"}, total=True).chart("Costs", "Item", "Spent").summary([("Spent", "Costs.Spent")])
    s.save()
    assert review.review_xlsx(tmp_path / "a.xlsx") == []
    d = doc_themes.Doc(str(tmp_path / "a.docx"), title="Guide", subtitle="Short")
    d.heading("One").text("Words.").bullets(["a", "b", "c"]).steps(["x", "y", "z"]).table([["A", "B"], ["1", "2"]]).callout("Cash.").save()
    assert review.review_docx(tmp_path / "a.docx") == []


def test_a_poor_deck(tmp_path):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    p = Presentation()
    for n in range(6):
        s = p.slides.add_slide(p.slide_layouts[6])
        box = s.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(.5))
        box.text_frame.word_wrap = True
        box.text_frame.text = f"Slide {n} " + "words that go on and on " * 12
        r = box.text_frame.paragraphs[0].runs[0]
        r.font.size, r.font.color.rgb = Pt(9), RGBColor(0xCC, 0xCC, 0xCC)
    off = s.shapes.add_textbox(Inches(9), Inches(1), Inches(4), Inches(1))
    off.text_frame.text = "gone"
    p.slides.add_slide(p.slide_layouts[6])
    p.save(tmp_path / "bad.pptx")
    text = "\n".join(review.review_pptx(tmp_path / "bad.pptx"))
    for said in ("Nothing on slide 7", "runs out of its box on slides 1, 2", "hangs off the edge on slide 6", "too faint", "9pt", "same layout", "all text"):
        assert said in text, f"missed: {said}\n{text}"


def test_a_poor_workbook(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Item", "Cost", "Text"])
    for i in range(30):
        ws.append([f"row {i}", 123456789.25, "1,200"])
    ws.append(["Total", 99, None])
    ws["D2"] = "=B2*2"
    wb.save(tmp_path / "bad.xlsx")
    text = "\n".join(review.review_xlsx(tmp_path / "bad.xlsx"))
    for said in ("hold no answer yet", "####: Sheet column B", "stored as text", "typed in as a number at Sheet row 32", "No formatting on Sheet", "Freeze it"):
        assert said in text, f"missed: {said}\n{text}"


def test_a_poor_document(tmp_path):
    import docx
    d = docx.Document()
    for line in ("- one", "- two", "- three", "**Bold** claim", "word " * 300):
        d.add_paragraph(line)
    d.save(tmp_path / "bad.docx")
    text = "\n".join(review.review_docx(tmp_path / "bad.docx"))
    for said in ("No real headings", "Lists typed", "Markdown left", "over 170 words"):
        assert said in text, f"missed: {said}\n{text}"


def test_the_model_is_told_in_the_tools_answer():
    cid = turns.create_conversation("review")["id"]
    make = registry.get("artifact_create").handler
    ctx = registry.ToolContext(conversation_id=cid)
    bad = make({"title": "x", "kind": "html", "content": BAD}, ctx)
    assert bad["status"] == "success" and "found things to put right" in bad["output"] and "artifact_update" in bad["output"]
    good = make({"title": "y", "kind": "html", "content": GOOD}, ctx)
    assert "found things" not in good["output"]
    # Only once: a change is not sent back again, or a small model would go round for ever.
    again = registry.get("artifact_update").handler({"id": bad["artifact_id"], "content": BAD + " "}, ctx)
    assert "found things" not in again["output"]
    assert service.get(bad["artifact_id"])["version"] == 2
    turns.delete_conversation(cid)


def test_a_figure_in_a_sheet_shows_its_answer_everywhere(tmp_path):
    import openpyxl
    s = doc_themes.Sheet(str(tmp_path / "a.xlsx"), currency="₹")
    s.table("It's costs", ["Item", "Planned", "Spent"], [{"Item": "=cmd()", "Planned": 100, "Spent": 80}, ["Food", 50, None]],
            formulas={"Left": "=[Planned]-[Spent]", "Share": "=[Spent]/[Planned]"}, formats={"Share": "percent"}, total=True)
    s.summary([("Left", "It's costs.Left")])
    s.save()
    v = openpyxl.load_workbook(tmp_path / "a.xlsx", data_only=True)
    f = openpyxl.load_workbook(tmp_path / "a.xlsx")
    assert [c.value for c in v["It's costs"][5]] == ["=cmd()", 100, 80, 20, 0.8]
    assert f["It's costs"]["D5"].value == "=B5-C5" and f["It's costs"]["A5"].data_type == "s"
    assert [c.value for c in v["It's costs"][7]][:4] == ["Total", 150, 80, 70] and f["It's costs"]["B7"].value == "=SUM(B5:B6)"
    assert v["Summary"]["B4"].value == 70 and f["Summary"]["B4"].value == "='It''s costs'!$D$7"


@pytest.mark.parametrize("bad, said", [
    (lambda s: s.table("A", ["x"], [[1, 2]]), "row 1 has 2 values for 1 columns"),
    (lambda s: s.table("A", ["x"], [[1]], formulas={"y": "=[z]*2"}), "names [z], which is not a column"),
    (lambda s: s.table("A", ["x"], [[1]], formulas={"y": "=IF([x]>1,1,2)"}), "can use [column names]"),
    (lambda s: s.table("A", ["x"], [[1]], formats={"x": "euros"}), "not one of text"),
    (lambda s: s.table("A", ["x"], [[1]]).chart("A", "x", "nope"), "no column called 'nope'"),
    (lambda s: s.table("A", ["x"], [[1]]).summary([("T", "A.x")]).save(), "not a totalled column"),
])
def test_a_mistake_in_a_sheet_says_what_to_do(tmp_path, bad, said):
    with pytest.raises(ValueError) as e:
        bad(doc_themes.Sheet(str(tmp_path / "a.xlsx")))
    assert said in str(e.value)


# ── SVG ──────────────────────────────────────────────────────────────────────
GOOD_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><defs>
<radialGradient id="skin"><stop offset="0" stop-color="#f6d3b8"/><stop offset="1" stop-color="rgb(200,150,120)"/></radialGradient>
<filter id="soft"><feGaussianBlur stdDeviation="2"/></filter></defs>
<circle cx="50" cy="50" r="40" fill="url(#skin)" filter="url(#soft)" stroke="currentColor"/>
<rect width="10" height="10" style="fill:none;stroke:#abcd"/><use href="#skin"/></svg>"""


def test_a_good_svg_gets_no_notes():
    assert review.review_svg(GOOD_SVG) == []


def test_an_svg_with_a_broken_colour_or_a_missing_gradient_is_told():
    """2026-12-20, DeepSeek Flash on Primnox Web: stop-color="#553venue" shipped,
    and the reply asked the user to say the word to fix it."""
    bad = GOOD_SVG.replace('stop-color="#f6d3b8"', 'stop-color="#553venue"').replace('filter="url(#soft)"', 'filter="url(#blur)"')
    notes = review.review_svg(bad)
    assert any("#553venue" in n and "not a colour" in n for n in notes)
    assert any('"#blur"' in n and "draws with nothing" in n for n in notes)
    assert "not well-formed" in review.review_svg("<svg><g></svg>")[0]


def test_a_change_is_told_only_what_it_broke():
    cid = turns.create_conversation("svg review")["id"]
    ctx = registry.ToolContext(conversation_id=cid)
    made = registry.get("artifact_create").handler({"title": "Banana", "kind": "svg", "content": GOOD_SVG}, ctx)
    assert "found things" not in made["output"]
    update = registry.get("artifact_update").handler
    broke = update({"id": made["artifact_id"], "content": GOOD_SVG.replace("#f6d3b8", "#553venue")}, ctx)
    assert "#553venue" in broke["output"] and "found things to put right" in broke["output"]
    # A try that leaves the same break is not told again, so nothing goes round for ever.
    again = update({"id": made["artifact_id"], "content": GOOD_SVG.replace("#f6d3b8", "#553venue") + " "}, ctx)
    assert "found things" not in again["output"]
    turns.delete_conversation(cid)


@pytest.mark.parametrize("words,asked", [
    ("Make me a 5 slide PowerPoint about why cities plant trees.", (5, 5)),
    ("5 slides on the water cycle for class 6, powerpoint", (5, 5)),
    ("I need an 8-slide deck (pptx) pitching a small bakery to a bank", (8, 8)),
    ("Create a presentation of six slides about scooters", (6, 6)),
    ("a deck, 8 to 10 slides", (8, 10)),
    ("10-12 slides on soil", (10, 12)),
    ("about 10 slides", (8, 12)),
    ("at least 12 slides please", (12, 999)),
    ("no more than 7 slides", (1, 7)),
    # Not how long the deck is to be, or not surely.
    ("make a deck about trees", None),
    ("add 3 slides about water", None),
    ("make the first 2 slides blue", None),
    ("change slide 5", None),
    ("5 slides plus a title slide", None),
    ("3 slides on soil and 4 slides on water", None),
    ("a deck on the 2026 slides in share prices", None),
    ("one slide that compares two cities", (1, 1)),
])
def test_how_many_slides_were_asked_for(words, asked):
    assert review.slides_asked(words) == asked


def test_a_deck_of_the_wrong_length_is_said(tmp_path, monkeypatch):
    """Eight were asked for, six were made, and the reply said the deck was ready."""
    from pptx import Presentation
    deck = Presentation()
    for _ in range(6):
        deck.slides.add_slide(deck.slide_layouts[6])
    deck.save(str(tmp_path / "deck.pptx"))
    monkeypatch.setattr(review, "_asked_for", lambda *a: "I need an 8-slide deck pitching a small bakery")
    assert "asked for 8 slides, counting the first and the last, and this has 6" in review.of_files(str(tmp_path), ["deck.pptx"], {}, "t", "c")
    assert "asked for 8" not in review.of_files(str(tmp_path), ["deck.pptx"], {"deck.pptx": "asset_1"}, "t", "c"), "a deck that was given is as long as it is"
    monkeypatch.setattr(review, "_asked_for", lambda *a: "a deck of 6 slides on bees")
    assert "asked for 6" not in review.of_files(str(tmp_path), ["deck.pptx"], {}, "t", "c")


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_slide_library_has_its_names_where_models_look_for_them(tmp_path):
    """`pptxgen.ShapeType.roundRect`, as half the decks of one model have it, was "undefined" and there was no file."""
    from primnox2.sandbox import workspace
    workspace.install_helpers(tmp_path, "node", "require('pptxgenjs')")
    (tmp_path / "deck.js").write_text("""const pptxgen = require('pptxgenjs'); const pptx = new pptxgen(); const s = pptx.addSlide()
      s.addShape(pptxgen.ShapeType.roundRect, { x: 1, y: 1, w: 2, h: 1 }); s.addShape(pptx.ShapeType.rect, { x: 4, y: 1, w: 2, h: 1 })
      s.addChart(pptxgen.ChartType.bar, [{ name: 'a', labels: ['x'], values: [1] }], { x: 1, y: 3, w: 3, h: 2 })
      pptx.writeFile({ fileName: 'deck.pptx' }).then(() => console.log(require('pptxgenjs').default === pptxgen))""", encoding="utf-8")
    ran = subprocess.run(["node", "deck.js"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert ran.stdout.strip() == "true", ran.stderr[-400:]
    from pptx import Presentation
    assert len(Presentation(str(tmp_path / "deck.pptx")).slides[0].shapes) == 3
