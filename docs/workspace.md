# The workspace: Docs, Slides, Design, Sheets, Data, Whiteboard

What the panel beside a chat can make and edit, asked for on 2026-12-17 from screenshots of Claude's.
A line is ticked only when it works in the app and a test or a screenshot shows it. Keep this
file true: it is the answer to "is that done?".

Every file is an artifact (`artifacts/service.py`, `web/artifacts.ts`), so it has versions, a pin,
a place in the Library, and the model can read and change it. New kinds: `sheet`, `board`,
`slides`, `design`. A Doc is `markdown`. Comments are in the artifact's saved data, not its text.

## The panel
- [x] A tab for each open file, with its own icon and colour; close, and … (rename, duplicate, pin, download, delete)
- [x] **+**: what this chat has made, then New: Docs, Slides, Design, Sheets, Data, Whiteboard; also from a chat with nothing in it
- [x] The tabs of a chat are still there when it is opened again
- [x] Full screen
- [x] Ask Primnox, in the floating bar of every kind, about the whole file or what is selected
- [x] Saves itself while you work; undo and redo; versions
- [x] Comments: on words, a cell, a thing on a board or the whole file; reply, resolve; hand one or all to Primnox
- [x] Share: copy, download, the kinds of file each can be saved as

## Docs
- [x] Blank page: Title, then Start typing
- [x] Type on the page: headings, bold, italic, strikethrough, code, links
- [x] Bulleted, numbered and check lists, with levels
- [x] Tables: add and remove rows and columns
- [x] Insert: quote, code, divider, picture, diagram, date; and / to insert while typing
- [x] Outline of the document
- [x] Editing, Suggesting (accept or reject each), Viewing

## Sheets
- [x] Name box, formula line, formulas that follow
- [x] Bold, italic, underline, strikethrough; alignment; text and fill colour; borders
- [x] Number formats: number, money, percent, date
- [x] Dropdown, person, date and checkbox cells
- [x] Charts
- [x] Several sheets: add, rename, delete, move
- [x] Insert and delete rows and columns; column width; sort; freeze
- [x] Saves as Excel and CSV (charts are left out of the Excel file)
- [x] Opens an Excel or CSV file as a sheet (the first 2,000 rows; charts are left behind)

## Whiteboard
- [x] Endless canvas: pan, zoom
- [x] Select, hand, text, sticky note, pen, shapes, connectors, stamps
- [x] Ready-made boards (retro, flowchart, kanban, mind map)
- [x] Timer
- [x] Several pages

## Slides
- [x] First slide: Title, Bullets, Image + caption, Blank
- [x] Move, resize, edit text, pictures, shapes; slide list; add, duplicate, move, delete
- [x] Themes; speaker notes; Present
- [x] Saves as PowerPoint

## Design
- [x] Artboards: Desktop, Phone, Square, Letter
- [x] Select, hand, text, artboard, note, pen, shapes; layers; align
- [x] Present; several pages; saves as PNG and SVG

## Data
- [x] Dashboard, Visual analysis, Scrollyteller, Visual short: pick one, give it data, Primnox builds it (asking is tested; what a real model builds has not been looked at)

## Not possible here
- Two people in one file at once, and sharing by link: Primnox has no server that could read it.
