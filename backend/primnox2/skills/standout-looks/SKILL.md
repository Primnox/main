---
name: standout-looks
title: Standout looks
description: 3D, glass, shader, pixel, ASCII, hand-drawn or isometric looks
example: Make a page for my tea shop that looks drawn by hand
triggers: make it unforgettable, a page people remember, wow factor, jaw-dropping, jaw dropping, showstopper, never seen before, out of this world, visually stunning, visually striking, award-winning site, award-winning website, creative website, experimental website, make my site stand out, make this page stand out, make the page stand out, make the site stand out, website that stands out, page that stands out
with: ui-design, ui-feel
pairs: interactive-apps, backend-building
---

# A look people remember

ui-design decides what the page is, ui-feel how it answers a hand. This adds the one thing people remember, and keeps it from
spoiling the rest. Each look has a card: what makes it good, a recipe that runs in an artifact, and the library for a Code session.
Cards the message calls for are already at the end of this. For any other, before you write its code:
`read_skill {"name": "standout-looks", "file": "cards/glsl-studies.md"}`

## Who wins, when two rules disagree

1. What the person asked for. 2. The project's own look, type and components. 3. apple-style, when it was asked for.
4. A card here, in the one place its look lives. 5. ui-design, everywhere else. 6. A library's own docs: how to call it, never how the
page should look.

## Choose

| The subject or the wish | Card | In an artifact |
|---|---|---|
| a screen that exists and looks generated | `unslop` | yes |
| "what is wrong with this design?", the last pass | `impeccable` | yes |
| the anatomy or measurements of a part | `dimensional-drawing` | yes |
| an ordinary app out of solid, known parts | `shadcn-ui` | its rules, as plain HTML |
| a surface that answers the pointer: ripples, fluid | `canvas-ui` | own recipe |
| controls that float over pictures or maps | `liquid-glass` | own recipe |
| paper, pen, school, craft, a friendly notebook | `looseleaf` | own recipe |
| a story told by scrolling, parts moving in order | `gsap` | own recipe |
| words that write themselves, a signature | `tegaki` | own recipe |
| a calm line figure that answers the pointer | `hairline` | own recipe |
| terminals, code, plain text with some life | `ascii` | own recipe |
| patterns, covers, a different one every time | `css-doodle` | own recipe |
| paint, ink, dye, mixing colours | `spectral` | own recipe |
| a material or a natural thing, drawn by formula | `glsl-studies` | own recipe |
| a place: a city, a route, a wedding | `maptoposter` | only from real map data |
| an object to turn round and look at | `three-js` | own recipe |
| games, nostalgia, tiny worlds | `pixelcore` | own recipe |
| how a system works, shown as a machine | `anatomy` | own recipe |
| sky, weather, flight, calm | `cloud-lab` | own recipe |

An artifact has no network: a `<script src>` for three.js, GSAP or any library not named by `artifact_create` draws nothing.
Use the card's own recipe there, never a CDN tag.

## Work in this order

1. **Say why.** Finish this sentence: "It looks like this because the subject …". No answer means the wrong look: take another, or
   a plain drawing. "Because it is cool" is not an answer.
2. **One lead, one support at most.** The lead is large, in one place, and shows something true. A support is quieter and never
   beside it. `unslop` and `impeccable` are not looks: the first goes before any look, the second after.
3. **Build the page without it.** Real words, working controls, all four states. It has to be good with the look switched off,
   because for some people it will be.
4. **Read the card, then add the look** in its one place. Change its subject, colours and numbers to this page's: a recipe pasted as it
   stands is one more template.
5. **See it**, desktop and phone (`code_browser` in a Code session). Mend what is broken, name the weakest part, better it once.

## What goes together

- One material a page. Glass with paper, pixels with smooth 3D, or ASCII with chrome cancel each other out.
- These do go: `gsap` moving any one of them, `spectral` choosing the colours of any, `tegaki` with `looseleaf`, `hairline` with
  `dimensional-drawing`, `ascii` with `shadcn-ui`, `cloud-lab` behind `liquid-glass`.
- One canvas that moves by itself on a screen. The rest move only when touched.
- One owner for each property: what a script moves has no CSS transition.
- Never on forms, tables, settings, checkout or running text.

## The floor, under every look

- Words are real HTML over the drawing, 4.5:1 against the brightest and darkest thing that passes behind them. Give them quiet
  ground: an empty part of the picture, or a solid panel.
- A canvas that says something has `role="img"` and an `aria-label` of what it shows; one that is only mood has `aria-hidden="true"`.
- Reduced motion shows one still, composed frame. Off the screen it sleeps. Without WebGL there is a still picture in its place.
- At most 2 pixels per pixel, half that for heavy shaders. A laptop with no graphics card must still scroll.
- Seeded randomness (`rng` below): the same seed gives the same picture. No `Math.random()` while drawing.

Recipes that draw on a canvas or need chance use these two. Put them in once, before the recipe:

```js
// One clock for every drawing: sharp, asleep when unseen, still for people who asked for less motion. A machine that can't keep up
// gets a coarser picture, then a still one.
function play(canvas, draw, { fps = 60, dpr = 2, start = 2 } = {}) {
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  let seen = false, id = 0, last = 0, t = start, q = dpr, was = 0, late = 0, still = false;
  const paint = () => {
    const k = Math.min(devicePixelRatio || 1, q), w = Math.round(canvas.clientWidth * k), h = Math.round(canvas.clientHeight * k);
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    draw(t, w, h, k);
  };
  const tick = (now) => {
    id = 0;
    if (!seen || document.hidden || calm.matches || still) return;
    late = was && now - was > 70 ? late + 1 : Math.max(0, late - .25); was = now;
    if (late > 4) { late = 0; q *= .6; if (q < dpr * .3) { still = true; q = dpr; paint(); return; } }
    if (now - last >= 1000 / fps - 2) { t += Math.min(.1, (now - last) / 1000); last = now; paint(); }
    id = requestAnimationFrame(tick);
  };
  const wake = () => { paint(); if (!id) { last = performance.now(); was = 0; id = requestAnimationFrame(tick); } };
  new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); }).observe(canvas);
  new ResizeObserver(wake).observe(canvas);
  document.addEventListener('visibilitychange', wake); calm.addEventListener('change', wake);
}
const rng = (s) => () => { s = s + 0x6D2B79F5 | 0; let x = Math.imul(s ^ s >>> 15, 1 | s); x = x + Math.imul(x ^ x >>> 7, 61 | x) ^ x; return ((x ^ x >>> 14) >>> 0) / 4294967296; };
```

## In a Code session

Look at `package.json` first and use what is there. The card names the package and the command. All of it is other people's code: say
in a sentence what you add, from whom and under which licence, keep the version it installs, read what landed before you build on
it, and check a call you are unsure of in the installed files, not from memory. If the install is refused, use the recipe.

## Before you hand it over

- [ ] Can you finish "it looks like this because …" for this page and no other?
- [ ] Look switched off: still a good page? Reduced motion: a composed still?
- [ ] Every word readable at the worst moment of the movement, on a phone too.
- [ ] One lead. Whatever else moves by itself is gone.
- [ ] The recipe's sample subject, words and colours are all replaced.
