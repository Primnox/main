---
title: Files and the Library
lead: What you upload, what Primnox makes, and the folders on your computer.
---
## The Library

Everything you attach, and everything Primnox makes for you, is in the **Library**, with tabs for files, artifacts, notes, projects, your calendar, what you have to do and lessons. Open a file to read it there; the arrow keys move to the next one.

In the Poured and Liquid [styles](chat.html#pick-a-style) your files stand on a shelf as pictures of what is in them. Swipe, press or use the arrow keys to flip through, and drop files anywhere on the page to add them. **List** shows the table instead.

Word, Excel, PowerPoint and CSV files can be changed in the viewer. Saving makes a new version, and the old ones stay.

## What it can open

| Kind | What you can do |
|---|---|
| PDF, Word, PowerPoint | Read, ask about; Word and PowerPoint can be edited, and Primnox can [change a PDF or Word file](#change-a-pdf-or-word-file) for you |
| Excel, CSV | Read, ask about, edit, or open as a [sheet](sheets.html) |
| Pictures | View; Primnox reads the text in them, where Tesseract is installed |
| Text and code | Read, ask about |
| Sound and video | Play |

## Change a PDF or Word file

Attach it and say what should be different: "change the budget to 5,000 euros", "translate this PDF into French", "put this logo in place of the old one". Primnox changes the file you gave it. Pictures, fonts, tables and layout stay as they are, and you get a new version with the old one kept. Afterwards it counts the pictures, so that a change that lost one can be done again from your original.

- **A scanned PDF** can't be changed this way: its words are part of a picture. Primnox can make a new document with the same words.
- **In a PDF, longer words need room.** If they don't fit where the old ones stood, Primnox doesn't squeeze them in. Shorten them, or change the Word file the PDF was made from.
- **New words in Arabic, Hebrew, Hindi, Thai and similar scripts** can't be written into a PDF, because their letters join, stack or run from the right. Primnox makes a new Word document instead. Translating such a PDF into English works, and so does changing a Word file in these scripts.
- **A PDF's design** (colours, layout) can't be changed in place. Ask for a new version, and the pictures go into it.
- **A signed PDF** loses its signature when it is changed, and Primnox says so.

It needs the Python libraries (**Settings › General › Python libraries**), like any PDF or Word file Primnox makes.

## Ask across your documents

Primnox builds a map of what your documents say and how the parts relate, and looks things up in it when you ask. Answers name the document they came from.

## Files on your computer

Primnox can look in six folders: Desktop, Documents, Downloads, Pictures, Music and Videos. Looking doesn't ask. Changing always does:

```text
In Downloads, put the invoices in a folder for each year.
```

You see the whole plan as one card, in plain words, before anything moves. Primnox never replaces a file and never deletes one for good: what it removes goes to the Recycle Bin.

For work inside a project folder, use [Primnox Code](code.html).
