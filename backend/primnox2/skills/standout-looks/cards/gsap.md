---
triggers: gsap, greensock, scrolltrigger, scroll trigger, scroll animation, scroll animations, scroll-driven, scroll driven, scrollytelling, animate on scroll, animates on scroll, as you scroll, as i scroll, pinned section, splittext, animation timeline, timeline animation, while you scroll, scroll story, scrolling story, story as you scroll, scroll through the story
---
# gsap: many parts moving as one

GSAP by GreenSock, github.com/greensock/GSAP. Free, commercial use included, under its own licence (gsap.com/standard-license), not MIT.
The kit's story is Primnox's own.

**Take it for** a story told by scrolling, or several parts whose order matters. **Not for** one fade or a hover: that is CSS (ui-feel).

- **Write the sentence first**: "the seed drops, the root goes down, then the leaf opens". Each clause is a step. No sentence, no timeline.
- **Overlap.** The next step starts before the last one ends, by a third of it. End to end looks like a slideshow.
- **Scroll moves the hand of a clock**, it doesn't fire things. Going back plays it back. Never take the scroll over or slow it down.
- **At most one pinned part on a page**, two to three screens long, and something changes on every tenth of it.
- What is on the first screen is there without script. Reduced motion shows the finished picture with all its words.

## In an artifact

**How something is made or done, step by step, a history, a day, a journey: always this way.** `Looks.story('#box', { pictures: ['wheat', 'bowl', …], fill, accent })` keeps the box on the screen while the page is scrolled past. The `.say` lines take turns, and each line has its picture, which
draws itself and fills with colour while you scroll. One picture for each line, four to six lines, no other parts; `fill` is one colour or one for each picture. Ready: `bread flour water dough kneading slice egg drop seed box gear hammer croissant cake cup teapot pot bottle apple fish cat dog bird flower leaf plant tree house shop bicycle boat car book pencil letter camera guitar lamp clock key scissors yarn mountain sun moon cloud heart star wheat bowl oven milk glass pizza bee rocket train plane shirt shoe gift umbrella laptop phone dumbbell paw`. No other name has a picture: take the nearest.

```html
<style>
  body { margin: 0; background: #f8f1e1; color: #3a2a1e; font: 18px/1.5 Charter, Georgia, serif; } header, footer { max-width: 40ch; margin: auto; padding: 18vh 24px; text-align: center; } h1 { font-size: clamp(34px, 6vw, 56px); line-height: 1.05; margin: 0 0 12px; }
  .say { font: 500 clamp(22px, 3.4vw, 32px)/1.25 Charter, Georgia, serif; }
</style>
<header><h1>A pot of tea, properly</h1><p>Five minutes, and four of them are waiting.</p></header>
<section id="tea">
  <p class="say">Pick two leaves and the bud</p><p class="say">Warm the pot first</p><p class="say">Four minutes. Not three.</p><p class="say">Pour, and sit down</p>
</section>
<footer><p>That was all of it.</p></footer>
<script src="https://primnox.tech/kit/looks.js"></script>
<script>
  Looks.story('#tea', { pictures: ['leaf', 'teapot', 'clock', 'cup'], fill: ['#8fae5d', '#c98b4b', '#e2b65a', '#b8573c'], accent: '#6f8f5a' });
</script>
```

## Another way: one picture whose parts move

**Only when one single thing changes before your eyes**, like a seed that opens, and you draw well: `Looks.story('#box', steps)`, one large SVG with a class on each part that moves. A step is `[selector, move, from, to]`, times from 0 to 1. Moves: `draw` (a line draws itself), `grow`, `shrink`, `rise`, `drop`, `left`, `right`,
`turn`, `show`, `hide`, or keyframes. A fifth entry is the point it grows from, in the picture's own units. The `.say` lines are never in the steps.

```html
<section id="bean">
  <p class="say">Day one: it only drinks</p><p class="say">Day four: the root goes first</p><p class="say">Day nine: it finds the light</p>
  <svg viewBox="0 0 400 420" role="img" aria-label="A bean in soil: the root grows down, then the shoot comes up and opens two leaves" fill="none" stroke-linecap="round">
    <rect x="-2000" y="210" width="4400" height="2000" fill="#6b4a35"/><path d="M-2000 210H2400" stroke="#3f2b20" stroke-width="4"/>
    <g class="roots" stroke="#efe2c4" stroke-width="7"><path d="M200 262C196 300 210 330 198 398"/><path d="M202 312C180 326 168 330 150 352"/><path d="M203 338C222 350 236 352 252 374"/></g>
    <path class="stem" d="M200 254C206 220 188 170 200 96" stroke="#5d8a3a" stroke-width="10"/>
    <path class="leaf" d="M200 100C150 100 128 70 120 40C160 38 196 62 200 100Z" fill="#7bab4d"/><path class="leaf two" d="M200 100C246 96 272 66 278 34C240 34 204 58 200 100Z" fill="#6a9b41"/>
    <ellipse class="seed" cx="200" cy="256" rx="27" ry="18" fill="#c98b4b" stroke="#8d5a2a" stroke-width="3"/></svg>
</section>
<script>
  Looks.story('#bean', [
    ['.seed', [{ transform: 'scale(.72)' }, { transform: 'scale(1)' }], 0, .25],
    ['.roots', 'draw', .28, .6],
    ['.stem', 'draw', .55, .82],
    ['.leaf', 'grow', .74, .94, '200px 100px'],
  ]);
</script>
```

## In a Code session

`npm install gsap` (3.15 at the time of writing), React too: `@gsap/react`. All plugins come with it.

- `gsap.registerPlugin(ScrollTrigger, SplitText)` once. In React `useGSAP(() => {…}, { scope: ref })` cleans up; a bare `useEffect` leaks.
- One `gsap.timeline({ defaults: { ease: 'power3.out', duration: .6 } })`, steps placed with `'<.2'` or `'-=.2'`, not with delays.
- Scrubbed: `scrollTrigger: { trigger, start: 'top top', end: '+=200%', scrub: .5, pin: true }`, on the timeline, never on a tween inside it.
- All of it inside `gsap.matchMedia()`, with `(prefers-reduced-motion: no-preference)` as a condition. `ScrollTrigger.refresh()` after late pictures.
- Words: `SplitText.create(el, { type: 'lines', mask: 'lines', autoSplit: true, onSplit: (s) => gsap.from(s.lines, { yPercent: 100, stagger: .06 }) })`. Lines, not letters.
- The pointer: `gsap.quickTo(el, 'x', { duration: .4 })`, not a new tween on each move. Move `x`, `y`, `scale`, `autoAlpha`; never `top` or `width`.
