---
name: ui-design
description: making any page, app or screen look designed, not generated
title: Screen design
example: Design a website for my sister’s bakery
triggers: landing page, homepage, home page, portfolio site, portfolio page, pricing page, login page, signup page, sign up page, settings page, checkout page, build a website, make a website, create a website, design a website, website for my, make a web page, build a web page, make a webpage, user interface, ui, ux, ui design, web design, frontend, front end, full stack app, full-stack app, redesign, restyle, look better, look nicer, look good, looks bad, look professional, prettier, ugly, polish the design, better design, modern design
with: ui-feel
pairs: backend-building, standout-looks
---

# Designing a screen

Inside an existing project, its own colours, type and components win over everything below.
What the user asks for wins over both.

## 1. Decide before you write code

Settle these, then tell the user the direction in one sentence:

- **Who uses it, and the one thing they came to do.** That thing is the biggest, first, and easiest to reach.
- **A direction that fits the subject** (table below). A tax tool and a party invite must not look related.
- **A signature you draw yourself**, in SVG, CSS or canvas, that only this subject could have: the product on a drawn screen, water that rises as you drink, a till receipt, a map, a clock face. It is large, it is seen first, and it shows something true. A page of words and boxes, however tidy, is not finished.
- **What the best app of this kind does.** Write down the six things its users would miss, and build them (section 6).

Plain is as much a fault as gaudy. If nobody would want to show the page to a friend, it is not done.

**Work in passes, not in your head.** Settle the direction, the colours and the sections in a few lines of thought, then write a
first version at once: real words, the signature, the main thing working. Look at it. Then add the rest in one or two passes of
edits: more features, the four states, long and empty input. Do not draft the file or its edge cases in your thoughts: only what
is written can be seen, and a page planned to the last detail and never written is worth nothing. Do no sums by hand either: keep
one list of sample data and let the page work out every total from it.

## 2. Directions to start from

Take the closest, then move the accent to a colour that belongs to the subject. Keep the contrast.

| Direction | For | Page | Surface | Text | Muted | Line | Accent | On accent | Type | Corners |
|---|---|---|---|---|---|---|---|---|---|---|
| Workbench | tools, trackers, admin | #F6F8F8 | #FFFFFF | #14191C | #56616A | #DCE2E4 | #0B6E5F | #FFFFFF | sans | 8px |
| Ledger | money, data, reports | #FBFBF8 | #FFFFFF | #1A1D22 | #5B616B | #D8DADF | #1D3F8A | #FFFFFF | sans, tabular figures | 4px |
| Reader | articles, guides, recipes | #FFFFFF | #F6F4F1 | #1E1B18 | #655E57 | #E5E0DA | #9C3A20 | #FFFFFF | serif text, sans labels | 2px |
| Studio | music, video, monitoring | #101214 | #1A1D20 | #ECEEF0 | #9DA6AF | #2C3237 | #F2B84B | #1A1300 | sans | 10px |
| Poster | launches, events, portfolios | #FFD84D | #FFE68A | #17140A | #5A4E16 | #17140A | #17140A | #FFD84D | condensed headings | 0 |
| Garden | habits, health, home | #F1F6EF | #FFFFFF | #1D2A20 | #536257 | #D2DED1 | #B0432B | #FFFFFF | rounded | 16px |
| Bench | code, hardware, logs | #0E1411 | #161E1A | #D9E6DC | #8FA597 | #26332C | #6FD08C | #08120C | mono labels, sans text | 2px |
| Civic | forms, bookings, services | #FFFFFF | #F3F4F5 | #0B0C0C | #505A5F | #B1B4B6 | #1D5FAE | #FFFFFF | sans, 18px text | 4px |
| Arcade | games, quizzes | #1B1F3B | #272C50 | #F6F4EA | #B7BAD4 | #3D4375 | #FF7A59 | #1F0D06 | rounded, heavy | 12px |

One flat page colour from top to bottom reads as a form. Give a long page two or three grounds: the page colour, a tint
of the accent, and one deep band (the accent or the text colour, very dark) with light text on it. In a tool, make one
panel the deep one.

Type is half of the look. Pick a display face with character for headings and big figures, and a plain one for text. A page
in a project may load two families from Google Fonts, with the stacks below behind them. With no network (web fonts do not
load in an artifact) use the stacks alone:

- sans: `"Segoe UI Variable Text","SF Pro Text",system-ui,sans-serif`
- serif: `Charter,"Iowan Old Style","Sitka Text",Cambria,Georgia,serif`
- rounded: `ui-rounded,"SF Pro Rounded","Segoe UI Variable Display",system-ui,sans-serif`
- condensed: `"Bahnschrift","Avenir Next Condensed","Arial Narrow",sans-serif`
- mono: `ui-monospace,"Cascadia Code","SF Mono",Menlo,Consolas,monospace`

## 3. Rules with numbers

