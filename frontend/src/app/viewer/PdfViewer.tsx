import { memo, useEffect, useRef, useState, type CSSProperties } from 'react';
import { Body1, Button, Caption1, Field, Input, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxAdd, PnxMinus } from '@primnox/ui';
import type { PDFDocumentProxy, PDFPageProxy, RenderTask } from 'pdfjs-dist';
import { useElementWidth } from '../useWidth';
import { FindBox, findKey, mark, rangesOf, unmark } from './FindBox';
import './viewer.css';

/* A PDF drawn by the app itself. The browser's own viewer isn't there on Android, shows only
 * the first page on an iPhone, and on a computer is a grey toolbar from another program.
 * If this one can't read the file, that one is still the way out (`fallback`). */

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS },
  bar: { flex: 'none', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '2px', minHeight: '32px' },
  grow: { flex: 1 },
  count: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap', paddingLeft: '4px' },
  zoom: { minWidth: '52px' },
  desk: {
    flex: 1, minHeight: 0, overflow: 'auto', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground4, overscrollBehavior: 'contain',
    ':focus-visible': { outline: '2px solid var(--pnx-main, #8e95e1)', outlineOffset: '1px' },
  },
  pages: { width: 'max-content', minWidth: '100%', boxSizing: 'border-box', padding: '14px', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '14px' },
  page: { position: 'relative', flex: 'none', backgroundColor: '#fff', boxShadow: '0 8px 30px -18px rgba(0,0,0,.6)', borderRadius: '2px', colorScheme: 'light' },
  canvas: { display: 'block', width: '100%', height: '100%' },
  link: { position: 'absolute', borderRadius: '2px', ':hover': { backgroundColor: 'rgba(91,100,201,.18)' } },
  center: { height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: tokens.spacingVerticalM },
  ask: { width: 'min(320px, 90%)', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
});

type Lib = typeof import('pdfjs-dist');
let lib: Promise<Lib> | null = null;
/* Over a megabyte, so it arrives with the first PDF and not with the app. The "legacy" build
   is the one for browsers and webviews a year or two old. */
