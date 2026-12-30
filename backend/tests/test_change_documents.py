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
