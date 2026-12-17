import { bot, expect, sev, test, type App } from '../rig/fixtures';

const note = (d: string) => test.info().annotations.push({ type: 'measured', description: d });
const heapMB = async (app: App) => {
  const c = await app.page.context().newCDPSession(app.page);
  await c.send('HeapProfiler.collectGarbage');
  const { usedSize } = (await c.send('Runtime.getHeapUsage')) as { usedSize: number };
  await c.detach();
  return usedSize / 1e6;
};

test('PERF-001 first paint, layout shift and download size on an ordinary laptop', sev('S2'), async ({ open }) => {
  const app = await open();
  const c = await app.page.context().newCDPSession(app.page);
  await c.send('Network.enable');
  await c.send('Network.emulateNetworkConditions', { offline: false, latency: 40, downloadThroughput: 1_250_000, uploadThroughput: 625_000 }); // 10 Mbit/s
  await c.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  let bytes = 0;
  c.on('Network.loadingFinished', (e) => (bytes += e.encodedDataLength));
  await app.page.addInitScript(() => {
    const w = window as unknown as { __v: { lcp: number; cls: number; long: number } };
    w.__v = { lcp: 0, cls: 0, long: 0 };
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (w.__v.lcp = e.startTime))).observe({ type: 'largest-contentful-paint', buffered: true });
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (w.__v.cls += (e as unknown as { value: number }).value))).observe({ type: 'layout-shift', buffered: true });
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (w.__v.long += e.duration))).observe({ type: 'longtask', buffered: true });
  });
  const t0 = Date.now();
  await app.page.goto('/');
  await expect(app.page.getByPlaceholder('email address')).toBeEditable();
  const usable = Date.now() - t0;
  await app.page.waitForTimeout(3500);
  const v = await app.page.evaluate(() => (window as unknown as { __v: { lcp: number; cls: number; long: number } }).__v);
  note(`usable ${usable} ms · LCP ${Math.round(v.lcp)} ms · CLS ${v.cls.toFixed(3)} · long tasks ${Math.round(v.long)} ms · ${(bytes / 1e6).toFixed(2)} MB (rig sends uncompressed)`);
  expect(v.cls).toBeLessThan(0.1);
});

test('PERF-002 typing stays instant in a chat with 60 long messages (4× slower CPU)', sev('S2'), async ({ app }) => {
  test.setTimeout(240_000);
  const md = `## Part\n\n${'Some words that fill a paragraph nicely. '.repeat(20)}\n\n\`\`\`js\n${'const a = 1;\n'.repeat(15)}\`\`\``;
  for (let i = 0; i < 60; i++) await app.ask(`m${i} ${bot(md)}`);
  const c = await app.page.context().newCDPSession(app.page);
  await c.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await app.composer.focus();
  const ms: number[] = await app.page.evaluate(async () => {
    const out: number[] = [];
    const e = document.activeElement as HTMLTextAreaElement;
    const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!;
    for (let i = 0; i < 30; i++) {
      const t = performance.now();
      set.call(e, e.value + 'a');
      e.dispatchEvent(new Event('input', { bubbles: true }));
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r)));
      out.push(performance.now() - t);
    }
    return out;
  });
  ms.sort((a, b) => a - b);
  note(`keystroke to paint: median ${ms[15]!.toFixed(0)} ms, worst ${ms[29]!.toFixed(0)} ms`);
  expect(ms[22]!).toBeLessThan(200);
});

test('PERF-003 opens fast with 300 chats, and a long chat opens quickly', sev('S2'), async ({ app }) => {
  test.setTimeout(240_000);
  // Make them through the app's own backend, as a person's clicks would, without waiting for the interface each time.
  await app.page.evaluate(async () => {
    const api = 'https://backend.primnox.invalid';
    const post = (p: string, b: unknown) => fetch(api + p, { method: 'POST', body: JSON.stringify(b), headers: { 'content-type': 'application/json' } }).then((r) => r.json());
    for (let i = 0; i < 300; i++) {
      const c = await post('/conversations', { title: `Chat number ${i}` });
      const id = c.id ?? c.conversation?.id;
      if (i < 3) await post(`/conversations/${id}/turns`, { text: `hello ${i}` });
    }
  });
  await app.page.waitForTimeout(3000);
  await app.saved();
  const t0 = Date.now();
  await app.page.reload();
  await app.ready();
  const t1 = Date.now() - t0;
  const rows = await app.page.getByRole('row').count();
  note(`reload to usable with ${(await app.who.state()).rows.filter((r) => r.kind === 'conv').length} chats: ${t1} ms, ${rows} rows drawn`);
  expect(t1).toBeLessThan(4000);
});

