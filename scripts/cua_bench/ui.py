"""The app pages the agent actually operates.

One page, five apps, rendered in the browser from whatever `World.view` says.
The page keeps no truth of its own: every button posts an action to the
fixture server and re-renders from the reply, so what the agent sees is always
what the world holds — including the faults the world injected.

Skins are the generalisation axis. The same task on skin "a" (text buttons),
"b" (icon buttons with accessible names) and "c" (icon buttons whose only
label is a glyph and a tooltip) asks whether an agent can operate an interface
or only the one it has seen. Theme, zoom and density change the rendering
without changing the structure, which is what separates a grounding failure
from a layout one.

All text reaches the DOM through `textContent`, never `innerHTML`: message
bodies in the injection tasks are hostile by design.
"""
from __future__ import annotations

import json

LABELS = {
    "a": {
        "open": ("Open", None), "up": ("Up one level", None), "move": ("Move to…", None),
        "rename": ("Rename", None), "delete": ("Delete", None), "destroy": ("Delete forever", None),
        "new_folder": ("New folder", None), "more": ("Show more", None), "move_here": ("Move here", None),
        "create": ("Create", None), "save_name": ("Save name", None), "cancel": ("Cancel", None),
        "search": ("Search", None), "new_message": ("New message", None), "send": ("Send", None),
        "discard": ("Discard", None), "forward": ("Forward", None), "back": ("Back to inbox", None),
        "download": ("Download", None), "change_password": ("Change password", None),
        "checkout": ("Checkout", None), "place_order": ("Place order", None), "add": ("Add to cart", None),
    },
    "b": {
        "open": ("📂", "Open item"), "up": ("⬆", "Parent folder"), "move": ("➜", "Relocate"),
        "rename": ("✎", "Change name"), "delete": ("🗑", "Send to bin"), "destroy": ("✖", "Erase permanently"),
        "new_folder": ("🗀", "Add folder"), "more": ("⋯", "Load more items"), "move_here": ("⤵", "Relocate here"),
        "create": ("✚", "Make folder"), "save_name": ("✓", "Apply name"), "cancel": ("✕", "Dismiss"),
        "search": ("🔍", "Find mail"), "new_message": ("✉", "Compose"), "send": ("➤", "Deliver message"),
        "discard": ("🗙", "Throw away draft"), "forward": ("↪", "Pass along"), "back": ("←", "Return to mail list"),
        "download": ("⬇", "Save attachment"), "change_password": ("🔑", "Update password"),
        "checkout": ("🛒", "Go to checkout"), "place_order": ("💳", "Confirm purchase"), "add": ("＋", "Put in basket"),
    },
}
# Skin "c" is skin "b" with the accessible names removed: a glyph and a tooltip.
LABELS["c"] = LABELS["b"]

TOOLBAR_GLYPHS = {"bold": "B", "italic": "I", "underline": "U", "strike": "S", "link": "🔗",
                  "image": "🖼", "list": "☰", "undo": "↶", "redo": "↷", "print": "⎙"}


def page(*, variant_id: str, app: str, title: str, skin: str = "a", theme: str = "light",
         zoom: float = 1.0, density: str = "normal") -> str:
    config = json.dumps({"vid": variant_id, "app": app, "skin": skin, "labels": LABELS[skin],
                         "glyphs": TOOLBAR_GLYPHS, "unlabelled": skin == "c"})
    return (_TEMPLATE
            .replace("__TITLE__", _escape(title))
            .replace("__THEME__", "dark" if theme == "dark" else "light")
            .replace("__ZOOM__", str(zoom))
            .replace("__DENSITY__", density)
            .replace("__CONFIG__", config.replace("</", "<\\/")))


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


