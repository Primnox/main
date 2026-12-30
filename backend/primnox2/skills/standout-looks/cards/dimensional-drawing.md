---
triggers: dimensional drawing, technical drawing, component anatomy, anatomy of the component, anatomy of this component, design redlines, component spec sheet, design spec sheet, measured drawing, engineering drawing, blueprint of
---
# dimensional-drawing: one part, measured like a machine part

After dimensional-drawing by Enes Ozturk, github.com/enesozturk/dimensional-drawing (MIT). The kit's drawing is Primnox's own.

**Take it for** a component's anatomy, a handover to a developer, a product with published sizes. **Not for** a whole page, or
anything whose sizes nobody knows.

- **Black on white, greys only.** Things differ by line weight, dashes and hatching.
- **Structure, not content.** Slots with names (`TITLE SLOT · FLEX`), never the real words. HUG is sized by what is in it, FLEX takes
  the rest, FILL is as wide as its parent.
- **Letters on the drawing, numbers in a table.** `S1` pad, `H1` height, `R1` corner, `B` border. Worked-out ones carry the sum:
  `R2 = R1 − S1`, `H1 = 2·S1 + H3`.
- **Never invent a size.** Read it from the code (or `getComputedStyle`). What isn't there is `[TBD]`, and you say so.
- One sheet: notes top left, the plan largest, details enlarged round it, the table at the right. No brand names on it.
- Outline 1.6, dimension lines .7, extension lines .55 starting 3 off the part, arrows 7 long, words 11.

## In an artifact

`Looks.drawing('#sheet', { w: 900, h: 470 })` gives `box(x, y, w, h, { r, slot })`, `across(x1, x2, y, from, name)` for a width drawn at height `y` off the edge `from`, `down(y1, y2, x, from, name)` for a height, `line`, `words(x, y, text, anchor, size)`
and `table(x, y, rows)`. Work every place out from the sizes, as below: then the drawing can't disagree with its table.

```html
<div id="sheet" style="border:1px solid #111;border-radius:16px"></div>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const P = { W: 360, S1: 24, S2: 16, H2: 40, H3: 120, H4: 40, R1: 16 }, d = Looks.drawing('#sheet', { label: 'Dimensional drawing of a card, with a table of values' });
  const x = 170, y = 90, inner = P.W - 2 * P.S1, H1 = 2 * P.S1 + P.H2 + P.H3 + P.H4 + 2 * P.S2, y2 = y + P.S1, y3 = y2 + P.H2 + P.S2, y4 = y3 + P.H3 + P.S2, right = x + P.W;
  d.box(x, y, P.W, H1, { r: P.R1 }); d.box(x + P.S1, y2, inner, P.H2, { r: 4, slot: 'TITLE SLOT · FLEX' }); d.box(x + P.S1, y3, inner, P.H3, { r: 8, slot: 'CONTENT SLOT · FILL' }); d.box(right - P.S1 - 112, y4, 112, P.H4, { r: 8, slot: 'ACTION · HUG' });
  d.across(x, right, y - 40, y, 'W'); d.across(x, x + P.S1, y + H1 + 26, y + H1, 'S1'); d.down(y, y + H1, x - 84, x, 'H1'); d.down(y2, y2 + P.H2, x - 34, x, 'H2'); d.down(y3, y3 + P.H3, x - 34, x, 'H3'); d.down(y4, y4 + P.H4, x - 34, x, 'H4'); d.down(y2 + P.H2, y3, right + 22, right, 'S2');
  d.words(24, 34, 'UI-CARD-001 · PLAN 1:1 · UNITS PX', 'start', 9); d.words(640, 88, 'VARIABLES, PX', 'start', 9);
  d.table(640, 116, [['S1', 'pad', P.S1], ['S2', 'gap', P.S2], ['H1', '2·S1 + H2 + H3 + H4 + 2·S2', H1], ['H2', 'title', P.H2], ['H3', 'content, least', P.H3], ['H4', 'action', P.H4], ['R1', 'corner', P.R1], ['W', 'width', P.W], ['MH', 'most height', '[TBD]']]);
</script>
```

## In a Code session

Measure the running part, not the design file: `const s = getComputedStyle(el), b = el.getBoundingClientRect()` gives `s.padding`, `s.gap`,
`s.borderRadius`, `b.height`. Name the token beside the number where the project has one. `npx skills add enesozturk/dimensional-drawing`
brings its longer guide, with exploded and detail views.

**Ruins it:** a colour, real copy in the slots, a letter on the drawing that the table lacks, labels on top of each other. Every sum closes.