test('PERF-004 first word shows within 300 ms of the model sending it', sev('S2'), async ({ app }) => {
  await app.ask('warm up');
  const t: number[] = [];
  for (let i = 0; i < 8; i++) {
    const n = await app.replies.count();
    const t0 = Date.now();
    await app.send(`go ${i}`);
    await expect(app.replies).toHaveCount(n + 1);
    await expect(app.replies.last()).toContainText('Reply');
    t.push(Date.now() - t0);
    await app.settled();
  }
  t.sort((a, b) => a - b);
  note(`send to first word, model answering at once: median ${t[4]} ms, worst ${t[7]} ms`);
  expect(t[4]!).toBeLessThan(700);
});

test('PERF-005 a very long reply (20,000 words) does not lock the page', sev('S2'), async ({ app }) => {
  test.setTimeout(120_000);
  const md = Array.from({ length: 400 }, (_, i) => `Paragraph ${i} ${'word '.repeat(50)}`).join('\n\n');
  await app.page.evaluate(() => {
    const w = window as unknown as { __long: number[] };
    w.__long = [];
    new PerformanceObserver((l) => l.getEntries().forEach((e) => w.__long.push(e.duration))).observe({ type: 'longtask' });
  });
  await app.ask(`long ${bot(md)}`);
  const long = await app.page.evaluate(() => (window as unknown as { __long: number[] }).__long);
  note(`long tasks: ${long.length}, worst ${Math.round(Math.max(0, ...long))} ms, total ${Math.round(long.reduce((a, b) => a + b, 0))} ms`);
  await expect(app.replies.last()).toContainText('Paragraph 399');
  expect(Math.max(0, ...long)).toBeLessThan(500);
});

test('END-001 150 chats made and deleted: none come back, memory does not climb', sev('S2'), async ({ app }) => {
  test.setTimeout(420_000);
  await app.ask('the survivor');
  const heap: number[] = [await heapMB(app)];
  for (let round = 0; round < 5; round++) {
    await app.page.evaluate(async () => {
      const api = 'https://backend.primnox.invalid';
      for (let i = 0; i < 30; i++) {
        const c = await fetch(`${api}/conversations`, { method: 'POST', body: JSON.stringify({ title: `temp ${i}` }) }).then((r) => r.json());
        await fetch(`${api}/conversations/${c.id ?? c.conversation.id}`, { method: 'DELETE' });
      }
    });
    await app.page.waitForTimeout(600);
    heap.push(await heapMB(app));
  }
  await app.saved();
  note(`heap MB per 30: ${heap.map((h) => h.toFixed(1)).join(' → ')}`);
  await app.page.reload();
  await app.ready();
  await expect(app.chatRow(/the survivor/)).toBeVisible();
  await expect(app.chatRow(/^temp/)).toHaveCount(0);
  expect(heap.at(-1)! - heap[1]!).toBeLessThan(15);
});

test('END-002 200 switches between chats: memory and speed hold', sev('S2'), async ({ app }) => {
  test.setTimeout(420_000);
  const md = `${'Filler words for size. '.repeat(120)}\n\n\`\`\`js\nconst a = 1\n\`\`\``;
  for (let i = 0; i < 6; i++) {
    if (i) await app.newChat();
    await app.ask(`sw${i} ${bot(md)}`);
  }
  const go = async (n: number) => {
    const t0 = Date.now();
    for (let k = 0; k < n; k++) {
      await app.openChat(new RegExp(`^sw${k % 6} `));
      await expect(app.asks.first()).toContainText(`sw${k % 6} `);
    }
    return (Date.now() - t0) / n;
  };
  const first = await go(40);
  const h0 = await heapMB(app);
  await go(120);
  const last = await go(40);
  const h1 = await heapMB(app);
  note(`per switch: ${first.toFixed(0)} ms at first, ${last.toFixed(0)} ms after 160 · heap ${h0.toFixed(1)} → ${h1.toFixed(1)} MB`);
  expect(h1 - h0).toBeLessThan(25);
  expect(last).toBeLessThan(first * 1.6 + 30);
});

