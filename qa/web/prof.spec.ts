/* Where the time goes when the first message is sent: PROF=1 npx playwright test -c look.config.ts
   PROF=js also says which functions, but starting the profiler stalls the page for up to half a second. */
import { chromium } from '@playwright/test';
import { App, Person, bot, test, wire } from './rig/fixtures';

test('send', async () => {
  test.setTimeout(120_000);
  const b = await chromium.launch({ channel: 'msedge', args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });
  const ctx = await b.newContext({ baseURL: 'http://localhost:5480', viewport: { width: 1280, height: 800 } });
  await wire(ctx);
  const who = new Person(`prof.${Math.random().toString(36).slice(2, 7)}@rig.test`);
  await who.set({ script: { hello: bot('Hi there. How can I help?') } });
  const app = new App(await ctx.newPage(), who);
  await app.signIn();
  const p = app.page;
  if (process.env.CSS) await p.addStyleTag({ content: process.env.CSS });
  await p.waitForTimeout(1500);
  const cdp = await ctx.newCDPSession(p);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await p.evaluate(() => {
    const w = window as unknown as { gaps: number[]; long: string[] };
    w.gaps = [];
    w.long = [];
    let last = performance.now();
    const tick = (t: number) => {
      w.gaps.push(Math.round(t - last));
      last = t;
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    new PerformanceObserver((l) => {
      for (const e of l.getEntries() as any[]) w.long.push(`${Math.round(e.duration)}ms render@${Math.round(e.renderStart - e.startTime)} style@${Math.round(e.styleAndLayoutStart - e.startTime)} ${e.scripts.map((s: any) => `${s.invoker}:${s.sourceFunctionName || '?'}@${s.sourceURL.split('/').pop()} ${Math.round(s.duration)}ms (layout ${Math.round(s.forcedStyleAndLayoutDuration)})`).join(' | ')}`);
    }).observe({ type: 'long-animation-frame', buffered: false });
  });
  await cdp.send('Profiler.enable');
  await cdp.send('Profiler.setSamplingInterval', { interval: 400 });
  const events: any[] = [];
  if (process.env.PROF === 'trace') {
    cdp.on('Tracing.dataCollected', (e) => events.push(...e.value));
    await cdp.send('Tracing.start', { transferMode: 'ReportEvents', traceConfig: { includedCategories: ['devtools.timeline', 'v8', 'blink', 'disabled-by-default-devtools.timeline', 'toplevel', 'loading'] } });
  }
  for (const round of process.env.PROF === 'trace' ? [1] : [1, 2, 3]) {
    await app.composer.fill('hello');
    await p.waitForTimeout(600);
    await p.evaluate(() => { const w = window as any; w.gaps.length = 0; w.long.length = 0; });
    if (process.env.PROF === 'js') await cdp.send('Profiler.start');
    await p.evaluate(() => {
      const w = window as any;
      w.anims = new Set();
      const t = setInterval(() => document.getAnimations().forEach((a: any) => {
        const el = a.effect?.target as Element | undefined;
        w.anims.add(`${a.animationName ?? a.transitionProperty ?? 'script'} ${a.effect?.pseudoElement ?? ''} <${el?.tagName.toLowerCase()} ${String(el?.className?.baseVal ?? el?.className).split(' ').filter((c) => !/^(___|f[a-z0-9]{5,7}$)/.test(c)).join('.')}> ${a.effect?.getTiming().iterations} ${a.effect?.getKeyframes().flatMap((k: any) => Object.keys(k).filter((x) => !['offset', 'computedOffset', 'easing', 'composite'].includes(x))).filter((x: string, i: number, l: string[]) => l.indexOf(x) === i)}`);
      }), 60);
      setTimeout(() => clearInterval(t), 2400);
    });
    await app.composer.press('Enter');
    await p.waitForTimeout(2500);
    if (process.env.ANIMS && round === 1) console.log((await p.evaluate(() => [...(window as any).anims])).join('\n'));
    const profile = process.env.PROF === 'js' ? ((await cdp.send('Profiler.stop')) as any).profile : { nodes: [], samples: [] };
    const r = await p.evaluate(() => ({ gaps: (window as any).gaps.filter((g: number) => g > 40), long: (window as any).long }));
    console.log(`round ${round}: frames over 40ms: ${r.gaps.join(', ')}`);
    for (const l of r.long) console.log('  ', l);
    const self = new Map<string, number>();
    const byId = new Map(profile.nodes.map((n: any) => [n.id, n]));
    profile.samples.forEach((id: number, i: number) => {
      const n = byId.get(id) as any;
      const k = `${n.callFrame.functionName || '(anon)'} ${n.callFrame.url.split('/').pop()}:${n.callFrame.lineNumber}`;
      self.set(k, (self.get(k) ?? 0) + profile.timeDeltas[i] / 1000);
    });
    console.log('  top:', [...self].filter(([k]) => !/^\((idle|program)/.test(k)).sort((a, b) => b[1] - a[1]).slice(0, 14).map(([k, v]) => `${v.toFixed(0)}ms ${k}`).join('; '));
    await app.newChat();
    await p.waitForTimeout(1200);
  }
  if (process.env.PROF === 'trace') {
    const done = new Promise((r) => cdp.once('Tracing.tracingComplete', r));
    await cdp.send('Tracing.end');
    await done;
    const main = events.find((e) => e.name === 'thread_name' && e.args?.name === 'CrRendererMain' && events.filter((x) => x.pid === e.pid && x.tid === e.tid).length > 2000);
    const big = events.filter((e) => e.pid === main?.pid && e.tid === main?.tid && e.dur > 25_000).sort((a, c) => a.ts - c.ts);
    for (const e of big) console.log(`  trace ${Math.round(e.ts / 1000) % 100000} ${Math.round(e.dur / 1000)}ms ${e.name} ${JSON.stringify(e.args?.data ?? e.args ?? {}).slice(0, 260)}`);
  }
  await b.close();
});
