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
| Scanned PDF | Read, ask about: on Windows with any model, on Linux and macOS with one that can see ([more](#scanned-pdfs)) |
| Pictures | View; on Windows, Primnox reads the text in them |
| Text and code | Read, ask about |
| Sound and video | Play |

## Pages, charts and pictures in a file

Ask about a page by its number: "what's on page 3?", "compare pages 2 to 4". It works with any model, for a PDF's pages and a deck's slides. The number is the page's place in the file, which can differ from the one printed on it.

A model that can see also gets pages of a PDF as pictures: those with a chart, a drawing or a photo, up to four with a message. The page you name comes first, then those that speak of what you ask. It gets the pictures in a Word or PowerPoint file too. It can look at another page whenever you ask, also later in the chat, and at a picture you sent earlier.

- **A model that only reads words** gets the words. [Models](models.html) says how to choose another.
- **With the [Privacy Mirror](privacy.html#the-privacy-mirror) on** a hosted model gets a file's words only, because the Mirror can't hide anything in a picture. A model on your computer still sees the pages.
- **Charts made in Word or PowerPoint** are drawings, not pictures, so they aren't shown. Save the file as a PDF, and they are.
- A PDF you attached before this was there has no page numbers in its text. Naming a page still works.

## Scanned PDFs

The pages of a scan are pictures. On Windows, Primnox reads the words on them when you attach the file, with the text reader that is built into Windows, and you can ask about it like any other. This happens on your PC: the pictures of the pages aren't sent anywhere. The words go to the model you have chosen, as with any file. A model that can see also gets some of the pages themselves, unless the Privacy Mirror is on.

- A letter or a figure can be read wrong. Check amounts, dates and names against the page.
- A page that was put in upside down or sideways is turned the right way.
- It reads the languages set up in Windows (**Settings › Time & language › Language & region**), of the 25 that Windows can read: English, German, French, Spanish, Russian, Chinese, Japanese, Korean and others, but not Hindi or Arabic. Handwriting mostly doesn't work.
- Only pages that are a picture are read this way. A chart or a photo on a page of ordinary text needs [a model that can see](#pages-charts-and-pictures-in-a-file).
- After a minute and a half you can ask about the pages read so far. Primnox says which are missing and reads the rest of a long scan afterwards, on its own.
- Scans that were in your Library already are read the next time Primnox starts.
- A PDF locked with a password can't be opened. Attach a copy without one.
- On Linux and macOS Primnox can't read the words itself. A model that can see gets up to eight pages with your message and looks at more when it needs them. With any other, or with the Privacy Mirror on, Primnox says that the scan can't be read, unless the scanner saved the words in the file.

## Change a PDF or Word file

Attach it and say what should be different: "change the budget to 5,000 euros", "translate this PDF into French", "put this logo in place of the old one". Primnox changes the file you gave it. Pictures, fonts, tables and layout stay as they are, and you get a new version with the old one kept. Afterwards it counts the pictures, so that a change that lost one can be done again from your original.

- **A scanned PDF** can't be changed this way: its words are part of a picture. Where Primnox could [read it](#scanned-pdfs), ask for a new document with the same words.
- **In a PDF, longer words need room.** If they don't fit where the old ones stood, Primnox doesn't squeeze them in. Shorten them, or change the Word file the PDF was made from.
- **New words in Arabic, Hebrew, Hindi, Thai and similar scripts** can't be written into a PDF, because their letters join, stack or run from the right. Primnox makes a new Word document instead. Translating such a PDF into English works, and so does changing a Word file in these scripts.
- **A PDF's design** (colours, layout) can't be changed in place. Ask for a new version, and the pictures go into it.
- **A word or number is changed where it stands by itself.** 400 becomes 500, and 1,400 stays. If you want that changed too, name it.
- **Words you can't see are left alone.** What lies under a black bar, or in a layer that is switched off, is still in the PDF and can be copied out of it. If that is what you wanted changed, Primnox says so.
- **Comments, charts and SmartArt in a Word file** can't be changed. Primnox names them if the old words are still in there.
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
