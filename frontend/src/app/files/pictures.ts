/* The pictures on the shelf, each made once from the file itself: a photo made small, a PDF's first page, the first
 * words, cells or slide of the rest as the viewer reads them. Two at a time, what was asked for last first, so flipping
 * past thirty files doesn't leave thirty waiting in front of the one you stopped at.
 *
 * A file that can't be read has no picture and that is no error: it stands there in its colour, with its name. */
import { api } from '../../lib/crs';
import type { DocBlock } from '../viewer/DocViewer';
import type { Cell, Sheet } from '../viewer/SheetViewer';
import type { Slide } from '../viewer/SlideViewer';
import type { ShelfItem } from './shelfItems';

/** How a photo is laid: filling the place, its top filling it, or whole with its colour round it. */
export type Laid = 'full' | 'top' | 'whole';
export type Picture =
  | { is: 'image'; url: string; laid: (ratio: number) => Laid; w: number; h: number }
  | { is: 'slide'; slide: Slide; aspect: number; wide: number; id: string }
  | { is: 'cells'; rows: (Cell | null)[][]; widths: number[] }
  | { is: 'blocks'; blocks: DocBlock[] }
  | { is: 'words'; text: string; code: boolean };

/* Twice the largest it is shown at. */
const WIDE = 1000;
/** Kept, about 60 KB each. Far more than stand in the page, so none of those is ever let go. */
const KEEP = 160;

const kept = new Map<string, Picture | null>();
type Job = { make: () => Promise<Picture | null>; hears: Set<(p: Picture | null) => void>; on: boolean };
const jobs = new Map<string, Job>();
let busy = 0;

function keep(key: string, p: Picture | null) {
  kept.set(key, p);
  if (kept.size <= KEEP) return;
  const [old, was] = kept.entries().next().value!;
  kept.delete(old);
  if (was?.is === 'image') URL.revokeObjectURL(was.url);
}

function next() {
  while (busy < 2) {
    const [key, job] = [...jobs].reverse().find(([, j]) => !j.on) ?? [];
    if (!key || !job) return;
    job.on = true;
    busy += 1;
    job.make().then(
      (p) => { keep(key, p); return p; },
      () => null, // the service may be back by the next time it is asked
    ).then((p) => {
      busy -= 1;
      jobs.delete(key);
      job.hears.forEach((f) => f(p));
      next();
    });
  }
}

/** What there is already: undefined when it hasn't been made. */
export function madeAlready(key: string): Picture | null | undefined {
  const p = kept.get(key);
  if (p !== undefined) { kept.delete(key); kept.set(key, p); }
  return p;
}
/** Asks for one. Call what comes back to stop waiting; if nobody else waits and it isn't begun, it won't be. */
export function askFor(key: string, make: () => Promise<Picture | null>, hear: (p: Picture | null) => void): () => void {
  const job = jobs.get(key) ?? { make, hears: new Set(), on: false };
  job.hears.add(hear);
  // Asked again is asked last.
  if (!job.on) { jobs.delete(key); jobs.set(key, job); }
  next();
  return () => {
    job.hears.delete(hear);
    if (!job.on && !job.hears.size && jobs.get(key) === job) jobs.delete(key);
  };
}
/** Changed in the viewer: its picture is of how it was. */
export function forgetPicture(key: string) {
  const was = kept.get(key);
  kept.delete(key);
  if (was?.is === 'image') setTimeout(() => URL.revokeObjectURL(was.url), 5000);
}

export function lay(w: number, h: number, ratio: number): Laid {
  const r = w / h;
  if (!Number.isFinite(r) || Math.max(w, h) < 200) return 'whole';
  // A long page or a screenshot of one: whole, it was a stripe.
  if (r < 0.45) return 'top';
  return r > ratio * 0.62 && r < ratio * 1.75 ? 'full' : 'whole';
}

const bytesOf = async (id: string) => {
  const r = await fetch(api.assetUrl(id, true));
  if (!r.ok) throw new Error(String(r.status));
  return r.blob();
};
const toUrl = async (c: HTMLCanvasElement) => {
  const b = await new Promise<Blob | null>((ok) => c.toBlob(ok, 'image/webp', 0.86));
  c.width = c.height = 0;
  if (!b) throw new Error('no picture');
  return URL.createObjectURL(b);
};

/* A photo from a camera is 200 MB unpacked and seven of them stand here. Each is unpacked once, off to the side, and what
   is kept is the size it is shown at. */
