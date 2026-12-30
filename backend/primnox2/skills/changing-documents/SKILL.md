---
name: changing-documents
description: Changing a PDF or Word file the user already has
quiet: yes
title: Change a document
example: Edit this PDF: change the date to 5 May and keep everything else
triggers: edit this pdf, edit my pdf, edit the pdf, change this pdf, change my pdf, edit this word document, edit my word document, edit this word file, edit my word file, edit this docx, edit this document, edit my document, change this document
---

The user has a PDF or Word file and wants it changed. (If they only ask something about
it, answer in chat.) Change that file itself with `Change`. Never make it again from its
text: its pictures, fonts and layout would be lost, and the text is all you were given.
Your reply must be a `run_python` call:

    from primnox_change import Change
    c = Change('plan.pdf')
    c.replace('4,000 euros', '5,000 euros')
    print(c.save())

The file is in the folder the code starts in, under its own name; so is a picture the
user attached. `save()` keeps that name, and the user can go back to the old version.

- `print(c.show())` lists it as numbered lines, with [picture 1] where a picture is.
  Start with it when you don't know the exact words.
- `c.replace(old, new)` changes it everywhere, but not inside another word or number
  (400 stays in 1,400). `save()` names what it left, and old words that are still in the
  file where nobody sees them, as under a black bar: tell the user of those.
  `c.write(7, text)` rewrites line 7,
  `c.remove(7)` takes it out. To translate: `show()` in one run, and in the next one
  `c.write(number, 'the line translated')` for every line. The dots of a list of
  contents are shown as five; write them so: `c.write(7, 'Budget ..... 3')`.
- `c.picture(1, 'new.png')` puts another picture in the place of picture 1.
- Word only: `c.add(7, 'A new paragraph')` goes under line 7, and so does
  `c.add(7, picture='site.png', width_cm=10)`.
- PDF only: `c.place('logo.png', page=1, at='top right', width_cm=4)`. Where words stand
  already it says which places are free; `over=True` puts a stamp over them.
- Fonts and colours in Word: `python-docx` on the same file, on runs and styles. Never
  `paragraph.text = ...`: it deletes the paragraph's pictures.

A ValueError says what to do instead. `save()` says how many pictures there are and
were: fewer than before, and the user didn't ask for that, means put it right.

Only for a new document made out of it (a summary, PDF to Word) use `Report` or `Doc`
from `primnox_docs`, and bring its pictures: `pictures_from('plan.pdf')` in
`primnox_change` gives them as files for `r.picture(file, caption)`.
