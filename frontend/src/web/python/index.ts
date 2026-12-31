/* Python in the person's own browser, to make the files a chat asks for: a PDF, a Word, Excel or PowerPoint file, a chart (files.ts has what the
 * model is told). Nothing leaves the browser for it. The parts, some 15 to 25 MB, come from this site the first time and are kept.
 *
 * Where it runs and what it can't reach: box.ts. This side takes from there only names and bytes. */
import exporter from '../../../../backend/primnox2/artifacts/export.py?raw';
import cards from '../../../../backend/primnox2/context/cards.py?raw';
import helper from '../../../../backend/primnox2/sandbox/doc_themes.py?raw';
import lock from '../../../python/lock.json';
import { boxPage } from './box';

type Part = { of: string; name: string; url: string; sha256: string; bytes: number };
export type MadeFile = { name: string; data: Uint8Array };
export type Made = { ok: boolean; why: string; out: string; files: MadeFile[]; leftOut: number };
export type Job = {
  code: string;
  files: MadeFile[];
  signal?: AbortSignal;
  onStep?: (words: string) => void;
  /** Python files of ours it may import, by their path, and what those import. */
  modules?: Record<string, string>;
  imports?: string[];
};

const SECONDS = 120;
const OPEN_SECONDS = 60;
const MOST_FILES = 20;
const MOST_BYTES = 40 * 1024 * 1024;
const KEPT = 'primnox-python';
const parts = lock.files as Part[];
const served = (f: Part) => `${f.sha256.slice(0, 16)}-${f.name.replace(/[^\w.-]/g, '_')}`;

