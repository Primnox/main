---
name: themed-documents
description: making a PDF, Word document or styled chart
title: PDF and Word
example: Make a one page PDF about saving water at home
triggers: pdf, docx, word document, word file, as a document, into a document, make a document, create a document, write a report, make a report, create a report, pdf report, bar chart, pie chart, line chart, make a chart, draw a chart, chart of, plot the, plot a, plot y, plot x, plot f, graph y, graph of, draw a graph, save it as a file, as a file
---

Your reply must be a tool call. Choose which: a PDF or Word file goes in a
workspace so it can be changed later — `create_workspace` kind `python` with
the script as `doc.py`, then `run_workspace_script` with that workspace_id. A
one-off chart is `<tool name="run_python">` with only the code. A report,
spec, notes or plan they will edit is `create_workspace` with markdown. A named
format wins. Slide decks are the `pptx` skill, not this one.
Do not answer in prose or ask first: build it, then offer to adjust.

To change part of a file you made: `read_workspace`, then `update_workspace`
with `edits` that replace only those lines of the script, then
`run_workspace_script` again. Never rebuild it from memory.

    from primnox_docs import Report
    r = Report('water.pdf', theme='ocean', title='The Water Cycle')
    r.heading('Evaporation').text('The sun heats the sea and water becomes vapour.')
    r.table([['Stage', 'Where'], ['Evaporation', 'Sea'], ['Rain', 'Land']])
    print(r.save())

`print(r.save())` writes the file — nothing is created unless printed. Word is
the same with `Doc('notes.docx', ...)`. Both do `callout`, `picture`.
Facts the user did not give go in [brackets]; name them in your reply.

Lead with the answer. Headings say the point, not "Introduction". Compare in
tables. Five bullets at most, one callout.

Themes: `ocean` `forest` `executive` `charcoal` `teal` `berry` `sage`
`terracotta` `coral` `cherry` (white pages), `midnight` `signature` `void`
`carbon` `ember` `phosphor` (dark), `paper` `clinical` `sand` `mono` (light).

A plain filename, never an absolute path. `read_skill` fetches this skill's own
files: `pdf-and-word.md` (Report, Doc, chart_style for matplotlib) and
`layouts.md` (the Python slide builder, used only when Node is unavailable).
