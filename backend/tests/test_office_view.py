"""What the viewer is given to draw: a file's look, not only its words."""
from __future__ import annotations

import datetime as dt
import io
import json
import os
from pathlib import Path

import pytest

from primnox2.assets import office_view, preview
from primnox2.sandbox import doc_themes


def described(path):
    return preview.describe({"id": "a", "original_name": path.name, "path": str(path), "bytes": path.stat().st_size, "mime": None})


@pytest.mark.parametrize("value, fmt, said", [
    (1234.5, "#,##0.00", "1,234.50"), (0.125, "0.0%", "12.5%"), (-5, '"₹"#,##0;[Red]-"₹"#,##0', "-₹5"), (7, "000", "007"),
    (1.5, "0.##", "1.5"), (2, "0.##", "2"), (-3.2, "0.0", "-3.2"), (1234567, '#,##0,"K"', "1,235K"), (3, "[$€-407] #,##0.00", "€ 3.00"),
    (2, "General", "2"), (2.5, "General", "2.5"), (0, '0;-0;"nil"', "nil"), (True, "General", "TRUE"), ("x", "0", "x"), (None, "0", ""),
    (dt.datetime(2026, 1, 3), "d mmm yyyy", "3 Jan 2026"), (dt.datetime(2026, 1, 3, 14, 5), "dd/mm/yyyy hh:mm", "03/01/2026 14:05"),
    (dt.datetime(2026, 1, 3, 14, 5), "h:mm AM/PM", "2:05 PM"), (dt.date(2026, 1, 3), "General", "2026-01-03"),
])
def test_a_cell_reads_as_excel_writes_it(value, fmt, said):
    assert office_view.shown(value, fmt) == said


def test_a_workbook_keeps_its_look_and_charts(tmp_path):
    s = doc_themes.Sheet(str(tmp_path / "a.xlsx"), theme="forest", title="Trip", currency="₹")
    s.table("Costs", ["Item", "Spent"], [["Stay", 2600], ["Food", 2150]], formats={"Spent": "money"}, formulas={"Half": "=[Spent]/2"}, total=True)
    s.chart("Costs", "Item", "Spent").save()
    sheet = described(tmp_path / "a.xlsx")["sheets"][0]
    g = sheet["grid"]
    assert [c.get("t") for c in g["rows"][4]] == ["Stay", "₹2,600", "1,300"] and g["rows"][4][2]["f"] == "=B5/2"
    assert g["rows"][3][0]["b"] and g["rows"][3][0]["bg"] and g["freeze"] == [4, 0] and not g["lines"]
    assert g["charts"][0]["series"][0]["values"] == [2600.0, 2150.0] and g["charts"][0]["cats"] == ["Stay", "Food"]
    assert g["charts"][0]["series"][0]["color"] == "#2C5F2D"


