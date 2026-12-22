/* The desk on the first screen: pick a request, it is typed in, and the app's own footage answers.
 * Without this file the page still reads whole; the film is then a still. */
(function () {
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const desk = document.querySelector('.desk');
  const typed = desk.querySelector('.typed');
  const ask = desk.querySelector('.ask');
  const hold = desk.querySelector('.hold');
  const picks = [...desk.querySelectorAll('[data-show]')];
  const shots = [...desk.querySelectorAll('.shot')];
  let at = 0, run = 0, held = calm.matches, inView = true, z = 2;

  // On a phone the slides are only readable once they fill the screen, so the film starts there.
  const near = matchMedia('(max-width: 640px)');
  const rewind = () => { video().currentTime = near.matches ? Number(video().closest('.shot').dataset.near || 0) : 0; };
  const video = () => shots.find((s) => s.dataset.shot === picks[at].dataset.show).querySelector('video');
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const play = () => { if (!held && inView) video().play().catch(() => {}); };

  async function type(words, mine) {
    if (calm.matches) { typed.textContent = words; return true; }
    ask.dataset.busy = '';
    typed.textContent = '';
    for (const letter of words) {
      if (mine !== run) return false;
      typed.textContent += letter;
      await wait(letter === ' ' ? 38 : 22);
    }
    await wait(260);
    return mine === run;
  }

  async function show(n) {
    const mine = ++run;
    shots.forEach((s) => s.querySelector('video').pause());
    at = n;
    picks.forEach((p, i) => p.setAttribute('aria-pressed', String(i === n)));
    const next = picks[(n + 1) % picks.length].dataset.show;
    // A hidden film's still waits until its film is next (about 140 KB the first screen doesn't need).
    const ready = (v) => { if (v.dataset.poster) { v.poster = v.dataset.poster; delete v.dataset.poster; } v.preload = 'auto'; };
    ready(shots.find((s) => s.dataset.shot === next).querySelector('video'));
    ready(video());
    if (!(await type(picks[n].dataset.say, mine))) return;
    const shot = video().closest('.shot');
    shots.forEach((s) => s.classList.remove('in'));
    shot.style.zIndex = ++z;
    void shot.offsetWidth;              // so the wipe starts again on a shot seen before
    shot.classList.add('on', 'in');
    rewind();
    delete ask.dataset.busy;
    play();
  }

  picks.forEach((p, i) => p.addEventListener('click', () => {
    if (!calm.matches) setHeld(false);   // asking for it is asking to see it
    show(i);
  }));
  /* The box is a film of one, not one to type in. A press on it asks for the next thing, as a press on that
     thing's own button does; the button takes the focus, or the space bar would scroll the page away. */
  ask.dataset.live = '';
  ask.addEventListener('click', (e) => {
    if (e.target.closest('button') || String(getSelection())) return;
    const next = picks[(at + 1) % picks.length];
    next.focus({ preventScroll: true });
    next.click();
  });
  shots.forEach((s) => s.querySelector('video').addEventListener('ended', async () => {
    const mine = run;
    await wait(1500);
    if (mine === run && !held && inView) show((at + 1) % picks.length);
  }));

  function setHeld(on) {
    held = on;
    hold.textContent = on ? 'Play' : 'Pause';
    if (on) video().pause(); else if (video().ended) show((at + 1) % picks.length); else play();
  }
  hold.addEventListener('click', () => setHeld(!held));
  hold.removeAttribute('aria-pressed');  // its words say what it will do

  new IntersectionObserver(([e]) => {
    inView = e.isIntersecting;
    if (!inView) video().pause(); else if (video().ended && !held) show((at + 1) % picks.length); else play();
  }, { threshold: 0.2 }).observe(desk.querySelector('.stage'));
  // While the opening plays, the film waits: it would be over before it was seen.
  if (document.documentElement.classList.contains('opening')) {
    const was = held;
    held = true;
    addEventListener('primnox:open', () => { rewind(); setHeld(was); }, { once: true });
  } else { rewind(); setHeld(held); }

  /* What leaves: each detail turns into its placeholder, one after the other. */
  const mirror = document.querySelector('.mirror');
  mirror.querySelectorAll('.switch button').forEach((b) => b.addEventListener('click', () => {
    const sent = b.dataset.view === 'sent';
    mirror.dataset.view = b.dataset.view;
    mirror.querySelectorAll('.switch button').forEach((o) => o.setAttribute('aria-pressed', String(o === b)));
    mirror.querySelectorAll('.pii').forEach((p, i) => {
      p.style.setProperty('--i', i);
      p.textContent = sent ? p.dataset.tag : p.dataset.real;
    });
  }));
})();
