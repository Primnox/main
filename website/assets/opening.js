/* Project P becomes Primnox.
 *
 * Project P ends on its mark and its name alone on #0B0B0D, then comes here with its colour in the
 * address. The first frame here is that same frame, so the change of site can't be seen. Then
 * "Project" falls away, the P left over grows the rest of its name, and the mark's purple panel
 * opens into the first tile of the desk. Any key, click or scroll skips to the end. */
(function () {
  const root = document.documentElement;
  if (!root.classList.contains('opening')) return;
  window.primnoxOpening = true;

  const sheet = document.querySelector('.opening-sheet');
  const $ = (q) => sheet.querySelector(q);
  const from = root.dataset.from;
  const accent = getComputedStyle($('.o-panel')).fill;      // Project P's colour, set in site.css
  const OUT = 'cubic-bezier(0.22, 1, 0.36, 1)', SPRING = 'cubic-bezier(0.34, 1.36, 0.5, 1)', IN = 'cubic-bezier(0.6, 0, 0.9, 0.5)';
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  let over = false;

  function end() {
    if (over) return;
    over = true;
    root.classList.remove('opening', 'landing', 'placed');
    sheet.remove();
    ['keydown', 'pointerdown', 'wheel', 'touchmove'].forEach((k) => removeEventListener(k, end));
    dispatchEvent(new Event('primnox:open'));
  }
  ['keydown', 'pointerdown', 'wheel', 'touchmove'].forEach((k) => addEventListener(k, end, { passive: true }));

  const go = (el, frames, options) => el.animate(frames, { fill: 'both', easing: OUT, ...options });
  /* The move that puts `el` where `to` is, at its size. */
  function onto(el, to) {
    const a = el.getBoundingClientRect(), b = to.getBoundingClientRect(), k = b.height / a.height;
    return `translate(${b.left - a.left}px, ${b.top - a.top}px) scale(${k})`;
  }

  async function play() {
    // Both faces, or the P would jump when one arrives late. Not for long: a slow line skips the wait.
    await Promise.race([Promise.all([document.fonts.load('400 40px "Inter"', 'PROJECT'), document.fonts.load('700 40px "DM Sans"', 'Primnox')]), wait(900)]);
    sheet.classList.add('ready');
    if (!from) {
      // Nobody has seen Project P yet here, so its frame is put together first.
      go($('.o-stem'), [{ transform: 'translateY(40%) scaleY(0.6)', opacity: 0 }, {}], { duration: 800 });
      go($('.o-panel'), [{ transform: 'translateY(-70%) scale(0.7)', opacity: 0 }, {}], { duration: 720, delay: 160, easing: SPRING });
      go($('.o-old'), [{ opacity: 0, filter: 'blur(6px)' }, {}], { duration: 620, delay: 240 });
      await wait(860);
    }
    await wait(650);
    if (over) return;

    /* 1. "Project" falls; its P takes the first place in the new name. */
    const oldP = $('.o-old b'), newP = $('.o-new b');
    [...sheet.querySelectorAll('.o-old i')].forEach((l, i) => go(l,
      [{}, { transform: `translateY(${46 + i * 9}px) rotate(${(i % 2 ? 1 : -1) * (8 + i * 3)}deg)`, opacity: 0 }],
      { duration: 620, delay: i * 40, easing: IN }));
    const a = oldP.getBoundingClientRect(), b = newP.getBoundingClientRect();
    // Widths, not heights: the two lines have different leading, the letters do not.
    const k = b.height / a.height, dx = b.left + b.width / 2 - (a.left + a.width / 2), dy = b.top + b.height / 2 - (a.top + a.height / 2);
    go(oldP, [{}, { opacity: 1, offset: 0.35 }, { transform: `translate(${dx}px, ${dy}px) scale(${k})`, opacity: 0 }], { duration: 1050, delay: 160 });
    go(newP, [{ transform: `translate(${-dx}px, ${-dy}px) scale(${1 / k})`, opacity: 0 }, { opacity: 0, offset: 0.2 }, { opacity: 1, offset: 0.6 }, { opacity: 1 }], { duration: 1050, delay: 160 });
    [...sheet.querySelectorAll('.o-new i')].forEach((l, i) => go(l,
      [{ transform: 'translate(-0.5em, 0.5em) scale(0.4)', opacity: 0 }, { opacity: 1, offset: 0.5 }, { opacity: 1 }],
      { duration: 860, delay: 660 + i * 75, easing: SPRING }));
    await wait(2350);
    if (over) return;

    /* 2. The panel opens into the first tile; the name and the mark go to their place at the top. */
    scrollTo(0, 0);
    const tile = document.querySelector('.hello').getBoundingClientRect(), p = $('.o-panel').getBoundingClientRect();
    const grow = document.createElement('div');
    grow.className = 'o-grow';
    sheet.append(grow);
    $('.o-panel').style.opacity = 0;
    const box = (r, radius) => ({ left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`, borderRadius: radius });
    go(grow, [{ ...box(p, `${p.width * 0.28}px`), background: accent }, { ...box(tile, '24px'), background: '#8E95E1' }], { duration: 1150 });
    go($('.o-new'), [{}, { transform: onto($('.o-new'), document.querySelector('.brand span')) }], { duration: 1000 });
    go($('.o-mark'), [{}, { transform: onto($('.o-mark'), document.querySelector('.brand svg')) }], { duration: 1000 });
    go($('.o-back'), [{}, { opacity: 0 }], { duration: 640, delay: 280 });
    if (matchMedia('(prefers-color-scheme: light)').matches) go($('.o-new'), [{ color: '#F1EFEA' }, { color: '#0c0c14' }], { duration: 640, delay: 280, composite: 'replace' });
    root.classList.add('landing');                      // the other tiles come in now
    await wait(1040);
    if (over) return;
    root.classList.add('placed');                       // its words, under the panel until now
    await go(sheet, [{}, { opacity: 0 }], { duration: 320, easing: 'linear' }).finished;
    end();
  }

  play().catch(end);
  // Whatever happens to an animation, nobody is kept waiting on this side of the page.
  setTimeout(end, 9000);
  // The address is for getting here, not for sharing.
  if (from) history.replaceState(null, '', location.pathname);
})();