def test_a_formula_nobody_worked_out_merged_cells_and_hidden_sheets(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"], ws["B2"], ws["C2"] = "Wide", 2, "=B2*2"
    ws.merge_cells("A1:C1")
    wb.create_sheet("Secret").sheet_state = "hidden"
    wb.save(tmp_path / "a.xlsx")
    sheets = described(tmp_path / "a.xlsx")["sheets"]
    assert [s["name"] for s in sheets] == ["Sheet"]
    rows = sheets[0]["grid"]["rows"]
    assert rows[0][0]["span"] == (1, 3) and rows[0][1] is None and rows[1][2]["t"] == "=B2*2"


def test_a_big_workbook_still_opens_without_its_look(tmp_path, monkeypatch):
    doc_themes.Sheet(str(tmp_path / "a.xlsx")).table("A", ["x"], [[1]]).save()
    monkeypatch.setattr(preview, "MAX_STYLED_BYTES", 10)
    sheet = described(tmp_path / "a.xlsx")["sheets"][0]
    assert "grid" not in sheet and sheet["rows"]


def test_a_deck_carries_fills_type_charts_and_tables(tmp_path):
    d = doc_themes.Deck(str(tmp_path / "a.pptx"), theme="terracotta", title="Hampi", subtitle="Three days")
    d.kpi("Numbers", [("Days", "3")]).chart("Money", ["Stay", "Food"], {"Spent": (3, 5)}).table("Costs", [["What", "Cost"], ["Boat", "100"]])
    d.bullets("Points", ["One", "Two"]).save()
    v = described(tmp_path / "a.pptx")
    assert v["slides"][0]["bg"] == "#B85042" and v["width_pt"] == 960
    assert any(s.get("fill") for s in v["slides"][1]["shapes"])
    chart = next(s for s in v["slides"][2]["shapes"] if s["type"] == "chart")["chart"]
    assert chart["cats"] == ["Stay", "Food"] and chart["series"][0]["values"] == [3.0, 5.0]
    table = next(s for s in v["slides"][3]["shapes"] if s["type"] == "table")
    assert [c["text"] for c in table["rows"][1]["cells"]] == ["Boat", "100"]
    assert table["rows"][1]["cells"][1]["paras"][0]["align"] == "right" and table["rows"][0]["cells"][0]["paras"][0]["runs"][0]["b"]
    points = next(p for s in v["slides"][4]["shapes"] if s["type"] == "text" for p in s["paras"] if p.get("bullet"))
    assert points["bullet"] == "–" and points["left"] == -points["indent"] and points["runs"][0]["t"] == "One"


def test_a_plain_template_inherits_its_type(tmp_path):
    """Nothing on the slide says how big its words are: the layout and master do."""
    from pptx import Presentation
    p = Presentation()
    s = p.slides.add_slide(p.slide_layouts[1])
    s.shapes.title.text = "Title"
    s.placeholders[1].text_frame.text = "Point"
    p.save(tmp_path / "a.pptx")
    shapes = described(tmp_path / "a.pptx")["slides"][0]["shapes"]
    assert shapes[0]["size"] == 44 and shapes[0]["align"] == "center"
    assert shapes[1]["size"] == 32 and shapes[1]["paras"][0]["bullet"] == "•"


def test_a_document_is_read_in_order_with_its_pictures(tmp_path):
    from PIL import Image
    Image.new("RGB", (40, 30), (200, 10, 10)).save(tmp_path / "p.png")
    d = doc_themes.Doc(str(tmp_path / "a.docx"), title="Guide")
    d.heading("Costs").table([["What", "Cost"], ["Boat", "100"]]).steps(["Go", "Come back"]).picture(str(tmp_path / "p.png"), "Red").text("After")
    d.save()
    v = described(tmp_path / "a.docx")
    assert [b["type"] for b in v["blocks"]] == ["heading", "heading", "table", "number", "number", "image", "paragraph", "paragraph"]
    assert [b["n"] for b in v["blocks"] if b["type"] == "number"] == [1, 2]
    assert v["blocks"][2]["cells"][1][1]["align"] == "right"
    blob, kind = preview.slide_image(tmp_path / "a.docx", 0)
    assert kind == "image/png" and Image.open(io.BytesIO(blob)).size == (40, 30)
    assert preview.slide_image(tmp_path / "a.docx", 1) is None


def test_a_broken_file_says_so(tmp_path):
    for name in ("a.pptx", "a.xlsx", "a.docx"):
        (tmp_path / name).write_bytes(b"not a zip")
        assert described(tmp_path / name)["kind"] == "unreadable"


# The web reads these files with its own code (frontend/src/web/office). Both readers are held to
# the same answers: frontend/tests/webOffice.test.ts checks the other side. After a change meant to
# alter them, write them anew with PRIMNOX_WRITE_GOLDEN=1 and read the difference.
SHARED = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "fixtures" / "office"


@pytest.mark.parametrize("name", ["real.pptx", "dark.pptx", "kit.pptx", "orders.xlsx", "trip.xlsx", "notes.docx"])
def test_the_web_and_the_desktop_read_a_file_the_same(name):
    got = {k: v for k, v in described(SHARED / name).items() if k not in ("asset_id", "name", "bytes", "mime")}
    got = json.loads(json.dumps(got))
    golden = SHARED / f"{name}.json"
    if os.environ.get("PRIMNOX_WRITE_GOLDEN"):
        golden.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    assert got == json.loads(golden.read_text(encoding="utf-8"))


def test_a_file_made_by_hand_in_powerpoint_keeps_its_look():
    one, shapes, photo, numbers, last = described(SHARED / "real.pptx")["slides"]
    by = {s["text"]: s for s in shapes["shapes"] if s["type"] == "text"}
    # Coloured only by its style: these were white words on nothing.
    assert by["Rectangle"]["fill"] == "#4F81BD" and by["Rectangle"]["paras"][0]["runs"][0]["color"] == "#FFFFFF"
    assert by["Chevron"]["cut"] == "chevron" and any(s.get("line", {}).get("ends") == "e" for s in shapes["shapes"])
    assert photo["bgPic"] == 0 and any(s.get("path") for s in photo["shapes"])
    assert any(s["type"] == "image" and s["geom"] == "ellipse" for s in photo["shapes"])
    table = next(s for s in numbers["shapes"] if s["type"] == "table")
    assert table["rows"][0]["cells"][0]["fill"] == "#4F81BD" and table["rows"][4]["cells"][0]["across"] == 2
    chart = next(s for s in numbers["shapes"] if s["type"] == "chart")["chart"]
    assert chart["kind"] == "column" and chart["series"][1]["line"] and chart["series"][1]["own"] and "₹" in chart["fmt"]
    assert [s["text"] for s in last["shapes"]] == ["Read me upwards", "From the fallback"] and last["shapes"][0]["vert"] == "up"
    dark = described(SHARED / "dark.pptx")["slides"][0]
    assert dark["bg"] == "#000000" and dark["ink"] == "#FFFFFF"


def test_word_lists_are_numbered_as_word_numbers_them():
    blocks = described(SHARED / "notes.docx")["blocks"]
    said = [(b.get("mark") or f"{b['n']}.", b["text"]) for b in blocks if b["type"] == "number"]
    assert said == [("1.", "Pack"), ("2.", "Leave"), ("1.", "Plan"), ("a)", "Book the bus"), ("b)", "Book the room"), ("1.I", "Deep"),
                    ("2.", "Go"), ("1.", "A new list"), ("2.", "Its second")]
    assert any("content control" in b["text"] for b in blocks)


def test_a_file_that_will_not_open_says_why(tmp_path):
    (tmp_path / "a.docx").write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 600)
    (tmp_path / "b.xlsx").write_bytes(b"only words")
    assert "password-protected" in described(tmp_path / "a.docx")["reason"]
    assert described(tmp_path / "b.xlsx")["reason"].startswith("It may be damaged")
