---
name: interactive-apps
description: building a small app, page, tool or game the user keeps
title: Build an app
example: Build an app that splits the bill between 5 friends
triggers: build an app, make an app, web app, small app, single-file, calculator app, build a calculator, make a calculator, dashboard, simulator, prototype, mockup, widget, a tool that, make a game, build a game, simple game, workspace, react component, html page, javascript app
with: ui-design, ui-feel
pairs: standout-looks
---

Something to look at or use now is an artifact: `artifact_create` with kind `html`. It runs beside
the chat, keeps its versions, and the user can pin it to the sidebar like an app. Change it later
with `artifact_update`.

Use `create_workspace` only for source with several files that the user will run themselves.
Nothing in a workspace runs: it stores text.

Never store `.pdf`, `.pptx`, `.xlsx` or `.png` as text. Make those with `run_python`, which gives
a real file.

## What the page has to survive

- One self-contained file: the CSS and JavaScript are inside it. No build step, no package manager.
- No network. Fonts, images and scripts from elsewhere do not load, apart from the libraries
  `artifact_create` names. Draw with SVG, CSS or canvas.
- Plain JavaScript for a small tool. React only when there is a lot of changing state.
- Keep the data apart from the drawing: one `state`, one `render()`, one `save()`.

## Build all of it

Write the whole thing, with no "add the rest here". Think through the sums first: rounding, dates,
dividing by zero, a negative number. If the logic matters, prove it with a few lines of `run_python`.

Then say in a sentence what it does and the one thing to try first.
