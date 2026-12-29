---
triggers: css doodle, css-doodle, generative art, generative pattern, seamless pattern, geometric pattern, pattern background, background pattern, repeating pattern, truchet, book cover pattern, wrapping paper
---
# css-doodle: patterns from a rule and a seed

After css-doodle by Yuan Chuan, github.com/css-doodle/css-doodle (MPL 2.0; what you make with it is yours). The recipe is Primnox's own and
holds none of its code.

**Take it for** covers, posters, wrapping, avatars, an empty wall, "a different one each time". **Not for** behind text: give the words a
plain field cut out of the pattern.

- **One rule, few parts.** One tile in four turns, or two shapes and three colours. More rules look like less.
- **Order and accident, about 80 to 20.** All chance is noise, none is wallpaper. Let one thing break the rule: a rare colour, one big tile.
- **Three to five colours with jobs**: ground, main, second, and a rare one on about one tile in twelve.
- **A number is a picture.** Keep the seed where people can see it, share it and go back. "Another one" is a new seed.
- Edges meet: tiles join, or the grid stops on purpose. For print save SVG, not a screenshot.

## In an artifact

```html
<style>
  .quilt { background: #f3ead8; color: #22302c; padding: 24px; font: 15px/1.5 system-ui, sans-serif; display: grid; gap: 16px; justify-items: start; }
  .quilt svg { width: 100%; height: auto; display: block; } .quilt button, .quilt a { height: 44px; padding: 0 18px; display: inline-flex; align-items: center; border-radius: 4px; border: 1.5px solid #22302c; background: none; color: inherit; font: inherit; text-decoration: none; cursor: pointer; }
  .quilt div { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; } .quilt :is(button, a):focus-visible { outline: 3px solid #c8452d; outline-offset: 2px; }
</style>
<section class="quilt" id="quilt"><svg role="img"></svg><div><button>Another one</button><a download="pattern.svg">Save as SVG</a><output></output></div></section>
<script>
{
  const root = document.getElementById('quilt'), svg = root.querySelector('svg'), save = root.querySelector('a'), NS = 'http://www.w3.org/2000/svg';
  const GROUND = '#f3ead8', INKS = ['#1f4e4a', '#1f4e4a', '#d98e32', '#8fb0a1'], RARE = '#c8452d', S = 60, COLS = 14, ROWS = 7;
  // The parts: each fills one square of 60. Quarter rounds join their neighbours whichever way they lie.
  const PARTS = ['M0 0H60A60 60 0 0 1 0 60Z', 'M0 0H60A60 60 0 0 1 0 60ZM0 0H30A30 30 0 0 1 0 30Z', 'M0 0A60 60 0 0 0 60 60A60 60 0 0 0 0 0Z', 'M0 0H60L0 60Z', 'M30 6A24 24 0 1 1 29.9 6Z'];
  function draw(seed) {
    const r = rng(seed), pick = (a) => a[Math.floor(r() * a.length)], kit = [pick([0, 1, 2]), pick([0, 1, 2, 3])], free = Array(COLS * ROWS).fill(true);
    svg.replaceChildren(); svg.setAttribute('viewBox', `0 0 ${COLS * S} ${ROWS * S}`); svg.setAttribute('xmlns', NS); svg.setAttribute('aria-label', `Pattern number ${seed}`);
    const put = (d, fill, x, y, size, turn) => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('fill', fill); p.setAttribute('stroke', fill); p.setAttribute('stroke-width', .7); p.setAttribute('fill-rule', 'evenodd'); p.setAttribute('transform', `translate(${x * S} ${y * S}) scale(${size}) rotate(${turn * 90} 30 30)`); svg.append(p); };
    put(`M0 0H${COLS * S}V${ROWS * S}H0Z`, GROUND, 0, 0, 1, 0);
    const flow = r() * 6;                                      // neighbours turn nearly alike: this is the order
    for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) {
      if (!free[y * COLS + x]) continue;
      const big = r() < .07 && x < COLS - 1 && y < ROWS - 1 && free[y * COLS + x + 1], size = big ? 2 : 1;
      if (big) for (const [a, b] of [[1, 0], [0, 1], [1, 1]]) free[(y + b) * COLS + x + a] = false;
      const turn = r() < .8 ? Math.floor((Math.sin(x * .7 + flow) + Math.cos(y * .9 + flow) + 2) * 1.99) % 4 : Math.floor(r() * 4), rare = r() < .08;
      put(PARTS[rare && !big ? 4 : pick(kit)], rare ? RARE : pick(INKS), x, y, size, turn);
    }
    root.querySelector('output').textContent = `No. ${seed}`; URL.revokeObjectURL(save.href);
    save.href = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' }));
  }
  let seed = 1207; draw(seed); root.querySelector('button').onclick = () => draw(seed = 1 + Math.floor(Math.random() * 9999));
}
</script>
```

## In a Code session

`npm install css-doodle` (0.77), `import 'css-doodle'`, then:

```text
<css-doodle seed="1207">
  @grid: 14x7 / 100% auto / #f3ead8;
  background: @p(#1f4e4a x3, #d98e32, #8fb0a1);
  border-radius: @pn(100% 0 0 0, 0 100% 0 0);
  scale: @r(.6, 1);
</css-doodle>
```

`@p` picks, `@pn` picks in turn, `@r(a, b)` is a number between, `@i` the cell's number, `x3` a weight, `@cell(2n) { }` some cells. In React it is a custom
element: put the code in as text, with a fixed `seed`, so that the server and the browser agree.
