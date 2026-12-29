---
triggers: dimensional drawing, technical drawing, component anatomy, anatomy of the component, anatomy of this component, design redlines, component spec sheet, design spec sheet, measured drawing, engineering drawing, blueprint of
---
# dimensional-drawing: one part, measured like a machine part

After dimensional-drawing by Enes Ozturk, github.com/enesozturk/dimensional-drawing (MIT). The kit below is Primnox's own.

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

```html
<style>
  .sheet { background: #fff; color: #111; overflow-x: auto; border: 1.2px solid #111; border-radius: 16px; }
  .sheet svg { display: block; width: max(100%, 720px); font: 11px Helvetica, Arial, sans-serif; }   /* on a phone the sheet scrolls inside its frame: smaller, its numbers can't be read */
  .sheet text { fill: #111; paint-order: stroke; stroke: #fff; stroke-width: 4px; }
  .sheet .o { fill: none; stroke: #111; stroke-width: 1.6 } .sheet .s { fill: #f3f3f3; stroke: #111; stroke-width: .8; stroke-dasharray: 4 3 }
  .sheet .d { stroke: #111; stroke-width: .7; fill: none } .sheet .e { stroke: #111; stroke-width: .55 }
</style>
<div class="sheet"><svg id="dd" viewBox="0 0 900 470" role="img" aria-label="Dimensional drawing of a card: paddings, heights and corners, with a table of values"></svg></div>
<script>
{
  const root = document.getElementById('dd');
  const add = (tag, at, words) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in at) e.setAttribute(k, at[k]); if (words) e.textContent = words; root.append(e); return e; };
  const line = (a, b, c, d, cls = 'e') => add('path', { d: `M${a} ${b}L${c} ${d}`, class: cls });
  const words = (x, y, s, anchor = 'middle', size = 11) => add('text', { x, y, 'text-anchor': anchor, 'font-size': size, 'letter-spacing': size < 10 ? .8 : 0 }, s);
  const head = (x, y, r) => add('path', { d: 'M0 0L-7 -2.4V2.4Z', transform: `translate(${x} ${y}) rotate(${r})`, fill: '#111' });
  // A span under 28 has its arrows outside, pointing in.
  function dimH(x1, x2, y, from, label) {
    const out = x2 - x1 < 28, s = Math.sign(y - from);
    line(x1, from + 3 * s, x1, y + 5 * s); line(x2, from + 3 * s, x2, y + 5 * s);
    out ? (line(x1 - 16, y, x1, y, 'd'), line(x2, y, x2 + 16, y, 'd')) : line(x1, y, x2, y, 'd');
    head(x1, y, out ? 0 : 180); head(x2, y, out ? 180 : 0); words((x1 + x2) / 2, y + (out ? 14 * s + 3 : 4), label);
  }
  function dimV(y1, y2, x, from, label) {
    const out = y2 - y1 < 28, s = Math.sign(x - from);
    line(from + 3 * s, y1, x + 5 * s, y1); line(from + 3 * s, y2, x + 5 * s, y2);
    out ? (line(x, y1 - 16, x, y1, 'd'), line(x, y2, x, y2 + 16, 'd')) : line(x, y1, x, y2, 'd');
    head(x, y1, out ? 90 : -90); head(x, y2, out ? -90 : 90); words(x + 9 * s, (y1 + y2) / 2 + 4, label, s < 0 ? 'end' : 'start');
  }
  const box = (x, y, w, h, r, cls, label) => { add('rect', { x, y, width: w, height: h, rx: r, class: cls }); if (label) words(x + w / 2, y + h / 2 + 3, label, 'middle', 9); };
  // The part, at its real sizes.
  const P = { W: 360, S1: 24, S2: 16, H2: 40, H3: 120, H4: 40, R1: 16, R2: 8 };
  const x = 170, y = 90, iw = P.W - 2 * P.S1, H = 2 * P.S1 + P.H2 + P.H3 + P.H4 + 2 * P.S2;
  const y2 = y + P.S1, y3 = y2 + P.H2 + P.S2, y4 = y3 + P.H3 + P.S2;
  box(x, y, P.W, H, P.R1, 'o');
  box(x + P.S1, y2, iw, P.H2, 4, 's', 'TITLE SLOT · FLEX'); box(x + P.S1, y3, iw, P.H3, P.R2, 's', 'CONTENT SLOT · FILL');
  box(x + P.W - P.S1 - 112, y4, 112, P.H4, P.R2, 's', 'ACTION · HUG');
  dimH(x, x + P.W, y - 40, y, 'W'); dimH(x, x + P.S1, y + H + 26, y + H, 'S1');
  dimV(y2, y2 + P.H2, x - 34, x, 'H2'); dimV(y3, y3 + P.H3, x - 34, x, 'H3'); dimV(y4, y4 + P.H4, x - 34, x, 'H4'); dimV(y, y + H, x - 84, x, 'H1');
  dimV(y2 + P.H2, y3, x + P.W + 22, x + P.W, 'S2');
  line(x + P.W - 5, y + 5, x + P.W + 30, y - 22, 'd'); words(x + P.W + 34, y - 22, 'R1', 'start');
  [['S1', 'pad', P.S1], ['S2', 'gap', P.S2], ['H1', '2·S1 + H2 + H3 + H4 + 2·S2', H], ['H2', 'title', P.H2], ['H3', 'content, least', P.H3], ['H4', 'action', P.H4], ['R1', 'corner', P.R1], ['R2', 'inner corner', P.R2], ['W', 'width', P.W], ['MH', 'most height', '[TBD]']]
    .forEach(([a, b, c], i) => { const ty = 116 + i * 26; words(640, ty, a, 'start'); words(676, ty, b, 'start', 10); words(876, ty, String(c), 'end'); line(640, ty + 9, 876, ty + 9); });
  words(640, 88, 'VARIABLES, PX', 'start', 9); words(24, 34, 'UI-CARD-001 · PLAN 1:1 · UNITS PX', 'start', 9);
}
</script>
```

## In a Code session

Measure the running part, not the design file: `const s = getComputedStyle(el), b = el.getBoundingClientRect()` gives `s.padding`, `s.gap`,
`s.borderRadius`, `b.height`. Name the token beside the number where the project has one. `npx skills add enesozturk/dimensional-drawing`
brings its longer guide, with exploded and detail views.

**Ruins it:** a colour, real copy in the slots, a letter on the drawing that the table lacks, labels on top of each other. Every sum closes.