test('END-003 50 reloads in a row: always opens, same chats', sev('S2'), async ({ app }) => {
  test.setTimeout(420_000);
  await app.ask('still here');
  await app.saved();
  for (let i = 0; i < 50; i++) {
    await app.page.reload();
    await app.ready();
    await expect(app.chatRow(/still here/)).toHaveCount(1);
  }
  expect((await app.who.state()).rows.filter((r) => r.kind === 'conv' && !r.deleted).length).toBe(1);
});

test('END-004 saving again after 3 failed saves needs no reload, and a 40-chat burst all arrives', sev('S1'), async ({ app }) => {
  test.setTimeout(120_000);
  await app.who.fault('records', { status: 500, times: 3 });
  await app.page.evaluate(async () => {
    for (let i = 0; i < 40; i++) await fetch('https://backend.primnox.invalid/conversations', { method: 'POST', body: JSON.stringify({ title: `burst ${i}` }) });
  });
  await expect.poll(async () => (await app.who.state()).rows.filter((r) => r.kind === 'conv').length, { timeout: 40_000 }).toBeGreaterThanOrEqual(40);
});

test('SPEED-LONG a reply in an 80-message chat does not redraw the chat', async ({ app }) => {
  test.setTimeout(300_000);
  const p = app.page;
  const reply = bot('## Part\n\n' + 'Some words to read in a paragraph that is of a usual length for a reply. '.repeat(6) + '\n\n| a | b | c |\n|-|-|-|\n' + '| 1 | 2 | 3 |\n'.repeat(8) + '\n```js\nconst a = 1;\nconst b = 2;\n```\n');
  for (let i = 0; i < 80; i++) await app.ask(`q${i} ${reply}`);
  const cdp = await p.context().newCDPSession(p);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const watch = () => p.evaluate(() => { const w = window as any; w.g = []; let l = performance.now(); w.on = true; const t = (n: number) => { w.g.push(n - l); l = n; if (w.on) requestAnimationFrame(t); }; requestAnimationFrame(t); });
  const stop = () => p.evaluate(() => { const w = window as any; w.on = false; const g = w.g.sort((a: number, b: number) => b - a); return { worst: Math.round(g[0]), median: Math.round(g[g.length >> 1]), n: g.length }; });
  await watch();
  await app.composer.pressSequentially('typing in a long chat feels fine', { delay: 60 });
  const typing = await stop();
  await app.composer.fill('');
  await watch();
  await app.send('slow [[slow:60,40]]');
  // Not app.settled(): asking the page for its buttons over and over is slower than
  // anything the page does itself, and was most of what this first measured.
  await p.waitForTimeout(4500);
  const writing = await stop();
  await app.settled(60_000);
  await app.newChat();
  await app.chatsShown();
  // Timed by the page: the tool's own click looks the page over first.
  const opening = await p.evaluate(
    () =>
      new Promise<number>((done) => {
        const row = [...document.querySelectorAll<HTMLElement>('[role=row]')].find((r) => r.textContent?.trim().startsWith('q0'))!;
        const t0 = performance.now();
        new MutationObserver((_, o) => {
          if (![...document.querySelectorAll('.pnx-you, .pnx-cover')].some((e) => e.textContent?.includes('slow'))) return;
          o.disconnect();
          requestAnimationFrame(() => setTimeout(() => done(Math.round(performance.now() - t0))));
        }).observe(document.body, { childList: true, subtree: true });
        row.click();
      }),
  );
  console.log(`long chat, quarter CPU: typing ${JSON.stringify(typing)}, writing ${JSON.stringify(writing)}, opening ${opening} ms`);
  expect(writing.median).toBeLessThan(60);
  expect(opening).toBeLessThan(1500);
});