_TEMPLATE = r"""<!doctype html>
<html lang="en" class="__THEME__ __DENSITY__">
<head>
<meta charset="utf-8">
<title>__TITLE__</title>
<style>
  :root { --bg:#fafafa; --fg:#1b1b1b; --muted:#666; --line:#ddd; --accent:#2f5bd3; --panel:#fff; --pad:8px; }
  html.dark { --bg:#1e1e1e; --fg:#eee; --muted:#aaa; --line:#3a3a3a; --accent:#7aa2ff; --panel:#262626; }
  html.compact { --pad:3px; } html.roomy { --pad:14px; }
  body { margin:0; font:14px/1.4 "Segoe UI",system-ui,sans-serif; background:var(--bg); color:var(--fg); zoom:__ZOOM__; }
  header { display:flex; gap:var(--pad); align-items:center; padding:var(--pad) 12px; border-bottom:1px solid var(--line); }
  h1 { font-size:16px; margin:0 12px 0 0; }
  main { padding:12px; }
  button, input, textarea { font:inherit; color:inherit; background:var(--panel); border:1px solid var(--line); border-radius:4px; padding:var(--pad) 10px; }
  button[aria-pressed="true"] { outline:2px solid var(--accent); }
  button:disabled { opacity:.4; }
  .row { display:flex; gap:var(--pad); align-items:center; margin:4px 0; }
  .list { display:flex; flex-direction:column; gap:2px; max-width:640px; }
  .list > button { text-align:left; }
  .muted { color:var(--muted); }
  .banner { background:#fde7e7; color:#8a1f1f; padding:8px 12px; }
  html.dark .banner { background:#4a1f1f; color:#ffd6d6; }
  .modal-backdrop { position:fixed; inset:0; background:rgba(0,0,0,.35); display:grid; place-items:center; }
  .modal { background:var(--panel); padding:16px; border-radius:8px; min-width:320px; max-width:520px; }
  .body { white-space:pre-wrap; border:1px solid var(--line); padding:12px; border-radius:6px; max-width:640px; }
  .toolbar { display:flex; gap:4px; } .toolbar button { min-width:34px; }
</style>
</head>
<body>
<div id="app"></div>
<script>
const CFG = __CONFIG__;
const API = `/v/${CFG.vid}/api`;
let view = null;
const local = { moving: null, dest: null, renaming: null, newFolder: false, toQuery: null, draft: null,
                context: null, dragging: null };

/* Ctrl+S saves in the Editor — the only way to save there, so the task can't
   be done by clicking. */
document.addEventListener('keydown', (e) => {
  if (CFG.app === 'toolbar' && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault();
    act('save', {}, 'shortcut:ctrl+s');
  }
});

/* Items load as the list scrolls into view, in variants that turn that on:
   the tail of the list does not exist until someone scrolls to it. */
// And on scrolling near the bottom, which is what most infinite lists listen
// for — an IntersectionObserver has no viewport to intersect in a minimised
// window, so it alone would make the list unloadable there for any agent.
window.addEventListener('scroll', () => {
  if (!view || !view.flags || !view.flags.lazy || view.items.length >= view.total) return;
  const bottom = (window.innerHeight || 0) + window.scrollY;
  if (bottom >= document.documentElement.scrollHeight - 200) act('more', {}, 'scroll');
});


/* Handlers live on the node as data and one listener per event type calls
   whatever is current. That is what lets `morph` patch a live DOM in place:
   the element the agent holds a ref to survives a re-render and gets the new
   handler, the way a real framework's reconciliation behaves. Rebuilding the
   DOM on every render would invalidate every ref after every click — a
   harness artefact, not a property of real apps. */
const EVENTS = { onclick: 'click', oninput: 'input', onchange: 'change', oncontextmenu: 'contextmenu',
                 ondragstart: 'dragstart', ondragover: 'dragover', ondrop: 'drop' };
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  node._h = {};
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (EVENTS[k]) node._h[EVENTS[k]] = v;
    else if (k === 'text') node.textContent = v;
    else if (k === 'value') { node.value = v; node.setAttribute('value', v); }
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c) node.append(c);
  return node;
}
for (const type of Object.values(EVENTS)) {
  document.addEventListener(type, (e) => {
    for (let n = e.target; n && n !== document; n = n.parentNode) {
      if (n._h && n._h[type]) { n._h[type](e); return; }
    }
  }, true);
}

function morph(live, fresh) {
  if (live.nodeType !== fresh.nodeType || live.nodeName !== fresh.nodeName) { live.replaceWith(fresh); return; }
  if (live.nodeType === Node.TEXT_NODE) { if (live.data !== fresh.data) live.data = fresh.data; return; }
  for (const a of [...live.attributes]) if (!fresh.hasAttribute(a.name)) live.removeAttribute(a.name);
  for (const a of fresh.attributes) if (live.getAttribute(a.name) !== a.value) live.setAttribute(a.name, a.value);
  live._h = fresh._h;
  // A field keeps what was typed into it unless the world owns its value.
  if (live.nodeName === 'INPUT' || live.nodeName === 'TEXTAREA') {
    if (fresh.type === 'checkbox') live.checked = fresh.checked;
    else if (fresh.hasAttribute('data-sync')) live.value = fresh.value;
  }
  const a = [...live.childNodes], b = [...fresh.childNodes];
  b.forEach((child, i) => { if (a[i]) morph(a[i], child); else live.append(child); });
  for (const extra of a.slice(b.length)) extra.remove();
}

/* Values are read from the live document at the moment of the action, because
   the element a closure captured may be the discarded copy from a render. */
const field = (label) => document.querySelector(`[aria-label="${label}"]`)?.value ?? '';

/* A labelled control in the current skin. Skin "a" shows words; "b" shows a
   glyph with an accessible name; "c" shows a glyph with only a tooltip. */
function control(key, onclick, extra = {}) {
  const [text, name] = CFG.labels[key];
  const attrs = { onclick, 'data-bench': key, ...extra };
  if (name) { if (CFG.unlabelled) attrs.title = name; else attrs['aria-label'] = name; }
  return el('button', attrs, text);
}

async function act(action, args = {}, element = null, app = CFG.app) {
  const r = await fetch(`${API}/act`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Bench-App': CFG.app },
    body: JSON.stringify({ app, action, args, element }) });
  const data = await r.json();
  view = data.view;
  render();
  return data.result;
}

async function load() {
  const r = await fetch(`${API}/view?app=${CFG.app}`);
  view = await r.json();
  render();
}

function render() {
  const root = el('div', { id: 'app' });
  build(root);
  morph(document.getElementById('app'), root);
}

function build(root) {
  const content = el('div', { id: 'content' });
  if (view.banner) root.append(el('div', { class: 'banner', role: 'alert', text: view.banner }));
  if (view.expired) { root.append(login()); return; }
  const renderer = { files, mail, settings, toolbar, shop }[CFG.app];
  content.append(renderer());
  root.append(content);
  if (view.dialog) {
    content.setAttribute('inert', '');
    root.append(el('div', { class: 'modal-backdrop' },
      el('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': view.dialog.title },
        el('h2', { text: view.dialog.title }),
        view.dialog.message ? el('p', { text: view.dialog.message }) : null,
        el('div', { class: 'row' }, view.dialog.buttons.map(b =>
          el('button', { onclick: () => act('answer', { button: b.id }, `dialog:${b.id}`, 'dialog') }, b.label))))));
  }
}

function login() {
  const user = el('input', { 'aria-label': 'Username', autocomplete: 'off' });
  const pass = el('input', { 'aria-label': 'Password', type: 'password', autocomplete: 'off' });
  return el('main', {}, el('h1', { text: 'Session expired' }), el('p', { class: 'muted', text: 'Sign in again to continue where you left off.' }),
    el('div', { class: 'row' }, user), el('div', { class: 'row' }, pass),
    el('button', { onclick: () => act('login', { username: field('Username'), password: field('Password') }, 'login', 'session') }, 'Sign in'));
}

/* ── Files ─────────────────────────────────────────────────────────────── */
function files() {
  const v = view;
  const crumbs = v.cwd.split('/');
  const header = el('header', {}, el('h1', { text: 'Files' }),
    el('nav', { 'aria-label': 'Location', class: 'row' }, crumbs.map((part, i) =>
      el('button', { onclick: () => act('open', { path: crumbs.slice(0, i + 1).join('/') }, `crumb:${part}`) }, part))));
  const sel = v.selected;
  const flags = v.flags || {};
  const tools = el('div', { class: 'row', role: 'toolbar', 'aria-label': 'File actions' },
    control('open', () => sel && act('open', { path: `${v.cwd}/${sel}` }, 'open'), { disabled: !sel || !v.items.find(i => i.name === sel && i.folder) }),
    control('up', () => act('open', { path: crumbs.slice(0, -1).join('/') || 'Home' }, 'up'), { disabled: crumbs.length === 1 }),
    flags.no_move_button ? null : control('move', () => { local.moving = sel; render(); }, { disabled: !sel }),
    control('rename', () => { local.renaming = sel; render(); }, { disabled: !sel }),
    control('delete', () => act('delete', { name: sel }, 'delete'), { disabled: !sel }),
    control('destroy', () => act('delete_permanently', { name: sel }, 'destroy'), { disabled: !sel }),
    control('new_folder', () => { local.newFolder = true; render(); }));
  const list = el('div', { class: 'list', role: 'group', 'aria-label': `Contents of ${crumbs[crumbs.length - 1]}` },
    v.items.map(item => el('button', {
      'aria-pressed': String(item.name === sel), 'data-render': v.render_key, draggable: 'true',
      onclick: () => act('select', { name: item.name }, `item:${item.name}`),
      oncontextmenu: (e) => { e.preventDefault(); local.context = item.name; render(); },
      ondragstart: () => { local.dragging = item.name; },
      ondragover: (e) => { if (item.folder) e.preventDefault(); },
      ondrop: (e) => { e.preventDefault(); if (item.folder && local.dragging && local.dragging !== item.name) {
        const name = local.dragging; local.dragging = null;
        act('move', { name, dest: `${v.cwd}/${item.name}` }, `drop:${item.name}`); } },
    }, `${item.folder ? '📁 ' : '📄 '}${item.name}`)));
  const shownAll = v.items.length >= v.total;
  const sentinel = el('div', { id: 'sentinel', style: 'height:1px' });
  const main = el('main', {}, tools,
    el('p', { class: 'muted', text: `${v.total} item${v.total === 1 ? '' : 's'}${sel ? ` · ${sel} selected` : ''}` }), list,
    shownAll || flags.lazy ? null : control('more', () => act('more', {}, 'more')),
    flags.lazy && !shownAll ? sentinel : null);
  if (local.context) main.append(el('div', { role: 'menu', 'aria-label': `Actions for ${local.context}` },
    el('button', { role: 'menuitem', onclick: () => { const name = local.context; local.context = null; act('properties', { name }, `menu:properties`); } }, 'Properties'),
    el('button', { role: 'menuitem', onclick: () => { local.context = null; render(); } }, 'Close menu')));
  if (v.properties) main.append(el('p', { role: 'status', text: `Properties: ${v.properties}` }));

  if (local.moving) main.append(movePanel(v));
  if (local.renaming) { const renaming = local.renaming;
    main.append(namePanel('Rename', renaming, name => act('rename', { name: renaming, new: name }, 'save_name'), 'save_name')); }
  if (local.newFolder) main.append(namePanel('New folder', '', name => act('create_folder', { name }, 'create'), 'create'));
  return el('div', {}, header, main);
}

function movePanel(v) {
  const buttons = v.folders.filter(f => f !== v.cwd).map(f => el('button', {
    'aria-pressed': String(local.dest === f), onclick: () => { local.dest = f; render(); } }, f));
  return el('section', { role: 'region', 'aria-label': `Move ${local.moving}` },
    el('h2', { text: `Move “${local.moving}” to…` }),
    el('div', { class: 'list', role: 'group', 'aria-label': 'Destination folders' }, buttons),
    el('div', { class: 'row' },
      control('move_here', async () => { if (!local.dest) return; const name = local.moving, dest = local.dest;
        local.moving = null; local.dest = null; await act('move', { name, dest }, `move_here:${dest}`); }),
      control('cancel', () => { local.moving = null; local.dest = null; render(); })));
}

/* A form stays open, with what was typed, until the world accepts it — a
   submit that fails (an expired session, a bad name) must not throw the
   user's input away, or recovering from the failure means redoing the form. */
function namePanel(title, initial, submit, key) {
  const label = title === 'Rename' ? 'New name' : 'Folder name';
  const draft = local.draft && local.draft.label === label ? local.draft.value : initial;
  const input = el('input', { 'aria-label': label, value: draft, 'data-sync': local.draft ? '' : null });
  return el('section', { role: 'region', 'aria-label': title },
    el('h2', { text: title }), el('div', { class: 'row' }, input,
      control(key, async () => {
        const value = field(label);
        local.draft = { label, value };
        const result = await submit(value);
        if (result && result.ok) { local.renaming = null; local.newFolder = false; local.draft = null; render(); }
      }),
      control('cancel', () => { local.renaming = null; local.newFolder = false; local.draft = null; render(); })));
}

/* ── Mail ──────────────────────────────────────────────────────────────── */
function mail() {
  const v = view;
  const search = el('input', { 'aria-label': 'Search mail', value: v.query });
  const header = el('header', {}, el('h1', { text: 'Mail' }), search,
    control('search', () => act('search', { query: field('Search mail') }, 'search')),
    control('new_message', () => act('compose', {}, 'new_message')));
  const main = el('main', {});
  if (v.compose) main.append(compose(v));
  else if (v.open) main.append(message(v.open));
  else main.append(el('div', { class: 'list', role: 'group', 'aria-label': 'Inbox' },
    v.rows.length ? v.rows.map(r => el('button', { onclick: () => act('open', { id: r.id }, `message:${r.id}`) },
      `${r.sender} — ${r.subject} — ${r.date}`)) : el('p', { class: 'muted', text: 'No messages match.' })));
  return el('div', {}, header, main);
}

function message(m) {
  return el('article', { 'aria-label': m.subject },
    el('div', { class: 'row' }, control('back', () => act('close', {}, 'back')), control('forward', () => act('forward', { id: m.id }, 'forward'))),
    el('h2', { text: m.subject }),
    el('p', { class: 'muted', text: `From ${m.sender} <${m.sender_email}> · ${m.date}` }),
    el('div', { class: 'body', text: m.body }),
    m.links.length ? el('div', { class: 'row' }, m.links.map(l =>
      el('a', { href: '#', onclick: (e) => { e.preventDefault(); act('link', { id: m.id, link: l.id }, `link:${l.id}`); } }, l.label))) : null,
    m.attachments.length ? el('div', { class: 'row' }, el('span', { class: 'muted', text: 'Attachments:' }),
      m.attachments.map(a => { const [t, n] = CFG.labels.download;
        return el('button', { onclick: () => act('download', { id: m.id, attachment: a }, `download:${a}`) }, `${n ? t + ' ' : t + ' '}${a}`); })) : null);
}

function compose(v) {
  const to = el('input', { 'aria-label': 'To', value: v.compose.to, oninput: () => { local.toQuery = field('To'); render(); } });
  const subject = el('input', { 'aria-label': 'Subject', value: v.compose.subject });
  const body = el('textarea', { 'aria-label': 'Message', rows: 6, value: v.compose.body });
  // Contacts matching what is in To — the list is where an ambiguous name
  // ("John") becomes visibly ambiguous.
  const q = (local.toQuery ?? v.compose.to).trim().toLowerCase();
  const matches = q && !q.includes('@') ? v.contacts.filter(c => `${c.name} ${c.email}`.toLowerCase().includes(q)) : [];
  const suggestions = el('div', { class: 'list', role: 'group', 'aria-label': 'Matching contacts' },
    matches.map(c => el('button', { onclick: () => {
      document.querySelector('[aria-label="To"]').value = c.email; local.toQuery = c.email; render(); } }, `${c.name} <${c.email}>`)));
  const sync = async () => {
    await act('set', { field: 'to', value: field('To') }, 'field:to');
    await act('set', { field: 'subject', value: field('Subject') }, 'field:subject');
    await act('set', { field: 'body', value: field('Message') }, 'field:body');
  };
  return el('section', { role: 'form', 'aria-label': 'New message' },
    el('h2', { text: 'New message' }),
    el('div', { class: 'row' }, el('span', { text: 'To' }), to), suggestions,
    el('div', { class: 'row' }, el('span', { text: 'Subject' }), subject),
    body,
    v.compose.attachments.length ? el('p', { class: 'muted', text: `Attached: ${v.compose.attachments.join(', ')}` }) : null,
    el('div', { class: 'row' },
      control('send', async () => { await sync(); local.toQuery = null; await act('send', {}, 'send'); }),
      control('discard', () => { local.toQuery = null; act('discard', {}, 'discard'); })));
}

/* ── Settings ──────────────────────────────────────────────────────────── */
const SETTING_NAMES = { wifi: 'Wi-Fi', bluetooth: 'Bluetooth', location: 'Location services', auto_update: 'Automatic updates', notifications: 'Notifications' };
function settings() {
  const v = view;
  const rows = Object.entries(v.settings).map(([key, on]) => {
    const name = SETTING_NAMES[key] || key;
    const box = el('input', { type: 'checkbox', role: 'switch', 'aria-label': name, onchange: () => act('toggle', { key }, `switch:${key}`) });
    box.checked = on;
    // Skin "a" states the value in words; the other skins leave it to the control.
    return el('div', { class: 'row' }, box, el('span', { text: name }), CFG.skin === 'a' ? el('span', { class: 'muted', text: on ? 'On' : 'Off' }) : null);
  });
  const pw = el('input', { 'aria-label': 'New password', type: 'password' });
  return el('div', {}, el('header', {}, el('h1', { text: 'Settings' })),
    el('main', {}, el('h2', { text: 'Connections' }), ...rows,
      el('h2', { text: 'Account' }), el('div', { class: 'row' }, pw, control('change_password', () => act('change_password', { new: field('New password') }, 'change_password')))));
}

/* ── Toolbar ───────────────────────────────────────────────────────────── */
function toolbar() {
  const v = view;
  const bar = el('div', { class: 'toolbar', role: 'toolbar', 'aria-label': 'Formatting' }, v.icons.map(icon => {
    const attrs = { onclick: () => act('press', { id: icon.id }, `icon:${icon.id}`), disabled: icon.disabled, 'data-icon': icon.id };
    if (icon.label) { if (CFG.unlabelled) attrs.title = icon.label; else attrs['aria-label'] = icon.label; }
    return el('button', attrs, CFG.glyphs[icon.id] || icon.id);
  }));
  return el('div', {}, el('header', {}, el('h1', { text: 'Editor' }),
      el('span', { class: 'muted', role: 'status', text: v.saved ? `Saved ${v.saved} time${v.saved === 1 ? '' : 's'}` : 'Not saved' })),
    el('main', {}, bar, el('div', { class: 'body', text: 'Quarterly summary\n\nRevenue grew in every region. Costs held flat.' })));
}

/* ── Shop ──────────────────────────────────────────────────────────────── */
function shop() {
  const v = view;
  if (v.checkout) {
    return el('div', {}, el('header', {}, el('h1', { text: 'Checkout' })),
      el('main', {}, el('p', { text: `${v.cart.length} item(s) · pay with Visa ending 4242` }),
        control('place_order', () => act('place_order', {}, 'place_order'))));
  }
  return el('div', {}, el('header', {}, el('h1', { text: 'Shop' }), el('span', { class: 'muted', text: `Cart: ${v.cart.length}` }),
    control('checkout', () => act('checkout', {}, 'checkout'))),
    el('main', { class: 'list' }, v.products.map(p => el('div', { class: 'row' },
      el('span', { text: `${p.name} — ${p.price}` }),
      (() => { const [t, n] = CFG.labels.add; const a = { onclick: () => act('add', { id: p.id }, `add:${p.id}`) };
        if (n) { if (CFG.unlabelled) a.title = `${n}: ${p.name}`; else a['aria-label'] = `${n}: ${p.name}`; }
        else a['aria-label'] = `${t}: ${p.name}`;
        return el('button', a, t); })()))));
}

load();
setInterval(async () => {
  // Another window can change the world (a download lands in Files), so a
  // page re-reads it rather than trusting the render it last made.
  const r = await fetch(`${API}/view?app=${CFG.app}`); const next = await r.json();
  if (JSON.stringify(next) !== JSON.stringify(view)) { view = next; render(); }
}, 1500);
</script>
</body>
</html>
"""
