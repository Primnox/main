---
title: Skills
lead: Instructions Primnox reads when a task needs them.
---
<!-- Written by documentation/reference.py from the code. Change the code, not this page. -->

A skill is a page of instructions Primnox reads when a task needs it: how to make a deck that looks right,
how to draw a lesson, what the sandbox can't reach. Only the ones your message calls for are read, so the rest cost nothing.

## The 21 that come with Primnox

| Skill | What it's for | Read when you say things like |
|---|---|---|
| `apple-style` | Pages and apps in the style of iPhone, iPad and Mac apps | “apple style”, “apple-style”, “apple design” |
| `backend-building` | Building a server, API or database that holds up in real use | “backend”, “back end”, “back-end” |
| `computer-use` | Clicking, typing and reading in another application's window | “type into”, “click the”, “press the button” |
| `data-analysis` | Computing numbers from a CSV, table or spreadsheet | “csv”, “spreadsheet”, “excel” |
| `deep-research` | A thorough, sourced report on a topic | “deep research”, “research this”, “research report” |
| `design-routes` | Composing slides by routing through a design system, not writing code | “compose slides”, “slide layout”, “presentation layout” |
| `diagrams` | Drawing a flowchart or diagram that explains something | “flowchart”, “flow chart”, “diagram” |
| `frontend-slides` | Building a presentation as an animated HTML deck, or converting a .pptx into one | “html slides”, “html deck”, “web deck” |
| `interactive-apps` | Building a small app, page, tool or game the user keeps | “build an app”, “make an app”, “web app” |
| `make-video` | A video FILE (MP4 or GIF) drawn frame by frame in the sandbox and attached to the reply | “render a video”, “render it as a video”, “as an mp4” |
| `memory-and-recall` | Saving or finding what is known about the user, this chat, or the corpus | “remember”, “remind me”, “don't forget” |
| `motion-graphics` | Animated explainers and motion graphics that play in the panel and save as a video | “motion graphics”, “motion graphic”, “make a video” |
| `music` | Music, beats and songs made as code that play in the panel and save as an audio file | “make music”, “make some music”, “make me music” |
| `pptx` | Making, reading or editing a PowerPoint deck (.pptx) | “slide deck”, “deck of slides”, “slides on” |
| `primnox-help` | Questions about Primnox itself: what it can do, where things are, how to set them up | “primnox”, “this app”, “what can you do” |
| `running-commands` | Running code or a command, and what the sandbox cannot reach | “run the tests”, “pytest”, “git status” |
| `spreadsheets` | Making an Excel file people can use and change | “excel file”, “excel sheet”, “excel template” |
| `themed-documents` | Making a PDF, Word document or styled chart | “pdf”, “docx”, “word document” |
| `ui-design` | Making any page, app or screen look designed, not generated | “landing page”, “homepage”, “home page” |
| `ui-feel` | Motion, presses, drags and timing, so a screen feels good to use | “micro-interaction”, “micro interaction”, “microinteraction” |
| `writing-messages` | Writing an email, mail, message or reply for the user | “email”, “e-mail”, “mail to” |

## Add one

**Settings › Tools › Find** lists skills from a known collection. You read the whole skill before adding it, and
**Remove** takes it away again. Ask for one in a chat and Primnox can look for it too; installing always asks you.

In a Code session, a project's own skills work as commands: see [Commands and skills](code-customise.html).

## Write one

A skill is a folder with a `SKILL.md`:

```markdown title="SKILL.md"
---
name: release-notes
description: writing release notes in our style
triggers: release notes, changelog entry, what's new
---

Write for someone who uses the app, not someone who builds it.
One line for each change, starting with what they can now do.
```

`triggers` are the words that bring it in. Keep them specific: a trigger as common as "write" would read the skill in
chats that have nothing to do with it.
