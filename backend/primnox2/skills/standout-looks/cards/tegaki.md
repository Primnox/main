---
triggers: tegaki, handwriting animation, handwriting effect, animated handwriting, handwritten title, handwritten heading, handwritten logo, writes itself, write themselves, write itself, writes out by hand, animated signature, signature animation, signature effect, drawn letter by letter
---
# tegaki: words that write themselves

After Tegaki by Gokhan Kurt, github.com/gkurt/tegaki (MIT). The recipe and its letters are Primnox's own.

**Take it for** one to four words: a title, a name, a thank-you, a note in a margin. **Not for** sentences people need now, or every heading.

- **A pen follows the middle of a stroke.** Wiping a finished word into view, or drawing its outline, is not writing.
- **It keeps a hand's time**: long strokes take longer, the pen lifts for a moment between strokes, dots and crosses come after the word.
- **Once.** It writes when it comes into view and stays. No loop, no blinking caret.
- The whole word is there for a screen reader, for a copy, and for reduced motion.
- One pen for the page: the same width and ink for the word, the underline and the arrow beside it.

## In an artifact

`write(el)` turns an element's own words into strokes: a to z, spaces, `. , ! ' -`. Capitals are written small. For another alphabet use Tegaki.

```html
<style>
  .note { background: #fdfaf3; color: #1d3557; padding: 48px 24px; } .note p { font: 17px/1.5 Charter, Georgia, serif; max-width: 44ch; margin: 16px 0 0; }
  .pen { margin: 0; font-size: clamp(56px, 13vw, 128px); line-height: 1; position: relative; } .pen svg { display: block; height: 1.25em; width: auto; max-width: 100%; overflow: visible; }
  .pen path { fill: none; stroke: currentColor; stroke-width: 6.5; stroke-linecap: round; stroke-linejoin: round; } .pen .said { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>
<section class="note"><h2 class="pen" data-under>thank you</h2><p>The roof is on, the kettle works, and forty-one of you carried slates up a ladder in the rain.</p></section>
<script>
{
  // Middle lines in a box where 0 is the top of a tall letter, 60 the line and 90 the lowest tail: [width, strokes, dots and crosses].
  const A = { a: [40, 'M35 31C28 21 8 24 7 43C6 61 24 65 35 35C33 48 32 60 42 58'], b: [36, 'M7 44C20 36 27 2 17 2C8 2 8 40 9 56C16 63 32 60 32 43C32 28 16 28 10 42'], c: [32, 'M31 33C24 22 6 27 6 45C6 62 24 62 34 52'],
    d: [40, 'M34 34C26 22 7 26 7 44C7 62 28 62 35 32L37 2C36 24 33 60 43 58'], e: [33, 'M5 47C18 48 30 38 25 29C19 21 6 31 7 46C8 63 26 61 34 51'], f: [28, 'M2 52C18 46 32 4 21 2C11 2 14 60 11 80C8 92 0 84 7 72C12 62 22 58 30 54'],
    g: [39, 'M34 32C26 22 7 25 7 42C7 60 28 58 34 32C35 54 34 76 25 86C15 94 4 82 14 72C22 64 34 60 42 54'], h: [38, 'M3 46C18 38 25 4 16 2C8 2 9 40 8 59C11 38 30 24 30 40C30 52 28 60 40 57'], i: [18, 'M4 46C8 40 10 34 11 27C10 42 8 60 20 57', 'M13 12L13.5 12.5'],
    j: [20, 'M4 46C9 40 13 34 14 27C14 50 14 76 6 85C-3 92 -8 80 4 71C10 66 16 62 22 56', 'M16 12L16.5 12.5'], k: [36, 'M3 46C18 38 25 4 16 2C8 2 9 40 8 59C12 38 30 24 28 36C26 44 16 44 12 45C22 44 24 60 38 57'], l: [21, 'M3 46C18 38 26 4 17 2C7 2 6 62 23 56'],
    m: [56, 'M3 42C8 26 13 26 11 40L8 59C12 34 29 20 28 38L25 59C30 34 47 20 46 38C45 50 45 60 58 56'], n: [39, 'M3 42C8 26 13 26 11 40L8 59C13 34 31 20 30 38C29 50 29 60 41 56'], o: [38, 'M24 27C8 24 3 44 8 54C15 64 32 56 30 40C28 28 18 26 20 34C23 42 34 40 40 36'],
    p: [38, 'M4 44C9 36 13 32 13 27C12 48 10 70 7 88C9 60 12 28 24 27C38 28 32 60 14 57C24 62 32 60 40 54'], q: [38, 'M34 32C26 22 7 25 7 42C7 60 28 58 34 32C34 54 32 72 31 87C34 78 38 72 42 68'], r: [30, 'M3 46C9 40 12 30 12 25C15 32 22 33 27 31C21 42 20 60 32 56'],
    s: [30, 'M3 50C12 44 18 34 18 25C20 36 30 44 25 54C20 62 9 60 7 54C14 62 26 60 32 54'], t: [25, 'M3 46C12 38 16 20 17 8C15 28 8 62 27 56', 'M6 25C14 24 20 24 28 22'], u: [39, 'M3 42C7 36 9 32 10 27C7 42 6 58 15 58C25 58 30 40 32 27C30 42 28 60 41 56'],
    v: [35, 'M3 38C7 26 12 26 12 38C12 50 12 58 17 58C27 56 32 40 28 28C28 34 32 36 37 33'], w: [50, 'M3 38C7 26 11 28 9 42C8 56 14 60 20 56C26 50 28 38 28 30C25 46 26 58 33 58C43 56 48 40 43 28C43 34 47 36 52 33'], x: [35, 'M4 34C10 24 16 28 18 42C20 56 26 62 36 54', 'M32 27C24 34 14 48 5 58'],
    y: [38, 'M3 42C7 36 9 32 10 27C6 46 10 56 18 54C26 50 30 38 32 27C32 50 32 76 24 86C14 94 4 82 14 72C22 64 32 60 40 54'], z: [35, 'M4 34C10 26 20 26 26 28C20 42 12 50 5 58C16 52 26 60 22 74C17 90 4 86 12 74C18 66 28 60 37 56'],
    ' ': [24], '.': [16, 'M6 57L6.5 57.5'], ',': [16, 'M9 55C10 62 8 66 4 70'], '!': [18, 'M11 6C10 20 9 32 8 43', 'M7 57L7.5 57.5'], "'": [12, 'M8 4C8 9 7 13 5 17'], '-': [28, 'M5 42C12 40 18 41 24 40'] };
  const NS = 'http://www.w3.org/2000/svg', calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  function write(el, { speed = 420 } = {}) {              // speed: units of line a second
    const words = el.textContent.trim(), svg = document.createElementNS(NS, 'svg'), said = document.createElement('span'), late = []; let x = 6, first = [];
    const put = (d, dx) => { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); p.setAttribute('transform', `translate(${dx} 6)`); return p; };
    for (const ch of words.toLowerCase()) { const [w, main, more] = A[ch] || A[' ']; if (main) first.push(put(main, x)); if (more) late.push(put(more, x)); if (ch === ' ') { first.push(...late.splice(0)); } x += w - 1; }
    first.push(...late); if ('under' in el.dataset) first.push(put(`M4 84C${x * .3} 78 ${x * .6} 80 ${x - 6} 76`, 0));
    said.className = 'said'; said.textContent = words; svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('viewBox', `0 0 ${x + 8} 104`); svg.append(...first); el.replaceChildren(said, svg);
    if (calm) return;
    let at = 150; const runs = first.map((p) => { const n = p.getTotalLength(), ms = 60 + n / speed * 1000; p.style.strokeDasharray = `${n} ${n + 12}`; p.style.strokeDashoffset = n + 6;
      const a = p.animate([{ strokeDashoffset: n + 6 }, { strokeDashoffset: 0 }], { duration: ms, delay: at, fill: 'both', easing: 'cubic-bezier(.4, .1, .5, 1)' }); a.pause(); at += ms * .94 + 30; return a; });
    new IntersectionObserver((s, o) => { if (s[0].isIntersecting) { for (const a of runs) a.play(); o.disconnect(); } }, { threshold: .4 }).observe(el);
  }
  document.querySelectorAll('.pen').forEach((el) => write(el));
}
</script>
```

## In a Code session

One picture, nothing installed: `npx tegaki "thank you" --font caveat --mode once -o thanks.svg`. It is a self-contained SVG: use it in a page, a
README or, its text pasted in, an artifact. In an app: `npm install tegaki`, `import { TegakiRenderer } from 'tegaki'` and `import caveat from 'tegaki/fonts/caveat'`, then
`<TegakiRenderer font={caveat} style={{ fontSize: 48 }}>Hello</TegakiRenderer>` (`tegaki/vue`, `/svelte`, `/solid`, `/astro`; `tegaki/core` without a framework). Fonts come for
Arabic, Hebrew, Devanagari, Bengali, Japanese, Korean and Chinese too: take the one that has every letter of the words.
