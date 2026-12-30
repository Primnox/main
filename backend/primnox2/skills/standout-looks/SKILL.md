---
name: standout-looks
title: Standout looks
description: 3D, glass, shader, pixel, ASCII, hand-drawn or isometric looks
example: Make a page for my tea shop that looks drawn by hand
triggers: make it unforgettable, unforgettable page, unforgettable site, unforgettable website, unforgettable landing page, page people remember, page people will remember, site people remember, website people remember, wow factor, jaw-dropping, jaw dropping, showstopper, never seen before, out of this world, visually stunning, visually striking, award-winning site, award-winning website, creative website, experimental website, make my site stand out, make this page stand out, make the page stand out, make the site stand out, website that stands out, page that stands out
with: ui-design, ui-feel
pairs: apple-style, interactive-apps, backend-building
spare: Another card, Who wins, Choose, What goes together, What the kit draws
---

# A look people remember

ui-design decides what the page is, ui-feel how it answers a hand. This adds the one thing people remember, and keeps it from
spoiling the rest. Each look has a card: what makes it good, and a page that works to start from. The card this message calls for is
at the end of this.

## Another card

Before you write the code of a look whose card isn't here: `read_skill {"name": "standout-looks", "file": "cards/glsl-studies.md"}`

## Who wins

When two rules disagree: 1. What the person asked for. 2. The project's own look, type and components. 3. apple-style, when it was asked for.
4. A card here, in the one place its look lives. 5. ui-design, everywhere else. 6. A library's own docs: how to call it, never how the
page should look.

## Choose

| The subject or the wish | Card | In an artifact |
|---|---|---|
| a screen that exists and looks generated | `unslop` | yes |
| "what is wrong with this design?", the last pass | `impeccable` | yes |
| the anatomy or measurements of a part | `dimensional-drawing` | yes |
| an ordinary app out of solid, known parts | `shadcn-ui` | its rules, as plain HTML |
| a surface that answers the pointer: ripples, fluid | `canvas-ui` | `Looks` |
| controls that float over pictures or maps | `liquid-glass` | `Looks` |
| paper, pen, school, craft, a friendly notebook | `looseleaf` | `Looks` |
| a story told by scrolling, parts moving in order | `gsap` | `Looks` |
| words that write themselves, a signature | `tegaki` | `Looks` |
| a calm line figure that answers the pointer | `hairline` | `Looks` |
| terminals, code, plain text with some life | `ascii` | `Looks` |
| patterns, covers, a different one every time | `css-doodle` | `Looks` |
| paint, ink, dye, mixing colours | `spectral` | `Looks` |
| a material or a natural thing, drawn by formula | `glsl-studies` | `Looks` |
| a place: a city, a route, a wedding | `maptoposter` | only from real map data |
| an object to turn round and look at | `three-js` | `Looks` |
| games, nostalgia, tiny worlds | `pixelcore` | `Looks` |
| how a system works, shown as a machine | `anatomy` | `Looks` |
| sky, weather, flight, calm | `cloud-lab` | `Looks` |

## Work in this order

1. **Say why.** Finish this sentence: "It looks like this because the subject …". No answer means the wrong look: take another, or
   a plain drawing. "Because it is cool" is not an answer.
2. **One lead, one support at most.** The lead is large, in one place, and shows something true. A support is quieter and never
   beside it. `unslop` and `impeccable` are not looks: the first goes before any look, the second after.
3. **Build the page without it.** Real words, working controls, all four states. It has to be good with the look switched off,
   because for some people it will be.
4. **Read the card, then add the look** in its one place. Change its subject, words, colours and numbers to this page's: an example
   pasted as it stands is one more template.
5. **Go through it once more**, desktop and phone. Mend what is broken, name the weakest part, better it once.

## What goes together

- One material a page. Glass with paper, pixels with smooth 3D, or ASCII with chrome cancel each other out.
- These do go: `gsap` moving any one of them, `spectral` choosing the colours of any, `tegaki` with `looseleaf`, `hairline` with
  `dimensional-drawing`, `ascii` with `shadcn-ui`, `cloud-lab` behind `liquid-glass`.
- One canvas that moves by itself on a screen. The rest move only when touched.
- One owner for each property: what a script moves has no CSS transition.
- Never on forms, tables, settings, checkout or running text.

## The floor, under every look

- An artifact has no network: a `<script src>` for three.js, GSAP or another library of that kind draws nothing there. The
  kit is the one that works.
- Words are real HTML over the drawing, 4.5:1 against the brightest and darkest thing that passes behind them. Give them quiet
  ground: an empty part of the picture, or a solid panel.
- A canvas that says something has `role="img"` and an `aria-label` of what it shows; one that is only mood has `aria-hidden="true"`.
- Reduced motion shows one still, composed frame. Off the screen it sleeps. Without WebGL there is a still picture in its place.
- At most 2 pixels per pixel, half that for heavy shaders. A laptop with no graphics card must still scroll.
- Seeded randomness (`Looks.rng(7)`): the same seed gives the same picture. No `Math.random()` while drawing.

## The kit

`<script src="https://primnox.tech/kit/looks.js"></script>` gives the page `Looks`, which does the drawing. Primnox writes it into the page, so
it works offline and in the saved file. **Make it an `html` page, also when one picture is asked for**: in an `svg`, a `design` or a board the kit can't draw. Tag first, then your script. The card has the calls: use them as they stand and put your work into
the subject. **The example is somebody else's page**: every word, name and colour of it is replaced by ones for this subject. Never write out again what the kit draws, and keep the CSS under 30 short lines, each rule once: the kit is the look. `Looks.play(canvas, (t, w, h, k) => …)` and `Looks.rng(seed)` are there for a canvas of your own.

## What the kit draws

`ink` and `sketch` lines by hand, with 66 ready pictures from a loaf to a bicycle · `write` handwriting · `sky` · `material` silk, water, smoke, marble, embers · `shader` · `field` grass, wheat,
flowers · `story` scrolling, a ready picture for each line · `figure` isometric lines, with 5 ready places · `ascii` · `pattern` · `poster` routes · `object` 3D, with 15 ready things from a mug to a lighthouse · `pixels`, with 6 ready scenes · `glass` · `machine` cut open, 5 that run ·
`drawing` dimensions · `mix` paint. Read the card of the one you take: it has the arguments.

## In a Code session

Look at `package.json` first and use what is there. The card names the package and the command. All of it is other people's code: say
in a sentence what you add, from whom and under which licence, keep the version it installs, read what landed before you build on
it, and check a call you are unsure of in the installed files, not from memory. Nothing to install, or the install is refused: use the kit.
`code_write` with the content `skill:standout-looks/kit/looks.js` puts it in the project as it is; load it before your script. Look at
the page with `code_browser`, wide and as a phone, before you say it is done.

## Before you hand it over

- [ ] Can you finish "it looks like this because …" for this page and no other?
- [ ] Look switched off: still a good page? Reduced motion: a composed still?
- [ ] Every word readable at the worst moment of the movement, on a phone too.
- [ ] One lead. Whatever else moves by itself is gone.
- [ ] Nothing of the card's example is left: its subject, words and colours are all this page's.
- [ ] No year, number, name or price that nobody gave you.
