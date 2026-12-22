"""Spreadsheet rows that don't hide formulas nobody has calculated.

openpyxl and xlsxwriter write a formula with no cached result; Excel works it
out on open, but nothing here does. Read with `data_only=True` such a cell is
None, so a workbook the model just built with `=SUM(B2:B9)` previewed, and was
read back to the model, as a blank column. A cell with a formula and no cached
value now shows the formula, which is true, instead of nothing, which is not.
"""
from __future__ import annotations

import io
from itertools import zip_longest
from pathlib import Path


def open_pair(source: bytes | str | Path):
    """(values workbook, formulas workbook), both read-only. Close both."""
    import openpyxl

    from . import unpacked
    unpacked.check(source, sheets=True)

    def opened(data_only: bool):
        handle = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else str(source)
        return openpyxl.load_workbook(handle, read_only=True, data_only=data_only)

    values = opened(True)
    try:
        return values, opened(False)
    except Exception:
        values.close()
        raise


def sheet_rows(values_ws, formulas_ws):
    """Rows of `values_ws`, with an uncalculated formula shown as its text."""
    for cached, written in zip_longest(values_ws.iter_rows(values_only=True),
                                       formulas_ws.iter_rows(values_only=True), fillvalue=()):
        if not written:
            yield cached
            continue
        yield tuple(
            w if (c is None and isinstance(w, str) and w.startswith("=")) else c
            for c, w in zip_longest(cached, written, fillvalue=None)
        )
