/* A short film of the app in use, in out/film/: FILM=1 npx playwright test -c look.config.ts
   Edge with the real graphics card, so it moves as it does for a person. */
import { chromium } from '@playwright/test';
import { App, Person, bot, test, wire } from './rig/fixtures';

const NIGHT =
  'At night the light stops, so plants only breathe. They take in oxygen, burn the sugar they stored in daylight, and let out carbon dioxide. Some desert plants do it the other way round: they open their pores at night, when the air is cooler, to save water, and keep them shut all day.';
const HABIT =
  'Here it is.\n\n```html\n<!doctype html><html><head><title>Habit tracker</title><style>body{font:16px system-ui;margin:0;padding:32px;background:#f6f5ff;color:#222}.r{display:flex;gap:8px;margin:10px 0}.r b{width:110px}.d{width:26px;height:26px;border-radius:8px;background:#ddd9f7}.on{background:#6b70c9}</style></head><body><h1>Habit tracker</h1>' +
  ['Reading', 'Gym', 'Water'].map((h, i) => `<div class=r><b>${h}</b>${[0, 1, 2, 3, 4, 5, 6].map((d) => `<span class="d ${(d + i) % 3 ? 'on' : ''}"></span>`).join('')}</div>`).join('') +
  '</body></html>\n```';
const TRIPS =
  'Three short trips, from Hyderabad:\n\n| Place | Days | Cost | Best month |\n|-|-:|-:|-|\n| Goa | 3 | ₹14,500 | December |\n| Hampi | 2 | ₹6,200 | January |\n| Coorg | 4 | ₹18,900 | October |\n| Gokarna | 3 | ₹9,800 | November |\n\nHampi is the cheapest, and the closest by train.';

