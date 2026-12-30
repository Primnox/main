---
name: accessibility-check
description: checking that everybody can use a page or an app, and mending what stops them
title: Accessibility check
example: Check my sign-up page for accessibility
triggers: accessibility, a11y, wcag, screen reader, screen-reader, colour contrast, color contrast, contrast ratio, keyboard navigation, alt text, aria label, aria-label, aria attribute, aria role, site accessible, website accessible, page accessible, app accessible, form accessible, more accessible, usable for blind, usable by blind, section 508
quiet: yes
topic: code
---

# Accessibility check

Somebody has to be able to do what the page is for with a keyboard, with a screen reader, at twice the size, and without telling colours apart. Check that, not a score: a tool finds about a third of it.

## How to check

1. **Name the two or three things people come to do** there. Check those from start to end.
2. **Keyboard only.** `code_browser` to open it, `code_page` to press Tab, Enter, Space, Escape and the arrows. Can you reach everything, in an order that makes sense, see where you are, and get out again?
3. **What it is called.** The controls `code_browser` lists are read from the page's names. One with no name, or three called "More", is one nobody can choose by ear.
4. **How it looks:** contrast, at 200% and at 320 pixels wide, with nothing cut off or sideways.
5. **Make it fail.** Send the form empty. Is the error said in words, beside the field, and announced?
6. If the project has `axe`, `pa11y` or a lint for it, run that too. In a chat, read the code and say what you couldn't try.

## The limits (WCAG 2.2, level AA)

- Text 4.5 to 1 against what is behind it; 3 to 1 for large text (24 px, or 18.7 px bold) and for the edges of controls. 4.49 fails.
- Things to press: at least 24 by 24 pixels, or that much room round them. 44 is kinder.
- Colour is never the only sign.
- Nothing flashes more than three times a second. Movement stops for `prefers-reduced-motion`.

## Mending it

- **The real element first:** `<button>` to do something, `<a href>` to go somewhere, `<label>`, `<dialog>`, `<table>` with `<th>`. A `div` with a click needs a role, a tab stop and keys, and still is worse.
- ARIA only for what HTML can't say. Wrong ARIA is worse than none.
- Every picture has `alt`: what it says, not that it is a picture. `alt=""` if it only decorates.
- Every field has a label you can see. A placeholder is not one. The error is joined to it with `aria-describedby`, and `aria-invalid` is set.
- A button with only an icon gets a name.
- One `<h1>`, no level skipped. `lang` on the page. A title that says where you are.
- Something opens: the focus goes in. It closes: the focus goes back.
- What changes by itself is announced: `role="status"`; for errors, `role="alert"`.
- Never `outline: none` without something better to see.

## What to hand over

A list, the worst first. For each: **who can't do what**, where it is, and the change. "Somebody using the keyboard can't close the menu", not "2.1.2 violation"; the number may follow. Mend what you were asked to, then go through step 2 again.

Never call a page "fully accessible" or "compliant". Say what you checked and what you didn't. People who use these tools every day find more.

*Built on accessibility-engineering and its checklist by Addy Osmani (github.com/addyosmani/agent-skills), MIT.*
