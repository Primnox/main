---
triggers: gsap, greensock, scrolltrigger, scroll trigger, scroll animation, scroll animations, scroll-driven, scroll driven, scrollytelling, animate on scroll, animates on scroll, as you scroll, as i scroll, pinned section, splittext, animation timeline, timeline animation
---
# gsap: many parts moving as one

GSAP by GreenSock, github.com/greensock/GSAP. Free, commercial use included, under its own licence (gsap.com/standard-license), not MIT.
The recipe is Primnox's own.

**Take it for** a story told by scrolling, or several parts whose order matters. **Not for** one fade or a hover: that is CSS (ui-feel).

- **Write the sentence first**: "the seed drops, the root goes down, then the leaf opens". Each clause is a step. No sentence, no timeline.
- **Overlap.** The next step starts before the last one ends, by a third of it. End to end looks like a slideshow.
- **Scroll moves the hand of a clock**, it doesn't fire things. Going back plays it back. Never take the scroll over or slow it down.
- **At most one pinned part on a page**, two to three screens long, and something changes on every tenth of it.
- What is on the first screen is there without script. Reduced motion shows the finished picture with all its words.

## In an artifact

`scene(el, steps)`: each step is `[selector, keyframes, from, to]`, with from and to between 0 and 1 of the way through the pinned part.

```html
<style>
  .story { height: 320vh; background: #f4efe3; color: #2b2a22; } .story .pin { position: sticky; top: 0; height: 100vh; display: grid; place-items: center; overflow: hidden; }
  .story svg { width: min(92vw, 560px); height: 76vh; } .story .say { position: absolute; left: 24px; right: 24px; top: 7vh; text-align: center; margin: 0; font: 500 clamp(22px, 3.4vw, 34px)/1.2 Charter, Georgia, serif; }
  .story .say + .say { opacity: 0; }
</style>
<section class="story" id="bean"><div class="pin">
  <p class="say one">Day one: it only drinks</p><p class="say two">Day four: the root goes first</p><p class="say three">Day nine: it finds the light</p>
  <svg viewBox="0 0 400 420" role="img" aria-label="A bean in soil: the root grows down, then the shoot comes up and opens two leaves" fill="none" stroke-linecap="round">
    <rect y="210" width="400" height="210" fill="#6b4a35"/><path d="M0 210H400" stroke="#3f2b20" stroke-width="4"/>
    <g fill="#8a6448"><circle cx="60" cy="280" r="9"/><circle cx="330" cy="250" r="7"/><circle cx="110" cy="370" r="6"/><circle cx="300" cy="360" r="11"/><circle cx="350" cy="320" r="5"/></g>
    <g stroke="#efe2c4" stroke-width="7"><path class="side" pathLength="1" d="M202 312C180 326 168 330 150 352"/><path class="side" pathLength="1" d="M203 338C222 350 236 352 252 374"/><path class="root" pathLength="1" d="M200 262C196 300 210 330 198 398"/></g>
    <path class="stem" pathLength="1" d="M200 254C206 220 188 170 200 96" stroke="#5d8a3a" stroke-width="10"/>
    <path class="leaf l" d="M200 100C150 100 128 70 120 40C160 38 196 62 200 100Z" fill="#7bab4d"/><path class="leaf r" d="M200 100C246 96 272 66 278 34C240 34 204 58 200 100Z" fill="#6a9b41"/>
    <ellipse class="seed" cx="200" cy="256" rx="27" ry="18" fill="#c98b4b" stroke="#8d5a2a" stroke-width="3"/></svg></div></section>
<script>
{
  function scene(el, steps) {
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches, E = 'cubic-bezier(.33, 0, .2, 1)';
    const met = new Set();                               // a second step on the same thing stays out of the way until its turn
    const runs = steps.flatMap(([sel, frames, from, to]) => [...el.querySelectorAll(sel)].map((n) => { const a = n.animate(frames, { delay: from * 1000, duration: (to - from) * 1000, fill: met.has(n) ? 'forwards' : 'both', easing: E }); met.add(n); a.pause(); return a; }));
    if (calm) { el.style.height = 'auto'; for (const a of runs) a.currentTime = 1000; return; }
    let now = -1, want = 0, id = 0, was = 0;
    const read = () => { const b = el.getBoundingClientRect(); want = Math.min(1, Math.max(0, -b.top / Math.max(1, b.height - innerHeight))); if (!id) { was = performance.now(); id = requestAnimationFrame(move); } };
    const move = (at) => { id = 0; now = now < 0 ? want : now + (want - now) * (1 - Math.exp((was - at) / 70)); was = at; if (Math.abs(want - now) < .0005) now = want; for (const a of runs) a.currentTime = now * 1000; if (now !== want) id = requestAnimationFrame(move); };
    addEventListener('scroll', read, { passive: true }); addEventListener('resize', read); read();
  }
  const draw = [{ strokeDasharray: '1 1', strokeDashoffset: 1, opacity: 0, offset: 0 }, { opacity: 1, offset: .02 }, { strokeDasharray: '1 1', strokeDashoffset: 0, opacity: 1, offset: 1 }];
  const open = [{ transform: 'scale(.05) rotate(20deg)', opacity: 0 }, { opacity: 1, offset: .2 }, { transform: 'none', opacity: 1 }];
  for (const leaf of document.querySelectorAll('#bean .leaf')) leaf.style.transformOrigin = '200px 100px';
  document.querySelector('#bean .seed').style.transformOrigin = '200px 256px';
  scene(document.getElementById('bean'), [
    ['.seed', [{ transform: 'scale(.72)' }, { transform: 'scale(1)' }], 0, .22],
    ['.one', [{ opacity: 1 }, { opacity: 0 }], .2, .26], ['.two', [{ opacity: 0 }, { opacity: 1 }], .27, .33],
    ['.root', draw, .2, .48], ['.side', draw, .38, .6], ['.two', [{ opacity: 1 }, { opacity: 0 }], .56, .61], ['.three', [{ opacity: 0 }, { opacity: 1 }], .62, .68],
    ['.stem', draw, .5, .8], ['.leaf.l', open, .72, .92], ['.leaf.r', open, .78, .98],
  ]);
}
</script>
```

Two steps on the same thing: list them in order, and start the later one from where the earlier one ended.

## In a Code session

`npm install gsap` (3.15 at the time of writing), React too: `@gsap/react`. All plugins come with it.

- `gsap.registerPlugin(ScrollTrigger, SplitText)` once. In React `useGSAP(() => {…}, { scope: ref })` cleans up; a bare `useEffect` leaks.
- One `gsap.timeline({ defaults: { ease: 'power3.out', duration: .6 } })`, steps placed with `'<.2'` or `'-=.2'`, not with delays.
- Scrubbed: `scrollTrigger: { trigger, start: 'top top', end: '+=200%', scrub: .5, pin: true }`, on the timeline, never on a tween inside it.
- All of it inside `gsap.matchMedia()`, with `(prefers-reduced-motion: no-preference)` as a condition. `ScrollTrigger.refresh()` after late pictures.
- Words: `SplitText.create(el, { type: 'lines', mask: 'lines', autoSplit: true, onSplit: (s) => gsap.from(s.lines, { yPercent: 100, stagger: .06 }) })`. Lines, not letters.
- The pointer: `gsap.quickTo(el, 'x', { duration: .4 })`, not a new tween on each move. Move `x`, `y`, `scale`, `autoAlpha`; never `top` or `width`.
