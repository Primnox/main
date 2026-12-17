---
name: spreadsheets
description: making an Excel file people can use and change
title: Excel files
example: Make an Excel file to track rent for 4 flatmates
triggers: excel file, excel sheet, excel template, excel workbook, in excel, as an excel, as excel, to excel, make a spreadsheet, create a spreadsheet, build a spreadsheet, a spreadsheet for, a spreadsheet to, a spreadsheet of, spreadsheet template, budget spreadsheet, budget sheet, workbook, xlsx file, as an xlsx, as a spreadsheet
---

Build it with `Sheet`, in `run_python`. It sets the type, colours, widths, number formats, frozen
header, filters and printing, and it stores each formula with its answer, so the sheet reads right
in every viewer.

    from primnox_docs import Sheet
    s = Sheet('budget.xlsx', theme='forest', title='Trip budget', subtitle='Three days, two people', currency='₹')
    s.table('Costs', ['Item', 'Date', 'Planned', 'Spent'],
            [['Stay', '2026-12-20', 2800, 2600], ['Food', '2026-12-20', 1900, 2150]],
            formats={'Planned': 'money', 'Spent': 'money', 'Left': 'money', 'Used': 'percent'},
            formulas={'Left': '=[Planned]-[Spent]', 'Used': '=[Spent]/[Planned]'}, total=True)
    s.chart('Costs', x='Item', y=['Planned', 'Spent'])
    s.summary([('Spent so far', 'Costs.Spent'), ('Left', 'Costs.Left')])
    print(s.save())

- `table(name, columns, rows, formats, formulas, total, note)`: one sheet each. A pandas DataFrame
  can go in place of `columns`. Formats: `text` `int` `number` `money` `percent` `date`. Percent is a
  fraction: 0.125 shows 12.5%. Dates are `'YYYY-MM-DD'`.
- `formulas` add columns. They name columns in [brackets] and use + - * / ( ). Work anything else out
  in Python and pass the values. `total=True` adds a row of real `=SUM` totals, or list the columns.
- `chart(table, x, y, kind, title)`: `column` `bar` `line` `area` `pie`. Native and editable.
- `summary([...])`: large figures on a first sheet. `'Costs.Spent'` stays linked to that column's total.
- Light themes: `executive` `forest` `ocean` `charcoal` `teal` `berry` `sage` `terracotta` `cherry` `mono`.

## What makes a sheet good

- One row is one thing; one column is one kind of value. No blank rows, no merged cells, no notes
  squeezed between rows.
- What people type and what is worked out are separate columns. Nothing that can be calculated is typed.
- Units go in the header or the format ("Weight (kg)"), never in the cell: `12 kg` is text and can't be added.
- Order the rows the way they are looked for: by date, or largest first.
- A chart answers one question, and its title says the answer or the question. Over six slices, use bars.
- For a template, put in a few believable example rows and say they are examples.
- Numbers the user did not give go in as clearly marked guesses, and you say so.

## Before you hand it over

Print two or three totals and check them against the figures you were given. Say what each sheet
holds, what to type where, and what works itself out.