/** A file's name and nothing else. As runner.py safe_name. */
export const safeName = (name: string): string => {
  // eslint-disable-next-line no-control-regex
  const said = name.replace(/[\u0000-\u001f\u007f/\\:*?"<>|]/g, '').replace(/^[ .]+|[ .]+$/g, '').slice(0, 120);
  return said || 'file';
};

const OURS: Record<string, string> = { Report: 'reportlab', Doc: 'docx', Deck: 'pptx', Sheet: 'openpyxl', chart_style: 'matplotlib' };
const INDIAN: [string, RegExp][] = [
  ['Devanagari', /[\u0900-\u097f]/], ['Bengali', /[\u0980-\u09ff]/], ['Gurmukhi', /[\u0a00-\u0a7f]/], ['Gujarati', /[\u0a80-\u0aff]/], ['Oriya', /[\u0b00-\u0b7f]/],
  ['Tamil', /[\u0b80-\u0bff]/], ['Telugu', /[\u0c00-\u0c7f]/], ['Kannada', /[\u0c80-\u0cff]/], ['Malayalam', /[\u0d00-\u0d7f]/], ['Sinhala', /[\u0d80-\u0dff]/],
];

/** What a script needs, by what it imports and the letters in it: a Word file doesn't wait for the charts. */
export function partsFor(code: string, words = '', imports: string[] = []): Part[] {
  const needs = lock.needs as Record<string, string[]>;
  const want = new Set<string>(['engine']);
  const add = (module: string) => needs[module]?.forEach((n) => want.add(n));
  imports.forEach(add);
  for (const m of code.matchAll(/^[ \t]*(?:from[ \t]+([\w.]+)[ \t]+import|import[ \t]+([^\n#;]+))/gm))
    for (const name of m[1] ? [m[1]] : m[2]!.split(',')) add(name.trim().split(/[\s.]/)[0]!);
  if (/\bprimnox_docs\b/.test(code)) for (const [name, module] of Object.entries(OURS)) if (new RegExp(`\\b${name}\\b`).test(code)) add(module);
  if (/\bsheet_name\b|\.to_excel\b|\.read_excel\b/.test(code)) add('openpyxl');
  if (/\.plot\b/.test(code)) add('matplotlib');
  const all = code + words;
  for (const [script, letters] of INDIAN) if (letters.test(all)) want.add(`font:${script}`);
  // eslint-disable-next-line no-control-regex
  if (want.has('reportlab') && /[^\u0000-\u00ff\u0900-\u0dff]/.test(all)) want.add('font:other');
  return parts.filter((f) => want.has(f.of));
}

const hex = (b: ArrayBuffer) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');

async function load(f: Part, signal?: AbortSignal): Promise<ArrayBuffer> {
  const at = `${import.meta.env.BASE_URL}py/${served(f)}`;
  // Some private windows have nowhere to keep it: then it comes each time.
  const kept = await globalThis.caches?.open(KEPT).catch(() => undefined);
  const had = await kept?.match(at).catch(() => undefined);
  const r = had ?? (await fetch(at, { signal }));
  if (!r.ok) throw new Error(`${f.name} answered ${r.status}`);
  const again = had ? undefined : r.clone();
  const data = await r.arrayBuffer();
  if (hex(await crypto.subtle.digest('SHA-256', data)) !== f.sha256) {
    await kept?.delete(at).catch(() => undefined);
    throw new Error(`${f.name} came damaged`);
  }
  if (again) void kept?.put(at, again).catch(() => undefined);
  return data;
}

/** What an earlier version was made of isn't wanted any more. */
async function tidy(): Promise<void> {
  const kept = await globalThis.caches?.open(KEPT).catch(() => undefined);
  const now = new Set(parts.map(served));
  for (const r of (await kept?.keys().catch(() => [])) ?? []) if (!now.has(new URL(r.url).pathname.split('/').pop()!)) await kept!.delete(r).catch(() => undefined);
}

const stopped = () => new DOMException('stopped', 'AbortError');

/** Runs the script and gives what it made. Throws when it was stopped, or when Python couldn't be had at all. */
export async function makeFiles({ code, files, signal, onStep, modules, imports }: Job): Promise<Made> {
  const text = files.filter((f) => f.data.length < 2_000_000 && /\.(csv|tsv|txt|md|json)$/i.test(f.name)).map((f) => new TextDecoder().decode(f.data)).join('\n');
  const want = partsFor(code, text, imports);
  const total = want.reduce((n, f) => n + f.bytes, 0);
  let come = 0;
  const began = performance.now();
  const loaded = await Promise.all(want.map(async (f) => {
    const data = await load(f, signal);
    come += f.bytes;
    // Kept from last time it is there in a blink, and nobody needs to hear of it.
    if (performance.now() - began > 1500) onStep?.(`Getting ready for the first file, ${Math.round((100 * come) / total)}%`);
    return [f, data] as const;
  }));
  if (signal?.aborted) throw stopped();
  void tidy();
  onStep?.('Making files');
  const job = {
    engine: Object.fromEntries(loaded.filter(([f]) => f.of === 'engine').map(([f, d]) => [f.name, d])),
    info: lock.info,
    wheels: loaded.filter(([f]) => f.name.endsWith('.whl')).map(([, d]) => d),
    fonts: loaded.filter(([f]) => f.of.startsWith('font:')).map(([f, data]) => ({ name: f.name, data })),
    modules: { 'primnox_docs.py': helper, ...modules },
    code,
    files: files.slice(0, MOST_FILES).map((f) => ({ name: safeName(f.name), data: f.data.slice().buffer })),
  };
  const frame = document.createElement('iframe');
  frame.setAttribute('sandbox', 'allow-scripts');
  frame.setAttribute('aria-hidden', 'true');
  frame.tabIndex = -1;
  frame.title = 'Making files';
  frame.style.cssText = 'position:fixed;width:0;height:0;border:0;visibility:hidden';
  let out = '';
  try {
    return await new Promise<Made>((done, fail) => {
      let timer = setTimeout(() => fail(new Error('Python didn’t start')), OPEN_SECONDS * 1000);
      signal?.addEventListener('abort', () => fail(stopped()), { once: true });
      window.addEventListener('message', function hear(e: MessageEvent) {
        if (!frame.isConnected) return window.removeEventListener('message', hear);
        if (e.source !== frame.contentWindow || typeof e.data !== 'object' || !e.data) return;
        const m = e.data as { open?: true; ready?: true; out?: unknown; done?: { why?: unknown; broken?: unknown; files?: unknown } };
        if (m.open) frame.contentWindow!.postMessage(job, '*', [...Object.values(job.engine), ...job.wheels, ...job.fonts.map((f) => f.data), ...job.files.map((f) => f.data)]);
        else if (m.ready) {
          clearTimeout(timer);
          timer = setTimeout(() => done({ ok: false, why: `It took longer than ${SECONDS} seconds and was stopped.`, out, files: [], leftOut: 0 }), SECONDS * 1000);
        } else if (typeof m.out === 'string') out = (out + m.out).slice(0, 60_000);
        else if (m.done) {
          clearTimeout(timer);
          if (m.done.broken) return fail(new Error(String(m.done.broken)));
          const good = (Array.isArray(m.done.files) ? m.done.files : []).filter((f): f is { name: string; data: ArrayBuffer } => typeof f?.name === 'string' && f.data instanceof ArrayBuffer);
          let bytes = 0;
          const kept = good.filter((f, i) => i < MOST_FILES && (bytes += f.data.byteLength) <= MOST_BYTES);
          const why = typeof m.done.why === 'string' ? m.done.why.slice(0, 200) : '';
          done({ ok: !why, why, out, files: kept.map((f) => ({ name: safeName(f.name), data: new Uint8Array(f.data) })), leftOut: good.length - kept.length });
        }
      });
      frame.srcdoc = boxPage();
      document.body.append(frame);
    });
  } finally {
    frame.remove();
  }
}

/** A document artifact as a Word file or slides, by the desktop's own code for it (backend artifacts/export.py). */
export async function asOffice(title: string, markdown: string, format: 'docx' | 'pptx', make = makeFiles): Promise<Uint8Array> {
  const r = await make({
    code: "import json\nfrom primnox2.artifacts.export import export\na = json.load(open('document.json', encoding='utf-8'))\nopen('made', 'wb').write(export(a['title'], 'markdown', a['content'], a['format']))\n",
    files: [{ name: 'document.json', data: new TextEncoder().encode(JSON.stringify({ title, content: markdown, format })) }],
    modules: {
      'primnox2/__init__.py': '', 'primnox2/artifacts/__init__.py': '', 'primnox2/context/__init__.py': '', 'primnox2/sandbox/__init__.py': '',
      'primnox2/artifacts/export.py': exporter, 'primnox2/context/cards.py': cards, 'primnox2/sandbox/doc_themes.py': helper,
    },
    imports: [format],
  });
  const made = r.files.find((f) => f.name === 'made');
  if (!r.ok || !made) throw new Error(r.why + r.out);
  return made.data;
}
