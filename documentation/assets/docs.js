/* Search, theme, tabs, copying and "on this page". The pages read the same without it. */
(() => {
  const root = document.documentElement;
  const $ = (s, at = document) => at.querySelector(s);
  const all = (s, at = document) => [...at.querySelectorAll(s)];

  $('.theme').addEventListener('click', () => {
    const to = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = to;
    try { localStorage.setItem('primnox-docs.theme', to); } catch { /* a private window */ }
  });

  const menu = $('.menu');
  const openMenu = (on) => { document.body.classList.toggle('open', on); menu.setAttribute('aria-expanded', String(on)); };
  menu.addEventListener('click', () => openMenu(!document.body.classList.contains('open')));
  $('.side [aria-current="page"]')?.scrollIntoView({ block: 'nearest' });

  const copy = async (text, done) => {
    try { await navigator.clipboard.writeText(text); } catch {
      // Opened from a folder, the clipboard may be closed to the page: the old way still works.
      const box = document.createElement('textarea');
      box.value = text; document.body.append(box); box.select(); document.execCommand('copy'); box.remove();
    }
    done(true); setTimeout(() => done(false), 1600);
  };
  for (const b of all('.copy')) b.addEventListener('click', () => copy($('code', b.parentElement).textContent, (on) => b.classList.toggle('done', on)));
  const whole = $('.copy-page');
  whole.addEventListener('click', () => copy(JSON.parse($('#source').textContent), (on) => { whole.textContent = on ? 'Copied' : 'Copy page'; }));

  for (const group of all('.tabs')) {
    const tabs = all('[role=tab]', group);
    const pick = (t) => tabs.forEach((x) => {
      const on = x === t;
      x.setAttribute('aria-selected', String(on)); x.tabIndex = on ? 0 : -1;
      document.getElementById(x.getAttribute('aria-controls')).hidden = !on;
    });
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => pick(t));
      t.addEventListener('keydown', (e) => {
        const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (!step) return;
        const to = tabs[(i + step + tabs.length) % tabs.length];
        pick(to); to.focus();
      });
    });
  }

  const links = new Map(all('.toc a').map((a) => [a.hash.slice(1), a]));
  const heads = all('article h2[id], article h3[id]');
  const mark = () => {
    let here = heads[0];
    for (const h of heads) if (h.getBoundingClientRect().top < 150) here = h;
    links.forEach((a, id) => a.classList.toggle('here', id === here?.id));
  };
  addEventListener('scroll', mark, { passive: true });
  mark();

  /* ── search ── */
  const index = (window.DOCS_INDEX || []).map((e) => ({ ...e, lp: e.p.toLowerCase(), lh: e.h.toLowerCase(), lt: e.t.toLowerCase() }));
  const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const box = document.createElement('dialog');
  box.setAttribute('aria-label', 'Search the docs');
  box.innerHTML = '<input type="search" placeholder="Search the docs" aria-label="Search the docs" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="hits"><div class="hits" id="hits" role="listbox"></div>';
  document.body.append(box);
  const input = $('input', box);
  const hits = $('.hits', box);
  let at = 0;
  const choose = (n) => {
    const rows = all('a', hits);
    if (!rows.length) return;
    at = (n + rows.length) % rows.length;
    rows.forEach((r, i) => r.setAttribute('aria-selected', String(i === at)));
    rows[at].scrollIntoView({ block: 'nearest' });
  };
  const look = () => {
    const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) { hits.innerHTML = '<p class="none">Type what you want to do, or the name of a setting, command or tool.</p>'; return; }
    const found = [];
    for (const e of index) {
      let score = 0;
      for (const w of words) {
        const s = (e.lh === w || e.lp === w ? 60 : 0) + (e.lh.includes(w) ? 30 : 0) + (e.lp.includes(w) ? (e.h ? 10 : 24) : 0) + (e.lt.includes(w) ? 4 : 0);
        if (!s) { score = 0; break; }
        score += s;
      }
      if (score) found.push([score, e]);
    }
    found.sort((a, b) => b[0] - a[0]);
    const rx = new RegExp(`(${words.map((w) => esc(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
    const lit = (s) => esc(s).replace(rx, '<mark>$1</mark>');
    hits.innerHTML = found.length
      ? found.slice(0, 20).map(([, e]) => {
        const i = Math.max(0, e.lt.indexOf(words[0]) - 40);
        return `<a role="option" href="${e.u}"><strong>${lit(e.h || e.p)}</strong>${e.h ? ` <small>${esc(e.p)}</small>` : ''}<p>${lit((i ? '…' : '') + e.t.slice(i, i + 150))}</p></a>`;
      }).join('')
      : '<p class="none">Nothing here says that. Try one word, or another name for it.</p>';
    hits.scrollTop = 0;
    choose(0);
  };
  const search = () => { openMenu(false); box.showModal(); input.select(); look(); };
  $('.find').addEventListener('click', search);
  input.addEventListener('input', look);
  box.addEventListener('click', (e) => { if (e.target === box || e.target.closest('a')) box.close(); });
  box.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); choose(at + 1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); choose(at - 1); }
    else if (e.key === 'Enter') { e.preventDefault(); all('a', hits)[at]?.click(); }
  });
  addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); if (!box.open) search(); }
    else if (e.key === '/' && !box.open && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); search(); }
    else if (e.key === 'Escape') openMenu(false);
  });
})();
