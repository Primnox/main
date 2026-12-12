"""A formula nobody has calculated shows as its formula, not as an empty cell."""
import openpyxl
import pytest

from primnox2.assets import preview
from primnox2.tools import files


@pytest.fixture
def workbook(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["item", "amount"])
    ws.append(["a", 2])
    ws.append(["b", 3])
    ws.append(["total", "=SUM(B2:B3)"])
    path = tmp_path / "sales.xlsx"
    wb.save(path)
    return path


def test_preview_shows_the_formula_not_a_blank(workbook):
    sheet = preview._spreadsheet(workbook)["sheets"][0]
    assert sheet["rows"][-1] == ["total", "=SUM(B2:B3)"]


def test_the_model_reads_the_formula_not_a_blank(workbook):
    text = files._sheet_text(workbook)
    assert "total | =SUM(B2:B3)" in text


def test_plain_values_are_untouched(workbook):
    sheet = preview._spreadsheet(workbook)["sheets"][0]
    assert sheet["header"] == ["item", "amount"]
    assert sheet["rows"][0] == ["a", "2"]
