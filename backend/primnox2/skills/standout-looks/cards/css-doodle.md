---
triggers: css doodle, css-doodle, generative art, generative pattern, seamless pattern, geometric pattern, pattern background, background pattern, repeating pattern, truchet, book cover pattern, wrapping paper, tile pattern, tiled pattern, pattern for my, different pattern each time
---
# css-doodle: patterns from a rule and a seed

After css-doodle by Yuan Chuan, github.com/css-doodle/css-doodle (MPL 2.0; what you make with it is yours). 

**Take it for** covers, posters, wrapping, avatars, an empty wall, "a different one each time". **Not for** behind text: give the words a
plain field cut out of the pattern.

- **One rule, few parts.** One tile in four turns, or two shapes and three colours. More rules look like less.
- **Order and accident, about 80 to 20.** All chance is noise, none is wallpaper. Let one thing break the rule: a rare colour, one big tile.
- **Three to five colours with jobs**: ground, main, second, and a rare one on about one tile in twelve.
- **A number is a picture.** Keep the seed where people can see it, share it and go back. "Another one" is a new seed.
- Edges meet: tiles join, or the grid stops on purpose. For print save SVG, not a screenshot.

## In an artifact

`Looks.pattern('#box', { seed, ground, inks, rare, tiles, cols, rows, number })` draws it as SVG and gives back `another()`, `draw(seed)` and `save(name)`.
`tiles`: two or three of `quarter`, `arch`, `leaf`, `half`, `petal`, `wave`, `bar`, `ring`, `dot`, `square`, or **path data of your own in a square of 60 by 60**: a leaf, a
fish, a key from this subject makes it theirs. `inks`: a colour named twice comes twice as often. `number`: where the seed is shown.

```html
<style>
  body { margin: 0; background: #f3ead8; color: #22302c; font: 16px/1.5 system-ui, sans-serif; } main { max-width: 1000px; margin: auto; padding: 32px 24px; display: grid; gap: 20px; } h1 { margin: 0; font: 600 clamp(30px, 5vw, 48px)/1.1 Charter, Georgia, serif; }
  button { height: 44px; padding: 0 18px; border-radius: 4px; border: 1.5px solid #22302c; background: none; color: inherit; font: inherit; cursor: pointer; } button:focus-visible { outline: 3px solid #c8452d; outline-offset: 2px; }
</style>
<main><h1>Paper for the fish shop</h1><div id="sheet"></div><div><button id="more">Another one</button> <button id="save">Save as SVG</button> <output id="no"></output></div></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  const sheet = Looks.pattern('#sheet', { seed: 1207, ground: '#f3ead8', inks: ['#1f4e4a', '#1f4e4a', '#d98e32', '#8fb0a1'], rare: '#c8452d', number: '#no',
    tiles: ['quarter', 'wave', 'M6 30C18 8 40 8 48 26L58 16V44L48 34C40 52 18 52 6 30ZM18 26A3 3 0 1 0 18.1 26Z'] });      // the last one is a fish
  document.getElementById('more').onclick = () => sheet.another(); document.getElementById('save').onclick = () => sheet.save('fish-paper.svg');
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