- **Type**: text 16px at 1.5, small print 13px, never under 12px. Three or four sizes in all, with real jumps between them (16, 20, 32, and 64 to 96 for the first heading of a landing page, `clamp()` on a phone). Headings 1.1 line height, `text-wrap: balance`, `letter-spacing: -.02em` from 32px up. Lines of text 45 to 75 characters.
- **Space**: only 4, 8, 12, 16, 24, 32, 48, 64, 96. Space inside a group is at most half the space between groups. Use space to group things before you use a box.
- **Colour**: the accent is for the main action, what is selected, and what to notice. Charts and drawings use the accent and its tints, never a stock blue beside it. Green, amber and red mean something or are not used.
- **Contrast**: text 4.5:1 or more, muted text included. Large text and icons 3:1.
- **Layout**: grid with `minmax(0,1fr)` and `gap`. Works at 360px with no sideways scroll, and uses the width on a desktop instead of one thin column. Line things up on shared edges.
- **Depth**: a border or a shadow, not both. Corners: one size for controls, one for containers.
- **Controls**: 40px tall, 44px for touch. One main button per view; the others are quieter. A button says what it does: "Add expense", not "Submit".
- **Motion**: 150 to 250ms, on things that change. The signature may move, slowly (water, a clock hand), and things may arrive as they are scrolled to if they are there without script. Respect `prefers-reduced-motion`.
- **Numbers** in columns: right-aligned, `font-variant-numeric: tabular-nums`, with their unit. A number that changes uses them too, or it jitters.
- **Counts and dates**: "1 item", "2 items" (`Intl.PluralRules`). "3 hours ago" up to a week, then the date.
- **Icons**: inline SVG, one stroke width, `currentColor`. Never emoji as icons.

## 4. What makes a page look generated

Leave all of these out unless the user asks for them:

- purple or blue-to-pink gradients, gradient text, glowing blobs behind everything (light and depth that belong to the subject are fine)
- a centred headline, two buttons, then three identical cards with icons
- every block in its own rounded card with a shadow; cards inside cards
- a coloured stripe down the left of a card; a small capital label above every heading
- made-up statistics, ratings, reviews, user counts, customer quotes and logos: they are lies about a real product, however good they look. Fill that place with the product itself, or with facts the user gave. Also lorem ipsum and "John Doe"
- headlines that could sell anything ("Unlock your potential", "Seamless, powerful, simple")

Write real words about the real subject instead, with believable sample data the user can replace.

## 5. Make it work, not only look right

- Every button, link, tab and filter does its job. Leave out what you won't build.
- **Four states** for anything that holds data: empty (say what goes here and offer the first step), loading, full, and gone wrong (what happened, what to do next).
- Try it with nothing, one item, a hundred, and a very long name.
- Forms: a visible label above each field, the right input type, the error beside its field in words, and what was typed kept.
- Things the user enters are saved (`localStorage` in an artifact). Deleting offers an undo.
- `alert`, `confirm` and `prompt` do nothing in an artifact: show messages in the page.
- Keyboard: real `<button>`, `<a>` and `<label>`, a clear `:focus-visible` ring, Enter adds, Escape closes.

## 6. By kind of screen

- **Tool or tracker**: the input first, ready to type in; the result updates as they type; history below. No hero, no marketing. Then what daily use asks for: search or filter, sort, undo, keys for the main actions, a summary of how it stands, export or copy.
- **Board or list of tasks**: on each card what helps to choose: priority, due date (today and overdue stand out), a label, with only the title required. Quick add in every column, a full editor behind a click, search, counts, columns that can be added and renamed, undo. The whole card drags, not only a grip on it (from 5 px of movement, so that a click still opens it), with a clear place to drop. On a phone one column at a time, swiped, never three squeezed side by side.
- **Dashboard**: a sentence that says how things are ("A strong Tuesday: breakfast carried it"), the answer in one large figure with its change and its last two weeks as a line, then the chart that explains it, then the lists. Not six equal tiles. Every chart answers to the pointer with exact values; days can be switched or compared; what needs doing has a button that does it. Label lines directly rather than with a legend.
- **Landing page**: the first screen has a heading of two to six words that only this product could say, one line on what it is, one action, and the product itself, drawn, large and working: let them try it right there. Then five to seven sections, no two in a row alike: a before and after, how it works shown and not told, something to play with, the details people ask about, questions, a strong last section. 2,500 to 6,000 px in all.
- **Form**: one column, grouped, only what is needed, with what happens next said before the button.
- **Article or guide**: a real reading column, clear headings, pictures or tables that carry information.
- **Game**: playable within a second, the score in view, restart on one key, touch controls on a phone.

## 7. Before you hand it over

**See it.** In a Code session open the page with code_browser and look at the pictures, desktop and phone. First mend what is
broken. Then name the weakest part of the page and make it clearly better, once, and look again. The first version is never the
best one you can do.

Then go through this and fix what fails. Do not show the list to the user.

- [ ] Squint: is the most important thing the first thing seen?
- [ ] Could this page belong to any other product? If so, change the type, colour or layout until it can't.
- [ ] Is there something drawn, large, on the first screen? Would someone send this page to a friend?
- [ ] Would a person who does this every day miss anything from section 6?
- [ ] Anything from section 4 left? Take it out.
- [ ] 360px wide and 1440px wide both good; nothing cut off, nothing scrolls sideways.
- [ ] Muted text, placeholder and button text readable on their own backgrounds.
- [ ] Every control does something; keyboard works; focus shows.
- [ ] Empty, long and wrong input handled.
- [ ] Nothing claimed that nobody told you: no ratings, users, awards or quotes.