export const load = () =>
  (lib ??= (async () => {
    const [pdf, { default: PdfWorker }] = await Promise.all([import('pdfjs-dist/legacy/build/pdf.mjs') as unknown as Promise<Lib>, import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?worker')]);
    pdf.GlobalWorkerOptions.workerPort = new PdfWorker();
    return pdf;
  })().catch((e) => {
    lib = null; // a dropped connection: the next file tries again
    throw e;
  }));

type Size = { w: number; h: number };
type Link = { box: CSSProperties; url?: string; page?: number };
const MOST_PIXELS = 12_000_000;

const Page = memo(function Page({ doc, n, size, wide, near, needle, hit, onGo }: { doc: PDFDocumentProxy; n: number; size: Size; wide: number; near: boolean; needle: string; hit: number; onGo: (page: number) => void }) {
  const s = useStyles();
  const canvas = useRef<HTMLCanvasElement>(null);
  const words = useRef<HTMLDivElement>(null);
  const [links, setLinks] = useState<Link[]>([]);
  const [drawn, setDrawn] = useState(0);
  const shown = useRef('');
  const high = (wide * size.h) / size.w;
  useEffect(() => {
    const c = canvas.current;
    const t = words.current;
    if (!near || !c || !t) return undefined;
    let live = true;
    let task: RenderTask | null = null;
    let text: { cancel: () => void } | null = null;
    void (async () => {
      const [pdf, page] = await Promise.all([load(), doc.getPage(n) as Promise<PDFPageProxy>]);
      if (!live) return;
      const view = page.getViewport({ scale: wide / page.getViewport({ scale: 1 }).width });
      // A phone gives a page's picture only so much memory; past it the page stays white.
      const dense = Math.min(window.devicePixelRatio || 1, 2.5, Math.sqrt(MOST_PIXELS / (view.width * view.height)));
      // Drawn aside and put in place whole: resizing the one on screen would blank it first.
      const aside = document.createElement('canvas');
      aside.width = Math.floor(view.width * dense);
      aside.height = Math.floor(view.height * dense);
      task = page.render({ canvasContext: aside.getContext('2d')!, viewport: view, transform: [dense, 0, 0, dense, 0, 0] });
      await task.promise;
      if (!live) return;
      c.width = aside.width;
      c.height = aside.height;
      c.getContext('2d')?.drawImage(aside, 0, 0);
      aside.width = aside.height = 0;
      t.replaceChildren();
      t.style.setProperty('--scale-factor', String(view.scale));
      const layer = new pdf.TextLayer({ textContentSource: await page.getTextContent(), container: t, viewport: view });
      text = layer;
      await layer.render();
      if (!live) return;
      setDrawn((v) => v + 1);
      const found: Link[] = [];
      for (const a of await page.getAnnotations()) {
        if (a.subtype !== 'Link') continue;
        const [x1, y1, x2, y2] = view.convertToViewportRectangle(a.rect) as [number, number, number, number];
        const box = { left: `${(Math.min(x1, x2) / view.width) * 100}%`, top: `${(Math.min(y1, y2) / view.height) * 100}%`, width: `${(Math.abs(x2 - x1) / view.width) * 100}%`, height: `${(Math.abs(y2 - y1) / view.height) * 100}%` };
        if (/^(https?|mailto):/i.test(a.url ?? '')) found.push({ box, url: a.url });
        else if (a.dest) {
          const to = typeof a.dest === 'string' ? await doc.getDestination(a.dest) : a.dest;
          const at = to?.[0] && typeof to[0] === 'object' ? await doc.getPageIndex(to[0]).catch(() => -1) : -1;
          if (at >= 0) found.push({ box, page: at });
        }
      }
      if (live) setLinks(found);
    })().catch(() => undefined); // cancelled, or a page that can't be drawn: it stays white
    return () => {
      live = false;
      task?.cancel();
      text?.cancel();
    };
  }, [doc, n, near, wide]);
  // Far away again: let go of its picture.
  useEffect(() => {
    if (near || !canvas.current) return;
    canvas.current.width = canvas.current.height = 0;
    words.current?.replaceChildren();
    setLinks([]);
  }, [near]);
  useEffect(() => {
    if (!needle || hit < 0) shown.current = '';
    if (!needle || hit < 0 || !words.current || !drawn) return;
    const all = rangesOf(words.current, needle);
    const now = all[Math.min(hit, all.length - 1)];
    mark(all, now);
    // Drawn again (zoomed, or scrolled back to), it is coloured again but doesn't pull the page to it.
    const which = `${needle} ${hit}`;
    if (now && shown.current !== which) now.startContainer.parentElement?.scrollIntoView?.({ block: 'center', inline: 'nearest' });
    shown.current = which;
  }, [needle, hit, drawn]);
  return (
    <div className={s.page} data-page={n} role="group" aria-label={`Page ${n}`} style={{ width: wide, height: high }}>
      <canvas ref={canvas} className={s.canvas} width={0} height={0} />
      <div ref={words} className="pnx-pdf-text" />
      {links.map((l, i) =>
        l.url ? (
          <a key={i} className={s.link} style={l.box} href={l.url} target="_blank" rel="noreferrer noopener" aria-label={l.url} title={l.url} />
        ) : (
          <a key={i} className={s.link} style={l.box} href={`#page-${l.page! + 1}`} aria-label={`Go to page ${l.page! + 1}`} onClick={(e) => { e.preventDefault(); onGo(l.page!); }} />
        ),
      )}
    </div>
  );
});

export function PdfViewer({ url, name, fallback }: { url: string; name: string; fallback: React.ReactNode }) {
  const s = useStyles();
  const desk = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLInputElement>(null);
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [sizes, setSizes] = useState<Size[]>([]);
  const [failed, setFailed] = useState(false);
  const [ask, setAsk] = useState<{ wrong: boolean; send: (p: string) => void } | null>(null);
  const [secret, setSecret] = useState('');
  const [zoom, setZoom] = useState(1);
  const [at, setAt] = useState(0);
  const [near, setNear] = useState<[number, number]>([0, 2]);
  const width = useElementWidth(desk);

  useEffect(() => {
    let live = true;
    let stop: (() => void) | null = null;
    void (async () => {
      const pdf = await load();
      if (!live) return;
      const task = pdf.getDocument({ url, isEvalSupported: false, enableXfa: false });
      stop = () => void task.destroy().catch(() => undefined);
      task.onPassword = (send: (p: string) => void, why: number) => live && setAsk({ wrong: why === 2, send });
      const got = await task.promise;
      const first = (await got.getPage(1)).getViewport({ scale: 1 });
      if (!live) return;
      setAsk(null);
      setSizes(Array.from({ length: got.numPages }, () => ({ w: first.width, h: first.height })));
      setDoc(got);
      // Most files have one page size: the odd ones are set right as they are measured.
      for (let n = 2; n <= got.numPages && live; n++) {
        const v = (await got.getPage(n)).getViewport({ scale: 1 });
        if (live && (Math.abs(v.width - first.width) > 1 || Math.abs(v.height - first.height) > 1)) setSizes((all) => all.map((z, i) => (i === n - 1 ? { w: v.width, h: v.height } : z)));
      }
    })().catch(() => live && setFailed(true));
    return () => {
      live = false;
      stop?.();
      unmark();
    };
  }, [url]);

  // Fitted to the width at 100%, but never a page so wide that a line takes a head turn.
  const edge = width < 500 ? 8 : 14;
  const fit = Math.min(Number.isFinite(width) ? width - edge * 2 - (edge > 8 ? 16 : 0) : 760, 900);
  const look = () => {
    const el = desk.current;
    if (!el) return;
    const tops = Array.from(el.querySelectorAll<HTMLElement>('[data-page]'));
    if (!tops.length) return;
    const y = el.getBoundingClientRect().top;
    const rects = tops.map((p) => p.getBoundingClientRect());
    const mid = y + el.clientHeight / 2;
    const now = rects.findIndex((r) => r.bottom >= mid);
    setAt(now < 0 ? tops.length - 1 : now);
    const a = rects.findIndex((r) => r.bottom > y - el.clientHeight);
    const b = rects.findIndex((r) => r.top > y + el.clientHeight * 2);
    setNear((was) => {
      const next: [number, number] = [Math.max(0, a), b < 0 ? tops.length : b];
      return was[0] === next[0] && was[1] === next[1] ? was : next;
    });
  };
  // eslint-disable-next-line react-hooks/exhaustive-deps -- look reads the page as it now is
  useEffect(look, [doc, zoom, fit, sizes]);
  const go = (page: number, smooth = false) => {
    const el = desk.current;
    const p = el?.querySelectorAll<HTMLElement>('[data-page]')[page];
    if (el && p) el.scrollTo({ top: el.scrollTop + p.getBoundingClientRect().top - el.getBoundingClientRect().top - 14, behavior: smooth ? 'smooth' : 'auto' });
  };
  // Zooming keeps the place being read, not the number of pixels scrolled.
  const scale = (next: number) => {
    const el = desk.current;
    const share = el ? (el.scrollTop + el.clientHeight / 2) / el.scrollHeight : 0;
    setZoom(Math.max(0.5, Math.min(4, next)));
    requestAnimationFrame(() => {
      if (!el) return;
      el.scrollTop = share * el.scrollHeight - el.clientHeight / 2;
      el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2;
    });
  };

  const [find, setFind] = useState('');
  const [hit, setHit] = useState(0);
  // Which page each match is on, and which one of that page's it is.
  const [hits, setHits] = useState<{ page: number; nth: number }[]>([]);
  const needle = find.trim().toLowerCase();
  useEffect(() => {
    setHits([]);
    setHit(0);
    unmark();
    if (!needle || !doc) return undefined;
    let live = true;
    const t = setTimeout(async () => {
      const out: { page: number; nth: number }[] = [];
      for (let n = 1; n <= doc.numPages && live && out.length < 2000; n++) {
        const items = (await (await doc.getPage(n)).getTextContent()).items as { str?: string }[];
        const all = items.map((i) => i.str ?? '').join('').toLowerCase();
        let nth = 0;
        for (let i = all.indexOf(needle); i >= 0; i = all.indexOf(needle, i + needle.length)) out.push({ page: n - 1, nth: nth++ });
        if (live && out.length && (n % 10 === 0 || n === doc.numPages)) setHits([...out]);
      }
      if (live) setHits(out);
    }, 180);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [needle, doc]);
  const now = hits[hit];
  useEffect(() => {
    if (now) go(now.page);
  }, [now?.page]); // eslint-disable-line react-hooks/exhaustive-deps -- within a page the match itself scrolls

  if (failed) return <>{fallback}</>;
  if (ask)
    return (
      <form
        className={s.center}
        onSubmit={(e) => {
          e.preventDefault();
          ask.send(secret);
          setSecret('');
        }}
      >
        <div className={s.ask}>
          <Body1>This PDF has a password.</Body1>
          <Field label="Password" validationMessage={ask.wrong ? 'That password didn’t open it. Try again.' : undefined}>
            <Input type="password" autoComplete="off" value={secret} onChange={(_, d) => setSecret(d.value)} autoFocus />
          </Field>
          <Button appearance="primary" type="submit" disabled={!secret}>Open</Button>
        </div>
      </form>
    );
  return (
    <div className={s.root} onKeyDown={(e) => findKey(e, box)}>
      <div className={s.bar}>
        <Caption1 className={s.count} aria-live="polite">{doc ? `Page ${at + 1} of ${doc.numPages}` : ''}</Caption1>
        <span className={s.grow} />
        <Tooltip content="Zoom out" relationship="label"><Button appearance="subtle" size="small" icon={<PnxMinus />} disabledFocusable={zoom <= 0.5} onClick={() => scale(zoom / 1.25)} /></Tooltip>
        <Tooltip content="Fit the width" relationship="description"><Button appearance="subtle" size="small" className={s.zoom} onClick={() => scale(1)}>{Math.round(zoom * 100)}%</Button></Tooltip>
        <Tooltip content="Zoom in" relationship="label"><Button appearance="subtle" size="small" icon={<PnxAdd />} disabledFocusable={zoom >= 4} onClick={() => scale(zoom * 1.25)} /></Tooltip>
        <FindBox label="Find in this PDF" value={find} onChange={setFind} count={hits.length} at={hit} onStep={(by) => setHit((n) => (n + by + hits.length) % hits.length)} inputRef={box} />
      </div>
      <div ref={desk} className={s.desk} tabIndex={0} role="region" aria-label={`Pages of ${name}`} onScroll={look}>
        {doc ? (
          <div className={mergeClasses('pnx-reply-in', s.pages)} style={{ padding: edge, gap: edge }}>
            {sizes.map((z, i) => (
              <Page key={i} doc={doc} n={i + 1} size={z} wide={Math.round(fit * zoom * Math.min(1, z.w / Math.max(sizes[0]!.w, 1)))} near={i >= near[0] && i < near[1]} needle={needle} hit={now?.page === i ? now.nth : -1} onGo={go} />
            ))}
          </div>
        ) : (
          <div className={s.center}><GooSpinner size="tiny" /><Caption1>Reading…</Caption1></div>
        )}
      </div>
    </div>
  );
}