async function photo(id: string): Promise<Picture | null> {
  const blob = await bytesOf(id);
  const whole = URL.createObjectURL(blob);
  const img = new Image();
  try {
    await new Promise((ok, no) => { img.onload = ok; img.onerror = no; img.src = whole; });
  } catch {
    URL.revokeObjectURL(whole);
    return null;
  }
  const [w, h] = [img.naturalWidth, img.naturalHeight];
  const laid = (ratio: number) => lay(w, h, ratio);
  const drawn = blob.type.includes('svg');
  if (drawn || (w <= WIDE && h <= WIDE * 1.5 && !blob.type.includes('gif'))) return { is: 'image', url: whole, laid, w, h };
  try {
    const tall = w / h < 0.45 ? Math.min(h, w * 1.5) : h;
    const by = Math.min(1, WIDE / w);
    const [tw, th] = [Math.max(1, Math.round(w * by)), Math.max(1, Math.round(tall * by))];
    const small = await createImageBitmap(img, 0, 0, w, tall, { resizeWidth: tw, resizeHeight: th, resizeQuality: 'high' });
    const c = document.createElement('canvas');
    [c.width, c.height] = [tw, th];
    c.getContext('2d')!.drawImage(small, 0, 0);
    small.close();
    const url = await toUrl(c);
    URL.revokeObjectURL(whole);
    return { is: 'image', url, laid, w, h };
  } catch {
    return { is: 'image', url: whole, laid, w, h };
  }
}

async function firstPage(id: string): Promise<Picture | null> {
  const [{ load }, data] = await Promise.all([import('../viewer/PdfViewer'), bytesOf(id).then((b) => b.arrayBuffer())]);
  const pdf = await load();
  const task = pdf.getDocument({ data, isEvalSupported: false, enableXfa: false });
  try {
    // One with a password has no page to show until it is opened.
    const page = await (await task.promise).getPage(1);
    const view = page.getViewport({ scale: WIDE / page.getViewport({ scale: 1 }).width });
    const c = document.createElement('canvas');
    [c.width, c.height] = [Math.round(view.width), Math.min(Math.round(view.height), WIDE * 2)];
    await page.render({ canvasContext: c.getContext('2d')!, viewport: view }).promise;
    const [w, h] = [c.width, c.height];
    return { is: 'image', url: await toUrl(c), laid: () => (w / h > 1.75 ? 'whole' : 'top'), w, h };
  } finally {
    void task.destroy().catch(() => undefined);
  }
}

/** What the viewer would show, cut to what fits on a place on the shelf: the rest of a long file isn't kept. */
export async function firstWords(id: string, changed: boolean): Promise<Picture | null> {
  // Changed here, the file is its newest version, which the viewer opens too.
  const now = changed ? (await api.assetVersions(id).catch(() => null))?.head || id : id;
  const p = await api.preview(now);
  if (p?.kind === 'slides' && p.slides?.[0]) return { is: 'slide', slide: p.slides[0], aspect: p.aspect || 16 / 9, wide: p.width_pt || 960, id: now };
  if (p?.kind === 'document') {
    const blocks = (p.blocks as DocBlock[] ?? []).filter((b) => b.text?.trim() || b.type === 'table').slice(0, 14);
    return blocks.length ? { is: 'blocks', blocks: blocks.map((b) => ({ ...b, text: b.text?.slice(0, 500), rows: b.rows?.slice(0, 6), cells: b.cells?.slice(0, 6) })) } : null;
  }
  if (p?.kind === 'sheets' && p.sheets?.[0]) {
    const { gridOf } = await import('../viewer/SheetViewer');
    const sheet = p.sheets[0] as Sheet;
    const grid = gridOf(sheet.grid ? sheet : { ...sheet, rows: sheet.rows.slice(0, 40) });
    const rows = grid.rows.slice(0, 14).map((r) => r.slice(0, 7));
    return rows.some((r) => r.some((c) => c?.t)) ? { is: 'cells', rows, widths: grid.widths.slice(0, 7) } : null;
  }
  const text = (p?.kind === 'text' || p?.kind === 'web') && typeof p.text === 'string' ? p.text.slice(0, 3000) : '';
  if (!text.trim()) return null;
  return { is: 'words', text: text.split('\n').slice(0, 34).map((l: string) => l.slice(0, 160)).join('\n'), code: !['text', 'txt', 'log', 'markdown', 'rst'].includes(p.language) };
}

export function maker(item: ShelfItem, changed = false): (() => Promise<Picture | null>) | null {
  if (item.shows === 'image') return () => photo(item.id);
  if (item.shows === 'pdf') return () => firstPage(item.id);
  if (item.shows === 'words') return () => firstWords(item.id, changed);
  return null;
}
