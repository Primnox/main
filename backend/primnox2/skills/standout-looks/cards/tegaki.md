---
triggers: tegaki, handwriting animation, handwriting effect, animated handwriting, handwritten title, handwritten heading, handwritten logo, writes itself, write themselves, write itself, writes out by hand, animated signature, signature animation, signature effect, drawn letter by letter, in handwriting, looks handwritten
---
# tegaki: words that write themselves

After Tegaki by Gokhan Kurt, github.com/gkurt/tegaki (MIT). The kit's letters are Primnox's own.

**Take it for** one to four words: a title, a name, a thank-you, a note in a margin. **Not for** sentences people need now, or every heading.

- **A pen follows the middle of a stroke.** Wiping a finished word into view, or drawing its outline, is not writing.
- **It keeps a hand's time**: long strokes take longer, the pen lifts for a moment between strokes, dots and crosses come after the word.
- **Once.** It writes when it comes into view and stays. No loop, no blinking caret.
- The whole word is there for a screen reader, for a copy, and for reduced motion.
- One pen for the page: the same width and ink for the word, the underline and the arrow beside it.

## In an artifact

`Looks.write('.pen', { underline, colour, speed })` writes the words of an element with a pen when they come into view; they stay text. It has a to z, 0 to 9 and common signs, all in small letters.
Another script or sign is uncovered from the side in its own letters. One to four words, at 56px or more.

```html
<style>
  body { margin: 0; background: #fdfaf3; color: #1d3557; } main { max-width: 760px; margin: auto; padding: 12vh 24px; } .pen { margin: 0; font-size: clamp(56px, 13vw, 128px); } p { font: 18px/1.6 Charter, Georgia, serif; max-width: 44ch; margin: 24px 0 0; }
</style>
<main><h1 class="pen">thank you</h1><p>The roof is on, the kettle works, and forty-one of you carried slates up a ladder in the rain.</p></main>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.write('.pen', { underline: true });
</script>
```

## In a Code session

One picture, nothing installed: `npx tegaki "thank you" --font caveat --mode once -o thanks.svg`. It is a self-contained SVG: use it in a page, a
README or, its text pasted in, an artifact. In an app: `npm install tegaki`, `import { TegakiRenderer } from 'tegaki'` and `import caveat from 'tegaki/fonts/caveat'`, then
`<TegakiRenderer font={caveat} style={{ fontSize: 48 }}>Hello</TegakiRenderer>` (`tegaki/vue`, `/svelte`, `/solid`, `/astro`; `tegaki/core` without a framework). Fonts come for
Arabic, Hebrew, Devanagari, Bengali, Japanese, Korean and Chinese too: take the one that has every letter of the words.