test('film', async () => {
  test.setTimeout(120_000);
  const b = await chromium.launch({ channel: 'msedge', args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });
  const view = { baseURL: 'http://localhost:5480', viewport: { width: 1280, height: 800 } };
  const who = new Person(`maya.${Math.random().toString(36).slice(2, 6)}@rig.test`);
  await who.set({
    script: {
      'Plan a weekend in Goa': bot('Two days, one beach each. Want it hour by hour?'),
      'Why is my Python loop so slow?': bot('It copies the list on every pass.'),
      'What do plants do at night?': `[[slow:${NIGHT.split(' ').length},45]]`,
      'Make me a habit tracker': bot(HABIT),
      'Compare three trips': bot(TRIPS),
    },
  });
  // Off camera: sign in and leave two chats behind.
  const c1 = await b.newContext(view);
  await wire(c1);
  const a1 = new App(await c1.newPage(), who);
  await a1.signIn();
  for (const q of ['Plan a weekend in Goa', 'Why is my Python loop so slow?']) {
    await a1.newChat();
    await a1.ask(q);
  }
  await a1.newChat();
  await a1.saved();
  const storageState = await c1.storageState({ indexedDB: true });
  await c1.close();

  const ctx = await b.newContext({ ...view, storageState, recordVideo: { dir: 'out/film', size: view.viewport } });
  await wire(ctx);
  // The stand-in streams w1 w2 w3…: each becomes the sentence's own word.
  await ctx.addInitScript((words) => {
    const real = window.fetch.bind(window);
    window.fetch = async (i: RequestInfo | URL, n?: RequestInit) => {
      const r = await real(i, n);
      if (!String(i instanceof Request ? i.url : i).includes('/chat/completions') || !r.body) return r;
      const d = new TextDecoder();
      const e = new TextEncoder();
      const swap = new TransformStream<Uint8Array, Uint8Array>({
        transform: (ch, c) => c.enqueue(e.encode(d.decode(ch, { stream: true }).replace(/\bw(\d+)\b/g, (_, k) => words[Number(k) - 1] ?? ''))),
      });
      return new Response(r.body.pipeThrough(swap), { status: r.status, headers: r.headers });
    };
  }, NIGHT.split(' '));
  const p = await ctx.newPage();
  const app = new App(p, who);
  await p.goto('/');
  await app.ready().catch(() => app.signIn());
  const beat = (ms: number) => p.waitForTimeout(ms);
  await beat(2200);
  await app.composer.pressSequentially('What do plants do at night?', { delay: 45 });
  await beat(300);
  await app.composer.press('Enter');
  await app.settled();
  await beat(700);
  await app.openChat('Plan a weekend in Goa');
  await beat(900);
  await app.openChat('What do plants do at night?');
  await beat(900);
  await app.send('Make me a habit tracker');
  await beat(2600);
  await p.getByRole('button', { name: 'Close artifact' }).click();
  await beat(800);
  // Tables you can use, and a reply asked for again, shorter.
  await app.send('Compare three trips');
  await app.settled();
  await beat(900);
  await p.getByRole('columnheader', { name: 'Cost' }).getByRole('button').click();
  await beat(1100);
  await p.getByRole('button', { name: 'Change this reply' }).click();
  await beat(900);
  await p.keyboard.press('Escape');
  await beat(300);
  // A project, with a chat dragged into it.
  await p.getByRole('button', { name: 'Chat list options' }).click();
  await beat(400);
  await p.getByRole('menuitem', { name: 'New project' }).click();
  await beat(400);
  await p.getByRole('dialog').getByRole('textbox').pressSequentially('Travel', { delay: 60 });
  await p.getByRole('button', { name: 'Create' }).click();
  await beat(700);
  const from = (await app.chatRow('Plan a weekend in Goa').boundingBox())!;
  const to = (await p.getByRole('button', { name: /^Travel/ }).first().boundingBox())!;
  await p.mouse.move(from.x + 60, from.y + 12);
  await p.mouse.down();
  await p.mouse.move(to.x + 80, to.y + 16, { steps: 25 });
  await beat(500);
  await p.mouse.up();
  await beat(1000);
  // Your own commands.
  await app.composer.pressSequentially('/', { delay: 60 });
  await beat(1300);
  await app.composer.fill('');
  // Its face, full screen: some moods, then back through the chats.
  await p.keyboard.press('Escape');
  await p.getByRole('button', { name: 'See Primnox’s face' }).click();
  await beat(1800);
  for (const m of ['Remembering', 'Running code', 'Proud', 'Cheeky', 'Inverted']) {
    await p.getByRole('button', { name: m, exact: true }).click();
    await beat(m === 'Remembering' ? 2600 : 2000);
  }
  await p.getByRole('button', { name: 'Time machine' }).click();
  await beat(1200);
  await p.mouse.move(400, 350, { steps: 10 });
  await p.mouse.down();
  await p.mouse.move(560, 350, { steps: 50 });
  await beat(300);
  await p.mouse.up();
  await beat(1200);
  await p.getByRole('button', { name: 'Close' }).click();
  await beat(400);
  await p.getByRole('button', { name: 'Collapse sidebar' }).click();
  await beat(800);
  await p.mouse.move(700, 300);
  await p.getByRole('button', { name: 'Library', exact: true }).first().click();
  await beat(1100);
  await app.settings('Appearance');
  await beat(900);
  await p.getByText('Light', { exact: true }).first().click();
  await beat(1200);
  await p.getByRole('radio', { name: 'Larger' }).scrollIntoViewIfNeeded();
  await beat(500);
  await p.getByRole('radio', { name: 'Large', exact: true }).click();
  await beat(900);
  await p.getByRole('button', { name: 'New chat', exact: true }).first().click();
  await beat(700);
  // The drop follows the pointer.
  await p.mouse.move(980, 180, { steps: 30 });
  await beat(500);
  await p.mouse.move(500, 560, { steps: 30 });
  await beat(900);
  const v = p.video()!;
  await ctx.close();
  await v.saveAs('out/film/primnox.webm');
  await b.close();
});
